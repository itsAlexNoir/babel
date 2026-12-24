// The phone's catalogue: one SQLite database inside the app, with the same
// columns as the desktop's. Every timestamp is UTC text like
// "2026-12-24T14:07:28.570Z" (the same form the sync sends).
import { CapacitorSQLite, SQLiteConnection, type SQLiteDBConnection } from '@capacitor-community/sqlite';

const DB_NAME = 'babel';

const SCHEMA = `
CREATE TABLE IF NOT EXISTS books (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	uid TEXT NOT NULL UNIQUE,
	title TEXT NOT NULL,
	original_title TEXT,
	author TEXT NOT NULL,
	isbn TEXT,
	publisher TEXT,
	original_pub_date TEXT,
	publishing_date TEXT,
	edition_date TEXT,
	language TEXT,
	original_language TEXT,
	cover_image_path TEXT,
	status TEXT NOT NULL DEFAULT 'available',
	notes TEXT,
	translator TEXT,
	tags TEXT,
	borrower_name TEXT,
	borrowed_at TEXT,
	archived_at TEXT,
	deleted_at TEXT,
	created_at TEXT NOT NULL,
	updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_books_status ON books (status);
CREATE INDEX IF NOT EXISTS ix_books_updated ON books (updated_at);
CREATE TABLE IF NOT EXISTS sync_meta (
	key TEXT PRIMARY KEY,
	value TEXT NOT NULL
);
`;

export type Row = Record<string, unknown>;
export type Param = string | number | null;

let opening: Promise<SQLiteDBConnection> | null = null;

async function open(): Promise<SQLiteDBConnection> {
	const sqlite = new SQLiteConnection(CapacitorSQLite);
	const consistent = (await sqlite.checkConnectionsConsistency()).result;
	const exists = (await sqlite.isConnection(DB_NAME, false)).result;
	const conn =
		consistent && exists
			? await sqlite.retrieveConnection(DB_NAME, false)
			: await sqlite.createConnection(DB_NAME, false, 'no-encryption', 1, false);
	await conn.open();
	await conn.execute(SCHEMA);
	return conn;
}

export function db(): Promise<SQLiteDBConnection> {
	opening ??= open().catch((e) => {
		opening = null; // let the next call try again
		throw e;
	});
	return opening;
}

/** SELECT: every row, with NULLs as null. */
export async function all<T = Row>(sql: string, params: Param[] = []): Promise<T[]> {
	const res = await (await db()).query(sql, params);
	return (res.values ?? []).map((row) => {
		const out: Row = {};
		for (const [k, v] of Object.entries(row)) out[k] = v === undefined ? null : v;
		return out as T;
	});
}

export async function one<T = Row>(sql: string, params: Param[] = []): Promise<T | null> {
	return (await all<T>(sql, params))[0] ?? null;
}

/** INSERT / UPDATE / DELETE. Returns the last inserted row id. */
export async function run(sql: string, params: Param[] = []): Promise<number> {
	const res = await (await db()).run(sql, params, true);
	return res.changes?.lastId ?? 0;
}

/** Several statements in one transaction: all happen or none does. */
export async function transaction(statements: { statement: string; values?: Param[] }[]): Promise<void> {
	if (!statements.length) return;
	await (await db()).executeSet(
		statements.map((s) => ({ statement: s.statement, values: s.values ?? [] })),
		true
	);
}

export async function getMeta(key: string): Promise<string | null> {
	return (await one<{ value: string }>('SELECT value FROM sync_meta WHERE key = ?', [key]))?.value ?? null;
}

export async function setMeta(key: string, value: string): Promise<void> {
	await run('INSERT INTO sync_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value', [key, value]);
}

/** UTC "now" in the stored form. */
export function now(): string {
	return new Date().toISOString();
}
