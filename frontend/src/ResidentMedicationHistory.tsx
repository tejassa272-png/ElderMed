import { useEffect, useState } from 'react';
import { request } from './api';
import { formatQuantity } from './formatQuantity';

type Order = {
  id: number; medication_name: string; strength: string; doctor_name: string;
  dose_amount: string; dose_unit: string; route: string; instructions: string | null;
  start_date: string; end_date: string | null; status: string; times: string[];
};
type HistoryRow = {
  dose_id: number; medication_name: string; strength: string; scheduled_ist: string;
  dose_amount: string; dose_unit: string; status: string; caregiver: string | null;
  recorded_ist: string | null; notes: string | null;
};
type History = { history: HistoryRow[] };
const PAGE = 10;
const today = () => {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
  const get = (kind: string) => parts.find(p => p.type === kind)?.value;
  return `${get('year')}-${get('month')}-${get('day')}`;
};
function daysAgo(n: number) {
  const d = new Date(today() + 'T00:00:00Z');
  d.setUTCDate(d.getUTCDate() - n);
  return d.toISOString().slice(0, 10);
}
const stamp = (value: string | null) => value ? new Date(value).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—';
const errorText = (e: unknown) => e instanceof Error ? e.message : 'Unable to load medication records.';
const statusLabel = (s: string) => s.replaceAll('_', ' ');

export default function ResidentMedicationHistory({ residentId, token }: { residentId: number; token: string }) {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [history, setHistory] = useState<HistoryRow[] | null>(null);
  const [orderError, setOrderError] = useState('');
  const [historyError, setHistoryError] = useState('');
  const [orderPage, setOrderPage] = useState(0);
  const [historyPage, setHistoryPage] = useState(0);
  const [start, setStart] = useState(() => daysAgo(6));
  const [end, setEnd] = useState(today);
  const [range, setRange] = useState(() => ({ start: daysAgo(6), end: today() }));
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let current = true;
    setOrders(null); setOrderError('');
    const params = new URLSearchParams({ resident_id: String(residentId), offset: String(orderPage * PAGE), limit: String(PAGE + 1) });
    request<Order[]>(`/prescriptions?${params}`, token)
      .then(data => { if (current) setOrders(data); })
      .catch(e => { if (current) setOrderError(errorText(e)); });
    return () => { current = false; };
  }, [residentId, token, orderPage, revision]);

  useEffect(() => {
    let current = true;
    setHistory(null); setHistoryError(''); setHistoryPage(0);
    const params = new URLSearchParams({ ...range, resident_id: String(residentId) });
    request<History>(`/reports/medications?${params}`, token)
      .then(data => { if (current) setHistory([...data.history].reverse()); })
      .catch(e => { if (current) setHistoryError(errorText(e)); });
    return () => { current = false; };
  }, [residentId, token, range, revision]);

  function preset(n: number) {
    const a = daysAgo(n - 1), b = today();
    setStart(a); setEnd(b); setRange({ start: a, end: b });
  }

  return <div className="resident-medication-history">
    <div className="row"><h3>Medication history</h3><button type="button" onClick={() => setRevision(n => n + 1)}>Refresh history</button></div>
    <h4>Prescriptions</h4>
    <p>Authorized medication orders for this resident, including past and discontinued prescriptions.</p>
    {orderError ? <p className="message error" role="alert">{orderError}</p> : orders === null ? <p role="status">Loading prescriptions…</p> : orders.length === 0 ? <p>No prescriptions recorded for this resident.</p> : <>
      <div className="table-wrap"><table><thead><tr><th>Medication / dose</th><th>Doctor / instructions</th><th>Daily times (IST)</th><th>Order dates</th><th>Status</th></tr></thead><tbody>
        {orders.slice(0, PAGE).map(o => <tr key={o.id}>
          <td><strong>{o.medication_name} · {o.strength}</strong><br/>{formatQuantity(o.dose_amount)} {o.dose_unit} · {o.route}</td>
          <td>{o.doctor_name}<br/>{o.instructions || 'No instructions recorded.'}</td>
          <td>{o.times.map(t => t.slice(0, 5)).join(', ') || '—'}</td>
          <td>{o.start_date}<br/>{o.end_date ? `to ${o.end_date}` : 'No end date'}</td>
          <td><span className={`status-pill ${o.status}`}>{statusLabel(o.status)}</span></td>
        </tr>)}
      </tbody></table></div>
    </>}
    <div className="row pagination"><button type="button" disabled={orderPage === 0 || orders === null && !orderError} onClick={() => setOrderPage(p => p - 1)}>Previous</button><span>Prescription page {orderPage + 1}</span><button type="button" disabled={!orders || orders.length <= PAGE} onClick={() => setOrderPage(p => p + 1)}>Next</button></div>
    <h4>Medication administration history</h4>
    <p>Scheduled doses and caregiver-recorded outcomes. A scheduled dose alone is not evidence of administration.</p>
    <div className="report-actions"><button type="button" onClick={() => preset(1)}>Today</button><button type="button" onClick={() => preset(7)}>Last 7 days</button><button type="button" onClick={() => preset(30)}>Last 30 days</button></div>
    <form onSubmit={e => { e.preventDefault(); setRange({ start, end }); }}>
      <div className="report-dates"><label>Start date<input type="date" required value={start} max={end} onChange={e => setStart(e.target.value)}/></label><label>End date<input type="date" required value={end} min={start} onChange={e => setEnd(e.target.value)}/></label></div>
      <button>Apply date range</button>
    </form>
    {historyError ? <p className="message error" role="alert">{historyError}</p> : history === null ? <p role="status">Loading administration history…</p> : <>
      <p>{history.length} scheduled record(s) · {range.start} to {range.end} (IST)</p>
      {history.length === 0 ? <p>No scheduled medication records in this date range. Try another date range or check the medication schedule.</p> : <div className="table-wrap"><table><thead><tr><th>Scheduled (IST)</th><th>Medication / dose</th><th>Outcome / status</th><th>Recorded by / time (IST)</th><th>Notes</th></tr></thead><tbody>
        {history.slice(historyPage * PAGE, (historyPage + 1) * PAGE).map(r => <tr key={r.dose_id}>
          <td>{stamp(r.scheduled_ist)}</td><td>{r.medication_name} · {r.strength}<br/>{formatQuantity(r.dose_amount)} {r.dose_unit}</td>
          <td><span className={`status-pill ${r.status}`}>{statusLabel(r.status)}</span></td>
          <td>{r.caregiver || '—'}<br/>{stamp(r.recorded_ist)}</td><td>{r.notes || '—'}</td>
        </tr>)}
      </tbody></table></div>}
      <div className="row pagination"><button type="button" disabled={historyPage === 0} onClick={() => setHistoryPage(p => p - 1)}>Previous</button><span>History page {historyPage + 1}</span><button type="button" disabled={(historyPage + 1) * PAGE >= history.length} onClick={() => setHistoryPage(p => p + 1)}>Next</button></div>
    </>}
  </div>;
}
