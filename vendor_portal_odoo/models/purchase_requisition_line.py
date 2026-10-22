# -*- coding: utf-8 -*-
from odoo import api, models


class PurchaseRequisitionLine(models.Model):
    _inherit = 'purchase.requisition.line'

    def _prepare_purchase_order_line(self, name, product_qty=0.0,
                                     price_unit=0.0, taxes_ids=False):
        """The "New Quotation" button of a purchase agreement builds the RFQ
        lines through this method. Besides the standard values, pass the
        agreement quantity of the product as x_purchase_qty."""
        vals = super()._prepare_purchase_order_line(
            name, price_unit=price_unit,
            taxes_ids=taxes_ids)
        vals['x_purchase_qty'] = self.product_qty
        return vals
