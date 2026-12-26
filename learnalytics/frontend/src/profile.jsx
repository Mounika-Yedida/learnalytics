// The signed-in user's own profile.
import { useState } from 'react'
import { api, useLoad, useAction, Status, Field } from './lib.jsx'

const FIELDS = [['name', 'Full name'], ['email', 'Email'], ['phone', 'Phone number'], ['college', 'College'], ['branch', 'Branch'], ['graduation_year', 'Graduation year']]

export function Profile({ onSaved }) {
  const { data, error, reload } = useLoad('/profile')
  const [form, setForm] = useState(null)
  const [file, setFile] = useState(null)
  const [version, setVersion] = useState(() => Date.now())
  const { busy, act, notice } = useAction()
  const set = k => e => setForm({ ...form, [k]: e.target.value })
  const edit = () => { setFile(null); setForm({ ...data, graduation_year: data.graduation_year || '' }) }
  const save = async e => {
    e.preventDefault()
    const payload = new FormData()
    for (const key of ['name', 'phone', 'college', 'branch', 'graduation_year']) payload.append(key, form[key])
    if (file) payload.append('photo', file)
    if (await act(() => api('/profile', 'PUT', payload), 'Profile saved.')) {
      onSaved(form.name.trim())
      setForm(null)
      setVersion(Date.now())
      reload()
    }
  }
  return (
    <>
      <div className="row between"><h1>My profile</h1>{data && !form && <button onClick={edit}>Edit Profile</button>}</div>
      {notice}
      <Status data={data} error={error} />
      {data && (
        <div className="card profile">
          {data.has_photo
            ? <img className="avatar" src={'/api/profile/photo?v=' + version} alt="Profile picture" />
            : <div className="avatar" aria-label="No profile picture">{data.name.slice(0, 1).toUpperCase()}</div>}
          {!form ? (
            <dl>
              {FIELDS.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{data[key] || '—'}</dd></div>)}
            </dl>
          ) : (
            <form className="form" onSubmit={save}>
              <Field label="Profile picture (JPG, PNG or WEBP, up to 1 MB)"><input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => setFile(e.target.files[0])} /></Field>
              <Field label="Full name"><input required maxLength="100" value={form.name} onChange={set('name')} /></Field>
              <Field label="Email (used to sign in; ask your administrator to change it)"><input value={form.email} readOnly /></Field>
              <Field label="Phone number"><input type="tel" maxLength="20" value={form.phone} onChange={set('phone')} /></Field>
              <Field label="College"><input maxLength="150" value={form.college} onChange={set('college')} /></Field>
              <Field label="Branch"><input maxLength="100" value={form.branch} onChange={set('branch')} /></Field>
              <Field label="Graduation year"><input type="number" min="1950" max={new Date().getFullYear() + 10} value={form.graduation_year} onChange={set('graduation_year')} /></Field>
              <div className="row"><button disabled={busy}>{busy ? 'Saving…' : 'Save'}</button><button type="button" className="secondary" onClick={() => setForm(null)}>Cancel</button></div>
            </form>
          )}
        </div>
      )}
    </>
  )
}
