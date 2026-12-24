<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { api, errorMessage } from '$lib/api';
	import { isAndroid } from '$lib/platform';
	import { phoneSync, type SyncStatus } from '$lib/phoneSync';
	import { fromCode } from '$lib/backend/errors';
	import { toast } from '$lib/toast';
	import { download } from '$lib/download';
	import type { ImportResult } from '$lib/types';
	import { fmtDateTime, t, tn } from '$lib/i18n/index.svelte';

	let csvFile: File | null = $state(null);
	let importing = $state(false);
	let importResult: ImportResult | null = $state(null);
	let exportFormat = $state('json');

	function onFileChange(e: Event) {
		const input = e.target as HTMLInputElement;
		csvFile = input.files?.[0] ?? null;
		importResult = null;
	}

	async function handleImport() {
		if (!csvFile) return;
		importing = true;
		importResult = null;
		try {
			importResult = await api.data.importCsv(csvFile);
			toast(tn('toast.imported', importResult.added), 'success');
		} catch (err: any) {
			toast(err.message || t('toast.importFailed'), 'error');
		} finally {
			importing = false;
		}
	}

	async function save(path: string) {
		try {
			const saved = await download(path);
			if (saved) toast(t('toast.savedTo', { path: saved }), 'success');
		} catch (err: any) {
			toast(err.message || t('toast.downloadFailed'), 'error');
		}
	}

	function handleExport() {
		save(api.data.exportUrl(exportFormat));
	}

	function handleBackup() {
		save(api.data.backupUrl());
	}

	// --- Sync with the phone (desktop app only) ---
	let sync = $state<SyncStatus | null>(null);
	let poller: ReturnType<typeof setInterval> | undefined;
	const running = $derived(sync?.state === 'waiting' || sync?.state === 'syncing');

	function stopPolling() {
		clearInterval(poller);
		poller = undefined;
	}

	async function refreshSync(announce = false) {
		try {
			const before = sync?.state;
			const status = await phoneSync.status();
			sync = status;
			if (status.state === 'waiting' || status.state === 'syncing') {
				poller ??= setInterval(() => refreshSync(true), 1000);
			} else {
				stopPolling();
				if (announce && before !== status.state) {
					if (status.state === 'done') toast(t('sync.done'), 'success');
					else if (status.state === 'error' && status.error) toast(fromCode(status.error), 'error', 6000);
				}
			}
		} catch {
			stopPolling();
		}
	}

	async function startSync() {
		try {
			sync = await phoneSync.start();
			await refreshSync(true);
		} catch (err) {
			toast(errorMessage(err), 'error', 8000);
			await refreshSync();
		}
	}

	async function cancelSync() {
		sync = await phoneSync.cancel();
		stopPolling();
	}

	onMount(() => {
		if (!isAndroid) refreshSync();
	});
	onDestroy(stopPolling);
</script>

<div class="data-page">
	<h1>{t('data.title')}</h1>

	{#if isAndroid}
		<section class="card">
			<h2>{t('sync.title')}</h2>
			<p class="description">{t('sync.phoneHint')}</p>
		</section>
	{:else}
		<section class="card">
			<h2>{t('sync.title')}</h2>
			<p class="description">{t('sync.description')}</p>
			<div class="export-controls">
				{#if running}
					<button class="primary" disabled>
						{sync?.state === 'waiting' ? t('sync.waiting') : t('sync.syncing')}
					</button>
					<button onclick={cancelSync}>{t('sync.cancel')}</button>
				{:else}
					<button class="primary" onclick={startSync}>{t('sync.button')}</button>
				{/if}
			</div>
			{#if sync && !sync.adb_available}
				<p class="hint">{t('sync.needsAdb')}</p>
			{/if}
			{#if sync?.state === 'done' && sync.summary}
				<div class="result">
					<span class="result-item success">{t('sync.done')}</span>
					<span class="result-item">{t('sync.here', { ...sync.summary.here })}</span>
					<span class="result-item">{t('sync.there', { ...sync.summary.there })}</span>
					{#if sync.summary.matched}
						<span class="result-item">{t('sync.matched', { count: sync.summary.matched })}</span>
					{/if}
					{#if sync.summary.covers_up + sync.summary.covers_down}
						<span class="result-item">
							{t('sync.coversCopied', { count: sync.summary.covers_up + sync.summary.covers_down })}
						</span>
					{/if}
				</div>
			{/if}
			<p class="hint">
				{sync?.last_sync_at ? t('sync.lastSync', { date: fmtDateTime(sync.last_sync_at) }) : t('sync.never')}
			</p>
		</section>
	{/if}

	<!-- Import CSV -->
	<section class="card">
		<h2>{t('data.importTitle')}</h2>
		<p class="description">{t('data.importDescription')}</p>
		<div class="import-controls">
			<input type="file" accept=".csv" onchange={onFileChange} />
			<button class="primary" onclick={handleImport} disabled={!csvFile || importing}>
				{importing ? t('data.importing') : t('data.import')}
			</button>
		</div>
		{#if importResult}
			<div class="result">
				<span class="result-item success">{t('data.added', { count: importResult.added })}</span>
				<span class="result-item">{t('data.duplicates', { count: importResult.skipped_duplicate })}</span>
				<span class="result-item">{t('data.missing', { count: importResult.skipped_missing })}</span>
				{#if importResult.errors > 0}
					<span class="result-item error">{t('data.errors', { count: importResult.errors })}</span>
				{/if}
			</div>
		{/if}
	</section>

	<!-- Export Database -->
	<section class="card">
		<h2>{t('data.exportTitle')}</h2>
		<p class="description">{t('data.exportDescription')}</p>
		<div class="export-controls">
			<select bind:value={exportFormat}>
				<option value="json">JSON</option>
				<option value="csv">CSV</option>
				<option value="jsonl">JSONL</option>
			</select>
			<button class="primary" onclick={handleExport}>{t('data.exportButton')}</button>
		</div>
	</section>

	<!-- Backup -->
	{#if !isAndroid}
		<section class="card">
			<h2>{t('data.backupTitle')}</h2>
			<p class="description">{t('data.backupDescription')}</p>
			<button class="primary" onclick={handleBackup}>{t('data.backupButton')}</button>
		</section>
	{/if}
</div>

<style>
	.data-page {
		max-width: 700px;
	}

	h1 {
		font-size: 1.5rem;
		font-weight: 600;
		margin-bottom: 1.5rem;
	}

	.card {
		background: var(--color-surface);
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
		padding: 1.5rem;
		margin-bottom: 1.25rem;
	}

	.card h2 {
		font-size: 1.1rem;
		font-weight: 600;
		margin-bottom: 0.5rem;
	}

	.description {
		color: var(--color-text-secondary);
		font-size: 0.85rem;
		margin-bottom: 1rem;
	}

	.import-controls,
	.export-controls {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		flex-wrap: wrap;
	}

	select {
		padding: 0.5rem 0.75rem;
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
		background: var(--color-bg);
		color: var(--color-text);
		font-size: 0.9rem;
	}

	.hint {
		margin-top: 0.75rem;
		color: var(--color-text-secondary);
		font-size: 0.8rem;
	}

	.result {
		display: flex;
		gap: 1rem;
		margin-top: 1rem;
		flex-wrap: wrap;
		font-size: 0.85rem;
	}

	.result-item {
		padding: 0.35rem 0.75rem;
		border-radius: var(--radius);
		background: var(--color-bg);
		border: 1px solid var(--color-border);
	}

	.result-item.success {
		border-color: var(--color-success);
		color: var(--color-success);
	}

	.result-item.error {
		border-color: var(--color-danger);
		color: var(--color-danger);
	}
</style>
