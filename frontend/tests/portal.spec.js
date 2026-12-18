import { expect, test } from '@playwright/test'

async function mockApi(page, initialRole) {
  let role = initialRole
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    const path = url.pathname.replace('/api', '')
    if (path === '/auth/refresh') {
      return route.fulfill(role ? { json: { access_token: 'test-access' } } : { status: 401, json: { detail: 'Session expired.' } })
    }
    if (path === '/auth/login') {
      role = route.request().postDataJSON().email.startsWith('admin') ? 'admin' : 'customer'
      return route.fulfill({ json: { access_token: 'test-access' } })
    }
    if (path === '/auth/me') return route.fulfill({ json: {
      role, email: role + '@example.com', permissions: ['booking.read', 'flight.search', 'employee.manage'],
    } })
    if (path === '/auth/register') return route.fulfill({ status: 202, json: { accepted: true } })
    if (path === '/auth/logout') return route.fulfill({ status: 204 })
    if (path === '/admin/dashboard') return route.fulfill({ json: {
      total_bookings: 9, todays_bookings: 2, status_distribution: { created: 9 },
    } })
    if (path === '/customer/dashboard') return route.fulfill({ json: {
      total_bookings: 1, unread_notifications: 0,
    } })
    if (path === '/customer/profile') return route.fulfill({ json: {
      display_name: 'Test Traveler', email: 'customer@example.com',
    } })
    if (path === '/auth/sessions') return route.fulfill({ json: [] })
    if (path === '/bookings') return route.fulfill({ json: [{
      id: 'booking-1', provider_reference: 'AB123', provider: 'duffel_test',
      status: 'created', currency: 'USD', total_amount: '20.50', created_at: '2026-12-17T08:00:00Z', passengers: [],
    }] })
    if (path === '/bookings/booking-1') return route.fulfill({ json: {
      id: 'booking-1', provider_reference: 'AB123', provider: 'duffel_test',
      status: 'created', currency: 'USD', total_amount: '20.50',
      created_at: '2026-12-17T08:00:00Z', passengers: [],
    } })
    if (path.endsWith('/cancellation')) return route.fulfill({ json: null })
    if (path.endsWith('/history') || path.endsWith('/itinerary') || path.endsWith('/refunds')) return route.fulfill({ json: [] })
    return route.fulfill({ status: 404, json: { detail: 'Unknown test route' } })
  })
}

test('protected operations URL redirects to sign in and admin sees database metrics', async ({ page }) => {
  await mockApi(page)
  await page.goto('/admin/bookings')
  await expect(page).toHaveURL(/\/login$/)
  await page.getByLabel('Email').fill('admin@example.com')
  await page.getByLabel('Password', { exact: true }).fill('test-only-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/admin\/dashboard$/)
  await expect(page.getByText('Total bookings')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Employees' })).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/login$/)
})

test('public registration sends an account link', async ({ page }) => {
  await mockApi(page)
  await page.goto('/register')
  await page.getByLabel('Full name').fill('Test Traveler')
  await page.getByLabel('Email').fill('customer@example.com')
  const request = page.waitForRequest('**/api/auth/register')
  await page.getByRole('button', { name: 'Send email link' }).click()
  expect((await request).postDataJSON()).toEqual({ display_name: 'Test Traveler', email: 'customer@example.com' })
  await expect(page.getByRole('status')).toContainText('send a link')
})

test('sign out waits for a refresh already in flight', async ({ page }) => {
  await mockApi(page)
  await Promise.all([page.waitForResponse('**/api/auth/refresh'), page.goto('/login')])

  let releaseRefresh
  const refreshMayFinish = new Promise(resolve => { releaseRefresh = resolve })
  const events = []
  await page.route('**/api/auth/refresh', async route => {
    events.push('refresh-started')
    await refreshMayFinish
    events.push('refresh-finished')
    await route.fulfill({ json: { access_token: 'rotated-session' } })
  })
  await page.route('**/api/auth/logout', async route => {
    events.push('logout')
    await route.fulfill({ status: 204 })
  })
  await page.route('**/api/auth/me', route => route.fulfill({ json: { role: 'customer' } }))

  const refreshStarted = page.waitForRequest('**/api/auth/refresh')
  const refresh = page.evaluate(() => import('/src/api.js').then(api => api.apiRequest('/auth/me')))
  await refreshStarted
  await page.evaluate(async () => {
    const api = await import('/src/api.js')
    window.airlineTestLogout = api.logout()
  })
  releaseRefresh()
  await Promise.all([refresh, page.evaluate(() => window.airlineTestLogout)])
  expect(events).toEqual(['refresh-started', 'refresh-finished', 'logout'])
})

test('customer redirects from admin and opens an owned booking', async ({ page }) => {
  await mockApi(page, 'customer')
  await page.goto('/admin/employees')
  await expect(page).toHaveURL(/\/customer\/dashboard$/)
  await expect(page.getByRole('link', { name: 'Employees' })).toHaveCount(0)
  await page.getByRole('navigation').getByRole('link', { name: 'My bookings' }).click()
  await expect(page.getByText('AB123')).toBeVisible()
  await page.getByRole('button', { name: 'AB123' }).click()
  await expect(page.getByRole('heading', { name: 'Itinerary and history' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Request cancellation' })).toBeVisible()
  await expect(page.getByText('Provider verification and recovery')).toHaveCount(0)
})

test('mobile traveler navigation opens and profile fits the viewport', async ({ page }) => {
  await mockApi(page, 'customer')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/customer/dashboard')
  await page.getByRole('button', { name: 'Toggle navigation' }).click()
  await page.getByRole('link', { name: 'Profile' }).click()
  await expect(page.getByRole('heading', { name: 'Contact details' })).toBeVisible()
  await expect(page.getByText('Test Traveler')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('an empty search clears the prior offer, but a clarification preserves it', async ({ page }) => {
  await mockApi(page, 'customer')
  const offer = {
    offer_id: 'off_selected', airline: 'Test Airways', price: '75.00', currency: 'USD',
    passenger_count: 1, stops: 0, segments: [],
  }
  const replies = [
    { response: 'Search returned one flight.', offers: [offer], new_flight_search: true },
    { response: 'Please specify a departure date.', offers: [offer], new_flight_search: false },
    { response: 'No flight offers were returned.', offers: [], new_flight_search: true },
  ]
  await page.route('**/api/agent/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/chat')) {
      return route.fulfill({ json: { conversation_id: 'chat-1', ...replies.shift() } })
    }
    if (path.endsWith('/select-offer')) return route.fulfill({ json: {} })
    return route.fulfill({ json: [] })
  })
  await page.goto('/customer/agent')
  async function send(message, reply) {
    await page.getByRole('textbox', { name: 'Ask me to search flights or compare offers...' }).fill(message)
    await page.getByRole('button', { name: 'Send message' }).click()
    await expect(page.getByText(reply, { exact: true })).toBeVisible()
  }
  await send('Find flights from LHE to DXB on 2027-01-20.', 'Search returned one flight.')
  await page.getByRole('button', { name: 'Select This Flight' }).click()
  const passengerForm = page.getByRole('heading', { name: 'Passenger Details' })
  await expect(passengerForm).toBeVisible()
  await send('Search on a different day.', 'Please specify a departure date.')
  await expect(passengerForm).toBeVisible()
  await expect(page.getByRole('button', { name: 'Flight Selected' })).toHaveCount(1)
  await send('Find flights from LHE to DXB on 2027-01-21.', 'No flight offers were returned.')
  await expect(passengerForm).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Flight Selected' })).toHaveCount(0)
})
