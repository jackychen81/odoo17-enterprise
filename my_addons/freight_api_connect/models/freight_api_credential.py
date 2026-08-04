# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FreightApiCredential(models.Model):
    _name = 'freight.api.credential'
    _description = 'Freight API Credential'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    name = fields.Char(string='Name', required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    
    provider = fields.Selection(
        selection=[],  # Extended by provider modules
        string='Provider',
        required=True,
        tracking=True,
    )
    
    partner_id = fields.Many2one(
        'res.partner',
        string='Agent Partner',
        required=True,
        domain="[('is_agent', '=', True)]",
        tracking=True,
        help="The agent partner linked to this credential",
    )
    
    # API Credentials
    api_endpoint = fields.Char(string='API Endpoint URL', tracking=True)
    api_token = fields.Char(string='API Token')
    api_enabled = fields.Boolean(string='API Enabled', default=False, tracking=True)
    
    # Agency Code - generic field for provider-specific codes
    agency_code = fields.Char(
        string='Agency Code',
        tracking=True,
        help="Provider-specific agency/office code",
    )
    
    # Notification
    prealert_email = fields.Char(
        string='Prealert Email',
        tracking=True,
        help="Email address(es) for prealert notifications (semicolon-separated)",
    )
    
    # FTP / SFTP Credentials (generic, used by providers that need file transfer)
    ftp_enabled = fields.Boolean(string='File Transfer Enabled', default=False, tracking=True)
    ftp_protocol = fields.Selection(
        selection=[
            ('ftp', 'FTP'),
            ('ftps', 'FTPS (FTP over TLS)'),
            ('sftp', 'SFTP (SSH File Transfer)'),
        ],
        string='Protocol',
        default='ftp',
        tracking=True,
        help="FTP: plain FTP (port 21)\nFTPS: FTP over TLS (port 990)\nSFTP: SSH File Transfer Protocol (port 22)",
    )
    ftp_server = fields.Char(string='Server', tracking=True)
    ftp_port = fields.Integer(string='Port', default=21, tracking=True)
    ftp_user = fields.Char(string='Username', tracking=True)
    ftp_password = fields.Char(string='Password')
    ftp_path = fields.Char(string='Remote Path', tracking=True)
    # SFTP-specific fields
    sftp_private_key = fields.Text(
        string='SSH Private Key',
        help="Optional: paste the SSH private key content for key-based authentication. "
             "If left empty, password authentication will be used.",
    )
    sftp_host_key_check = fields.Boolean(
        string='Verify Host Key',
        default=False,
        tracking=True,
        help="If enabled, the server's SSH host key will be verified. "
             "Disable for initial setup or when host key is not known.",
    )

    _sql_constraints = [
        ('unique_partner_provider', 'UNIQUE(partner_id, provider)', 
         'A partner can only have one credential per provider!'),
    ]

    @api.onchange('ftp_protocol')
    def _onchange_ftp_protocol(self):
        """Set default port based on selected protocol."""
        port_defaults = {'ftp': 21, 'ftps': 990, 'sftp': 22}
        if self.ftp_protocol:
            self.ftp_port = port_defaults.get(self.ftp_protocol, 21)

    @api.model
    def get_credential_for_partner(self, partner, provider):
        """
        Get the API credential for a given partner and provider.
        Checks both the partner and its parent.
        """
        credential = self.search([
            ('partner_id', 'in', [partner.id, partner.parent_id.id]),
            ('provider', '=', provider),
            ('active', '=', True),
        ], limit=1)
        return credential

    def test_connection(self):
        """
        Test the API connection. To be overridden by provider modules.
        """
        self.ensure_one()
        raise UserError(_("Connection test not implemented for provider '%s'") % self.provider)
