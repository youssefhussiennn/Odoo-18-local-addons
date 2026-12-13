
from odoo import fields, models, api
from odoo.exceptions import ValidationError
from ..bonus_utils import quantity_matches

EXCLUDED_COMMISSION_TYPES = [
    'بونص عملاء',
    'عينات تجارب -ق تجارى',
    'عينات تجارب - ق مزارع',
    'عينات تجارب تحليل',
    'عينات تجارب - ق بذرة',
]


class SalesBonus(models.Model):
    """Creating sales Bonus model."""
    _name = "sales.bonus"
    _description = "Sales Bonus"

    name = fields.Char(string="Bonus Name", help="Name of the Bonus")
    partner_id = fields.Many2many('res.partner', string='Partner',
                                        help="Partner")
    bonus_type = fields.Selection(
        string="Bonus Type", 
        selection=[('product_based', 'Product Based'),], help="Type of Bonus")
    
    std_bonus_perc = fields.Float(string='Standard Bonus Percentage',
                                       help="Standard Bonus type")
    product_based_ids = fields.One2many(
        "product.based.sales.bonus", 'sale_bonus_id',
        string='Sales Bonus Exceptions',
        help="Product based sales Bonus", copy=True)
    quantity_bonus_ids = fields.One2many(
        "quantity.based.sales.bonus", 'sale_bonus_id',
        string='Quantity Based Exceptions',
        help="Bonus % given when the partner's total purchased quantity of "
             "the product during the bonus period satisfies the condition. "
             "It is given in addition to the product based bonus of that "
             "product.", copy=True)
    date = fields.Date(string="Date", help="Date")
    description = fields.Char(string="Description", help="Description")
    bonus_amount = fields.Float(string="Bonus Amount",
                                     help="Bonus amount")
    sale_order_id = fields.Many2one('sale.order', help="Sale order",
                                    string='Sale Order')
    date_start = fields.Date(string="Start Date")
    date_end = fields.Date(string="End Date")

    def _get_period_quantity(self, partner_id, product_tmpl_id):
        """Total quantity of the product the partner was invoiced during the
        period (start/end date) of this bonus configuration. Credit notes
        are already negative in the invoice analysis."""
        self.ensure_one()
        report = self.env['account.invoice.report']
        domain = [
            ('partner_id', '=', partner_id),
            ('product_id.product_tmpl_id', '=', product_tmpl_id),
        ]
        if self.date_start:
            domain.append(('invoice_date', '>=', self.date_start))
        if self.date_end:
            domain.append(('invoice_date', '<=', self.date_end))
        if 'commission_type' in report._fields:
            domain.append(('commission_type', 'not in', EXCLUDED_COMMISSION_TYPES))
        return sum(report.search(domain).mapped('quantity'))

    def _get_quantity_bonus_entries(self, partner_id, template_ids, cache=None):
        """Quantity based exceptions satisfied by the partner for the given
        product templates, as ``bonus_values`` entries. The condition is
        checked against the partner's TOTAL quantity of the product during the
        bonus period, not against a single invoice line."""
        self.ensure_one()
        cache = {} if cache is None else cache
        entries = []
        for rule in self.quantity_bonus_ids:
            for tmpl in rule.product_id:
                if tmpl.id not in template_ids:
                    continue
                key = (self.id, partner_id, tmpl.id)
                if key not in cache:
                    cache[key] = self._get_period_quantity(partner_id, tmpl.id)
                if quantity_matches(rule.operator, rule.quantity, cache[key]):
                    entries.append({
                        'partner_id': partner_id,
                        'product_id': tmpl.id,
                        'bonus': rule.bonus,
                        'operator': rule.operator,
                        'quantity': rule.quantity,
                        'total_quantity': cache[key],
                        'date_start': self.date_start,
                        'date_end': self.date_end,
                    })
        return entries


class ProductBasedSalesBonus(models.Model):
    """Creating product based sales Bonus model."""
    _name = "product.based.sales.bonus"
    _description = " Product Based Sales Bonus"

    sale_bonus_id = fields.Many2one("sales.bonus",
                                         help="Sales Bonus",
                                         string='Sale Bonus')
    product_id = fields.Many2many('product.template', string='Product',
                                 help="Product", copy=True)
    # product_category_id = fields.Many2one(
    #     related='product_id.categ_id', 
    #     string='Product Category', 
    #     store=True, 
    #     help="Category of the Product")
    
    bonus = fields.Float(string='Bonus %', help="Bonus %", copy=True)


QUANTITY_OPERATORS = [
    ('=', 'Equals (=)'),
    ('>', 'Greater than (>)'),
    ('>=', 'Greater than or equal (>=)'),
    # ('<', 'Less than (<)'),
    # ('<=', 'Less than or equal (<=)'),
]


class QuantityBasedSalesBonus(models.Model):
    """Quantity conditional exceptions of a sales bonus."""
    _name = "quantity.based.sales.bonus"
    _description = "Quantity Based Sales Bonus"
    _order = "sale_bonus_id, id"

    sale_bonus_id = fields.Many2one("sales.bonus", string='Sale Bonus',
                                    ondelete='cascade')
    product_id = fields.Many2many('product.template',
                                  'quantity_bonus_product_tmpl_rel',
                                  'quantity_bonus_id', 'product_tmpl_id',
                                  string='Product', copy=True)
    operator = fields.Selection(QUANTITY_OPERATORS, string='Condition',
                                required=True, default='>=', copy=True)
    quantity = fields.Float(string='Quantity', copy=True,
                            help="Compared with the TOTAL quantity of the product the "
                                 "partner purchased during the start/end "
                                 "date of the bonus. When it matches, this "
                                 "bonus % is given in addition to the "
                                 "product based exception of that product.")
    bonus = fields.Float(string='Bonus %', copy=True)
