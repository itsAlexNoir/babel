// Port of backend/app/isbn.py. Keep the two in step (tests: ocr/parity.test.ts).
import { apiError } from '../errors';

const ISBN_TEXT_RE =
	/\bI\.?S\.?B\.?N\.?(?:-1[03])?\s*:?\s*([0-9Xx][0-9Xx\s\-‐–]{8,20}[0-9Xx])/gi;

/** Strip hyphens and spaces; keep digits and a final X (uppercased). */
export function normalizeIsbn(value: string): string {
	return value.toUpperCase().replace(/[^0-9X]/g, '');
}

/** Check an already-normalized ISBN-10 or ISBN-13. */
export function isValidIsbn(isbn: string): boolean {
	if (isbn.length === 10 && /^\d{9}[\dX]$/.test(isbn)) {
		let total = 0;
		for (let i = 0; i < 10; i++) total += (10 - i) * (isbn[i] === 'X' ? 10 : Number(isbn[i]));
		return total % 11 === 0;
	}
	if (isbn.length === 13 && /^\d{13}$/.test(isbn)) {
		let total = 0;
		for (let i = 0; i < 13; i++) total += (i % 2 === 0 ? 1 : 3) * Number(isbn[i]);
		return total % 10 === 0;
	}
	return false;
}

/** Normalize and validate user input. Empty -> null; invalid -> an API error. */
export function cleanIsbn(value: string | null | undefined): string | null {
	if (value == null || !value.trim()) return null;
	const isbn = normalizeIsbn(value);
	if (!isValidIsbn(isbn)) throw apiError(422, 'invalid_isbn', { value });
	return isbn;
}

/** Return the first valid ISBN that follows an 'ISBN' label in free text. */
export function findIsbn(text: string): string | null {
	for (const match of text.matchAll(ISBN_TEXT_RE)) {
		const candidate = normalizeIsbn(match[1]);
		// A label can be followed by both ISBN-13 and more digits; try 13 then 10.
		for (const length of [13, 10]) {
			if (isValidIsbn(candidate.slice(0, length))) return candidate.slice(0, length);
		}
	}
	return null;
}

/** If a search query looks like (part of) an ISBN, return it normalized. */
export function isbnSearchTerm(search: string): string | null {
	const term = search.trim().replace(/^ISBN(?:-1[03])?\s*:?\s*/i, '');
	if (/^[\d\s\-Xx]{5,}$/.test(term)) return normalizeIsbn(term);
	return null;
}
