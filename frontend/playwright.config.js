import { randomUUID } from 'node:crypto';
import path from 'node:path';

import { defineConfig } from '@playwright/test';

const API = 'http://127.0.0.1:8001';
const WEB = 'http://127.0.0.1:5174';
const BACKEND = path.resolve(import.meta.dirname, '../backend');
const PYTHON = path.join(BACKEND, process.platform === 'win32' ? '.venv/Scripts/python' : '.venv/bin/python');
const RESULTS = 'e2e/.results';

// A new password for each run. The API gets it, and so does the process that runs the test.
process.env.E2E_PASSWORD ??= randomUUID();

/** Ports of its own, so the application you work with can keep running. */
export default defineConfig({
  testDir: 'e2e',
  // Vitest looks for ".test" and ".spec", so neither of the two runs the other's tests.
  testMatch: '*.e2e.js',
  outputDir: `${RESULTS}/failures`,
  timeout: 120_000,
  expect: { timeout: 10_000 },
  forbidOnly: true,
  use: {
    baseURL: WEB,
    // The browser that Windows brings along. "chrome" works as well, if it is installed.
    channel: process.env.E2E_BROWSER ?? 'msedge',
    locale: 'en-IN',
    timezoneId: 'Asia/Kolkata',
  },
  webServer: [
    {
      name: 'API',
      command: `"${PYTHON}" scripts/serve_e2e.py`,
      cwd: BACKEND,
      url: `${API}/api/health`,
      timeout: 120_000,
    },
    {
      name: 'Web',
      // What people get in the end, not the development server.
      command:
        `npx vite build --logLevel error --outDir ${RESULTS}/web --emptyOutDir && ` +
        `npx vite preview --host 127.0.0.1 --port 5174 --strictPort --outDir ${RESULTS}/web`,
      env: { API_PROXY_TARGET: API },
      url: WEB,
      timeout: 120_000,
    },
  ],
});
