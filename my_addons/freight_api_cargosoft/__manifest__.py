# -*- coding: utf-8 -*-
{
    'name': 'Freight API - CargoSoft',
    'version': '17.0.1.0.0',
    'category': 'Freight',
    'license': 'OPL-1',
    'author': 'devreaction',
    'summary': 'CargoSoft provider integration for Freight API',
    'description': """
Freight API - CargoSoft Provider
================================
This module provides integration with CargoSoft API for freight operations.

Features:
* CargoSoft API credential configuration
* Booking submission to CargoSoft
* Prealert notifications
* API request logging
    """,
    'depends': ['freight_api_connect'],
    'external_dependencies': {
        'python': ['paramiko'],
    },
    'data': [
        'views/freight_api_credential_views.xml',
        'views/freight_operation_views.xml',
    ],
    'installable': True,
    'auto_install': False,
}
