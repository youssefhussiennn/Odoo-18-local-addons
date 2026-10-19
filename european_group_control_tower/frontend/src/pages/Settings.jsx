import { useState } from 'react';
import { useStore } from '../lib/store.jsx';
import { useNav } from '../lib/nav.jsx';
import { exportAll, exportWorkbook, flatRows } from '../lib/exporter.js';
import { Card, PageHeader } from '../components/ui.jsx';
import ImportModal from '../components/ImportModal.jsx';

export default function Settings() {
  const { data, user, resetTracking, notify } = useStore();
  const { ask } = useNav();
  const [imp, setImp] = useState(null);

  return (
    <>
      <PageHeader title="Settings & Data" subtitle="Import, export, links to Odoo and access" />
      <div className="grid-2">
        <Card title="Import tracking data">
          <p className="muted">Load shipment tracking data (booking, BL, vessel, ETD / ETA, customs, ACID ...) from Excel. Rows are matched to existing confirmed purchase orders by PO number; purchase orders are never created here.</p>
          <div className="row gap wrap">
            <button className="btn primary" onClick={() => setImp('tracking')}>Import tracking (Excel / CSV)</button>
            <button className="btn" onClick={() => setImp('acid')}>Import ACID list</button>
          </div>
        </Card>
        <Card title="Export & backup">
          <p className="muted">Full workbook with one sheet per module, plus a sheet in the original import format so it can be re-imported.</p>
          <div className="row gap wrap">
            <button className="btn primary" onClick={() => exportAll(data)}>Export everything (XLSX)</button>
            <button className="btn" onClick={() => exportWorkbook({ Shipments: flatRows(data) }, `european-group-shipments-${new Date().toISOString().slice(0, 10)}.xlsx`)}>Export shipments sheet only</button>
          </div>
        </Card>
        <Card title="Where the data lives">
          <p>Showing <b>{data.pos.length}</b> confirmed purchase orders · <b>{data.shipments.length}</b> shipments · <b>{data.payments.reduce((n, p) => n + p.bills.length, 0)}</b> vendor bills · <b>{data.suppliers.length}</b> suppliers · <b>{data.documents.length}</b> documents</p>
          <ul className="plain">
            <li><b>Purchase orders</b> — Odoo Purchase. A shipment record is created automatically when an order is confirmed.</li>
            <li><b>Suppliers</b> — Odoo Contacts (the order's vendor).</li>
            <li><b>Payments</b> — Odoo Accounting: vendor bills linked to the order and the payments reconciled with them.</li>
            <li><b>Shipment tracking &amp; documents</b> — entered here, stored in Odoo.</li>
          </ul>
          {user.isManager ? (
            <div className="row gap wrap top-gap">
              <button className="btn danger" onClick={() => ask('Delete ALL shipment tracking data and documents? Purchase orders, bills and payments in Odoo are not touched. Export a backup first.', async () => { if (await resetTracking()) notify('Tracking data reset'); }, 'Reset tracking data')}>Reset tracking data</button>
            </div>
          ) : (
            <p className="muted small">Resetting all tracking data is limited to Control Tower managers.</p>
          )}
        </Card>
        <Card title="Access">
          <p>Signed in as <b>{user.name}</b> ({user.isManager ? 'Manager' : 'User'}). Access is controlled by Odoo: users of the <i>Control Tower / User</i> group see the dashboard and can enter tracking data; the <i>Manager</i> group can also delete shipment records and reset tracking data.</p>
          <p className="muted small">The "Open in Odoo" buttons only appear for users who also have access to Purchase, Accounting or Contacts. Assign groups under Settings → Users &amp; Companies → Users.</p>
        </Card>
      </div>
      {imp && <ImportModal kind={imp} onClose={() => setImp(null)} />}
    </>
  );
}
