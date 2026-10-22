from odoo import models, fields, api, _
from urllib.parse import urljoin
# from odoo.tools import slugify
from odoo.exceptions import UserError
import xlwt
import base64
import io
from datetime import datetime
import platform


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def _check_unique_vendor_per_agreement(self, partner_id, requisition_id, exclude_ids=()):
        if partner_id and requisition_id:
            domain = [('requisition_id', '=', requisition_id), ('partner_id', '=', partner_id)]
            if exclude_ids:
                domain.append(('id', 'not in', list(exclude_ids)))
            if self.env['purchase.order'].search_count(domain):
                raise UserError(_('RFQ is available for this purchase agreement for the same vendor'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_unique_vendor_per_agreement(vals.get('partner_id'), vals.get('requisition_id'))
        return super().create(vals_list)

    def write(self, vals):
        # Only validate when the vendor or the agreement actually changes, and always
        # fall through to super() so every other change is saved.
        if 'partner_id' in vals or 'requisition_id' in vals:
            for order in self:
                self._check_unique_vendor_per_agreement(
                    vals.get('partner_id', order.partner_id.id),
                    vals.get('requisition_id', order.requisition_id.id),
                    exclude_ids=order.ids,
                )
        return super().write(vals)


class PurchaseRequisition(models.Model):
    _inherit = 'purchase.requisition'

    print_url = fields.Char("Print link", compute="_compute_url")

    def _compute_url(self):
        """ Computes a public URL for the purchase comparison """
        base_url = '/' if self.env.context.get('relative_url') else self.env['ir.config_parameter'].get_param(
            'web.base.url')
        # for record in self:
        #     record.print_url = urljoin(base_url, "purchase_comparison_chart/purchase_comparison/%s" % (slugify(record)))

    def show_terms_condition(self, value1, value2):
        if value1 and value2:
            va = str(value1).strip()
            terms_condition = self.env['purchase.order'].search(
                [('requisition_id', '=', self.id), ('partner_id', '=', int(va))])
            if terms_condition:
                return terms_condition.notes
            else:
                return None

    def purchase_comparison(self):
        """ Open the website page with the purchase comparison form """
        self.ensure_one()
        if self.order_count == 0:
            raise UserError(_('No RFQ available for the Purchase agreement. Please add some RFQ to compare'))
        return {
            'type': 'ir.actions.act_url',
            'name': "Purchase Comparison Chart",
            'target': 'self',
            'url': self.with_context(relative_url=True).print_url
        }

    def print_xl(self):
        """Excel purchase comparison: one row per agreement line, product specs
        (same fields the vendor portal shows) and one price column per RFQ/vendor."""
        self.ensure_one()
        purchase_orders = self.env['purchase.order'].search([('requisition_id', '=', self.id)])

        style0 = xlwt.easyxf('font: name Times New Roman bold on;align: horiz center, wrap on;', num_format_str='#,##0.00')
        style3 = xlwt.easyxf('font: name Times New Roman bold on; align: horiz center, wrap on, rotation 90;', num_format_str='#,##0.00')
        style1 = xlwt.easyxf('font: name Times New Roman, bold on, height 250; pattern: pattern solid, fore_colour light_green; '
                             'align: horiz center, wrap on;', num_format_str='#,##0.00')

        # (header, getter(line) -> value). Product spec columns use the fields the
        # vendor portal displays: preq_* on the requisition line, product_weight.
        p_uom_labels = dict(self.env['purchase.requisition.line']._fields['preq_p_uom']
                            ._description_selection(self.env))
        columns = [
            ('Internal Reference', lambda l: l.product_id.default_code or ''),
            ('Product', lambda l: l.product_id.name or ''),             # merged over 3 cells
            ('Package', lambda l: ', '.join(l.product_id.product_template_variant_value_ids.mapped('name'))),
            ('Sub-category', lambda l: l.preq_sub_category_id.display_name or ''),
            ('Composition', lambda l: l.preq_composition or ''),
            ('Color', lambda l: l.preq_color or ''),
            ('Formulation', lambda l: l.preq_formulation or ''),
            ('Suggested Additions', lambda l: l.preq_suggested_additions or ''),
            ('P_UOM', lambda l: p_uom_labels.get(l.preq_p_uom, '') if l.preq_p_uom else ''),
            ('Unit Weight (kg)', lambda l: l.product_weight),
            ('QTY', lambda l: l.purchase_qty),
            ('Unit', lambda l: l.purchase_unit or ''),
            ('Qty On Hand', lambda l: l.qty_on_hand_punit),
            ('Ordered Qty', lambda l: l.product_id.purchase_order_qty),
            ('Available Qty', lambda l: l.product_id.purchase_order_qty + l.qty_on_hand_punit),
            ('Last Purchase Price', lambda l: l.last_purchase_price_punit),
        ]
        header_row, first_data_row = 8, 9
        workbook = xlwt.Workbook()
        sheet = workbook.add_sheet(self.name)

        # Column positions: "Product" spans 3 columns (1-3), so everything after shifts by 2.
        col_of = {}
        col = 0
        for idx, (header, _getter) in enumerate(columns):
            col_of[idx] = col
            col += 3 if header == 'Product' else 1
        average_col = col
        vendor_col0 = col + 1

        sheet.write_merge(2, 2, 0, 4, 'PURCHASE  COMPARISON', style1)
        sheet.write(3, 1, 'PRC No', style0)
        sheet.write(3, 2, self.name, style0)
        sheet.write(4, 1, 'Date', style0)
        sheet.write(4, 2, self.date_start.strftime('%m-%d-%Y') if self.date_start else '', style0)

        # Header
        for idx, (header, _getter) in enumerate(columns):
            c = col_of[idx]
            if header == 'Product':
                sheet.write_merge(header_row, header_row, c, c + 2, header, style1)
            else:
                sheet.write(header_row, c, header, style1)
        sheet.write(header_row, average_col, 'Average', style1)

        # Vendor columns: partner name (rotated) above, payment term in header row
        for i, order in enumerate(purchase_orders):
            sheet.write(header_row - 1, vendor_col0 + i, order.partner_id.name or '', style3)
            sheet.write(header_row, vendor_col0 + i, order.vendor_payment_terms or '', style0)

        # Body
        for j, line in enumerate(self.line_ids):
            row = first_data_row + j
            for idx, (header, getter) in enumerate(columns):
                c = col_of[idx]
                value = getter(line)
                if header == 'Product':
                    sheet.write_merge(row, row, c, c + 2, value, style0)
                else:
                    sheet.write(row, c, value, style0)

            prices = []
            for i, order in enumerate(purchase_orders):
                match = order.order_line.filtered(lambda ol: ol.product_id.id == line.product_id.id)
                price = match[0].x_price_unit if match else 0.0   # vendor "Price / Unit"
                if price and price > 0:
                    prices.append(price)
                    sheet.write(row, vendor_col0 + i, price, style0)
                else:
                    sheet.write(row, vendor_col0 + i, '', style0)
            if prices:
                sheet.write(row, average_col, sum(prices) / len(prices), style0)

        buf = io.BytesIO()
        workbook.save(buf)
        attach_id = self.env['report.wizard'].create({
            'attachment': base64.b64encode(buf.getvalue()),
            'attach_name': 'Purchase Comparison Chart.xls',
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Report'),
            'res_model': 'report.wizard',
            'res_id': attach_id.id,
            'view_mode': 'form',
            'target': 'new',
        }


class PaymentWizard(models.TransientModel):
    _name = 'report.wizard'
    _description = 'Report Details'

    attachment = fields.Binary('Excel Report File', nodrop=True, readonly=True)
    attach_name = fields.Char('Attachment Name')
