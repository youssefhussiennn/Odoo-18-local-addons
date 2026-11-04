# -*- coding: utf-8 -*-
import re

from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    signup_approval = fields.Boolean(
        string='Approve New Sign-ups',
        help="Accounts created through the sign-up form stay archived until an approver accepts them.")
    signup_trusted_domains = fields.Char(
        string='Trusted Email Domains',
        help="Comma-separated email domains (e.g. acme.com, partner.org) whose sign-ups are approved right away.")

    def _signup_trusted_domain_list(self):
        self.ensure_one()
        return {
            part.strip().lstrip('@').lower()
            for part in re.split(r'[,;\s]+', self.signup_trusted_domains or '')
            if part.strip().lstrip('@')
        }

    def _signup_needs_approval(self, email):
        """ True when a free sign-up with this email must wait for an approver. """
        self.ensure_one()
        if not self.signup_approval:
            return False
        email = (email or '').strip().lower()
        if '@' not in email:
            return True
        return email.rpartition('@')[2] not in self._signup_trusted_domain_list()
