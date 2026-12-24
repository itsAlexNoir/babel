<script lang="ts">
	import type { BookCreate, BookStatus } from '$lib/types';
	import TagInput from './TagInput.svelte';
	import { t } from '$lib/i18n/index.svelte';

	let { initial = {}, submitLabel = undefined, onSubmit, onCancel }: {
		initial?: Partial<BookCreate>;
		submitLabel?: string | undefined;
		onSubmit: (data: BookCreate) => void;
		onCancel?: () => void;
	} = $props();

	let title = $state(initial.title ?? '');
	let original_title = $state(initial.original_title ?? '');
	let author = $state(initial.author ?? '');
	let isbn = $state(initial.isbn ?? '');
	let publisher = $state(initial.publisher ?? '');
	let original_pub_date = $state(initial.original_pub_date ?? '');
	let publishing_date = $state(initial.publishing_date ?? '');
	let edition_date = $state(initial.edition_date ?? '');
	let language = $state(initial.language ?? '');
	let original_language = $state(initial.original_language ?? '');
	let status: BookStatus = $state(initial.status ?? 'available');
	let notes = $state(initial.notes ?? '');
	let translator = $state(initial.translator ?? '');
	let tags = $state(initial.tags ?? '');

	function handleSubmit(e: Event) {
		e.preventDefault();
		onSubmit({
			title,
			original_title: original_title || null,
			author,
			isbn: isbn.trim() || null,
			publisher: publisher || null,
			original_pub_date: original_pub_date || null,
			publishing_date: publishing_date || null,
			edition_date: edition_date || null,
			language: language || null,
			original_language: original_language || null,
			status,
			notes: notes || null,
			translator: translator || null,
			tags: tags || null,
		});
	}
</script>

<form onsubmit={handleSubmit} class="book-form">
	<div class="form-row">
		<div class="field">
			<label for="title">{t('form.title')}</label>
			<input id="title" type="text" bind:value={title} required />
		</div>
		<div class="field">
			<label for="original_title">{t('form.originalTitle')}</label>
			<input id="original_title" type="text" bind:value={original_title} />
		</div>
	</div>

	<div class="form-row">
		<div class="field">
			<label for="author">{t('form.author')}</label>
			<input id="author" type="text" bind:value={author} required />
		</div>
		<div class="field">
			<label for="publisher">{t('form.publisher')}</label>
			<input id="publisher" type="text" bind:value={publisher} />
		</div>
	</div>

	<div class="form-row">
		<div class="field">
			<label for="isbn">{t('form.isbn')}</label>
			<input
				id="isbn"
				type="text"
				inputmode="numeric"
				autocomplete="off"
				bind:value={isbn}
				placeholder={t('form.isbnPlaceholder')}
			/>
		</div>
	</div>

	<div class="form-row triple">
		<div class="field">
			<label for="original_pub_date">{t('form.originalPub')}</label>
			<input id="original_pub_date" type="text" bind:value={original_pub_date} placeholder={t('form.originalPubPlaceholder')} />
		</div>
		<div class="field">
			<label for="publishing_date">{t('form.publishingDate')}</label>
			<input id="publishing_date" type="text" bind:value={publishing_date} placeholder={t('form.publishingDatePlaceholder')} />
		</div>
		<div class="field">
			<label for="edition_date">{t('form.editionDate')}</label>
			<input id="edition_date" type="text" bind:value={edition_date} placeholder={t('form.editionDatePlaceholder')} />
		</div>
	</div>

	<div class="form-row triple">
		<div class="field">
			<label for="language">{t('form.language')}</label>
			<input id="language" type="text" bind:value={language} placeholder={t('form.languagePlaceholder')} />
		</div>
		<div class="field">
			<label for="original_language">{t('form.originalLanguage')}</label>
			<input id="original_language" type="text" bind:value={original_language} placeholder={t('form.originalLanguagePlaceholder')} />
		</div>
		<div class="field">
			<label for="status">{t('form.status')}</label>
			<select id="status" bind:value={status}>
				<option value="available">{t('status.available')}</option>
				<option value="borrowed">{t('status.borrowed')}</option>
				<option value="archived">{t('status.archived')}</option>
			</select>
		</div>
	</div>

	<div class="form-row">
		<div class="field">
			<label for="translator">{t('form.translator')}</label>
			<input id="translator" type="text" bind:value={translator} />
		</div>
		<div class="field">
			<label for="tags">{t('form.tags')}</label>
			<TagInput id="tags" bind:value={tags} placeholder={t('form.tagsPlaceholder')} />
		</div>
	</div>

	<div class="field">
		<label for="notes">{t('form.notes')}</label>
		<textarea id="notes" bind:value={notes} placeholder={t('form.notesPlaceholder')}></textarea>
	</div>

	<div class="form-actions">
		{#if onCancel}
			<button type="button" onclick={onCancel}>{t('common.cancel')}</button>
		{/if}
		<button type="submit" class="primary">{submitLabel ?? t('form.save')}</button>
	</div>
</form>

<style>
	.book-form {
		display: flex;
		flex-direction: column;
		gap: 1rem;
	}

	.form-row {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 1rem;
	}

	.form-row.triple {
		grid-template-columns: 1fr 1fr 1fr;
	}

	.field {
		display: flex;
		flex-direction: column;
	}

	.form-actions {
		display: flex;
		gap: 0.75rem;
		justify-content: flex-end;
		padding-top: 0.5rem;
	}

	@media (max-width: 640px) {
		.form-row, .form-row.triple {
			grid-template-columns: 1fr;
		}
	}
</style>
