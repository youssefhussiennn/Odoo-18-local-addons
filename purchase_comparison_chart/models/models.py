from odoo import models, fields, api, _,Command
from odoo.exceptions import UserError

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


class PurchaseRequisition(models.Model):
    _inherit = 'purchase.requisition'

    vendor_ids = fields.Many2many(
        'res.partner',
        'purchase_requisition_vendor_rel',
        'requisition_id',
        'partner_id',
        string='Vendors',
        domain=[('supplier_rank', '>', 0)],
    )

    def action_create_vendor_rfqs(self):
        self.ensure_one()

        requisition = self

        if not requisition.vendor_ids:
            raise UserError(_("Please select at least one vendor."))

        if not requisition.line_ids:
            raise UserError(_("Please add products to the requisition."))

        PurchaseOrder = self.env['purchase.order']
        created_orders = PurchaseOrder

        for vendor in requisition.vendor_ids:

            # Skip vendors that already have an active RFQ or PO
            existing = requisition.purchase_ids.filtered(
                lambda po: po.partner_id == vendor
                and po.state != 'cancel'
            )

            if existing:
                continue

            company = requisition.company_id
            vendor_company = vendor.with_company(company)

            fiscal_position = self.env[
                'account.fiscal.position'
            ].with_company(company)._get_fiscal_position(vendor_company)

            # Prepare RFQ lines
            order_lines = []

            for line in requisition.line_ids:
                product = line.product_id

                # Convert requisition quantity to purchase UoM
                quantity = line.product_uom_id._compute_quantity(
                    line.product_qty,
                    product.uom_po_id,
                )

                # Use requisition price, or product cost as fallback
                price = line.price_unit

                if not price:
                    price = product.with_company(company).standard_price
                    price = product.uom_id._compute_price(
                        price,
                        product.uom_po_id,
                    )
                elif line.product_uom_id != product.uom_po_id:
                    price = line.product_uom_id._compute_price(
                        price,
                        product.uom_po_id,
                    )

                # Get supplier taxes and apply fiscal position
                taxes = product.supplier_taxes_id.filtered(
                    lambda tax: tax.company_id == company
                )

                if fiscal_position:
                    taxes = fiscal_position.map_tax(taxes)

                line_vals = line._prepare_purchase_order_line(
                    name=product.display_name,
                    product_qty=quantity,
                    price_unit=price,
                    taxes_ids=taxes.ids,
                )

                order_lines.append(Command.create(line_vals))

            # Prepare RFQ header
            po_vals = {
                'partner_id': vendor.id,
                'company_id': company.id,
                'origin': requisition.name,
                'requisition_id': requisition.id,
                'date_order': fields.Datetime.now(),
                'user_id': requisition.user_id.id or self.env.uid,
                'fiscal_position_id': fiscal_position.id if fiscal_position else False,
                'payment_term_id': vendor_company.property_supplier_payment_term_id.id,
                'notes': requisition.description,
                'x_studio_target_purchase_agreement': True,
                'order_line': order_lines,
            }

            purchase_order = PurchaseOrder.create(po_vals)

            purchase_order.message_post(
                body=_("RFQ created from Purchase Agreement %s", requisition.name)
            )

            created_orders |= purchase_order

        if not created_orders:
            raise UserError(
                _("All selected vendors already have active RFQs.")
            )

        return {
            'type': 'ir.actions.act_window',
            'name': _('Created RFQs'),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', created_orders.ids)],
        }
