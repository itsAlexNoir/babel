/**
 * The bridge the macOS app (desktop/, backend/app/desktop.py) exposes to the
 * page through pywebview. It is absent in a normal browser.
 */
interface DesktopApi {
	/** Fetch `path` from the backend, ask where to save it, write it. Returns the saved path, or null if cancelled. */
	save_download(path: string): Promise<string | null>;
}

declare global {
	interface Window {
		pywebview?: { api: DesktopApi };
	}
}

/**
 * Download a file the backend serves as an attachment (export, backup).
 * The app's web view cannot follow a download link, so there the backend
 * fetches the file and shows a native Save dialog instead.
 * Returns the saved path in the desktop app, or null if cancelled or in a browser.
 */
export async function download(path: string): Promise<string | null> {
	const desktop = window.pywebview?.api;
	if (desktop) return desktop.save_download(path);
	window.open(path, '_blank');
	return null;
}
