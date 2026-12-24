// Port of backend/app/routers/books.py (and borrowed.py / archived.py, which
// the pages reach through list({ status })).
import type {
	Book,
	BookCreate,
	BookStats,
	BookStatus,
	BookUpdate,
	CountItem,
	LibraryStats
} from '../../types';
import { apiError } from '../errors';
import { all, now, one, run, type Param } from './db';
import { cleanIsbn, isbnSearchTerm } from './isbn';

/** Fields a book's owner can edit through update() (not uid, status side effects, or timestamps). */
const EDITABLE = [
	'title', 'original_title', 'author', 'isbn', 'publisher', 'original_pub_date',
	'publishing_date', 'edition_date', 'language', 'original_language', 'status',
	'notes', 'translator', 'tags', 'borrowed_at', 'archived_at'
] as const;

const STATUSES: BookStatus[] = ['available', 'borrowed', 'archived'];

type Stored = Book & { deleted_at: string | null };

function toBook(row: Stored): Book {
	const { deleted_at: _deleted, ...book } = row;
	return book;
}

async function getLive(id: number): Promise<Stored> {
	const row = await one<Stored>('SELECT * FROM books WHERE id = ? AND deleted_at IS NULL', [id]);
	if (!row) throw apiError(404, 'book_not_found');
	return row;
}

async function getBook(id: number): Promise<Book> {
	return toBook(await getLive(id));
}

function checkStatus(status: unknown): BookStatus {
	if (!STATUSES.includes(status as BookStatus)) throw apiError(422, 'invalid_status', { value: String(status) });
	return status as BookStatus;
}

export async function list(params?: { status?: BookStatus; search?: string }): Promise<Book[]> {
	const where = ['deleted_at IS NULL'];
	const values: Param[] = [];
	if (params?.status) {
		where.push('status = ?');
		values.push(params.status);
	}
	if (params?.search) {
		const term = `%${params.search}%`;
		const conditions = ['title LIKE ?', 'author LIKE ?'];
		values.push(term, term);
		const isbnTerm = isbnSearchTerm(params.search);
		if (isbnTerm) {
			conditions.push('isbn LIKE ?');
			values.push(`%${isbnTerm}%`);
		}
		where.push(`(${conditions.join(' OR ')})`);
	}
	const rows = await all<Stored>(
		`SELECT * FROM books WHERE ${where.join(' AND ')} ORDER BY updated_at DESC`,
		values
	);
	return rows.map(toBook);
}

export const get = getBook;

export async function create(data: BookCreate): Promise<Book> {
	const stamp = now();
	const id = await run(
		`INSERT INTO books (uid, title, original_title, author, isbn, publisher, original_pub_date,
			publishing_date, edition_date, language, original_language, status, notes, translator, tags,
			created_at, updated_at)
		 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
		[
			crypto.randomUUID(),
			data.title,
			data.original_title ?? null,
			data.author,
			cleanIsbn(data.isbn),
			data.publisher ?? null,
			data.original_pub_date ?? null,
			data.publishing_date ?? null,
			data.edition_date ?? null,
			data.language ?? null,
			data.original_language ?? null,
			checkStatus(data.status ?? 'available'),
			data.notes ?? null,
			data.translator ?? null,
			data.tags ?? null,
			stamp,
			stamp
		]
	);
	return getBook(id);
}

export async function update(id: number, data: BookUpdate): Promise<Book> {
	await getLive(id);
	const sets: string[] = [];
	const values: Param[] = [];
	for (const field of EDITABLE) {
		let value = (data as Record<string, unknown>)[field];
		if (value === undefined) continue;
		if (field === 'isbn') value = cleanIsbn(value as string | null);
		if (field === 'status') value = checkStatus(value);
		sets.push(`${field} = ?`);
		values.push((value ?? null) as Param);
	}
	sets.push('updated_at = ?');
	values.push(now(), id);
	await run(`UPDATE books SET ${sets.join(', ')} WHERE id = ?`, values);
	return getBook(id);
}

/** Soft delete: the row stays as a tombstone so a sync deletes the book on the computer too. */
export async function remove(id: number): Promise<void> {
	await getLive(id);
	const stamp = now();
	await run('UPDATE books SET deleted_at = ?, updated_at = ? WHERE id = ?', [stamp, stamp, id]);
}

export async function updateStatus(id: number, status: BookStatus): Promise<Book> {
	await getLive(id);
	checkStatus(status);
	const stamp = now();
	await run(
		`UPDATE books SET status = ?,
			borrower_name = CASE WHEN ? = 'borrowed' THEN borrower_name ELSE NULL END,
			borrowed_at = CASE WHEN ? = 'borrowed' THEN borrowed_at ELSE NULL END,
			archived_at = ?, updated_at = ? WHERE id = ?`,
		[status, status, status, status === 'archived' ? stamp : null, stamp, id]
	);
	return getBook(id);
}

export async function borrow(id: number, borrowerName: string): Promise<Book> {
	await getLive(id);
	const stamp = now();
	await run(
		"UPDATE books SET status = 'borrowed', borrower_name = ?, borrowed_at = ?, updated_at = ? WHERE id = ?",
		[borrowerName, stamp, stamp, id]
	);
	return getBook(id);
}

/** Point a book at a stored cover (the file is already saved). */
export async function setCover(id: number, path: string): Promise<Book> {
	await getLive(id);
	await run('UPDATE books SET cover_image_path = ?, updated_at = ? WHERE id = ?', [path, now(), id]);
	return getBook(id);
}

async function count(status?: BookStatus): Promise<number> {
	const row = status
		? await one<{ n: number }>('SELECT COUNT(*) AS n FROM books WHERE deleted_at IS NULL AND status = ?', [status])
		: await one<{ n: number }>('SELECT COUNT(*) AS n FROM books WHERE deleted_at IS NULL');
	return row?.n ?? 0;
}

export async function stats(): Promise<BookStats> {
	const [total, available, borrowed, archived] = await Promise.all([
		count(),
		count('available'),
		count('borrowed'),
		count('archived')
	]);
	return { total, available, borrowed, archived };
}

async function top(column: string, where: string, limit?: number): Promise<CountItem[]> {
	const rows = await all<{ name: string | null; n: number }>(
		`SELECT ${column} AS name, COUNT(*) AS n FROM books WHERE deleted_at IS NULL ${where}
		 GROUP BY ${column} ORDER BY n DESC${limit ? ` LIMIT ${limit}` : ''}`
	);
	return rows.map((r) => ({ name: r.name ?? 'Unknown', count: r.n }));
}

export async function libraryStats(): Promise<LibraryStats> {
	const [base, topAuthors, topPublishers, languages, dates] = await Promise.all([
		stats(),
		top('author', '', 15),
		top('publisher', 'AND publisher IS NOT NULL', 15),
		top('language', ''),
		all<{ publishing_date: string | null; edition_date: string | null }>(
			'SELECT publishing_date, edition_date FROM books WHERE deleted_at IS NULL'
		)
	]);

	// Books by decade using publishing_date (fall back to edition_date)
	const decades = new Map<string, number>();
	for (const { publishing_date, edition_date } of dates) {
		const yearText = publishing_date || edition_date;
		if (!yearText) continue;
		const year = Number.parseInt(yearText.slice(0, 4), 10);
		if (Number.isNaN(year)) continue;
		const decade = `${Math.floor(year / 10) * 10}s`;
		decades.set(decade, (decades.get(decade) ?? 0) + 1);
	}
	const booksByDecade = [...decades.entries()]
		.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
		.map(([name, count]) => ({ name, count }));

	return {
		...base,
		top_authors: topAuthors,
		top_publishers: topPublishers,
		languages,
		books_by_decade: booksByDecade
	};
}
