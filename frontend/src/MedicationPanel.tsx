import { doseUnits } from './doseUnits';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request } from './api';

type Medication = { id: number; name: string; strength: string; form: string; stock_unit: string; is_active: boolean };
type Role = 'admin' | 'doctor' | 'caregiver';
const pageSize = 20;

export default function MedicationPanel({ token, role }: { token: string; role: Role }) {
  const [rows, setRows] = useState<Medication[]>([]);
  const [search, setSearch] = useState('');
  const [active, setActive] = useState('');
  const [page, setPage] = useState(0);
  const [revision, setRevision] = useState(0);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    let current = true;
    setLoading(true);
    const params = new URLSearchParams({ q: search, offset: String(page * pageSize), limit: String(pageSize + 1) });
    if (active !== '') params.set('active', active);
    request<Medication[]>(`/medications?${params}`, token)
      .then(result => { if (current) setRows(result); })
      .catch(e => { if (current) { setRows([]); setError(e.message); } })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [token, search, active, page, revision]);

  async function addMedication(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true); setError(''); setNotice('');
    try {
      await request<Medication>('/medications', token, Object.fromEntries(new FormData(form)));
      form.reset(); setAdding(false); setPage(0); setSearch(''); setActive('');
      setRevision(v => v + 1); setNotice('Medication added to catalogue. No stock has been added.');
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed'); }
    finally { setBusy(false); }
  }

  async function changeStatus(medication: Medication) {
    if (!medication.is_active || window.confirm(`Deactivate ${medication.name} ${medication.strength}? Historical records are preserved.`)) {
      setBusy(true); setError(''); setNotice('');
      try {
        await request<Medication>(`/medications/${medication.id}/status`, token, { is_active: !medication.is_active }, 'PATCH');
        setPage(0); setRevision(v => v + 1); setNotice(medication.is_active ? 'Medication deactivated.' : 'Medication reactivated.');
      } catch (e) { setError(e instanceof Error ? e.message : 'Request failed'); }
      finally { setBusy(false); }
    }
  }

  return <section className="panel">
    <div className="row"><h2>Medication catalogue</h2>{role === 'admin' && <button disabled={busy} onClick={() => setAdding(v => !v)}>{adding ? 'Cancel' : '+ Add medication'}</button>}</div>
    <p>Catalogue entries describe products, not prescribed doses or available stock.</p>
    {adding && role === 'admin' && <form onSubmit={addMedication}>
      <label>Medication name<input name="name" required maxLength={150} placeholder="Medication name" /></label>
      <label>Strength as shown on label<input name="strength" required maxLength={60} placeholder="500 mg" /></label>
      <label>Dosage form<input name="form" required maxLength={40} placeholder="tablet" /></label>
      <label>Stock counting unit<select name="stock_unit" required defaultValue=""><option value="">Choose stock unit</option>{doseUnits.map(unit => <option key={unit} value={unit}>{unit}</option>)}</select></label>
      <button disabled={busy}>Save medication</button>
    </form>}
    <form className="search-form" onSubmit={e => { e.preventDefault(); setPage(0); setError(''); setSearch(String(new FormData(e.currentTarget).get('q') ?? '')); setRevision(v => v + 1); }}>
      <label>Search catalogue<input name="q" key={search} defaultValue={search} maxLength={150} placeholder="Name, strength or form" /></label><button disabled={busy}>Search</button>
    </form>
    <label>Product status<select value={active} disabled={busy} onChange={e => { setActive(e.target.value); setPage(0); setError(''); }}><option value="">All products</option><option value="true">Active</option><option value="false">Inactive</option></select></label>
    {loading ? <p role="status">Loading catalogue…</p> : rows.length === 0 ? <p>No matching medications.</p> : <div className="table-wrap"><table><thead><tr><th>Name</th><th>Strength</th><th>Form</th><th>Stock unit</th><th>Status</th>{role === 'admin' && <th>Action</th>}</tr></thead><tbody>{rows.slice(0, pageSize).map(m => <tr key={m.id}><td>{m.name}</td><td>{m.strength}</td><td>{m.form}</td><td>{m.stock_unit}</td><td><span className={`status-pill ${m.is_active?'active':'inactive'}`}>{m.is_active ? 'Active' : 'Inactive'}</span></td>{role === 'admin' && <td><button className="small-button" disabled={busy} onClick={() => changeStatus(m)}>{m.is_active ? 'Deactivate' : 'Reactivate'}</button></td>}</tr>)}</tbody></table></div>}
    <div className="row pagination"><button disabled={busy || loading || page === 0} onClick={() => setPage(v => v - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={busy || loading || rows.length <= pageSize} onClick={() => setPage(v => v + 1)}>Next</button></div>
    {error && <p className="message error" role="alert">{error}</p>}{notice && <p className="message" role="status">{notice}</p>}
  </section>;
}
