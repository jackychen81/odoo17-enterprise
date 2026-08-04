# -*- coding: utf-8 -*-
import logging
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError
from bs4 import BeautifulSoup
from random import choice
from string import digits
from json import dumps
import json
import datetime
import requests
import math
import socket
from ftplib import FTP, FTP_TLS
from pathlib import Path
import io
import base64
from num2words import num2words


class FreightOperation(models.Model):
    _inherit = 'freight.operation'
    

    def action_create_house_from_master(self):
        for operation in self:
            if operation.operation == 'master':
                house_operation = self.env['freight.operation'].create({
                    'operation': 'house',
                    'master_bill_id': operation.id,
                    'company_id': operation.company_id.id,
                    'from_company_id': operation.from_company_id.id,
                    'customer_service_user_id': operation.customer_service_user_id.id,
                    'operation_user_id': operation.operation_user_id.id,
                    'shipping_for': operation.shipping_for,
                    'transport': operation.transport,
                    'direction': operation.direction,
                })

                operation.update_data_to_house()

                return {
                    'name': _('House Operation'),
                    'view_mode': 'form',
                    'res_model': 'freight.operation',
                    'type': 'ir.actions.act_window',
                    'res_id': house_operation.id,
                    # disable create on new window
                    'create': False,
                    'context': {'default_operation': 'house'}
                }
            else:
                raise UserError(_('This action is only available for Master Operations'))

    @api.model
    def create(self, values):
        if not values.get('name', False) or values['name'] == _('New'):
            if values.get('direction') == 'export':
                direction = 'E'
            elif values.get('direction') == 'import':
                direction = 'I'
            elif values.get('direction') == 'inland':
                direction = 'L'
            else:
                raise UserError(_('Please select direction'))


            if values.get('transport') == 'air':
                transport = 'A'
            elif values.get('transport') == 'ocean':
                transport = 'S'
            elif values.get('transport') == 'truck':
                transport = 'T'
            elif values.get('transport') == 'rail':
                transport = 'R'
            else:
                raise UserError(_('Please select transport'))

            
            if values.get('operation') == 'master':
                master_value = "M"
                current_sequence = values['name'] = self.env['ir.sequence'].next_by_code('operation.master') or _('New')
                current_year = fields.Datetime.now().strftime('%Y') 
                current_month = ""
            else:
                current_sequence = values['name'] = self.env['ir.sequence'].next_by_code('operation') or _('New')
                master_value = ""
                current_year = fields.Datetime.now().strftime('%y')
                current_month = fields.Datetime.now().strftime('%m')

            company_id = self.env['res.company'].sudo().browse(values.get('company_id', False))
            from_company_id = self.env['res.company'].sudo().browse(values.get('from_company_id', False))
            if company_id.extended_job_no and from_company_id and from_company_id != company_id:
                name = str(company_id.sudo().company_letter_code or 'XX') + str(from_company_id.sudo().company_letter_code or 'XX') + transport + direction + master_value + current_year + current_month + str(current_sequence).zfill(4)
            else:
                name = str(company_id.sudo().company_letter_code or 'XX') + transport + direction + master_value + current_year + current_month + str(current_sequence).zfill(4)

            values['name'] = name
            values['booking_hbl_number'] = name

        id_data = super(FreightOperation, self).create(values).id
        id = self.env['freight.operation'].browse(id_data)
        
        return id
    

    operation = fields.Selection([('direct', 'Direct'), ('house', 'House'), ('master', 'Master')], string='Operation', required=True, help="Select the type of operation. Direct is for direct shipments, House is for house bills, and Master is for master bills.")
    customer_service_user_id = fields.Many2one('res.users', string='Operation User')
    operation_user_id = fields.Many2one('res.users', string='Documentation User', domain=lambda self: [], required=True)
    declared_value_customs = fields.Char(default='AS PER INVOICE')

    internal_remarks = fields.Text()
    agent_remarks = fields.Text()