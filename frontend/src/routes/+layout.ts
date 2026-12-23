// The app renders entirely in the browser: every page loads its data from
// /api on mount. Turning SSR off lets the desktop build (adapter-static with
// an index.html fallback) serve any route, and changes nothing for Docker.
export const ssr = false;
