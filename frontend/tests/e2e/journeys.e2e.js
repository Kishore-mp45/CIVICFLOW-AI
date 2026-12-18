// The main journeys of IMPLEMENTATION_PLAN.md Section 6 (E2E-0, 1, 3, 4, 5).
import { expect, test } from '@playwright/test'

// The fictional sample users and password loaded by the test server.
const PASSWORD = 'correct-horse-battery'
const CITIZEN = 'sample.citizen@example.com'
const STAFF = 'sample.staff@example.com'
const OFFICER = 'sample.officer.roads@example.com'
const ADMIN = 'sample.admin@example.com'

async function signIn(browser, email, options = {}) {
  const context = await browser.newContext(options)
  // Map tiles come from the internet; the journeys do not need them.
  await context.route(/tile\.openstreetmap\.org/, (route) => route.abort())
  const page = await context.newPage()
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).not.toHaveURL(/\/login/)
  return page
}

test('a complaint goes from submission to a rated, closed complaint', async ({ browser }) => {
  const citizen = await signIn(browser, CITIZEN)
  await citizen.goto('/citizen/new')
  await citizen.getByLabel('What is the problem?').fill('Deep pothole beside the bus stand.')
  await citizen.getByLabel('Latitude').fill('20.05')
  await citizen.getByLabel('Longitude').fill('78.05')
  await citizen.getByLabel('Longitude').press('Enter')
  await citizen.getByRole('checkbox', { name: /I agree/ }).check()
  await citizen.getByRole('button', { name: 'Send complaint' }).click()
  await expect(citizen).toHaveURL(/\/citizen\/complaints\/\d+/)
  const complaintUrl = citizen.url()
  const reference = (
    await citizen
      .getByText(/CF-\d{6}/)
      .first()
      .textContent()
  ).match(/CF-\d{6}/)[0]

  // The worker runs the five agents, then waits for a person.
  const staff = await signIn(browser, STAFF)
  await expect(async () => {
    await staff.goto('/staff/reviews')
    await expect(staff.getByText(reference).first()).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: 45_000 })
  await staff
    .getByRole('main')
    .getByRole('link', { name: new RegExp(`${reference}|Review`) })
    .first()
    .click()
  // Staff can open what one agent did before they decide.
  await staff.getByRole('button', { name: 'What this agent did (Complaint Agent)' }).click()
  await expect(staff.getByText('Continued to the Verification Agent.')).toBeVisible()
  await staff.getByRole('radio', { name: /^Approve/ }).check()
  await staff.getByRole('button', { name: /^Submit:/ }).click()

  const officer = await signIn(browser, OFFICER)
  await expect(async () => {
    await officer.goto('/officer/work-orders')
    await expect(officer.getByRole('link', { name: /WO-/ }).first()).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: 45_000 })

  // The officer was told about the work.
  await officer.goto('/notifications')
  await expect(officer.getByText(/assigned to your department/).first()).toBeVisible()
  await officer.goto('/officer/work-orders')
  await officer.getByRole('link', { name: /WO-/ }).first().click()
  await officer.getByRole('button', { name: 'Start Work' }).click()
  await officer.getByLabel('Resolution note (required)').fill('Hole filled and levelled.')
  await officer.getByRole('button', { name: 'Complete Work' }).click()
  await expect(officer.getByRole('region', { name: 'Resolution summary' })).toBeVisible()

  await citizen.goto(complaintUrl)
  await citizen.getByRole('button', { name: 'Confirm & Close' }).click()
  await citizen.getByRole('radio', { name: '4 stars' }).click()
  await citizen.getByRole('button', { name: 'Submit Feedback' }).click()
  await expect(citizen.getByLabel('Rated 4 out of 5 stars')).toBeVisible()

  // The same complaint shows in the dashboard, the map and the audit trail.
  await staff.goto('/staff/dashboard')
  await expect(staff.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(staff.getByRole('alert')).toHaveCount(0)
  await staff.goto('/staff/map')
  await expect(staff.getByText(reference).first()).toBeAttached()
  const admin = await signIn(browser, ADMIN)
  await admin.goto('/admin/audit')
  await expect(admin.getByText(/work_order|work order/i).first()).toBeVisible()
})

test('people reach only their own portal', async ({ browser }) => {
  const citizen = await signIn(browser, CITIZEN)
  await citizen.goto('/admin/users')
  await expect(citizen).toHaveURL(/\/forbidden/)
  const visitor = await (await browser.newContext()).newPage()
  await visitor.goto('/citizen/new')
  await expect(visitor).toHaveURL(/\/login/)
})

test('the main screens fit a 360 pixel wide phone', async ({ browser }) => {
  const screens = {
    [CITIZEN]: ['/citizen', '/citizen/new', '/notifications'],
    [STAFF]: ['/staff', '/staff/reviews', '/staff/work-orders', '/staff/dashboard', '/staff/map'],
    [OFFICER]: ['/officer/work-orders', '/officer/dashboard'],
    [ADMIN]: ['/admin/users', '/admin/reference', '/admin/audit', '/admin/policies'],
  }
  const tooWide = []
  for (const [email, paths] of Object.entries(screens)) {
    const page = await signIn(browser, email, { viewport: { width: 360, height: 740 } })
    for (const path of paths) {
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await page.waitForLoadState('networkidle')
      const width = await page.evaluate(() => document.documentElement.scrollWidth)
      if (width > 360) tooWide.push(`${path}: ${width}px`)
    }
  }
  expect(tooWide).toEqual([])
})
