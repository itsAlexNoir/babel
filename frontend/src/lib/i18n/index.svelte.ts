import { en, type MessageKey } from './en';
import { es } from './es';

export type Locale = 'en' | 'es';
export type { MessageKey };

const dictionaries: Record<Locale, Record<MessageKey, string>> = { en, es };
const STORAGE_KEY = 'babel-locale';

/** A saved choice wins; otherwise Spanish if the browser/OS prefers it, else English. */
function detect(): Locale {
	if (typeof window === 'undefined') return 'en';
	try {
		const stored = localStorage.getItem(STORAGE_KEY);
		if (stored === 'en' || stored === 'es') return stored;
	} catch {
		/* storage unavailable */
	}
	const prefs = navigator.languages?.length ? navigator.languages : [navigator.language];
	for (const p of prefs) {
		const base = p.toLowerCase().split('-')[0];
		if (base === 'es') return 'es';
		if (base === 'en') return 'en';
	}
	return 'en';
}

let current = $state<Locale>(detect());

if (typeof document !== 'undefined') document.documentElement.lang = current;

export const i18n = {
	get locale(): Locale {
		return current;
	},
	set(locale: Locale) {
		current = locale;
		try {
			localStorage.setItem(STORAGE_KEY, locale);
		} catch {
			/* storage unavailable */
		}
		document.documentElement.lang = locale;
	}
};

function interpolate(text: string, params?: Record<string, string | number>): string {
	if (!params) return text;
	return text.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));
}

/** Translate `key`, filling `{name}` placeholders. Reactive: re-evaluates when the locale changes. */
export function t(key: MessageKey, params?: Record<string, string | number>): string {
	return interpolate(dictionaries[current][key] ?? dictionaries.en[key] ?? key, params);
}

/** Plural form: looks up `<key>_one` / `<key>_other` and always passes `count`. */
export function tn(base: string, count: number, params?: Record<string, string | number>): string {
	const form = new Intl.PluralRules(current).select(count) === 'one' ? 'one' : 'other';
	return t(`${base}_${form}` as MessageKey, { count: fmtNumber(count), ...params });
}

export function fmtNumber(n: number): string {
	return new Intl.NumberFormat(current).format(n);
}

/** e.g. "23 dic 2026" / "Dec 23, 2026" — follows the app language, not the OS. */
export function fmtDate(iso: string): string {
	return new Date(iso).toLocaleDateString(current, { year: 'numeric', month: 'short', day: 'numeric' });
}

/** e.g. "23 dic 2026, 14:07" — for moments such as the last sync. */
export function fmtDateTime(iso: string): string {
	return new Date(iso).toLocaleString(current, {
		year: 'numeric',
		month: 'short',
		day: 'numeric',
		hour: '2-digit',
		minute: '2-digit'
	});
}

// --- Free-text `language` field ---------------------------------------------
// The stored value is the user's own text ("Spanish", "Inglés"…). Display maps
// well-known names to the active language; anything else is shown as stored.

const LANGUAGE_ALIASES: Record<string, string[]> = {
	en: ['english', 'ingles', 'en', 'eng'],
	es: ['spanish', 'espanol', 'castellano', 'es', 'spa'],
	fr: ['french', 'frances', 'francais', 'fr', 'fra'],
	de: ['german', 'aleman', 'deutsch', 'de', 'deu'],
	it: ['italian', 'italiano', 'it', 'ita'],
	pt: ['portuguese', 'portugues', 'pt', 'por'],
	ca: ['catalan', 'catala', 'ca', 'cat'],
	la: ['latin', 'la', 'lat'],
	el: ['greek', 'griego', 'el', 'ell'],
	ru: ['russian', 'ruso', 'ru', 'rus'],
	ja: ['japanese', 'japones', 'ja', 'jpn'],
	zh: ['chinese', 'chino', 'zh', 'zho'],
	ar: ['arabic', 'arabe', 'ar', 'ara'],
	gl: ['galician', 'gallego', 'galego', 'gl', 'glg'],
	eu: ['basque', 'euskera', 'vasco', 'eu', 'eus']
};

const ALIAS_TO_CODE = new Map<string, string>(
	Object.entries(LANGUAGE_ALIASES).flatMap(([code, aliases]) => aliases.map((a) => [a, code] as const))
);

function normalize(s: string): string {
	return s
		.normalize('NFD')
		.replace(/[\u0300-\u036f]/g, '')
		.trim()
		.toLowerCase();
}

/** Stable key for grouping/filtering: the ISO-ish code if known, else the trimmed text. */
export function langKey(value: string): string {
	return ALIAS_TO_CODE.get(normalize(value)) ?? value.trim();
}

/** Display name of a stored language value in the active language. */
export function langLabel(value: string): string {
	const key = langKey(value);
	const name = `lang.name.${key}` as MessageKey;
	return name in en ? t(name) : value;
}
