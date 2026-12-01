import type { Handle } from '@sveltejs/kit';

const API_URL = process.env.API_URL || 'http://localhost:8000';

export const handle: Handle = async ({ event, resolve }) => {
	const { pathname } = event.url;

	if (pathname.startsWith('/api') || pathname.startsWith('/uploads')) {
		const targetUrl = `${API_URL}${pathname}${event.url.search}`;
		const headers = new Headers(event.request.headers);
		headers.delete('host');
		// Hop-by-hop headers describe the client's connection to this server, not
		// the proxied request. Node's fetch rejects several of them outright
		// (e.g. curl sends `Expect: 100-continue` for uploads over 1 MB).
		for (const name of ['expect', 'connection', 'keep-alive', 'transfer-encoding', 'upgrade']) {
			headers.delete(name);
		}

		const response = await fetch(targetUrl, {
			method: event.request.method,
			headers,
			body: event.request.method !== 'GET' && event.request.method !== 'HEAD'
				? await event.request.arrayBuffer()
				: undefined,
			// @ts-expect-error duplex needed for streaming request bodies
			duplex: 'half'
		});

		return new Response(response.body, {
			status: response.status,
			statusText: response.statusText,
			headers: response.headers
		});
	}

	return resolve(event);
};
