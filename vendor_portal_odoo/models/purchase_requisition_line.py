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
            name, product_qty=product_qty, price_unit=price_unit,
            taxes_ids=taxes_ids)
        vals['x_purchase_qty'] = self.product_qty
        return vals


class PurchaseOrderLineRequisitionQty(models.Model):
    _inherit = 'purchase.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        """Safety net: values for fields that are not in the RFQ line view are
        dropped by the web client, so also fill x_purchase_qty on the server
        when a line of an RFQ linked to a purchase agreement is created."""
        lines = super().create(vals_list)
        if 'x_purchase_qty' not in self._fields:
            return lines
        for line in lines:
            requisition = line.order_id.requisition_id
            if not requisition or line.x_purchase_qty or not line.product_id:
                continue
            req_line = requisition.line_ids.filtered(
                lambda l: l.product_id == line.product_id)[:1]
            if req_line:
                line.x_purchase_qty = req_line.product_qty
        return lines
