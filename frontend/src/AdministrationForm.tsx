import { formatQuantity } from './formatQuantity';
import { useState, type FormEvent } from 'react';
import { request } from './api';
import { istToday } from './doseUnits';

export type Administration = { id: number; scheduled_dose_id: number; recorded_by: number; caregiver_name: string; outcome: string; administered_at: string | null; recorded_at: string; notes: string | null; inventory: { status: string; reason: string | null } };
type Dose = { id: number; resident_name: string; resident_code: string; room_number: string; medication_name: string; strength: string; dose_amount: string; dose_unit: string; route: string; scheduled_at: string; status: string; instructions: string | null };
const format = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' });
const dayFormat = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' });

export default function AdministrationForm({ token, dose, onCancel, onSaved }: { token: string; dose: Dose; onCancel: () => void; onSaved: () => void }) {
  const [outcome, setOutcome] = useState('');
  const [notes, setNotes] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const currentDay = dayFormat.format(new Date(dose.scheduled_at)) === istToday();
  const needsNotes = outcome !== 'administered' || dose.status === 'overdue';
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      await request<Administration>(`/schedules/${dose.id}/administration`, token, { outcome, notes: notes.trim() || null, confirmed });
      onSaved();
    } catch (e) { setError(e instanceof Error ? e.message : 'Unable to record outcome.'); }
    finally { setBusy(false); }
  }
  return <div className="allergy-note" style={{ margin: '20px 0' }}>
    <h3>Record medication outcome</h3>
    <strong>{dose.resident_name} · {dose.resident_code} · Room {dose.room_number}</strong>
    <p>{dose.medication_name} · {dose.strength}<br/>{formatQuantity(dose.dose_amount)} {dose.dose_unit} · {dose.route}<br/>Scheduled: {format.format(new Date(dose.scheduled_at))} IST{dose.instructions && <><br/>{dose.instructions}</>}</p>
    <p>Record the actual outcome. It does not authorize medication administration or advise giving an overdue dose. Saved outcomes cannot be edited. Recorded administration deducts matching unexpired stock; discrepancies are flagged for administrator review. Do not interpret the stock ledger as permission to administer medication.</p>
    <form onSubmit={save}>
      <label>Outcome<select required value={outcome} disabled={busy} onChange={e => { setOutcome(e.target.value); setConfirmed(false); }}>
        <option value="">Choose outcome</option>
        {currentDay && <option value="administered">Administered now (actual event)</option>}
        <option value="refused">Refused</option><option value="withheld">Withheld</option>
        {dose.status === 'overdue' && <option value="missed">Missed</option>}
      </select></label>
      <label>{needsNotes ? 'Reason / notes (required)' : 'Notes (optional)'}<textarea value={notes} onChange={e => setNotes(e.target.value)} required={!!outcome && needsNotes} maxLength={2000} disabled={busy} rows={3}/></label>
      <label style={{ display: 'flex', alignItems: 'start', gap: 8 }}><input type="checkbox" style={{ width: 'auto' }} checked={confirmed} onChange={e => setConfirmed(e.target.checked)} disabled={busy} required/>I verified the resident and medication order and confirm this is the actual outcome, not a planned action.</label>
      {error && <p className="message error" role="alert">{error}</p>}
      <div className="row"><button disabled={busy || !outcome || !confirmed || (needsNotes && !notes.trim())}>{busy ? 'Saving…' : 'Save outcome'}</button><button type="button" disabled={busy} onClick={onCancel}>Cancel</button></div>
    </form>
  </div>;
}
