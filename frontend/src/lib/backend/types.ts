import type { Book, BookCreate, BookStats, BookStatus, BookUpdate, ImportResult, LibraryStats, OCRResult } from '../types';

/**
 * What the pages need from "the backend". Two builds provide it (chosen in
 * svelte.config.js through the `$backend` alias):
 * - http.ts: the FastAPI server (Docker, dev, the macOS app);
 * - local/: the same logic running inside the Android app.
 */
export interface Api {
	books: {
		list(params?: { status?: BookStatus; search?: string }): Promise<Book[]>;
		get(id: number): Promise<Book>;
		create(data: BookCreate): Promise<Book>;
		update(id: number, data: BookUpdate): Promise<Book>;
		delete(id: number): Promise<void>;
		updateStatus(id: number, status: BookStatus): Promise<Book>;
		borrow(id: number, borrowerName: string): Promise<Book>;
		uploadCover(id: number, file: File): Promise<Book>;
		fetchCover(id: number): Promise<Book>;
		stats(): Promise<BookStats>;
		libraryStats(): Promise<LibraryStats>;
	};
	ocr: {
		extract(files: File[]): Promise<OCRResult>;
	};
	data: {
		importCsv(file: File): Promise<ImportResult>;
		/** A path the backend can serve; pass it to download(). */
		exportUrl(format?: string): string;
		backupUrl(): string;
	};
}
