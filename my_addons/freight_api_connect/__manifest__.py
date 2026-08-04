# -*- coding: utf-8 -*-
{
    'name': 'Freight API Connect',
    'version': '17.0.1.0.0',
    'category': 'Freight',
    'license': 'OPL-1',
    'author': 'devreaction',
    'summary': 'Base module for freight API provider connections',
    'description': """
Freight API Connect - Base Module
=================================
This module provides the base structure for connecting freight operations 
to external API providers. It includes:

* freight.api.credential model for storing provider credentials
* Generic fields shared across all providers
* Base methods for API integration

Supported providers are added through additional modules:
* freight_api_sedis - SEDIS provider integration
* freight_api_cargosoft - CargoSoft provider integration (planned)
    """,
    'depends': ['dr_asi_freight'],
    'data': [
        'security/ir.model.access.csv',
        'views/freight_api_credential_views.xml',
        'views/freight_api_log_views.xml',
        'views/res_partner_views.xml',
        'views/menuitem.xml',
    ],
    'installable': True,
    'auto_install': False,
}
