# -*- coding: utf-8 -*-
{
    'name': 'Freight API - SEDIS',
    'version': '17.0.1.0.0',
    'category': 'Freight',
    'license': 'OPL-1',
    'author': 'devreaction',
    'summary': 'SEDIS provider integration for Freight API',
    'description': """
Freight API - SEDIS Provider
============================
This module provides SEDIS integration for freight operations.

Features:
* SEDIS booking and prealert functionality
* FTP document upload to SEDIS
* Email notifications for bookings and prealerts

Requires: freight_api_connect
    """,
    'depends': ['freight_api_connect'],
    'data': [
        'data/freight_api_sedis_data.xml',
        'views/freight_api_credential_views.xml',
        'views/freight_operation_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'auto_install': False,
}
