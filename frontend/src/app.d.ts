// See https://svelte.dev/docs/kit/types#app.d.ts
// for information about these interfaces
declare global {
	namespace App {
		// interface Error {}
		// interface Locals {}
		// interface PageData {}
		// interface PageState {}
		// interface Platform {}
	}
}

declare global {
	/** Set by vite.config.ts from BABEL_TARGET: 'android', 'desktop' or 'web'. */
	const __BABEL_TARGET__: string;
}

export {};
