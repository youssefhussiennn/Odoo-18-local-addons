from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEgctApi(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.api = cls.env['egct.api']
        cls.company = cls.env.company
        cls.supplier = cls.env['res.partner'].create({
            'name': 'ACME Fertilizers', 'is_company': True, 'email': 'sales@acme.test',
            'country_id': cls.env.ref('base.es').id,
        })
        cls.contact = cls.env['res.partner'].create({
            'name': 'John Buyer', 'parent_id': cls.supplier.id, 'type': 'contact',
        })
        cls.categ = cls.env['product.category'].create({'name': 'Fertilizers'})
        cls.product = cls.env['product.product'].create({
            'name': 'Crops AZ 5L', 'type': 'consu', 'purchase_method': 'purchase', 'categ_id': cls.categ.id,
            'standard_price': 5.0,
        })
        g = cls.env.ref
        cls.user_group = g('european_group_control_tower.group_egct_user')
        cls.egct_user = cls.env['res.users'].create({
            'name': 'CT User', 'login': 'ct_user', 'email': 'ct_user@example.com',
            'groups_id': [(6, 0, [cls.user_group.id])],
        })
        cls.manager = cls.env['res.users'].create({
            'name': 'CT Manager', 'login': 'ct_manager', 'email': 'ct_manager@example.com',
            'groups_id': [(6, 0, [g('european_group_control_tower.group_egct_manager').id])],
        })
        cls.buyer = cls.env['res.users'].create({
            'name': 'Buyer', 'login': 'ct_buyer', 'email': 'ct_buyer@example.com',
            'groups_id': [(6, 0, [g('purchase.group_purchase_user').id])],
        })
        cls.outsider = cls.env['res.users'].create({'name': 'Outsider', 'login': 'ct_out', 'email': 'o@example.com'})

    # -- helpers ---------------------------------------------------------
    def _po(self, qty=10, price=5.0, confirm=True, partner=None, company=None, **extra):
        vals = {
            'partner_id': (partner or self.supplier).id,
            'order_line': [(0, 0, {
                'product_id': self.product.id, 'name': self.product.name, 'product_qty': qty,
                'price_unit': price, 'taxes_id': [(6, 0, [])],
            })],
        }
        if company:
            vals['company_id'] = company.id
        po = self.env['purchase.order'].create(dict(vals, **extra))
        if confirm:
            po.button_confirm()
        return po

    def _bill(self, po, ref='INV-1', due_in=10, post=True):
        po.action_create_invoice()
        bill = po.invoice_ids[-1]
        today = fields.Date.context_today(bill)
        bill.write({'invoice_date': today, 'invoice_date_due': today + timedelta(days=due_in), 'ref': ref})
        if post:
            bill.action_post()
        return bill

    def _pay(self, bill, amount=None):
        wiz = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({'amount': amount} if amount else {})
        return wiz._create_payments()

    def _payment_of(self, po):
        return next(p for p in self.api.get_dataset()['payments'] if p['poId'] == str(po.id))

    # -- link to purchase / contacts -------------------------------------
    def test_confirmed_order_gets_shipment_and_appears(self):
        po = self._po(confirm=False)
        self.assertFalse(po.egct_shipment_ids)
        self.assertEqual(self.api.get_dataset()['pos'], [])  # RFQs are not shown
        po.button_confirm()
        self.assertEqual(po.egct_shipment_ids.stage, 'PO Issued')
        data = self.api.get_dataset()
        self.assertEqual([p['id'] for p in data['pos']], [str(po.id)])
        self.assertEqual(data['shipments'][0]['poId'], str(po.id))

    def test_purchase_order_projection(self):
        po = self._po(qty=10, price=5.0, partner=self.contact, user_id=self.buyer.id)
        data = self.api.get_dataset()
        row = data['pos'][0]
        self.assertEqual(row['poNumber'], po.name)
        self.assertEqual(row['total'], 50.0)
        self.assertEqual(row['currency'], po.currency_id.name)
        self.assertEqual(row['rep'], 'Buyer')
        self.assertEqual(row['category'], 'Fertilizers')
        self.assertEqual(row['lines'], [{'product': self.product.display_name, 'qty': 10.0, 'unit': po.order_line.product_uom.name, 'unitPrice': 5.0}])
        # the PO was addressed to a contact person: the supplier is the commercial partner (the company)
        self.assertEqual(row['supplierId'], str(self.supplier.id))
        self.assertEqual(row['contactName'], 'John Buyer')
        sup = data['suppliers'][0]
        self.assertEqual((sup['id'], sup['company'], sup['country'], sup['email']),
                         (str(self.supplier.id), 'ACME Fertilizers', 'Spain', 'sales@acme.test'))

    def test_cancelled_orders_are_hidden(self):
        po = self._po()
        po.button_cancel()
        self.assertEqual(self.api.get_dataset()['pos'], [])

    def test_no_way_to_create_or_delete_purchase_orders_or_payments(self):
        before = self.env['purchase.order'].search_count([])
        for coll in ('pos', 'payments', 'suppliers'):
            with self.assertRaises(UserError):
                self.api.save_record(coll, {'id': '', 'poNumber': 'X1', 'company': 'X'}, 'x')
        po = self._po()
        with self.assertRaises(UserError):
            self.api.remove_record('shipments', str(po.egct_shipment_ids.id), 'shipment')
        self.assertEqual(self.env['purchase.order'].search_count([]), before + 1)
        self.assertFalse(hasattr(self.api, 'save_po'))

    def test_multi_company_isolation(self):
        other = self.env['res.company'].create({'name': 'Other Co'})
        po_other = self._po(company=other)
        po_mine = self._po()
        mine = self.api.with_context(allowed_company_ids=[self.company.id]).get_dataset()
        self.assertEqual([p['id'] for p in mine['pos']], [str(po_mine.id)])
        both = self.api.with_context(allowed_company_ids=[self.company.id, other.id]).get_dataset()
        self.assertEqual({p['id'] for p in both['pos']}, {str(po_mine.id), str(po_other.id)})
        with self.assertRaises(UserError):
            self.api.with_context(allowed_company_ids=[self.company.id]).save_record(
                'shipments', {'poId': str(po_other.id), 'stage': 'Booked'}, 'shipment')

    # -- link to accounting ----------------------------------------------
    def test_payments_come_from_vendor_bills_and_payments(self):
        po = self._po(qty=10, price=5.0)
        pay = self._payment_of(po)
        self.assertEqual((pay['total'], pay['paid'], pay['bills'], pay['dueDate']), (50.0, 0.0, [], ''))

        bill = self._bill(po, ref='INV-77', due_in=10)
        pay = self._payment_of(po)
        self.assertEqual((pay['paid'], pay['invoice']), (0.0, 'INV-77'))
        self.assertEqual(pay['dueDate'], fields.Date.to_string(bill.invoice_date_due))
        self.assertEqual(pay['bills'][0]['id'], bill.id)
        self.assertEqual(pay['bills'][0]['residual'], 50.0)

        self._pay(bill, 20.0)
        pay = self._payment_of(po)
        self.assertEqual(pay['paid'], 20.0)
        self.assertEqual(len(pay['payments']), 1)
        self.assertEqual(pay['paidDate'], '')

        self._pay(bill)  # the rest
        pay = self._payment_of(po)
        self.assertEqual(pay['paid'], 50.0)
        self.assertEqual(pay['dueDate'], '')
        self.assertEqual(len(pay['payments']), 2)
        self.assertEqual(pay['paidDate'], pay['payments'][-1]['date'])

    def test_unposted_bills_do_not_count(self):
        po = self._po()
        self._bill(po, post=False)
        pay = self._payment_of(po)
        self.assertEqual((pay['paid'], pay['bills']), (0.0, []))

    def test_bill_shared_between_two_orders_is_split(self):
        po1 = self._po(qty=10, price=5.0)   # 50
        po2 = self._po(qty=30, price=5.0)   # 150
        (po1 | po2).action_create_invoice()
        bill = (po1 | po2).invoice_ids
        self.assertEqual(len(bill), 1)
        today = fields.Date.context_today(bill)
        bill.write({'invoice_date': today, 'ref': 'SHARED'})
        bill.action_post()
        self._pay(bill, 100.0)   # half of 200
        p1, p2 = self._payment_of(po1), self._payment_of(po2)
        self.assertAlmostEqual(p1['paid'], 25.0)
        self.assertAlmostEqual(p2['paid'], 75.0)

    # -- editing: shipments and documents only ---------------------------
    def test_save_shipment_and_acid_document(self):
        po = self._po()
        ship = po.egct_shipment_ids
        res = self.api.save_record('shipments', {
            'id': str(ship.id), 'poId': str(po.id), 'stage': 'Booked', 'bl': 'BL9', 'acid': '777', 'eta': '2026-12-01',
        }, 'shipment')
        self.assertEqual((ship.stage, ship.bl, ship.acid, fields.Date.to_string(ship.eta)), ('Booked', 'BL9', '777', '2026-12-01'))
        doc = self.env['egct.document'].search([('po_id', '=', po.id), ('type', '=', 'ACID')])
        self.assertEqual((doc.status, doc.reference), ('Received', '777'))
        self.assertEqual(res['data']['shipments'][0]['acid'], '777')
        # "creating" a shipment for a PO that already has one updates it (one per order)
        self.api.save_record('shipments', {'poId': str(po.id), 'stage': 'At Sea'}, 'shipment')
        self.assertEqual(self.env['egct.shipment'].search_count([('po_id', '=', po.id)]), 1)
        self.assertEqual(ship.stage, 'At Sea')

    def test_cannot_track_unconfirmed_order(self):
        rfq = self._po(confirm=False)
        with self.assertRaises(UserError):
            self.api.save_record('documents', {'poId': str(rfq.id), 'type': 'Packing List', 'status': 'Received'}, 'document')

    def test_documents_crud(self):
        po = self._po()
        res = self.api.save_record('documents', {'poId': str(po.id), 'type': 'Packing List', 'status': 'Pending'}, 'document')
        doc_id = res['data']['documents'][0]['id']
        self.api.save_record('documents', {'id': doc_id, 'poId': str(po.id), 'type': 'Packing List', 'status': 'Received', 'reference': 'PL1'}, 'document')
        doc = self.env['egct.document'].browse(int(doc_id))
        self.assertEqual((doc.status, doc.reference), ('Received', 'PL1'))
        self.api.remove_record('documents', doc_id, 'document')
        self.assertFalse(doc.exists())

    # -- imports ----------------------------------------------------------
    def test_import_tracking_matches_existing_orders_only(self):
        po = self._po()
        rfq = self._po(confirm=False)
        before = self.env['purchase.order'].search_count([])
        po.egct_shipment_ids.write({'vessel': 'KEEP ME', 'location': 'Suez'})
        res = self.api.import_tracking([
            {'poNumber': po.name.lower(), 'stage': 'At Sea', 'bl': 'BL1', 'booking': 'BK1', 'etd': '2026-11-01',
             'eta': '2026-12-01', 'carrier': 'MSC', 'vessel': '', 'location': '', 'acid': '4242', 'customs': ''},
            {'poNumber': 'P99999', 'stage': 'Booked'},
            {'poNumber': rfq.name, 'stage': 'Booked'},
        ], 'test')
        self.assertEqual(res['updated'], 1)
        reasons = {s['po']: s['reason'] for s in res['skipped']}
        self.assertIn('no such purchase order', reasons['P99999'])
        self.assertIn('not confirmed', reasons[rfq.name.upper()])
        ship = po.egct_shipment_ids
        self.assertEqual((ship.stage, ship.bl, ship.carrier, ship.acid), ('At Sea', 'BL1', 'MSC', '4242'))
        self.assertEqual((ship.vessel, ship.location), ('KEEP ME', 'Suez'))  # empty cells never erase
        self.assertEqual(fields.Date.to_string(ship.eta), '2026-12-01')
        docs = {d.type: d.reference for d in self.env['egct.document'].search([('po_id', '=', po.id)])}
        self.assertEqual(docs, {'Bill of Lading': 'BL1', 'ACID': '4242'})
        self.assertEqual(self.env['purchase.order'].search_count([]), before)  # nothing created in Purchase

    def test_import_acid(self):
        po = self._po()
        res = self.api.import_acid([[po.name, '555'], ['NOPE1', '999'], [po.name.lower(), '']])
        self.assertEqual(res['updated'], 1)
        self.assertEqual([s['po'] for s in res['skipped']], ['NOPE1'])
        self.assertEqual(po.egct_shipment_ids.acid, '555')
        self.assertEqual(self.env['egct.document'].search([('po_id', '=', po.id)]).filtered(lambda d: d.type == 'ACID').reference, '555')

    # -- access ----------------------------------------------------------
    def test_control_tower_user_sees_dashboard_without_purchase_rights(self):
        po = self._po()
        api = self.api.with_user(self.egct_user)
        res = api.bootstrap()
        self.assertEqual([p['id'] for p in res['data']['pos']], [str(po.id)])
        self.assertFalse(res['user']['isManager'])
        self.assertFalse(res['user']['access']['purchase'])
        # ... and can enter tracking data, but not touch purchase orders directly
        api.save_record('shipments', {'poId': str(po.id), 'stage': 'Booked'}, 'shipment')
        self.assertEqual(po.egct_shipment_ids.stage, 'Booked')
        with self.assertRaises(AccessError):
            self.env['purchase.order'].with_user(self.egct_user).search([])
        with self.assertRaises(AccessError):
            api.reset_tracking()

    def test_manager_reset_and_outsider_blocked(self):
        po = self._po()
        po.egct_shipment_ids.stage = 'At Sea'
        self.env['egct.document'].create({'po_id': po.id, 'type': 'Packing List'})
        self.api.with_user(self.manager).reset_tracking()
        self.assertEqual(po.egct_shipment_ids.stage, 'PO Issued')
        self.assertFalse(self.env['egct.document'].search([('po_id', '=', po.id)]))
        with self.assertRaises(AccessError):
            self.api.with_user(self.outsider).bootstrap()

    def test_purchase_user_confirms_and_sees_shipment_without_control_tower_group(self):
        po = self._po(confirm=False, user_id=self.buyer.id)
        po.with_user(self.buyer).button_confirm()
        self.assertTrue(po.egct_shipment_ids)
        self.assertEqual(po.with_user(self.buyer).egct_shipment_ids.stage, 'PO Issued')
        action = po.with_user(self.buyer).action_open_egct_shipment()
        self.assertEqual(action['res_model'], 'egct.shipment')

    def test_activity_is_logged(self):
        po = self._po()
        self.api.save_record('shipments', {'poId': str(po.id), 'stage': 'Booked'}, 'shipment')
        acts = self.api.get_dataset()['activity']
        self.assertEqual(acts[0]['text'], f'Updated shipment {po.name}')
        self.assertTrue(acts[0]['ts'].endswith('Z'))
