import type { Book, BookCreate, BookStats, BookStatus, BookUpdate, ImportResult, LibraryStats, OCRResult } from '../types';
import type { Api } from './types';
import { errorDetail } from './errors';

const BASE = '';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
	const res = await fetch(`${BASE}${url}`, {
		headers: { 'Content-Type': 'application/json', ...options?.headers },
		...options
	});
	if (!res.ok) {
		const body = await res.text();
		throw new Error(`${res.status}: ${errorDetail(body)}`);
	}
	if (res.status === 204) return undefined as T;
	return res.json();
}

export const api: Api = {
	books: {
		list(params): Promise<Book[]> {
			const sp = new URLSearchParams();
			if (params?.status) sp.set('status', params.status);
			if (params?.search) sp.set('search', params.search);
			const qs = sp.toString();
			return request(`/api/books${qs ? `?${qs}` : ''}`);
		},
		get(id: number): Promise<Book> {
			return request(`/api/books/${id}`);
		},
		create(data: BookCreate): Promise<Book> {
			return request('/api/books', { method: 'POST', body: JSON.stringify(data) });
		},
		update(id: number, data: BookUpdate): Promise<Book> {
			return request(`/api/books/${id}`, { method: 'PUT', body: JSON.stringify(data) });
		},
		delete(id: number): Promise<void> {
			return request(`/api/books/${id}`, { method: 'DELETE' });
		},
		updateStatus(id: number, status: BookStatus): Promise<Book> {
			return request(`/api/books/${id}/status`, {
				method: 'PATCH',
				body: JSON.stringify({ status })
			});
		},
		borrow(id: number, borrowerName: string): Promise<Book> {
			return request(`/api/books/${id}/borrow`, {
				method: 'POST',
				body: JSON.stringify({ borrower_name: borrowerName })
			});
		},
		async uploadCover(id: number, file: File): Promise<Book> {
			const form = new FormData();
			form.append('file', file);
			const res = await fetch(`${BASE}/api/books/${id}/cover`, {
				method: 'POST',
				body: form
			});
			if (!res.ok) throw new Error(`${res.status}: ${errorDetail(await res.text())}`);
			return res.json();
		},
		fetchCover(id: number): Promise<Book> {
			return request(`/api/books/${id}/fetch-cover`, { method: 'POST' });
		},
		stats(): Promise<BookStats> {
			return request('/api/books/stats');
		},
		libraryStats(): Promise<LibraryStats> {
			return request('/api/books/library-stats');
		}
	},
	ocr: {
		async extract(files: File[]): Promise<OCRResult> {
			const form = new FormData();
			for (const f of files) form.append('files', f);
			const res = await fetch(`${BASE}/api/ocr/extract`, {
				method: 'POST',
				body: form
			});
			if (!res.ok) throw new Error(`${res.status}: ${errorDetail(await res.text())}`);
			return res.json();
		}
	},
	data: {
		async importCsv(file: File): Promise<ImportResult> {
			const form = new FormData();
			form.append('file', file);
			const res = await fetch(`${BASE}/api/data/import-csv`, {
				method: 'POST',
				body: form
			});
			if (!res.ok) throw new Error(`${res.status}: ${errorDetail(await res.text())}`);
			return res.json();
		},
		exportUrl(format: string = 'json'): string {
			return `${BASE}/api/data/export?format=${encodeURIComponent(format)}`;
		},
		backupUrl(): string {
			return `${BASE}/api/data/backup`;
		}
	}
};

/** Where a book's cover picture is served from. */
export function coverUrl(path: string): string {
	return `${BASE}/uploads/${path}`;
}

/** Nothing to prepare: the server owns the data. */
export async function initBackend(): Promise<void> {}

/** The phone-side sync only exists in the Android app. */
export async function initSyncListener(): Promise<void> {}

/**
 * The bridge the macOS app (desktop/, backend/app/desktop.py) exposes to the
 * page through pywebview. It is absent in a normal browser.
 */
interface DesktopApi {
	/** Fetch `path` from the backend, ask where to save it, write it. Returns the saved path, or null if cancelled. */
	save_download(path: string): Promise<string | null>;
}

declare global {
	interface Window {
		pywebview?: { api: DesktopApi };
	}
}

/**
 * Download a file the backend serves as an attachment (export, backup).
 * The app's web view cannot follow a download link, so there the backend
 * fetches the file and shows a native Save dialog instead.
 * Returns the saved path in the desktop app, or null if cancelled or in a browser.
 */
export async function download(path: string): Promise<string | null> {
	const desktop = window.pywebview?.api;
	if (desktop) return desktop.save_download(path);
	window.open(path, '_blank');
	return null;
}
