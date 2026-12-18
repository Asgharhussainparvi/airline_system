const base = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
let accessToken
let pendingRefresh
let pendingLogout

export function clearSession() {
  accessToken = null
}

async function fetchApi(path, { body, headers, ...options } = {}) {
  const response = await fetch(base + path, {
    ...options,
    body: body !== undefined && typeof body !== 'string' ? JSON.stringify(body) : body,
    cache: 'no-store',
    credentials: 'include',
    headers: {
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...(accessToken ? { Authorization: 'Bearer ' + accessToken } : {}),
      ...headers,
    },
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const detail = data?.detail
    const error = new Error(
      typeof detail === 'string' ? detail : detail?.[0]?.msg || 'Request failed (' + response.status + ')',
    )
    error.status = response.status
    throw error
  }
  return response
}

function refreshSession() {
  if (pendingLogout) return pendingLogout.then(() => refreshSession())
  if (!pendingRefresh) {
    const rotate = async () => {
      const response = await fetchApi('/auth/refresh', { method: 'POST' })
      accessToken = (await response.json()).access_token
    }
    const refresh = navigator.locks ? navigator.locks.request('airline-session', rotate) : rotate()
    pendingRefresh = refresh.catch(error => {
      if (error.status === 401) {
        clearSession()
        window.dispatchEvent(new Event('airline:session-expired'))
      }
      throw error
    }).finally(() => { pendingRefresh = null })
  }
  return pendingRefresh
}

async function authorized(path, options) {
  if (!accessToken) await refreshSession()
  const attemptedToken = accessToken
  try {
    return await fetchApi(path, options)
  } catch (error) {
    if (error.status !== 401) throw error
    if (accessToken === attemptedToken) await refreshSession()
    return fetchApi(path, options)
  }
}

export async function apiRequest(path, options) {
  const response = await authorized(path, options)
  return response.status === 204 ? null : response.json()
}

export async function publicRequest(path, body) {
  const response = await fetchApi(path, { method: 'POST', body })
  return response.status === 204 ? null : response.json()
}

export async function login(body) {
  accessToken = (await publicRequest('/auth/login', body)).access_token
  return apiRequest('/auth/me')
}

export function logout() {
  if (!pendingLogout) {
    const revoke = async () => {
      await publicRequest('/auth/logout')
      clearSession()
    }
    const operation = navigator.locks
      ? navigator.locks.request('airline-session', revoke)
      : Promise.resolve(pendingRefresh).catch(() => {}).then(revoke)
    pendingLogout = operation.finally(() => { pendingLogout = null })
  }
  return pendingLogout
}

export async function download(path, filename) {
  const response = await authorized(path)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
