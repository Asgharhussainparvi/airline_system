import { useState } from 'react'
import { Link } from 'react-router-dom'
import { apiRequest, clearSession } from './api'
import { DataTable, Loading, Pagination, Status } from './workspace-data'
import { timestamp, useAction, useResource } from './workspace-hooks'

export default function TravelerTools({ page, onLogout }) {
  if (page === 'profile') return <Profile onLogout={onLogout} />
  if (page === 'passengers') return <Travelers />
  if (page === 'support') return <Support />
  return <Notifications />
}

function Profile({ onLogout }) {
  const [revision, setRevision] = useState(0)
  const [profileRevision, setProfileRevision] = useState(0)
  const profile = useResource('/customer/profile', profileRevision)
  const sessions = useResource('/auth/sessions', revision)
  const [save, state] = useAction()
  const [sessionAction, sessionState] = useAction(() => setRevision(revision + 1))
  const [passwordAction, passwordState] = useAction()
  const [editing, setEditing] = useState(false)

  async function changePassword(event) {
    event.preventDefault()
    const body = Object.fromEntries(new FormData(event.currentTarget))
    if (await passwordAction(() => apiRequest('/auth/change-password', { method: 'POST', body }))) {
      clearSession()
      onLogout()
    }
  }

  return (
    <div className="module-grid">
      <Loading result={profile}>{model => (
        <section className="panel data-panel">
          <h2>Contact details</h2>
          {editing ? <form className="field-stack" onSubmit={async event => {
            event.preventDefault()
            const body = Object.fromEntries(new FormData(event.currentTarget))
            if (await save(() => apiRequest('/customer/profile', { method: 'PATCH', body }), 'Profile updated.')) {
              setEditing(false)
              setProfileRevision(profileRevision + 1)
            }
          }}>
            <label>Full name<input name="display_name" maxLength="100" defaultValue={model.display_name} required /></label>
            <label>Phone<input name="phone" type="tel" maxLength="40" defaultValue={model.phone || ''} /></label>
            <button className="primary-button" type="submit" disabled={state.pending}>Save profile</button>
          </form> : <>
            <dl className="detail-list"><div><dt>Name</dt><dd>{model.display_name}</dd></div>
              <div><dt>Email</dt><dd>{model.email}</dd></div>
              <div><dt>Phone</dt><dd>{model.phone || '—'}</dd></div>
            </dl>
            <button className="secondary-button" type="button" onClick={() => setEditing(true)}>Edit profile</button>
          </>}
          <Status state={state} />
        </section>
      )}</Loading>
      <section className="panel data-panel">
        <h2>Change password</h2>
        <form className="field-stack" onSubmit={changePassword}>
          <label>Current password<input type="password" name="current_password" autoComplete="current-password" maxLength="128" required /></label>
          <label>New password<input type="password" name="password" autoComplete="new-password" minLength="12" maxLength="128" required /></label>
          <button className="primary-button" type="submit" disabled={passwordState.pending}>Change password and sign out</button>
        </form>
        <Status state={passwordState} />
      </section>
      <div className="wide-module">
        <Loading result={sessions}>{rows => <DataTable title="Active sessions" rows={rows} columns={[
          ['Signed in', row => timestamp(row.created_at)], ['Expires', row => timestamp(row.expires_at)],
          ['Session', row => row.current ? 'Current session' : <button className="secondary-button" type="button" disabled={sessionState.pending}
            onClick={() => sessionAction(() => apiRequest('/auth/sessions/' + row.id, { method: 'DELETE' }), 'Session signed out.')}>Sign out</button>],
        ]} />}</Loading>
        <Status state={sessionState} />
      </div>
    </div>
  )
}

function Travelers() {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const result = useResource('/customer/passengers?offset=' + (page * 50), revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  return (
    <>
      <form className="panel data-panel filter-row" onSubmit={async event => {
        event.preventDefault()
        const form = event.currentTarget
        const body = Object.fromEntries(new FormData(form))
        if (await act(() => apiRequest('/customer/passengers', { method: 'POST', body }), 'Traveler saved.')) form.reset()
      }}>
        <label>Given name<input name="given_name" maxLength="100" required /></label>
        <label>Family name<input name="family_name" maxLength="100" required /></label>
        <label>Date of birth<input name="born_on" type="date" required /></label>
        <button className="primary-button" type="submit" disabled={state.pending}>Add traveler</button>
      </form>
      <Status state={state} />
      <Loading result={result}>{rows => <>
        <DataTable title="Saved travelers" rows={rows} columns={[
          ['Name', row => row.given_name + ' ' + row.family_name], ['Date of birth', 'born_on'],
          ['Actions', row => <button className="secondary-button" type="button" disabled={state.pending} onClick={() => {
            if (window.confirm('Remove this saved traveler?')) act(() => apiRequest('/customer/passengers/' + row.id, { method: 'DELETE' }), 'Traveler removed.')
          }}>Remove</button>],
        ]} />
        <Pagination page={page} rows={rows.length} onChange={setPage} />
      </>}</Loading>
    </>
  )
}

function Notifications() {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const result = useResource('/customer/notifications?offset=' + (page * 50), revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  return (
    <>
      <Status state={state} />
      <Loading result={result}>{rows => <>
        {rows.length ? <ul className="notification-list">{rows.map(row => (
          <li key={row.id} className="panel data-panel">
            <h2>{row.subject}</h2><p>{row.message}</p><time>{timestamp(row.created_at)}</time>
            {!row.read_at && <button className="secondary-button" type="button" disabled={state.pending}
              onClick={() => act(() => apiRequest('/customer/notifications/' + row.id + '/read', { method: 'POST' }), 'Marked as read.')}>Mark as read</button>}
          </li>
        ))}</ul> : <div className="panel data-panel"><p>No notifications yet.</p></div>}
        <Pagination page={page} rows={rows.length} onChange={setPage} />
      </>}</Loading>
    </>
  )
}

function Support() {
  const [page, setPage] = useState(0)
  const [revision, setRevision] = useState(0)
  const result = useResource('/customer/support?offset=' + (page * 50), revision)
  const [act, state] = useAction(() => setRevision(revision + 1))
  return (
    <div className="module-grid">
      <section className="panel data-panel">
        <h2>Manage an existing booking</h2>
        <p>Open your booking to view its itinerary, check its history, or submit a cancellation request.</p>
        <Link to="/customer/bookings">Open my bookings</Link>
      </section>
      <section className="panel data-panel">
        <h2>Plan a trip</h2>
        <p>The travel assistant can help you search for flights and review available offers.</p>
        <Link to="/customer/agent">Open the travel assistant</Link>
      </section>
      <section className="panel data-panel wide-module">
        <h2>Contact support</h2>
        <form className="field-stack" onSubmit={async event => {
          event.preventDefault()
          const form = event.currentTarget
          const body = Object.fromEntries(new FormData(form))
          if (await act(() => apiRequest('/customer/support', { method: 'POST', body }), 'Request sent.')) form.reset()
        }}>
          <label>Subject<input name="subject" required maxLength="140" /></label>
          <label>How can we help?<textarea name="message" required maxLength="2000" rows="4" /></label>
          <button type="submit" className="primary-button" disabled={state.pending}>Send request</button>
        </form>
        <Status state={state} />
      </section>
      <div className="wide-module">
        <Loading result={result}>{rows => <>
          <ul className="notification-list">{rows.map(row =>
            <li className="panel data-panel" key={row.id}><h2>{row.subject}</h2><p>{row.message}</p>
              <p>{row.response ? <><strong>Support reply</strong> {row.response}</> : 'Awaiting a reply.'}</p></li>)}</ul>
          <Pagination page={page} rows={rows.length} onChange={setPage} />
        </>}</Loading>
      </div>
    </div>
  )
}
