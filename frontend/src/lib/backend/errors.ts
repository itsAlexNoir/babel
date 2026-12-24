import { en } from '../i18n/en';
import { t, type MessageKey } from '../i18n/index.svelte';

/** Translate an API error code (see backend/app/errors.py); unknown codes are shown as sent. */
export function fromCode(code: string, params: Record<string, string> = {}): string {
	const key = `error.${code}`;
	return key in en ? t(key as MessageKey, params) : code;
}

/** Plain-string details: "code" or "code|value" (validators), else free text. */
export function fromString(text: string): string {
	const m = /^([a-z][a-z_]*)(?:\|(.*))?$/s.exec(text);
	return m ? fromCode(m[1], { value: m[2] ?? '' }) : text;
}

/** Pull a readable, translated message out of a FastAPI error body. */
export function errorDetail(body: string): string {
	try {
		const { detail } = JSON.parse(body);
		if (typeof detail === 'string') return fromString(detail);
		if (detail && typeof detail === 'object' && !Array.isArray(detail) && typeof detail.code === 'string') {
			const { code, ...params } = detail;
			return fromCode(code, params);
		}
		if (Array.isArray(detail)) {
			return detail
				.map((d) => fromString(String(d.msg ?? '').replace(/^Value error, /, '')))
				.join('; ');
		}
	} catch {
		/* not JSON */
	}
	return body;
}

export function errorMessage(e: unknown): string {
	const msg = e instanceof Error ? e.message : String(e);
	return msg.replace(/^\d{3}: /, '');
}

/** An error shaped like the ones the HTTP backend produces ("404: message"), for the local backend. */
export function apiError(status: number, code: string, params: Record<string, string> = {}): Error {
	return new Error(`${status}: ${fromCode(code, params)}`);
}
