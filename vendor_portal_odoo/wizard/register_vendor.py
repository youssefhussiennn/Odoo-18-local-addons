# -*- coding: utf-8 -*-

from odoo import fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools import email_normalize


class RegisterVendor(models.TransientModel):
    _name = 'register.vendor'
    _description = 'Register Vendors'

    delivery_method = fields.Selection(
        [
            ('email', 'Send the invitation by email'),
            ('link', 'Copy the invitation link'),
        ],
        string='Invitation Delivery',
        default='email',
        required=True,
        help="Email: Odoo emails the invitation directly to the vendor.\n"
             "Link: Odoo generates the link so you can copy it and send it "
             "yourself (WhatsApp, chat, ...).",
    )

    invitation_url = fields.Char(
        string='Portal Invitation Link',
        readonly=True,
        copy=False,
    )

    def default_is_registered(self):
        if self.env.context.get('active_model') == 'res.partner':
            partner_id = self.env.context.get('active_id')
            user = self.env['res.users'].sudo().search([
                ('partner_id', '=', partner_id),
            ], limit=1)
            return bool(user)

        return False

    is_registered = fields.Boolean(
        string='Already Registered',
        default=default_is_registered,
        readonly=True,
    )

    def _get_active_vendor(self):
        if self.env.context.get('active_model') != 'res.partner':
            raise ValidationError(
                _("Please open this wizard from a vendor contact.")
            )

        partner = self.env['res.partner'].browse(
            self.env.context.get('active_id')
        ).exists()

        if not partner:
            raise ValidationError(
                _("The vendor contact could not be found.")
            )

        if not partner.email:
            raise ValidationError(
                _("Provide an email address for the vendor.")
            )

        return partner

    def _generate_invitation_url(self, user):
        """Prepare a reset/signup token and return its URL."""
        partner = user.partner_id.sudo()
        partner.signup_prepare(signup_type='reset')

        invitation_url = partner.with_context(
            signup_force_type_in_url='reset'
        )._get_signup_url()

        if not invitation_url:
            raise ValidationError(
                _("Odoo could not generate the vendor invitation link.")
            )

        return invitation_url

    def _deliver_invitation(self, user, partner):
        """Deliver the invitation according to the chosen method."""
        self.ensure_one()

        if self.delivery_method == 'email':
            # First invitation -> "set your password" email,
            # otherwise -> "reset your password" email.
            first_time = not user.sudo().login_date
            user.sudo().with_context(
                create_user=first_time
            ).action_reset_password()

            partner.sudo().write({'is_registered': True})
            self.is_registered = True

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Invitation sent"),
                    'message': _(
                        "The portal invitation was emailed to %s.",
                        partner.email),
                    'type': 'success',
                    'sticky': False,
                    'next': {'type': 'ir.actions.act_window_close'},
                },
            }

        # delivery_method == 'link'
        invitation_url = self._generate_invitation_url(user)

        partner.sudo().write({'is_registered': True})
        self.is_registered = True

        self.write({'invitation_url': invitation_url})

        return {
            'type': 'ir.actions.act_window',
            'name': _('Vendor Portal Account'),
            'res_model': 'register.vendor',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    def action_create_user_portal(self):
        self.ensure_one()
        partner = self._get_active_vendor()

        email = email_normalize(partner.email)
        if not email:
            raise ValidationError(
                _("Please provide a valid email address for the vendor.")
            )

        Users = self.env['res.users'].sudo()

        # Reuse a user already linked to this vendor, if one exists.
        user = Users.search([
            ('partner_id', '=', partner.id),
        ], limit=1)

        if not user:
            # Prevent a duplicate login belonging to another user.
            existing_login = Users.search([
                ('login', '=ilike', email),
            ], limit=1)

            if existing_login:
                raise ValidationError(_(
                    "The email address %(email)s is already used "
                    "by another user. Please check the existing account."
                ) % {'email': email})

            user = Users.with_context(
                no_reset_password=True
            )._create_user_from_template({
                'name': partner.name,
                'email': email,
                'login': email,
                'partner_id': partner.id,
                'company_id': self.env.company.id,
                'company_ids': [(6, 0, [self.env.company.id])],
                'active': True,
            })

        if not user:
            raise ValidationError(
                _("Odoo could not create the vendor portal user.")
            )

        # Ensure the user has portal access.
        portal_group = self.env.ref('base.group_portal')
        if portal_group not in user.groups_id:
            user.write({
                'groups_id': [(4, portal_group.id)],
            })

        return self._deliver_invitation(user, partner)

    def send_password_reset_portal(self):
        self.ensure_one()
        partner = self._get_active_vendor()

        user = self.env['res.users'].sudo().search([
            ('partner_id', '=', partner.id),
        ], limit=1)

        if not user:
            raise ValidationError(_(
                "This vendor does not have a user account yet. "
                "Create the portal user first."
            ))

        return self._deliver_invitation(user, partner)
