from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _check_payable_receivable(self):
        # Do nothing – effectively disabling the constraint
        pass
