import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request } from './api';
import ResidentPanel from './ResidentPanel';
import MedicationPanel from './MedicationPanel';
import PrescriptionPanel from './PrescriptionPanel';
import OcrPanel from './OcrPanel';
import SchedulePanel from './SchedulePanel';
import InventoryPanel from './InventoryPanel';
import DashboardPanel from './DashboardPanel';
import NotificationPanel, { type AlertPage } from './NotificationPanel';
import './notifications.css';
import ReportsPanel from './ReportsPanel';
import Icon from './Icon';
import {FamilyPortal, FamilyAccounts} from './FamilyPortal';
import './shell.css';
import './family.css';

type User = { id: number; full_name: string; email: string; role: 'admin' | 'doctor' | 'caregiver' | 'family'; is_active: boolean };


type Tab = 'residents' | 'medications' | 'prescriptions' | 'ocr' | 'staff' | 'schedule' | 'inventory' | 'dashboard' | 'notifications' | 'reports' | 'family';
const sections: { label:string; items:{id:Tab; title:string; description:string; role?:User['role']}[] }[] = [
  {label:'Workspace', items:[{id:'dashboard',title:'Overview',description:'Daily medication activity and facility-wide review items.'},{id:'schedule',title:'Medication schedule',description:'Review scheduled doses and recorded outcomes.'},{id:'notifications',title:'Notifications',description:'Keep track of active reminders and issues.'}]},
  {label:'Resident care', items:[{id:'residents',title:'Residents',description:'Manage resident profiles and recorded allergies.'},{id:'medications',title:'Medications',description:'Browse the facility medication catalogue.'},{id:'prescriptions',title:'Prescriptions',description:'Review authorized medication orders.'},{id:'ocr',title:'Prescription OCR',description:'Digitize and verify uploaded prescription photographs.',role:'doctor'}]},
  {label:'Operations', items:[{id:'inventory',title:'Inventory',description:'Track batch quantities, expiry dates and stock movements.'},{id:'reports',title:'Reports & analytics',description:'Explore medication outcomes and inventory trends.'},{id:'staff',title:'Staff accounts',description:'Manage authorized staff access.',role:'admin'},{id:'family',title:'Family accounts',description:'Grant and revoke resident-specific family access.',role:'admin'}]},
];
const roleText = {admin:'Facility administration',doctor:'Clinical review',caregiver:'Daily resident care'};
function Brand(){return <div className="brand"><span className="brand-symbol"><Icon name="brand" size={27}/></span><span><strong>ElderMed<span className="brand-dot">.</span></strong><small>RESIDENT CARE</small></span></div>}
export default function App() {
  const [token, setToken] = useState('');
  const [user, setUser] = useState<User | null>(null);
  const [staff, setStaff] = useState<User[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<Tab>('dashboard');

  const [collapsed,setCollapsed]=useState(false);
  const [mobileOpen,setMobileOpen]=useState(false);
  const [showPassword,setShowPassword]=useState(false);
  const page=sections.flatMap(s=>s.items).find(i=>i.id===tab)!;
  function navigate(id:Tab) { if(id==='schedule')setScheduleTarget({}); setTab(id);setMobileOpen(false); }
  useEffect(()=>{window.scrollTo(0,0);document.title=`ElderMed | ${user?.role === 'family' ? 'Family portal' : user ? page.title : 'Sign in'}`;},[tab,user,page.title]);
  useEffect(()=>{if(!mobileOpen)return;const close=(e:KeyboardEvent)=>{if(e.key==='Escape')setMobileOpen(false);};window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close);},[mobileOpen]);
  const [unreadCount, setUnreadCount] = useState<number | null>(null);
  useEffect(() => {
    if (!token || user?.role === 'family') { setUnreadCount(null); return; }
    let active = true;
    let pending = false;
    async function load() {
      if (pending) return;
      pending = true;
      try { const result = await request<AlertPage>('/notifications?limit=1', token); if (active) setUnreadCount(result.unread_count); }
      catch { if (active) setUnreadCount(null); }
      finally { pending = false; }
    }
    void load();
    const timer = window.setInterval(load, 30000);
    return () => { active = false; window.clearInterval(timer); };
  }, [token, user?.role]);

  const [scheduleTarget, setScheduleTarget] = useState<{day?: string; residentId?: number}>({});
  function openSchedule(day: string, residentId?: number) { setScheduleTarget({day, residentId}); setTab('schedule'); setMobileOpen(false); }

  function logout() { setMobileOpen(false); setShowPassword(false); setToken(''); setUser(null); setStaff([]); setTab('dashboard'); setScheduleTarget({}); setError(''); setNotice(''); }

  useEffect(() => {
    if (!token) return;
    const expired = (event: Event) => {
      if ((event as CustomEvent<string>).detail !== token) return;
      logout(); setError('Your session expired. Please sign in again.');
    };
    window.addEventListener('eldermed:session-expired', expired);
    return () => window.removeEventListener('eldermed:session-expired', expired);
  }, [token]);

  useEffect(() => {
    if (user?.role !== 'admin') return;
    let cancelled = false;
    request<User[]>('/users', token).then(rows => { if (!cancelled) setStaff(rows.filter(row=>row.role!=='family')); })
      .catch(e => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [user, token]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const result = await request<{ access_token: string }>('/auth/login', '', { email: form.get('email'), password: form.get('password') });
      const profile = await request<User>('/auth/me', result.access_token);
      setToken(result.access_token); setUser(profile);
    } catch (e) { setError(e instanceof Error ? e.message : 'Login failed'); }
    finally { setBusy(false); }
  }

  async function createStaff(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    setBusy(true); setError(''); setNotice('');
    try {
      const created = await request<User>('/users', token, Object.fromEntries(form));
      setStaff(rows => [...rows, created]); element.reset(); setNotice('Staff account created.');
    } catch (e) { setError(e instanceof Error ? e.message : 'Account creation failed'); }
    finally { setBusy(false); }
  }

  if (!user) return <main className="login-layout">
    <aside className="login-story"><Brand/><div className="story-content"><span className="story-kicker"><span/> ELDERLY CARE MANAGEMENT</span><h1>Thoughtful care.<br/>Clearer every day.</h1><p>One workspace for medication records, resident care and inventory oversight.</p><div className="story-features">{[['schedule','Organized medication schedules'],['ocr','Doctor-reviewed prescription recognition'],['inventory','Transparent inventory tracking']].map(([icon,text])=><div key={icon}><span><Icon name={icon}/></span>{text}</div>)}</div></div><p className="story-footer">ElderMed · Resident care management</p></aside>
    <section className="login-side"><div className="login-box"><div className="mobile-brand"><Brand/></div><p className="eyebrow">CARE PORTAL</p><h1>Welcome back</h1><p className="intro">Sign in with your authorized staff or family account.</p><form onSubmit={login}><label>Email address<input name="email" type="email" autoComplete="username" placeholder="you@example.com" required maxLength={254}/></label><label>Password<span className="password-wrap"><input name="password" type={showPassword?'text':'password'} autoComplete="current-password" placeholder="Enter your password" required maxLength={128}/><button type="button" className="password-toggle" aria-label={showPassword?'Hide password':'Show password'} aria-pressed={showPassword} onClick={()=>setShowPassword(v=>!v)}><Icon name="eye"/></button></span></label>{error && <p className="message error" role="alert">{error}</p>}<button className="login-submit" disabled={busy}>{busy?'Signing in…':'Sign in'}<Icon name="chevron" size={17}/></button></form><p className="login-help">Need access? Contact your facility administrator.</p><p className="login-safety">Demonstration data only. Not for clinical use.</p></div></section></main>;
  if (user.role === "family") return <FamilyPortal token={token} name={user.full_name} onLogout={logout}/>;
  return <div className={`app-shell ${collapsed?'is-collapsed':''} ${mobileOpen?'mobile-open':''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    {mobileOpen && <button className="mobile-overlay" aria-label="Close navigation" onClick={()=>setMobileOpen(false)}/>}
    <aside className="sidebar" aria-label="Staff workspace"><div className="sidebar-brand"><Brand/><button className="collapse-button" aria-label={collapsed?'Expand sidebar':'Collapse sidebar'} aria-expanded={!collapsed} onClick={()=>setCollapsed(v=>!v)}><Icon name="menu"/></button></div><div className="workspace-tag"><span className="live-dot"/> Local facility</div>
      <nav aria-label="Dashboard sections">{sections.map(group=><div className="nav-group" key={group.label}><p>{group.label}</p>{group.items.filter(i=>!i.role||i.role===user.role).map(i=><button key={i.id} title={i.title} aria-label={i.title+(i.id==='notifications'&&unreadCount!==null?` (${unreadCount} unread)`:'')} aria-current={tab===i.id?'page':undefined} onClick={()=>navigate(i.id)} disabled={busy}><Icon name={i.id}/><span className="nav-label">{i.title}</span>{i.id==='notifications'&&!!unreadCount&&<span className="nav-count">{unreadCount>99?'99+':unreadCount}</span>}</button>)}</div>)}</nav>
      <div className="sidebar-bottom"><div className="side-profile"><span className="avatar">{user.full_name.trim().slice(0,1).toUpperCase()}</span><div className="profile-text"><strong>{user.full_name}</strong><small>{user.role}</small></div></div><button className="sign-out" onClick={logout} disabled={busy} title="Sign out" aria-label="Sign out"><Icon name="logout"/><span>Sign out</span></button></div></aside>
    <div className="workspace"><header className="topbar"><button className="mobile-menu icon-button" aria-label="Open navigation" aria-expanded={mobileOpen} onClick={()=>setMobileOpen(v=>!v)}><Icon name="menu"/></button><div className="breadcrumb">Workspace <Icon name="chevron" size={14}/><strong>{page.title}</strong></div><div className="top-actions"><span className="local-label"><span className="live-dot"/> Local workspace</span><button className="icon-button bell" onClick={()=>navigate('notifications')} aria-label={`Notifications${unreadCount!==null?`, ${unreadCount} unread`:''}`}><Icon name="notifications" size={22}/>{!!unreadCount&&<span>{unreadCount>99?'99+':unreadCount}</span>}</button><span className="avatar top-avatar" title={user.full_name}>{user.full_name.trim().slice(0,1).toUpperCase()}</span></div></header>
    <main id="main-content" className="workspace-main"><div className="page-heading"><div><p className="eyebrow">{roleText[user.role]}</p><h1>{tab==='dashboard'?`Welcome, ${user.full_name}`:page.title}</h1><p className="intro">{page.description}</p></div><span className="role-pill"><Icon name="staff" size={17}/>{user.role}</span></div>
      <div className={`page-content page-${tab}`}>
      {tab === 'notifications' && <NotificationPanel token={token} onSchedule={openSchedule} onInventory={() => setTab('inventory')} onCount={setUnreadCount} />}
      {tab === 'reports' && <ReportsPanel token={token} />}
      {tab === 'dashboard' && <DashboardPanel token={token} onSchedule={openSchedule} onInventory={() => setTab('inventory')} />}
      {tab === 'residents' && <ResidentPanel token={token} role={user.role} />}
      {tab === 'medications' && <MedicationPanel token={token} role={user.role} />}
      {tab === 'prescriptions' && <PrescriptionPanel token={token} role={user.role} />}
      {tab === 'inventory' && <InventoryPanel token={token} role={user.role} />}
      {tab === 'schedule' && <SchedulePanel key={`${scheduleTarget.day ?? "today"}-${scheduleTarget.residentId ?? "all"}`} token={token} role={user.role} initialDay={scheduleTarget.day} initialResidentId={scheduleTarget.residentId} />}
      {tab === 'ocr' && user.role === 'doctor' && <OcrPanel token={token} />}
      {user.role === 'admin' && tab === 'family' && <FamilyAccounts token={token}/>}
      {user.role === 'admin' && tab === 'staff' && <><section className="panel"><h2>Create staff account</h2><form onSubmit={createStaff}>
        <label>Full name<input name="full_name" required maxLength={120} /></label><label>Email<input name="email" type="email" required maxLength={254} /></label>
        <label>Role<select name="role"><option value="doctor">Doctor</option><option value="caregiver">Caregiver</option></select></label>
        <label>Initial password<input name="password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
        <button disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button></form></section>
      <section className="panel"><h2>Staff directory</h2><div className="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th></tr></thead><tbody>{staff.map(s => <tr key={s.id}><td>{s.full_name}</td><td>{s.email}</td><td>{s.role}</td><td>{s.is_active ? 'Active' : 'Inactive'}</td></tr>)}</tbody></table></div></section></>}
    </div>
    {error && <p className="message error" role="alert">{error}</p>}{notice && <p className="message" role="status">{notice}</p>}
    <footer><span>ElderMed · Resident care management</span><span>IST · Refreshing signs you out</span></footer>
  </main></div></div>;
}
