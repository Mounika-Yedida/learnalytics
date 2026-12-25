import { useState } from 'react'
import { api, useLoad, useAction, query, Status, Field } from './lib.jsx'

const blank = { title: '', topic: '', content: '', link: '' }

export function Materials({ course, canEdit }) {
  const [q, setQ] = useState('')
  const { data, error, reload } = useLoad(`/courses/${course}/materials` + query({ q }))
  const [form, setForm] = useState(null)
  const [file, setFile] = useState(null)
  const { busy, act, notice } = useAction()
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const open = value => { setFile(null); setForm(value) }
  const save = async e => {
    e.preventDefault()
    let payload = form
    if (!form.id) {
      payload = new FormData()
      Object.entries(form).forEach(([k, v]) => payload.append(k, v))
      if (file) payload.append('file', file)
    }
    if (await act(() => api(form.id ? '/materials/' + form.id : `/courses/${course}/materials`, form.id ? 'PUT' : 'POST', payload), 'Saved.')) {
      setForm(null)
      reload()
    }
  }
  const remove = async m => {
    if (window.confirm(`Delete "${m.title}"?`) && await act(() => api('/materials/' + m.id, 'DELETE'), 'Deleted.')) reload()
  }
  return (
    <>
      <div className="row between"><h2>Learning materials</h2>{canEdit && <button onClick={() => open(blank)}>Add material</button>}</div>
      {notice}
      {form && (
        <form className="card form" onSubmit={save}>
          <Field label="Title"><input required value={form.title} onChange={set('title')} /></Field>
          <Field label="Topic (match the question topic)"><input required value={form.topic} onChange={set('topic')} /></Field>
          <Field label="Text"><textarea rows="6" value={form.content} onChange={set('content')} /></Field>
          <Field label="Link (optional)"><input type="url" value={form.link} onChange={set('link')} /></Field>
          {!form.id && <Field label="File: PDF, TXT or MD, up to 3 MB"><input type="file" accept=".pdf,.txt,.md" onChange={e => setFile(e.target.files[0])} /></Field>}
          <div className="row"><button disabled={busy}>Save</button><button type="button" className="secondary" onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      <div className="filters"><input placeholder="Search materials or topics" value={q} onChange={e => setQ(e.target.value)} /></div>
      <Status data={data} error={error} />
      {data && !data.length && <p className="muted">No materials match.</p>}
      {(data || []).map(m => (
        <div className="card" key={m.id}>
          <h3>{m.title}</h3>
          <p className="muted">{m.topic}</p>
          {m.content && <details><summary>Read</summary><p className="pre">{m.content}</p></details>}
          <div className="row">
            {m.link && <a href={m.link} target="_blank" rel="noreferrer">Open link</a>}
            {m.file_name && <a href={`/api/materials/${m.id}/file`}>Download {m.file_name}</a>}
            {canEdit && <>
              <button className="secondary" onClick={() => { open({ id: m.id, title: m.title, topic: m.topic, content: m.content, link: m.link }); window.scrollTo(0, 0) }}>Edit</button>
              <button className="danger" onClick={() => remove(m)}>Delete</button>
            </>}
          </div>
        </div>
      ))}
    </>
  )
}
