import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request } from './api';
import ResidentMedicationHistory from './ResidentMedicationHistory';

type Resident = { id: number; resident_code: string; full_name: string; date_of_birth: string; room_number: string; is_active: boolean; created_at: string };
type Allergy = { id: number; substance: string; reaction: string | null };
type Detail = Resident & { allergies: Allergy[] };
type Role = 'admin' | 'doctor' | 'caregiver';
const pageSize = 20;
const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());

function ResidentFields({ resident }: { resident?: Resident }) {
  return <>
    {!resident && <label>Resident code<input name="resident_code" required maxLength={30} pattern="[A-Za-z0-9_\\-]+" placeholder="R-001" /></label>}
    <label>Full name<input name="full_name" required maxLength={120} defaultValue={resident?.full_name} /></label>
    <label>Date of birth<input name="date_of_birth" type="date" required max={today()} defaultValue={resident?.date_of_birth} /></label>
    <label>Room number<input name="room_number" required maxLength={30} defaultValue={resident?.room_number} /></label>
  </>;
}

export default function ResidentPanel({ token, role }: { token: string; role: Role }) {
  const [rows, setRows] = useState<Resident[]>([]);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [editing, setEditing] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    let current = true;
    setLoading(true);
    const params = new URLSearchParams({ q: search, offset: String(page * pageSize), limit: String(pageSize + 1) });
    request<Resident[]>(`/residents?${params}`, token).then(result => { if (current) setRows(result); })
      .catch(e => { if (current) { setRows([]); setError(e.message); } })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [token, search, page, revision]);

  useEffect(() => {
    let current = true;
    setDetail(null);
    setEditing(false);
    if (selected === null) { setDetailLoading(false); return; }
    setDetailLoading(true);
    request<Detail>(`/residents/${selected}`, token).then(result => { if (current) setDetail(result); })
      .catch(e => { if (current) setError(e.message); })
      .finally(() => { if (current) setDetailLoading(false); });
    return () => { current = false; };
  }, [token, selected, revision]);

  async function save(event: FormEvent<HTMLFormElement>, operation: 'create' | 'edit' | 'allergy') {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setBusy(true); setError(''); setNotice('');
    try {
      if (operation === 'create') {
        const created = await request<Resident>('/residents', token, data);
        setSelected(created.id); setSearch(''); setPage(0); setRegistering(false);
      } else if (operation === 'edit' && selected !== null) {
        await request<Resident>(`/residents/${selected}`, token, data, 'PUT'); setEditing(false);
      } else if (operation === 'allergy' && selected !== null) {
        await request<Allergy>(`/residents/${selected}/allergies`, token, data); form.reset();
      }
      setRevision(value => value + 1);
      setNotice(operation === 'create' ? 'Resident registered.' : operation === 'edit' ? 'Resident details updated.' : 'Allergy recorded.');
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed'); }
    finally { setBusy(false); }
  }

  return <>
    <section className="panel">
      <div className="row"><h2>Resident directory</h2>{role === 'admin' && <button disabled={busy} onClick={() => setRegistering(v => !v)}>{registering ? 'Cancel registration' : '+ Register resident'}</button>}</div>
      {registering && role === 'admin' && <form onSubmit={e => save(e, 'create')}><ResidentFields /><button disabled={busy}>Save resident</button></form>}
      <form className="search-form" onSubmit={e => { e.preventDefault(); setSearch(String(new FormData(e.currentTarget).get('q') ?? '')); setPage(0); setError(''); }}>
        <label>Search by name, code or room<input name="q" maxLength={120} placeholder="Search residents" /></label><button disabled={busy}>Search</button>
      </form>
      {loading ? <p role="status">Loading residents…</p> : rows.length === 0 ? <p>No matching residents.</p> : <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Room</th><th>Status</th><th>Profile</th></tr></thead><tbody>{rows.slice(0, pageSize).map(r => <tr key={r.id}><td>{r.resident_code}</td><td>{r.full_name}</td><td>{r.room_number}</td><td><span className={`status-pill ${r.is_active?'active':'inactive'}`}>{r.is_active ? 'Active' : 'Inactive'}</span></td><td><button className="small-button" disabled={busy} onClick={() => { setSelected(r.id); setError(''); setNotice(''); }}>View</button></td></tr>)}</tbody></table></div>}
      <div className="row pagination"><button disabled={busy || loading || page === 0} onClick={() => setPage(v => v - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={busy || loading || rows.length <= pageSize} onClick={() => setPage(v => v + 1)}>Next</button></div>
    </section>
    {detailLoading && <p role="status">Loading resident profile…</p>}
    {detail && <section className="panel"><div className="row"><div><p className="eyebrow">{detail.resident_code}</p><h2>{detail.full_name}</h2></div><button disabled={busy} onClick={() => { setSelected(null); setDetail(null); }}>Close profile</button></div>
      <dl className="profile-fields"><div><dt>Date of birth</dt><dd>{detail.date_of_birth}</dd></div><div><dt>Room</dt><dd>{detail.room_number}</dd></div><div><dt>Status</dt><dd>{detail.is_active ? 'Active' : 'Inactive'}</dd></div></dl>
      {role === 'admin' && <><button disabled={busy} onClick={() => setEditing(v => !v)}>{editing ? 'Cancel editing' : 'Edit profile'}</button>{editing && <form key={detail.id} onSubmit={e => save(e, 'edit')}><ResidentFields resident={detail} /><button disabled={busy}>Save changes</button></form>}</>}
      <h3>Recorded allergies</h3><p className="allergy-note">An empty list does not establish that a resident has no allergies.</p>
      {detail.allergies.length === 0 ? <p>No allergies recorded.</p> : <ul className="allergy-list">{detail.allergies.map(a => <li key={a.id}><strong>{a.substance}</strong> — {a.reaction || 'Reaction not recorded'}</li>)}</ul>}
      {role !== 'caregiver' && <form onSubmit={e => save(e, 'allergy')}><label>Allergen / substance<input name="substance" required maxLength={150} /></label><label>Reaction (optional)<textarea name="reaction" maxLength={1000} rows={3} /></label><button disabled={busy}>Record allergy</button></form>}
      <ResidentMedicationHistory key={detail.id} residentId={detail.id} token={token} />
    </section>}
    {error && <p className="message error" role="alert">{error}</p>}{notice && <p className="message" role="status">{notice}</p>}
  </>;
}
