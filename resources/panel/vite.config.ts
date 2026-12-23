/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';

// shieldon.py: test/apidocs.test.tsx reads the PHP package's REST API
// document from ../../docs/3.x/openapi.json, which is not in this
// repository; the same file, copied from UPSTREAM, is in
// ../panel-fixtures. This points the test there, and fails when the test
// no longer reads that path, so a change upstream is not missed.
const PHP_REST_DOCUMENT = "'../../docs/3.x/openapi.json'";
const PORT_REST_DOCUMENT = "'../panel-fixtures/rest-openapi.json'";

function portFixtures(): Plugin {
  return {
    name: 'shieldon-py-fixtures',
    enforce: 'pre',
    transform(code, id) {
      if (!id.endsWith('/test/apidocs.test.tsx')) {
        return null;
      }

      if (!code.includes(PHP_REST_DOCUMENT)) {
        throw new Error(`test/apidocs.test.tsx no longer reads ${PHP_REST_DOCUMENT}: update vite.config.ts.`);
      }

      return code.replaceAll(PHP_REST_DOCUMENT, PORT_REST_DOCUMENT);
    },
  };
}

// The panel is built into the Python package, src/shieldon/panel/static,
// which the wheel ships and the panel serves under {panel path}/static.
// The shell reads manifest.json to find the entry; relative URLs let the
// files work under any path the app serves them from. (shieldon.py: the
// PHP package builds into ../../public; see PANEL.md.)
export default defineConfig({
  plugins: [react(), tailwindcss(), portFixtures()],
  base: './',
  build: {
    outDir: fileURLToPath(new URL('../../src/shieldon/panel/static', import.meta.url)),
    emptyOutDir: true,
    manifest: 'manifest.json',
    rolldownOptions: {
      input: 'src/main.tsx',
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./test/setup.ts'],
    css: false,
    restoreMocks: true,
    coverage: {
      provider: 'v8',
      // shieldon.py: the panel's own code only. The PHP package also covers
      // its CAPTCHA scripts and the honeypot's Vite plugin here, whose tests
      // this copy leaves out (see PANEL.md).
      include: ['src/**'],
      reporter: ['text', 'html', 'lcov'],
      reportsDirectory: './coverage',
      thresholds: {
        statements: 100,
        branches: 100,
        functions: 100,
        lines: 100,
      },
    },
  },
});
