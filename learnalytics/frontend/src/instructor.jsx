import { useRef, useState } from 'react'
import { api, useLoad, useAction, query, Status, Field, Table, Stat, Bar, Badge } from './lib.jsx'
import { Materials } from './materials.jsx'

export function InstructorHome() {
  const { data, error } = useLoad('/dashboard')
  return (
    <>
      <h1>Student performance</h1>
      <Status data={data} error={error} />
      {data && <>
        <div className="grid">
          {data.courses.map(c => (
            <a className="card link" key={c.id} href={'#/courses/' + c.id}>
              <h2>{c.code} · {c.title}</h2>
              <p>{c.students} students · {c.submissions} submissions</p>
              <p>Average {c.average ?? '—'}{c.average != null && '%'} · Pass rate {c.pass_rate ?? '—'}{c.pass_rate != null && '%'}</p>
            </a>
          ))}
        </div>
        <h2>Topic-wise performance</h2>
        {data.topics.length ? <div className="card">{data.topics.map(t => <Bar key={t.course + t.topic} label={`${t.course}: ${t.topic}`} percent={t.percent} />)}</div>
          : <p className="muted">No submissions yet.</p>}
        <h2>Students below 50% in a topic</h2>
        <Table rows={data.at_risk} empty="Nobody is below 50%." columns={[
          ['Student', s => s.student], ['Course', s => s.course], ['Topic', s => s.topic], ['Score', s => <Badge>{s.percent}%</Badge>],
        ]} />
      </>}
    </>
  )
}

export function Reports() {
  const courses = useLoad('/courses')
  const [filter, setFilter] = useState({ course_id: '', assessment_id: '', q: '', outcome: '' })
  const { data, error } = useLoad('/reports' + query(filter))
  const set = k => e => setFilter({ ...filter, [k]: e.target.value, ...(k === 'course_id' ? { assessment_id: '' } : {}) })
  return (
    <>
      <div className="row between"><h1>Reports</h1><a className="button" href={'/api/reports.csv' + query(filter)}>Download CSV</a></div>
      <div className="filters">
        <input placeholder="Search student or roll number" value={filter.q} onChange={set('q')} />
        <select aria-label="Course" value={filter.course_id} onChange={set('course_id')}>
          <option value="">All courses</option>
          {(courses.data || []).map(c => <option key={c.id} value={c.id}>{c.code}</option>)}
        </select>
        {filter.course_id && <AssessmentFilter key={filter.course_id} course={filter.course_id} value={filter.assessment_id} onChange={set('assessment_id')} />}
        <select aria-label="Outcome" value={filter.outcome} onChange={set('outcome')}>
          <option value="">Pass and fail</option><option value="pass">Passed</option><option value="fail">Failed</option>
        </select>
      </div>
      <Status data={data} error={error} />
      {data && <Table rows={data} empty="No results match." columns={[
        ['Student', r => r.student], ['Roll no.', r => r.roll_no], ['Course', r => r.course], ['Assessment', r => r.assessment],
        ['Score', r => `${r.score}/${r.total} (${r.percent}%)`], ['Outcome', r => <Badge ok={r.passed}>{r.passed ? 'Pass' : 'Fail'}</Badge>],
        ['Submitted', r => new Date(r.submitted_at).toLocaleString()],
      ]} />}
    </>
  )
}

function AssessmentFilter({ course, value, onChange }) {
  const { data } = useLoad(`/courses/${course}/assessments`)
  return (
    <select aria-label="Assessment" value={value} onChange={onChange}>
      <option value="">All assessments</option>
      {(data || []).map(a => <option key={a.id} value={a.id}>{a.title}</option>)}
    </select>
  )
}

export function InstructorCourse({ id }) {
  const course = useLoad('/courses/' + id)
  const [tab, setTab] = useState('Materials')
  return (
    <>
      <Status data={course.data} error={course.error} />
      {course.data && <>
        <h1>{course.data.code} · {course.data.title}</h1>
        <div className="tabs">
          {['Materials', 'Questions', 'Assessments'].map(t => <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>{t}</button>)}
        </div>
        {tab === 'Materials' && <Materials course={id} canEdit />}
        {tab === 'Questions' && <Questions course={id} />}
        {tab === 'Assessments' && <Assessments course={id} />}
      </>}
    </>
  )
}

const blankQuestion = { topic: '', difficulty: 'easy', body: '', options: ['', '', '', ''], correct_index: 0, explanation: '' }

function Questions({ course }) {
  const [filter, setFilter] = useState({ q: '', topic: '', difficulty: '', status: '' })
  const { data, error, reload } = useLoad(`/courses/${course}/questions` + query(filter))
  const [form, setForm] = useState(null)
  const { busy, act, notice } = useAction()
  const formRef = useRef(null)
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const edit = q => { setForm(q); setTimeout(() => formRef.current?.scrollIntoView(), 0) }
  const run = async (fn, message) => { if (await act(fn, message)) reload() }
  const save = async (e) => {
    e.preventDefault()
    const approve = e.nativeEvent.submitter?.value === 'approve'
    const ok = await act(async () => {
      let qid = form.id
      if (qid) await api('/questions/' + qid, 'PUT', form)
      else qid = (await api(`/courses/${course}/questions`, 'POST', form)).id
      if (approve) await api(`/questions/${qid}/approve`, 'POST')
    }, approve ? 'Saved and approved.' : 'Saved as draft.')
    if (ok) setForm(null)
    reload()
  }
  return (
    <>
      <Generator course={course} done={() => { setFilter({ q: '', topic: '', difficulty: '', status: '' }); reload() }} />
      <div className="row between"><h2>Question bank</h2><button onClick={() => edit(blankQuestion)}>Write a question</button></div>
      {notice}
      {form && (
        <form className="card form" onSubmit={save} ref={formRef}>
          <h2>{form.id ? 'Edit question' : 'New question'}</h2>
          <Field label="Topic"><input required value={form.topic} onChange={set('topic')} /></Field>
          <Field label="Difficulty">
            <select value={form.difficulty} onChange={set('difficulty')}><option>easy</option><option>medium</option><option>hard</option></select>
          </Field>
          <Field label="Question"><textarea required value={form.body} onChange={set('body')} /></Field>
          <fieldset>
            <legend>Options (select the correct one)</legend>
            {form.options.map((o, i) => (
              <div className="option-edit" key={i}>
                <input type="radio" name="correct" aria-label={`Option ${i + 1} is correct`} checked={Number(form.correct_index) === i} onChange={() => setForm({ ...form, correct_index: i })} />
                <input required aria-label={`Option ${i + 1}`} value={o} onChange={e => setForm({ ...form, options: form.options.map((x, j) => j === i ? e.target.value : x) })} />
              </div>
            ))}
          </fieldset>
          <Field label="Explanation"><textarea value={form.explanation} onChange={set('explanation')} /></Field>
          <div className="row">
            <button disabled={busy} value="approve">Save and approve</button>
            <button disabled={busy} value="draft" className="secondary">Save draft</button>
            <button type="button" className="secondary" onClick={() => setForm(null)}>Cancel</button>
          </div>
        </form>
      )}
      <div className="filters">
        <input placeholder="Search questions" value={filter.q} onChange={e => setFilter({ ...filter, q: e.target.value })} />
        <input placeholder="Topic" value={filter.topic} onChange={e => setFilter({ ...filter, topic: e.target.value })} />
        <select aria-label="Difficulty" value={filter.difficulty} onChange={e => setFilter({ ...filter, difficulty: e.target.value })}>
          <option value="">Any difficulty</option><option>easy</option><option>medium</option><option>hard</option>
        </select>
        <select aria-label="Status" value={filter.status} onChange={e => setFilter({ ...filter, status: e.target.value })}>
          <option value="">Any status</option><option value="draft">Draft</option><option value="approved">Approved</option>
        </select>
      </div>
      <Status data={data} error={error} />
      {data && !data.length && <p className="muted">No questions match.</p>}
      {(data || []).map(q => (
        <div className="card" key={q.id}>
          <div className="row">
            <Badge ok={q.status === 'approved'}>{q.status}</Badge>
            <span className="muted">{q.topic} · {q.difficulty} · {q.source === 'ai' ? 'AI generated' : 'manual'}</span>
          </div>
          <p><strong>{q.body}</strong></p>
          <ol type="A">{q.options.map((o, i) => <li key={i} className={i === q.correct_index ? 'correct' : ''}>{o}{i === q.correct_index && ' ✓'}</li>)}</ol>
          {q.explanation && <p className="muted">{q.explanation}</p>}
          <div className="row">
            {q.status !== 'approved' && <button disabled={busy} onClick={() => run(() => api(`/questions/${q.id}/approve`, 'POST'), 'Approved.')}>Approve</button>}
            <button className="secondary" onClick={() => edit(q)}>Edit</button>
            <button className="danger" onClick={() => window.confirm('Delete this question?') && run(() => api('/questions/' + q.id, 'DELETE'), 'Deleted.')}>Delete</button>
          </div>
        </div>
      ))}
    </>
  )
}

function Generator({ course, done }) {
  const materials = useLoad(`/courses/${course}/materials`)
  const [form, setForm] = useState({ topic: '', difficulty: 'medium', count: 5, material_id: '' })
  const { busy, act, notice } = useAction()
  const [result, setResult] = useState('')
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const submit = async e => {
    e.preventDefault()
    setResult('')
    let created = 0
    const ok = await act(async () => { created = (await api(`/courses/${course}/generate`, 'POST', form)).created })
    if (ok) {
      setResult(`${created} of ${form.count} draft questions created below. Review and approve each one.`)
      done()
    }
  }
  return (
    <form className="card form" onSubmit={submit}>
      <h2>Generate questions with AI</h2>
      <Field label="Based on material (optional)">
        <select value={form.material_id} onChange={set('material_id')}>
          <option value="">Topic only</option>
          {(materials.data || []).filter(m => m.content).map(m => <option key={m.id} value={m.id}>{m.title}</option>)}
        </select>
      </Field>
      <Field label="Topic"><input required={!form.material_id} value={form.topic} onChange={set('topic')} placeholder={form.material_id ? "Uses the material's topic if empty" : ''} /></Field>
      <Field label="Difficulty">
        <select value={form.difficulty} onChange={set('difficulty')}><option>easy</option><option>medium</option><option>hard</option></select>
      </Field>
      <Field label="Number of questions (1–10)"><input type="number" min="1" max="10" required value={form.count} onChange={set('count')} /></Field>
      <button disabled={busy}>{busy ? 'Generating…' : 'Generate'}</button>
      {notice}
      {result && <p className="success" role="status">{result}</p>}
    </form>
  )
}

function Assessments({ course }) {
  const { data, error, reload } = useLoad(`/courses/${course}/assessments`)
  const questions = useLoad(`/courses/${course}/questions?status=approved`)
  const [form, setForm] = useState(null)
  const { busy, act, notice } = useAction()
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const run = async (fn, message) => { if (await act(fn, message)) reload() }
  const save = async e => {
    e.preventDefault()
    const approved = new Set((questions.data || []).map(q => q.id))
    const payload = { ...form, question_ids: form.question_ids.filter(i => approved.has(i)) }
    const ok = await act(() => api(form.id ? '/assessments/' + form.id : `/courses/${course}/assessments`, form.id ? 'PUT' : 'POST', payload), 'Saved as draft.')
    if (ok) { setForm(null); reload() }
  }
  const toggle = qid => setForm({ ...form, question_ids: form.question_ids.includes(qid) ? form.question_ids.filter(i => i !== qid) : [...form.question_ids, qid] })
  return (
    <>
      <div className="row between"><h2>Assessments</h2>
        <button onClick={() => { questions.reload(); setForm({ title: '', duration_minutes: 15, passing_percent: 50, auto_release: false, question_ids: [] }) }}>New assessment</button></div>
      {notice}
      {form && (
        <form className="card form" onSubmit={save}>
          <Field label="Title"><input required value={form.title} onChange={set('title')} /></Field>
          <Field label="Duration (minutes)"><input type="number" min="1" max="300" required value={form.duration_minutes} onChange={set('duration_minutes')} /></Field>
          <Field label="Passing marks (%)"><input type="number" min="1" max="100" required value={form.passing_percent} onChange={set('passing_percent')} /></Field>
          <label className="check"><input type="checkbox" checked={form.auto_release} onChange={e => setForm({ ...form, auto_release: e.target.checked })} /> Show results and answers immediately after each submission</label>
          <fieldset>
            <legend>Approved questions</legend>
            {(questions.data || []).map(q => (
              <label className="check" key={q.id}><input type="checkbox" checked={form.question_ids.includes(q.id)} onChange={() => toggle(q.id)} /> {q.body} <span className="muted">({q.topic}, {q.difficulty})</span></label>
            ))}
            {questions.data && !questions.data.length && <p className="muted">Approve some questions first.</p>}
          </fieldset>
          <div className="row"><button disabled={busy}>Save</button><button type="button" className="secondary" onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      <Status data={data} error={error} />
      {data && <Table rows={data} empty="No assessments yet." columns={[
        ['Title', a => a.title], ['Questions', a => a.question_ids.length], ['Time', a => `${a.duration_minutes} min`], ['Pass', a => `${a.passing_percent}%`],
        ['Status', a => <Badge ok={a.published}>{!a.published ? 'Draft' : a.released ? 'Results released' : a.auto_release ? 'Open, instant results' : 'Published'}</Badge>],
        ['Attempts', a => a.attempts],
        ['', a => <div className="row">
          {!a.published && <>
            <button disabled={busy} onClick={() => run(() => api(`/assessments/${a.id}/publish`, 'POST'), 'Published.')}>Publish</button>
            <button className="secondary" onClick={() => { questions.reload(); setForm(a); window.scrollTo(0, 0) }}>Edit</button>
            <button className="danger" onClick={() => window.confirm('Delete this draft?') && run(() => api('/assessments/' + a.id, 'DELETE'), 'Deleted.')}>Delete</button>
          </>}
          {a.published && !a.released && !a.auto_release && <button disabled={busy} onClick={() => window.confirm('Release results? This closes the assessment, including for students still working.') && run(() => api(`/assessments/${a.id}/release`, 'POST'), 'Results released.')}>Release results</button>}
        </div>],
      ]} />}
    </>
  )
}
