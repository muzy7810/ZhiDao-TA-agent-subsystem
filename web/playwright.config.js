import { defineConfig } from '@playwright/test'

const python = process.env.ZHIDAO_BROWSER_PYTHON || 'python'
export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 60_000,
  use: {
    baseURL: 'http://127.0.0.1:15179',
    channel: process.env.ZHIDAO_BROWSER_CHANNEL || undefined,
    trace: 'retain-on-failure',
    actionTimeout: 8000,
  },
  webServer: [
    {
      command: '"' + python + '" -X utf8 ../api/scripts/serve_browser_fixture.py',
      url: 'http://127.0.0.1:18099/health',
      reuseExistingServer: false,
      timeout: 45_000,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 15179 --strictPort',
      env: { ZHIDAO_DEV_API_ORIGIN: 'http://127.0.0.1:18099' },
      url: 'http://127.0.0.1:15179/login',
      reuseExistingServer: false,
      timeout: 45_000,
    },
  ],
})
