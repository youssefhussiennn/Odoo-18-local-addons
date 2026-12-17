# -*- coding: utf-8 -*-
{
    'name': 'Journal HTML',
    'version': '18.0',
    'category': 'Accounting',
    'summary': 'Export the Journal Items pivot (filters + custom groups) as an HTML report with a horizontal scrollbar',
    'depends': ['account'],
    'data': [
        'report/journal_pdf_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'journal_pdf/static/src/js/pivot_pdf_export.js',
            'journal_pdf/static/src/xml/pivot_pdf_export.xml',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
}
