// Sign in, sign up, forgot password and reset password screens.
import { useState } from 'react'
import { api, useLoad, useAction, Field } from './lib.jsx'

const PROBLEMS = {
  'google-failed': 'Google sign-in did not complete. Please try again.',
  'google-off': 'Google sign-in is not set up on this server yet.',
  inactive: 'This account has been deactivated. Contact your administrator.',
}

function Shell({ title, onSubmit, children }) {
  return (
    <main className="login">
      <form className="card form auth" onSubmit={onSubmit}>
        <h1>LearnAlytics</h1>
        <p className="muted">Student learning and performance analytics</p>
        <h2>{title}</h2>
        {children}
      </form>
    </main>
  )
}

export function Login({ route, done }) {
  const [, section, value] = route.split('/')
  if (section === 'register') return <Register done={done} />
  if (section === 'forgot') return <Forgot />
  if (section === 'reset' && value) return <Reset token={value} />
  return <SignIn done={done} problem={section === 'signin' ? PROBLEMS[value] : ''} />
}

function GoogleButton() {
  const { data } = useLoad('/config')
  if (!data?.google) return null
  return (
    <>
      <p className="divider"><span>or</span></p>
      <a className="button secondary wide" href="/api/auth/google">Continue with Google</a>
    </>
  )
}

function Password({ label, value, onChange, fresh }) {
  return (
    <Field label={label}>
      <input type="password" autoComplete={fresh ? 'new-password' : 'current-password'} minLength={fresh ? 8 : undefined} required value={value} onChange={onChange} />
    </Field>
  )
}

function SignIn({ done, problem }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, act, notice } = useAction()
  const submit = e => {
    e.preventDefault()
    act(async () => done(await api('/login', 'POST', { email, password })))
  }
  return (
    <Shell title="Sign in" onSubmit={submit}>
      {problem && !notice && <p className="error" role="alert">{problem}</p>}
      <Field label="Email"><input type="email" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} /></Field>
      <Password label="Password" value={password} onChange={e => setPassword(e.target.value)} />
      <button className="wide" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      {notice}
      <p className="row between"><a href="#/forgot">Forgot password?</a><a href="#/register">Create account</a></p>
      <GoogleButton />
    </Shell>
  )
}

function Register({ done }) {
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '' })
  const { busy, act, notice } = useAction()
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const submit = e => {
    e.preventDefault()
    act(async () => {
      if (form.password !== form.confirm) throw new Error('The passwords do not match.')
      done(await api('/register', 'POST', form))
    })
  }
  return (
    <Shell title="Create a student account" onSubmit={submit}>
      <Field label="Full name"><input autoComplete="name" required maxLength="100" value={form.name} onChange={set('name')} /></Field>
      <Field label="Email"><input type="email" autoComplete="email" required value={form.email} onChange={set('email')} /></Field>
      <Password label="Password (at least 8 characters)" fresh value={form.password} onChange={set('password')} />
      <Password label="Confirm password" fresh value={form.confirm} onChange={set('confirm')} />
      <button className="wide" disabled={busy}>{busy ? 'Creating…' : 'Sign up'}</button>
      {notice}
      <p><a href="#/">I already have an account</a></p>
      <GoogleButton />
    </Shell>
  )
}

function Forgot() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState('')
  const { busy, act, notice } = useAction()
  const submit = e => {
    e.preventDefault()
    act(async () => setSent((await api('/forgot-password', 'POST', { email })).message))
  }
  return (
    <Shell title="Forgot password" onSubmit={submit}>
      <Field label="Email"><input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></Field>
      <button className="wide" disabled={busy}>{busy ? 'Sending…' : 'Send reset link'}</button>
      {notice}
      {sent && <p className="success" role="status">{sent}</p>}
      <p><a href="#/">Back to sign in</a></p>
    </Shell>
  )
}

function Reset({ token }) {
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [finished, setFinished] = useState(false)
  const { busy, act, notice } = useAction()
  const submit = e => {
    e.preventDefault()
    act(async () => {
      if (password !== confirm) throw new Error('The passwords do not match.')
      await api('/reset-password', 'POST', { token, password })
      setFinished(true)
    })
  }
  return (
    <Shell title="Choose a new password" onSubmit={submit}>
      {finished ? <p className="success" role="status">Your password has been changed.</p> : <>
        <Password label="New password (at least 8 characters)" fresh value={password} onChange={e => setPassword(e.target.value)} />
        <Password label="Confirm new password" fresh value={confirm} onChange={e => setConfirm(e.target.value)} />
        <button className="wide" disabled={busy}>{busy ? 'Saving…' : 'Save password'}</button>
        {notice}
      </>}
      <p><a href="#/">Back to sign in</a></p>
    </Shell>
  )
}
