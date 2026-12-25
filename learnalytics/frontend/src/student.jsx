import { useEffect, useRef, useState } from 'react'
import { api, useLoad, useAction, Status, Table, Stat, Bar, Badge } from './lib.jsx'
import { Materials } from './materials.jsx'

export function StudentHome() {
  const { data, error } = useLoad('/dashboard')
  return (
    <>
      <h1>My progress</h1>
      <Status data={data} error={error} />
      {data && <>
        <div className="grid">
          <Stat label="Released results" value={data.results.length} />
          <Stat label="Average score" value={data.average == null ? null : data.average + '%'} />
          <Stat label="Waiting for you" value={data.pending.length} />
          <Stat label="Topics to improve" value={data.recommendations.length} />
        </div>
        <h2>Recommended for you</h2>
        {!data.recommendations.length && <p className="muted">No topic is below 50%. Keep it up.</p>}
        {data.recommendations.map(r => (
          <div className="card weak-card" key={r.course_id + r.topic}>
            <h3>{r.course}: {r.topic}</h3>
            <p>{r.advice}</p>
            {r.materials.map(m => <p key={m.id}><a href={'#/courses/' + r.course_id}>{m.title}</a></p>)}
          </div>
        ))}
        <h2>Open assessments</h2>
        <Table rows={data.pending} empty="Nothing pending." columns={[
          ['Assessment', a => a.title], ['Course', a => a.course], ['Time', a => `${a.duration_minutes} min`],
          ['', a => <a className="button" href={'#/courses/' + a.course_id}>Go to course</a>],
        ]} />
        <h2>Topic-wise performance</h2>
        {data.topics.length ? <div className="card">{data.topics.map(t => <Bar key={t.course_id + t.topic} label={`${t.course}: ${t.topic}`} percent={t.percent} />)}</div>
          : <p className="muted">No released results yet.</p>}
        <h2>Results</h2>
        <Table rows={data.results} columns={[
          ['Assessment', r => <a href={'#/attempts/' + r.id}>{r.title}</a>], ['Course', r => r.course], ['Score', r => r.percent + '%'],
          ['Outcome', r => <Badge ok={r.passed}>{r.passed ? 'Pass' : 'Fail'}</Badge>], ['Date', r => new Date(r.submitted_at).toLocaleDateString()],
        ]} />
      </>}
    </>
  )
}

export function StudentCourse({ id }) {
  const course = useLoad('/courses/' + id)
  if (!course.data) return <Status data={course.data} error={course.error} />
  return (
    <>
      <h1>{course.data.code} · {course.data.title}</h1>
      <p className="muted">{course.data.description}</p>
      <CourseAssessments course={id} />
      <Materials course={id} />
    </>
  )
}

function CourseAssessments({ course }) {
  const { data, error } = useLoad(`/courses/${course}/assessments`)
  const { busy, act, notice } = useAction()
  const start = a => {
    if (!a.attempt_id && !window.confirm(`Start "${a.title}"? The ${a.duration_minutes}-minute timer cannot be paused.`)) return
    act(async () => {
      const attempt = await api(`/assessments/${a.id}/start`, 'POST')
      window.location.hash = '#/attempts/' + attempt.id
    })
  }
  const action = a => {
    if (a.submitted_at) return <a className="button" href={'#/attempts/' + a.attempt_id}>{a.visible ? 'View result' : 'Submitted'}</a>
    if (a.released) return <span className="muted">Closed</span>
    return <button disabled={busy} onClick={() => start(a)}>{a.attempt_id ? 'Resume' : 'Start'}</button>
  }
  return (
    <>
      <h2>Assessments</h2>
      {notice}
      <Status data={data} error={error} />
      {data && <Table rows={data} empty="No assessments yet." columns={[
        ['Title', a => a.title], ['Questions', a => a.questions], ['Time', a => `${a.duration_minutes} min`], ['Pass', a => `${a.passing_percent}%`],
        ['Score', a => a.percent == null ? '—' : a.percent + '%'], ['', action],
      ]} />}
    </>
  )
}

export function Attempt({ id }) {
  const { data, error, reload } = useLoad('/attempts/' + id)
  if (!data) return <Status data={data} error={error} />
  if (!data.submitted) return <Exam key={data.id} data={data} finished={reload} />
  return (
    <>
      <p><a href={'#/courses/' + data.course_id}>← Back to course</a></p>
      <h1>{data.title}</h1>
      {!data.visible ? <div className="card"><h2>Submitted</h2><p>Your score and the correct answers will appear after your instructor releases the results.</p></div> : <>
        <div className="grid">
          <Stat label="Score" value={`${data.score}/${data.total}`} />
          <Stat label="Percentage" value={data.percent + '%'} />
          <Stat label={`Pass mark ${data.passing_percent}%`} value={data.passed ? 'Passed' : 'Not passed'} />
        </div>
        {data.questions.map((q, n) => (
          <div className="card" key={q.id}>
            <p className="muted">{q.topic}</p>
            <p><strong>{n + 1}. {q.body}</strong></p>
            {q.options.map((o, i) => (
              <p key={i} className={'answer' + (i === q.correct_index ? ' right' : i === q.selected_index ? ' wrong' : '')}>
                {o}{i === q.correct_index && ' ✓ Correct answer'}{i === q.selected_index && ' (your answer)'}
              </p>
            ))}
            {q.selected_index == null && <p className="muted">Not answered.</p>}
            <p className="muted">{q.explanation}</p>
          </div>
        ))}
      </>}
    </>
  )
}

function Exam({ data, finished }) {
  const [answers, setAnswers] = useState(() => Object.fromEntries(data.questions.filter(q => q.selected_index != null).map(q => [q.id, q.selected_index])))
  // The server says how long is left, so refreshing or changing the device clock does not add time.
  const [end] = useState(() => performance.now() + data.seconds_left * 1000)
  const [left, setLeft] = useState(data.seconds_left)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const latest = useRef(answers)
  const sending = useRef(false)

  const submit = async () => {
    if (sending.current) return
    sending.current = true
    setSubmitting(true)
    try {
      await api(`/attempts/${data.id}/submit`, 'POST', { answers: latest.current })
      finished()
    } catch (e) {
      sending.current = false
      setSubmitting(false)
      setError(e.message)
      if (e.message.includes('already been submitted')) finished() // show the stored result
    }
  }

  useEffect(() => {
    const tick = () => {
      const seconds = Math.max(0, Math.ceil((end - performance.now()) / 1000))
      setLeft(seconds)
      if (seconds === 0) submit() // retried every second if the network is down
    }
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [])

  const choose = async (qid, index) => {
    latest.current = { ...latest.current, [qid]: index }
    setAnswers(latest.current)
    try {
      await api(`/attempts/${data.id}/answers`, 'PUT', { question_id: qid, selected_index: index })
      setError('')
    } catch (e) {
      setError('Answer not saved: ' + e.message)
    }
  }

  return (
    <>
      <div className="timer" role="timer">
        <strong>{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</strong>
        <span>{Object.keys(answers).length}/{data.questions.length} answered</span>
      </div>
      <h1>{data.title}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {data.questions.map((q, n) => (
        <fieldset className="card" key={q.id}>
          <legend className="sr-only">Question {n + 1}</legend>
          <p><strong>{n + 1}. {q.body}</strong></p>
          {q.options.map((o, i) => (
            <label className={'choice' + (answers[q.id] === i ? ' selected' : '')} key={i}>
              <input type="radio" name={'q' + q.id} checked={answers[q.id] === i} disabled={submitting || left === 0} onChange={() => choose(q.id, i)} /> {o}
            </label>
          ))}
        </fieldset>
      ))}
      <button className="wide" disabled={submitting} onClick={() => window.confirm('Submit your answers? You cannot change them afterwards.') && submit()}>
        {submitting ? 'Submitting…' : 'Submit assessment'}
      </button>
    </>
  )
}
