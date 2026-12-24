// The backend inside the Android app: the same operations the FastAPI server
// offers, on the phone's own database. Selected by the `$backend` alias when
// building with BABEL_TARGET=android (see svelte.config.js).
import type { Api } from '../types';
import { apiError } from '../errors';
import * as books from './books';
import * as data from './data';
import { coverUrl, initCovers, prepareCover, storeCover } from './covers';
import { db } from './db';
import { extract } from './ocr/engine';
import { fetchCoverFromOpenLibrary } from './openlibrary';

export { coverUrl, initSyncListener };
import { initSyncListener } from './sync';

/** Open the database and find the covers folder before the first page loads. */
export async function initBackend(): Promise<void> {
	await db();
	await initCovers();
}

const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

export const api: Api = {
	books: {
		list: (params) => books.list(params),
		get: (id) => books.get(id),
		create: (body) => books.create(body),
		update: (id, body) => books.update(id, body),
		delete: (id) => books.remove(id),
		updateStatus: (id, status) => books.updateStatus(id, status),
		borrow: (id, borrowerName) => books.borrow(id, borrowerName),
		async uploadCover(id, file) {
			await books.get(id); // 404 before doing any work
			if (!IMAGE_TYPES.includes(file.type)) throw apiError(400, 'image_type_unsupported');
			return books.setCover(id, await storeCover(await prepareCover(file)));
		},
		async fetchCover(id) {
			const book = await books.get(id);
			const bytes = await fetchCoverFromOpenLibrary(book.title, book.author, book.isbn);
			if (!bytes) throw apiError(404, 'cover_not_found');
			return books.setCover(id, await storeCover(bytes));
		},
		stats: () => books.stats(),
		libraryStats: () => books.libraryStats()
	},
	ocr: {
		extract: (files) => extract(files)
	},
	data: {
		importCsv: (file) => data.importCsv(file),
		// There is no server to download from: download() below reads this pseudo-path.
		exportUrl: (format = 'json') => `/api/data/export?format=${encodeURIComponent(format)}`,
		backupUrl: () => '/api/data/backup'
	}
};

/** Save an export through the share sheet (Drive, Files, mail…). */
export async function download(path: string): Promise<string | null> {
	const url = new URL(path, 'http://babel.local');
	if (url.pathname.endsWith('/export')) return data.shareExport(url.searchParams.get('format') ?? 'json');
	throw apiError(404, 'unsupported_format', { format: url.pathname, choices: data.SUPPORTED_FORMATS.join(', ') });
}
