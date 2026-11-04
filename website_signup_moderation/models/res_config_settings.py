# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    website_signup_approval = fields.Boolean(
        related='website_id.signup_approval', readonly=False)
    website_signup_trusted_domains = fields.Char(
        related='website_id.signup_trusted_domains', readonly=False)
