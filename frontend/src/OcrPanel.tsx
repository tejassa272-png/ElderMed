import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { request, responseError } from './api';
import PrescriptionReview from './PrescriptionReview';

type Resident = { id: number; full_name: string; resident_code: string; is_active: boolean };
type Summary = { id: number; resident_id: number; resident_name: string; uploaded_by: number; created_at: string; status: string };
type Candidate = { medication_id: number; name: string; strength: string; form: string; name_similarity: number };
type Detail = Summary & { draft_fields: Record<string, string>; identity_warnings: string[]; raw_text: string; lines: { text: string; confidence: number }[]; candidates: { line_index: number; options: Candidate[] }[]; engine_name: string; review: { decision: string; reviewed_by: number; reviewed_at: string; notes: string; prescription_ids: number[] } | null };
const pageSize = 20;

export default function OcrPanel({ token }: { token: string }) {
  const [query, setQuery] = useState('');
  const [residents, setResidents] = useState<Resident[]>([]);
  const [residentId, setResidentId] = useState('');
  const [rows, setRows] = useState<Summary[]>([]);
  const [page, setPage] = useState(0);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [image, setImage] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    request<Resident[]>(`/residents?${new URLSearchParams({ q: query, limit: '100' })}`, token)
      .then(data => { if (active) setResidents(data.filter(r => r.is_active)); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [query, token]);

  useEffect(() => {
    let active = true;
    request<Summary[]>(`/prescription-documents?limit=${pageSize + 1}&offset=${page * pageSize}`, token)
      .then(data => { if (active) setRows(data); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [token, revision, page]);

  useEffect(() => {
    let active = true;
    let url = '';
    const controller = new AbortController();
    setDetail(null); setImage('');
    if (selected === null) return;
    Promise.all([
      request<Detail>(`/prescription-documents/${selected}`, token),
      fetch(`/api/prescription-documents/${selected}/image`, { headers: { Authorization: `Bearer ${token}` }, signal: controller.signal, cache: 'no-store' })
        .then(async response => { if (!response.ok) throw new Error(await responseError(response)); return response.blob(); }),
    ]).then(([data, blob]) => {
      if (!active) return;
      url = URL.createObjectURL(blob); setImage(url); setDetail(data);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [selected, token, revision]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const file = data.get('file');
    setError('');
    if (!residentId || !residents.some(r => String(r.id) === residentId)) { setError('Choose an active resident.'); return; }
    if (!(file instanceof File) || !file.size || file.size > 8 * 1024 * 1024) { setError('Choose a JPEG or PNG up to 8 MiB.'); return; }
    setBusy(true);
    try {
      const response = await fetch('/api/prescription-documents', { method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: data });
      if (!response.ok) throw new Error(await responseError(response));
      const result: Detail = await response.json();
      setPage(0); setRevision(n => n + 1); setSelected(result.id); form.reset(); setResidentId(''); setQuery('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed'); }
    finally { setBusy(false); }
  }

  return <>
    <section className="panel"><h2>Prescription image recognition</h2>
      <p className="allergy-note">OCR text and matches are unverified, not medication orders. Uploading alone does not create orders or schedules.</p>
      <form onSubmit={upload}>
        <label>Search residents<input value={query} onChange={e => { setQuery(e.target.value); setResidentId(''); }} disabled={busy} /></label>
        <label>Resident<select name="resident_id" required value={residentId} onChange={e => setResidentId(e.target.value)} disabled={busy}><option value="">Choose resident</option>{residents.map(r => <option key={r.id} value={r.id}>{r.resident_code} — {r.full_name}</option>)}</select></label>
        <label>Prescription photo<input type="file" name="file" accept="image/png,image/jpeg" required disabled={busy} /></label>
        <p>Printed English text, JPEG or PNG, maximum 8 MiB. Use fictional prescriptions only.</p>
        <button disabled={busy}>{busy ? 'Recognizing text…' : 'Upload and recognize'}</button>
      </form>
    </section>
    {error && <p className="message error" role="alert">{error}</p>}
    {detail && <section className="panel"><h2>Recognition result #{detail.id}</h2><p>{detail.resident_name} · {detail.status === 'no_text' ? 'No text detected' : detail.status} · {detail.engine_name}</p>
      <div className="ocr-review-grid"><div className="ocr-image-column"><h3>Original document</h3>{image && <img src={image} alt="Uploaded prescription for review" style={{ maxWidth: '100%', height: 'auto', border: '1px solid #dbe4ef' }} />}
      <details><summary>Recognized text</summary><pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{detail.raw_text || 'No readable text. Try a clearer photograph.'}</pre></details></div><div className="ocr-order-column"><details open><summary>Catalogue suggestions</summary><p>Scores reflect OCR word confidence or name similarity only, not clinical accuracy. Strength and dose must be checked against the image.</p>
      {detail.candidates.length === 0 && <p>No catalogue matches. Search manually during verification.</p>}
      {detail.lines.map((line,index)=>{const options=detail.candidates.find(c=>c.line_index===index)?.options;return options?.length ? <div className="ocr-candidate" key={index}><strong>{line.text}</strong><p>OCR confidence: {line.confidence}%</p>{options.map(option=><p key={option.medication_id}>{option.name} — {option.strength} — {option.form} ({option.name_similarity}% name similarity)</p>)}</div>:null;})}</details>
      <details><summary>All recognized lines and confidence</summary>{detail.lines.map((line,index)=><div className="ocr-candidate" key={index}><strong>{line.text}</strong><p>OCR confidence: {line.confidence}%</p></div>)}</details>
      {detail.review ? <div className="allergy-note"><h3>Document {detail.review.decision}</h3><p>Reviewed by staff #{detail.review.reviewed_by} · {new Date(detail.review.reviewed_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST</p>{detail.review.notes && <p>Notes: {detail.review.notes}</p>}{detail.review.prescription_ids.length > 0 && <p>Created prescription IDs: {detail.review.prescription_ids.join(', ')}. View orders in the Prescriptions tab.</p>}</div> : <PrescriptionReview key={`${detail.id}-${revision}`} document={detail} token={token} onReviewed={() => setRevision(n => n + 1)}/>}
      </div></div><button className="secondary" onClick={() => setSelected(null)}>Close result</button>
    </section>}
    <section className="panel"><h2>Uploaded prescription history</h2>{!rows.length ? <p>No documents on this page.</p> : <div className="table-wrap"><table><thead><tr><th>ID</th><th>Resident</th><th>Status</th><th>Details</th></tr></thead><tbody>{rows.slice(0, pageSize).map(row => <tr key={row.id}><td>{row.id}</td><td>{row.resident_name}</td><td><span className={`status-pill ${row.status}`}>{row.status.replaceAll('_',' ')}</span></td><td><button className="small-button" onClick={() => setSelected(row.id)}>View</button></td></tr>)}</tbody></table></div>}
      <div className="row pagination"><button disabled={page === 0} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={rows.length <= pageSize} onClick={() => setPage(p => p + 1)}>Next</button></div>
    </section>
  </>;
}
