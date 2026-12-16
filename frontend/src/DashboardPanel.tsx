import { formatQuantity } from './formatQuantity';
import { useEffect, useState } from 'react';
import { request } from './api';
import { istToday } from './doseUnits';
import './dashboard.css';
import Icon from './Icon';

type Counts = { total: number; upcoming: number; due: number; overdue: number; administered: number; refused: number; withheld: number; missed: number; cancelled: number; review_required: number; recorded: number; eligible: number; documentation_percent: number | null };
type Resident = { resident_id: number; resident_name: string; resident_code: string; room_number: string; counts: Counts };
type Dose = { dose_id: number; resident_id: number; resident_name: string; resident_code: string; medication_name: string; strength: string; dose_amount: string; dose_unit: string; route: string; scheduled_at: string; status: string };
type Overview = { day: string; as_of: string; counts: Counts; residents: Resident[]; attention: Dose[]; upcoming: Dose[]; blocked_orders: number; open_inventory_exceptions: number };
const clock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const dateClock = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' });

export default function DashboardPanel({token, onSchedule, onInventory}: {token: string; onSchedule: (day: string, residentId?: number) => void; onInventory: () => void}) {
  const [day, setDay] = useState(istToday);
  const [data, setData] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [search, setSearch] = useState('');
  useEffect(() => {
    let active = true;
    let inFlight = false;
    setData(null); setLoading(true); setError('');
    async function load() {
      if (inFlight) return;
      inFlight = true;
      try {
        const result = await request<Overview>(`/dashboard/daily?day=${encodeURIComponent(day)}`, token);
        if (active) { setData(result); setError(''); }
      } catch (e) { if (active) { setError(e instanceof Error ? e.message : 'Could not load dashboard'); setData(null); } }
      finally { inFlight = false; if (active) setLoading(false); }
    }
    void load();
    const interval = window.setInterval(() => { void load(); }, 30000);
    return () => { active = false; window.clearInterval(interval); };
  }, [day, token, reload]);
  const c = data?.counts;
  const q = search.trim().toLowerCase();
  const visibleResidents = data?.residents.filter(r => `${r.resident_name} ${r.resident_code} ${r.room_number}`.toLowerCase().includes(q)) ?? [];
  function doseTable(rows: Dose[], empty: string) {
    return rows.length ? <div className="table-wrap"><table><thead><tr><th>Time (IST)</th><th>Resident / order</th><th>Status</th><th>Details</th></tr></thead><tbody>{rows.map(d => <tr key={d.dose_id}><td>{clock.format(new Date(d.scheduled_at))}</td><td>{d.resident_name} · {d.resident_code}<br/>{d.medication_name} · {d.strength}<br/>{formatQuantity(d.dose_amount)} {d.dose_unit} · {d.route}</td><td><span className={`dash-status ${d.status}`}>{d.status.replaceAll('_', ' ')}</span></td><td><button className="small-button" onClick={() => onSchedule(day, d.resident_id)}>Schedule</button></td></tr>)}</tbody></table></div> : <p>{empty}</p>;
  }
  return <div className="dashboard-overview"><section className="panel"><div className="row"><h2>Daily care overview</h2><button className="small-button" onClick={() => onSchedule(day)}>Open schedule</button></div>
    <p>Daily scheduled-dose counts across the facility. All times are IST. This is a documentation overview, not a medication administration instruction.</p>
    <div className="row"><label>Schedule date<input type="date" value={day} onChange={e => { if(e.target.value) setDay(e.target.value); }}/></label><div className="row"><button className="small-button" onClick={() => setDay(istToday())}>Today</button><button className="small-button" disabled={loading} onClick={() => setReload(x => x+1)}>Refresh</button></div></div>
    {loading && <p role="status">Loading dashboard…</p>}{error && <p className="message error" role="alert">{error}</p>}
    {data && c && <><p className="dash-meta">Updated {dateClock.format(new Date(data.as_of))} · refreshes every 30 seconds</p>
      <div className="dash-grid">{([['Scheduled',c.total,''],['Upcoming',c.upcoming,''],['Due',c.due,'due'],['Overdue',c.overdue,'overdue'],['Administered',c.administered,'administered'],['Other outcomes',c.missed+c.refused+c.withheld,'']] as const).map(([label,value,style]) => <div className={`dash-card ${style}`} key={label}><span>{label}<i className="metric-icon"><Icon size={17} name={label==='Administered'?'check':label==='Overdue'?'warning':label==='Due'||label==='Upcoming'?'clock':'schedule'}/></i></span><strong>{value}</strong></div>)}</div>
      <h3>Daily documentation</h3><div className="row"><strong>{c.recorded} / {c.eligible} eligible scheduled doses</strong><span>{c.documentation_percent === null ? 'Not applicable' : `${c.documentation_percent}%`}</span></div>
      <progress className="dash-progress" aria-label="Daily documentation progress" max={100} value={c.documentation_percent ?? 0}/>
      <p>Missed: {c.missed} · Refused: {c.refused} · Withheld: {c.withheld} · Cancelled: {c.cancelled} · Review required: {c.review_required}. Documentation includes all recorded outcomes; it is not an adherence rate. Cancelled and review-required doses are excluded from the denominator. Upcoming eligible doses are included.</p>
      {(data.blocked_orders > 0 || data.open_inventory_exceptions > 0) && <div className="allergy-note"><strong>Facility-wide review items</strong><p>{data.blocked_orders} active order(s) require doctor review · {data.open_inventory_exceptions} unresolved inventory discrepancy/discrepancies.</p><div className="row"><button className="small-button" onClick={() => onSchedule(day)}>Schedule warnings</button><button className="small-button" onClick={onInventory}>Inventory</button></div></div>}
    </>}
    </section>{data && <><section className="panel"><h2>Needs attention</h2><p>First 10 due, overdue or review-required scheduled doses for the selected date. Consult the authorized workflow before taking action.</p>{doseTable(data.attention,'No doses in these categories for this date.')}</section>
    <section className="panel"><h2>Upcoming doses</h2><p>Next 10 upcoming doses on the selected date.</p>{doseTable(data.upcoming,'No upcoming doses for this date.')}</section>
    <section className="panel"><h2>Resident-wise progress</h2><label>Search residents<input value={search} onChange={e => setSearch(e.target.value)} placeholder="Name, resident code or room" /></label><p>{visibleResidents.length} resident(s) with scheduled doses shown.</p>
      {visibleResidents.length ? <div className="table-wrap"><table><thead><tr><th>Resident</th><th>Recorded / eligible</th><th>Due / overdue</th><th>Schedule</th></tr></thead><tbody>{visibleResidents.map(r => <tr key={r.resident_id}><td>{r.resident_name}<br/>{r.resident_code} · Room {r.room_number}</td><td>{r.counts.recorded} / {r.counts.eligible}<br/><small>{r.counts.documentation_percent === null ? 'N/A' : `${r.counts.documentation_percent}% documented`}</small></td><td>{r.counts.due} / {r.counts.overdue}</td><td><button className="small-button" onClick={() => onSchedule(day,r.resident_id)}>View</button></td></tr>)}</tbody></table></div> : <p>No matching residents for this date.</p>}
    </section></>}</div>;
}
