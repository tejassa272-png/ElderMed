import { formatStockMessage } from './formatQuantity';
import { useEffect, useState, useCallback } from 'react';
import { request } from './api';

type Alert = { id: number; kind: string; title: string; message: string; target: 'schedule' | 'inventory'; schedule_day: string | null; resident_id: number | null; created_at: string; read_at: string | null };
export type AlertPage = { unread_count: number; total: number; items: Alert[] };
const PAGE = 20;
const urgent = new Set(['overdue', 'expired', 'out_of_stock', 'inventory_discrepancy', 'order_review', 'missed']);

export default function NotificationPanel({ token, onSchedule, onInventory, onCount }: {
  token: string; onSchedule: (day: string, residentId?: number) => void; onInventory: () => void; onCount: (n: number) => void;
}) {
  const [data, setData] = useState<AlertPage | null>(null);
  const [unread, setUnread] = useState(false);
  const [page, setPage] = useState(0);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<number | null>(null);
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision(n => n + 1), []);
  useEffect(() => {
    let active = true;
    let pending = false;
    async function load() {
      if (pending) return;
      pending = true;
      try {
        const result = await request<AlertPage>(`/notifications?unread_only=${unread}&offset=${page * PAGE}&limit=${PAGE}`, token);
        if (!active) return;
        if (page > 0 && result.items.length === 0) { setPage(Math.max(0, Math.ceil(result.total / PAGE) - 1)); return; }
        setData(result); onCount(result.unread_count); setError('');
      } catch (e) { if (active) setError(e instanceof Error ? e.message : 'Unable to load alerts'); }
      finally { pending = false; }
    }
    void load();
    const timer = window.setInterval(load, 30000);
    return () => { active = false; window.clearInterval(timer); };
  }, [token, unread, page, revision, onCount]);
  async function mark(id: number) {
    setBusy(id); setError('');
    try { await request(`/notifications/${id}/read`, token, {}); refresh(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to mark read'); }
    finally { setBusy(null); }
  }
  return <section className="panel">
    <div className="row"><h2>Notifications</h2><button onClick={refresh}>Refresh</button></div>
    <p>Active facility alerts. Updates every 30 seconds while open. Reading an alert does not resolve its underlying issue or authorize medication administration.</p>
    <div className="row"><label className="alert-filter"><input type="checkbox" checked={unread} onChange={e => { setUnread(e.target.checked); setPage(0); }} /> Unread only</label><span>{data?.unread_count ?? '—'} unread</span></div>
    {error && <p className="message error" role="alert">{error}</p>}
    {!data && !error && <p>Loading notifications…</p>}
    {data?.items.length === 0 && <p>No {unread ? 'unread ' : ''}active notifications.</p>}
    {data?.items.map(item => <article key={item.id} className={`alert-item ${urgent.has(item.kind) ? 'alert-attention' : ''}`}>
      <div className="row"><strong>{item.title}</strong><span className="badge">{item.read_at ? 'Read' : 'New'}</span></div>
      <p>{['low_stock','out_of_stock','inventory_discrepancy'].includes(item.kind) ? formatStockMessage(item.message) : item.message}</p><small>Detected {new Date(item.created_at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata'})} IST</small>
      <div className="alert-actions">
        {item.target === 'schedule' && item.schedule_day && <button onClick={() => onSchedule(item.schedule_day!, item.resident_id ?? undefined)}>View schedule</button>}
        {item.target === 'inventory' && <button onClick={onInventory}>View inventory</button>}
        {!item.read_at && <button disabled={busy !== null} onClick={() => void mark(item.id)}>{busy === item.id ? 'Saving…' : 'Mark as read'}</button>}
      </div>
    </article>)}
    <div className="row"><button disabled={page === 0} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={!data || (page + 1) * PAGE >= data.total} onClick={() => setPage(p => p + 1)}>Next</button></div>
  </section>;
}
