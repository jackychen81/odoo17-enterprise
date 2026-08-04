# -*- coding: utf-8 -*-
{
    'name': 'ASI Freight Management SEDIS SZ/HK Expension',
    'version': '17.0',
    'category': 'freight',
    'license': 'OPL-1',
    'images': ['static/description/banner.jpg'],
    'author':'devreaction',
    'summary': 'Manage ASI freight forwarding shipping activities for SEDIS SZ and HK ',
    'description': """
Key Features
------------
* Freight Management
        """,
    'depends': ['dr_asi_freight'],
    'data': [
        'data/freight_data.xml',
        'views/freight_operation_view.xml',
        'report/account.xml',
        'report/cover_page.xml',
    ],
    'application': True,
    'installable': True,
    'auto_install': False,
    'assets': {
    'web.assets_backend': [
        ],
        'web.assets_frontend': [
        ],
    }
}