from odoo import fields, models, api
from ..bonus_utils import quantity_matches

class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    bonus = fields.Char(string="Bonus", compute="_compute_bonus", store=True)
    bonus_amount = fields.Float(string="Bonus Amount", compute="_compute_bonus_amount", store=True)
    
    
    @api.depends('move_id.sales_bonus', 'product_id.product_tmpl_id', 'quantity',
                 'move_id.partner_id', 'move_id.invoice_date',
                 'move_id.sales_bonus.date_start', 'move_id.sales_bonus.date_end',
                 'move_id.sales_bonus.product_based_ids.bonus',
                 'move_id.sales_bonus.quantity_bonus_ids.bonus',
                 'move_id.sales_bonus.quantity_bonus_ids.operator',
                 'move_id.sales_bonus.quantity_bonus_ids.quantity',
                 'move_id.sales_bonus.quantity_bonus_ids.product_id')
    def _compute_bonus(self):
        for rec in self:
            # Initialize the bonus field to 0
            rec.bonus = '0'

            # Get the related sales.order record from the Many2one field (sales_bonus)
            sales_order = rec.move_id.sales_bonus

            if sales_order:
                # Variable to accumulate the bonus if there are multiple matches
                total_bonus = 0

                # Iterate over the product_based_ids (One2many field linking to product.based.sales.bonus)
                for product_based_bonus in sales_order.product_based_ids:
                    # Check if the product_id in the account.move.line matches the product_id in product.based.sales.bonus
                    if rec.product_id.product_tmpl_id in product_based_bonus.product_id:
                        # If a match is found, accumulate the bonus
                        total_bonus += product_based_bonus.bonus

                # Quantity based exceptions: the condition is checked against
                # the partner's TOTAL quantity of the product during the bonus
                # period. When it matches, its % is added to the product based
                # bonus (both are given).
                for qty_bonus in sales_order.quantity_bonus_ids:
                    if rec.product_id.product_tmpl_id in qty_bonus.product_id \
                            and quantity_matches(
                                qty_bonus.operator, qty_bonus.quantity,
                                rec._get_bonus_period_quantity(sales_order)):
                        total_bonus += qty_bonus.bonus
                        break

                # If at least one match was found, assign the total bonus
                if total_bonus > 0:
                    rec.bonus = str(total_bonus)
                else:
                    # No matching product found, the bonus remains 0
                    rec.bonus = '0'

    def _get_bonus_period_quantity(self, sales_bonus):
        """Total quantity of this line's product invoiced to the line's
        partner within the start/end date of the sales bonus (credit notes
        are subtracted)."""
        self.ensure_one()
        domain = [
            ('move_id.state', '=', 'posted'),
            ('move_id.move_type', 'in', ('out_invoice', 'out_refund')),
            ('move_id.partner_id', '=', self.move_id.partner_id.id),
            ('product_id.product_tmpl_id', '=', self.product_id.product_tmpl_id.id),
            ('display_type', '=', 'product'),
        ]
        if sales_bonus.date_start:
            domain.append(('move_id.invoice_date', '>=', sales_bonus.date_start))
        if sales_bonus.date_end:
            domain.append(('move_id.invoice_date', '<=', sales_bonus.date_end))
        total = 0.0
        for line in self.env['account.move.line'].search(domain):
            sign = -1 if line.move_id.move_type == 'out_refund' else 1
            total += sign * line.product_uom_id._compute_quantity(
                line.quantity, line.product_id.uom_id) if line.product_uom_id else sign * line.quantity
        return total

    @api.depends('bonus', 'price_subtotal')
    def _compute_bonus_amount(self):
        for rec in self:
            try:
                bonus_percentage = float(rec.bonus) / 100 if rec.bonus else 0
                rec.bonus_amount = bonus_percentage * rec.price_subtotal if rec.price_subtotal else 0
            except ValueError:
                rec.bonus_amount = 0