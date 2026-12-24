// Copies what tesseract.js needs to read text with no network into
// static/tesseract/: its worker, the WASM core, and the Spanish and English
// language data. Run by the Android build (mobile/build-apk.sh);
// the files are large, so they are not committed.
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const modules = join(root, 'node_modules');
const out = join(root, 'static', 'tesseract');

rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, 'lang'), { recursive: true });

cpSync(join(modules, 'tesseract.js/dist/worker.min.js'), join(out, 'worker.min.js'));
// All three LSTM cores: the worker picks the one this phone's WebView supports.
for (const core of ['relaxedsimd-lstm', 'simd-lstm', 'lstm']) {
	cpSync(
		join(modules, `tesseract.js-core/tesseract-core-${core}.wasm.js`),
		join(out, `tesseract-core-${core}.wasm.js`)
	);
}
// Stored uncompressed on purpose: Android's asset packaging unzips every *.gz file
// and drops the extension, so a ".gz" URL would be a 404 inside the app. The APK
// compresses its contents anyway.
for (const lang of ['spa', 'eng']) {
	const gz = readFileSync(
		join(modules, `@tesseract.js-data/${lang}/4.0.0_best_int/${lang}.traineddata.gz`)
	);
	writeFileSync(join(out, 'lang', `${lang}.traineddata`), gunzipSync(gz));
}
console.log('OCR assets copied to static/tesseract');
