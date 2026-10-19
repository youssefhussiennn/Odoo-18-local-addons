import { useState } from 'react';
import { Modal } from './ui.jsx';
import { useStore } from '../lib/store.jsx';
import { IMPORT_FIELDS, TRACKING_FIELD_KEYS } from '../lib/constants.js';
import { autoMap, buildTrackingRows, acidMap } from '../lib/importer.js';
import { readWorkbookFile } from '../lib/exporter.js';

// Excel / CSV import with flexible column mapping. kind: 'tracking' (shipment tracking columns) | 'acid' (PO + ACID number).
// Rows are matched to EXISTING confirmed purchase orders by PO number; nothing is ever created in Purchase.
// Columns that describe the order itself (supplier, product, quantity, prices, paid ...) are ignored: Odoo owns them.
export default function ImportModal({ onClose, kind = 'tracking' }) {
  const { importTracking, importAcid, notify } = useStore();
  const [wb, setWb] = useState(null);
  const [sheet, setSheet] = useState('');
  const [mapping, setMapping] = useState({});
  const [error, setError] = useState('');
  const [fileName, setFileName] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  const fields = IMPORT_FIELDS.filter((f) => (kind === 'acid' ? ['poNumber', 'acid'] : TRACKING_FIELD_KEYS).includes(f.key));
  const rows = wb ? wb.sheets[sheet] || [] : [];
  const headersOf = (r) => [...new Set(r.slice(0, 50).flatMap((x) => Object.keys(x)))];
  const headers = headersOf(rows);

  const pick = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    try {
      const res = await readWorkbookFile(file);
      const first = res.sheetNames[0];
      setWb(res); setSheet(first); setFileName(file.name);
      setMapping(autoMap(headersOf(res.sheets[first] || [])));
    } catch (err) { setError(`Could not read the file: ${err.message}`); }
  };

  const changeSheet = (name) => {
    setSheet(name);
    setMapping(autoMap(headersOf(wb.sheets[name] || [])));
  };

  const run = async () => {
    if (!mapping.poNumber) { setError('Map the PO Number column first.'); return; }
    setError('');
    let res;
    if (kind === 'acid') {
      if (!mapping.acid) { setError('Map the ACID column first.'); return; }
      setBusy(true);
      res = await importAcid(acidMap(rows, mapping));
    } else {
      const list = buildTrackingRows(rows, mapping);
      if (!list.length) { setError('No rows with a PO number were found.'); return; }
      setBusy(true);
      res = await importTracking(list, `Tracking import ${fileName}`);
    }
    setBusy(false);
    if (!res) { setError('The import failed. See the message shown on screen and try again.'); return; }
    notify(`${res.updated} shipment${res.updated === 1 ? '' : 's'} updated`);
    setResult(res);
  };

  if (result) {
    return (
      <Modal wide title="Import finished" onClose={onClose} footer={<><div className="spacer" /><button className="btn primary" onClick={onClose}>Close</button></>}>
        <p><b>{result.updated}</b> shipment record{result.updated === 1 ? '' : 's'} updated from {fileName}.</p>
        {result.skipped.length ? (
          <>
            <p className="top-gap"><b>{result.skipped.length}</b> PO number{result.skipped.length === 1 ? '' : 's'} could not be used (nothing was created):</p>
            <div className="scroll map-table">
              <table className="grid compact">
                <thead><tr><th>PO</th><th>Reason</th></tr></thead>
                <tbody>{result.skipped.slice(0, 200).map((s) => <tr key={s.po}><td><b>{s.po}</b></td><td>{s.reason}</td></tr>)}</tbody>
              </table>
            </div>
            {result.skipped.length > 200 && <p className="muted small">Showing the first 200.</p>}
          </>
        ) : <p className="muted top-gap">Every PO number in the file was found in Odoo.</p>}
      </Modal>
    );
  }

  return (
    <Modal wide title={kind === 'acid' ? 'Import ACID list' : 'Import shipment tracking data'} onClose={onClose}
      footer={<>{error && <span className="err">{error}</span>}<div className="spacer" /><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!wb || busy} onClick={run}>{busy ? 'Importing…' : 'Import'}</button></>}>
      <p className="muted">{kind === 'acid'
        ? 'Choose a file with an order reference and an ACID number column. The ACID is set on the matching confirmed purchase orders.'
        : 'Choose an .xlsx / .xls / .csv file. Rows are matched to existing confirmed purchase orders by PO number and only their tracking data (booking, BL, vessel, dates, customs, ACID ...) is updated. Order, supplier, product and payment columns are ignored: they come from Odoo. Empty cells never erase existing data.'}</p>
      <input type="file" accept=".xlsx,.xls,.csv" onChange={pick} />
      {wb && (
        <>
          <div className="row gap wrap top-gap">
            {wb.sheetNames.length > 1 && <label className="field"><span>Sheet</span><select value={sheet} onChange={(e) => changeSheet(e.target.value)}>{wb.sheetNames.map((n) => <option key={n}>{n}</option>)}</select></label>}
            <span className="muted small">{rows.length} rows detected</span>
          </div>
          <div className="scroll map-table">
            <table className="grid compact">
              <thead><tr><th>Field</th><th>Excel column</th><th>Sample</th></tr></thead>
              <tbody>
                {fields.map((f) => (
                  <tr key={f.key}>
                    <td>{f.label}{f.required || (kind === 'acid' && f.key === 'acid') ? ' *' : ''}</td>
                    <td><select value={mapping[f.key] || ''} onChange={(e) => setMapping((m) => ({ ...m, [f.key]: e.target.value }))}><option value="">- not mapped -</option>{headers.map((h) => <option key={h} value={h}>{h}</option>)}</select></td>
                    <td className="ell muted">{mapping[f.key] ? String(rows.find((r) => r[mapping[f.key]] !== null && r[mapping[f.key]] !== undefined)?.[mapping[f.key]] ?? '') : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Modal>
  );
}
