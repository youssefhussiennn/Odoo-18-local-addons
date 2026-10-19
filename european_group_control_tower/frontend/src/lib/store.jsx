import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { EMPTY_DATA } from './importer.js';

const Ctx = createContext(null);
export const useStore = () => useContext(Ctx);

// Odoo's RPCError keeps the server message in error.data.message; fall back to whatever we got.
const errorText = (e) => e?.data?.message || e?.message || (typeof e === 'string' ? e : 'Request failed');

// Server-backed store. Purchase orders, suppliers and payments are a read-only projection of Odoo (Purchase, Contacts,
// Accounting); shipments and documents are the data entered here. Every write goes through a controller route which
// returns the fresh dataset, so the UI always renders what is actually saved.
// Simple mutations return Promise<boolean> (false = failed, an error toast has been shown); the imports return the
// server summary ({ updated, skipped }) or null.
export function StoreProvider({ rpc, openRecord, children }) {
  const [data, setData] = useState(null);
  const [user, setUser] = useState({ name: '', isManager: false, access: {} });
  const [loadError, setLoadError] = useState('');
  const [toast, setToast] = useState(null);
  const [saving, setSaving] = useState(0);
  const alive = useRef(true);

  const notify = useCallback((msg, type = 'ok') => {
    const id = Date.now() + Math.random();
    setToast({ id, msg, type });
    setTimeout(() => setToast((t) => (t && t.id === id ? null : t)), 3500);
  }, []);

  const load = useCallback(async () => {
    setLoadError('');
    try {
      const r = await rpc('/egct/bootstrap', {});
      if (!alive.current) return;
      setData({ ...EMPTY_DATA, ...r.data });
      setUser({ access: {}, ...r.user });
    } catch (e) {
      if (alive.current) setLoadError(errorText(e));
    }
  }, [rpc]);

  useEffect(() => {
    alive.current = true;
    load();
    return () => { alive.current = false; };
  }, [load]);

  const api = useMemo(() => {
    // Runs one RPC, swaps in the returned dataset, reports failures as a toast.
    const call = async (route, params) => {
      setSaving((n) => n + 1);
      try {
        const r = await rpc(route, params);
        if (alive.current && r?.data) setData({ ...EMPTY_DATA, ...r.data });
        return r || {};
      } catch (e) {
        notify(errorText(e), 'err');
        return null;
      } finally {
        if (alive.current) setSaving((n) => n - 1);
      }
    };

    // Shipments (created by Odoo when a purchase order is confirmed) and documents.
    const upsert = async (coll, rec, label) => !!(await call('/egct/save', { coll, rec, label }));
    const remove = async (coll, id, label) => !!(await call('/egct/remove', { coll, id, label }));
    const importTracking = (rows, label) => call('/egct/import_tracking', { rows, label });
    const importAcid = (map) => call('/egct/import_acid', { items: [...map.entries()] });
    const resetTracking = async () => !!(await call('/egct/reset', {}));

    return { upsert, remove, importTracking, importAcid, resetTracking, notify, reload: load };
  }, [rpc, notify, load]);

  const value = useMemo(() => ({ data, user, toast, saving: saving > 0, openRecord, ...api }), [data, user, toast, saving, openRecord, api]);

  if (!data) {
    return (
      <div className="boot">
        {loadError ? (
          <div className="boot-card">
            <h3>Control Tower could not load</h3>
            <div className="err-box">{loadError}</div>
            <button className="btn primary block" onClick={load}>Try again</button>
          </div>
        ) : (
          <p className="muted">Loading Control Tower…</p>
        )}
      </div>
    );
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
