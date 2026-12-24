// The phone's side of the cable sync. The desktop app starts it: it opens
// Babel here with a babel://sync?port=…&token=… link, and the cable carries
// the phone's localhost:<port> to the computer (adb reverse). This file only
// sends the whole catalogue, then saves what comes back; the merge happens on
// the computer (backend/app/sync/merge.py).
import { App } from '@capacitor/app';
import { CapacitorHttp, type HttpResponse } from '@capacitor/core';
import { fromCode } from '../errors';
import { syncProgress } from '../../syncProgress.svelte';
import type { SyncSummary } from '../../phoneSync';
import { all, getMeta, now, setMeta, transaction } from './db';
import { fromBase64, listCovers, readCover, sha256Hex, toBase64, writeCover } from './covers';

interface SyncLink {
	port: number;
	token: string;
}

interface WireBook extends Record<string, string | number | null> {
	uid: string;
}

interface ExchangeResponse {
	books: WireBook[];
	upload_covers: string[];
	download_covers: string[];
	summary: SyncSummary;
}

/** An error whose message is already translated. `code` is the API error code. */
class SyncError extends Error {
	constructor(readonly code: string) {
		super(fromCode(code));
	}
}

export function parseSyncLink(url: string): SyncLink | null {
	try {
		const u = new URL(url);
		if (u.protocol !== 'babel:' || u.host !== 'sync') return null;
		const port = Number(u.searchParams.get('port'));
		const token = u.searchParams.get('token') ?? '';
		return Number.isInteger(port) && port > 0 && port < 65536 && token ? { port, token } : null;
	} catch {
		return null;
	}
}

async function call<T>(link: SyncLink, method: string, path: string, body?: unknown): Promise<T> {
	let res: HttpResponse;
	try {
		res = await CapacitorHttp.request({
			url: `http://127.0.0.1:${link.port}/api/sync${path}`,
			method,
			headers: { 'Content-Type': 'application/json', 'X-Sync-Token': link.token },
			data: body,
			connectTimeout: 10000,
			readTimeout: 120000
		});
	} catch {
		throw new SyncError('sync_unreachable');
	}
	if (res.status >= 400) {
		const detail = typeof res.data === 'object' && res.data ? (res.data as { detail?: { code?: string } }).detail : null;
		throw new SyncError(detail?.code ?? (res.status === 401 ? 'sync_bad_token' : 'sync_phone_failed'));
	}
	return res.data as T;
}

async function deviceId(): Promise<string> {
	let id = await getMeta('device_id');
	if (!id) {
		id = crypto.randomUUID();
		await setMeta('device_id', id);
	}
	return id;
}

const BOOK_COLUMNS = [
	'title', 'original_title', 'author', 'isbn', 'publisher', 'original_pub_date',
	'publishing_date', 'edition_date', 'language', 'original_language', 'cover_image_path',
	'notes', 'translator', 'tags', 'borrower_name', 'status', 'borrowed_at', 'archived_at',
	'deleted_at', 'created_at', 'updated_at'
] as const;

/**
 * Save the merged catalogue. Only books that changed are written: existing
 * ones are updated in place (their ids stay), new ones inserted, and books the
 * merge dropped removed. A plain UPDATE/INSERT is used rather than an upsert,
 * because an upsert burns an AUTOINCREMENT id for every row it touches.
 */
async function applyMerged(books: WireBook[]): Promise<void> {
	const keep = new Set(books.map((b) => b.uid));
	const rows = await all<{ uid: string; updated_at: string; deleted_at: string | null }>(
		'SELECT uid, updated_at, deleted_at FROM books'
	);
	const existing = new Map(rows.map((r) => [r.uid, r]));
	const stamp = now();

	const valuesOf = (b: WireBook) =>
		BOOK_COLUMNS.map((c) => {
			const v = b[c] ?? null;
			// title and author are NOT NULL, and so are the timestamps
			if (v === null && (c === 'title' || c === 'author')) return '';
			if (v === null && (c === 'created_at' || c === 'updated_at')) return stamp;
			return v;
		});

	const update = `UPDATE books SET ${BOOK_COLUMNS.map((c) => `${c} = ?`).join(', ')} WHERE uid = ?`;
	const insert = `INSERT INTO books (uid, ${BOOK_COLUMNS.join(', ')}) VALUES (?, ${BOOK_COLUMNS.map(() => '?').join(', ')})`;

	const statements: { statement: string; values: (string | number | null)[] }[] = [];
	for (const book of books) {
		const mine = existing.get(book.uid);
		if (!mine) {
			statements.push({ statement: insert, values: [book.uid, ...valuesOf(book)] });
		} else if (mine.updated_at !== book.updated_at || mine.deleted_at !== (book.deleted_at ?? null)) {
			statements.push({ statement: update, values: [...valuesOf(book), book.uid] });
		}
	}
	for (const uid of existing.keys()) {
		if (!keep.has(uid)) statements.push({ statement: 'DELETE FROM books WHERE uid = ?', values: [uid] });
	}
	await transaction(statements);
}

let running = false;
let lastToken = '';

/** Run one sync with the computer behind ``link``. Progress goes to syncProgress. */
export async function runSync(link: SyncLink): Promise<void> {
	if (running || link.token === lastToken) return;
	running = true;
	lastToken = link.token;
	Object.assign(syncProgress, { open: true, step: 'connecting', done: 0, total: 0, error: '', summary: null });
	try {
		const id = await deviceId();

		// 1. Send everything: live books and tombstones, and the names of the covers we have.
		syncProgress.step = 'sending';
		const rows = await all<WireBook & { id: number }>('SELECT * FROM books');
		const books = rows.map(({ id: _local, ...wire }) => wire as WireBook);
		const covers = await listCovers();
		const plan = await call<ExchangeResponse>(link, 'POST', '/exchange', { device_id: id, books, covers });

		// 2. Covers, both ways.
		syncProgress.step = 'covers';
		syncProgress.total = plan.upload_covers.length + plan.download_covers.length;
		for (const name of plan.upload_covers) {
			const data = toBase64(await readCover(name));
			await call(link, 'PUT', `/covers/${name}`, { data });
			syncProgress.done++;
		}
		for (const name of plan.download_covers) {
			const { data } = await call<{ data: string }>(link, 'GET', `/covers/${name}`);
			const bytes = fromBase64(data);
			if ((await sha256Hex(bytes)) !== name.split('.')[0]) throw new SyncError('sync_bad_cover');
			await writeCover(name, bytes);
			syncProgress.done++;
		}

		// 3. Save the merged catalogue, then tell the computer we are done.
		syncProgress.step = 'saving';
		await applyMerged(plan.books);
		await call(link, 'POST', '/finish', { device_id: id });
		await setMeta('last_sync_at', now());

		syncProgress.summary = plan.summary;
		syncProgress.step = 'done';
	} catch (e) {
		const code = e instanceof SyncError ? e.code : 'sync_phone_failed';
		syncProgress.error = e instanceof SyncError ? e.message : fromCode(code);
		syncProgress.step = 'error';
		await call(link, 'POST', '/fail', { message: String(e) }).catch(() => {});
	} finally {
		running = false;
	}
}

/** Start a sync when Babel is opened from the computer's babel://sync link. */
export async function initSyncListener(): Promise<void> {
	const handle = (url: string | undefined) => {
		const link = url ? parseSyncLink(url) : null;
		if (link) void runSync(link);
	};
	await App.addListener('appUrlOpen', (event) => handle(event.url));
	handle((await App.getLaunchUrl())?.url);
}
