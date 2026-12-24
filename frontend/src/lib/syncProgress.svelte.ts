// What the phone-side sync is doing, for the overlay (components/PhoneSync.svelte).
import type { SyncSummary } from './phoneSync';

export type SyncStep = 'connecting' | 'sending' | 'covers' | 'saving' | 'done' | 'error';

export const syncProgress = $state<{
	open: boolean;
	step: SyncStep;
	done: number;
	total: number;
	error: string;
	summary: SyncSummary | null;
}>({ open: false, step: 'connecting', done: 0, total: 0, error: '', summary: null });
