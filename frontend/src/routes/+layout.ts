// The app renders entirely in the browser: every page loads its data from
// /api on mount. Turning SSR off lets the desktop build (adapter-static with
// an index.html fallback) serve any route, and changes nothing for Docker.
import { initBackend } from '$lib/api';

export const ssr = false;

// In the Android app the "backend" is a database on the phone: open it before
// any page asks for data. For the server-backed builds this does nothing.
export const load = async () => {
	await initBackend();
};
