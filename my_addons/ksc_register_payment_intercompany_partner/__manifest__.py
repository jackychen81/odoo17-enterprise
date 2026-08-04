# -*- coding: utf-8 -*-
{
    'name': "Intercompany Register Payment",
    'version': "17.0.0.1.0",
    'category': "account",
    'depends': ['payment'],
    'author':'konsultoo Software Consulting PVT. LTD.',
    'website':'https://www.konsultoo.com/',
    'summary':"Inter company register payment for same customer diffrent company.",
    'description': """
        Inter company register payment for same customer diffrent company.
    """,
    'data': [
        'security/ir.model.access.csv',
        'views/res_partner_view.xml',
        'views/account_move_view.xml',
        'wizard/account_register_payment_view.xml',
        ],
    'qweb': [
        'static/src/xml/account_payment.xml',
        ],
    'installable': True,
    'application': False,
    'auto_install':False,
    'license': 'OPL-1',
}
