import { useEffect, useState } from 'react'
import { apiRequest } from './api'

export function useResource(path, revision = 0) {
  const [result, setResult] = useState()
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    apiRequest(path, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setResult({ path, revision, data }) },
      error => { if (!controller.signal.aborted) setResult({ path, revision, error: error.message }) },
    )
    return () => controller.abort()
  }, [path, revision])
  if (!path) return { data: null }
  return result?.path === path && result?.revision === revision ? result : { loading: true }
}

export function useAction(onComplete) {
  const [status, setStatus] = useState({})
  async function run(task, notice = 'Saved.') {
    setStatus({ pending: true })
    try {
      await task()
      setStatus({ notice })
      onComplete?.()
      return true
    } catch (error) {
      setStatus({ error: error.message })
      return false
    }
  }
  return [run, status]
}

export function timestamp(value) {
  return value ? new Date(value).toLocaleString() : '—'
}
