# -*- coding: utf-8 -*-

from odoo import fields, models


class SignupRejectWizard(models.TransientModel):
    _name = 'signup.reject.wizard'
    _description = 'Reject Website Sign-up'

    user_ids = fields.Many2many(
        'res.users', string='Accounts', context={'active_test': False}, required=True,
        domain=[('signup_approval_state', '=', 'pending')])
    reason = fields.Text(
        string='Reason', required=True,
        help="Sent to the person in the rejection email and kept on the account.")

    def action_reject(self):
        self.ensure_one()
        self.user_ids._signup_reject(self.reason)
        return {'type': 'ir.actions.act_window_close'}
