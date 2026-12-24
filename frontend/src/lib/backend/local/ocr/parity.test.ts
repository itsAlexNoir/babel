// The Android OCR parser is a port of the Python one. fixtures.json holds the
// Python answers (backend/tools/gen_ocr_fixtures.py); these tests require the
// port to give exactly the same ones.
import { describe, expect, it } from 'vitest';
import fixtures from './fixtures.json';
import { cleanIsbn, findIsbn, isbnSearchTerm, isValidIsbn } from '../isbn';
import {
	detectLanguage,
	fold,
	isCopyrightPage,
	mergeTexts,
	parseBookData,
	sequenceRatio
} from './parser';

describe('OCR parser matches the Python parser', () => {
	for (const c of fixtures.cases) {
		it(`parses ${c.name}`, () => {
			expect(parseBookData(c.text)).toEqual(c.parsed);
		});
		it(`classifies ${c.name}`, () => {
			expect(isCopyrightPage(c.text)).toBe(c.is_copyright);
			expect(detectLanguage(c.text)).toBe(c.language);
			expect(fold(c.text)).toBe(c.fold);
		});
	}

	for (const c of fixtures.combos) {
		it(`merges ${c.name}`, () => {
			expect(mergeTexts(c.texts)).toEqual(c.merged);
		});
	}

	for (const r of fixtures.ratios) {
		it(`ratio(${JSON.stringify(r.a)}, ${JSON.stringify(r.b)})`, () => {
			expect(sequenceRatio(r.a, r.b)).toBeCloseTo(r.ratio, 10);
		});
	}
});

describe('ISBN helpers match the Python ones', () => {
	for (const c of fixtures.isbn.clean) {
		it(`cleans ${JSON.stringify(c.input)}`, () => {
			if ('ok' in c.result) expect(cleanIsbn(c.input)).toBe(c.result.ok);
			else expect(() => cleanIsbn(c.input)).toThrow();
		});
	}
	for (const c of fixtures.isbn.valid) {
		it(`validates ${JSON.stringify(c.input)}`, () => {
			expect(isValidIsbn(c.input)).toBe(c.result);
		});
	}
	for (const c of fixtures.isbn.find) {
		it(`finds an ISBN in text (${c.input.slice(0, 20).replace(/\n/g, ' ')})`, () => {
			expect(findIsbn(c.input)).toBe(c.result);
		});
	}
	for (const c of fixtures.isbn.search) {
		it(`reads search ${JSON.stringify(c.input)}`, () => {
			expect(isbnSearchTerm(c.input)).toBe(c.result);
		});
	}
});
