# -*- coding: utf-8 -*-
from odoo import http
from odoo.exceptions import AccessDenied, AccessError
from odoo.tests import HttpCase, tagged

ACTIVITY_TYPE = 'website_signup_moderation.mail_activity_signup_approval'
PASSWORD = 'Visitor-pass-42'


@tagged('post_install', '-at_install')
class TestSignupModeration(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.websites = cls.env['website'].search([])
        cls.websites.write({
            'auth_signup_uninvited': 'b2c',
            'signup_approval': True,
            'signup_trusted_domains': 'acme.com, @Partner.org',
        })
        cls.admin = cls.env.ref('base.user_admin')

    def _signup(self, login, name='Jane Visitor', token=None):
        self.env['res.users'].sudo().signup({'login': login, 'name': name, 'password': PASSWORD}, token)
        return self.env['res.users'].with_context(active_test=False).search([('login', '=', login)])

    def _form_data(self, login, **extra):
        country = self.env.ref('base.us')
        data = {
            'login': login,
            'name': 'Web Visitor',
            'password': PASSWORD,
            'confirm_password': PASSWORD,
            'company_name': 'Visitor Trading',
            'vat': 'BE0477472701',
            'phone': '+1 555 0100',
            'street': '1 Main Street',
            'street2': '',
            'city': 'Springfield',
            'zip': '12345',
            'country_id': str(country.id),
            'csrf_token': http.Request.csrf_token(self),
        }
        if 'invoice_sending_method' in self.env['res.partner']._fields:
            data['invoice_sending_method'] = 'email'
        data.update(extra)
        return data

    def _mails(self, user):
        return self.env['mail.mail'].search([('model', '=', 'res.users'), ('res_id', '=', user.id)])

    def _approval_activities(self, user):
        return self.env['mail.activity'].search([
            ('res_model', '=', 'res.partner'), ('res_id', '=', user.partner_id.id),
            ('activity_type_id', '=', self.env.ref(ACTIVITY_TYPE).id),
        ])

    def test_free_signup_waits_for_approval(self):
        user = self._signup('jane@example.com')
        self.assertEqual(user.signup_approval_state, 'pending')
        self.assertFalse(user.active)
        self.assertIn(self.admin, self._approval_activities(user).user_id)
        with self.assertRaises(AccessDenied):
            self.authenticate('jane@example.com', PASSWORD)

        user.with_user(self.admin).action_signup_approve()
        self.assertTrue(user.active)
        self.assertEqual(user.signup_approval_state, 'approved')
        mail = self._mails(user)
        self.assertEqual(len(mail), 1)
        self.assertIn('approved', mail.subject)
        # Odoo turns the template's email_to into the matching partner when it can
        self.assertTrue(user.partner_id in mail.recipient_ids or 'jane@example.com' in (mail.email_to or ''))
        self.assertFalse(self._approval_activities(user), "the approval activity is marked done")
        self.authenticate('jane@example.com', PASSWORD)
        self.assertEqual(self.session['uid'], user.id)

    def test_trusted_domain_is_approved_at_once(self):
        for login in ('bob@acme.com', 'eve@partner.org', 'Max@ACME.com'):
            with self.subTest(login=login):
                user = self._signup(login)
                self.assertTrue(user.active)
                self.assertEqual(user.signup_approval_state, 'approved')
                self.assertFalse(self._approval_activities(user))
        # a subdomain or a look-alike is not trusted
        self.assertEqual(self._signup('kim@mail.acme.com').signup_approval_state, 'pending')
        self.assertEqual(self._signup('lee@notacme.com').signup_approval_state, 'pending')

    def test_setting_off_keeps_core_behaviour(self):
        self.websites.write({'signup_approval': False})
        user = self._signup('free@example.com')
        self.assertTrue(user.active)
        self.assertFalse(user.signup_approval_state)
        self.authenticate('free@example.com', PASSWORD)
        self.assertEqual(self.session['uid'], user.id)

    def test_invited_signup_is_not_held(self):
        partner = self.env['res.partner'].create({'name': 'Invited Ian', 'email': 'ian@example.com'})
        partner.signup_prepare()
        user = self._signup('ian@example.com', token=partner._generate_signup_token())
        self.assertTrue(user.active)
        self.assertEqual(user.partner_id, partner)
        self.assertFalse(user.signup_approval_state)

    def test_backend_user_is_not_held(self):
        user = self.env['res.users'].create({'name': 'Back Office', 'login': 'backoffice@example.com'})
        self.assertTrue(user.active)
        self.assertFalse(user.signup_approval_state)

    def test_reject_with_reason(self):
        user = self._signup('spam@example.com', name='Spam Bot')
        action = user.with_user(self.admin).action_signup_reject()
        wizard = self.env[action['res_model']].with_user(self.admin).with_context(action['context']).create({
            'reason': 'We only open accounts for registered resellers.',
        })
        self.assertEqual(wizard.user_ids, user)
        wizard.action_reject()
        self.assertFalse(user.active)
        self.assertEqual(user.signup_approval_state, 'rejected')
        self.assertEqual(user.signup_reject_reason, 'We only open accounts for registered resellers.')
        mail = self._mails(user)
        self.assertEqual(len(mail), 1)
        self.assertIn('registered resellers', mail.body_html)
        self.assertFalse(self._approval_activities(user))
        with self.assertRaises(AccessDenied):
            self.authenticate('spam@example.com', PASSWORD)

    def test_only_approvers_can_decide(self):
        user = self._signup('wait@example.com')
        clerk = self.env['res.users'].create({
            'name': 'Clerk', 'login': 'clerk@example.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            user.with_user(clerk).action_signup_approve()
        self.assertEqual(user.signup_approval_state, 'pending')
        clerk.groups_id += self.env.ref('website_signup_moderation.group_signup_approver')
        user.with_user(clerk).action_signup_approve()
        self.assertEqual(user.signup_approval_state, 'approved')

    def test_signup_form_shows_waiting_page(self):
        self.authenticate(None, None)
        response = self.url_open('/web/signup', data=self._form_data('web@example.com'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('waiting for approval', response.text)
        self.assertNotIn('login_successful', response.url)
        user = self.env['res.users'].with_context(active_test=False).search([('login', '=', 'web@example.com')])
        self.assertEqual(user.signup_approval_state, 'pending')
        self.assertFalse(user.active)
        # the portal user's own contact is the company (a vendor); the visitor is a contact person
        partner = user.partner_id
        self.assertEqual(user.name, 'Visitor Trading')
        self.assertEqual(partner.name, 'Visitor Trading')
        self.assertTrue(partner.is_company)
        if 'supplier_rank' in partner._fields:
            self.assertEqual(partner.supplier_rank, 1)
        if 'is_registered' in partner._fields:
            self.assertTrue(partner.is_registered)
        self.assertEqual(partner.child_ids.name, 'Web Visitor')
        self.assertEqual(partner.child_ids.email, 'web@example.com')
        self.assertEqual(partner.phone, '+1 555 0100')
        self.assertEqual(partner.street, '1 Main Street')
        self.assertEqual(partner.city, 'Springfield')
        self.assertEqual(partner.zip, '12345')
        self.assertEqual(partner.country_id, self.env.ref('base.us'))
        self.assertEqual(partner.vat, 'BE0477472701')

        # signing in before approval explains why it fails
        response = self.url_open('/web/login', data={
            'login': 'web@example.com',
            'password': PASSWORD,
            'csrf_token': http.Request.csrf_token(self),
        })
        self.assertIn('waiting for approval', response.text)

    def test_signup_form_asks_for_customer_details(self):
        self.authenticate(None, None)
        response = self.url_open('/web/signup')
        for name in ('company_name', 'vat', 'phone', 'street', 'street2', 'city', 'zip', 'country_id'):
            with self.subTest(field=name):
                self.assertIn('name="%s"' % name, response.text)

    def test_signup_form_requires_customer_details(self):
        self.authenticate(None, None)
        for fname in ('company_name', 'vat', 'phone', 'street', 'city', 'zip', 'country_id'):
            with self.subTest(missing=fname):
                data = self._form_data('missing-%s@example.com' % fname)
                data[fname] = ''
                response = self.url_open('/web/signup', data=data)
                self.assertIn('Please fill in all the required fields', response.text)
                user = self.env['res.users'].with_context(active_test=False).search(
                    [('login', '=', data['login'])])
                self.assertFalse(user, "no account is created when a required field is empty")

    def test_street2_is_optional(self):
        self.authenticate(None, None)
        response = self.url_open('/web/signup', data=self._form_data('street2@example.com'))
        self.assertIn('waiting for approval', response.text)
