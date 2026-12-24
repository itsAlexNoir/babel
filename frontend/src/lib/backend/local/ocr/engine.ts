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

/** Decode through an <img>: the browser's most tolerant decoder; it applies EXIF rotation too. */
function decodeWithImg(blob: Blob): Promise<HTMLImageElement> {
	return new Promise((resolve, reject) => {
		const url = URL.createObjectURL(blob);
		const img = new Image();
		img.onload = () => {
			URL.revokeObjectURL(url);
			resolve(img);
		};
		img.onerror = () => {
			URL.revokeObjectURL(url);
			reject(new Error('img decode failed'));
		};
		img.src = url;
	});
}

type Decoded = { source: CanvasImageSource; width: number; height: number; close?: () => void };

async function decode(file: File): Promise<Decoded> {
	// A picked gallery photo is a File backed by an Android content:// URI, which the
	// WebView reads lazily. Copy it into memory once so every decoder below gets plain bytes.
	const blob = new Blob([await file.arrayBuffer()], { type: file.type || 'image/jpeg' });
	const errors: string[] = [];
	// EXIF rotation is applied, like ImageOps.exif_transpose in the Python version.
	try {
		const b = await createImageBitmap(blob, { imageOrientation: 'from-image' });
		return { source: b, width: b.width, height: b.height, close: () => b.close() };
	} catch (e) {
		errors.push(`createImageBitmap: ${e}`);
	}
	try {
		const img = await decodeWithImg(blob);
		return { source: img, width: img.naturalWidth, height: img.naturalHeight };
	} catch (e) {
		errors.push(`img: ${e}`);
	}
	throw new Error(errors.join('; '));
}

async function toCanvas(file: File): Promise<HTMLCanvasElement> {
	const image = await decode(file);
	const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height));
	const canvas = document.createElement('canvas');
	canvas.width = Math.round(image.width * scale);
	canvas.height = Math.round(image.height * scale);
	const ctx = canvas.getContext('2d');
	if (!ctx) throw new Error(`no 2d context for ${canvas.width}x${canvas.height} canvas`);
	ctx.fillStyle = '#fff';
	ctx.fillRect(0, 0, canvas.width, canvas.height);
	ctx.drawImage(image.source, 0, 0, canvas.width, canvas.height);
	image.close?.();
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
		} catch (e) {
			// Keep the browser's own reason in the message: it is the only clue a release build gives.
			const reason = e instanceof Error ? e.message : String(e);
			console.error('[ocr] could not read', file.name, file.type, file.size, reason);
			const err = apiError(400, 'ocr_unreadable', { filename: file.name });
			err.message += ` [${file.type || 'no type'}, ${file.size} B: ${reason}]`;
			throw err;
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
