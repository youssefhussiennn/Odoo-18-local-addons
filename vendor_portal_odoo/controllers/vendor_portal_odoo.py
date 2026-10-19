# -*- coding: utf-8 -*-

from collections import OrderedDict
from markupsafe import Markup
from odoo import http, _
from odoo.http import request
from odoo.tools import float_compare
from odoo.addons.portal.controllers.portal import pager as portal_pager, CustomerPortal


def _to_float(value, default=0.0):
    """Parse a form value to float, accepting '1,5' as well as '1.5'."""
    try:
        return float(str(value).replace(',', '.').strip())
    except (TypeError, ValueError):
        return default


class RFQCustomerPortal(CustomerPortal):

    # -----------------------------
    # HELPERS
    # -----------------------------
    def _get_vendor_order(self, order_id):
        """Return the RFQ (sudo) if it belongs to the logged-in vendor,
        otherwise an empty recordset."""
        order = request.env['purchase.order'].sudo().browse(order_id).exists()
        if not order or order.partner_id != request.env.user.partner_id:
            return request.env['purchase.order']
        return order

    # -----------------------------
    # HOME COUNTER
    # -----------------------------
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)

        partner = request.env.user.partner_id

        if 'my_rfq_count' in counters:
            values['my_rfq_count'] = request.env['purchase.order'].sudo().search_count([
                ('partner_id', '=', partner.id),
                ('state', 'in', ['sent', 'to approve', 'purchase'])
            ])

        return values

    # -----------------------------
    # RFQ LIST PAGE
    # -----------------------------
    @http.route([
        '/my/vendor_rfqs',
        '/my/vendor_rfqs/page/<int:page>'
    ], type='http', auth="user", website=True)
    def portal_my_vendor_rfqs(self, page=1, date_begin=None,
                              date_end=None, sortby=None, filterby=None, **kw):

        values = self._prepare_portal_layout_values()
        partner = request.env.user.partner_id

        PurchaseOrder = request.env['purchase.order'].sudo()

        domain = [
            ('partner_id', '=', partner.id),
            ('state', 'in', ['sent', 'to approve'])
        ]

        # Date filter
        if date_begin and date_end:
            domain += [
                ('create_date', '>', date_begin),
                ('create_date', '<=', date_end)
            ]

        # Sorting
        searchbar_sortings = {
            'date': {'label': _('Newest'), 'order': 'create_date desc'},
            'name': {'label': _('Reference'), 'order': 'name asc'},
        }

        sortby = sortby if sortby in searchbar_sortings else 'date'
        order = searchbar_sortings[sortby]['order']

        # Filters
        searchbar_filters = {
            'all': {'label': _('All'), 'domain': []},
            'rfq': {'label': _('RFQs'), 'domain': [('state', '=', 'sent')]},
        }

        filterby = filterby if filterby in searchbar_filters else 'all'
        domain += searchbar_filters[filterby]['domain']

        total = PurchaseOrder.search_count(domain)

        pager = portal_pager(
            url="/my/vendor_rfqs",
            url_args={
                'date_begin': date_begin,
                'date_end': date_end,
                'sortby': sortby,
                'filterby': filterby
            },
            total=total,
            page=page,
            step=self._items_per_page
        )

        orders = PurchaseOrder.search(
            domain,
            order=order,
            limit=self._items_per_page,
            offset=pager['offset']
        )

        values.update({
            'orders': orders,
            'page_name': 'vendor_rfq',
            'pager': pager,
            'searchbar_sortings': searchbar_sortings,
            'sortby': sortby,
            'searchbar_filters': OrderedDict(sorted(searchbar_filters.items())),
            'filterby': filterby,
            'default_url': '/my/vendor_rfqs',
        })

        return request.render("vendor_portal_odoo.portal_my_rfq", values)

    # -----------------------------
    # RFQ DETAIL PAGE
    # -----------------------------
    @http.route([
        '/my/vendor_rfq/<int:order_id>'
    ], type='http', auth="user", website=True)
    def portal_my_vendor_rfq(self, order_id, access_token=None, saved=None, **kw):

        order = self._get_vendor_order(order_id)
        if not order:
            return request.not_found()

        vendor_quote = request.env['vendor.quote.history'].sudo().search([
            ('order_id', '=', order.id),
            ('vendor_id', '=', request.env.user.partner_id.id)
        ], limit=1)

        values = {
            'page_name': 'vendor_rfq',
            'order': order,
            'order_lines': order.order_line,
            'vendor_quote': vendor_quote,
            'quoted_price': vendor_quote.quoted_price if vendor_quote else 0.0,
            'discount': vendor_quote.discount if vendor_quote else 0.0,
            'saved': bool(saved),
        }

        return request.render(
            "vendor_portal_odoo.portal_my_vendor_rfq",
            values
        )

    # -----------------------------
    # PRINT RFQ (PDF)
    # -----------------------------
    @http.route([
        '/my/vendor_rfq/<int:order_id>/print'
    ], type='http', auth="user", website=True)
    def portal_my_vendor_rfq_print(self, order_id, download=False, **kw):

        order = self._get_vendor_order(order_id)
        if not order:
            return request.not_found()

        return self._show_report(
            model=order,
            report_type='pdf',
            report_ref='purchase.report_purchase_quotation',
            download=bool(download),
        )

    # -----------------------------
    # SUBMIT QUOTE (modal, kept as-is)
    # -----------------------------
    @http.route([
        '/quote/details'
    ], type='http', auth="user", website=True, csrf=True)
    def quote_details(self, **post):

        order = self._get_vendor_order(int(post.get('rfq_id') or 0))
        if not order:
            return request.not_found()

        price = _to_float(post.get('price'))
        discount = _to_float(post.get('discount'))

        for line in order.order_line:
            line.write({
                'x_price_unit': price,
                'discount': discount,
            })

        request.env['vendor.quote.history'].sudo().create({
            'order_id': order.id,
            'vendor_id': request.env.user.partner_id.id,
            'quoted_price': price,
            'discount': discount,
            'estimate_date': post.get('delivery_date'),
            'note': post.get('additional_note'),
        })

        return request.redirect(f'/my/vendor_rfq/{order.id}?saved=1')

    # -----------------------------
    # SAVE PRICES / DISCOUNTS / PAYMENT TERM (whole table at once)
    # -----------------------------
    @http.route(['/quote/update_price'], type='http', auth="user",
                website=True, methods=['POST'], csrf=True)
    def update_price(self, **post):

        order = self._get_vendor_order(int(post.get('order_id') or 0))
        if not order:
            return request.not_found()

        # Only RFQs still waiting for the vendor's answer are editable.
        if order.state != 'sent':
            return request.redirect(f'/my/vendor_rfq/{order.id}')

        changes = []  # human-readable log lines for the chatter

        # Inputs are named price_<line_id> / discount_<line_id>, so each value
        # is matched to its own line (no dependence on list ordering).
        for line in order.order_line:
            vals = {}
            price_key = f'price_{line.id}'
            # discount_key = f'discount_{line.id}'
            product = line.product_id.display_name or line.name or _('Line')

            if price_key in post:
                new_price = max(_to_float(post[price_key]), 0.0)
                if float_compare(new_price, line.x_price_unit or 0.0, precision_digits=2):
                    changes.append(Markup('<li>{}: price {} &rarr; {}</li>').format(
                        product, line.x_price_unit or 0.0, new_price))
                    vals['x_price_unit'] = new_price
            # if discount_key in post:
            #     new_discount = min(max(_to_float(post[discount_key]), 0.0), 100.0)
            #     if float_compare(new_discount, line.discount or 0.0, precision_digits=2):
            #         changes.append(Markup('<li>{}: discount {}% &rarr; {}%</li>').format(
            #             product, line.discount or 0.0, new_discount))
            #         vals['discount'] = new_discount
            if vals:
                line.write(vals)

        # Payment terms: free text written by the vendor.
        if 'vendor_payment_terms' in post:
            new_terms = (post.get('vendor_payment_terms') or '').strip()
            old_terms = (order.vendor_payment_terms or '').strip()
            if new_terms != old_terms:
                changes.append(Markup('<li>Payment terms: {} &rarr; {}</li>').format(
                    old_terms or '-', new_terms or '-'))
                order.write({'vendor_payment_terms': new_terms})

        # Log on the RFQ chatter, authored by the vendor (internal note).
        if changes:
            partner = request.env.user.partner_id
            body = Markup('<p><b>{}</b> updated the quotation from the vendor portal:</p><ul>{}</ul>').format(
                partner.name, Markup('').join(changes))
            order.message_post(
                body=body,
                author_id=partner.id,
                message_type='comment',
                subtype_xmlid='mail.mt_note',
            )

        return request.redirect(f'/my/vendor_rfq/{order.id}?saved=1')
