# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FreightOperation(models.Model):
    _inherit = 'freight.operation'

    # Generic API fields
    freight_api_credential_id = fields.Many2one(
        'freight.api.credential',
        string='API Credential',
        compute='_compute_freight_api_credential',
        store=True,
        help="The API credential to use for this operation",
    )
    
    has_freight_api = fields.Boolean(
        string='Has Freight API',
        compute='_compute_freight_api_credential',
        store=True,
    )

    # Allow override of credential (e.g., use different office)
    use_other_api_office = fields.Boolean(string='Use Other API Office')
    other_api_credential_id = fields.Many2one(
        'freight.api.credential',
        string='Other API Credential',
    )

    # Generic API status tracking
    api_status = fields.Selection(
        [
            ('draft', 'Draft'),
            ('sent', 'Sent'),
            ('confirmed', 'Confirmed'),
            ('error', 'Error'),
        ],
        string='API Status',
        default='draft',
        copy=False,
        tracking=True,
        help="Status of the API submission",
    )
    api_booking_id = fields.Char(
        string='API Booking ID',
        readonly=True,
        copy=False,
        help="External booking reference from the API provider",
    )
    api_response_data = fields.Text(
        string='API Response',
        readonly=True,
        copy=False,
        help="Last API response data",
    )
    can_send_api_prealert = fields.Boolean(
        compute='_compute_can_send_api_prealert',
        help="Whether this operation can send an API prealert",
    )
    can_reset_api_status = fields.Boolean(
        compute='_compute_can_reset_api_status',
        help="Whether the API status can be reset",
    )

    @api.depends('logistic_agent_id', 'logistic_agent_id.freight_api_credential_ids', 
                 'use_other_api_office', 'other_api_credential_id')
    def _compute_freight_api_credential(self):
        for rec in self:
            credential = False
            
            if rec.use_other_api_office and rec.other_api_credential_id:
                credential = rec.other_api_credential_id
            elif rec.logistic_agent_id:
                # Check partner and parent for credentials
                credentials = rec.logistic_agent_id.freight_api_credential_ids.filtered(
                    lambda c: c.active
                )
                if not credentials and rec.logistic_agent_id.parent_id:
                    credentials = rec.logistic_agent_id.parent_id.freight_api_credential_ids.filtered(
                        lambda c: c.active
                    )
                if credentials:
                    credential = credentials[0]
            
            rec.freight_api_credential_id = credential
            rec.has_freight_api = bool(credential)

    def _compute_can_send_api_prealert(self):
        """Override in provider modules to define prealert conditions"""
        for rec in self:
            rec.can_send_api_prealert = False

    def _compute_can_reset_api_status(self):
        """Override in provider modules to define reset conditions"""
        for rec in self:
            rec.can_reset_api_status = False

    def _get_api_credential(self, provider=None):
        """
        Get the API credential for this operation.
        If provider is specified, filter by provider.
        To be used by provider modules.
        """
        self.ensure_one()
        if self.use_other_api_office and self.other_api_credential_id:
            credential = self.other_api_credential_id
        else:
            credential = self.freight_api_credential_id
        
        if provider and credential and credential.provider != provider:
            return False
        
        return credential

    def action_reset_api_status(self):
        """Reset API status to draft. Override in provider modules for specific logic."""
        for rec in self:
            if not rec.can_reset_api_status:
                raise UserError(_('You are not authorized to reset the API status'))
            rec.api_status = 'draft'

    def action_send_api_booking(self):
        """Send booking to API. Override in provider modules."""
        raise UserError(_("API booking not implemented for this provider"))

    def action_send_api_prealert(self):
        """Send prealert to API. Override in provider modules."""
        raise UserError(_("API prealert not implemented for this provider"))
