# -*- coding: utf-8 -*-
{
    'name': 'Website Signup Approval',
    'version': '18.0.1.5.1',
    'category': 'Website',
    'summary': """Hold free website sign-ups until an approver accepts them: waiting page, Signup Requests list with Approve/Reject, trusted email domains, reject reason email.
    Signup Approval, User Approval, Account Approval, Portal User Approval,
    Approve New Users, Moderate Registrations, B2B Signup, Customer Registration Approval,
    Trusted Email Domains, Reject Signup,
    --------
    New User Account Approval, Website Signup Approval, Signup Approval Flow,
    Signup Email Approval, Signup Email Approval For Enterprise, Website Vendor Signup,
    Website reCAPTCHA, B2B Customer Manager,
    Odoo 18 Community and Enterprise
    """,
    'description': """
Website Signup Approval
=======================
With free sign-up switched on, anyone who fills in /web/signup gets a portal
account and is signed in at once. This module holds those accounts until
someone on your team approves them, and tells the visitor so.

Features
--------
* "Approve new sign-ups" setting per website, next to Customer Account.
* Held accounts are created archived and can't sign in; the visitor sees a
  "your account is waiting for approval" page instead of being logged in.
* Trusted email domains (acme.com, partner.org) are approved right away.
* Signup Requests list under Website and in the Contacts app (visible to Signup Approvers only), with Approve and Reject buttons, also as mass actions.
* Approve unarchives the account and emails the person that they can sign in.
* Reject asks for a reason, keeps the account archived and emails the reason.
* Every held sign-up creates an activity for the Signup Approver group.
* The approval state and rejection reason are shown on the user form.
* Invited users and users created in the backend are never held.
* The sign-up form also asks (and requires) the customer details of the portal My Account page:
  company name, VAT number, phone, address, country and how to receive invoices.
    """,
    'author': 'Awins',
    'support': 'odoo.expert.111@gmail.com',
    'depends': [
        'website',
        'auth_signup',
        'contacts',
    ],
    'data': [
        'security/website_signup_moderation_security.xml',
        'security/ir.model.access.csv',
        'data/mail_activity_type_data.xml',
        'data/mail_template_data.xml',
        'views/res_users_views.xml',
        'views/res_config_settings_views.xml',
        'views/signup_templates.xml',
        'wizard/signup_reject_wizard_views.xml',
    ],
    'images': [
        'static/description/banner.png',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'LGPL-3',
}
