import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
	appId: 'app.babel.library',
	appName: 'Babel',
	// The static build of the app made with BABEL_TARGET=android (svelte.config.js).
	webDir: 'build-android',
	android: {
		allowMixedContent: false
	}
};

export default config;
