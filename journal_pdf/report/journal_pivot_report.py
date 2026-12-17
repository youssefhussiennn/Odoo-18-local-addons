# -*- coding: utf-8 -*-
import base64

from odoo import api, fields, models
from odoo.modules.module import get_module_resource


# Layout constants (CSS px at 96dpi) used to size the page so no row ever wraps.
LABEL_CHAR_PX = 7.5      # average width of one label character at 11px (Arabic/Latin mix)
NUM_CHAR_PX = 7.6        # width of one digit in the monospace amount font
CELL_PAD_PX = 18
MIN_LABEL_PX = 220
MIN_NUM_PX = 92
PAGE_MARGIN_MM = 12      # left + right margins of the paper format
SLACK_PX = 40
MIN_PAGE_MM = 297
PX_TO_MM = 25.4 / 96


def compute_layout(data):
    """Return column widths (px) and the page size (mm) needed to show the
    pivot with every row on a single line."""
    rows = data.get('rows') or []
    measures = data.get('measures') or []
    ncols = len(measures)
    label_px = MIN_LABEL_PX
    for r in rows:
        w = len(r.get('title') or '') * LABEL_CHAR_PX + 14 + (r.get('indent') or 0) * 14 + CELL_PAD_PX
        label_px = max(label_px, w)
    longest = 0
    for r in rows:
        for v in r.get('values') or []:
            longest = max(longest, len(str(v)))
    num_px = max(MIN_NUM_PX, longest * NUM_CHAR_PX + CELL_PAD_PX)
    table_px = label_px + ncols * num_px
    page_w = max(MIN_PAGE_MM, int(round((table_px + SLACK_PX) * PX_TO_MM + PAGE_MARGIN_MM)))
    # A4 landscape height once the page is wider than A4 portrait.
    page_h = 210 if page_w > 210 else 297
    return {
        'label_px': int(label_px),
        'num_px': int(num_px),
        'table_px': int(table_px),
        'page_width_mm': page_w,
        'page_height_mm': page_h,
    }


class JournalPivotReport(models.AbstractModel):
    _name = 'report.journal_pdf.journal_pivot'
    _description = 'Journal Items Pivot PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        logo = False
        path = get_module_resource('journal_pdf', 'static/src/img', 'logo.png')
        if path:
            with open(path, 'rb') as f:
                logo = base64.b64encode(f.read()).decode()
        headers = data.get('headers') or []
        rows = data.get('rows') or []
        layout = compute_layout(data)
        return {
            'layout': layout,
            'doc_ids': docids,
            'doc_model': 'account.move.line',
            'docs': self.env['account.move.line'],
            'title': data.get('title') or 'Journal Items',
            'facets': data.get('facets') or [],
            'row_title': data.get('row_title') or '',
            'headers': headers,
            'measures': data.get('measures') or [],
            'rows': rows,
            'logo': logo,
            'company': self.env.company.name,
            'printed_on': fields.Datetime.context_timestamp(
                self, fields.Datetime.now()).strftime('%Y-%m-%d %H:%M'),
            'printed_by': self.env.user.name,
            'corner_rowspan': len(headers) + 1,
        }
