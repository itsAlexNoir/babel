<script lang="ts">
	import { goto } from '$app/navigation';
	import { api, errorMessage } from '$lib/api';
	import type { BookCreate } from '$lib/types';
	import BookForm from '$lib/components/BookForm.svelte';
	import { toast } from '$lib/toast';
	import { t } from '$lib/i18n/index.svelte';

	let saving = $state(false);

	async function handleSubmit(data: BookCreate) {
		saving = true;
		try {
			const book = await api.books.create(data);
			toast(t('toast.added'), 'success');
			goto(`/books/${book.id}`);
		} catch (err) {
			toast(t('toast.addFailed', { reason: errorMessage(err) }), 'error');
		}
		saving = false;
	}
</script>

<div class="page-header">
	<h1>{t('new.title')}</h1>
</div>

<div class="form-container">
	<BookForm submitLabel={saving ? t('common.saving') : t('new.submit')} onSubmit={handleSubmit} onCancel={() => history.back()} />
</div>

<style>
	.page-header {
		margin-bottom: 1.5rem;
	}

	h1 {
		font-size: 1.5rem;
		font-weight: 600;
	}

	.form-container {
		background: var(--color-surface);
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
		padding: 1.5rem;
		max-width: 800px;
	}
</style>
