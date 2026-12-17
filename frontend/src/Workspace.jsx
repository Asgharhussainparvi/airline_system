import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Bell, Plane, Ticket } from 'lucide-react'
import { AirlinesPage, BookingsPage, CustomersPage, FlightSearchPage } from './LegacyPages'
import { apiRequest, download } from './api'
import { DataTable, Loading, Pagination, Status } from './workspace-data'
import { timestamp, useAction, useResource } from './workspace-hooks'

const AgentChat = lazy(() => import('./AgentChat'))
const AdminTools = lazy(() => import('./AdminTools'))
const TravelerTools = lazy(() => import('./TravelerTools'))

const statisticLabels = {
  total_bookings: 'Total bookings', todays_bookings: 'Today (UTC)', total_customers: 'Customers',
  active_airlines: 'Active airlines', pending_bookings: 'Pending', confirmed_bookings: 'Confirmed',
  cancelled_bookings: 'Cancelled', unread_notifications: 'Unread notifications',
}

export default function Workspace({ page, user, onLogout }) {
  const customer = user.role === 'customer'
  if (page === 'dashboard') return <Overview customer={customer} />
  if (page === 'bookings' || page === 'trips' || (!customer && page === 'passengers')) {
    return <Bookings customer={customer} mode={page} user={user} />
  }
  if (page === 'flights') return <FlightSearch user={user} />
  if (page === 'agent') return <Suspense fallback={<p role="status">Loading travel assistant…</p>}><AgentChat apiRequest={apiRequest} /></Suspense>
  if (page === 'customers' || page === 'airlines') return <Directory page={page} user={user} />
  return customer ? <TravelerTools page={page} onLogout={onLogout} /> : <AdminTools page={page} user={user} />
}

function Overview({ customer }) {
  const result = useResource(customer ? '/customer/dashboard' : '/admin/dashboard')
  return (
    <>
      {customer && (
        <div className="trip-hero">
          <div>
            <h2>Where are you flying next?</h2>
            <Link className="primary-button" to="/customer/flights">Search flights <ArrowUpRight size={17} /></Link>
          </div>
        </div>
      )}
      <Loading result={result}>{data => (
        <>
          <section className="metric-grid" aria-label="Overview statistics">
            {Object.entries(statisticLabels).filter(([key]) => key in data).map(([key, label]) => (
              <div className="metric-card" key={key}><span>{label}</span><strong>{data[key].toLocaleString()}</strong></div>
            ))}
          </section>
          {customer ? <div className="portal-links">
            <Link to="/customer/bookings"><Ticket /> My bookings <ArrowUpRight size={16} /></Link>
            <Link to="/customer/trips"><Plane /> My trips <ArrowUpRight size={16} /></Link>
            <Link to="/customer/notifications"><Bell /> Notifications <ArrowUpRight size={16} /></Link>
          </div> : <div className="dashboard-insights">
            {data.status_distribution && <Chart title="Booking status" rows={Object.entries(data.status_distribution)
              .map(([label, count]) => ({ label: label === 'created' ? 'Pending' : label, count }))} />}
            {['collected', 'refunded'].filter(key => key in data).map(key => (
              <section className="panel data-panel" key={key}>
                <h2>{key === 'collected' ? 'Collected payments' : 'Settled refunds'}</h2>
                {Object.entries(data[key]).length ? Object.entries(data[key]).map(([currency, amount]) =>
                  <p className="currency-line" key={currency}>{currency} <strong>{amount}</strong></p>
                ) : <p className="empty-message">No settled transactions.</p>}
              </section>
            ))}
          </div>}
        </>
      )}</Loading>
    </>
  )
}

export function Chart({ title, rows }) {
  const peak = Math.max(1, ...rows.map(row => row.count))
  return (
    <section className="panel data-panel chart-panel">
      <h2>{title}</h2>
      {rows.length ? <ul>{rows.map(row => (
        <li key={row.label}><span>{row.label}</span><meter min={0} max={peak} value={row.count} /><strong>{row.count}</strong></li>
      ))}</ul> : <p className="empty-message">No activity for this period.</p>}
    </section>
  )
}

function Directory({ page, user }) {
  const [number, setNumber] = useState(0)
  const [revision, setRevision] = useState(0)
  const [search, setSearch] = useState('')
  const isCustomer = page === 'customers'
  const result = useResource('/' + page + '?offset=' + (number * 50) + (isCustomer ? '&q=' + encodeURIComponent(search) : ''), revision)
  const [create, status] = useAction(() => setRevision(revision + 1))
  const canCreate = user.permissions.includes(isCustomer ? 'customer.write' : 'airline.write')
  const onCreate = canCreate ? payload => create(() => apiRequest('/' + page, { method: 'POST', body: payload })) : null
  return (
    <>
      {isCustomer && <form className="filter-row" onSubmit={event => {
        event.preventDefault()
        setNumber(0)
        setSearch(new FormData(event.currentTarget).get('q'))
      }}>
        <label>Customer name<input name="q" type="search" maxLength="100" /></label>
        <button className="secondary-button" type="submit">Search</button>
      </form>}
      <Status state={status} />
      <Loading result={result}>{rows => (
        <>
          {isCustomer ? <CustomersPage customers={rows} onCreate={onCreate} /> : <AirlinesPage airlines={rows} onCreate={onCreate} />}
          <Pagination page={number} rows={rows.length} onChange={setNumber} />
        </>
      )}</Loading>
    </>
  )
}

function Bookings({ customer, mode, user }) {
  const [page, setPage] = useState(0)
  const [trip, setTrip] = useState('upcoming')
  const [revision, setRevision] = useState(0)
  const [filters, setFilters] = useState({})
  const params = new URLSearchParams({ ...filters, offset: page * 50 })
  if (mode === 'trips') params.set('trip', trip)
  const result = useResource('/bookings?' + params, revision)
  const can = permission => user.permissions.includes(permission)
  return (
    <>
      {mode === 'trips' ? <div className="tab-row">
        {['upcoming', 'past'].map(value => <button key={value} className="secondary-button" type="button"
          aria-pressed={trip === value} onClick={() => { setTrip(value); setPage(0) }}>{value === 'upcoming' ? 'Upcoming trips' : 'Past trips'}</button>)}
      </div> : <form className="filter-row" onSubmit={event => {
        event.preventDefault()
        setPage(0)
        setFilters(Object.fromEntries([...new FormData(event.currentTarget)].filter(([, value]) => value)))
      }}>
        <label>Search<input name="q" placeholder={customer ? 'Booking reference' : 'Reference or customer name'} maxLength="100" /></label>
        <label>Status<select name="status"><option value="">All</option><option value="created">Pending</option>
          <option value="confirmed">Confirmed</option><option value="cancelled">Cancelled</option><option value="failed">Failed</option></select></label>
        <label>Booked from<input name="date_from" type="date" /></label>
        <label>Booked through<input name="date_to" type="date" /></label>
        <button className="secondary-button" type="submit">Apply filters</button>
      </form>}
      <Loading result={result}>{rows => (
        <>
          {mode === 'passengers' ? (
            <DataTable title="Passengers on matching bookings" columns={[
              ['Passenger', row => row.given_name + ' ' + row.family_name], ['Date of birth', 'born_on'], ['Email', 'email'], ['Booking', 'reference'],
            ]} rows={rows.flatMap(row => row.passengers.map(passenger => ({ ...passenger, reference: row.provider_reference || row.id })))} />
          ) : (
            <BookingsPage bookings={rows} apiRequest={apiRequest} onRefresh={() => setRevision(revision + 1)}
              can={can} renderDetails={booking => <BookingExtras key={booking.id} booking={booking} finance={can('finance.read')} />} />
          )}
          <Pagination page={page} rows={rows.length} onChange={setPage} />
        </>
      )}</Loading>
    </>
  )
}

function BookingExtras({ booking, finance }) {
  const [revision, setRevision] = useState(0)
  const base = '/bookings/' + booking.id
  const history = useResource(base + '/history')
  const itinerary = useResource(base + '/itinerary')
  const cancellation = useResource(base + '/cancellation', revision)
  const finances = useResource(finance ? base + '/finance' : null)
  const refunds = useResource(!finance ? base + '/refunds' : null)
  const [action, state] = useAction()
  return (
    <section className="panel data-panel booking-extras">
      <h2>Itinerary and history</h2>
      <Loading result={itinerary}>{rows => rows.length ? <ul>{rows.map((row, index) => (
        <li key={index}>{row.origin} → {row.destination} · {row.airline} · {row.departing_at?.replace('T', ' ')}</li>
      ))}</ul> : <p>No provider itinerary is available.</p>}</Loading>
      <Loading result={history}>{rows => rows.length > 0 && <ul className="history-list">{rows.map((row, index) =>
        <li key={index}>{row.action.replace('booking.', '').replaceAll('_', ' ')} <time>{timestamp(row.created_at)}</time></li>)}</ul>}</Loading>
      {booking.provider_reference && booking.provider === 'duffel_test' && !booking.live_mode && <button
        className="secondary-button" type="button" disabled={state.pending} onClick={() => action(
          () => download(base + '/itinerary.pdf', 'itinerary-' + booking.id + '.pdf'), 'Itinerary downloaded.',
        )}>Download itinerary PDF</button>}
      <Loading result={cancellation}>{record => record ? <p>Cancellation request <strong>{record.status}</strong></p> :
        booking.provider_reference && !['cancelled', 'failed'].includes(booking.status) && (
          <form className="filter-row" onSubmit={async event => {
            event.preventDefault()
            const reason = new FormData(event.currentTarget).get('reason')
            if (await action(() => apiRequest(base + '/cancellation', { method: 'POST', body: { reason } }), 'Cancellation requested.')) {
              setRevision(revision + 1)
            }
          }}>
            <label>Cancellation reason<input required name="reason" maxLength="500" /></label>
            <button className="secondary-button" type="submit" disabled={state.pending}>Request cancellation</button>
          </form>
        )}
      </Loading>
      {!finance && <Loading result={refunds}>{rows => rows.length > 0 && <DataTable
        title="Refund activity" rows={rows} columns={[
          ['Amount', row => row.currency + ' ' + row.amount], ['Status', 'status'], ['Date', 'occurred_on'],
        ]} />}</Loading>}
      {finance && <Loading result={finances}>{values => <dl className="detail-list">
        {[
          ['Booking amount', values.booking_amount], ['Collected', values.collected],
          ['Outstanding', values.outstanding], ['Refunded', values.refunded], ['Net collected', values.net_collected],
        ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value == null ? '—' : [values.currency, value].filter(Boolean).join(' ')}</dd></div>)}
      </dl>}</Loading>}
      <Status state={state} />
    </section>
  )
}

function FlightSearch({ user }) {
  const customers = useResource(user.permissions.includes('customer.read') ? '/customers' : null)
  return <FlightSearchPage apiRequest={apiRequest} customers={customers.data || []} customerPortal={user.role === 'customer'} />
}
