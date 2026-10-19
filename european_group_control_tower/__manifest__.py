{
    "name": "European Group Control Tower",
    "version": "18.0.2.0.0",
    "category": "Inventory/Purchase",
    "summary": "Dashboard and shipment tracking on top of Purchase, Accounting and Contacts.",
    "description": """
European Group | Control Tower
===============================
A dashboard (React, embedded as a client action) on top of Odoo's own data:

* Purchase orders come from Purchase (purchase.order) - they can not be created or edited here.
* Suppliers are Contacts (res.partner).
* Payments come from Accounting: vendor bills linked to the PO and the payments reconciled with them.
* Shipment tracking (booking, BL, container, vessel, ETD/ETA, customs, ACID) and the shipping-document
  checklist are entered here and stored in Odoo (egct.shipment / egct.document).
""",
    "author": "Youssef Hussien",
    "license": "LGPL-3",
    "depends": ["base", "web", "purchase", "account"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/egct_views.xml",
        "views/purchase_order_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "european_group_control_tower/static/src/js/**/*",
            "european_group_control_tower/static/src/scss/**/*",
        ],
    },
    "post_init_hook": "post_init_hook",
    "application": True,
    "installable": True,
    "auto_install": False,
}
