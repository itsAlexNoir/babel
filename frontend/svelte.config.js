import nodeAdapter from '@sveltejs/adapter-node';
import staticAdapter from '@sveltejs/adapter-static';

// BABEL_TARGET=desktop builds a static single-page app that the FastAPI
// backend serves inside the macOS app (see desktop/). The default build is
// the Node server used by Docker.
const desktop = process.env.BABEL_TARGET === 'desktop';

/** @type {import('@sveltejs/kit').Config} */
const config = {
	compilerOptions: {
		// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
		runes: ({ filename }) => (filename.split(/[/\\]/).includes('node_modules') ? undefined : true)
	},
	kit: {
		adapter: desktop ? staticAdapter({ fallback: 'index.html' }) : nodeAdapter(),
		csrf: {
			// ORIGIN (docker-compose.yml) is http://localhost:3000. Also accept the other
			// addresses of this machine, e.g. http://0.0.0.0:3000 from the "Listening on"
			// log line; otherwise uploads from them fail with a 403.
			trustedOrigins: ['http://0.0.0.0:3000', 'http://127.0.0.1:3000', 'http://[::1]:3000']
		}
	}
};

export default config;
