<script lang="ts">
	// Shown on the phone while the computer's sync runs (see backend/local/sync.ts).
	import { syncProgress } from '$lib/syncProgress.svelte';
	import { t } from '$lib/i18n/index.svelte';

	let dialogEl: HTMLDialogElement | undefined = $state();

	$effect(() => {
		if (!dialogEl) return;
		if (syncProgress.open && !dialogEl.open) dialogEl.showModal();
		else if (!syncProgress.open && dialogEl.open) dialogEl.close();
	});

	const finished = $derived(syncProgress.step === 'done' || syncProgress.step === 'error');
	const percent = $derived(
		syncProgress.step === 'covers' && syncProgress.total
			? Math.round((syncProgress.done / syncProgress.total) * 100)
			: null
	);
	const message = $derived(
		syncProgress.step === 'connecting'
			? t('sync.phone.connecting')
			: syncProgress.step === 'sending'
				? t('sync.phone.sending')
				: syncProgress.step === 'covers'
					? t('sync.phone.covers', { done: syncProgress.done, total: syncProgress.total })
					: syncProgress.step === 'saving'
						? t('sync.phone.saving')
						: syncProgress.step === 'done'
							? t('sync.phone.done')
							: t('sync.phone.failed', { reason: syncProgress.error })
	);

	function close() {
		syncProgress.open = false;
		// The catalogue changed under the page that is open: show the new one.
		if (syncProgress.step === 'done') location.reload();
	}
</script>

<dialog bind:this={dialogEl} oncancel={(e) => { if (!finished) e.preventDefault(); }}>
	<h2>{t('sync.phone.title')}</h2>
	<p class="message" class:error={syncProgress.step === 'error'} role="status">{message}</p>

	{#if !finished}
		<div class="bar" class:indeterminate={percent === null}>
			<div class="fill" style:width={percent === null ? undefined : `${percent}%`}></div>
		</div>
	{/if}

	{#if syncProgress.step === 'done' && syncProgress.summary}
		<ul class="summary">
			<li>{t('sync.there', { ...syncProgress.summary.there })}</li>
		</ul>
	{/if}

	{#if finished}
		<div class="actions">
			<button class="primary" onclick={close}>{t('sync.phone.close')}</button>
		</div>
	{/if}
</dialog>

<style>
	dialog {
		margin: auto;
		color: var(--color-ink);
		border: 1px solid var(--color-ink);
		border-radius: var(--radius);
		padding: 1.75rem;
		width: min(420px, 90vw);
		box-shadow: var(--shadow);
		background: var(--color-paper);
	}

	dialog:focus,
	dialog:focus-visible {
		outline: none;
	}

	dialog::backdrop {
		background: rgba(22, 16, 11, 0.4);
	}

	h2 {
		font-family: var(--font-serif);
		font-size: 1.5rem;
		margin-bottom: 0.75rem;
	}

	.message {
		color: var(--color-muted);
		margin-bottom: 1rem;
	}

	.message.error {
		color: var(--color-danger);
	}

	.bar {
		height: 3px;
		background: var(--color-rule);
		overflow: hidden;
		position: relative;
	}

	.fill {
		height: 100%;
		background: var(--color-ink);
		transition: width 0.2s;
	}

	.indeterminate .fill {
		position: absolute;
		width: 35%;
		animation: slide 1.1s ease-in-out infinite;
	}

	@keyframes slide {
		from {
			left: -35%;
		}
		to {
			left: 100%;
		}
	}

	.summary {
		list-style: none;
		padding: 0;
		font-size: 0.85rem;
		color: var(--color-muted);
	}

	.actions {
		display: flex;
		justify-content: flex-end;
		margin-top: 1.25rem;
	}
</style>
