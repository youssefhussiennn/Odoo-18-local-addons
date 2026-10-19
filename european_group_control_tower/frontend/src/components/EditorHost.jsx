import { useStore } from '../lib/store.jsx';
import { useNav } from '../lib/nav.jsx';
import { FormModal, ConfirmModal } from './ui.jsx';
import { STAGES, CUSTOMS_STATUSES, DOC_TYPES, DOC_STATUSES } from '../lib/constants.js';

// Renders the single active create/edit modal and the confirm dialog for the whole app.
// Only data entered here can be edited: shipment tracking and shipping documents. Purchase orders, payments and
// suppliers belong to Odoo (Purchase, Accounting, Contacts).
export default function EditorHost() {
  const { data, upsert, notify } = useStore();
  const { editor, closeEdit, confirmState, closeConfirm } = useNav();
  const poOptions = data.pos.map((p) => ({ value: p.id, label: p.poNumber })).sort((a, b) => a.label.localeCompare(b.label));
  const poNo = (id) => data.pos.find((p) => p.id === id)?.poNumber || '';

  let form = null;
  if (editor) {
    const { kind, id, preset } = editor;
    const key = `${kind}-${id || 'new'}`;

    if (kind === 'shipment') {
      const cur = data.shipments.find((s) => s.id === id);
      const initial = cur || { id: '', poId: poOptions[0]?.value || '', stage: 'Booked', bl: '', booking: '', container: '', trackingNumber: '', trackingUrl: '', carrier: '', vessel: '', voyage: '', etd: '', eta: '', actualArrival: '', location: '', destination: '', registration: '', customs: 'Not Started', acid: '', notes: '', ...preset };
      form = (
        <FormModal key={key} title={`Edit shipment ${poNo(initial.poId)}`} initial={initial} onClose={closeEdit}
          fields={[
            { key: 'poId', label: 'Purchase Order (from Odoo)', type: 'select', options: poOptions, required: true, disabled: true, allowEmpty: false },
            { key: 'stage', label: 'Stage', type: 'select', options: STAGES, allowEmpty: false },
            { key: 'bl', label: 'BL Number' }, { key: 'booking', label: 'Booking No.' },
            { key: 'container', label: 'Container' }, { key: 'trackingNumber', label: 'Tracking Number' },
            { key: 'trackingUrl', label: 'Tracking URL (manual)', type: 'url', span: 2 },
            { key: 'carrier', label: 'Carrier / Shipping Line' }, { key: 'vessel', label: 'Vessel' },
            { key: 'voyage', label: 'Voyage' }, { key: 'location', label: 'Current Location' },
            { key: 'etd', label: 'ETD', type: 'date' }, { key: 'eta', label: 'ETA', type: 'date' },
            { key: 'actualArrival', label: 'Actual Arrival', type: 'date' }, { key: 'destination', label: 'Destination Port' },
            { key: 'registration', label: 'Registration' }, { key: 'customs', label: 'Customs', type: 'select', options: CUSTOMS_STATUSES, allowEmpty: false },
            { key: 'acid', label: 'ACID Number', span: 2 },
            { key: 'notes', label: 'Notes', type: 'textarea' },
          ]}
          onSave={async (v) => {
            if (!v.poId) return false;
            // The server also keeps the ACID document of the PO in sync when the ACID number changes.
            const ok = await upsert('shipments', v, 'shipment');
            if (ok) notify('Shipment saved');
            return ok;
          }} />
      );
    }

    if (kind === 'document') {
      const cur = data.documents.find((d) => d.id === id);
      const initial = cur || { id: '', poId: poOptions[0]?.value || '', type: 'Commercial Invoice', status: 'Received', reference: '', url: '', expiry: '', notes: '', ...preset };
      form = (
        <FormModal key={key} title={cur ? `Edit document ${poNo(cur.poId)}` : 'New Document'} initial={initial} onClose={closeEdit}
          fields={[
            { key: 'poId', label: 'Purchase Order', type: 'select', options: poOptions, required: true, allowEmpty: false },
            { key: 'type', label: 'Document Type', type: 'select', options: DOC_TYPES, allowEmpty: false },
            { key: 'status', label: 'Status', type: 'select', options: DOC_STATUSES, allowEmpty: false },
            { key: 'reference', label: 'Reference / Number' },
            { key: 'url', label: 'Document URL', type: 'url', span: 2 },
            { key: 'expiry', label: 'Expiry Date', type: 'date' },
            { key: 'notes', label: 'Notes', type: 'textarea' },
          ]}
          onSave={async (v) => {
            if (!v.poId) return false;
            const ok = await upsert('documents', v, 'document');
            if (ok) notify('Document saved');
            return ok;
          }} />
      );
    }
  }

  return <>{form}<ConfirmModal state={confirmState} onClose={closeConfirm} /></>;
}
