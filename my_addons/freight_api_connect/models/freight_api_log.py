# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class FreightApiLog(models.Model):
    _name = 'freight.api.log'
    _description = 'Freight API Log'
    _order = 'create_date desc'
    _rec_name = 'display_name'

    credential_id = fields.Many2one(
        'freight.api.credential',
        string='Credential',
        required=True,
        ondelete='cascade',
        index=True,
    )
    provider = fields.Selection(
        related='credential_id.provider',
        string='Provider',
        store=True,
        index=True,
    )
    operation_id = fields.Many2one(
        'freight.operation',
        string='Freight Operation',
        ondelete='set null',
        index=True,
    )
    
    # Request details
    endpoint = fields.Char(string='Endpoint URL')
    method = fields.Selection([
        ('GET', 'GET'),
        ('POST', 'POST'),
        ('PUT', 'PUT'),
        ('PATCH', 'PATCH'),
        ('DELETE', 'DELETE'),
    ], string='HTTP Method', default='POST')
    request_headers = fields.Text(string='Request Headers')
    request_body = fields.Text(string='Request Body')
    
    # Response details
    response_code = fields.Integer(string='Response Code', index=True)
    response_headers = fields.Text(string='Response Headers')
    response_body = fields.Text(string='Response Body')
    
    # Timing
    request_time = fields.Datetime(string='Request Time', default=fields.Datetime.now)
    duration_ms = fields.Integer(string='Duration (ms)', help='Request duration in milliseconds')
    
    # Status
    state = fields.Selection([
        ('success', 'Success'),
        ('error', 'Error'),
        ('timeout', 'Timeout'),
    ], string='Status', default='success', index=True)
    error_message = fields.Text(string='Error Message')
    
    display_name = fields.Char(compute='_compute_display_name', store=True)

    @api.depends('credential_id', 'method', 'endpoint', 'create_date')
    def _compute_display_name(self):
        for record in self:
            if record.credential_id and record.method:
                record.display_name = f"{record.credential_id.name} - {record.method} - {record.create_date}"
            else:
                record.display_name = f"Log {record.id}"

    @api.model
    def log_request(self, credential, endpoint, method='POST', request_headers=None, 
                    request_body=None, response_code=None, response_headers=None,
                    response_body=None, duration_ms=None, state='success', 
                    error_message=None, operation=None):
        """
        Create an API log entry.
        
        :param credential: freight.api.credential record
        :param endpoint: API endpoint URL
        :param method: HTTP method (GET, POST, etc.)
        :param request_headers: Dict or string of request headers
        :param request_body: Request payload
        :param response_code: HTTP response status code
        :param response_headers: Dict or string of response headers
        :param response_body: Response payload
        :param duration_ms: Request duration in milliseconds
        :param state: 'success', 'error', or 'timeout'
        :param error_message: Error message if any
        :param operation: freight.operation record (optional)
        :return: Created freight.api.log record
        """
        import json
        
        def serialize(data):
            if data is None:
                return None
            if isinstance(data, dict):
                # Mask sensitive data
                masked = data.copy()
                for key in ['Authorization', 'authorization', 'api_key', 'password', 'token']:
                    if key in masked:
                        masked[key] = '***MASKED***'
                return json.dumps(masked, indent=2, default=str)
            return str(data)
        
        vals = {
            'credential_id': credential.id,
            'endpoint': endpoint,
            'method': method,
            'request_headers': serialize(request_headers),
            'request_body': serialize(request_body) if request_body else None,
            'response_code': response_code,
            'response_headers': serialize(response_headers),
            'response_body': serialize(response_body) if response_body else None,
            'duration_ms': duration_ms,
            'state': state,
            'error_message': error_message,
            'request_time': fields.Datetime.now(),
        }
        
        if operation:
            vals['operation_id'] = operation.id
            
        return self.sudo().create(vals)

    @api.autovacuum
    def _gc_old_logs(self):
        """Garbage collect logs older than 90 days"""
        limit_date = fields.Datetime.subtract(fields.Datetime.now(), days=90)
        old_logs = self.search([('create_date', '<', limit_date)])
        _logger.info("Deleting %s old API logs", len(old_logs))
        old_logs.unlink()
