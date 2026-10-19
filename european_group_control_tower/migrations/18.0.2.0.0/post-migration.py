from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Create a tracking record for every already-confirmed purchase order."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    orders = env['purchase.order'].with_context(active_test=False).search([('state', 'in', ('purchase', 'done'))])
    env['egct.shipment']._ensure_for_orders(orders)
