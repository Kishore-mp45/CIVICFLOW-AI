import { defineConfig } from '@playwright/test'

// Browser journeys against the test server: scripted AI, and the TEST database, which is
// rebuilt at the start of every run. Run with: npm run test:e2e
export default defineConfig({
  testDir: './tests/e2e',
  testMatch: '*.e2e.js',
  outputDir: './test-results',
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:5190',
    // The Edge that is already installed, so no browser is downloaded.
    channel: process.env.E2E_BROWSER_CHANNEL || 'msedge',
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: 'uv run python -m tests.e2e_server --port 8010 --web-origin http://localhost:5190',
      cwd: '../backend',
      url: 'http://127.0.0.1:8010/api/v1/health',
      timeout: 120_000,
    },
    {
      command: 'npm run dev -- --port 5190',
      url: 'http://localhost:5190',
      env: { API_PROXY_TARGET: 'http://127.0.0.1:8010' },
    },
  ],
})
