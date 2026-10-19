def post_init_hook(env):
    """Give every already confirmed purchase order its tracking record."""
    orders = env['purchase.order'].sudo().search([('state', 'in', ('purchase', 'done'))])
    env['egct.shipment']._ensure_for_orders(orders)
