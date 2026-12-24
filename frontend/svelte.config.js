import nodeAdapter from '@sveltejs/adapter-node';
import staticAdapter from '@sveltejs/adapter-static';

// BABEL_TARGET picks the build:
// - unset: the Node server used by Docker;
// - desktop: a static single-page app that the FastAPI backend serves inside
//   the macOS app (see desktop/);
// - android: a static single-page app for the Capacitor shell (android/). It
//   has no server: `$backend` is the TypeScript copy of the backend that
//   runs on the phone (src/lib/backend/local).
const target = process.env.BABEL_TARGET;
const desktop = target === 'desktop';
const android = target === 'android';

/** @type {import('@sveltejs/kit').Config} */
const config = {
	compilerOptions: {
		// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
		runes: ({ filename }) => (filename.split(/[/\\]/).includes('node_modules') ? undefined : true)
	},
	kit: {
		adapter: android
			? staticAdapter({ pages: 'build-android', assets: 'build-android', fallback: 'index.html' })
			: desktop
				? staticAdapter({ fallback: 'index.html' })
				: nodeAdapter(),
		alias: {
			$backend: android ? 'src/lib/backend/local/index.ts' : 'src/lib/backend/http.ts'
		},
		csrf: {
			// ORIGIN (docker-compose.yml) is http://localhost:3000. Also accept the other
			// addresses of this machine, e.g. http://0.0.0.0:3000 from the "Listening on"
			// log line; otherwise uploads from them fail with a 403.
			trustedOrigins: ['http://0.0.0.0:3000', 'http://127.0.0.1:3000', 'http://[::1]:3000']
		}
	}
};

export default config;
