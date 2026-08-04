# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError
import requests
import json

_logger = logging.getLogger(__name__)


class FreightApiCredential(models.Model):
    _inherit = 'freight.api.credential'

    provider = fields.Selection(
        selection_add=[('sedis', 'SEDIS')],
        ondelete={'sedis': 'cascade'},
    )

    def test_connection(self):
        """Test SEDIS API connection"""
        self.ensure_one()
        if self.provider != 'sedis':
            return super().test_connection()
        
        if not self.api_endpoint or not self.api_token:
            raise UserError(_("Please configure the API endpoint and token first."))
        
        import time
        start_time = time.time()
        headers = {
            'Authorization': 'Bearer ' + self.api_token,
            'Content-Type': 'application/json'
        }
        # Simple test payload
        test_data = {'test': True}
        
        try:
            response = requests.post(
                self.api_endpoint, 
                headers=headers, 
                data=json.dumps(test_data),
                timeout=10
            )
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Determine state
            if response.status_code == 401:
                state = 'error'
                error_msg = _("Authentication failed. Please check your API token.")
            elif response.status_code in [200, 400]:
                state = 'success'
                error_msg = None
            else:
                state = 'error'
                error_msg = _("Connection failed with status code: %s") % response.status_code
            
            # Log the request
            self.env['freight.api.log'].log_request(
                credential=self,
                endpoint=self.api_endpoint,
                method='POST',
                request_headers=headers,
                request_body=test_data,
                response_code=response.status_code,
                response_body=response.text,
                duration_ms=duration_ms,
                state=state,
                error_message=error_msg,
            )
            
            if response.status_code == 401:
                raise UserError(error_msg)
            elif response.status_code in [200, 400]:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Connection Test"),
                        'message': _("Connection successful! API is reachable."),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise UserError(error_msg)
                
        except requests.exceptions.Timeout as e:
            duration_ms = int((time.time() - start_time) * 1000)
            error_msg = _("Connection timed out: %s") % str(e)
            self.env['freight.api.log'].log_request(
                credential=self,
                endpoint=self.api_endpoint,
                method='POST',
                request_headers=headers,
                request_body=test_data,
                duration_ms=duration_ms,
                state='timeout',
                error_message=error_msg,
            )
            raise UserError(error_msg)
        except requests.exceptions.RequestException as e:
            duration_ms = int((time.time() - start_time) * 1000)
            error_msg = _("Connection failed: %s") % str(e)
            self.env['freight.api.log'].log_request(
                credential=self,
                endpoint=self.api_endpoint,
                method='POST',
                request_headers=headers,
                request_body=test_data,
                duration_ms=duration_ms,
                state='error',
                error_message=error_msg,
            )
            raise UserError(error_msg)
