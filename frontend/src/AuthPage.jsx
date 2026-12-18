import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { ArrowRight, Plane } from 'lucide-react'
import { login, publicRequest } from './api'
import { homeFor } from './routes'

const titles = {
  login: 'Sign in',
  register: 'Create your traveler account',
  'forgot-password': 'Reset your password',
  'reset-password': 'Choose a password',
}

export default function AuthPage({ mode, user, onLogin }) {
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [complete, setComplete] = useState(false)
  const isLogin = mode === 'login'
  const isReset = mode === 'reset-password'
  const token = new URLSearchParams(window.location.hash.slice(1)).get('token')

  if (user) return <Navigate to={homeFor(user)} replace />

  async function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    setError('')
    setPending(true)
    try {
      if (isLogin) {
        onLogin(await login(data))
      } else {
        if (isReset) data.token = token
        await publicRequest('/auth/' + mode, data)
        if (isReset) window.history.replaceState(null, '', window.location.pathname)
        setComplete(true)
      }
    } catch (issue) {
      setError(issue.message)
    } finally {
      setPending(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-image">
        <Link to="/login" className="auth-brand"><Plane aria-hidden /> AirlineAI</Link>
        <div>
          <p className="auth-caption">AirlineAI</p>
          <h1>Your next journey starts here.</h1>
        </div>
      </section>
      <section className="auth-content">
        <div className="auth-card">
          <h2>{titles[mode]}</h2>
          {complete ? (
            <>
              <p role="status">{isReset ? 'Your password is ready. Sign in to continue.' :
                'If this email is eligible, we’ll send a link to continue.'}</p>
              <Link to="/login">Return to sign in</Link>
            </>
          ) : isReset && !token ? (
            <p role="alert">Open the password link from your email. <Link to="/forgot-password">Request another link</Link></p>
          ) : (
            <form onSubmit={submit} className="field-stack">
              {mode === 'register' && <label>Full name<input name="display_name" autoComplete="name" maxLength="100" required /></label>}
              {!isReset && <label>Email<input name="email" type="email" autoComplete="username" maxLength="254" required /></label>}
              {(isLogin || isReset) && (
                <label>Password
                  <input name="password" type="password" autoComplete={isLogin ? 'current-password' : 'new-password'}
                    minLength={isReset ? 12 : undefined} maxLength="128" required />
                </label>
              )}
              {error && <p className="inline-error" role="alert">{error}</p>}
              <button className="primary-button" disabled={pending} type="submit">
                {pending ? 'Please wait…' : isLogin ? 'Sign in' : isReset ? 'Set password' : 'Send email link'}
                <ArrowRight size={16} aria-hidden />
              </button>
            </form>
          )}
          {!complete && <div className="auth-links">
            {isLogin ? <><Link to="/forgot-password">Forgot password?</Link><Link to="/register">Create an account</Link></> :
              <Link to="/login">Back to sign in</Link>}
          </div>}
        </div>
      </section>
    </main>
  )
}
