import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Link, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import {
  Bell, Bot, BriefcaseBusiness, Building2, ChartNoAxesCombined, CircleHelp, CircleX,
  ClipboardList, ContactRound, CreditCard, LayoutDashboard, LogOut, Luggage, Menu,
  Plane, RotateCcw, Search, Settings, Ticket, UserRound, Users, Wallet,
} from 'lucide-react'
import { apiRequest, logout } from './api'
import AuthPage from './AuthPage'
import { availablePages, homeFor } from './routes'
import './App.css'
import './workspace.css'

const Workspace = lazy(() => import('./Workspace'))
const icons = {
  Bell, Bot, BriefcaseBusiness, Building2, ChartNoAxesCombined, CircleHelp, CircleX,
  ClipboardList, ContactRound, CreditCard, LayoutDashboard, Luggage, Search,
  Settings, Ticket, UserRound, Users, Wallet, RotateCcw,
}

function AccessGate({ user, portal, onLogout }) {
  const location = useLocation()
  if (!user) return <Navigate to="/login" replace />
  if ((portal === 'customer') !== (user.role === 'customer')) return <Navigate to={homeFor(user)} replace />
  const nav = availablePages(user)
  const section = location.pathname.split('/')[2] || 'dashboard'
  const page = nav.find(([key]) => key === section)
  if (!page) return <Navigate to={homeFor(user)} replace />
  return <Portal key={portal} user={user} portal={portal} nav={nav} page={page} onLogout={onLogout} />
}

function Portal({ user, portal, nav, page, onLogout }) {
  const [menuOpen, setMenuOpen] = useState(false)
  const [logoutError, setLogoutError] = useState('')
  const customer = portal === 'customer'
  const [section, title] = page

  async function endSession() {
    try {
      await logout()
      onLogout()
    } catch (error) {
      setLogoutError(error.message)
    }
  }

  const links = nav.map(([path, label, icon]) => {
    const Icon = icons[icon]
    return (
      <NavLink key={path} to={'/' + portal + '/' + path} className="nav-link" onClick={() => setMenuOpen(false)}>
        <Icon size={18} aria-hidden /> <span>{label}</span>
      </NavLink>
    )
  })

  return (
    <div className={'portal-frame ' + (customer ? 'traveler-portal' : 'staff-portal')}>
      <aside className={'portal-nav ' + (menuOpen ? 'is-open' : '')}>
        <Link to={homeFor(user)} className="portal-brand" onClick={() => setMenuOpen(false)}>
          <span className="brand-icon"><Plane size={22} aria-hidden /></span>
          <span><strong>AirlineAI</strong><small>{customer ? 'Traveler portal' : 'Operations'}</small></span>
        </Link>
        <nav aria-label={customer ? 'Customer navigation' : 'Operations navigation'}>{links}</nav>
      </aside>
      {menuOpen && <button type="button" className="menu-scrim" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
      <div className="portal-main">
        <header className="portal-topbar">
          <button className="icon-button portal-menu" type="button" onClick={() => setMenuOpen(!menuOpen)}
            aria-expanded={menuOpen} aria-label="Toggle navigation"><Menu size={21} /></button>
          <div className="portal-identity">
            <span className="environment-tag">Duffel test mode</span>
            <span className="account-email">{user.email}</span>
            <button className="secondary-button" type="button" onClick={endSession}><LogOut size={15} aria-hidden /> Sign out</button>
          </div>
        </header>
        <main className="portal-content">
          <h1>{title}</h1>
          {logoutError && <p className="inline-error" role="alert">{logoutError}</p>}
          <Suspense fallback={<p role="status">Loading workspace?</p>}>
            <Workspace key={section} page={section} user={user} onLogout={onLogout} />
          </Suspense>
        </main>
      </div>
    </div>
  )
}

function SessionApp() {
  const [session, setSession] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    apiRequest('/auth/me').then(
      user => { if (active) setSession({ user }) },
      error => { if (active) setSession(error.status === 401 ? {} : { error: error.message }) },
    )
    function expired() { setSession({}) }
    window.addEventListener('airline:session-expired', expired)
    return () => {
      active = false
      window.removeEventListener('airline:session-expired', expired)
    }
  }, [attempt])

  const { loading, user, error } = session
  if (loading) return <main className="startup" role="status">Opening AirlineAI?</main>
  if (error) return (
    <main className="startup"><p role="alert">{error}</p>
      <button className="primary-button" type="button" onClick={() => {
        setSession({ loading: true })
        setAttempt(attempt + 1)
      }}>Retry</button>
    </main>
  )
  const signedOut = () => setSession({})

  return (
    <Routes>
      {['login', 'register', 'forgot-password', 'reset-password'].map(mode => (
        <Route key={mode} path={'/' + mode} element={<AuthPage key={mode} mode={mode} user={user} onLogin={next => setSession({ user: next })} />} />
      ))}
      <Route path="/admin/*" element={<AccessGate user={user} portal="admin" onLogout={signedOut} />} />
      <Route path="/customer/*" element={<AccessGate user={user} portal="customer" onLogout={signedOut} />} />
      <Route path="*" element={<Navigate to={homeFor(user)} replace />} />
    </Routes>
  )
}

export default function App() {
  return <BrowserRouter><SessionApp /></BrowserRouter>
}
