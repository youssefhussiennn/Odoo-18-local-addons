# -*- coding: utf-8 -*-
import os
import re
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

import pytz

from odoo import models, _
from odoo.exceptions import AccessError

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_LEFT
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table,
    TableStyle, PageBreak,
)
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

import arabic_reshaper
from bidi.algorithm import get_display

# ---------------------------------------------------------------------------
# Fonts / Arabic helpers
# ---------------------------------------------------------------------------
_FONT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'static', 'src', 'fonts', 'Amiri-Regular.ttf',
)
if 'Amiri' not in pdfmetrics.getRegisteredFontNames():
    pdfmetrics.registerFont(TTFont('Amiri', _FONT_PATH))

_RESHAPER = arabic_reshaper.ArabicReshaper(
    configuration={'delete_harakat': False, 'support_ligatures': True}
)
_AR_RE = re.compile(r'[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]')

NAVY = HexColor('#1e3a5f')
BLUE = HexColor('#3b82f6')
GREY = HexColor('#6b7280')
LIGHT = HexColor('#f3f5f9')
LINE = HexColor('#d9dee7')
GREEN = HexColor('#16a34a')
RED = HexColor('#dc2626')
DARK = HexColor('#111827')

REPORT_MODELS = 'user_access_report.models'


def _has_ar(text):
    return bool(text) and bool(_AR_RE.search(text))


_AR_RUN = re.compile(
    r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]'
    r'(?:[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF\s\d\-\.]*'
    r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF])?'
)


def mixed_markup(text, size):
    """Escape text and render each Arabic run (reshaped) in Amiri, keeping LTR line order."""
    out, pos = [], 0
    for m in _AR_RUN.finditer(text):
        out.append(escape(text[pos:m.start()]))
        ar = get_display(_RESHAPER.reshape(m.group(0)))
        out.append('<font name="Amiri" size="%s">%s</font>' % (size + 1, escape(ar)))
        pos = m.end()
    out.append(escape(text[pos:]))
    return ''.join(out)


def _style(name, size=8, font='Helvetica', color=DARK, leading=None, align=TA_LEFT):
    return ParagraphStyle(
        name, fontName=font, fontSize=size, textColor=color,
        leading=leading or size * 1.3, alignment=align,
    )


ST = {
    'cell': _style('cell', 7.5),
    'cell_b': _style('cell_b', 7.5, 'Helvetica-Bold'),
    'mono': _style('mono', 6.5, 'Courier', GREY),
    'head': _style('head', 7.5, 'Helvetica-Bold', white),
    'h_user': _style('h_user', 15, 'Helvetica-Bold', NAVY, 19),
    'h_sec': _style('h_sec', 10.5, 'Helvetica-Bold', NAVY, 14),
    'meta': _style('meta', 8, 'Helvetica', GREY),
    'note': _style('note', 7, 'Helvetica-Oblique', GREY),
}


def P(text, style='cell'):
    """Paragraph that handles Arabic (Amiri + reshape + bidi) and escapes XML."""
    st = ST[style] if isinstance(style, str) else style
    text = ' '.join(str(text or '').split())
    if _has_ar(text):
        text = get_display(_RESHAPER.reshape(text))
        st = ParagraphStyle(
            st.name + '_ar', parent=st, fontName='Amiri',
            fontSize=st.fontSize + 1, leading=(st.fontSize + 1) * 1.35,
            alignment=TA_RIGHT if st.alignment == TA_LEFT else st.alignment,
        )
    return Paragraph(escape(text), st)


def PM(text, style='meta'):
    """Paragraph for a mixed English/Arabic line (labels stay left-to-right)."""
    st = ST[style] if isinstance(style, str) else style
    text = ' '.join(str(text or '').split())
    return Paragraph(mixed_markup(text, st.fontSize), st)


def _flag(v):
    return P('Yes' if v else '-', _style('f', 7.5, 'Helvetica-Bold', GREEN if v else LINE, align=1))


def _table(header, rows, widths, zebra=True):
    data = [[P(h, 'head') for h in header]] + rows
    t = Table(data, colWidths=widths, repeatRows=1)
    cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), NAVY),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 1), (-1, -1), 0.3, LINE),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]
    if zebra:
        for i in range(1, len(data)):
            if i % 2 == 0:
                cmds.append(('BACKGROUND', (0, i), (-1, i), LIGHT))
    t.setStyle(TableStyle(cmds))
    return t


# ---------------------------------------------------------------------------
# PDF builder: grid, users = rows, models = columns (plain data, no ORM)
# ---------------------------------------------------------------------------
def _txt(c, x, y, text, font, size, align='left', max_w=None):
    """Draw one line; Arabic gets Amiri + reshape. Truncates to max_w."""
    text = ' '.join(str(text or '').split())
    if _has_ar(text):
        font, size = 'Amiri', size + 1
        text = get_display(_RESHAPER.reshape(text))
    if max_w:
        while text and c.stringWidth(text, font, size) > max_w:
            text = text[:-1]
    c.setFont(font, size)
    if align == 'right':
        c.drawRightString(x, y, text)
    else:
        c.drawString(x, y, text)


def build_pdf(users, rows, printed_by, printed_at, company_name):
    """users: list of user names; rows: list of dicts(model_name, model, users[list])."""
    buf = BytesIO()
    W, H = landscape(A4)
    M = 12 * mm
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle('Models Visibility Report')

    NAME_W = 50 * mm          # user name column
    CELL_W = 6.2 * mm         # one model column
    ROW_H = 5.2 * mm
    HEAD_H = 46 * mm          # rotated model names
    TOP = H - 14 * mm - 9 * mm
    BOTTOM = 14 * mm
    cols_pp = int((W - 2 * M - NAME_W) // CELL_W)
    rows_pp = int((TOP - HEAD_H - BOTTOM) // ROW_H)

    visible = [set(r['users']) for r in rows]
    page_no = [0]

    def chrome(caption):
        page_no[0] += 1
        c.setFillColor(NAVY)
        c.rect(0, H - 14 * mm, W, 14 * mm, fill=1, stroke=0)
        c.setFillColor(BLUE)
        c.rect(0, H - 14 * mm, W, 1.2, fill=1, stroke=0)
        c.setFillColor(white)
        _txt(c, M, H - 9 * mm, 'Models Visibility Report', 'Helvetica-Bold', 12)
        _txt(c, W - M, H - 9 * mm, company_name, 'Helvetica', 8, 'right')
        c.setFillColor(GREY)
        _txt(c, M, H - 19 * mm, caption, 'Helvetica', 8)
        _txt(c, W - M, H - 19 * mm, 'Yes = user can see (read) the model', 'Helvetica-Oblique', 7.5, 'right')
        _txt(c, M, 7 * mm, 'Printed by %s on %s' % (printed_by, printed_at), 'Helvetica', 7)
        _txt(c, W - M, 7 * mm, 'Page %d' % page_no[0], 'Helvetica', 7, 'right')

    if not rows or not users:
        chrome('No data')
        c.setFillColor(GREY)
        _txt(c, W / 2 - 40 * mm, H / 2, 'No models / users to show', 'Helvetica', 13)
        c.showPage()
        c.save()
        return buf.getvalue()

    for m0 in range(0, len(rows), cols_pp):
        mcols = list(range(m0, min(m0 + cols_pp, len(rows))))
        for u0 in range(0, len(users), rows_pp):
            urows = list(range(u0, min(u0 + rows_pp, len(users))))
            chrome('Models %d-%d of %d   |   Users %d-%d of %d' % (
                mcols[0] + 1, mcols[-1] + 1, len(rows), urows[0] + 1, urows[-1] + 1, len(users)))

            x0 = M + NAME_W
            y_head = TOP - HEAD_H
            # rotated model headers
            for j, mi in enumerate(mcols):
                x = x0 + j * CELL_W
                c.setFillColor(LIGHT if j % 2 else white)
                c.rect(x, y_head, CELL_W, HEAD_H, fill=1, stroke=0)
                c.saveState()
                c.translate(x + CELL_W / 2 + 2.5, y_head + 2)
                c.rotate(90)
                c.setFillColor(DARK)
                _txt(c, 0, 0, rows[mi]['model_name'], 'Helvetica-Bold', 7, max_w=HEAD_H - 4)
                c.restoreState()
            c.setFillColor(NAVY)
            _txt(c, M + 2, y_head + 3, 'User  \\  Model', 'Helvetica-Bold', 8)

            # user rows
            for i, ui in enumerate(urows):
                y = y_head - (i + 1) * ROW_H
                c.setFillColor(LIGHT if i % 2 else white)
                c.rect(M, y, NAME_W + len(mcols) * CELL_W, ROW_H, fill=1, stroke=0)
                c.setFillColor(DARK)
                _txt(c, M + 2, y + 1.6 * mm, users[ui], 'Helvetica', 7.5, max_w=NAME_W - 4)
                for j, mi in enumerate(mcols):
                    cx = x0 + j * CELL_W + CELL_W / 2
                    if users[ui] in visible[mi]:
                        c.setFillColor(DARK)
                        c.setFont('Helvetica-Bold', 6)
                        c.drawCentredString(cx, y + 1.7 * mm, 'Yes')
                    else:
                        c.setFillColor(GREY)
                        c.setFont('Helvetica', 6)
                        c.drawCentredString(cx, y + 1.7 * mm, 'No')

            # grid lines
            y_end = y_head - len(urows) * ROW_H
            x_end = x0 + len(mcols) * CELL_W
            c.setStrokeColor(LINE)
            c.setLineWidth(0.3)
            for j in range(len(mcols) + 1):
                c.line(x0 + j * CELL_W, y_end, x0 + j * CELL_W, TOP)
            for i in range(len(urows) + 1):
                c.line(M, y_head - i * ROW_H, x_end, y_head - i * ROW_H)
            c.setStrokeColor(NAVY)
            c.setLineWidth(0.8)
            c.line(M, y_head, x_end, y_head)
            c.line(x0, y_end, x0, TOP)
            c.showPage()

    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Odoo integration
# ---------------------------------------------------------------------------
class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        report = self._get_report(report_ref)
        if report.report_name == REPORT_MODELS:
            if not self.env.user.has_group('base.group_system'):
                raise AccessError(_('Only Settings administrators can print this report.'))
            return self._uar_render(res_ids), 'pdf'
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _uar_render(self, res_ids):
        env = self.env
        wizard = env['user.models.visibility.wizard'].browse(res_ids).exists()[:1]

        users = wizard.user_ids
        if not users:
            users = env['res.users'].search([('share', '=', False)])
        users = users.sorted(lambda u: (u.name or '').lower())
        chosen = wizard.model_ids

        # read access rights once (only the chosen models, or all real models)
        domain = [('perm_read', '=', True), ('model_id.transient', '=', False)]
        if chosen:
            domain.append(('model_id', 'in', chosen.ids))
        by_model = {}
        for m in chosen:  # chosen models always appear, even if nobody can see them
            by_model[m.id] = {'model': m.model, 'model_name': m.name, 'gids': set(), 'everyone': False}
        for a in env['ir.model.access'].sudo().search(domain):
            m = by_model.setdefault(a.model_id.id, {
                'model': a.model_id.model, 'model_name': a.model_id.name,
                'gids': set(), 'everyone': False,
            })
            if a.group_id:
                m['gids'].add(a.group_id.id)
            else:
                m['everyone'] = True

        user_gids = [(u.name, set(u.groups_id.ids)) for u in users]
        rows = []
        for m in by_model.values():
            who = [name for name, gids in user_gids if m['everyone'] or (gids & m['gids'])]
            if who or chosen:
                rows.append({'model': m['model'], 'model_name': m['model_name'], 'users': who})
        rows.sort(key=lambda r: ((r['model_name'] or '').lower(), r['model']))

        tz = pytz.timezone(env.user.tz or 'UTC')
        printed_at = datetime.now(tz).strftime('%Y-%m-%d %H:%M')
        return build_pdf([u.name for u in users], rows, env.user.name, printed_at, env.company.name)
