# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

APPROVER_GROUP = 'website_signup_moderation.group_signup_approver'
ACTIVITY_TYPE = 'website_signup_moderation.mail_activity_signup_approval'


class ResUsers(models.Model):
    _inherit = 'res.users'

    signup_approval_state = fields.Selection(
        [('pending', 'Waiting for Approval'), ('approved', 'Approved'), ('rejected', 'Rejected')],
        string='Sign-up Approval', copy=False, index=True, readonly=True,
        help="Set on accounts created through the website sign-up form while approval is switched on.")
    signup_reject_reason = fields.Text(string='Rejection Reason', copy=False, readonly=True)

    # ------------------------------------------------------------
    # Sign-up
    # ------------------------------------------------------------

    @api.model
    def _signup_approval_needed(self, email):
        website = self.env['website'].sudo().get_current_website()
        return bool(website) and website._signup_needs_approval(email)

    @api.model
    def _signup_prepare_company_values(self, values):
        """ Free sign-up with a company name: the portal user's own contact becomes the
        company (a vendor, supplier rank 1), named after the company. The person who typed
        the form is kept apart as a contact person, see `_signup_create_contact_person`.
        Changes `values` in place and returns the person's details, or None without company. """
        company_name = (values.pop('company_name', None) or '').strip()
        if not company_name:
            return None
        person = {
            'name': values.get('name'),
            'email': values.get('email') or values.get('login'),
            'phone': values.get('phone'),
        }
        values['name'] = company_name
        values['is_company'] = True
        if 'supplier_rank' in self.env['res.partner']._fields:
            values['supplier_rank'] = 1
        # custom flag from another module: marks the contact as a registered portal vendor
        if 'is_registered' in self.env['res.partner']._fields:
            values['is_registered'] = True
        return person

    def _signup_create_contact_person(self, person):
        self.ensure_one()
        self.env['res.partner'].sudo().create({
            'name': person['name'] or self.name,
            'parent_id': self.partner_id.id,
            'type': 'contact',
            'email': person['email'],
            'phone': person['phone'],
        })

    @api.model
    def _signup_create_user(self, values):
        # only free sign-ups are moderated: an invitation carries a partner_id
        uninvited = 'partner_id' not in values
        person = None
        if uninvited:
            values = dict(values)
            person = self._signup_prepare_company_values(values)
        email = values.get('email') or values.get('login')
        hold = uninvited and self._signup_approval_needed(email)
        user = super()._signup_create_user(values)
        if person:
            user._signup_create_contact_person(person)
        if hold:
            user._signup_hold()
        elif uninvited and self.env['website'].sudo().get_current_website().signup_approval:
            # trusted domain: approved straight away, kept in the list for the record
            user.signup_approval_state = 'approved'
        return user

    def _signup_hold(self):
        self.write({'active': False, 'signup_approval_state': 'pending'})
        approvers = self.env.ref(APPROVER_GROUP).sudo().users.filtered(
            lambda u: u.active and not u.share)
        website = self.env['website'].sudo().get_current_website()
        for user in self:
            for approver in approvers:
                user.partner_id.sudo().activity_schedule(
                    ACTIVITY_TYPE,
                    user_id=approver.id,
                    summary=_('Approve sign-up of %s', user.name),
                    note=_('%(name)s (%(email)s) signed up on %(website)s. '
                           'Approve or reject the account in Website > Signup Requests.',
                           name=user.name, email=user.email or user.login, website=website.name),
                )

    # ------------------------------------------------------------
    # Approve / reject
    # ------------------------------------------------------------

    def _check_signup_approver(self):
        if not self.env.su and not self.env.user.has_group(APPROVER_GROUP):
            raise AccessError(_("Only Signup Approvers can approve or reject sign-ups."))

    def action_signup_approve(self):
        self._check_signup_approver()
        users = self.sudo().filtered(lambda u: u.signup_approval_state in ('pending', 'rejected'))
        if not users:
            return True
        users.write({'active': True, 'signup_approval_state': 'approved', 'signup_reject_reason': False})
        template = self.env.ref('website_signup_moderation.mail_template_signup_approved', raise_if_not_found=False)
        for user in users:
            if template and user.email:
                template.sudo().send_mail(user.id)
        users.partner_id.activity_feedback(
            [ACTIVITY_TYPE], feedback=_('Sign-up approved by %s.', self.env.user.name))
        return True

    def action_signup_reject(self):
        self._check_signup_approver()
        users = self.filtered(lambda u: u.signup_approval_state == 'pending')
        return {
            'name': _('Reject Sign-up'),
            'type': 'ir.actions.act_window',
            'res_model': 'signup.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_user_ids': users.ids},
        }

    def _signup_reject(self, reason):
        self._check_signup_approver()
        users = self.sudo().filtered(lambda u: u.signup_approval_state == 'pending')
        if not users:
            return True
        users.write({'signup_approval_state': 'rejected', 'signup_reject_reason': reason})
        template = self.env.ref('website_signup_moderation.mail_template_signup_rejected', raise_if_not_found=False)
        for user in users:
            if template and user.email:
                template.sudo().send_mail(user.id)
        users.partner_id.activity_feedback(
            [ACTIVITY_TYPE], feedback=_('Sign-up rejected by %(user)s: %(reason)s',
                                        user=self.env.user.name, reason=reason))
        return True
