# -*- coding: utf-8 -*-
# from odoo import models


# class PurchaseRequisition(models.Model):
#     _inherit = 'purchase.requisition'

#     def _prepare_purchase_order(self, picking_type_id=False, group_id=False, company_id=False, origin=False):
#         vals = super()._prepare_purchase_order(
#             picking_type_id=picking_type_id,
#             group_id=group_id,
#             company_id=company_id,
#             origin=origin,
#         )
#         vals['x_studio_target_purchase_agreement'] = True
#         return vals