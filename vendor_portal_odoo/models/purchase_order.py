# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    vendor_payment_terms = fields.Text(
        string="Vendor Payment Terms",
        copy=False,
        help="Payment terms written by the vendor from the vendor portal.",
    )

    def action_rfq_send(self):
        res = super().action_rfq_send()

        for order in self:
            order._portal_ensure_token()

        return res

    def _compute_access_url(self):
        """Send the vendor straight to the vendor portal RFQ page
        (instead of the standard /my/purchase page) from the RFQ email,
        the "View" button and any other portal link of an open RFQ."""
        super()._compute_access_url()
        for order in self:
            if order.id and order.state in ('draft', 'sent', 'to approve'):
                order.access_url = '/my/vendor_rfq/%s' % order.id
