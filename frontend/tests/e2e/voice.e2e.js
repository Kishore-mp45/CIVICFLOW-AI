// A recording made in the browser must be accepted by the real upload checks.
import { expect, test } from '@playwright/test'

test.use({
  permissions: ['microphone'],
  launchOptions: {
    // A simulated microphone, so the test needs no hardware and asks no one.
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
  },
})

test('a citizen records on the spot and sends it', async ({ page }) => {
  await page.route(/tile\.openstreetmap\.org/, (route) => route.abort())
  await page.goto('/login')
  await page.getByLabel('Email address').fill('sample.citizen@example.com')
  await page.getByLabel('Password', { exact: true }).fill('correct-horse-battery')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).not.toHaveURL(/\/login/)

  await page.goto('/citizen/new')
  await page.getByRole('button', { name: 'Record now' }).click()
  await expect(page.getByText(/0:02 \/ 5:00/)).toBeVisible()
  await page.getByRole('button', { name: 'Stop recording' }).click()
  await expect(page.getByText(/^voice-.*\.webm/)).toBeVisible()

  await page.getByLabel('Latitude').fill('20.05')
  await page.getByLabel('Longitude').fill('78.05')
  await page.getByLabel('Longitude').press('Enter')
  await page.getByRole('checkbox', { name: /I agree/ }).check()
  await page.getByRole('button', { name: 'Send complaint' }).click()
  await expect(page).toHaveURL(/\/citizen\/complaints\/\d+/)
  await expect(page.getByText(/voice-.*\.webm/).first()).toBeVisible()
})
