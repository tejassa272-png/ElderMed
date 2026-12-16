import { doseUnits, istToday } from './doseUnits';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request } from './api';

type Candidate = { medication_id: number; name: string; strength: string; form: string; name_similarity: number };
type Document = { draft_fields: Record<string, string>; identity_warnings: string[]; id: number; resident_id: number; status: string; candidates: { line_index: number; options: Candidate[] }[] };
type Resident = { id: number; full_name: string; resident_code: string; date_of_birth: string; is_active: boolean; allergies: { id: number; substance: string; reaction: string | null }[] };
type Medicine = { id: number; name: string; strength: string; form: string; stock_unit: string; is_active: boolean };
type Order = { key: number; medication_id: string; dose_amount: string; dose_unit: string; route: string; start_date: string; end_date: string; times: string; instructions: string };
const today = istToday;
const blank = (key: number): Order => ({ key, medication_id: '', dose_amount: '', dose_unit: '', route: '', start_date: "", end_date: '', times: '', instructions: '' });

function OrderFields({ order, change, remove, suggestions, token }: { order: Order; change: (o: Order) => void; remove?: () => void; suggestions: Candidate[]; token: string }) {
  const [query, setQuery] = useState('');
  const [medicines, setMedicines] = useState<Medicine[]>([]);
  const [selected, setSelected] = useState<Medicine | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    setMedicines([]); setError('');
    request<Medicine[]>(`/medications?active=true&limit=100&q=${encodeURIComponent(query)}`, token)
      .then(items => { if (live) setMedicines(items); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [query, token]);
  useEffect(() => {
    let live = true; setSelected(null);
    if (order.medication_id) request<Medicine>(`/medications/${order.medication_id}`, token)
      .then(item => { if (live) setSelected(item); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [order.medication_id, token]);
  const field = (name: keyof Omit<Order, 'key'>, value: string) => change({ ...order, [name]: value });
  const candidateIds = new Set(suggestions.map(s => s.medication_id));
  const extra = selected && !candidateIds.has(selected.id) && !medicines.some(m => m.id === selected.id) ? selected : null;
  return <fieldset style={{ display: 'grid', gap: 14, border: '1px solid #dbe4ef', borderRadius: 8, padding: 16, minWidth: 0 }}>
    <legend>Medication order</legend>
    {error && <p role="alert" className="message error">{error}</p>}
    <label>Search active catalogue<input value={query} onChange={e => setQuery(e.target.value)} maxLength={150}/></label>
    <label>Verified medication<select required value={order.medication_id} onChange={e => field('medication_id', e.target.value)}>
      <option value="">Choose product — verify strength and form</option>
      {!!suggestions.length && <optgroup label="OCR suggestions (unverified)">{suggestions.map(m => <option key={m.medication_id} value={m.medication_id}>{m.name} — {m.strength} — {m.form} (#{m.medication_id})</option>)}</optgroup>}
      <optgroup label="Active catalogue search results">{medicines.filter(m => !candidateIds.has(m.id)).map(m => <option key={m.id} value={m.id}>{m.name} — {m.strength} — {m.form} (#{m.id})</option>)}{extra && <option value={extra.id}>{extra.name} — {extra.strength} — {extra.form} (#{extra.id})</option>}</optgroup>
    </select></label>
    {selected && <p>{selected.is_active ? `Stock unit: ${selected.stock_unit}. No automatic dosage conversion.` : 'This product is inactive. Choose an active product.'}</p>}
    <label>Prescribed dose amount<input required type="number" min="0.001" max="9999999.999" step="0.001" value={order.dose_amount} onChange={e => field('dose_amount', e.target.value)}/></label>
    <label>Dose unit<select required value={order.dose_unit} onChange={e => field('dose_unit', e.target.value)}><option value="">Choose prescribed unit</option>{doseUnits.map(u => <option key={u} value={u}>{u}</option>)}</select></label>
    <label>Route<input required maxLength={40} value={order.route} onChange={e => field('route', e.target.value)}/></label>
    <label>Start date (IST)<input required type="date" min={today()} value={order.start_date} onChange={e => field('start_date', e.target.value)}/></label>
    <label>End date (optional, inclusive)<input type="date" min={order.start_date} value={order.end_date} onChange={e => field('end_date', e.target.value)}/></label>
    <label>Daily timings (HH:MM, comma-separated, IST)<input required maxLength={168} value={order.times} onChange={e => field('times', e.target.value)} placeholder="Enter verified times"/></label>
    <label>Instructions<textarea maxLength={2000} value={order.instructions} onChange={e => field('instructions', e.target.value)}/></label>
    {remove && <button type="button" className="small-button" onClick={remove}>Remove order</button>}
  </fieldset>;
}

export default function PrescriptionReview({ document, token, onReviewed }: { document: Document; token: string; onReviewed: () => void }) {
  const [resident, setResident] = useState<Resident | null>(null);
  const [orders, setOrders] = useState<Order[]>([blank(1)]);
  const [nextKey, setNextKey] = useState(2);
  const [confirmed, setConfirmed] = useState(false);
  const [reviewed, setReviewed] = useState(false);
  const [notes, setNotes] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let live = true;
    setResident(null); setConfirmed(false); setReviewed(false);
    request<Resident>(`/residents/${document.resident_id}`, token)
      .then(item => { if (live) setResident(item); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [document.resident_id, token, reload]);
  const suggestions = Array.from(new Map(document.candidates.flatMap(c => c.options).map(c => [c.medication_id, c])).values());
  async function approve(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!resident?.is_active || !confirmed || !reviewed || busy || document.identity_warnings.length) return;
    setBusy(true); setError('');
    try {
      await request(`/prescription-documents/${document.id}/approve`, token, {
        resident_confirmed: true, image_reviewed: true, allergy_ids: resident.allergies.map(a => a.id), notes,
        orders: orders.map(o => ({ medication_id: Number(o.medication_id), dose_amount: o.dose_amount, dose_unit: o.dose_unit, route: o.route, start_date: o.start_date, end_date: o.end_date || null, times: o.times.split(',').map(t => t.trim()), instructions: o.instructions || null, allergies_reviewed: true })),
      });
      onReviewed();
    } catch (e) { setError(e instanceof Error ? e.message : 'Approval failed'); setReviewed(false); }
    finally { setBusy(false); }
  }
  async function reject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError('');
    try { await request(`/prescription-documents/${document.id}/reject`, token, { reason }); onReviewed(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Rejection failed'); }
    finally { setBusy(false); }
  }
  return <div style={{ borderTop: '1px solid #dbe4ef', marginTop: 20, paddingTop: 20 }}>
    <h3>Doctor verification</h3>
    <p className="allergy-note">Check the resident identity against the actual image. OCR matches are suggestions only. Enter every order from the original document; if details are missing or unreadable, reject or obtain clarification. Do not invent missing values.</p>
    {!!document.identity_warnings.length && <div className="message error" role="alert"><strong>Resident identity conflict — approval blocked</strong><ul>{document.identity_warnings.map(w => <li key={w}>{w}</li>)}</ul><p>Check the original. Reject and upload for the correct resident, or use verified manual prescribing if the OCR is wrong.</p></div>}
    {error && <p className="message error" role="alert">{error}</p>}
    {document.status === 'unverified' && <form onSubmit={approve}><fieldset disabled={busy} style={{ display: 'grid', gap: 18, padding: 0, border: 0, minWidth: 0 }}>
      {resident ? <div className="allergy-note"><strong>{resident.full_name} — {resident.resident_code}</strong><p>Date of birth: {resident.date_of_birth} · {resident.is_active ? 'Active' : 'Inactive'}</p><strong>Recorded allergies</strong>{resident.allergies.length ? <ul>{resident.allergies.map(a => <li key={a.id}>{a.substance}{a.reaction ? ` — ${a.reaction}` : ''}</li>)}</ul> : <p>No allergies recorded. This does not establish absence of allergies.</p>}</div> : <p>Loading resident details…</p>}
      <button type="button" className="small-button" onClick={() => setReload(n => n + 1)}>Refresh resident and allergies</button>
      <label style={{ display: 'flex', alignItems: 'start' }}><input style={{ width: 'auto' }} type="checkbox" required checked={confirmed} onChange={e => setConfirmed(e.target.checked)}/> I confirmed the resident identity against the original document.</label>
      {Object.keys(document.draft_fields).length > 0 && <div className="allergy-note"><strong>Unverified OCR field suggestions</strong><ul>{Object.entries(document.draft_fields).map(([key,value]) => <li key={key}>{key.replace(/_/g, ' ')}: {value}</li>)}</ul><p>Apply only after checking the original image. Missing fields are not inferred; the medication product must still be selected manually.</p><button type="button" className="small-button" disabled={orders.length !== 1 || !!document.identity_warnings.length} onClick={() => {setOrders(items => items.map(o => ({...o, ...document.draft_fields}))); setReviewed(false);}}>Apply unverified suggestions to order</button></div>}
      {orders.map(o => <OrderFields key={o.key} order={o} token={token} suggestions={suggestions} change={value => { setOrders(items => items.map(i => i.key === value.key ? value : i)); setReviewed(false); }} remove={orders.length > 1 ? () => { setOrders(items => items.filter(i => i.key !== o.key)); setReviewed(false); } : undefined}/>)}
      <button type="button" disabled={orders.length >= 20} onClick={() => { setOrders(items => [...items, blank(nextKey)]); setNextKey(n => n + 1); setReviewed(false); }}>+ Add another medication</button>
      <label>Review notes (optional)<textarea maxLength={2000} value={notes} onChange={e => setNotes(e.target.value)}/></label>
      <label style={{ display: 'flex', alignItems: 'start' }}><input style={{ width: 'auto' }} type="checkbox" required checked={reviewed} onChange={e => setReviewed(e.target.checked)}/> I reviewed the original image, allergies, all products, strengths, doses, routes and schedules and confirm this is the complete authorized order set.</label>
      <button disabled={!confirmed || !reviewed || !resident?.is_active || busy || !!document.identity_warnings.length}>{busy ? 'Saving…' : 'Approve and create prescriptions'}</button>
    </fieldset></form>}
    {document.status === 'no_text' && <p>No readable text. Upload a clearer image or use the manual prescribing workflow instead.</p>}
    <form onSubmit={reject}><label>Rejection reason<textarea placeholder="Explain why this document cannot be approved" required maxLength={2000} value={reason} onChange={e => setReason(e.target.value)} disabled={busy}/></label><button disabled={busy || !reason.trim()} style={{ background: '#a13929' }}>Reject document</button></form>
  </div>;
}
