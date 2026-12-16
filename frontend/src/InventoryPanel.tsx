import { formatQuantity, formatStockMessage } from './formatQuantity';
import { useEffect, useState, type FormEvent } from 'react';
import { request } from './api';
import { istToday } from './doseUnits';

type Product = { id: number; name: string; strength: string; form: string; stock_unit: string; is_active: boolean; available: string; expired: string; expiring_soon: string; status: string };
type Batch = { id: number; batch_number: string; expiry_date: string; quantity: string; status: string };
type Movement = { id: number; batch_number: string; actor_name: string; administration_id: number | null; kind: string; quantity_delta: string; balance_after: string; reason: string; created_at: string };
type Issue = { id: number; administration_id: number; reason: string; resolved_at: string | null; resolution_notes: string | null };
const fmt = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' });
const readable = (value: string) => value.replaceAll('_', ' ');
const size = 50;

export default function InventoryPanel({ token, role }: { token: string; role: string }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [q, setQ] = useState('');
  const [page, setPage] = useState(0);
  const [reload, setReload] = useState(0);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [movements, setMovements] = useState<Movement[]>([]);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [bp, setBp] = useState(0); const [tp, setTp] = useState(0); const [ip, setIp] = useState(0);
  const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false); const [loading, setLoading] = useState(false); const [detailsLoading, setDetailsLoading] = useState(false);
  const [adjust, setAdjust] = useState<number | null>(null);
  const [resolve, setResolve] = useState<number | null>(null);
  const product = products.find(p => p.id === selected);
  useEffect(() => {
    let live = true; setLoading(true); setError('');
    request<Product[]>(`/inventory/summary?q=${encodeURIComponent(q)}&offset=${page * size}&limit=${size}`, token)
      .then(rows => { if (live) setProducts(rows); }).catch(e => { if (live) setError(e.message); }).finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [token, q, page, reload]);
  useEffect(() => {
    if (selected === null) return;
    let live = true; setDetailsLoading(true); setError(''); setBatches([]); setMovements([]); setIssues([]);
    Promise.all([request<Batch[]>(`/inventory/batches?medication_id=${selected}&offset=${bp * size}&limit=${size}`, token),
      request<Movement[]>(`/inventory/transactions?medication_id=${selected}&offset=${tp * size}&limit=${size}`, token),
      request<Issue[]>(`/inventory/exceptions?medication_id=${selected}&open_only=false&offset=${ip * size}&limit=${size}`, token)])
      .then(([b,t,i]) => { if (live) { setBatches(b); setMovements(t); setIssues(i); } })
      .catch(e => { if (live) setError(e.message); }).finally(() => { if (live) setDetailsLoading(false); });
    return () => { live = false; };
  }, [token, selected, bp, tp, ip, reload]);
  function pick(id: number | null) { setSelected(id); setDetailsLoading(false); setBp(0); setTp(0); setIp(0); setAdjust(null); setResolve(null); setNotice(''); }
  async function save(e: FormEvent<HTMLFormElement>, path: string, extra: object = {}) {
    e.preventDefault(); const form = e.currentTarget; setBusy(true); setError(''); setNotice('');
    try { await request(path, token, { ...Object.fromEntries(new FormData(form)), ...extra }); form.reset(); setAdjust(null); setResolve(null); setNotice('Inventory record saved.'); setReload(n => n + 1); }
    catch (err) { setError(err instanceof Error ? err.message : 'Inventory update failed'); }
    finally { setBusy(false); }
  }
  function pages(value: number, setter: (n: number) => void, count: number) { return <div className="row pagination"><button disabled={!value || busy || detailsLoading || loading} onClick={() => setter(value - 1)}>Previous</button><span>Page {value + 1}</span><button disabled={count < size || busy || detailsLoading || loading} onClick={() => setter(value + 1)}>Next</button></div>; }
  return <><section className="panel"><div className="row"><h2>Medication inventory</h2><button disabled={busy || loading || detailsLoading} onClick={() => setReload(n => n + 1)}>Refresh</button></div>
    <p>Available stock excludes batches expiring today or earlier. Alert thresholds: low stock at 10 units or fewer; expiry within 30 days. Quantities use the product's catalogue stock unit.</p>
    <label>Search medication<input value={q} maxLength={150} disabled={busy} onChange={e => {setQ(e.target.value); setPage(0); pick(null);}} /></label>
    {loading ? <p>Loading stock…</p> : <div className="table-wrap"><table><thead><tr><th>Product</th><th>Available</th><th>Expiring / expired</th><th>Status</th><th>Details</th></tr></thead><tbody>{products.map(p => <tr key={p.id}><td>{p.name} · {p.strength}<br/>{p.form}</td><td>{formatQuantity(p.available)} {p.stock_unit}</td><td>{formatQuantity(p.expiring_soon)} / {formatQuantity(p.expired)}</td><td><span className={`status-pill ${p.status}`}>{readable(p.status)}</span>{!p.is_active && <><br/>Inactive</>}</td><td><button className="small-button" disabled={busy} onClick={() => pick(p.id)}>View</button></td></tr>)}</tbody></table>{!products.length && <p>No products found.</p>}</div>}
    {pages(page, n => {setPage(n); pick(null);}, products.length)}
    {error && <p role="alert" className="message error">{error}</p>}{notice && <p role="status" className="message">{notice}</p>}
  </section>{product && <section className="panel"><div className="row"><h2>{product.name} · {product.strength}</h2><button disabled={busy} onClick={() => pick(null)}>Close</button></div>
    {role === 'admin' && product.is_active && <form onSubmit={e => save(e, '/inventory/batches', { medication_id: product.id })}><h3>Receive new batch</h3><label>Batch number<input name="batch_number" required maxLength={60}/></label><label>Expiry date<input name="expiry_date" type="date" min={istToday()} required/></label><label>Quantity ({product.stock_unit})<input name="quantity" type="number" min="0.001" step="0.001" required/></label><label>Receipt reason<input name="reason" required maxLength={1000}/></label><button disabled={busy}>Receive stock</button></form>}
    {detailsLoading ? <p>Loading details…</p> : <><h3>Batches</h3><div className="table-wrap"><table><thead><tr><th>Batch</th><th>Expiry</th><th>Quantity</th><th>Status</th>{role === 'admin' && <th>Action</th>}</tr></thead><tbody>{batches.map(b => <tr key={b.id}><td>{b.batch_number}</td><td>{b.expiry_date}</td><td>{formatQuantity(b.quantity)}</td><td><span className={`status-pill ${b.status}`}>{readable(b.status)}</span></td>{role === 'admin' && <td><button className="small-button" disabled={busy} onClick={() => setAdjust(b.id)}>Adjust</button></td>}</tr>)}</tbody></table></div>{!batches.length && <p>No batches yet.</p>}{pages(bp,setBp,batches.length)}
    {adjust !== null && role === 'admin' && <form onSubmit={e => save(e, `/inventory/batches/${adjust}/adjust`)}><h3>Adjust batch #{adjust}</h3><p>Use a positive quantity to add stock or a negative quantity to remove it. Enter the reason for the verified physical count adjustment.</p><label>Quantity change<input name="quantity_delta" type="number" step="0.001" required/></label><label>Reason<input name="reason" required maxLength={1000}/></label><div className="row"><button disabled={busy}>Save adjustment</button><button type="button" disabled={busy} onClick={() => setAdjust(null)}>Cancel</button></div></form>}
    <h3>Stock transaction history</h3><div className="table-wrap"><table><thead><tr><th>Batch / event</th><th>Change / balance</th><th>Recorded by</th></tr></thead><tbody>{movements.map(m => <tr key={m.id}><td>{m.batch_number}<br/>{m.kind}{m.administration_id && <><br/>Administration #{m.administration_id}</>}<br/>{m.reason}</td><td>{formatQuantity(m.quantity_delta)}<br/>Balance: {formatQuantity(m.balance_after)}</td><td>{m.actor_name}<br/>{fmt.format(new Date(m.created_at))}</td></tr>)}</tbody></table></div>{!movements.length && <p>No transactions yet.</p>}{pages(tp,setTp,movements.length)}
    <h3>Inventory discrepancies</h3>{!issues.length && <p>No discrepancies recorded.</p>}{issues.map(i => <div className="allergy-note" key={i.id} style={{marginBottom: 12}}><strong>Administration #{i.administration_id} · {i.resolved_at ? 'Reconciled' : 'Review required'}</strong><p>{formatStockMessage(i.reason)}</p>{i.resolved_at ? <p>{i.resolution_notes}</p> : role === 'admin' && <button disabled={busy} onClick={() => setResolve(i.id)}>Reconcile</button>}</div>)}{pages(ip,setIp,issues.length)}
    {resolve !== null && role === 'admin' && <form onSubmit={e => save(e, `/inventory/exceptions/${resolve}/resolve`)}><h3>Reconcile discrepancy #{resolve}</h3><p>Verify physical counts and record any necessary stock adjustment first. This action only closes the discrepancy, not the stock balance.</p><label>Resolution notes<textarea name="notes" required maxLength={2000}/></label><div className="row"><button disabled={busy}>Mark reconciled</button><button type="button" disabled={busy} onClick={() => setResolve(null)}>Cancel</button></div></form>}</>}
    {error && <p role="alert" className="message error">{error}</p>}{notice && <p role="status" className="message">{notice}</p>}
  </section>}</>;
}
