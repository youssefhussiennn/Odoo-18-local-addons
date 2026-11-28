from odoo import api, fields, models


class ModelsVisibilityWizard(models.TransientModel):
    _name = 'user.models.visibility.wizard'
    _description = 'Models Visibility Report Wizard'

    model_ids = fields.Many2many(
        'ir.model', 'uar_wizard_model_rel', 'wizard_id', 'model_id',
        string='Models', domain=[('transient', '=', False)],
        help='Leave empty to print all models.',
    )
    user_ids = fields.Many2many(
        'res.users', 'uar_wizard_user_rel', 'wizard_id', 'user_id',
        string='Users', domain=[('share', '=', False)],
        help='Leave empty to print all internal users.',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        if 'user_ids' in fields_list and ctx.get('active_model') == 'res.users' and ctx.get('active_ids'):
            res['user_ids'] = [(6, 0, ctx['active_ids'])]
        return res

    def action_print(self):
        self.ensure_one()
        return self.env.ref('user_access_report.report_user_models_visibility').report_action(self)
