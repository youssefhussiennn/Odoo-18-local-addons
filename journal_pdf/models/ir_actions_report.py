# -*- coding: utf-8 -*-
from odoo import models

_PAGE_FLAGS = ('--page-size', '--orientation', '--page-width', '--page-height')


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _build_wkhtmltopdf_args(self, paperformat_id, landscape, specific_paperformat_args=None,
                                set_viewport_size=False):
        """A PDF cannot scroll sideways, so wide pivots get a wider page instead.

        When the journal pivot controller passes ``page_width_mm`` in the
        context, the fixed A4 page size is replaced by a custom page of that width.
        """
        args = super()._build_wkhtmltopdf_args(
            paperformat_id, landscape,
            specific_paperformat_args=specific_paperformat_args,
            set_viewport_size=set_viewport_size)
        width = self.env.context.get('page_width_mm')
        height = self.env.context.get('page_height_mm')
        if not width or not height:
            return args
        cleaned = []
        skip = False
        for arg in args:
            if skip:
                skip = False
                continue
            if arg in _PAGE_FLAGS:
                skip = True
                continue
            cleaned.append(arg)
        cleaned += ['--page-width', '%dmm' % width, '--page-height', '%dmm' % height]
        return cleaned
