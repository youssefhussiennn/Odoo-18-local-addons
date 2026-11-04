# -*- coding: utf-8 -*-

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.auth_signup.controllers.main import AuthSignupHome

# Partner details collected on the sign-up form (same ones as the portal "My Account" page).
SIGNUP_TEXT_FIELDS = ('company_name', 'vat', 'phone', 'street', 'street2', 'city', 'zip')

SIGNUP_REQUIRED_FIELDS = (
    'company_name', 'phone', 'zip', 'country_id', 'invoice_sending_method')


class SignupPendingApproval(Exception):
    """ Raised once a held account is created, to show the waiting page instead of logging in. """


class _DryRunDone(Exception):
    """ Raised on purpose inside a savepoint so the test partner is rolled back. """


class SignupModerationHome(AuthSignupHome):

    # ------------------------------------------------------------
    # Extra customer details on the sign-up form
    # ------------------------------------------------------------

    def _signup_invoice_method_field(self):
        """ `invoice_sending_method` only exists when the accounting app is installed. """
        return request.env['res.partner']._fields.get('invoice_sending_method')

    def _signup_field_labels(self):
        return {
            'company_name': _("Company Name"),
            # 'vat': _("VAT Number"),
            'phone': _("Phone"),
            # 'street': _("Street"),
            # 'city': _("City"),
            'zip': _("Zip / Postal Code"),
            'country_id': _("Country"),
            'invoice_sending_method': _("Receive invoices"),
        }

    def get_auth_signup_qcontext(self):
        qcontext = super().get_auth_signup_qcontext()
        # free sign-up only: invited users (token) already have a contact
        qcontext['show_signup_extra'] = not qcontext.get('token')
        # core only copies a whitelist of POST params into qcontext: read ours from the request
        for fname in SIGNUP_TEXT_FIELDS:
            qcontext[fname] = request.params.get(fname) or ''
        # `zip` is a Python builtin: QWeb would print "<class 'zip'>" for it
        qcontext['zip_code'] = qcontext.pop('zip', '')
        qcontext['countries'] = request.env['res.country'].sudo().search([])
        qcontext['country_id'] = request.params.get('country_id') or ''
        method_field = self._signup_invoice_method_field()
        qcontext['invoice_sending_methods'] = (
            method_field._description_selection(request.env) if method_field else [])
        qcontext['invoice_sending_method'] = request.params.get('invoice_sending_method') or 'email'
        return qcontext

    def _signup_extra_values(self, params):
        """ Partner values typed in the sign-up form, cleaned up. """
        values = {fname: (params.get(fname) or '').strip() for fname in SIGNUP_TEXT_FIELDS}
        country = str(params.get('country_id') or '').strip()
        values['country_id'] = int(country) if country.isdigit() else False
        method_field = self._signup_invoice_method_field()
        method = params.get('invoice_sending_method')
        if method_field and method in dict(method_field._description_selection(request.env)):
            values['invoice_sending_method'] = method
        return values

    def _check_signup_extra_values(self, params):
        values = self._signup_extra_values(params)
        if values['country_id'] and not request.env['res.country'].sudo().browse(values['country_id']).exists():
            values['country_id'] = False
        labels = self._signup_field_labels()
        method_needed = self._signup_invoice_method_field() is not None
        missing = [
            label for fname, label in labels.items()
            if (fname != 'invoice_sending_method' or method_needed) and not values.get(fname)
        ]
        if missing:
            raise UserError(_("Please fill in all the required fields: %s", ', '.join(missing)))
        # Run the partner constraints (VAT number, ...) now, on a throw-away partner, so a
        # bad value shows as a form error instead of leaving a half-created account behind.
        try:
            with request.env.cr.savepoint():
                request.env['res.partner'].sudo().create(dict(
                    values,
                    name=(params.get('name') or '').strip() or labels['company_name'],
                    email=(params.get('login') or '').strip() or False,
                ))
                raise _DryRunDone()
        except _DryRunDone:
            pass

    def do_signup(self, qcontext):
        if not qcontext.get('token'):
            self._check_signup_extra_values(request.params)
        return super().do_signup(qcontext)

    @http.route()
    def web_auth_signup(self, *args, **kw):
        try:
            return super().web_auth_signup(*args, **kw)
        except SignupPendingApproval:
            qcontext = self.get_auth_signup_qcontext()
            response = request.render('website_signup_moderation.signup_pending', qcontext)
            response.headers['X-Frame-Options'] = 'SAMEORIGIN'
            response.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
            return response

    def _signup_with_values(self, token, values):
        if not token:
            values.update({k: v for k, v in self._signup_extra_values(request.params).items() if v})
        User = request.env['res.users'].sudo()
        if token or not User._signup_approval_needed(values.get('login')):
            return super()._signup_with_values(token, values)
        # create the (archived) account, but don't sign it in
        User.signup(values, token)
        raise SignupPendingApproval()

    @http.route()
    def web_login(self, *args, **kw):
        response = super().web_login(*args, **kw)
        login = request.params.get('login')
        qcontext = getattr(response, 'qcontext', None)
        if (request.httprequest.method == 'POST' and login and not request.session.uid
                and qcontext and qcontext.get('error')):
            User = request.env['res.users'].sudo().with_context(active_test=False)
            state = User.search(User._get_login_domain(login), limit=1).signup_approval_state
            if state == 'pending':
                qcontext['error'] = _("Your account is waiting for approval. We'll email you as soon as you can sign in.")
            elif state == 'rejected':
                qcontext['error'] = _("Your sign-up was not approved.")
        return response
