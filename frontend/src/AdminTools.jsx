import { useState } from 'react'
import { apiRequest, download } from './api'
import { Chart } from './Workspace'
import { DataTable, Loading, Pagination, Status } from './workspace-data'
import { timestamp, useAction, useResource } from './workspace-hooks'

const roles = { manager: 'Manager', booking_agent: 'Booking agent', support_agent: 'Support agent' }
const optionRoles = Object.entries(roles).map(([value, label]) => <option key={value} value={value}>{label}</option>)
const transactionStates = ['pending', 'settled', 'failed']

export default function AdminTools({ page, user }) {
  if (page === 'employees') return <Employees />
  if (['payments', 'refunds', 'finance'].includes(page)) {
    return <Finance kind={page === 'finance' ? 'expenses' : page} writable={user.permissions.includes('finance.write')} />
  }
  if (page === 'cancellations') return <Cancellations />
  if (page === 'notifications') return <SendNotification />
  if (page === 'reports') return <Reports finance={user.permissions.includes('finance.read')} />
  if (page === 'support') return <SupportInbox />
  if (page === 'audit') return <Audit />
  return <Settings />
}

function Employees() {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const employees = useResource('/admin/employees?offset=' + (page * 50), revision)
  const permissions = useResource('/admin/roles', revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  return (
    <>
      <section className="panel data-panel">
        <h2>Invite employee</h2>
        <form className="filter-row" onSubmit={async event => {
          event.preventDefault()
          const form = event.currentTarget
          const body = Object.fromEntries(new FormData(form))
          if (await act(() => apiRequest('/admin/employees', { method: 'POST', body }), 'Invitation sent.')) form.reset()
        }}>
          <label>Email<input name="email" type="email" required /></label>
          <label>Role<select name="role">{optionRoles}</select></label>
          <button className="primary-button" type="submit" disabled={state.pending}>Send invitation</button>
        </form>
      </section>
      <Status state={state} />
      <Loading result={employees}>{rows => <>
        <DataTable title="Employees" rows={rows} columns={[
          ['Email', 'email'], ['Joined', row => timestamp(row.created_at)],
          ['Account', row => row.verified ? (row.active ? 'Active' : 'Inactive') : 'Awaiting activation'],
          ['Manage', row => <form className="inline-form" onSubmit={event => {
            event.preventDefault()
            const fields = new FormData(event.currentTarget)
            const body = { role: fields.get('role'), active: fields.has('active') }
            if (!body.active && row.active && !window.confirm('Deactivate this employee and revoke their sessions?')) return
            act(() => apiRequest('/admin/employees/' + row.id, { method: 'PATCH', body }), 'Employee updated.')
          }}>
            <select name="role" aria-label={'Role for ' + row.email} defaultValue={row.role}>{optionRoles}</select>
            <label><input name="active" type="checkbox" defaultChecked={row.active} /> Active</label>
            <button className="secondary-button" type="submit" disabled={state.pending}>Save</button>
            {!row.verified && row.active && <button className="secondary-button" type="button" disabled={state.pending} onClick={() =>
              act(() => apiRequest('/admin/employees/' + row.id + '/invite', { method: 'POST' }), 'Invitation sent.')}>Resend invitation</button>}
          </form>],
        ]} />
        <Pagination page={page} rows={rows.length} onChange={setPage} />
      </>}</Loading>
      <Loading result={permissions}>{result => <RoleEditor result={result} />}</Loading>
    </>
  )
}

function RoleEditor({ result }) {
  const [role, setRole] = useState('manager')
  const [values, setValues] = useState(result.roles)
  const [act, state] = useAction()
  return (
    <section className="panel data-panel">
      <h2>Role permissions</h2>
      <form className="field-stack" onSubmit={event => {
        event.preventDefault()
        if (window.confirm('Apply these permissions to all employees with this role?')) {
          act(() => apiRequest('/admin/roles/' + role, { method: 'PUT', body: { permissions: values[role] } }), 'Role permissions updated.')
        }
      }}>
        <label>Employee role<select value={role} onChange={event => setRole(event.target.value)}>{optionRoles}</select></label>
        <div className="permissions-grid">{result.assignable.map(permission => (
          <label key={permission}><input type="checkbox" checked={values[role].includes(permission)} onChange={event => {
            const next = event.target.checked ? [...values[role], permission] : values[role].filter(value => value !== permission)
            setValues({ ...values, [role]: next })
          }} /> {permission}</label>
        ))}</div>
        <button className="primary-button" type="submit" disabled={state.pending}>Save role permissions</button>
      </form>
      <Status state={state} />
    </section>
  )
}

function Finance({ kind, writable }) {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const [dates, setDates] = useState({})
  const endpoint = '/admin/finance/' + kind
  const path = endpoint + '?' + new URLSearchParams({ ...dates, offset: page * 50 })
  const result = useResource(path, revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  const suffix = kind === 'payments' ? ['Booking ID', 'booking_id'] : ['Payment ID', 'payment_id']
  const cols = [
    ['Reference', 'reference'], ['Transaction date', 'occurred_on'], ['Currency', 'currency'], ['Amount', 'amount'],
    kind === 'expenses' ? ['Category', 'category'] : ['Status', 'status'],
  ]
  if (kind !== 'expenses') {
    cols.push(suffix, ['Record ID', 'id'])
    if (writable) cols.push(['Actions', row => row.status === 'pending' && <div className="inline-form">
      {['settled', 'failed'].map(status => <button className="secondary-button" type="button" key={status} disabled={state.pending}
        onClick={() => {
          if (window.confirm('Record the external transaction as ' + status + '?')) act(() =>
            apiRequest('/admin/finance/transactions/' + kind + '/' + row.id, { method: 'PATCH', body: { status } }))
        }}>Mark {status}</button>)}
    </div>])
  }
  return (
    <>
      {writable && <section className="panel data-panel">
        <h2>Record {kind === 'expenses' ? 'an expense' : 'an external ' + kind.slice(0, -1)}</h2>
        <form className="filter-row" onSubmit={async event => {
          event.preventDefault()
          const form = event.currentTarget
          const body = Object.fromEntries(new FormData(form))
          if (await act(() => apiRequest(endpoint, { method: 'POST', body }))) form.reset()
        }}>
          <label>Reference<input name="reference" maxLength="120" required /></label>
          <label>Currency<input name="currency" pattern="[A-Z]{3}" placeholder="USD" maxLength="3" required /></label>
          <label>Amount<input name="amount" type="number" min="0.000001" step="0.000001" required /></label>
          <label>Transaction date<input name="occurred_on" type="date" required /></label>
          {kind === 'expenses' ? <label>Category<input name="category" maxLength="100" required /></label> : <>
            <label>{suffix[0]}<input name={suffix[1]} required /></label>
            <label>Status<select name="status">{transactionStates.map(status => <option key={status}>{status}</option>)}</select></label>
          </>}
          <button className="primary-button" type="submit" disabled={state.pending}>Record transaction</button>
        </form>
      </section>}
      {kind === 'expenses' && <FinanceReports revision={revision} />}
      <form className="filter-row" onSubmit={event => {
        event.preventDefault()
        setPage(0)
        setDates(Object.fromEntries([...new FormData(event.currentTarget)].filter(([, value]) => value)))
      }}>
        <label>From<input name="date_from" type="date" /></label>
        <label>Through<input name="date_to" type="date" /></label>
        <button className="secondary-button" type="submit">Apply dates</button>
        <button className="secondary-button" type="button" disabled={state.pending} onClick={() => act(
          () => download(endpoint + '?' + new URLSearchParams({ ...dates, export: 'csv' }), kind + '.csv'), 'CSV downloaded.',
        )}>Export CSV</button>
      </form>
      <Status state={state} />
      <Loading result={result}>{rows => <>
        <DataTable title={kind[0].toUpperCase() + kind.slice(1)} columns={cols} rows={rows} />
        <Pagination page={page} rows={rows.length} onChange={setPage} />
      </>}</Loading>
    </>
  )
}

function FinanceReports({ revision = 0 }) {
  const [filters, setFilters] = useState({ interval: 'month' })
  const path = '/admin/finance/reports?' + new URLSearchParams(filters)
  const result = useResource(path, revision)
  const [act, state] = useAction()
  return (
    <>
      <form className="filter-row" onSubmit={event => {
        event.preventDefault()
        setFilters(Object.fromEntries([...new FormData(event.currentTarget)].filter(([, value]) => value)))
      }}>
        <label>From<input name="date_from" type="date" /></label>
        <label>Through<input name="date_to" type="date" /></label>
        <label>Group by<select name="interval"><option value="month">Month</option><option value="day">Day</option></select></label>
        <button className="secondary-button" type="submit">Apply report dates</button>
        <button className="secondary-button" type="button" disabled={state.pending}
          onClick={() => act(() => download(path + '&export=csv', 'finance-report.csv'), 'CSV downloaded.')}>Export report</button>
      </form>
      <Status state={state} />
      <Loading result={result}>{rows => <DataTable title="Collections and refunds by currency" empty="No settled activity in this period."
        rows={rows.map(row => ({ ...row, key: row.period + row.currency }))}
        columns={[
          ['Period (UTC)', 'period'], ['Currency', 'currency'], ['Collected', 'collected'],
          ['Refunded', 'refunded'], ['Net collected', 'net_collected'], ['Expenses', 'expenses'],
        ]} />}</Loading>
    </>
  )
}

function Reports({ finance }) {
  const result = useResource('/admin/reports')
  return (
    <>
      <Loading result={result}>{data => <div className="module-grid">
        <Chart title="Daily bookings" rows={data.daily_bookings} />
        <Chart title="Monthly bookings" rows={data.monthly_bookings} />
        <Chart title="Customer growth" rows={data.customer_growth} />
        <Chart title="Bookings by marketing airline" rows={data.airline_bookings} />
      </div>}</Loading>
      {finance && <FinanceReports />}
    </>
  )
}

function Cancellations() {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const rows = useResource('/admin/cancellations?offset=' + (page * 50), revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  return (
    <>
      <p>Review the request, cancel the order in Duffel when appropriate, then verify the provider outcome here.</p>
      <Status state={state} />
      <Loading result={rows}>{data => <>
        <DataTable rows={data.map(row => ({ ...row, id: row.booking_id }))} columns={[
          ['Booking ID', 'booking_id'], ['Reason', 'reason'], ['Status', 'status'],
          ['Requested', row => timestamp(row.created_at)],
          ['Provider refund', row => row.provider_refund_amount == null ? '—' : row.provider_refund_currency + ' ' + row.provider_refund_amount],
          ['Actions', row => row.status === 'requested' && <div className="inline-form">
            <button type="button" className="secondary-button" disabled={state.pending} onClick={() =>
              act(() => apiRequest('/admin/cancellations/' + row.booking_id + '/sync', { method: 'POST' }), 'Provider cancellation verified.')}>
              Verify with Duffel
            </button>
            <form className="inline-form" onSubmit={event => {
              event.preventDefault()
              const body = Object.fromEntries(new FormData(event.currentTarget))
              if (window.confirm('Decline this request and notify the requester?')) {
                act(() => apiRequest('/admin/cancellations/' + row.booking_id + '/decline', { method: 'POST', body }), 'Request declined.')
              }
            }}>
              <label>Decline reason <input name="reason" maxLength="500" required /></label>
              <button type="submit" className="secondary-button" disabled={state.pending}>Decline request</button>
            </form>
          </div>],
        ]} />
        <Pagination page={page} rows={data.length} onChange={setPage} />
      </>}</Loading>
    </>
  )
}

function SendNotification() {
  const [act, state] = useAction()
  return (
    <section className="panel data-panel">
      <h2>Send an in-app notification</h2>
      <form className="field-stack" onSubmit={async event => {
        event.preventDefault()
        const form = event.currentTarget
        const body = Object.fromEntries(new FormData(form))
        if (await act(() => apiRequest('/admin/notifications', { method: 'POST', body }), 'Notification sent.')) form.reset()
      }}>
        <label>Customer ID<input name="customer_id" required /></label>
        <label>Subject<input name="subject" maxLength="140" required /></label>
        <label>Message<textarea name="message" rows="4" maxLength="1000" required /></label>
        <button className="primary-button" type="submit" disabled={state.pending}>Send notification</button>
      </form>
      <Status state={state} />
    </section>
  )
}

function Audit() {
  const [page, setPage] = useState(0)
  const [actor, setActor] = useState('')
  const result = useResource('/admin/audit?' + new URLSearchParams({ offset: page * 50, ...(actor ? { actor_id: actor } : {}) }))
  return (
    <>
      <form className="filter-row" onSubmit={event => {
        event.preventDefault()
        setPage(0)
        setActor(new FormData(event.currentTarget).get('actor').trim())
      }}>
        <label>Employee user ID<input name="actor" /></label>
        <button className="secondary-button" type="submit">Filter activity</button>
      </form>
      <Loading result={result}>{rows => <>
        <DataTable columns={[
          ['Time', row => timestamp(row.created_at)], ['Action', 'action'], ['Actor ID', 'actor_id'], ['Resource ID', 'resource_id'],
        ]} rows={rows} />
        <Pagination page={page} rows={rows.length} onChange={setPage} />
      </>}</Loading>
    </>
  )
}

function SupportInbox() {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const result = useResource('/admin/support?offset=' + (page * 50), revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  return <>
    <Status state={state} />
    <Loading result={result}>{rows => <>
      <ul className="notification-list">{rows.map(row =>
        <li className="panel data-panel" key={row.id}>
          <h2>{row.subject}</h2><p>{row.message}</p>
          {row.response ? <p><strong>Reply</strong> {row.response}</p> :
            <form className="field-stack" onSubmit={event => {
              event.preventDefault()
              const body = Object.fromEntries(new FormData(event.currentTarget))
              act(() => apiRequest('/admin/support/' + row.id + '/reply', { method: 'POST', body }), 'Reply sent.')
            }}>
              <label>Reply<textarea name="response" required maxLength="2000" rows="3" /></label>
              <button type="submit" className="primary-button" disabled={state.pending}>Send reply</button>
            </form>}
        </li>)}</ul>
      {!rows.length && <p className="empty-message">No support requests.</p>}
      <Pagination page={page} rows={rows.length} onChange={setPage} />
    </>}</Loading>
  </>
}

function Settings() {
  const result = useResource('/admin/settings')
  return <Loading result={result}>{settings => (
    <section className="panel data-panel"><h2>Service configuration</h2>
      <dl className="detail-list">
        {[
          ['Environment', settings.environment], ['Flight provider', settings.flight_provider],
          ['Account email', settings.account_email_configured ? 'Configured' : 'Unavailable'],
          ['Travel assistant', settings.ai_configured ? 'Configured' : 'Unavailable'], ['Reporting time zone', settings.reporting_timezone],
        ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
    </section>
  )}</Loading>
}
