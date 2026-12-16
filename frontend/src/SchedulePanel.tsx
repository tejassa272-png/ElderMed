import { formatQuantity, formatStockMessage } from './formatQuantity';
import { useEffect, useState } from 'react';
import AdministrationForm, { type Administration } from './AdministrationForm';
import { request } from './api';
import { istToday } from './doseUnits';

type Dose = { id: number; prescription_id: number; resident_name: string; resident_code: string; room_number: string; medication_name: string; strength: string; dose_amount: string; dose_unit: string; route: string; instructions: string | null; scheduled_at: string; status: string; administration: Administration | null };
type Issue = { prescription_id: number; reason: string };
type Result = { created: number; completed: number; blocked: Issue[] };
const pageSize = 50;
const clock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });

const dateClock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' });

export default function SchedulePanel({ token, role, initialDay, initialResidentId }: { token: string; role: string; initialDay?: string; initialResidentId?: number }) {
  const [day, setDay] = useState(() => initialDay ?? istToday());
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<Dose[]>([]);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<Dose | null>(null);
  const [residentFilter, setResidentFilter] = useState(initialResidentId === undefined ? '' : String(initialResidentId));
  useEffect(() => {
    let live = true;
    setLoading(true); setError(''); setRows([]); setSelected(null);
    Promise.all([request<Dose[]>(`/schedules?day=${day}&offset=${page * pageSize}&limit=${pageSize}${residentFilter ? `&resident_id=${encodeURIComponent(residentFilter)}` : ''}`, token), request<Issue[]>('/schedules/issues', token)])
      .then(([doses, warnings]) => { if (live) { setRows(doses); setIssues(warnings); } })
      .catch(e => { if (live) setError(e.message); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [token, day, page, reload, residentFilter]);
  async function generate() {
    setBusy(true); setError(''); setNotice('');
    try {
      const r = await request<Result>('/schedules/generate', token, {});
      setNotice(`Created ${r.created} dose(s); completed ${r.completed} prescription(s); ${r.blocked.length} order(s) require review.`);
      setReload(n => n + 1);
    } catch (e) { setError(e instanceof Error ? e.message : 'Generation failed'); }
    finally { setBusy(false); }
  }
  return <section className="panel"><h2>Medication schedule</h2>
    <p>All times are IST. Schedules are generated automatically for the next seven calendar days. A dose is not evidence of administration.</p>
    <label>Schedule date<input type="date" value={day} onChange={e => { if (e.target.value) { setDay(e.target.value); setPage(0); } }}/></label>
    <label style={{ marginTop: 12 }}>Resident ID filter (optional)<input type="number" min="1" step="1" value={residentFilter} onChange={e => { setResidentFilter(e.target.value); setPage(0); }}/></label>
    <div className="row" style={{ marginTop: 16, flexWrap: 'wrap', gap: 10 }}><button onClick={() => setReload(n => n + 1)} disabled={loading || busy}>Refresh</button>{role !== 'caregiver' && <button onClick={generate} disabled={busy}>{busy ? 'Generating…' : 'Generate now'}</button>}</div>
    {notice && <p role="status" className="message">{notice}</p>}{error && <p role="alert" className="message error">{error}</p>}
    {!!issues.length && <div className="allergy-note"><strong>Orders requiring doctor review (not scheduled)</strong><ul>{issues.map(i => <li key={i.prescription_id}>Prescription #{i.prescription_id}: {i.reason}</li>)}</ul></div>}
    {loading ? <p>Loading schedule…</p> : !error && (rows.length ? <div className="table-wrap"><table><thead><tr><th>Time (IST)</th><th>Resident</th><th>Medication order</th><th>Status / recorded outcome</th></tr></thead><tbody>{rows.map(d => <tr key={d.id}><td>{clock.format(new Date(d.scheduled_at))}</td><td>{d.resident_name}<br/>{d.resident_code} · Room {d.room_number}</td><td>{d.medication_name} · {d.strength}<br/>{formatQuantity(d.dose_amount)} {d.dose_unit} · {d.route}{d.instructions && <><br/>{d.instructions}</>}<br/>Order #{d.prescription_id}</td><td><span className={`status-pill ${d.status}`}>{d.status.replaceAll('_', ' ')}</span>{d.administration ? <><br/><small>By {d.administration.caregiver_name}<br/>Recorded: {dateClock.format(new Date(d.administration.recorded_at))}{d.administration.administered_at && <><br/>Given: {dateClock.format(new Date(d.administration.administered_at))}</>}{d.administration.inventory.status !== 'not_applicable' && <><br/>Inventory: {d.administration.inventory.status.replaceAll('_', ' ')}{d.administration.inventory.reason && <><br/>{formatStockMessage(d.administration.inventory.reason)}</>}</>}{d.administration.notes && <><br/>Notes: {d.administration.notes}</>}</small></> : role === 'caregiver' && ['due', 'overdue'].includes(d.status) && <><br/><button className="small-button" type="button" onClick={() => setSelected(d)}>Record outcome</button></>}</td></tr>)}</tbody></table></div> : <p>No scheduled doses on this page.</p>)}
    {selected && <AdministrationForm key={selected.id} token={token} dose={selected} onCancel={() => setSelected(null)} onSaved={() => { setSelected(null); setNotice('Medication outcome recorded.'); setReload(n => n + 1); }}/>}
    <div className="row"><button disabled={page === 0 || loading} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={rows.length < pageSize || loading} onClick={() => setPage(p => p + 1)}>Next</button></div>
    <p>Overdue is a reporting label after 60 minutes, not advice to administer late or change an order. Outcomes are documentation only. Recorded administrations deduct matching eligible stock or flag a discrepancy for review.</p>
  </section>;
}
