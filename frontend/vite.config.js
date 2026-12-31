import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { loadEnv } from 'vite';
import { defineConfig } from 'vitest/config';

export default defineConfig(({ mode }) => {
  // This runs in Node only. The browser never sees API_PROXY_TARGET.
  const env = loadEnv(mode, import.meta.dirname, 'API_');

  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8000',
      },
    },
    build: {
      rolldownOptions: {
        output: {
          // Libraries get their own file. They change less often, so browsers can keep it longer.
          // Whatever only the charts need is loaded with the first chart.
          codeSplitting: { groups: [{ name: 'libraries', test: /node_modules/, entriesAware: true }] },
        },
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: './src/setupTests.js',
      // The first test with a chart loads the chart library, which takes a while on a busy PC.
      testTimeout: 60000,
    },
  };
});
