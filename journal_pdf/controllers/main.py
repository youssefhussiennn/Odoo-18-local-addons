# -*- coding: utf-8 -*-
import json
import re
from datetime import datetime

from odoo import http
from odoo.http import request, content_disposition

from ..report.journal_pivot_report import compute_layout


class JournalPivotPdf(http.Controller):

    @http.route('/journal_pdf/export', type='http', auth='user', methods=['POST'])
    def export_pdf(self, payload=None, **kw):
        try:
            data = json.loads(payload or '{}')
        except ValueError:
            return request.make_response('Invalid payload', status=400)

        # A PDF cannot scroll horizontally, so the page is widened to fit every
        # column and each row stays on a single line.
        layout = compute_layout(data)
        report = request.env['ir.actions.report'].with_context(
            page_width_mm=layout['page_width_mm'],
            page_height_mm=layout['page_height_mm'],
        )
        pdf, _fmt = report._render_qweb_pdf(
            'journal_pdf.action_report_journal_pivot', res_ids=[], data=data)

        title = re.sub(r'[^\w\-]+', '_', data.get('title') or 'Journal_Items', flags=re.U).strip('_')
        filename = '%s_%s.pdf' % (title or 'Journal_Items', datetime.now().strftime('%Y%m%d'))
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf)),
            ('Content-Disposition', content_disposition(filename)),
        ])

    @http.route('/journal_pdf/preview', type='http', auth='user', methods=['POST'])
    def preview_html(self, payload=None, **kw):
        """Same report as the PDF, downloaded as a self-contained HTML file with a horizontal scrollbar."""
        try:
            data = json.loads(payload or '{}')
        except ValueError:
            return request.make_response('Invalid payload', status=400)
        values = request.env['report.journal_pdf.journal_pivot']._get_report_values([], data)
        html = request.env['ir.qweb']._render('journal_pdf.journal_pivot_screen', values)
        body = ('<!DOCTYPE html>' + str(html)).encode('utf-8')
        title = re.sub(r'[^\w\-]+', '_', data.get('title') or 'Journal_Items', flags=re.U).strip('_')
        filename = '%s_%s.html' % (title or 'Journal_Items', datetime.now().strftime('%Y%m%d'))
        return request.make_response(body, headers=[
            ('Content-Type', 'text/html; charset=utf-8'),
            ('Content-Length', len(body)),
            ('Content-Disposition', content_disposition(filename)),
        ])
