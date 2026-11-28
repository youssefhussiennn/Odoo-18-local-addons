{
    'name': 'Models Visibility Report',
    'version': '18.0.1.0.0',
    'category': 'Administration',
    'summary': 'One-click PDF of every model and which users can see it',
    'author': 'Ahmed Farouk',
    'depends': ['base'],
    'external_dependencies': {
        'python': ['reportlab', 'arabic_reshaper', 'bidi'],
    },
    'data': [
        'security/ir.model.access.csv',
        'report/report_actions.xml',
        'wizard/models_visibility_wizard_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
