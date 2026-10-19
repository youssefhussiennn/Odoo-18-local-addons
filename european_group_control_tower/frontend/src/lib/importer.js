// Pure data logic (no browser APIs): flexible column mapping and row -> tracking record conversion.
// Matching to purchase orders and merging happens on the Odoo server (models/egct_api.py).
import { IMPORT_FIELDS, STAGES } from './constants.js';
import { str, toISODate, normHeader } from './format.js';

export const EMPTY_DATA = { suppliers: [], pos: [], shipments: [], payments: [], documents: [], activity: [] };

// Suggest a header for every known field using exact label / synonym matching.
export function autoMap(headers) {
  const mapping = {};
  const used = new Set();
  for (const f of IMPORT_FIELDS) {
    const cands = [normHeader(f.label), ...f.syn];
    const h = headers.find((x) => !used.has(x) && cands.includes(normHeader(x)));
    if (h) { mapping[f.key] = h; used.add(h); }
  }
  return mapping;
}

export function statusToStage(text) {
  const t = str(text).toLowerCase();
  if (!t) return 'Booked';
  if (/inventor|warehouse|received|delivered|stock/.test(t)) return 'In Inventory';
  if (/cleared|released/.test(t)) return 'Customs Cleared';
  if (/arrived|port|discharg|customs/.test(t)) return 'Arrived Port';
  if (/sea|transit|sail|shipped|on board|departed|vessel/.test(t)) return 'At Sea';
  if (/book/.test(t)) return 'Booked';
  if (/issued|draft|open|new/.test(t)) return 'PO Issued';
  return 'Booked';
}

const first = (rows, get) => { for (const r of rows) { const v = get(r); if (v !== '' && v !== null && v !== undefined) return v; } return ''; };

export function acidMap(rows, mapping) {
  const out = new Map();
  for (const r of rows) {
    const po = str(r[mapping.poNumber]).toUpperCase();
    const acid = str(r[mapping.acid]);
    if (po && acid) out.set(po, acid);
  }
  return out;
}

// Excel rows -> one tracking record per PO number (rows sharing a PO number are the product lines of one order, the
// first non-empty value of each column wins). Empty values are dropped by the server, so they never erase data.
export function buildTrackingRows(rows, mapping, acid = new Map()) {
  const get = (r, k) => (mapping[k] ? r[mapping[k]] : undefined);
  const groups = new Map();
  for (const r of rows) {
    const po = str(get(r, 'poNumber')).toUpperCase();
    if (!po) continue;
    if (!groups.has(po)) groups.set(po, []);
    groups.get(po).push(r);
  }
  const out = [];
  for (const [poNumber, rs] of groups) {
    const f = (k) => first(rs, (r) => get(r, k));
    const statuses = rs.map((r) => str(get(r, 'status'))).filter(Boolean);
    const stageIdx = statuses.length ? Math.max(...statuses.map((t) => STAGES.indexOf(statusToStage(t)))) : -1;
    const customsText = str(f('customs'));
    let customs = '';
    if (customsText) customs = /held/i.test(customsText) ? 'Held' : /clear|releas/i.test(customsText) ? 'Cleared' : /progress/i.test(customsText) ? 'In Progress' : '';
    else if (stageIdx >= 4) customs = 'Cleared';
    else if (stageIdx === 3) customs = 'In Progress';
    out.push({
      poNumber, stage: stageIdx >= 0 ? STAGES[stageIdx] : '', bl: str(f('bl')), booking: str(f('booking')), container: str(f('container')),
      trackingNumber: str(f('tracking')), trackingUrl: str(f('trackingUrl')), carrier: str(f('carrier')), vessel: str(f('vessel')), voyage: str(f('voyage')),
      etd: toISODate(f('etd')), eta: toISODate(f('eta')), actualArrival: toISODate(f('actualArrival')), location: str(f('location')),
      destination: str(f('destination')), registration: str(f('registration')), customs, acid: str(f('acid')) || acid.get(poNumber) || '',
      notes: [...new Set(rs.map((r) => str(get(r, 'notes'))).filter(Boolean))].join(' · '),
    });
  }
  return out;
}
