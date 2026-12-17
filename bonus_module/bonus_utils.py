# -*- coding: utf-8 -*-
import operator as _op

from odoo import fields # pyright: ignore[reportMissingImports]

QUANTITY_OPERATORS = {
    '=': _op.eq,
    '>': _op.gt,
    '>=': _op.ge,
    '<': _op.lt,
    '<=': _op.le,
}


def quantity_matches(operator, rule_quantity, quantity):
    """True when ``quantity <operator> rule_quantity`` holds."""
    func = QUANTITY_OPERATORS.get(operator)
    if not func:
        return False
    return func(round(quantity or 0.0, 6), round(rule_quantity or 0.0, 6))


def find_bonus(bonus_values, partner_id, product_tmpl_id, invoice_date):
    """Return the bonus % valid for the partner/product on the invoice date,
    or None when no bonus applies.

    The product based bonus and the quantity based bonus are cumulative:
    ``bonus_values`` only holds quantity based entries (the ones with an
    ``operator``) when the partner's total quantity of the period satisfied
    the condition, and their % is added to the product based %."""
    invoice_date = fields.Date.to_date(invoice_date)
    if not invoice_date:
        return None
    standard = None
    quantity_bonus = None
    for value in bonus_values:
        if value['partner_id'] != partner_id \
                or value['product_id'] != product_tmpl_id:
            continue
        start = fields.Date.to_date(value['date_start'])
        end = fields.Date.to_date(value['date_end'])
        if not (start and end and start <= invoice_date <= end):
            continue
        if value.get('operator'):
            if quantity_bonus is None:
                quantity_bonus = value['bonus']
        elif standard is None:
            standard = value['bonus']
    if standard is None and quantity_bonus is None:
        return None
    return (standard or 0.0) + (quantity_bonus or 0.0)
