import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [sveltekit()],
	define: {
		// 'android' in the Android app build; see src/lib/platform.ts.
		__BABEL_TARGET__: JSON.stringify(process.env.BABEL_TARGET ?? 'web')
	},
	test: {
		include: ['src/**/*.test.ts']
	},
	server: {
		proxy: {
			'/api': 'http://localhost:8000',
			'/uploads': 'http://localhost:8000'
		}
	}
});
