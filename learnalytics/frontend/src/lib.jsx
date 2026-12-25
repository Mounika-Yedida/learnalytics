// Shared helpers and small components.
import { useCallback, useEffect, useRef, useState } from 'react'

export async function api(path, method = 'GET', data) {
  const options = { method, headers: { 'X-Requested-With': 'fetch' } }
  if (data instanceof FormData) options.body = data
  else if (data !== undefined) {
    options.headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(data)
  }
  const res = await fetch('/api' + path, options)
  const json = await res.json().catch(() => ({}))
  if (!res.ok) {
    if (res.status === 401 && path !== '/login') window.dispatchEvent(new Event('signed-out'))
    throw new Error(json.error || 'Request failed')
  }
  return json
}

export function useLoad(path) {
  const [state, setState] = useState({ data: null, error: '' })
  const latest = useRef(0)
  const reload = useCallback(() => {
    const request = ++latest.current // only the newest request may update the screen
    return api(path).then(
      data => request === latest.current && setState({ data, error: '' }),
      e => request === latest.current && setState({ data: null, error: e.message }))
  }, [path])
  useEffect(() => { reload() }, [reload])
  return { ...state, reload }
}

export function Status({ error, data }) {
  if (error) return <p className="error" role="alert">{error}</p>
  if (data === null) return <p className="muted">Loading…</p>
  return null
}

// Runs an action, shows its error or success message, and blocks double clicks.
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null)
  const act = async (fn, success) => {
    setBusy(true)
    setMessage(null)
    try {
      await fn()
      if (success) setMessage({ ok: true, text: success })
      return true
    } catch (e) {
      setMessage({ text: e.message })
      return false
    } finally {
      setBusy(false)
    }
  }
  const notice = message && <p className={message.ok ? 'success' : 'error'} role="alert">{message.text}</p>
  return { busy, act, notice }
}

export const query = params => {
  const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString()
  return s ? '?' + s : ''
}

export function Field({ label, children }) {
  return <label className="field"><span>{label}</span>{children}</label>
}

// Table on desktop, stacked cards on narrow screens.
export function Table({ columns, rows, empty = 'Nothing to show yet.' }) {
  if (!rows.length) return <p className="muted">{empty}</p>
  return (
    <table>
      <thead><tr>{columns.map(c => <th key={c[0]}>{c[0]}</th>)}</tr></thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={row.id ?? i}>{columns.map(([label, render]) => <td key={label} data-label={label}>{render(row)}</td>)}</tr>
        ))}
      </tbody>
    </table>
  )
}

export function Bar({ label, percent }) {
  return (
    <div className="bar">
      <div className="bar-label"><span>{label}</span><strong>{percent}%</strong></div>
      <div className="bar-track"><div className={'bar-fill' + (percent < 50 ? ' weak' : '')} style={{ width: percent + '%' }} /></div>
    </div>
  )
}

export function Stat({ label, value }) {
  return <div className="card stat"><strong>{value ?? '—'}</strong><span>{label}</span></div>
}

export const Badge = ({ ok, children }) => <span className={'badge ' + (ok ? 'good' : 'warn')}>{children}</span>
