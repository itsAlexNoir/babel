// Port of backend/app/routers/data.py: CSV import and the exports. On the
// phone an export is written to a file and handed to the share sheet (save to
// Drive, send by mail, …).
import { Directory, Encoding, Filesystem } from '@capacitor/filesystem';
import { Share } from '@capacitor/share';
import type { Book, ImportResult } from '../../types';
import { apiError } from '../errors';
import { all, now, one, run, type Param } from './db';
import { isValidIsbn, normalizeIsbn } from './isbn';

// Columns to export (order preserved)
const COLUMNS = [
	'id', 'title', 'original_title', 'author', 'isbn', 'publisher', 'original_pub_date',
	'publishing_date', 'edition_date', 'language', 'original_language', 'cover_image_path',
	'status', 'notes', 'translator', 'tags', 'created_at', 'updated_at'
] as const;

export const SUPPORTED_FORMATS = ['json', 'csv', 'jsonl'];

// ----------- CSV -----------

/** A small RFC 4180 parser: quoted fields, doubled quotes, newlines inside quotes. */
export function parseCsv(text: string): string[][] {
	const rows: string[][] = [];
	let row: string[] = [];
	let field = '';
	let quoted = false;
	for (let i = 0; i < text.length; i++) {
		const c = text[i];
		if (quoted) {
			if (c === '"') {
				if (text[i + 1] === '"') {
					field += '"';
					i++;
				} else quoted = false;
			} else field += c;
		} else if (c === '"') quoted = true;
		else if (c === ',') {
			row.push(field);
			field = '';
		} else if (c === '\n' || c === '\r') {
			if (c === '\r' && text[i + 1] === '\n') i++;
			row.push(field);
			field = '';
			rows.push(row);
			row = [];
		} else field += c;
	}
	if (field !== '' || row.length) {
		row.push(field);
		rows.push(row);
	}
	return rows.filter((r) => !(r.length === 1 && r[0] === ''));
}

function csvCell(value: unknown): string {
	if (value === null || value === undefined) return '';
	const text = String(value);
	return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

const clean = (value: string | undefined): string | null => {
	const v = (value ?? '').trim();
	return v ? v : null;
};

function buildNotes(translator: string | null, tags: string | null): string | null {
	const parts = [];
	if (translator) parts.push(`Translator: ${translator}`);
	if (tags) parts.push(`Tags: ${tags}`);
	return parts.length ? parts.join('\n') : null;
}

async function existsInDb(
	title: string,
	author: string | null,
	publisher: string | null,
	publishingDate: string | null,
	editionDate: string | null,
	language: string | null
): Promise<boolean> {
	const where = ['deleted_at IS NULL', 'title = ? COLLATE NOCASE'];
	const values: Param[] = [title];
	const add = (column: string, value: string | null, nocase: boolean) => {
		if (value) {
			where.push(`${column} = ?${nocase ? ' COLLATE NOCASE' : ''}`);
			values.push(value);
		} else where.push(`${column} IS NULL`);
	};
	add('author', author, true);
	add('publisher', publisher, true);
	add('publishing_date', publishingDate, false);
	add('edition_date', editionDate, false);
	add('language', language, true);
	return (await one(`SELECT 1 AS x FROM books WHERE ${where.join(' AND ')} LIMIT 1`, values)) !== null;
}

export async function importCsv(file: File): Promise<ImportResult> {
	if (!file.name || !file.name.endsWith('.csv')) throw apiError(400, 'csv_only');

	const text = (await file.text()).replace(/^\uFEFF/, '');
	const [header, ...records] = parseCsv(text);
	const columns = (header ?? []).map((h) => h.trim());

	const seen = new Set<string>();
	const result: ImportResult = { added: 0, skipped_duplicate: 0, skipped_missing: 0, errors: 0 };

	for (const record of records) {
		const row: Record<string, string> = {};
		columns.forEach((name, i) => (row[name] = (record[i] ?? '').trim()));

		const title = clean(row['título']);
		const author = clean(row['autor/a']);
		if (!title) {
			result.skipped_missing++;
			continue;
		}

		const publisher = clean(row['editorial']);
		const publishingDate = clean(row['año publicacion']);
		const editionDate = clean(row['año edicion']);
		const language = clean(row['idioma']);
		let isbn = clean(row['isbn'] || row['ISBN']);
		if (isbn) isbn = isValidIsbn(normalizeIsbn(isbn)) ? normalizeIsbn(isbn) : null;

		const key = isbn
			? `isbn:${isbn}`
			: JSON.stringify([
					title.toLowerCase(),
					author?.toLowerCase() ?? null,
					publisher?.toLowerCase() ?? null,
					publishingDate,
					editionDate,
					language?.toLowerCase() ?? null
				]);
		const duplicate =
			seen.has(key) ||
			(isbn
				? (await one('SELECT 1 AS x FROM books WHERE isbn = ? AND deleted_at IS NULL LIMIT 1', [isbn])) !== null
				: await existsInDb(title, author, publisher, publishingDate, editionDate, language));
		if (duplicate) {
			result.skipped_duplicate++;
			continue;
		}

		let originalTitle = clean(row['título original']);
		if (originalTitle && originalTitle.toLowerCase() === title.toLowerCase()) originalTitle = null;
		const notes = buildNotes(clean(row['traductor/a']), clean(row['etiquetas']));

		// The catalogue requires an author; a row without one is counted as an error.
		if (!author) {
			result.errors++;
			continue;
		}
		const stamp = now();
		try {
			await run(
				`INSERT INTO books (uid, title, original_title, author, isbn, publisher, publishing_date,
					edition_date, language, notes, status, created_at, updated_at)
				 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'available', ?, ?)`,
				[crypto.randomUUID(), title, originalTitle, author, isbn, publisher, publishingDate, editionDate, language, notes, stamp, stamp]
			);
			seen.add(key);
			result.added++;
		} catch {
			result.errors++;
		}
	}
	return result;
}

// ----------- Export -----------

export interface ExportFile {
	filename: string;
	mime: string;
	content: string;
}

export async function buildExport(format: string): Promise<ExportFile> {
	if (!SUPPORTED_FORMATS.includes(format)) {
		throw apiError(400, 'unsupported_format', { format, choices: SUPPORTED_FORMATS.join(', ') });
	}
	const rows = await all<Book>(
		`SELECT ${COLUMNS.join(', ')} FROM books WHERE deleted_at IS NULL ORDER BY id`
	);
	const stamp = now().replace(/[-:]/g, '').replace('T', '_').slice(0, 15);
	if (format === 'json') {
		return { filename: `babel_dump_${stamp}.json`, mime: 'application/json', content: JSON.stringify(rows, null, 2) };
	}
	if (format === 'csv') {
		const lines = [COLUMNS.join(',')];
		for (const row of rows) lines.push(COLUMNS.map((c) => csvCell((row as unknown as Record<string, unknown>)[c])).join(','));
		return { filename: `babel_dump_${stamp}.csv`, mime: 'text/csv', content: lines.join('\r\n') + '\r\n' };
	}
	return {
		filename: `babel_dump_${stamp}.jsonl`,
		mime: 'application/x-ndjson',
		content: rows.map((r) => JSON.stringify(r)).join('\n') + '\n'
	};
}

/** Write an export to a temporary file and open the share sheet. Returns null (nothing to report). */
export async function shareExport(format: string): Promise<string | null> {
	const file = await buildExport(format);
	await Filesystem.writeFile({
		path: file.filename,
		data: file.content,
		directory: Directory.Cache,
		encoding: Encoding.UTF8
	});
	const { uri } = await Filesystem.getUri({ path: file.filename, directory: Directory.Cache });
	await Share.share({ title: file.filename, files: [uri] });
	return null;
}
