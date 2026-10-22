from odoo import models, fields, api, _

# ---------------------------------------------------------------------------
# Field mapping for the target server (fields already exist there, so this
# module must NOT redefine them):
#
#   old (module)                     ->  server field
#   ------------------------------------------------------------------
#   product.product.composition      ->  purchase.requisition.line.preq_composition
#   product.product.form             ->  purchase.requisition.line.preq_formulation
#   product.product.purchase_unit    ->  purchase.requisition.line.preq_p_uom (not used by report)
#   purchase.requisition.line.weight ->  purchase.requisition.line.product_weight
#   purchase.order.line.price_punit  ->  purchase.order.line.x_price_unit
#   purchase.order.type              ->  purchase.order.x_studio_type (not used by report)
# ---------------------------------------------------------------------------


class RequsitionLine(models.Model):
    _inherit = "purchase.requisition.line"

    purchase_qty = fields.Float(
        string="Qty/Unit",
        compute="_compute_purchase_qty",
    )
    purchase_qty_punit = fields.Float(
        string="Qty/Unit",
        compute="_compute_purchase_qty_punit",
    )
    purchase_unit = fields.Char(
        related="product_id.uom_po_id.name",
        string="Purchase Unit",
    )
    qty_on_hand = fields.Float(
        related="product_id.qty_available",
        string="Qty on Hand",
    )
    qty_on_hand_punit = fields.Float(
        string="Qty on Hand/Unit",
        compute="_compute_qty_on_hand_punit",
    )
    last_purchase_price = fields.Float(
        related="product_id.last_purchase_price",
        string="Last Purchase Price",
    )
    last_purchase_price_punit = fields.Float(
        string="Last Purchase Price / Unit",
        compute="_compute_last_purchase_price_punit",
    )
    forcasted = fields.Float(
        related="product_id.virtual_available",
        string="Forcasted",
    )

    @api.depends("product_qty", "product_weight")
    def _compute_purchase_qty_punit(self):
        for line in self:
            line.purchase_qty_punit = (line.product_qty * line.product_weight) if line.product_weight else 0.0
            
    @api.depends("product_qty")
    def _compute_purchase_qty(self):
        for line in self:
            line.purchase_qty = line.product_qty

    @api.depends("qty_on_hand", "product_weight")
    def _compute_qty_on_hand_punit(self):
        for line in self:
            line.qty_on_hand_punit = (line.qty_on_hand * line.product_weight) if line.product_weight else 0.0

    @api.depends("last_purchase_price", "product_weight")
    def _compute_last_purchase_price_punit(self):
        for line in self:
            line.last_purchase_price_punit = (line.last_purchase_price / line.product_weight) if line.product_weight else 0.0
