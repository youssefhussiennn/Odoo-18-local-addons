"""Server side of the Control Tower dashboard.

Read side
    The dataset the React app renders is a *projection* of Odoo data:
      * purchase orders   <- purchase.order (confirmed / locked only) + its lines
      * suppliers         <- res.partner (commercial partner of the order)
      * payments          <- vendor bills linked to the order (account.move) and the payments reconciled with them
      * shipments, documents, activity <- egct.* models (the only data entered in the Control Tower)
    Purchase / accounting / partner data is read with sudo() but strictly limited to the user's allowed companies and
    to the fields below, so the dashboard works for people without Purchase / Accounting rights.

Write side
    Only egct.shipment, egct.document and egct.activity are ever written, with the caller's own access rights.
    Purchase orders, bills, payments and contacts can not be created or changed from here.
"""
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext

MANAGER_GROUP = 'european_group_control_tower.group_egct_manager'
USER_GROUP = 'european_group_control_tower.group_egct_user'
PO_STATES = ('purchase', 'done')
ACTIVITY_LIMIT = 200

# (client key, odoo field, kind)   kinds: char | req (required: blank is ignored) | date | m2o
SHIPMENT_SPEC = [
    ('poId', 'po_id', 'm2o'), ('stage', 'stage', 'req'), ('bl', 'bl', 'char'), ('booking', 'booking', 'char'),
    ('container', 'container', 'char'), ('trackingNumber', 'tracking_number', 'char'),
    ('trackingUrl', 'tracking_url', 'char'), ('carrier', 'carrier', 'char'), ('vessel', 'vessel', 'char'),
    ('voyage', 'voyage', 'char'), ('etd', 'etd', 'date'), ('eta', 'eta', 'date'),
    ('actualArrival', 'actual_arrival', 'date'), ('location', 'location', 'char'),
    ('destination', 'destination', 'char'), ('registration', 'registration', 'char'),
    ('customs', 'customs', 'req'), ('acid', 'acid', 'char'), ('notes', 'notes', 'char'),
]
DOCUMENT_SPEC = [
    ('poId', 'po_id', 'm2o'), ('type', 'type', 'req'), ('status', 'status', 'req'), ('reference', 'reference', 'char'),
    ('url', 'url', 'char'), ('expiry', 'expiry', 'date'), ('notes', 'notes', 'char'),
]
SPECS = {
    'shipments': ('egct.shipment', SHIPMENT_SPEC),
    'documents': ('egct.document', DOCUMENT_SPEC),
}
SHIPMENT_FIELDS_NO_PO = [s for s in SHIPMENT_SPEC if s[0] != 'poId']


def _empty(value):
    """Null, '' and empty arrays are 'empty' (0 is a real value)."""
    return value is None or value == '' or (isinstance(value, (list, tuple)) and not value)


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _date_str(value):
    return fields.Date.to_string(value) if value else ''


class EgctApi(models.AbstractModel):
    _name = 'egct.api'
    _description = 'Control Tower API'

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @api.model
    def _is_manager(self):
        return self.env.user.has_group(MANAGER_GROUP)

    @api.model
    def _require_manager(self):
        if not self._is_manager():
            raise AccessError(_('Only Control Tower managers can do this.'))

    @api.model
    def _log(self, text, kind='update'):
        self.env['egct.activity'].create({'text': text, 'kind': kind})

    @api.model
    def _orders_domain(self, extra=None):
        return [('state', 'in', PO_STATES), ('company_id', 'in', self.env.companies.ids)] + (extra or [])

    @api.model
    def _orders(self, extra=None):
        """Confirmed purchase orders of the user's companies (read-only projection, hence sudo)."""
        return self.env['purchase.order'].sudo().search(self._orders_domain(extra), order='name')

    @api.model
    def _order_by_id(self, po_id):
        po = self.env['purchase.order'].sudo().search(self._orders_domain([('id', '=', _to_int(po_id))]), limit=1)
        if not po:
            raise UserError(_('Select a confirmed purchase order.'))
        return po

    @api.model
    def _vals(self, spec, rec):
        """Client record -> Odoo values, only for the keys present in ``rec``."""
        vals = {}
        for key, fname, kind in spec:
            if key not in rec:
                continue
            value = rec[key]
            if kind == 'date':
                if _empty(value):
                    vals[fname] = False
                else:
                    try:
                        vals[fname] = fields.Date.to_date(str(value)[:10])
                    except (ValueError, TypeError):
                        raise UserError(_('Invalid date: %s', value))
            elif kind == 'm2o':
                vals[fname] = _to_int(value) or False
            elif kind == 'req':
                text = '' if value is None else str(value).strip()
                if text:
                    vals[fname] = text
            else:
                text = '' if value is None else str(value).strip()
                vals[fname] = text or False
        return vals

    @api.model
    def _shipment_to_client(self, rec):
        out = {'id': str(rec.id)}
        for key, fname, kind in SHIPMENT_SPEC:
            value = rec[fname]
            if kind == 'date':
                out[key] = _date_str(value)
            elif kind == 'm2o':
                out[key] = str(value.id) if value else ''
            else:
                out[key] = value or ''
        return out

    @api.model
    def _document_to_client(self, rec):
        out = {'id': str(rec.id)}
        for key, fname, kind in DOCUMENT_SPEC:
            value = rec[fname]
            if kind == 'date':
                out[key] = _date_str(value)
            elif kind == 'm2o':
                out[key] = str(value.id) if value else ''
            else:
                out[key] = value or ''
        return out

    # ------------------------------------------------------------------
    # projections of Odoo data
    # ------------------------------------------------------------------
    @api.model
    def _supplier_to_client(self, partner):
        return {
            'id': str(partner.id),
            'company': partner.name or '',
            'country': partner.country_id.name or '',
            'contact': '',
            'email': partner.email or '',
            'phone': partner.phone or '',
            'website': partner.website or '',
            'notes': '',
        }

    @api.model
    def _po_to_client(self, po):
        lines = []
        categories = []
        for line in po.order_line:
            if line.display_type:
                continue
            lines.append({
                'product': line.product_id.display_name or line.name or '',
                'qty': line.product_qty,
                'unit': line.product_uom.name or '',
                'unitPrice': line.price_unit_discounted,
            })
            categ = line.product_id.categ_id.name
            if categ and categ not in categories:
                categories.append(categ)
        order_date = fields.Datetime.context_timestamp(po, po.date_order).date() if po.date_order else False
        supplier = po.partner_id.commercial_partner_id
        return {
            'id': str(po.id),
            'poNumber': po.name,
            'poDate': _date_str(order_date),
            'supplierId': str(supplier.id) if supplier else '',
            'rep': po.user_id.name or '',
            'category': ' / '.join(categories),
            'currency': po.currency_id.name or '',
            'lines': lines,
            'notes': html2plaintext(po.notes or '').strip(),
            'total': po.amount_total,
            'untaxed': po.amount_untaxed,
            'state': po.state,
            'vendorRef': po.partner_ref or '',
            'contactName': po.partner_id.name if po.partner_id != supplier else '',
            'company': po.company_id.name or '',
            'receiptStatus': po.receipt_status if 'receipt_status' in po._fields else '',
        }

    @api.model
    def _payment_to_client(self, po):
        """Payment status of a purchase order, derived from its posted vendor bills (and the payments reconciled
        with them). ``total`` is the order total, ``paid`` the part of the bills already paid, so
        remaining = total - paid also covers the part that has not been billed yet."""
        cur = po.currency_id
        company = po.company_id
        bills_out, payments, paid, due_dates, fully_paid = [], {}, 0.0, [], True
        bills = po.invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type in ('in_invoice', 'in_refund'))
        for bill in bills:
            lines = bill.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
            denominator = sum(lines.mapped('price_total')) or bill.amount_total
            mine = sum(l.price_total for l in lines if l.purchase_line_id.order_id == po)
            share = max(0.0, min(1.0, (mine / denominator) if denominator else 0.0))
            amount = bill.amount_total * share
            residual = bill.amount_residual * share
            if bill.currency_id != cur:
                on = bill.invoice_date or bill.date or fields.Date.context_today(bill)
                amount = bill.currency_id._convert(amount, cur, company, on)
                residual = bill.currency_id._convert(residual, cur, company, on)
            is_bill = bill.move_type == 'in_invoice'
            bills_out.append({
                'id': bill.id, 'name': bill.name or '', 'ref': bill.ref or '', 'type': bill.move_type,
                'date': _date_str(bill.invoice_date), 'dueDate': _date_str(bill.invoice_date_due),
                'total': round(amount, 2), 'residual': round(residual, 2), 'currency': cur.name,
                'paymentState': bill.payment_state,
            })
            if not is_bill:
                continue  # credit notes are listed but do not count as paid / due
            paid += amount - residual
            if residual > 0.005:
                fully_paid = False
                if bill.invoice_date_due:
                    due_dates.append(bill.invoice_date_due)
            for pay in bill._get_reconciled_payments():
                payments[pay.id] = {
                    'id': pay.id, 'name': pay.name or '', 'date': _date_str(pay.date), 'amount': pay.amount,
                    'currency': pay.currency_id.name or '',
                    'method': pay.payment_method_line_id.name or pay.journal_id.name or '',
                }
        pay_list = sorted(payments.values(), key=lambda p: (p['date'], p['id']))
        invoices = [b['ref'] or b['name'] for b in bills_out if b['type'] == 'in_invoice']
        return {
            'id': str(po.id), 'poId': str(po.id),
            'invoice': ', '.join(i for i in invoices if i),
            'total': po.amount_total, 'paid': round(paid, 2),
            'dueDate': _date_str(min(due_dates)) if due_dates else '',
            'paidDate': pay_list[-1]['date'] if (pay_list and fully_paid and bills_out) else '',
            'method': pay_list[-1]['method'] if pay_list else '',
            'notes': '',
            'bills': bills_out, 'payments': pay_list,
        }

    # ------------------------------------------------------------------
    # read
    # ------------------------------------------------------------------
    @api.model
    def get_dataset(self):
        env = self.env
        pos = self._orders()
        suppliers = pos.partner_id.commercial_partner_id
        shipments = env['egct.shipment'].search([('po_id', 'in', pos.ids)])
        documents = env['egct.document'].search([('po_id', 'in', pos.ids)])
        activity = env['egct.activity'].search([], limit=ACTIVITY_LIMIT)
        return {
            'suppliers': [self._supplier_to_client(s) for s in suppliers.sorted('name')],
            'pos': [self._po_to_client(po) for po in pos],
            'shipments': [self._shipment_to_client(s) for s in shipments],
            'payments': [self._payment_to_client(po) for po in pos],
            'documents': [self._document_to_client(d) for d in documents],
            'activity': [
                {
                    'id': str(a.id),
                    'ts': a.create_date.strftime('%Y-%m-%dT%H:%M:%SZ') if a.create_date else '',
                    'kind': a.kind or 'update',
                    'text': a.text,
                }
                for a in activity
            ],
        }

    @api.model
    def bootstrap(self):
        env = self.env
        if not (env.user.has_group(USER_GROUP) or env.user.has_group(MANAGER_GROUP)):
            raise AccessError(_('You do not have access to the Control Tower.'))
        # safety net for orders confirmed before the module was installed / by direct writes
        env['egct.shipment']._ensure_for_orders(self._orders())
        return {
            'data': self.get_dataset(),
            'user': {
                'id': env.user.id, 'name': env.user.name, 'isManager': self._is_manager(),
                # which "open in Odoo" links make sense for this user
                'access': {
                    'purchase': env['purchase.order'].has_access('read'),
                    'account': env['account.move'].has_access('read'),
                    'partner': env['res.partner'].has_access('read'),
                },
            },
        }

    # ------------------------------------------------------------------
    # write: shipments and documents
    # ------------------------------------------------------------------
    @api.model
    def _spec(self, coll):
        if coll not in SPECS:
            raise UserError(_('Only shipments and documents can be edited in the Control Tower.'))
        return SPECS[coll]

    @api.model
    def save_record(self, coll, rec, label=''):
        model, spec = self._spec(coll)
        Model = self.env[model]
        vals = self._vals(spec, rec)
        po = self._order_by_id(vals.get('po_id'))
        record = Model.browse(_to_int(rec.get('id'))).exists() if rec.get('id') else Model
        if coll == 'shipments' and not record:
            # shipments are created with the purchase order: a "new" one is an update of the existing record
            record = Model.search([('po_id', '=', po.id)], limit=1)
        if record and record.po_id != po:
            raise UserError(_('A record can not be moved to another purchase order.'))

        existed = bool(record)
        previous_acid = record.acid if (record and coll == 'shipments') else False
        if record:
            record.write(vals)
        else:
            record = Model.create(vals)
        if coll == 'shipments' and record.acid and record.acid != previous_acid:
            self._apply_acid(po, record.acid)

        self._log(f"{'Updated' if existed else 'Added'} {label} {po.name}", 'update' if existed else 'create')
        return {'data': self.get_dataset()}

    @api.model
    def remove_record(self, coll, rec_id, label=''):
        if coll != 'documents':
            raise UserError(_('Shipment records are created with the purchase order and can not be deleted.'))
        record = self.env['egct.document'].browse(_to_int(rec_id)).exists()
        if record:
            name = record.po_id.name
            record.unlink()
            self._log(f'Deleted {label} {name}', 'delete')
        return {'data': self.get_dataset()}

    @api.model
    def _apply_acid(self, po, acid):
        """Make sure the PO has a 'Received' ACID document carrying this number."""
        self._set_document(po, 'ACID', acid)

    @api.model
    def _set_document(self, po, doc_type, reference):
        Doc = self.env['egct.document']
        doc = Doc.search([('po_id', '=', po.id), ('type', '=', doc_type)], order='id', limit=1)
        if doc:
            doc.write({'status': 'Received', 'reference': reference})
        else:
            Doc.create({'po_id': po.id, 'type': doc_type, 'status': 'Received', 'reference': reference})

    # ------------------------------------------------------------------
    # bulk import of tracking data (Excel rows -> existing purchase orders)
    # ------------------------------------------------------------------
    @api.model
    def _match_orders(self, numbers):
        """Map PO number (upper case) -> confirmed order of the user's companies, plus a list of
        {'po', 'reason'} for every wanted number that can not be used."""
        wanted = {str(n or '').strip().upper() for n in numbers if str(n or '').strip()}
        usable = {}
        if wanted:
            for po in self._orders():
                key = po.name.upper()
                if key in wanted:
                    usable[key] = po
        skipped = []
        rest = sorted(wanted - set(usable))
        others = {}
        if rest:
            candidates = self.env['purchase.order'].sudo().search(
                [('name', 'in', rest), ('company_id', 'in', self.env.companies.ids)])
            others = {po.name.upper(): po for po in candidates}
        for number in rest:
            other = others.get(number)
            if other:
                skipped.append({'po': number, 'reason': _('not confirmed yet (state: %s)', other.state)})
            else:
                skipped.append({'po': number, 'reason': _('no such purchase order in Odoo')})
        return usable, skipped

    @api.model
    def import_tracking(self, rows, label=''):
        """rows: [{'poNumber': 'P01701', <shipment keys>}]. Updates the shipment of each matching confirmed purchase
        order (only non-empty incoming values overwrite). Never creates purchase orders; unmatched rows are reported."""
        env = self.env
        usable, skipped = self._match_orders(r.get('poNumber') for r in rows or [])
        shipments = {s.po_id.id: s for s in env['egct.shipment'].search([('po_id', 'in', [p.id for p in usable.values()])])}
        updated = 0
        for row in rows or []:
            po = usable.get(str(row.get('poNumber') or '').strip().upper())
            if not po:
                continue
            vals = self._vals(SHIPMENT_FIELDS_NO_PO, {k: v for k, v in row.items() if not _empty(v)})
            shipment = shipments.get(po.id)
            if shipment:
                shipment.write(vals)
            else:
                shipment = shipments[po.id] = env['egct.shipment'].create(dict(vals, po_id=po.id))
            if shipment.bl:
                bl_doc = env['egct.document'].search([('po_id', '=', po.id), ('type', '=', 'Bill of Lading')], limit=1)
                if not bl_doc:
                    self._set_document(po, 'Bill of Lading', shipment.bl)
            if shipment.acid:
                self._apply_acid(po, shipment.acid)
            updated += 1
        self._log(f'{label or "Tracking import"}: {updated} shipments updated, {len(skipped)} not matched', 'import')
        return {'data': self.get_dataset(), 'updated': updated, 'skipped': skipped}

    @api.model
    def import_acid(self, items):
        """items: [[poNumber, acid], ...]. Sets the ACID number of existing confirmed purchase orders."""
        usable, skipped = self._match_orders(i[0] for i in items or [])
        updated = 0
        for number, acid in items or []:
            po = usable.get(str(number or '').strip().upper())
            acid = str(acid or '').strip()
            if not po or not acid:
                continue
            shipment = self.env['egct.shipment'].search([('po_id', '=', po.id)], limit=1)
            if shipment:
                shipment.acid = acid
            else:
                self.env['egct.shipment'].create({'po_id': po.id, 'acid': acid})
            self._apply_acid(po, acid)
            updated += 1
        self._log(f'Imported {updated} ACID numbers ({len(skipped)} not matched)', 'import')
        return {'data': self.get_dataset(), 'updated': updated, 'skipped': skipped}

    @api.model
    def reset_tracking(self):
        """Managers only: delete every shipment and document record of the user's companies. Blank shipment records
        are created again for the confirmed orders."""
        self._require_manager()
        env = self.env
        domain = [('company_id', 'in', env.companies.ids)]
        env['egct.document'].search(domain).unlink()
        env['egct.shipment'].search(domain).unlink()
        env['egct.shipment']._ensure_for_orders(self._orders())
        self._log('All tracking data reset', 'delete')
        return {'data': self.get_dataset()}
