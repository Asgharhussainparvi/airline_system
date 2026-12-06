
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  LayoutDashboard,
  Users,
  Building2,
  Search,
  Ticket,
  Bot,
  Plane,
  Menu,
  RefreshCw,
  Plus,
  ArrowLeftRight,
} from 'lucide-react'
import AgentChat from './AgentChat'
import './App.css'

const API = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "")

async function apiRequest(path, options = {}) {
  const token = sessionStorage.getItem("demo_access_token")

  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })

  const data = await response.json().catch(() => null)

  if (!response.ok) {
    throw new Error(data?.detail || `Request failed (${response.status})`)
  }

  return data
}

const navigation = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'customers', label: 'Customers', icon: Users },
  { id: 'airlines', label: 'Airlines', icon: Building2 },
  { id: 'flights', label: 'Flight Search', icon: Search },
  { id: 'bookings', label: 'Bookings', icon: Ticket },
  { id: 'agent', label: 'AI Assistant', icon: Bot },
]

function App() {
  const [page, setPage] = useState('dashboard')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [customers, setCustomers] = useState([])
  const [airlines, setAirlines] = useState([])
  const [bookings, setBookings] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [authenticated, setAuthenticated] = useState(
    () => Boolean(sessionStorage.getItem("demo_access_token"))
  )
  const [loginPassword, setLoginPassword] = useState("")
  const [loginError, setLoginError] = useState("")
  const [loginLoading, setLoginLoading] = useState(false)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const [customerData, airlineData, bookingData] = await Promise.all([
        apiRequest('/customers'),
        apiRequest('/airlines'),
        apiRequest('/bookings'),
      ])

      setCustomers(Array.isArray(customerData) ? customerData : [])
      setAirlines(Array.isArray(airlineData) ? airlineData : [])
      setBookings(Array.isArray(bookingData) ? bookingData : [])
    } catch (err) {
      setError(err.message || 'Unable to connect to the backend.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (authenticated) {
      loadData()
    }
  }, [authenticated, loadData])

  async function handleLogin(event) {
    event.preventDefault()
    setLoginError("")
    setLoginLoading(true)

    try {
      const response = await fetch(`${API}/auth/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: loginPassword }),
      })

      const data = await response.json().catch(() => null)

      if (!response.ok || !data?.authenticated) {
        throw new Error(data?.detail || "Unable to verify demo access.")
      }

      sessionStorage.setItem("demo_access_token", loginPassword)
      setLoginPassword("")
      setAuthenticated(true)
    } catch (err) {
      setLoginError(err.message || "Login failed.")
    } finally {
      setLoginLoading(false)
    }
  }

  function handleLogout() {
    sessionStorage.removeItem("demo_access_token")
    setAuthenticated(false)
    setCustomers([])
    setAirlines([])
    setBookings([])
    setPage("dashboard")
    setError("")
    setNotice("")
  }

  async function createRecord(path, payload, successMessage) {
    setError('')
    setNotice('')

    try {
      await apiRequest(path, {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setNotice(successMessage)
      await loadData()
      return true
    } catch (err) {
      setError(err.message)
      return false
    }
  }

  const titles = {
    dashboard: 'Dashboard',
    customers: 'Customer Management',
    airlines: 'Airline Management',
    flights: 'Flight Search',
    bookings: 'Booking History',
    agent: 'AI Assistant',
  }

  if (!authenticated) {
    return (
      <div style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        padding: "24px",
        background: "#f4f7fb",
      }}>
        <form
          onSubmit={handleLogin}
          style={{
            width: "100%",
            maxWidth: "400px",
            padding: "32px",
            borderRadius: "16px",
            background: "#ffffff",
            boxShadow: "0 12px 40px rgba(15, 23, 42, 0.10)",
          }}
        >
          <div style={{ fontSize: "28px", marginBottom: "12px" }}>✈️</div>
          <h1 style={{ margin: "0 0 8px", fontSize: "24px" }}>
            AirlineAI Demo
          </h1>
          <p style={{ color: "#64748b", marginBottom: "24px" }}>
            Enter the demo access password to open the airline ticketing system.
          </p>

          <label
            htmlFor="demo-password"
            style={{ display: "block", marginBottom: "8px", fontWeight: 600 }}
          >
            Demo password
          </label>
          <input
            id="demo-password"
            type="password"
            value={loginPassword}
            onChange={(event) => setLoginPassword(event.target.value)}
            autoComplete="current-password"
            required
            style={{
              width: "100%",
              boxSizing: "border-box",
              padding: "12px",
              border: "1px solid #cbd5e1",
              borderRadius: "8px",
              marginBottom: "16px",
            }}
          />

          {loginError && (
            <p role="alert" style={{ color: "#dc2626", marginBottom: "16px" }}>
              {loginError}
            </p>
          )}

          <button
            type="submit"
            disabled={loginLoading}
            style={{
              width: "100%",
              padding: "12px",
              border: 0,
              borderRadius: "8px",
              background: "#1d4ed8",
              color: "#ffffff",
              fontWeight: 600,
              cursor: loginLoading ? "wait" : "pointer",
            }}
          >
            {loginLoading ? "Verifying..." : "Access demo"}
          </button>

          <p style={{ color: "#64748b", fontSize: "12px", marginTop: "20px" }}>
            Academic demonstration · Duffel Test Mode
          </p>
        </form>
      </div>
    )
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-icon"><Plane size={23} /></div>
          <div>
            <strong>AirlineAI</strong>
            <span>Ticketing System</span>
          </div>
        </div>

        <div className="nav-label">WORKSPACE</div>
        <nav>
          {navigation.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={`nav-link ${page === id ? 'active' : ''}`}
              onClick={() => {
                setPage(id)
                setSidebarOpen(false)
                setError('')
                setNotice('')
              }}
            >
              <Icon size={19} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="environment">
            <span className="online-dot" />
            <div>
              <strong>Test environment</strong>
              <small>Duffel Test Mode</small>
            </div>
          </div>
          <div className="sidebar-footer">
            <span>AI-Powered Airline System</span>
            <span>FYP Demonstration</span>
          </div>
        </div>
      </aside>

      {sidebarOpen && (
        <button
          className="sidebar-overlay"
          aria-label="Close navigation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <main className="main-area">
        <header className="topbar">
          <button
            className="mobile-menu"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label="Toggle navigation"
          >
            <Menu size={22} />
          </button>
          <div>
            <div className="breadcrumb">Workspace / {titles[page]}</div>
            <h1>{titles[page]}</h1>
          </div>
          <div className="topbar-actions">
            <span className="test-badge">TEST MODE</span>
            <button className="icon-button" onClick={loadData} title="Refresh data">
              <RefreshCw size={18} />
            </button>
            <button className="icon-button" onClick={handleLogout} title="Logout">
              Logout
            </button>
          </div>
        </header>

        <section className="content">
          {error && (
            <div className="alert error-alert">
              <AlertCircle size={18} />
              <span>{error}</span>
              <button onClick={() => setError('')}>Dismiss</button>
            </div>
          )}

          {notice && (
            <div className="alert success-alert">
              {notice}
              <button onClick={() => setNotice('')}>Dismiss</button>
            </div>
          )}

          {loading && <div className="loading-bar">Loading data...</div>}

          {page === 'dashboard' && (
            <Dashboard
              customers={customers}
              airlines={airlines}
              bookings={bookings}
              onNavigate={setPage}
            />
          )}

          {page === 'customers' && (
            <CustomersPage
              customers={customers}
              onCreate={(payload) =>
                createRecord('/customers', payload, 'Customer created successfully.')
              }
            />
          )}

          {page === 'airlines' && (
            <AirlinesPage
              airlines={airlines}
              onCreate={(payload) =>
                createRecord('/airlines', payload, 'Airline created successfully.')
              }
            />
          )}

          {page === 'bookings' && (
          <BookingsPage
            bookings={bookings}
            apiRequest={apiRequest}
            onRefresh={loadData}
          />
        )}

          {page === 'flights' && (
         <FlightSearchPage
        apiRequest={apiRequest}
        onBookingCreated={loadData}
        customers={customers}
          />
        )}
          {page === 'agent' && (
        <AgentChat apiRequest={apiRequest} />
      )}
        </section>

        <footer className="page-footer">
          <span>© 2026 AI-Powered Airline Ticketing System</span>
          <span>Academic demonstration · Test environment</span>
        </footer>
      </main>
    </div>
  )
}

function Dashboard({ customers, airlines, bookings, onNavigate }) {
  const stats = [
    { label: 'Total Customers', value: customers.length, icon: Users, color: 'blue' },
    { label: 'Airlines', value: airlines.length, icon: Building2, color: 'purple' },
    { label: 'Total Bookings', value: bookings.length, icon: Ticket, color: 'green' },
  ]

  return (
    <>
      <div className="welcome-row">
        <div>
          <h2>Welcome to your airline workspace</h2>
          <p>Monitor customers, airline records and test bookings from one place.</p>
        </div>
        <button className="primary-button" onClick={() => onNavigate('flights')}>
          <Search size={17} /> Search flights
        </button>
      </div>

      <div className="stats-grid">
        {stats.map(({ label, value, icon: Icon, color }) => (
          <div className="stat-card" key={label}>
            <div className={`stat-icon ${color}`}><Icon size={21} /></div>
            <div>
              <span>{label}</span>
              <strong>{value}</strong>
            </div>
          </div>
        ))}
      </div>

      <div className="dashboard-grid">
        <div className="panel">
          <div className="panel-heading">
            <div>
              <h3>Recent bookings</h3>
              <p>Latest booking activity</p>
            </div>
            <button className="text-button" onClick={() => onNavigate('bookings')}>
              View all
            </button>
          </div>
          <BookingsTable bookings={bookings.slice(0, 5)} />
        </div>

        <div className="panel quick-panel">
          <div className="panel-heading">
            <div>
              <h3>Quick actions</h3>
              <p>Manage your workspace</p>
            </div>
          </div>
          <button className="quick-action" onClick={() => onNavigate('customers')}>
            <Users size={19} /> Manage customers <span>→</span>
          </button>
          <button className="quick-action" onClick={() => onNavigate('airlines')}>
            <Building2 size={19} /> Manage airlines <span>→</span>
          </button>
          <button className="quick-action" onClick={() => onNavigate('flights')}>
            <Search size={19} /> Search flights <span>→</span>
          </button>
          <div className="demo-note">
            <Plane size={18} />
            <p>Bookings use Duffel Test Mode. No real tickets or payments are issued.</p>
          </div>
        </div>
      </div>
    </>
  )
}

function CustomersPage({ customers, onCreate }) {
  const [form, setForm] = useState({ display_name: '', phone: '', email: '' })
  const [showForm, setShowForm] = useState(false)
  const [saving, setSaving] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setSaving(true)
    const success = await onCreate(form)
    setSaving(false)
    if (success) {
      setForm({ display_name: '', phone: '', email: '' })
      setShowForm(false)
    }
  }

  return (
    <>
      <div className="section-toolbar">
        <div>
          <h2>Customers</h2>
          <p>Register and view customer profiles.</p>
        </div>
        <button className="primary-button" onClick={() => setShowForm(!showForm)}>
          <Plus size={17} /> Add customer
        </button>
      </div>

      {showForm && (
        <form className="panel form-panel" onSubmit={submit}>
          <h3>New customer</h3>
          <div className="form-grid">
            <label>Display name
              <input required value={form.display_name} onChange={e => setForm({ ...form, display_name: e.target.value })} placeholder="Customer name" />
            </label>
            <label>Phone
              <input value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} placeholder="+923001234567" />
            </label>
            <label>Email
              <input type="email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} placeholder="customer@example.com" />
            </label>
          </div>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setShowForm(false)}>Cancel</button>
            <button className="primary-button" disabled={saving}>{saving ? 'Saving...' : 'Save customer'}</button>
          </div>
        </form>
      )}

      <div className="panel">
        <div className="panel-heading">
          <div><h3>Customer directory</h3><p>{customers.length} registered customers</p></div>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Customer</th><th>Phone</th><th>Email</th><th>Status</th></tr></thead>
            <tbody>
              {customers.map(customer => (
                <tr key={customer.id}>
                  <td><strong>{customer.display_name}</strong><small className="sub-cell">{customer.id}</small></td>
                  <td>{customer.phone || '—'}</td>
                  <td>{customer.email || '—'}</td>
                  <td><span className="status-pill">{customer.status || 'active'}</span></td>
                </tr>
              ))}
              {customers.length === 0 && <EmptyRow columns={4} text="No customers found." />}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}

function AirlinesPage({ airlines, onCreate }) {
  const [form, setForm] = useState({ code: '', name: '' })
  const [showForm, setShowForm] = useState(false)
  const [saving, setSaving] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setSaving(true)
    const success = await onCreate({ code: form.code.toUpperCase(), name: form.name })
    setSaving(false)
    if (success) {
      setForm({ code: '', name: '' })
      setShowForm(false)
    }
  }

  return (
    <>
      <div className="section-toolbar">
        <div><h2>Airlines</h2><p>Manage airline and provider records.</p></div>
        <button className="primary-button" onClick={() => setShowForm(!showForm)}>
          <Plus size={17} /> Add airline
        </button>
      </div>

      {showForm && (
        <form className="panel form-panel" onSubmit={submit}>
          <h3>New airline</h3>
          <div className="form-grid">
            <label>Airline code
              <input required maxLength={3} value={form.code} onChange={e => setForm({ ...form, code: e.target.value })} placeholder="e.g. PK" />
            </label>
            <label>Airline name
              <input required value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="Airline name" />
            </label>
          </div>
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setShowForm(false)}>Cancel</button>
            <button className="primary-button" disabled={saving}>{saving ? 'Saving...' : 'Save airline'}</button>
          </div>
        </form>
      )}

      <div className="panel">
        <div className="panel-heading">
          <div><h3>Airline directory</h3><p>{airlines.length} registered airlines</p></div>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Code</th><th>Airline name</th><th>Status</th></tr></thead>
            <tbody>
              {airlines.map(airline => (
                <tr key={airline.id}>
                  <td><strong className="airline-code">{airline.code}</strong></td>
                  <td>{airline.name}</td>
                  <td><span className="status-pill">{airline.status || 'active'}</span></td>
                </tr>
              ))}
              {airlines.length === 0 && <EmptyRow columns={3} text="No airlines found." />}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}


function BookingsPage({ bookings, apiRequest, onRefresh }) {
  const [selectedBooking, setSelectedBooking] = useState(null)
  const [loadingDetails, setLoadingDetails] = useState(false)
  const [detailsError, setDetailsError] = useState('')
  const [actionLoading, setActionLoading] = useState('')
  const [actionResult, setActionResult] = useState(null)
  const [actionError, setActionError] = useState('')

  async function openBooking(bookingId) {
    setLoadingDetails(true)
    setDetailsError('')
    setSelectedBooking(null)
    setActionResult(null)
    setActionError('')

    try {
      const result = await apiRequest(`/bookings/${bookingId}`)
      setSelectedBooking(result)
    } catch (err) {
      setDetailsError(err.message || 'Unable to load booking details.')
    } finally {
      setLoadingDetails(false)
    }
  }

  function closeDetails() {
    setSelectedBooking(null)
    setDetailsError('')
    setActionResult(null)
    setActionError('')
  }

  async function reconcileBooking() {
    if (!selectedBooking || actionLoading) return

    setActionLoading('reconcile')
    setActionResult(null)
    setActionError('')

    try {
      const result = await apiRequest(
        `/bookings/${selectedBooking.id}/reconcile`
      )
      setActionResult({
        action: 'reconcile',
        ...result,
      })
    } catch (err) {
      setActionError(err.message || 'Unable to reconcile this booking.')
    } finally {
      setActionLoading('')
    }
  }

  async function recoverBooking() {
    if (!selectedBooking || actionLoading) return

    setActionLoading('recover')
    setActionResult(null)
    setActionError('')

    try {
      const result = await apiRequest(
        `/bookings/${selectedBooking.id}/recover`,
        { method: 'POST' }
      )

      setActionResult({
        action: 'recover',
        ...result,
      })

      if (result.recovery_status === 'recovered') {
        try {
          const updatedBooking = await apiRequest(
            `/bookings/${selectedBooking.id}`
          )
          setSelectedBooking(updatedBooking)
        } catch {
          // Recovery succeeded; retain the recovery result if detail refresh fails.
        }

        if (onRefresh) {
          await onRefresh()
        }
      }
    } catch (err) {
      setActionError(err.message || 'Unable to recover this booking.')
    } finally {
      setActionLoading('')
    }
  }

  if (selectedBooking) {
    const booking = selectedBooking
    const isTestBooking =
      booking.provider === 'duffel_test' && booking.live_mode === false

    const canRecover =
      isTestBooking &&
      ['creation_pending', 'creation_outcome_unknown'].includes(
        booking.recovery_state
      )

    const canReconcile =
      isTestBooking &&
      typeof booking.provider_order_id === 'string' &&
      booking.provider_order_id.trim().length > 0

    const resultStatus =
      actionResult?.reconciliation_status || actionResult?.recovery_status

    const resultIsSuccess =
      resultStatus === 'matched' || resultStatus === 'recovered'

    return (
      <div className="booking-details-page">
        <div className="section-toolbar">
          <div>
            <h2>Booking Details</h2>
            <p>Complete information for this recorded booking.</p>
          </div>
          <button className="secondary-button" onClick={closeDetails}>
            Back to bookings
          </button>
        </div>

        <div className="panel booking-detail-panel">
          <div className="booking-detail-heading">
            <div>
              <span className="offer-number">BOOKING REFERENCE</span>
              <h2>{booking.provider_reference || 'Pending'}</h2>
            </div>
            <span className="status-pill">{booking.status}</span>
          </div>

          <div className="booking-detail-grid">
            <div>
              <small>Booking ID</small>
              <strong>{booking.id}</strong>
            </div>
            <div>
              <small>Provider</small>
              <strong>{booking.provider || '—'}</strong>
            </div>
            <div>
              <small>Customer ID</small>
              <strong>{booking.customer_id || 'Not linked'}</strong>
            </div>
            <div>
              <small>Offer ID</small>
              <strong>{booking.offer_id || '—'}</strong>
            </div>
            <div>
              <small>Total amount</small>
              <strong>
                {booking.currency || ''} {booking.total_amount || '—'}
              </strong>
            </div>
            <div>
              <small>Environment</small>
              <strong>
                {booking.live_mode ? 'Live mode' : 'Test mode'}
              </strong>
            </div>
            <div>
              <small>Created</small>
              <strong>
                {booking.created_at
                  ? new Date(booking.created_at).toLocaleString()
                  : '—'}
              </strong>
            </div>
          </div>
        </div>

        {isTestBooking && (canRecover || canReconcile) && (
          <div className="panel booking-actions-panel">
            <div className="panel-heading">
              <div>
                <h3>Provider verification and recovery</h3>
                <p>
                  These actions apply only to existing Duffel Test Mode
                  booking records.
                </p>
              </div>
            </div>

            <div className="booking-action-buttons">
              {canReconcile && (
                <button
                  type="button"
                  className="secondary-button"
                  onClick={reconcileBooking}
                  disabled={Boolean(actionLoading)}
                >
                  {actionLoading === 'reconcile'
                    ? 'Reconciling...'
                    : 'Reconcile with Duffel'}
                </button>
              )}

              {canRecover && (
                <button
                  type="button"
                  className="primary-button"
                  onClick={recoverBooking}
                  disabled={Boolean(actionLoading)}
                >
                  {actionLoading === 'recover'
                    ? 'Searching for existing order...'
                    : 'Recover existing order'}
                </button>
              )}
            </div>

            {actionError && (
              <div className="booking-action-result is-error">
                {actionError}
              </div>
            )}

            {actionResult && (
              <div
                className={`booking-action-result ${
                  resultIsSuccess ? 'is-success' : 'is-warning'
                }`}
              >
                <strong>
                  {actionResult.action === 'reconcile'
                    ? `Reconciliation: ${actionResult.reconciliation_status || 'completed'}`
                    : `Recovery: ${actionResult.recovery_status || 'completed'}`}
                </strong>

                <p>
                  {actionResult.message ||
                    'The provider operation has completed.'}
                </p>

                {actionResult.action === 'reconcile' &&
                  Array.isArray(actionResult.mismatches) &&
                  actionResult.mismatches.length > 0 && (
                    <ul>
                      {actionResult.mismatches.map((item, index) => (
                        <li key={`${index}-${String(item)}`}>
                          {typeof item === 'string'
                            ? item
                            : JSON.stringify(item)}
                        </li>
                      ))}
                    </ul>
                  )}

                {actionResult.action === 'reconcile' &&
                  actionResult.read_only && (
                    <small>
                      This was a read-only check. No booking data was changed.
                    </small>
                  )}
              </div>
            )}
          </div>
        )}

        <div className="panel">
          <div className="panel-heading">
            <div>
              <h3>Passengers</h3>
              <p>{booking.passengers?.length || 0} passenger records</p>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Passenger</th>
                  <th>Date of birth</th>
                  <th>Email</th>
                </tr>
              </thead>
              <tbody>
                {(booking.passengers || []).map(passenger => (
                  <tr key={passenger.id}>
                    <td>
                      <strong>
                        {passenger.given_name} {passenger.family_name}
                      </strong>
                    </td>
                    <td>{passenger.born_on || '—'}</td>
                    <td>{passenger.email || '—'}</td>
                  </tr>
                ))}
                {(!booking.passengers || booking.passengers.length === 0) && (
                  <EmptyRow columns={3} text="No passenger records found." />
                )}
              </tbody>
            </table>
          </div>
        </div>

        <p className="flight-disclaimer">
          This is a Duffel Test Mode booking record. It does not confirm
          real-world ticket issuance or payment.
        </p>
      </div>
    )
  }

  return (
    <div className="booking-details-page">
      <div className="panel">
        <div className="panel-heading">
          <div>
            <h3>Booking history</h3>
            <p>{bookings.length} bookings recorded in the system.</p>
          </div>
        </div>

        {detailsError && (
          <div className="alert error-alert">
            <AlertCircle size={18} />
            <span>{detailsError}</span>
          </div>
        )}

        {loadingDetails && (
          <div className="loading-bar">Loading booking details...</div>
        )}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Reference</th>
                <th>Provider</th>
                <th>Amount</th>
                <th>Status</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {bookings.map(booking => (
                <tr key={booking.id}>
                  <td>
                    <button
                      type="button"
                      className="text-button booking-reference-button"
                      onClick={() => openBooking(booking.id)}
                      disabled={loadingDetails}
                    >
                      {booking.provider_reference || 'View booking'}
                    </button>
                    <small className="sub-cell">{booking.id}</small>
                  </td>
                  <td>{booking.provider || '—'}</td>
                  <td>
                    {booking.total_amount != null
                      ? `${booking.currency || ''} ${booking.total_amount}`
                      : '—'}
                  </td>
                  <td>
                    <span className="status-pill">
                      {booking.status || 'unknown'}
                    </span>
                  </td>
                  <td>
                    {booking.created_at
                      ? new Date(booking.created_at).toLocaleDateString()
                      : '—'}
                  </td>
                </tr>
              ))}
              {bookings.length === 0 && (
                <EmptyRow columns={5} text="No bookings found yet." />
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}


function BookingsTable({ bookings }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Reference</th><th>Provider</th><th>Amount</th><th>Status</th><th>Date</th></tr></thead>
        <tbody>
          {bookings.map(booking => (
            <tr key={booking.id}>
              <td><strong>{booking.provider_reference || 'Pending'}</strong><small className="sub-cell">{booking.id}</small></td>
              <td>{booking.provider || '—'}</td>
              <td>{booking.total_amount != null ? `${booking.currency || ''} ${booking.total_amount}` : '—'}</td>
              <td><span className="status-pill">{booking.status || 'unknown'}</span></td>
              <td>{booking.created_at ? new Date(booking.created_at).toLocaleDateString() : '—'}</td>
            </tr>
          ))}
          {bookings.length === 0 && <EmptyRow columns={5} text="No bookings found yet." />}
        </tbody>
      </table>
    </div>
  )
}

function getDefaultDepartureDate() {
  const date = new Date()
  date.setDate(date.getDate() + 7)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function formatFlightTime(value) {
  if (!value) return '—'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return date.toLocaleString([], {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

function formatDuration(value) {
  if (!value) return 'Duration unavailable'

  const match = value.match(
    /P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?/
  )

  if (!match) return value

  const days = Number(match[1] || 0)
  const hours = Number(match[2] || 0)
  const minutes = Number(match[3] || 0)

  const totalHours = days * 24 + hours
  const parts = []

  if (totalHours) parts.push(`${totalHours}h`)
  if (minutes) parts.push(`${minutes}m`)

  return parts.length ? parts.join(' ') : 'Less than a minute'
}

function airportName(airport) {
  if (!airport) return 'Unknown airport'

  const code = airport.iata_code || ''
  const city = airport.city_name || airport.name || ''

  return [code, city].filter(Boolean).join(' · ') || 'Unknown airport'
}


function FlightSearchPage({ apiRequest, onBookingCreated, customers })  {
  const idempotencyKeyRef = useRef(null)
  const [form, setForm] = useState({
    origin: '',
    destination: '',
    departure_date: getDefaultDepartureDate(),
    adults: 1,
    cabin_class: 'economy',
  })

  const [offers, setOffers] = useState([])
  const [provider, setProvider] = useState('')
  const [searching, setSearching] = useState(false)
  const [searched, setSearched] = useState(false)
  const [searchError, setSearchError] = useState('')
  const [requestId, setRequestId] = useState('')
  const [selectedOffer, setSelectedOffer] = useState(null)
  const [passengers, setPassengers] = useState([])
  const [bookingLoading, setBookingLoading] = useState(false)
  const [bookingError, setBookingError] = useState('')
  const [bookingConfirmation, setBookingConfirmation] = useState(null)
  const [selectedCustomerId, setSelectedCustomerId] = useState('')

  function updateField(field, value) {
    setForm(previous => ({ ...previous, [field]: value }))
  }

  function swapAirports() {
    setForm(previous => ({
      ...previous,
      origin: previous.destination,
      destination: previous.origin,
    }))
  }

  async function submitSearch(event) {
    event.preventDefault()
    setSearching(true)
    setSearchError('')
    setOffers([])
    setSearched(false)
    setRequestId('')
    setSelectedOffer(null)
    setPassengers([])
    setBookingError('')
    setBookingConfirmation(null)

    const payload = {
      origin: form.origin.trim().toUpperCase(),
      destination: form.destination.trim().toUpperCase(),
      departure_date: form.departure_date,
      adults: Number(form.adults),
      cabin_class: form.cabin_class,
    }

    if (payload.origin === payload.destination) {
      setSearchError('Origin and destination must be different airports.')
      setSearching(false)
      return
    }

    try {
      const result = await apiRequest('/flights/search', {
        method: 'POST',
        body: JSON.stringify(payload),
      })

      const returnedOffers = result?.data?.offers

      if (!Array.isArray(returnedOffers)) {
        throw new Error('The provider response did not contain a valid offers list.')
      }

      setProvider(result.provider || 'duffel_test')
      setOffers(returnedOffers)
      setRequestId(result?.data?.id || '')
      setSearched(true)
    } catch (err) {
      setSearchError(err.message || 'Flight search failed. Please try again.')
    } finally {
      setSearching(false)
    }
  }

  function selectFlight(offer) {
    const providerPassengers = Array.isArray(offer.passengers)
      ? offer.passengers
      : []

    if (providerPassengers.length !== Number(form.adults)) {
      setBookingError(
        'The selected offer passenger count does not match the number of adults. Please search again.'
      )
      return
    }

    if (providerPassengers.some(passenger => !passenger.id)) {
      setBookingError(
        'The provider did not return all required passenger IDs. Please select another offer.'
      )
      return
    }

    setSelectedOffer(offer)
    setBookingError('')
    setBookingConfirmation(null)

    setPassengers(
      providerPassengers.map(passenger => ({
        provider_passenger_id: passenger.id,
        given_name: '',
        family_name: '',
        born_on: '',
        title: 'mr',
        gender: 'm',
        email: '',
        phone_number: '',
      }))
    )

    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  function updatePassenger(index, field, value) {
    setPassengers(previous =>
      previous.map((passenger, passengerIndex) =>
        passengerIndex === index
          ? { ...passenger, [field]: value }
          : passenger
      )
    )
  }

  async function submitBooking(event) {
    event.preventDefault()
    setBookingLoading(true)
    setBookingError('')
    setBookingConfirmation(null)

    try {
      const payload = {
        offer_id: selectedOffer.id,
        customer_id: selectedCustomerId || null,
        passengers: passengers.map(passenger => ({
          ...passenger,
          given_name: passenger.given_name.trim(),
          family_name: passenger.family_name.trim(),
          email: passenger.email.trim(),
          phone_number: passenger.phone_number.trim(),
        })),
      }

      if (!idempotencyKeyRef.current) {
        idempotencyKeyRef.current = crypto.randomUUID()
      }

      const result = await apiRequest('/bookings', {
        method: 'POST',
        headers: {
          'Idempotency-Key': idempotencyKeyRef.current,
        },
        body: JSON.stringify(payload),
      })

      setBookingConfirmation(result)
      setSelectedOffer(null)
      setPassengers([])

      if (onBookingCreated) {
        await onBookingCreated()
      }
      idempotencyKeyRef.current = null
    } catch (err) {
      setBookingError(
        err.message || 'Booking could not be completed. Please try again.'
      )
    } finally {
      setBookingLoading(false)
    }
  }


  return (
    <div className="flight-search-page">
      <div className="flight-intro">
        <div>
          <h2>Find your next flight</h2>
          <p>Search available flights through the Duffel Test Mode provider.</p>
        </div>
        <span className="test-badge">TEST MODE</span>
      </div>

      <form className="panel flight-search-form" onSubmit={submitSearch}>
        <div className="flight-form-grid">
          <label>
            Origin airport
            <input
              required
              minLength={3}
              maxLength={3}
              pattern="[A-Za-z]{3}"
              placeholder="e.g. LHR"
              value={form.origin}
              onChange={event =>
                updateField('origin', event.target.value.toUpperCase())
              }
            />
            <small>Three-letter IATA code</small>
          </label>

          <button
            type="button"
            className="swap-airports-button"
            onClick={swapAirports}
            aria-label="Swap airports"
          >
            <ArrowLeftRight size={19} />
          </button>

          <label>
            Destination airport
            <input
              required
              minLength={3}
              maxLength={3}
              pattern="[A-Za-z]{3}"
              placeholder="e.g. DXB"
              value={form.destination}
              onChange={event =>
                updateField('destination', event.target.value.toUpperCase())
              }
            />
            <small>Three-letter IATA code</small>
          </label>

          <label>
            Departure date
            <input
              required
              type="date"
              min={getDefaultDepartureDate()}
              value={form.departure_date}
              onChange={event =>
                updateField('departure_date', event.target.value)
              }
            />
          </label>

          <label>
            Adults
            <select
              value={form.adults}
              onChange={event =>
                updateField('adults', Number(event.target.value))
              }
            >
              {[1, 2, 3, 4, 5, 6, 7, 8, 9].map(number => (
                <option key={number} value={number}>
                  {number} {number === 1 ? 'adult' : 'adults'}
                </option>
              ))}
            </select>
          </label>

          <label>
            Cabin class
            <select
              value={form.cabin_class}
              onChange={event =>
                updateField('cabin_class', event.target.value)
              }
            >
              <option value="economy">Economy</option>
              <option value="premium_economy">Premium Economy</option>
              <option value="business">Business</option>
              <option value="first">First Class</option>
            </select>
          </label>
        </div>

        <div className="flight-search-actions">
          <span>Search results are provided by Duffel Test Mode.</span>
          <button className="primary-button" type="submit" disabled={searching}>
            <Search size={17} />
            {searching ? 'Searching flights...' : 'Search flights'}
          </button>
        </div>
      </form>

      {searchError && (
        <div className="alert error-alert">
          <AlertCircle size={18} />
          <span>{searchError}</span>
        </div>
      )}

      {bookingError && (
        <div className="alert error-alert">
          <AlertCircle size={18} />
          <span>{bookingError}</span>
        </div>
      )}

      {bookingConfirmation && (
        <div className="panel booking-confirmation">
          <h2>Test booking created successfully</h2>
          <p>Your booking was accepted by the Duffel Test Mode provider and saved in the system.</p>
          <div className="confirmation-grid">
            <div>
              <small>Booking reference</small>
              <strong>{bookingConfirmation.provider_reference || '—'}</strong>
            </div>
            <div>
              <small>Booking ID</small>
              <strong>{bookingConfirmation.id}</strong>
            </div>
            <div>
              <small>Status</small>
              <strong>{bookingConfirmation.status}</strong>
            </div>
            <div>
              <small>Total amount</small>
              <strong>
                {bookingConfirmation.currency || ''}
                {' '}
                {bookingConfirmation.total_amount || '—'}
              </strong>
            </div>
          </div>
          <p className="flight-disclaimer">
            Test Mode only. This does not represent a real ticket or completed real-world payment.
          </p>
        </div>
      )}

      {searching && (
        <div className="panel flight-message">
          <RefreshCw size={20} className="flight-spinner" />
          <strong>Searching available flights...</strong>
          <p>Contacting the Duffel Test Mode provider.</p>
        </div>
      )}

      {!searching && searched && (
        <div className="flight-results">
          <div className="flight-results-heading">
            <div>
              <h2>Available flights</h2>
              <p>{offers.length} offer{offers.length === 1 ? '' : 's'} returned by the provider.</p>
            </div>
            <span className="provider-label">{provider}</span>
          </div>

          {requestId && (
            <p className="request-id">Search request: {requestId}</p>
          )}

          {offers.length === 0 ? (
            <div className="panel flight-message">
              <Plane size={25} />
              <strong>No flights found</strong>
              <p>Try another date or different airports.</p>
            </div>
          ) : (
            <div className="flight-offers-list">
              {offers.map((offer, index) => (
                <FlightOfferCard
                  key={offer.id || index}
                  offer={offer}
                  index={index}
                  onSelect={selectFlight}
                  selected={selectedOffer?.id === offer.id}
                />
              ))}
            </div>
          )}

          <p className="flight-disclaimer">
            These are Test Mode offers. Prices and availability are subject to
            provider response and offer expiry. No real ticket is issued.
          </p>
        </div>
      )}

      {selectedOffer && (
        <form className="panel passenger-form-panel" onSubmit={submitBooking}>
          <div className="panel-heading">
            <div>
              <h2>Passenger details</h2>
              <p>Enter details for each adult travelling on this offer.</p>
            </div>
            <span className="test-badge">TEST MODE</span>
          </div>

          <div className="selected-flight-summary">
            <strong>{selectedOffer.owner?.name || 'Selected airline'}</strong>
            <span>
              {selectedOffer.total_currency} {selectedOffer.total_amount}
            </span>
            <small>Offer ID: {selectedOffer.id}</small>
          </div>
          <div className="form-group">
            <label htmlFor="booking-customer">Associate Existing Customer (Optional)</label>

            <select
              id="booking-customer"
              value={selectedCustomerId}
              onChange={(e) => setSelectedCustomerId(e.target.value)}
            >
              <option value="">No customer selected</option>

              {customers.map(customer => (
                <option key={customer.id} value={customer.id}>
                  {customer.display_name} {customer.email ? `(${customer.email})` : ''}
                </option>
              ))}
            </select>

            <small>
              Select an existing customer to link this booking to their record.
            </small>
          </div>
          {passengers.map((passenger, index) => (

            <div className="passenger-entry" key={passenger.provider_passenger_id}>
              <h3>Adult passenger {index + 1}</h3>

              <div className="form-grid">
                <label>
                  Title
                  <select
                    required
                    value={passenger.title}
                    onChange={event =>
                      updatePassenger(index, 'title', event.target.value)
                    }
                  >
                    <option value="mr">Mr</option>
                    <option value="ms">Ms</option>
                    <option value="mrs">Mrs</option>
                    <option value="miss">Miss</option>
                  </select>
                </label>

                <label>
                  First / given name
                  <input
                    required
                    maxLength={100}
                    value={passenger.given_name}
                    onChange={event =>
                      updatePassenger(index, 'given_name', event.target.value)
                    }
                  />
                </label>

                <label>
                  Last / family name
                  <input
                    required
                    maxLength={100}
                    value={passenger.family_name}
                    onChange={event =>
                      updatePassenger(index, 'family_name', event.target.value)
                    }
                  />
                </label>

                <label>
                  Date of birth
                  <input
                    required
                    type="date"
                    max={new Date().toISOString().slice(0, 10)}
                    value={passenger.born_on}
                    onChange={event =>
                      updatePassenger(index, 'born_on', event.target.value)
                    }
                  />
                </label>

                <label>
                  Gender
                  <select
                    required
                    value={passenger.gender}
                    onChange={event =>
                      updatePassenger(index, 'gender', event.target.value)
                    }
                  >
                    <option value="m">Male</option>
                    <option value="f">Female</option>
                  </select>
                </label>

                <label>
                  Email
                  <input
                    required
                    type="email"
                    maxLength={254}
                    value={passenger.email}
                    onChange={event =>
                      updatePassenger(index, 'email', event.target.value)
                    }
                    placeholder="passenger@example.com"
                  />
                </label>

                <label>
                  Phone number
                  <input
                    required
                    type="tel"
                    minLength={5}
                    maxLength={40}
                    value={passenger.phone_number}
                    onChange={event =>
                      updatePassenger(index, 'phone_number', event.target.value)
                    }
                    placeholder="+923001234567"
                  />
                </label>
              </div>
            </div>
          ))}

          <div className="form-actions">
            <button
              type="button"
              className="secondary-button"
              disabled={bookingLoading}
              onClick={() => {
                setSelectedOffer(null)
                setPassengers([])
                setBookingError('')
              }}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="primary-button"
              disabled={bookingLoading}
            >
              {bookingLoading ? 'Creating test booking...' : 'Confirm test booking'}
            </button>
          </div>

          <p className="flight-disclaimer">
            By submitting, you create a Duffel Test Mode hold order. No real payment or ticket issuance occurs.
          </p>
        </form>
      )}
    </div>
  )
}

function FlightOfferCard({ offer, index, onSelect, selected }) {
  const slices = Array.isArray(offer.slices) ? offer.slices : []
  const firstSlice = slices[0]
  const segments = firstSlice?.segments || []
  const firstSegment = segments[0]

  const airline =
    offer.owner?.name ||
    firstSegment?.operating_carrier?.name ||
    firstSegment?.marketing_carrier?.name ||
    'Airline not specified'

  const amount = offer.total_amount
  const currency = offer.total_currency || ''
  const passengerCount = Array.isArray(offer.passengers)
    ? offer.passengers.length
    : 0

  const expired = offer.expires_at
    ? new Date(offer.expires_at).getTime() <= Date.now()
    : false

  const canSelect =
    offer.live_mode === false &&
    !expired &&
    passengerCount > 0 &&
    offer.id

  return (
    <article className="panel flight-offer-card">
      <div className="offer-topline">
        <div>
          <span className="offer-number">OPTION {index + 1}</span>
          <h3>{airline}</h3>
        </div>
        <div className="offer-price">
          <strong>
            {amount != null ? `${currency} ${amount}` : 'Price unavailable'}
          </strong>
          <small>Total offer price</small>
        </div>
      </div>

      {slices.map((slice, sliceIndex) => {
        const sliceSegments = slice.segments || []
        const start = sliceSegments[0]
        const end = sliceSegments[sliceSegments.length - 1]
        const stops = Math.max(sliceSegments.length - 1, 0)

        return (
          <div className="offer-route" key={slice.id || sliceIndex}>
            <div className="route-airport">
              <strong>{start?.origin?.iata_code || '—'}</strong>
              <span>{formatFlightTime(start?.departing_at)}</span>
              <small>{start?.origin?.city_name || start?.origin?.name || ''}</small>
            </div>

            <div className="route-middle">
              <span>{formatDuration(slice.duration)}</span>
              <div className="route-line"><span /></div>
              <small>
                {stops === 0 ? 'Non-stop' : `${stops} stop${stops > 1 ? 's' : ''}`}
              </small>
            </div>

            <div className="route-airport route-arrival">
              <strong>{end?.destination?.iata_code || '—'}</strong>
              <span>{formatFlightTime(end?.arriving_at)}</span>
              <small>{end?.destination?.city_name || end?.destination?.name || ''}</small>
            </div>
          </div>
        )
      })}

      <div className="offer-details">
        <span>{segments.length} flight segment{segments.length === 1 ? '' : 's'}</span>
        <span>{passengerCount} passenger record(s)</span>
        <span>{offer.live_mode === false ? 'Test offer' : 'Provider offer'}</span>
      </div>

      <details className="offer-segment-details">
        <summary>View flight details</summary>
        {slices.map((slice, sliceIndex) => (
          <div key={slice.id || sliceIndex}>
            {slice.segments?.map((segment, segmentIndex) => (
              <div className="segment-row" key={segment.id || segmentIndex}>
                <div>
                  <strong>
                    {segment.marketing_carrier?.name ||
                      segment.operating_carrier?.name || 'Airline'}
                  </strong>
                  <small>
                    {segment.marketing_carrier?.iata_code || ''}
                    {segment.marketing_carrier_flight_number
                      ? ` ${segment.marketing_carrier_flight_number}`
                      : ''}
                  </small>
                </div>
                <div>
                  <span>{airportName(segment.origin)}</span>
                  <small>{formatFlightTime(segment.departing_at)}</small>
                </div>
                <div>
                  <span>{airportName(segment.destination)}</span>
                  <small>{formatFlightTime(segment.arriving_at)}</small>
                </div>
              </div>
            ))}
          </div>
        ))}
      </details>

      <div className="offer-footer">
        <span>Offer ID: {offer.id || 'Unavailable'}</span>
        <span>
          {expired
            ? 'Offer expired'
            : offer.expires_at
              ? `Expires ${formatFlightTime(offer.expires_at)}`
              : 'Offer expiry not provided'}
        </span>
      </div>

      <div className="offer-select-action">
        <button
          type="button"
          className="primary-button"
          disabled={!canSelect}
          onClick={() => onSelect(offer)}
        >
          {selected ? 'Selected' : expired ? 'Offer expired' : 'Select flight'}
        </button>
        {!canSelect && !expired && (
          <small>This offer is not currently eligible for Test Mode booking.</small>
        )}
      </div>
    </article>
  )
}


function EmptyRow({ columns, text }) {
  return <tr><td colSpan={columns} className="empty-row">{text}</td></tr>
}

export default App
