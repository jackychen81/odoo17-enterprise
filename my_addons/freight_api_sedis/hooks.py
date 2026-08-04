# -*- coding: utf-8 -*-
import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """
    Migration hook to create freight.api.credential records from existing 
    ir.config_parameter settings for SEDIS.
    
    This migrates:
    - dr_asi_freight.sedis_api_endpoint_url -> api_endpoint
    - dr_asi_freight.sedis_api_token -> api_token
    - dr_asi_freight.sedis_api_enabled -> api_enabled
    - dr_asi_freight.sedis_api_prealert_email -> prealert_email
    - dr_asi_freight.sedis_ftp_* -> ftp_* fields
    
    Also migrates partners with is_sedis_api=True and sedis_agence_code
    to have corresponding freight.api.credential records.
    """
    _logger.info("Starting SEDIS API credential migration...")
    
    IrConfigParameter = env['ir.config_parameter'].sudo()
    FreightApiCredential = env['freight.api.credential'].sudo()
    ResPartner = env['res.partner'].sudo()
    
    # Get existing config parameters
    api_endpoint = IrConfigParameter.get_param('dr_asi_freight.sedis_api_endpoint_url', '')
    api_token = IrConfigParameter.get_param('dr_asi_freight.sedis_api_token', '')
    api_enabled = IrConfigParameter.get_param('dr_asi_freight.sedis_api_enabled', 'False') == 'True'
    prealert_email = IrConfigParameter.get_param('dr_asi_freight.sedis_api_prealert_email', '')
    
    ftp_server = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_server', '')
    ftp_port = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_port', '21')
    ftp_user = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_user', '')
    ftp_password = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_password', '')
    ftp_path = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_path', '')
    ftp_use_ftps = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_use_ftps', '0')
    ftp_port_ftps = IrConfigParameter.get_param('dr_asi_freight.sedis_ftp_port_ftps', '990')

    ftp_protocol = 'ftps' if ftp_use_ftps == '1' else 'ftp'
    
    # Find all partners that have is_sedis_api and a sedis_agence_code
    sedis_partners = ResPartner.search([
        ('is_sedis_api', '=', True),
        ('sedis_agence_code', '!=', False),
    ])
    
    _logger.info("Found %d partners with is_sedis_api=True and sedis_agence_code set", len(sedis_partners))
    
    credentials_created = 0
    
    for partner in sedis_partners:
        # Check if credential already exists
        existing = FreightApiCredential.search([
            ('partner_id', '=', partner.id),
            ('provider', '=', 'sedis'),
        ], limit=1)
        
        if existing:
            _logger.info("Credential already exists for partner %s", partner.name)
            continue
        
        # Get agency code from partner's sedis_agence_code field
        agency_code = partner.sedis_agence_code if hasattr(partner, 'sedis_agence_code') else ''
        
        try:
            ftp_port_int = int(ftp_port) if ftp_port else 21
        except (ValueError, TypeError):
            ftp_port_int = 21

        try:
            ftp_port_ftps_int = int(ftp_port_ftps) if ftp_port_ftps else 990
        except (ValueError, TypeError):
            ftp_port_ftps_int = 990

        credential_ftp_port = ftp_port_ftps_int if ftp_protocol == 'ftps' else ftp_port_int
        
        # Create credential
        credential_vals = {
            'name': 'SEDIS - %s' % partner.name,
            'provider': 'sedis',
            'partner_id': partner.id,
            'agency_code': agency_code,
            'api_endpoint': api_endpoint,
            'api_token': api_token,
            'api_enabled': api_enabled,
            'prealert_email': prealert_email,
            'ftp_enabled': bool(ftp_server),
            'ftp_protocol': ftp_protocol,
            'ftp_server': ftp_server,
            'ftp_port': credential_ftp_port,
            'ftp_user': ftp_user,
            'ftp_password': ftp_password,
            'ftp_path': ftp_path,
        }
        
        FreightApiCredential.create(credential_vals)
        credentials_created += 1
        _logger.info("Created SEDIS credential for partner %s", partner.name)
    
    _logger.info("SEDIS API credential migration complete. Created %d credentials.", credentials_created)


    # look for all existing freight.operation that have sedis_api_id or sedis_api_data set and port the data to the new module fields:

    FreightOperation = env['freight.operation'].sudo()
    operations = FreightOperation.search([
        '|',
            ('sedis_api_id', '!=', False),
            ('sedis_api_data', '!=', False),
    ])

    for operation in operations:
        # find the credential
        credential = FreightApiCredential.search([
            ('provider', '=', 'sedis'),
            ('partner_id', '=', operation.logistic_agent_id.id),
        ], limit=1)
        if credential:
            #map status
            #original sedis_api_status = fields.Selection([('draft', 'Draft'), ('draft_sent', 'Draft sent'), ('prealert_sent', 'Prealert Sent')], string='Sedis API Status', default='draft', readonly=False, required=True, copy=False)
            #new api_status = fields.Selection([('draft', 'Draft'),('sent', 'Sent'),('confirmed', 'Confirmed'),('error', 'Error'),('prealert_sent', 'Prealert Sent')], string='API Status', default='draft', copy=False, tracking=True, help="Status of the API submission",)
            status = 'draft'
            if operation.sedis_api_status == 'draft_sent':
                status = 'sent'
            elif operation.sedis_api_status == 'prealert_sent':
                status = 'prealert_sent'
            elif operation.sedis_api_status == 'error':
                status = 'error'
            
            operation.with_context(bypass_operation_status=True).write({
                'freight_api_credential_id': credential.id,
                'api_response_data': operation.sedis_api_data,
                'api_booking_id': operation.sedis_api_id,
                'api_status': status,
            })
            _logger.info("Updated freight.operation %s with SEDIS API credential and data", operation.name)