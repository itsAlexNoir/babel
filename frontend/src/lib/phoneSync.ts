// Desktop side of the cable sync: asks the local server to start it and
// reports how it goes (backend/app/routers/sync.py). Not used in the Android build.
import { errorDetail } from './backend/errors';

export interface SyncCounts {
	added: number;
	updated: number;
	deleted: number;
}

export interface SyncSummary {
	here: SyncCounts;
	there: SyncCounts;
	matched: number;
	covers_up: number;
	covers_down: number;
}

export interface SyncStatus {
	adb_available: boolean;
	state: 'idle' | 'waiting' | 'syncing' | 'done' | 'error';
	summary: SyncSummary | null;
	/** An error code, translated with fromCode(). */
	error: string | null;
	last_sync_at: string | null;
}

async function call(path: string, method = 'GET'): Promise<SyncStatus> {
	const res = await fetch(`/api/sync/phone/${path}`, { method });
	if (!res.ok) throw new Error(errorDetail(await res.text()));
	return res.json();
}

export const phoneSync = {
	status: () => call('status'),
	start: () => call('start', 'POST'),
	cancel: () => call('cancel', 'POST')
};
