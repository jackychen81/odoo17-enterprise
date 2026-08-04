# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.


{
    'name': 'Expenses Vendor Backport',
    'version': '2.0',
    'category': 'Human Resources/Expenses',
    'sequence': 70,
    'summary': 'Expenses Vendor Backport',
    'description': """
Add Vendor to Expenses
============================
    """,
    'website': 'https://www.devreaction.com',
    'depends': ['account', 'web_tour', 'hr', 'hr_expense'],
    'data': [
        'views/account_journal_dashboard.xml',
    ],
    'installable': True,
    'application': True,
    'assets': {

    },
    'license': 'LGPL-3',

    'data': [
        'views/hr_expense.xml',
    ],
}
