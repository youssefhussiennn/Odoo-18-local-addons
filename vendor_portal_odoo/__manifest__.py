# -*- coding: utf-8 -*-

{
    'name': 'Odoo Vendor Portal',
    'version': '18.0.1.0.0',
    'category': 'Purchases',
    'summary': """Vendor Portal Management""",
    'description': """This module allows you to send RFQs to your vendors and manage their responses through a dedicated portal. 
    Vendors can view and respond to RFQs, while you can track and manage all interactions in one place.""",
    'author': 'Youssef Hussien',
    'website': "",
    'maintainer': 'Youssef Hussien',
    'depends': ['website', 'purchase', 'portal', 'contacts', 'stock',
                'product_new_fields','purchase_product_specs', 'purchase_requisition'], 
    'data': [
        # 'security/vendor_rfq_security.xml',
        'security/ir.model.access.csv',
        'wizard/register_vendor_views.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
        'views/purchase_order_views.xml',
        'views/portal_rfq_templates.xml',
    ],
    'images': ['static/description/banner.png'],
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
