# -*- coding: utf-8 -*-
from odoo import fields


def find_bonus(bonus_values, partner_id, product_tmpl_id, invoice_date):
    """Return the bonus % valid for the partner/product on the invoice date,
    or None when no bonus applies."""
    invoice_date = fields.Date.to_date(invoice_date)
    if not invoice_date:
        return None
    for value in bonus_values:
        if value['partner_id'] != partner_id \
                or value['product_id'] != product_tmpl_id:
            continue
        start = fields.Date.to_date(value['date_start'])
        end = fields.Date.to_date(value['date_end'])
        if start and end and start <= invoice_date <= end:
            return value['bonus']
    return None
