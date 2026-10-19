from odoo import _, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    egct_shipment_ids = fields.One2many('egct.shipment', 'po_id', string='Control Tower Shipment')
    egct_stage = fields.Selection(
        related='egct_shipment_ids.stage', string='Shipment Stage', readonly=True)
    egct_eta = fields.Date(related='egct_shipment_ids.eta', string='ETA', readonly=True)

    def button_approve(self, force=False):
        res = super().button_approve(force=force)
        # button_confirm goes through button_approve (directly or after the approval step)
        self.env['egct.shipment']._ensure_for_orders(self.filtered(lambda o: o.state in ('purchase', 'done')))
        return res

    def action_open_egct_shipment(self):
        self.ensure_one()
        self.env['egct.shipment']._ensure_for_orders(self)
        shipment = self.egct_shipment_ids[:1]
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shipment'),
            'res_model': 'egct.shipment',
            'res_id': shipment.id,
            'view_mode': 'form',
            'target': 'current',
        }
