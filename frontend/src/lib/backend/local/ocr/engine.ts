// Text recognition on the phone: tesseract.js (the same Tesseract engine and
// languages as the desktop's Python version), with its worker, WASM core and
// language data bundled in the app (static/tesseract, copied by
// scripts/copy-ocr-assets.mjs), so scanning works with no network.
import type { OCRResult } from '../../../types';
import { apiError } from '../../errors';
import { mergeTexts } from './parser';

const OCR_LANGS = ['spa', 'eng']; // same as OCR_LANG = "spa+eng" in ocr_service.py
/** Phone photos are 12 MP or more; this is plenty for reading a page and keeps it quick. */
const MAX_SIDE = 2600;

async function toCanvas(file: File): Promise<HTMLCanvasElement> {
	// EXIF rotation is applied, like ImageOps.exif_transpose in the Python version.
	const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
	const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
	const canvas = document.createElement('canvas');
	canvas.width = Math.round(bitmap.width * scale);
	canvas.height = Math.round(bitmap.height * scale);
	const ctx = canvas.getContext('2d')!;
	ctx.fillStyle = '#fff';
	ctx.fillRect(0, 0, canvas.width, canvas.height);
	ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
	bitmap.close();
	return canvas;
}

export async function extract(files: File[]): Promise<OCRResult> {
	if (!files.length) throw apiError(400, 'ocr_no_files');

	const canvases: HTMLCanvasElement[] = [];
	for (const file of files) {
		if (file.type && !file.type.startsWith('image/')) {
			throw apiError(400, 'ocr_not_image', { filename: file.name });
		}
		try {
			canvases.push(await toCanvas(file));
		} catch {
			throw apiError(400, 'ocr_unreadable', { filename: file.name });
		}
	}

	const { createWorker, OEM } = await import('tesseract.js');
	const worker = await createWorker(OCR_LANGS, OEM.LSTM_ONLY, {
		workerPath: '/tesseract/worker.min.js',
		corePath: '/tesseract',
		langPath: '/tesseract/lang',
		cacheMethod: 'none',
		gzip: false, // the language files are bundled uncompressed (see scripts/copy-ocr-assets.mjs)
		// Shows in `adb logcat` for debug builds: where a slow or failed scan got to.
		logger: (m) => console.log('[ocr]', m.status, Math.round((m.progress ?? 0) * 100) + '%'),
		errorHandler: (e) => console.error('[ocr] worker error', e)
	});
	try {
		const texts: string[] = [];
		for (const canvas of canvases) {
			const { data } = await worker.recognize(canvas);
			texts.push(data.text);
		}
		return mergeTexts(texts);
	} catch (e) {
		if (e instanceof Error && /^\d{3}: /.test(e.message)) throw e;
		throw apiError(500, 'ocr_failed');
	} finally {
		// The worker holds a few hundred MB of memory: free it between scans.
		await worker.terminate();
	}
}
