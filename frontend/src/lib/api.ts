// The pages talk to the backend only through this module. `$backend` is
// chosen at build time (svelte.config.js): the FastAPI server, or, in the
// Android app, the same logic running on the phone.
export { api, coverUrl, download, initBackend, initSyncListener } from '$backend';
export { errorMessage } from './backend/errors';
