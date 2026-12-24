// Cover pictures on the phone: files in the app's data folder, named by the
// SHA-256 of their content, like on the desktop (backend/app/services/covers.py).
import { Capacitor } from '@capacitor/core';
import { Directory, Filesystem } from '@capacitor/filesystem';

const FOLDER = 'covers';
export const COVER_NAME_RE = /^[0-9a-f]{64}\.(jpg|png|webp)$/;

let baseUri = '';

/** Create the folder and learn where it is, so coverUrl() can answer synchronously. */
export async function initCovers(): Promise<void> {
	await Filesystem.mkdir({ path: FOLDER, directory: Directory.Data, recursive: true }).catch(() => {});
	const { uri } = await Filesystem.getUri({ path: FOLDER, directory: Directory.Data });
	baseUri = uri.replace(/\/$/, '').replace(/\/covers$/, '');
}

/** The address the web view can load a stored cover from. */
export function coverUrl(path: string): string {
	return Capacitor.convertFileSrc(`${baseUri}/${path}`);
}

export function toBase64(bytes: ArrayBuffer): string {
	const view = new Uint8Array(bytes);
	let binary = '';
	const chunk = 0x8000;
	for (let i = 0; i < view.length; i += chunk) {
		binary += String.fromCharCode(...view.subarray(i, i + chunk));
	}
	return btoa(binary);
}

export function fromBase64(data: string): ArrayBuffer {
	const binary = atob(data);
	const bytes = new Uint8Array(binary.length);
	for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
	return bytes.buffer;
}

export async function sha256Hex(bytes: ArrayBuffer): Promise<string> {
	const digest = await crypto.subtle.digest('SHA-256', bytes);
	return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function sniffExt(bytes: ArrayBuffer): 'jpg' | 'png' | 'webp' {
	const b = new Uint8Array(bytes.slice(0, 12));
	if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return 'png';
	const tag = String.fromCharCode(...b);
	if (tag.startsWith('RIFF') && tag.slice(8, 12) === 'WEBP') return 'webp';
	return 'jpg';
}

/** Save picture bytes under their hash name; returns the path to store on the book. */
export async function storeCover(bytes: ArrayBuffer): Promise<string> {
	const name = `${await sha256Hex(bytes)}.${sniffExt(bytes)}`;
	await writeCover(name, bytes);
	return `${FOLDER}/${name}`;
}

export async function writeCover(name: string, bytes: ArrayBuffer): Promise<void> {
	await Filesystem.writeFile({
		path: `${FOLDER}/${name}`,
		data: toBase64(bytes),
		directory: Directory.Data,
		recursive: true
	});
}

export async function readCover(name: string): Promise<ArrayBuffer> {
	const { data } = await Filesystem.readFile({ path: `${FOLDER}/${name}`, directory: Directory.Data });
	return fromBase64(typeof data === 'string' ? data : await (data as Blob).text());
}

/** Names (``<sha256>.<ext>``) of the covers stored on this phone. */
export async function listCovers(): Promise<string[]> {
	try {
		const { files } = await Filesystem.readdir({ path: FOLDER, directory: Directory.Data });
		return files.map((f) => f.name).filter((n) => COVER_NAME_RE.test(n));
	} catch {
		return [];
	}
}

const MAX_SIDE = 1600;
const KEEP_AS_IS_BYTES = 1_500_000;

/**
 * Read a picked photo. Big camera photos are shrunk to a JPEG of at most
 * 1600 px, so covers stay small and sync quickly; the EXIF rotation is applied.
 */
export async function prepareCover(file: Blob): Promise<ArrayBuffer> {
	const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
	const longest = Math.max(bitmap.width, bitmap.height);
	if (file.size <= KEEP_AS_IS_BYTES && longest <= MAX_SIDE) {
		bitmap.close();
		return file.arrayBuffer();
	}
	const scale = Math.min(1, MAX_SIDE / longest);
	const canvas = document.createElement('canvas');
	canvas.width = Math.round(bitmap.width * scale);
	canvas.height = Math.round(bitmap.height * scale);
	canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
	bitmap.close();
	const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85));
	if (!blob) return file.arrayBuffer();
	return blob.arrayBuffer();
}
