import { useState } from 'react'
import { api, useLoad, useAction, query, Status, Field, Table, Stat, Badge } from './lib.jsx'

export function AdminHome() {
  const { data, error } = useLoad('/dashboard')
  return (
    <>
      <h1>Overview</h1>
      <Status data={data} error={error} />
      {data && (
        <div className="grid">
          {Object.entries(data).map(([k, v]) => <Stat key={k} label={k[0].toUpperCase() + k.slice(1)} value={v} />)}
        </div>
      )}
    </>
  )
}

const blankUser = { name: '', email: '', roll_no: '', role: 'student', password: '', active: true }

export function Users() {
  const [filter, setFilter] = useState({ q: '', role: '' })
  const { data, error, reload } = useLoad('/users' + query(filter))
  const [form, setForm] = useState(null)
  const { busy, act, notice } = useAction()
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const save = async e => {
    e.preventDefault()
    if (await act(() => api(form.id ? '/users/' + form.id : '/users', form.id ? 'PUT' : 'POST', form), 'Saved.')) {
      setForm(null)
      reload()
    }
  }
  return (
    <>
      <div className="row between"><h1>Students and instructors</h1><button onClick={() => setForm(blankUser)}>Add user</button></div>
      {notice}
      {form && (
        <form className="card form" onSubmit={save}>
          <h2>{form.id ? 'Edit user' : 'New user'}</h2>
          <Field label="Full name"><input required value={form.name} onChange={set('name')} /></Field>
          <Field label="Email"><input required type="email" value={form.email} onChange={set('email')} /></Field>
          <Field label="Roll number (students)"><input value={form.roll_no || ''} onChange={set('roll_no')} /></Field>
          <Field label="Role">
            <select value={form.role} disabled={!!form.id} onChange={set('role')}>
              <option value="student">Student</option><option value="instructor">Instructor</option><option value="admin">Admin</option>
            </select>
          </Field>
          <Field label={form.id ? 'New password (leave empty to keep)' : 'Password (at least 8 characters)'}>
            <input type="password" autoComplete="new-password" minLength={8} required={!form.id} value={form.password || ''} onChange={set('password')} />
          </Field>
          {form.id && <label className="check"><input type="checkbox" checked={form.active} onChange={e => setForm({ ...form, active: e.target.checked })} /> Account is active</label>}
          <div className="row"><button disabled={busy}>Save</button><button type="button" className="secondary" onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      <div className="filters">
        <input placeholder="Search name, email or roll number" value={filter.q} onChange={e => setFilter({ ...filter, q: e.target.value })} />
        <select aria-label="Role" value={filter.role} onChange={e => setFilter({ ...filter, role: e.target.value })}>
          <option value="">All roles</option><option value="student">Students</option><option value="instructor">Instructors</option><option value="admin">Admins</option>
        </select>
      </div>
      <Status data={data} error={error} />
      {data && <Table rows={data} empty="No users match." columns={[
        ['Name', u => u.name], ['Email', u => u.email], ['Roll no.', u => u.roll_no || '—'], ['Role', u => u.role],
        ['Status', u => <Badge ok={u.active}>{u.active ? 'Active' : 'Inactive'}</Badge>],
        ['', u => <button className="secondary" onClick={() => { setForm({ ...u, password: '' }); window.scrollTo(0, 0) }}>Edit</button>],
      ]} />}
    </>
  )
}

export function ManageCourses() {
  const [q, setQ] = useState('')
  const { data, error, reload } = useLoad('/courses' + query({ q }))
  const teachers = useLoad('/users?role=instructor')
  const [form, setForm] = useState(null)
  const [enrolling, setEnrolling] = useState(null)
  const { busy, act, notice } = useAction()
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const save = async e => {
    e.preventDefault()
    if (await act(() => api(form.id ? '/courses/' + form.id : '/courses', form.id ? 'PUT' : 'POST', form), 'Saved.')) {
      setForm(null)
      reload()
    }
  }
  const remove = async c => {
    if (!window.confirm(`Delete ${c.code}? Its materials, questions and results are deleted too.`)) return
    if (await act(() => api('/courses/' + c.id, 'DELETE'), 'Course deleted.')) reload()
  }
  return (
    <>
      <div className="row between"><h1>Courses</h1><button onClick={() => { setEnrolling(null); setForm({ code: '', title: '', description: '', instructor_id: '' }) }}>Add course</button></div>
      {notice}
      {form && (
        <form className="card form" onSubmit={save}>
          <h2>{form.id ? 'Edit course' : 'New course'}</h2>
          <Field label="Course code"><input required value={form.code} onChange={set('code')} /></Field>
          <Field label="Title"><input required value={form.title} onChange={set('title')} /></Field>
          <Field label="Description"><textarea value={form.description} onChange={set('description')} /></Field>
          <Field label="Instructor">
            <select required value={form.instructor_id || ''} onChange={set('instructor_id')}>
              <option value="">Choose…</option>
              {(teachers.data || []).filter(t => t.active).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </Field>
          <div className="row"><button disabled={busy}>Save</button><button type="button" className="secondary" onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      {enrolling && <Enrolment key={enrolling.id} course={enrolling} close={() => { setEnrolling(null); reload() }} />}
      <div className="filters"><input placeholder="Search courses" value={q} onChange={e => setQ(e.target.value)} /></div>
      <Status data={data} error={error} />
      {data && <Table rows={data} empty="No courses match." columns={[
        ['Code', c => c.code], ['Title', c => c.title], ['Instructor', c => c.instructor || '—'], ['Students', c => c.students],
        ['', c => <div className="row">
          <button onClick={() => { setForm(null); setEnrolling(c); window.scrollTo(0, 0) }}>Enrol</button>
          <button className="secondary" onClick={() => { setEnrolling(null); setForm(c); window.scrollTo(0, 0) }}>Edit</button>
          <button className="danger" onClick={() => remove(c)}>Delete</button>
        </div>],
      ]} />}
    </>
  )
}

function Enrolment({ course, close }) {
  const { data, error, reload } = useLoad(`/courses/${course.id}/students`)
  const [q, setQ] = useState('')
  const { busy, act, notice } = useAction()
  const toggle = async (s, enrolled) => {
    await act(() => api(`/courses/${course.id}/students/${s.id}`, 'PUT', { enrolled }))
    reload()
  }
  return (
    <div className="card">
      <div className="row between"><h2>Students in {course.code}</h2><button className="secondary" onClick={close}>Done</button></div>
      <input placeholder="Search students" value={q} onChange={e => setQ(e.target.value)} />
      {notice}
      <Status data={data} error={error} />
      {(data || []).filter(s => `${s.name} ${s.email} ${s.roll_no}`.toLowerCase().includes(q.toLowerCase())).map(s => (
        <label className="check" key={s.id}>
          <input type="checkbox" disabled={busy} checked={s.enrolled} onChange={e => toggle(s, e.target.checked)} /> {s.name} <span className="muted">{s.roll_no}</span>
        </label>
      ))}
    </div>
  )
}
