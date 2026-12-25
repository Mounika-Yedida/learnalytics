import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, useLoad, useAction, query, Status, Field } from './lib.jsx'
import { AdminHome, Users, ManageCourses } from './admin.jsx'
import { InstructorHome, InstructorCourse, Reports } from './instructor.jsx'
import { StudentHome, StudentCourse, Attempt } from './student.jsx'
import './styles.css'

const NAV = {
  admin: [['', 'Overview'], ['users', 'Users'], ['courses', 'Courses']],
  instructor: [['', 'Dashboard'], ['courses', 'Courses'], ['reports', 'Reports']],
  student: [['', 'Dashboard'], ['courses', 'Courses']],
}

function Login({ done }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, act, notice } = useAction()
  const submit = e => {
    e.preventDefault()
    act(async () => done(await api('/login', 'POST', { email, password })))
  }
  return (
    <main className="login">
      <form className="card form" onSubmit={submit}>
        <h1>LearnAlytics</h1>
        <p className="muted">Student learning and performance analytics</p>
        <Field label="Email"><input type="email" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} /></Field>
        <Field label="Password"><input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} /></Field>
        <button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        {notice}
      </form>
    </main>
  )
}

function CourseList() {
  const [q, setQ] = useState('')
  const { data, error } = useLoad('/courses' + query({ q }))
  return (
    <>
      <h1>My courses</h1>
      <div className="filters"><input placeholder="Search courses" value={q} onChange={e => setQ(e.target.value)} /></div>
      <Status data={data} error={error} />
      {data && !data.length && <p className="muted">No courses match.</p>}
      <div className="grid">
        {(data || []).map(c => (
          <a className="card link" key={c.id} href={'#/courses/' + c.id}>
            <h2>{c.code} · {c.title}</h2><p>{c.description}</p><p className="muted">{c.instructor}</p>
          </a>
        ))}
      </div>
    </>
  )
}

function page(role, [section, id]) {
  if (role === 'admin') return section === 'users' ? <Users /> : section === 'courses' ? <ManageCourses /> : <AdminHome />
  if (role === 'instructor') {
    if (section === 'courses') return id ? <InstructorCourse key={id} id={id} /> : <CourseList />
    return section === 'reports' ? <Reports /> : <InstructorHome />
  }
  if (section === 'courses') return id ? <StudentCourse key={id} id={id} /> : <CourseList />
  if (section === 'attempts') return <Attempt key={id} id={id} />
  return <StudentHome />
}

function App() {
  const [user, setUser] = useState(undefined)
  const [route, setRoute] = useState(window.location.hash)
  useEffect(() => {
    const onHash = () => { setRoute(window.location.hash); window.scrollTo(0, 0) }
    const onOut = () => setUser(null)
    window.addEventListener('hashchange', onHash)
    window.addEventListener('signed-out', onOut)
    api('/me').then(r => setUser(r.user), () => setUser(null))
    return () => { window.removeEventListener('hashchange', onHash); window.removeEventListener('signed-out', onOut) }
  }, [])
  if (user === undefined) return <p className="login muted">Loading…</p>
  if (!user) return <Login done={u => { window.location.hash = ''; setUser(u) }} />
  const parts = route.replace(/^#\/?/, '').split('/')
  const logout = async () => { await api('/logout', 'POST'); window.location.hash = ''; setUser(null) }
  return (
    <>
      <header>
        <strong>LearnAlytics</strong>
        <nav>
          {NAV[user.role].map(([path, label]) => <a key={path} href={'#/' + path} className={parts[0] === path ? 'active' : ''}>{label}</a>)}
        </nav>
        <div className="who"><span>{user.name} ({user.role})</span><button className="secondary" onClick={logout}>Sign out</button></div>
      </header>
      <main key={user.id}>{page(user.role, parts)}</main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
