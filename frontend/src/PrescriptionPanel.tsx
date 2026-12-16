import { formatQuantity } from './formatQuantity';
import { doseUnits, istToday } from './doseUnits';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request } from './api';

type Role = 'admin' | 'doctor' | 'caregiver';
type Resident = { id: number; full_name: string; resident_code: string; is_active: boolean };
type Allergy = { id: number; substance: string; reaction: string | null };
type Medication = { id: number; name: string; strength: string; form: string; stock_unit: string };
type Prescription = { id: number; resident_name: string; resident_code: string; medication_name: string; strength: string; form: string; doctor_name: string; dose_amount: string; dose_unit: string; route: string; instructions: string | null; start_date: string; end_date: string | null; status: string; times: string[] };
const pageSize = 20;

export default function PrescriptionPanel({ token, role }: { token: string; role: Role }) {
  const [rows, setRows] = useState<Prescription[]>([]);
  const [residents, setResidents] = useState<Resident[]>([]);
  const [medications, setMedications] = useState<Medication[]>([]);
  const [residentQuery, setResidentQuery] = useState('');
  const [medicationQuery, setMedicationQuery] = useState('');
  const [residentId, setResidentId] = useState('');
  const [medicationId, setMedicationId] = useState('');
  const [allergies, setAllergies] = useState<Allergy[] | null>(null);
  const [reviewed, setReviewed] = useState(false);
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [stopId, setStopId] = useState<number | null>(null);

  useEffect(() => {
    let live = true;
    setLoading(true);
    request<Prescription[]>(`/prescriptions?offset=${page * pageSize}&limit=${pageSize}${status ? `&status=${status}` : ''}`, token)
      .then(data => { if (live) setRows(data); })
      .catch(e => { if (live) { setRows([]); setError(e.message); } })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [token, page, status, refresh]);

  useEffect(() => {
    if (role !== 'doctor') return;
    let live = true;
    setResidents([]);
    request<Resident[]>(`/residents?limit=100&q=${encodeURIComponent(residentQuery)}`, token)
      .then(data => { if (live) setResidents(data.filter(r => r.is_active)); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [token, role, residentQuery]);

  useEffect(() => {
    if (role !== 'doctor') return;
    let live = true;
    setMedications([]);
    request<Medication[]>(`/medications?active=true&limit=100&q=${encodeURIComponent(medicationQuery)}`, token)
      .then(data => { if (live) setMedications(data); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [token, role, medicationQuery]);

  useEffect(() => {
    let live = true;
    setAllergies(null); setReviewed(false);
    if (residentId) request<{ allergies: Allergy[] }>(`/residents/${residentId}`, token)
      .then(data => { if (live) setAllergies(data.allergies); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [token, residentId]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reviewed || allergies === null || !residentId || !medicationId) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true); setError(''); setNotice('');
    try {
      await request<Prescription>('/prescriptions', token, {
        resident_id: Number(residentId), medication_id: Number(medicationId), dose_amount: data.get('dose_amount'),
        dose_unit: data.get('dose_unit'), route: data.get('route'), instructions: data.get('instructions') || null,
        start_date: data.get('start_date'), end_date: data.get('end_date') || null,
        times: String(data.get('times')).split(',').map(t => t.trim()), allergies_reviewed: true,
      });
      form.reset(); setResidentId(''); setMedicationId(''); setReviewed(false); setPage(0); setStatus('');
      setRefresh(n => n + 1); setNotice('Prescription saved. No medication has been administered.');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save prescription'); }
    finally { setBusy(false); }
  }

  async function discontinue(event: FormEvent<HTMLFormElement>, id: number) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true); setError(''); setNotice('');
    try {
      await request(`/prescriptions/${id}/discontinue`, token, { reason: data.get('reason') });
      setStopId(null); setRefresh(n => n + 1); setNotice('Prescription discontinued. History retained.');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not discontinue prescription'); }
    finally { setBusy(false); }
  }

  const selectedMedication = medications.find(m => String(m.id) === medicationId);
  return <>
    {role === 'doctor' && <section className="panel"><h2>Create prescription</h2><p>Enter an authorized demonstration order. Daily times use India time (IST). Review all details before saving.</p>
      <form onSubmit={create}><fieldset disabled={busy} style={{ border: 0, padding: 0, margin: 0, display: 'grid', gap: 18 }}>
        <label>Search residents<input value={residentQuery} onChange={e => { setResidentId(''); setReviewed(false); setAllergies(null); setResidentQuery(e.target.value); }} maxLength={120}/></label>
        <label>Resident<select required value={residentId} onChange={e => { setResidentId(e.target.value); setAllergies(null); setReviewed(false); }}><option value="">Select a resident</option>{residents.map(r => <option key={r.id} value={r.id}>{r.resident_code} — {r.full_name}</option>)}</select></label>
        {residentId && <div className="allergy-note"><strong>Recorded allergies</strong>{allergies === null ? <p>Waiting for allergy records.</p> : allergies.length ? <ul>{allergies.map(a => <li key={a.id}>{a.substance}{a.reaction ? ` — ${a.reaction}` : ''}</li>)}</ul> : <p>No allergies recorded. This does not confirm absence of allergies.</p>}</div>}
        <label>Search medications<input value={medicationQuery} onChange={e => { setMedicationId(''); setReviewed(false); setMedicationQuery(e.target.value); }} maxLength={150}/></label>
        <label>Medication<select required value={medicationId} onChange={e => { setMedicationId(e.target.value); setReviewed(false); }}><option value="">Select a medication</option>{medications.map(m => <option key={m.id} value={m.id}>{m.name} — {m.strength} — {m.form}</option>)}</select></label>
        {selectedMedication && <p>Catalogue stock unit: {selectedMedication.stock_unit}. No automatic dosage conversion is performed.</p>}
        <label>Prescribed dose amount<input name="dose_amount" type="number" min="0.001" max="9999999.999" step="0.001" required /></label>
        <label>Dose unit<select name="dose_unit" required defaultValue=""><option value="">Choose prescribed unit</option>{doseUnits.map(u => <option key={u} value={u}>{u}</option>)}</select></label>
        <label>Route<input name="route" required maxLength={40} /></label>
        <label>Start date<input name="start_date" type="date" min={istToday()} defaultValue={istToday()} required /></label>
        <label>End date (optional, inclusive)<input name="end_date" type="date" /></label>
        <label>Daily timings (comma-separated, HH:MM)<input name="times" required placeholder="08:00, 20:00" maxLength={168} /></label>
        <label>Instructions<textarea name="instructions" maxLength={2000} /></label>
        <label style={{ display: 'flex', alignItems: 'start' }}><input style={{ width: 'auto' }} type="checkbox" checked={reviewed} disabled={allergies === null || !medicationId} onChange={e => setReviewed(e.target.checked)} required /> I have reviewed recorded allergies and verified the medication, dose, route and schedule.</label>
        <button disabled={!reviewed || allergies === null || !medicationId || busy}>Save prescription</button>
      </fieldset></form></section>}
    {error && <p className="message error" role="alert">{error}</p>}{notice && <p className="message" role="status">{notice}</p>}
    <section className="panel"><h2>Prescription history</h2><label>Status filter<select value={status} onChange={e => { setStatus(e.target.value); setPage(0); }}><option value="">All statuses</option><option value="active">Active</option><option value="discontinued">Discontinued</option><option value="completed">Completed</option></select></label>
      {loading ? <p>Loading prescriptions…</p> : rows.length === 0 ? <p>No prescriptions on this page.</p> : rows.map(p => <article key={p.id} style={{ borderTop: '1px solid #dbe4ef', padding: '20px 0' }}>
        <div className="row"><strong>#{p.id} · {p.resident_name} ({p.resident_code})</strong><span className={`status-pill ${p.status}`}>{p.status}</span></div>
        <p><strong>{p.medication_name} · {p.strength} · {p.form}</strong><br/>Prescribed dose: {formatQuantity(p.dose_amount)} {p.dose_unit} · {p.route}<br/>Daily times: {p.times.map(t => t.slice(0,5)).join(', ')} IST<br/>{p.start_date} to {p.end_date || 'ongoing'}<br/>Doctor: {p.doctor_name}<br/>{p.instructions && <>Instructions: {p.instructions}</>}</p>
        {role === 'doctor' && p.status === 'active' && (stopId === p.id ? <form onSubmit={e => discontinue(e, p.id)}><label>Reason for discontinuation<textarea name="reason" required maxLength={1000}/></label><div className="row"><button disabled={busy}>Confirm discontinue</button><button type="button" disabled={busy} onClick={() => setStopId(null)}>Cancel</button></div></form> : <button className="small-button" disabled={busy} onClick={() => setStopId(p.id)}>Discontinue</button>)}
      </article>)}
      <div className="row pagination"><button disabled={loading || page === 0} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={loading || rows.length < pageSize} onClick={() => setPage(p => p + 1)}>Next</button></div>
    </section>
  </>;
}
