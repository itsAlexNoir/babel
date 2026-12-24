// Port of backend/app/services/cover_service.py. Requests go through the
// native HTTP client (CapacitorHttp), which has no cross-origin limits.
import { CapacitorHttp } from '@capacitor/core';
import { fromBase64 } from './covers';

const TIMEOUT = 15000;
/** Open Library answers a missing cover with a 1x1 pixel image. */
const MIN_BYTES = 1000;

async function getImage(url: string, params: Record<string, string> = {}): Promise<ArrayBuffer | null> {
	const res = await CapacitorHttp.get({
		url,
		params,
		responseType: 'blob',
		connectTimeout: TIMEOUT,
		readTimeout: TIMEOUT
	});
	if (res.status !== 200 || typeof res.data !== 'string') return null;
	const bytes = fromBase64(res.data);
	return bytes.byteLength >= MIN_BYTES ? bytes : null;
}

/** A book's cover from Open Library: by ISBN first (exact edition), then by title and author. */
export async function fetchCoverFromOpenLibrary(
	title: string,
	author: string,
	isbn: string | null
): Promise<ArrayBuffer | null> {
	if (isbn) {
		// default=false makes Open Library return 404 instead of a blank image.
		const byIsbn = await getImage(`https://covers.openlibrary.org/b/isbn/${isbn}-M.jpg`, { default: 'false' });
		if (byIsbn) return byIsbn;
	}

	const search = await CapacitorHttp.get({
		url: 'https://openlibrary.org/search.json',
		params: { title, author, limit: '1' },
		connectTimeout: TIMEOUT,
		readTimeout: TIMEOUT
	});
	if (search.status !== 200) return null;
	const body = typeof search.data === 'string' ? JSON.parse(search.data) : search.data;
	const coverId = body?.docs?.[0]?.cover_i;
	if (!coverId) return null;
	return getImage(`https://covers.openlibrary.org/b/id/${coverId}-M.jpg`);
}
