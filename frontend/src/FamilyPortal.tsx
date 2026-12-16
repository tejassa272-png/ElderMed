import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request } from './api';
import { formatQuantity } from './formatQuantity';
import Icon from './Icon';

type Resident = { id:number; full_name:string; resident_code:string; relationship?:string; is_active?:boolean };
type Link = {resident_id:number;resident_name:string;resident_code:string;relationship:string;active:boolean};
type Account = {id:number;full_name:string;email:string;links:Link[]};
type Order = {id:number;medication:string;strength:string;doctor:string;dose_amount:string;dose_unit:string;route:string;instructions:string|null;start_date:string;end_date:string|null;times:string[]};
type Dose = {id:number;medication:string;strength:string;scheduled_at:string;status:string;recorded_at:string|null;administered_at:string|null};
type Care = {day:string;orders:Order[];doses:Dose[];has_more:boolean};
const today = () => { const parts = new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()); const get = (kind:string) => parts.find(p=>p.type===kind)?.value; return `${get('year')}-${get('month')}-${get('day')}`; }; 
const displayTime = (value:string) => new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',hour12:true}).format(new Date(value));
const stamp = (value:string) => new Date(value).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});
const label = (status:string) => status === 'overdue' ? 'Outcome overdue' : status.replace(/_/g,' ').replace(/^./,s=>s.toUpperCase());
const errorText = (e:unknown) => e instanceof Error ? e.message : 'Request failed.';

export function FamilyPortal({token,name,onLogout}:{token:string;name:string;onLogout:()=>void}) {
  const [residents,setResidents]=useState<Resident[]>([]),[selected,setSelected]=useState<number|null>(null);
  const [day,setDay]=useState(today),[page,setPage]=useState(0),[loadedCare,setCare]=useState<{residentId:number;day:string;page:number;data:Care}|null>(null);
  const [error,setError]=useState(''),[loading,setLoading]=useState(true),[refresh,setRefresh]=useState(0);
  useEffect(()=>{
    let live=true; let pending=false;
    async function load(){if(pending)return;pending=true;try{const list=await request<Resident[]>('/family/residents',token);if(!live)return;setResidents(list);setSelected(old=>list.some(r=>r.id===old)?old:list[0]?.id??null);setError('');}catch(e){if(live){setResidents([]);setSelected(null);setCare(null);setError(errorText(e));}}finally{pending=false;if(live)setLoading(false);}}
    void load(); const timer=window.setInterval(load,30000);return()=>{live=false;clearInterval(timer);};
  },[token,refresh]);
  useEffect(()=>{
    setCare(null);if(selected===null)return;let live=true;let pending=false;
    async function load(){if(pending)return;pending=true;try{const result=await request<Care>(`/family/residents/${selected}?day=${encodeURIComponent(day)}&offset=${page*50}`,token);if(live){setCare({residentId:selected!,day,page,data:result});setError('');}}catch(e){if(live){setCare(null);setError(errorText(e));}}finally{pending=false;}}
    void load();const timer=window.setInterval(load,30000);return()=>{live=false;clearInterval(timer);};
  },[selected,day,page,token,refresh]);
  const resident=residents.find(r=>r.id===selected);
  const care=loadedCare && loadedCare.residentId===selected && loadedCare.day===day && loadedCare.page===page ? loadedCare.data : null;
  return <div className="family-shell"><header className="family-header"><div className="brand"><span className="brand-symbol"><Icon name="brand" size={27}/></span><span><strong>ElderMed.</strong><small>FAMILY PORTAL</small></span></div><button onClick={onLogout}><Icon name="logout" size={16}/> Sign out</button></header>
    <main className="workspace-main family-main"><div className="page-heading"><div><p className="eyebrow">YOUR FAMILY'S CARE</p><h1>Welcome, {name}</h1><p className="intro">Stay informed about authorized medication orders and documented outcomes.</p></div><span className="role-pill">Read-only access</span></div>
    {error&&<p className="message error" role="alert">{error}</p>}{loading&&<p role="status">Loading linked residents…</p>}
    {!loading&&!resident&&<section className="panel"><h2>No linked residents</h2><p>Contact the facility administrator to request authorized access.</p></section>}
    {resident&&<><section className="panel"><div className="panel-heading"><div><p className="eyebrow">LINKED RESIDENT</p><h2>{resident.full_name}</h2><p>{resident.resident_code} · {resident.relationship}</p></div><button onClick={()=>setRefresh(n=>n+1)}>Refresh</button></div><label>Family member<select value={selected??''} onChange={e=>{setCare(null);setSelected(Number(e.target.value));setPage(0);}}>{residents.map(r=><option key={r.id} value={r.id}>{r.full_name} · {r.resident_code}</option>)}</select></label></section>
    {!care&&!error&&<p role="status">Loading care information…</p>}
    {care&&<section className="panel"><h2>Doctor's current prescriptions</h2><p>Authorized orders and instructions, not proof that medication was taken.</p>{care.orders.length===0?<p>No current shareable prescriptions.</p>:<div className="family-orders">{care.orders.map(o=><article className="family-order" key={o.id}><span className="status-pill active">Active order</span><h3>{o.medication} · {o.strength}</h3><p>{formatQuantity(o.dose_amount)} {o.dose_unit} · {o.route}</p><p>Doctor: {o.doctor}</p><p>Daily times (IST): {o.times.map(t=>t.slice(0,5)).join(', ')}</p><p>{o.start_date} – {o.end_date??'Ongoing'}</p><strong>Doctor's instructions</strong><p>{o.instructions||'No instructions recorded.'}</p></article>)}</div>}</section>}
    <section className="panel"><h2>Medication history</h2><p>Outcomes recorded by authorized caregivers. An administered record is not independent proof of ingestion.</p><label>Schedule date (IST)<input type="date" value={day} onChange={e=>{if(e.target.value){setCare(null);setDay(e.target.value);setPage(0);}}}/></label>{care&&<><div className="table-wrap"><table><thead><tr><th>Scheduled time</th><th>Medication</th><th>Recorded outcome</th><th>Recorded at (IST)</th></tr></thead><tbody>{care.doses.map(d=><tr key={d.id}><td>{displayTime(d.scheduled_at)}</td><td>{d.medication} · {d.strength}</td><td><span className={`status-pill ${d.status}`}>{label(d.status)}</span>{d.administered_at&&<small className="family-time">Given (recorded): {stamp(d.administered_at)}</small>}</td><td>{d.recorded_at?stamp(d.recorded_at):'—'}</td></tr>)}</tbody></table></div>{!care.doses.length&&<p>No scheduled records for this date.</p>}<div className="row"><button disabled={page===0} onClick={()=>setPage(n=>n-1)}>Previous</button><span>Page {page+1}</span><button disabled={!care.has_more} onClick={()=>setPage(n=>n+1)}>Next</button></div></>}</section></>}
    <footer>ElderMed · Family care overview · All times IST · Not for clinical use</footer></main></div>;
}

export function FamilyAccounts({token}:{token:string}) {
  const [accounts,setAccounts]=useState<Account[]>([]),[residents,setResidents]=useState<Resident[]>([]);
  const [error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0);
  useEffect(()=>{let live=true;async function load(){try{const users=await request<Account[]>('/family/accounts',token);const list:Resident[]=[];for(let offset=0;;offset+=100){const batch=await request<Resident[]>(`/residents?limit=100&offset=${offset}`,token);list.push(...batch.filter(r=>r.is_active));if(batch.length<100)break;}if(live){setAccounts(users);setResidents(list);}}catch(e){if(live)setError(errorText(e));}}void load();return()=>{live=false;};},[token,revision]);
  const link=(form:FormData)=>({resident_id:Number(form.get('resident_id')),relationship:String(form.get('relationship')),authorized:form.get('authorized')==='on'});
  async function submit(e:FormEvent<HTMLFormElement>,userId?:number){e.preventDefault();const el=e.currentTarget;const form=new FormData(el);setBusy(true);setError('');setNotice('');try{if(userId)await request(`/family/accounts/${userId}/links`,token,link(form));else await request('/family/accounts',token,{full_name:form.get('full_name'),email:form.get('email'),password:form.get('password'),link:link(form)});el.reset();setNotice(userId?'Resident access granted.':'Family account created.');setRevision(n=>n+1);}catch(e){setError(errorText(e));}finally{setBusy(false);}}
  async function revoke(userId:number,residentId:number){if(!window.confirm('Revoke this account’s access to the resident?'))return;setBusy(true);setError('');setNotice('');try{await request(`/family/accounts/${userId}/links/${residentId}`,token,undefined,'DELETE');setNotice('Access revoked.');setRevision(n=>n+1);}catch(e){setError(errorText(e));}finally{setBusy(false);}}
  const fields=()=> <><label>Resident<select name="resident_id" required defaultValue=""><option value="" disabled>Choose authorized resident</option>{residents.map(r=><option key={r.id} value={r.id}>{r.full_name} · {r.resident_code}</option>)}</select></label><label>Relationship<input name="relationship" placeholder="e.g. Daughter, son, authorized representative" required maxLength={80}/></label><label className="check-row"><input name="authorized" type="checkbox" required/> I verified the relationship, identity and permission to share these care records.</label></>;
  return <><section className="panel"><h2>Create family account</h2><p>Grant read-only access only after verifying the resident's permission or other appropriate authorization.</p><form onSubmit={e=>void submit(e)}><label>Full name<input name="full_name" required maxLength={120}/></label><label>Email<input name="email" type="email" required maxLength={254}/></label><label>Initial password<input name="password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required/></label>{fields()}<button disabled={busy}>Create family account</button></form></section>{notice&&<p className="message" role="status">{notice}</p>}{error&&<p className="message error" role="alert">{error}</p>}<section className="panel"><h2>Family access directory</h2>{!accounts.length&&<p>No family accounts created.</p>}{accounts.map(a=><article className="family-order" key={a.id}><h3>{a.full_name}</h3><p>{a.email}</p>{a.links.map(l=><div className="family-link" key={l.resident_id}><span>{l.resident_name} · {l.resident_code} · {l.relationship} · {l.active?'Authorized':'Inactive / revoked'}</span>{l.active&&<button disabled={busy} onClick={()=>void revoke(a.id,l.resident_id)}>Revoke access</button>}</div>)}<details><summary>Grant another resident link</summary><form onSubmit={e=>void submit(e,a.id)}>{fields()}<button disabled={busy}>Grant access</button></form></details></article>)}</section></>;
}
