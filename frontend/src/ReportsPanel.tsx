import { formatQuantity } from './formatQuantity';
import { useEffect, useState } from 'react';
import { request, responseError } from './api';
import './reports.css';

type Counts = {total:number; upcoming:number; due:number; overdue:number; administered:number; missed:number; refused:number; withheld:number; cancelled:number; review_required:number; recorded:number; eligible:number; elapsed_eligible:number; documentation_percent:number|null; recorded_administration_percent:number|null};
type History = {dose_id:number; resident_id:number; resident_name:string; resident_code:string; medication_name:string; strength:string; scheduled_ist:string; dose_amount:string; dose_unit:string; status:string; caregiver:string|null; recorded_ist:string|null; notes:string|null};
type Report = {start:string; end:string; as_of:string; counts:Counts; daily:(Counts & {day:string})[]; residents:{resident_id:number; resident_name:string; resident_code:string; counts:Counts}[]; history:History[]};
type Stock = {stock_as_of:string; products:{medication_id:number; name:string; strength:string; form:string; stock_unit:string; is_active:boolean; received:string; deducted:string; net_adjustment:string; available:string; expired:string; expiring_soon:string}[]};
const today = () => new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
function daysAgo(n:number) { const d = new Date(today()+'T00:00:00Z'); d.setUTCDate(d.getUTCDate()-n); return d.toISOString().slice(0,10); }
const pct = (n:number|null) => n === null ? '—' : `${n.toFixed(1)}%`;
const stamp = (s:string|null) => s ? new Date(s).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'}) : '—';
const quantity = formatQuantity;
const series = ['administered','missed','refused','withheld','due','overdue','upcoming','cancelled','review_required'] as const;

export default function ReportsPanel({token}:{token:string}) {
  const [start,setStart]=useState(()=>daysAgo(6)); const [end,setEnd]=useState(today);
  const [result,setResult]=useState<{report:Report; stock:Stock}|null>(null);
  const [resident,setResident]=useState(''); const [page,setPage]=useState(0);
  const [busy,setBusy]=useState(false); const [error,setError]=useState('');
  const [revision,setRevision]=useState(0);
  const [inspected,setInspected]=useState('');
  const [applied,setApplied]=useState({start,end});
  useEffect(()=>{
    let active=true; setBusy(true); setError(''); setResult(null); setResident(''); setPage(0); setInspected('');
    const params=new URLSearchParams(applied).toString();
    Promise.all([request<Report>(`/reports/medications?${params}`,token),request<Stock>(`/reports/inventory?${params}`,token)])
      .then(([report,stock])=>{if(active)setResult({report,stock});})
      .catch(e=>{if(active)setError(e instanceof Error?e.message:'Report failed');})
      .finally(()=>{if(active)setBusy(false);});
    return ()=>{active=false;};
  },[token,applied,revision]);
  function preset(n:number){const a=daysAgo(n-1),b=today();setStart(a);setEnd(b);setApplied({start:a,end:b});}
  async function download(kind:'daily'|'residents'|'history'|'inventory') {
    setError('');
    try {
      const params=new URLSearchParams(applied);
      if(kind==='history' && resident)params.set('resident_id',resident);
      const response=await fetch(`/api/reports/export/${kind}?${params}`,{headers:{Authorization:`Bearer ${token}`},cache:'no-store'});
      if(!response.ok)throw new Error(await responseError(response));
      const url=URL.createObjectURL(await response.blob());const a=document.createElement('a');a.href=url;a.download=`eldermed-${kind}-${applied.start}-${applied.end}.csv`;document.body.appendChild(a);a.click();a.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
    } catch(e){setError(e instanceof Error?e.message:'Export failed');}
  }
  const report=result?.report,stock=result?.stock;
  const inspectedDay=report?.daily.find(d=>d.day===inspected);
  const history=report?.history.filter(r=>!resident||String(r.resident_id)===resident)??[];
  return <>
    <section className="panel"><h2>Reports and analytics</h2><p>Read-only operational reports. Dates are inclusive and use IST. Reports cover existing scheduled records, not every theoretically prescribed dose.</p>
      <div className="report-actions"><button onClick={()=>preset(1)}>Today</button><button onClick={()=>preset(7)}>Last 7 days</button><button onClick={()=>preset(30)}>Last 30 days</button></div>
      <form onSubmit={e=>{e.preventDefault();setApplied({start,end});setRevision(x=>x+1);}}><div className="report-dates"><label>Start date<input type="date" required value={start} onChange={e=>setStart(e.target.value)}/></label><label>End date<input type="date" required min={start} value={end} onChange={e=>setEnd(e.target.value)}/></label></div><button disabled={busy}>Generate report</button></form>
      {busy&&<p role="status">Loading reports…</p>}{error&&<p className="message error" role="alert">{error}</p>}
      {report&&<p>Showing {report.start} through {report.end}. Snapshot: {stamp(report.as_of)} IST.</p>}
    </section>
    {report&&stock&&<>
      <section className="panel"><h2>Medication outcomes</h2><div className="dash-grid">{([['Scheduled',report.counts.total],['Administered',report.counts.administered],['Missed',report.counts.missed],['Refused',report.counts.refused],['Withheld',report.counts.withheld],['Overdue',report.counts.overdue]] as const).map(([label,value])=><div className="dash-card" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      <p><strong>Documentation: {pct(report.counts.documentation_percent)}</strong> ({report.counts.recorded}/{report.counts.eligible} eligible scheduled doses, including upcoming)</p>
      <p><strong>Recorded administration: {pct(report.counts.recorded_administration_percent)}</strong> ({report.counts.administered}/{report.counts.elapsed_eligible} elapsed eligible doses). Neither metric proves adherence. Cancelled and review-required doses are excluded.</p>
      <h3>Daily outcome trends</h3><div className="report-legend">{series.map(s=><span key={s}><i className={`report-segment ${s}`}/>{s.replace('_',' ')}</span>)}</div>
      <div className="report-chart" aria-label="Daily outcome trends">{report.daily.map(d=><div className="report-chart-row" key={d.day}><button className="report-day" aria-pressed={inspected===d.day} onClick={()=>setInspected(d.day)}>{d.day}</button><div className="report-track" title={series.map(s=>`${s}: ${d[s]}`).join(', ')}>{series.map(s=>d[s]>0&&<span key={s} className={`report-segment ${s}`} style={{width:`${100*d[s]/Math.max(1,...report.daily.map(x=>x.total))}%`}}/>)}</div><strong>{d.total}</strong></div>)}</div>
      {inspectedDay&&<div className="chart-inspect" role="status"><strong>{inspectedDay.day} · {inspectedDay.total} scheduled</strong>{series.map(k=><span key={k}>{k.replaceAll('_',' ')}: {inspectedDay[k]}</span>)}</div>}
      <details><summary>Daily data table</summary><div className="table-wrap"><table><thead><tr><th>Day</th><th>Scheduled</th><th>Administered</th><th>Missed</th><th>Refused</th><th>Withheld</th><th>Overdue</th></tr></thead><tbody>{report.daily.map(d=><tr key={d.day}><td>{d.day}</td><td>{d.total}</td><td>{d.administered}</td><td>{d.missed}</td><td>{d.refused}</td><td>{d.withheld}</td><td>{d.overdue}</td></tr>)}</tbody></table></div></details><button onClick={()=>void download('daily')}>Export daily CSV</button></section>
      <section className="panel"><div className="row"><h2>Resident-wise report</h2><button onClick={()=>void download('residents')}>Export CSV</button></div><div className="table-wrap"><table><thead><tr><th>Resident</th><th>Recorded / eligible</th><th>Administered</th><th>Missed</th><th>History</th></tr></thead><tbody>{report.residents.map(r=><tr key={r.resident_id}><td>{r.resident_name}<br/>{r.resident_code}</td><td>{r.counts.recorded}/{r.counts.eligible}<br/>{pct(r.counts.documentation_percent)}</td><td>{r.counts.administered}</td><td>{r.counts.missed}</td><td><button className="small-button" onClick={()=>{setResident(String(r.resident_id));setPage(0);document.getElementById('report-history')?.scrollIntoView({block:'start'});}}>View</button></td></tr>)}</tbody></table></div>{!report.residents.length&&<p>No scheduled records in this period.</p>}</section>
      <section className="panel" id="report-history"><div className="row"><h2>Medication history</h2><button onClick={()=>void download('history')}>Export history CSV</button></div><label>Resident<select value={resident} onChange={e=>{setResident(e.target.value);setPage(0);}}><option value="">All residents</option>{report.residents.map(r=><option key={r.resident_id} value={r.resident_id}>{r.resident_name} · {r.resident_code}</option>)}</select></label><p>{history.length} records. Includes scheduled occurrences without an outcome.</p><div className="table-wrap"><table><thead><tr><th>Scheduled (IST)</th><th>Resident / medicine</th><th>Outcome / status</th><th>Recorded by</th></tr></thead><tbody>{history.slice(page*15,page*15+15).map(r=><tr key={r.dose_id}><td>{stamp(r.scheduled_ist)}</td><td>{r.resident_name}<br/>{r.medication_name} {r.strength}<br/>{formatQuantity(r.dose_amount)} {r.dose_unit}</td><td><span className={`status-pill ${r.status}`}>{r.status.replaceAll('_',' ')}</span>{r.notes&&<><br/>{r.notes}</>}</td><td>{r.caregiver??'—'}<br/>{stamp(r.recorded_ist)}</td></tr>)}</tbody></table></div><div className="row pagination"><button disabled={!page} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page+1}</span><button disabled={(page+1)*15>=history.length} onClick={()=>setPage(p=>p+1)}>Next</button></div></section>
      <section className="panel"><div className="row"><h2>Inventory analytics</h2><button onClick={()=>void download('inventory')}>Export stock CSV</button></div><p>Receipts, deductions and adjustments cover the selected dates. Available, expiring and expired stock are current quantities as of {stock.stock_as_of} IST, not historical balances. Each product retains its own stock unit.</p><div className="table-wrap"><table><thead><tr><th>Product / unit</th><th>Received</th><th>Deducted</th><th>Net adjustment</th><th>Available</th><th>Expiring / expired</th></tr></thead><tbody>{stock.products.map(m=><tr key={m.medication_id}><td>{m.name} {m.strength}<br/>{m.form} · {m.stock_unit}{!m.is_active&&' · inactive'}</td><td>{quantity(m.received)}</td><td>{quantity(m.deducted)}</td><td>{quantity(m.net_adjustment)}</td><td>{quantity(m.available)}</td><td>{quantity(m.expiring_soon)} / {quantity(m.expired)}</td></tr>)}</tbody></table></div>{!stock.products.length&&<p>No catalogue products.</p>}<p>Only actual inventory ledger deductions count as consumption. Unreconciled stock discrepancies and pre-inventory administration records are not estimated.</p></section>
    </>}
  </>;
}
