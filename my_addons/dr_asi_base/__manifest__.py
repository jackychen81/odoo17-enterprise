# -*- coding: utf-8 -*-
{
    'name': 'ASI Base Module',
    'version': '17.0',
    'category': 'Technical',
    'license': 'OPL-1',
    'images': [],
    'author':'DevReaction',
    'summary': 'Manage ASI base modifications',
    'description': """
Key Features
------------
* Add fields and logic to: Employees
        """,
    'depends': ['base', 'hr', 'product', 'hr_contract', 'hr_payroll', 'hr_payroll_account', 'hr_recruitment', 'hr_appraisal', 'project', 'hr_expense', 'hr_holidays', 'approvals', 'hr_holidays_attendance', 'analytic', 'account'],
    'data': [
        'data/data.xml',
        'security/ir.model.access.csv',
        'security/groups.xml',
        'security/record_rules.xml',
        'views/account.xml',
        'views/hr_personal_document_views.xml',
        'views/hr_employee.xml',
        'views/hr_expense.xml',
        'views/hr_holidays.xml',
        'views/hr_appraisal.xml',
        'views/hr_payroll.xml',
        'views/hr_job.xml',
        'views/res_company.xml',
        'views/res_partner.xml',
        'wizard/account_register_payment_view.xml',
        'wizard/payroll_import.xml',
    ],
    'application': True,
    'installable': True,
    'auto_install': False,
    'assets': {
        'web.assets_backend': [
            'dr_asi_base/static/layout.css'
        ],
        'web.assets_frontend': [
        ],
        'web._assets_secondary_variables': [
            'dr_asi_base/static/src/scss/helvetica.scss',
        ],
    }
}