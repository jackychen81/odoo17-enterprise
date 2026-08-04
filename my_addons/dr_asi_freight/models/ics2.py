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
import openpyxl
from openpyxl import load_workbook
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, Alignment, Border, Side
from openpyxl.styles import PatternFill, colors
from openpyxl.styles import NamedStyle
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import time
import regex as rx

def encrypt_data(data, key):
    cipher = AES.new(key.encode('utf-8'), AES.MODE_ECB)
    padded_data = pad(data.encode('utf-8'), AES.block_size, style='pkcs7')
    encrypted_bytes = cipher.encrypt(padded_data)
    return encrypted_bytes.hex()

def decrypt_data(data, key):
    cipher = AES.new(key.encode('utf-8'), AES.MODE_ECB)
    decrypted_bytes = cipher.decrypt(bytes.fromhex(data))
    return decrypted_bytes.decode('utf-8').rstrip('\0')

_logger = logging.getLogger(__name__)


class FreightOperation(models.Model):
    _inherit = 'freight.operation'

    ics2_line_ids = fields.One2many('ics2.line', 'operation_id', string='ICS2 Lines', copy=False)
    ics2_type = fields.Selection([
        ('F14', 'F14'), 
        ('F15', 'F15'),
        ('F16', 'F16'),
        ('F17', 'F17'),
    ], string='ICS2 Type', copy=False)
    ics2_number = fields.Char(string='ICS2 MRN Number', tracking=True, copy=False)
    ics2_date = fields.Date(string='ICS2 Date', tracking=True, copy=False)

    ics2_upload = fields.Binary(string='ICS2 Upload', copy=False)
    ics2_upload_filename = fields.Char(string='ICS2 Upload Filename', copy=False)

    ics2_linktech_status = fields.Selection([
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('error', 'Error'),
    ], string='Linktech Status', default='pending', copy=False)

    ics2_linktech_error = fields.Text(string='Linktech Error', copy=False)
    ics2_linktech_trade_no = fields.Char(string='Linktech Trade No', tracking=True, copy=False)
    ics2_mbl_number = fields.Char(string='Linktech MBL No', compute='_compute_ics2_mbl_number', store=False, copy=False)

    ics2_certificate = fields.Binary(string='ICS2 Certificate', copy=False)
    ics2_certificate_filename = fields.Char(string='ICS2 Certificate Filename', copy=False)

    ics2_certificate_to_download = fields.Boolean(string='ICS2 Certificate to Download')
    
    @api.depends('booking_mbl_number')
    @api.onchange('booking_mbl_number')
    def _compute_ics2_mbl_number(self):
        for operation in self:
            if operation.booking_mbl_number and operation.shipping_line_id.ics2_ready:
                operation.ics2_mbl_number = operation.booking_mbl_number
                if not operation.shipping_line_id.ics2_keep_scac_code:
                    operation.ics2_mbl_number = operation.ics2_mbl_number.replace(operation.shipping_line_id.scac_code, '')
            else:
                operation.ics2_mbl_number = None

    def action_download_certificate_from_linktech(self):
        # Get API URL from system parameters
        api_url = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_api_url') + '/customs/certificate'

        if not api_url:
            raise UserError(_('Please set a linktech API url, contact your administrator'))

        for operation in self:
            # Get from company 
            company_id = operation.from_company_id

            # Get required parameters
            trade_code = company_id.ics2_linktech_trade_code
            if not trade_code:
                trade_code = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_trade_code')
            
            company_code = company_id.ics2_linktech_company_code
            
            encryption_key = company_id.ics2_linktech_encryption_key
            if not encryption_key:
                encryption_key = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_encryption_key')

            if not trade_code or not encryption_key:
                raise UserError(_('Please fill in the ICS2 Linktech trade code and encryption key, contact your administrator'))

            if not operation.ics2_type or not operation.ics2_number:
                raise UserError(_('ICS2 type and MRN number must be set before downloading certificate'))

            # Get declarant EORI
            ics2_linktech_declarant_eori = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_eori')
            if not ics2_linktech_declarant_eori:
                raise UserError(_('Please fill in the ICS2 Linktech declarant EORI, contact your administrator'))

            # Prepare business data for encryption
            business_data = {
                "fillingType": "ENS",
                "entryType": operation.ics2_type,
                "declarantEori": ics2_linktech_declarant_eori.replace(' ', ''),
                "hblNo": operation.booking_hbl_number,
                "mblNo": operation.ics2_mbl_number,
            }
            
            # For F17 type, we need carrierEori and mblNo instead of hblNo
            if operation.ics2_type == 'F17':
                carrier_eori = operation.shipping_line_id.eori
                if not carrier_eori:
                    raise UserError(_('Please fill in the EORI number for the shipping line'))
                
                business_data = {
                    "fillingType": "ENS",
                    "entryType": operation.ics2_type,
                    "declarantEori": ics2_linktech_declarant_eori.replace(' ', ''),
                    "carrierEori": carrier_eori.replace(' ', ''),
                    "mblNo": operation.ics2_mbl_number,
                }

            # Encrypt business data
            business_data_json = json.dumps(business_data)
            encrypted_data = encrypt_data(business_data_json, encryption_key)

            # Prepare headers and request body
            headers = {
                "tradeCode": trade_code,
                "Content-Type": "application/json"
            }
            
            if company_code:
                headers["companyCode"] = company_code
            else:
                raise UserError(_('Please fill in the ICS2 Linktech company code, contact your administrator'))

            body = {
                "charset": "UTF-8",
                "timestamp": int(time.time() * 1000),
                "tradeNo": f"{operation.name}_certificate_{int(time.time())}",
                "version": "1.0",
                "data": encrypted_data
            }

            try:
                response = requests.post(api_url, headers=headers, json=body, timeout=30)
                result = response.json()

                if result.get('code') == '000000':
                    # Process successful response
                    if result.get('data'):
                        
                        file_data_raw = result.get('data')
                        file_data = json.loads(file_data_raw) if isinstance(file_data_raw, str) else file_data_raw

                        file_name = file_data.get('fileName', 'ics2_certificate.pdf')
                        file_content = file_data.get('fileContent')

                        operation_certificate_filename = operation.ics2_certificate_filename or ''
                        
                        if file_content and file_name != operation_certificate_filename:
                            # Save certificate to operation
                            operation.write({
                                'ics2_certificate': file_content,
                                'ics2_certificate_filename': file_name
                            })
                            
                            # Log note to operation with the attachement
                            attachment = self.env['ir.attachment'].create({
                                'name': file_name,
                                'datas': file_content,
                                'res_model': 'freight.operation',
                                'res_id': operation.id,
                                'type': 'binary',
                            })

                            operation.message_post(body=_('ICS2 Certificate downloaded from Linktech'), attachment_ids=[attachment.id])

                            operation.ics2_certificate_to_download = False
                            # Return success message
                            return {
                                'type': 'ir.actions.client',
                                'tag': 'display_notification',
                                'params': {
                                    'title': _('Success'),
                                    'message': _('Certificate downloaded successfully'),
                                    'sticky': False,
                                    'type': 'success',
                                }
                            }

                        else:
                            raise UserError(_('No file content received from Linktech'))
                    else:
                        raise UserError(_('No data received from Linktech'))
                else:
                    error_message = result.get('msg', 'Unknown error')
                    raise UserError(_(f'Error downloading certificate: {error_message} / Payload: {dumps(body)} / Response: {dumps(result)} / Unencrypted: {business_data_json}'))
            
            except requests.RequestException as e:
                raise UserError(_(f'Connection error: {str(e)}'))


    def action_send_ics2_amendment_to_linktech(self):
        for operation in self:
            operation.action_send_ics2_to_linktech(amend=True)

    def action_send_ics2_to_linktech(self, amend=False):
        # api_url = 'https://edi.link-tech.com/api/customs/v2/manifest'
        # api_url = 'https://test-edi.link-tech.com/api/customs/v2/manifest'
        # get from system parameters
        api_url = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_api_url') + '/customs/v2/manifest'
        if not api_url:
            raise UserError(_('Please set a linktech API url, contact your administrator'))

        for operation in self:
            # get from company 
            company_id = operation.from_company_id

            #trade_code = 'ASSH'
            trade_code = company_id.ics2_linktech_trade_code
            if not trade_code:
                trade_code = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_trade_code')
            #company_code = 'ASSH'  # optional
            company_code = company_id.ics2_linktech_company_code
            #encryption_key = 'LeQCw1B1LNommxXk'
            encryption_key = company_id.ics2_linktech_encryption_key
            if not encryption_key:
                encryption_key = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_encryption_key')

            if not trade_code or not company_code or not encryption_key:
                raise UserError(_('Please fill in the ICS2 Linktech trade code, company code and encryption key, contact your administrator'))

            if not operation.ics2_mbl_number:
                raise UserError(_('Please make sure in the MBL number is set and the shipper is ICS2 ready'))

            ics2_linktech_declarant_name = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_name')
            ics2_linktech_declarant_eori = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_eori')
            ics2_linktech_declarant_address = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_address')
            ics2_linktech_declarant_street = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_street')
            ics2_linktech_declarant_city = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_city')
            ics2_linktech_declarant_country_code = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_country_code')
            ics2_linktech_declarant_post_code = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_post_code')
            ics2_linktech_declarant_email = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_email')

            if not ics2_linktech_declarant_name or not ics2_linktech_declarant_eori or not ics2_linktech_declarant_address or not ics2_linktech_declarant_street or not ics2_linktech_declarant_city or not ics2_linktech_declarant_country_code or not ics2_linktech_declarant_post_code or not ics2_linktech_declarant_email:
                raise UserError(_('Please fill in the ICS2 Linktech declarant information, contact your administrator'))

            headers = {
                'tradeCode': trade_code,
                'companyCode': company_code,
                'Content-Type': 'application/json'
            }

            if not len(operation.ics2_line_ids):
                operation.write({
                    'ics2_linktech_status': 'error',
                    'ics2_linktech_error': 'No ICS2 lines found'
                })
            else:
                basic_info_line = operation.ics2_line_ids[0]
                place_of_receipt_data = basic_info_line.place_of_receipt.split('-')

                if len(place_of_receipt_data) > 1:
                    place_of_receipt_code = place_of_receipt_data[0]
                    place_of_receipt_name = place_of_receipt_data[1]
                else:
                    place_of_receipt_code = ''
                    place_of_receipt_name = ''
                place_of_delivery_data = basic_info_line.place_of_delivery.split('-')
                if len(place_of_delivery_data) > 1:
                    place_of_delivery_code = place_of_delivery_data[0]
                    place_of_delivery_name = place_of_delivery_data[1]
                else:
                    place_of_delivery_code = ''
                    place_of_delivery_name = ''

                if not operation.customs_office_of_first_entry:
                    raise UserError(_('Please fill in the customs office of first entry'))

                if not operation.vessel_id.code:
                    raise UserError(_('Please fill in the IMO number for that vessel'))
                    
                carrier_eori = ''
                if operation.shipping_line_id.eori:
                    carrier_eori = operation.shipping_line_id.eori.replace(' ', '')
                
                if not carrier_eori:
                    raise UserError(_('Please fill in the EORI number for that shipping line'))

                payload = {
                    "operationCode": "Add",
                    "fillingType": "ENS",
                    "entryType": operation.ics2_type,
                    "memberState": operation.customs_office_of_first_entry.code,
                    'carrierEori': carrier_eori,
                    "declarantEori": ics2_linktech_declarant_eori.replace(' ', ''),
                    "declarant": {
                        "name": ics2_linktech_declarant_name,
                        "eoriNo": ics2_linktech_declarant_eori.replace(' ', ''),
                        "declarantEori": ics2_linktech_declarant_eori.replace(' ', ''),
                        "address1": ics2_linktech_declarant_address[0:69],
                        "streetNo": ics2_linktech_declarant_street,
                        "cityName": ics2_linktech_declarant_city,
                        "countryCode": ics2_linktech_declarant_country_code[0:2],
                        "postCode":  ics2_linktech_declarant_post_code,
                        "personType": "Legal",
                        "contacts": [
                            {
                                "email": ics2_linktech_declarant_email,
                            }
                        ]
                    },
                    "containerIndicator": True if operation.ics2_type in ['F14', 'F15'] else False,
                    "transportMode": "Maritime",
                    "mblNo": operation.ics2_mbl_number,
                    "hblNo": basic_info_line.hbl_number,
                    "vesselName": basic_info_line.vessel,
                    "voyage": basic_info_line.voyage,
                    "totalWeight": sum(float(line.gw_kgs or 0) for line in operation.ics2_line_ids),
                    "carrierName": basic_info_line.carrier,
                    "containers": [],
                    "goodsItems": [],
                    "vesselImo": operation.vessel_id.code if operation.vessel_id else '',
                    "vesselFlag": "",
                    "placeOfReceipt": {
                        "codeType": "UN",
                        "portCode": place_of_receipt_code,
                        "portName": place_of_receipt_name or "",
                    },
                    "placeOfDelivery": {
                        "codeType": "UN",
                        "portCode": place_of_delivery_code,
                        "portName": place_of_delivery_name or "",
                    },
                    "etd": operation.etd.strftime('%Y-%m-%d') if operation.etd else '',
                    "eta": operation.eta.strftime('%Y-%m-%d') if operation.eta else '',
                    "routingCountries": [{
                        "sequence": 1,
                        "countryCode": basic_info_line.place_of_receipt[0:2],
                    },
                    {
                        "sequence": 2,
                        "countryCode": basic_info_line.place_of_delivery[0:2],
                    }],
                    "paymentMethod": "D"
                }


                if amend:
                    payload["operationCode"] = "Amend"
                    payload["mrnNo"] = operation.ics2_number

                for line in operation.ics2_line_ids:
                    # check that container is not already in the list
                    if line.container_number and not any(d['containerNo'] == line.container_number for d in payload["containers"]):
                        payload["containers"].append(
                            {
                                "containerNo": line.container_number,
                                "containerType": line.container_type,
                                "emptyContainer": False,
                                "socIndicator": False,
                            }
                        )

                if basic_info_line.shipper_company:
                    payload["shipper"] = {
                        "name": basic_info_line.shipper_company,
                        "address1": basic_info_line.shipper_address[0:69],
                        "streetNo": basic_info_line.shipper_door_number,
                        "cityName": basic_info_line.shipper_city,
                        "countryCode": basic_info_line.shipper_country[0:2],
                        "postCode": basic_info_line.shipper_zip_code,
                        "personType": "Legal"
                    }

                if basic_info_line.consignee_company:
                    payload["consignee"] = {
                        "name": basic_info_line.consignee_company,
                        "address1": basic_info_line.consignee_address[0:69],
                        "streetNo": basic_info_line.consignee_door_number,
                        "cityName": basic_info_line.consignee_city,
                        "countryCode": basic_info_line.consignee_country[0:2],
                        "postCode": basic_info_line.consignee_zip_code,
                        "personType": "Legal",
                    }

                    if basic_info_line.consignee_eori:
                        payload["consignee"]["eoriNo"] = basic_info_line.consignee_eori.replace(' ', '')


                if basic_info_line.notify_company:
                    payload["notify"] = {
                        "name": basic_info_line.notify_company,
                        "address1": basic_info_line.notify_address[0:69],
                        "streetNo": basic_info_line.notify_door_number,
                        "cityName": basic_info_line.notify_city,
                        "countryCode": basic_info_line.notify_country[0:2],
                        "postCode": basic_info_line.notify_zip_code,
                        "personType": "Legal"
                    }

                if basic_info_line.seller_company:
                    payload["seller"] = {
                        "name": basic_info_line.seller_company,
                        "address1": basic_info_line.seller_address[0:69],
                        "streetNo": basic_info_line.seller_door_number,
                        "cityName": basic_info_line.seller_city,
                        "countryCode": basic_info_line.seller_country[0:2],
                        "postCode": basic_info_line.seller_zip_code,
                        "personType": "Legal"
                    }

                if not basic_info_line.seller_company:
                    # set same as shipper
                    payload["seller"] = {
                        "name": basic_info_line.shipper_company,
                        "address1": basic_info_line.shipper_address[0:69],
                        "streetNo": basic_info_line.shipper_door_number,
                        "cityName": basic_info_line.shipper_city,
                        "countryCode": basic_info_line.shipper_country[0:2],
                        "postCode": basic_info_line.shipper_zip_code,
                        "personType": "Legal"
                    }

                if basic_info_line.buyer_company:
                    payload["buyer"] = {
                        "name": basic_info_line.buyer_company,
                        "address1": basic_info_line.buyer_address[0:69],
                        "streetNo": basic_info_line.buyer_door_number,
                        "cityName": basic_info_line.buyer_city,
                        "countryCode": basic_info_line.buyer_country[0:2],
                        "postCode": basic_info_line.buyer_zip_code,
                        "personType": "Legal",
                    }

                    if basic_info_line.buyer_eori:
                        payload["buyer"]["eoriNo"] = basic_info_line.buyer_eori.replace(' ', '')

                if not basic_info_line.buyer_company:
                    # set same as consignee
                    payload["buyer"] = {
                        "name": basic_info_line.consignee_company,
                        "address1": basic_info_line.consignee_address[0:69],
                        "streetNo": basic_info_line.consignee_door_number,
                        "cityName": basic_info_line.consignee_city,
                        "countryCode": basic_info_line.consignee_country[0:2],
                        "postCode": basic_info_line.consignee_zip_code,
                        "personType": "Legal"
                    }

                    if basic_info_line.consignee_eori:
                        payload["buyer"]["eoriNo"] = basic_info_line.consignee_eori.replace(' ', '')
                    
                if basic_info_line.notify_company:
                    payload["notify"] = {
                        "name": basic_info_line.notify_company,
                        "address1": basic_info_line.notify_address[0:69],
                        "streetNo": basic_info_line.notify_door_number,
                        "cityName": basic_info_line.notify_city,
                        "countryCode": basic_info_line.notify_country[0:2],
                        "postCode": basic_info_line.notify_zip_code,
                        "personType": "Legal"
                    }

                for idx, line in enumerate(operation.ics2_line_ids):
                    itemData = {
                            "sequence": idx + 1,
                            "htsCode": line.hscode[:6] if line.hscode else '',
                            "quantity": int(line.quantity or 0),
                            "unitType": line.unit[0:2] if len(line.unit) > 1 else '',
                            "weight": float(line.gw_kgs or 0),
                            "weightUnit": "K",
                            "commodityDescription": line.commodity,
                            "marks": line.marks,
                            "containerReferences": [{
                                "containerNo": line.container_number
                            }] if line.container_number else [],
                    }
                    if line.cus_code:
                        itemData['cusCode'] = line.cus_code

                    payload['goodsItems'].append(itemData)

                payload_json = json.dumps(payload, ensure_ascii=False, indent=4)
                encrypted_payload = encrypt_data(payload_json, encryption_key)

                body = {
                    "charset": "UTF-8",
                    "timestamp": int(time.time()),
                    "tradeNo": f"{operation.name}_{int(time.time())}",
                    "version": "2.0",
                    "data": encrypted_payload
                }

                try:
                    response = requests.post(api_url, headers=headers, json=body, timeout=30)
                    result = response.json()

                    if result.get('code') == '000000':
                        # result is {'code': '000000', 'msg': '处理成功', 'tradeNo': 'NBSE25030184_1743131863', 'timestamp': '1743131864425', 'data': 'A16C138208114A6CB9E9CECAA2BBA3E4'}
                        # extract the tradeNo and write it in ics2_linktech_trade_no
                        operation.write({
                            'ics2_linktech_status': 'success',
                            'ics2_linktech_error': str(result) + str(payload_json or ''),
                            'ics2_linktech_trade_no': result.get('tradeNo'),
                        })
                        
                    else:
                        operation.write({
                            'ics2_linktech_status': 'error',
                            'ics2_linktech_error': result.get('msg', 'Unknown error') + str(payload_json or '')
                        })
                except requests.RequestException as e:
                    operation.write({
                        'ics2_linktech_status': 'error',
                        'ics2_linktech_error': str(e) + '\n' + payload_json
                    })

    def process_ics2_file(self):
        for operation in self:
            if operation.ics2_upload:
                '''
                ics2_upload is an xlsx file with several tabs, we need to first find the tab with the correct ics2_type which is the title of the tab
                then we need to read the data from that tab and create the ics2.line records

                Header for each type (line 3 and 4, so process from line 5)

                --- F14 ---
                Basic Information										Goods Information										Shipper						Consignee						Notify					
                *Declarant EORI	*Supplementary Declarant EORI	*Carrier	*Customs Office of First Entry 	*Place of Receipt	*Place of Delivery	*MBL #	*HBL #	*Vessel	*Voyage	*Container#	*Container Type	*Marks	*Commodity	*HScode	*Quantity	*Unit	*GW(KGS)	UNDG Code	CUS Code	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#

                --- F15 ---
                Basic Information									Goods Information										Shipper						Consignee						Seller						Buyer						Notify					
                *Declarant EORI	*Carrier	*Customs Office of First Entry 	*Place of Receipt	*Place of Delivery	*MBL #	*HBL #	*Vessel	*Voyage	*Container#	*Container Type	*Marks	*Commodity	*HScode	*Quantity	*Unit	*GW(KGS)	UNDG Code	CUS Code	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#

                --- F16 ---
                Basic Information					Seller						Buyer					
                *Declarant EORI	*Carrier	*Customs Office of First Entry 	*MBL #	*HBL #	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#

                --- F17 ---
                Basic Information				Seller						Buyer					
                *Declarant EORI	*Carrier	*Customs Office of First Entry 	*MBL #	*Company	*Address	*Country	*City	*Zip Code	*Door#	*Company	*Address	*Country	*City	*Zip Code	*Door#
                '''
                operation.ics2_line_ids.unlink()
                ics2_lines = []
                ics2_type = operation.ics2_type
                ics2_upload = base64.b64decode(operation.ics2_upload)
                ics2_upload_filename = operation.ics2_upload_filename


                ics2_linktech_declarant_eori = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_declarant_eori')
           
                if not ics2_linktech_declarant_eori:
                    raise UserError(_('Please fill in the ICS2 Linktech declarant information, contact your administrator'))
                
                wb = load_workbook(io.BytesIO(ics2_upload))
                for sheet in wb.sheetnames:
                    if sheet == ics2_type:
                        ws = wb[sheet]
                        for row in ws.iter_rows(min_row=5, values_only=True):
                            if ics2_type == 'F17':
                                ics2_lines.append({
                                    'operation_id': operation.id,
                                    'declarant_eori': row[0],
                                    'carrier': row[1],
                                    'customs_office_of_first_entry': row[2],
                                    'mbl_number': row[3],
                                    'seller_company': row[4],
                                    'seller_address': row[5],
                                    'seller_country': row[6],
                                    'seller_city': row[7],
                                    'seller_zip_code': row[8],
                                    'seller_door_number': row[9],
                                    'buyer_company': row[10],
                                    'buyer_address': row[11],
                                    'buyer_country': row[12],
                                    'buyer_city': row[13],
                                    'buyer_zip_code': row[14],
                                    'buyer_door_number': row[15],
                                    'buyer_eori': row[16],
                                })

                            elif ics2_type == 'F16':
                                ics2_lines.append({
                                    'operation_id': operation.id,
                                    'declarant_eori': row[0],
                                    'carrier': row[1],
                                    'customs_office_of_first_entry': row[2],
                                    'mbl_number': row[3],
                                    'hbl_number': row[4],
                                    'seller_company': row[5],
                                    'seller_address': row[6],
                                    'seller_country': row[7],
                                    'seller_city': row[8],
                                    'seller_zip_code': row[9],
                                    'seller_door_number': row[10],
                                    'buyer_company': row[11],
                                    'buyer_address': row[12],
                                    'buyer_country': row[13],
                                    'buyer_city': row[14],
                                    'buyer_zip_code': row[15],
                                    'buyer_door_number': row[16],
                                    'buyer_eori': row[17],
                                })

                            elif ics2_type == 'F15':
                                ics2_lines.append({
                                    'operation_id': operation.id,
                                    'declarant_eori': row[0],
                                    'carrier': row[1],
                                    'customs_office_of_first_entry': row[2],
                                    'place_of_receipt': row[3],
                                    'place_of_delivery': row[4],
                                    'mbl_number': row[5],
                                    'hbl_number': row[6],
                                    'vessel': row[7],
                                    'voyage': row[8],
                                    'container_number': row[9],
                                    'container_type': row[10],
                                    'marks': row[11],
                                    'commodity': row[12],
                                    'hscode': row[13],
                                    'quantity': row[14],
                                    'unit': row[15],
                                    'gw_kgs': row[16],
                                    'undg_code': row[17],
                                    'cus_code': row[18],
                                    'shipper_company': row[19],
                                    'shipper_address': row[20],
                                    'shipper_country': row[21],
                                    'shipper_city': row[22],
                                    'shipper_zip_code': row[23],
                                    'shipper_door_number': row[24],
                                    'consignee_company': row[25],
                                    'consignee_address': row[26],
                                    'consignee_country': row[27],
                                    'consignee_city': row[28],
                                    'consignee_zip_code': row[29],
                                    'consignee_door_number': row[30],
                                    'consignee_eori': row[31],
                                    'seller_company': row[32],
                                    'seller_address': row[33],
                                    'seller_country': row[34],
                                    'seller_city': row[35],
                                    'seller_zip_code': row[36],
                                    'seller_door_number': row[37],
                                    'buyer_company': row[38],
                                    'buyer_address': row[39],
                                    'buyer_country': row[40],
                                    'buyer_city': row[41],
                                    'buyer_zip_code': row[42],
                                    'buyer_door_number': row[43],
                                    'buyer_eori': row[44],
                                    'notify_company': row[45],
                                    'notify_address': row[46],
                                    'notify_country': row[47],
                                    'notify_city': row[48],
                                    'notify_zip_code': row[49],
                                    'notify_door_number': row[50],
                                })

                            elif ics2_type == 'F14':
                                ics2_lines.append({
                                    'operation_id': operation.id,
                                    'declarant_eori': row[0],
                                    'carrier': row[1],
                                    'customs_office_of_first_entry': row[2],
                                    'place_of_receipt': row[3],
                                    'place_of_delivery': row[4],
                                    'mbl_number': row[5],
                                    'hbl_number': row[6],
                                    'vessel': row[7],
                                    'voyage': row[8],
                                    'container_number': row[9],
                                    'container_type': row[10],
                                    'marks': row[11],
                                    'commodity': row[12],
                                    'hscode': row[13],
                                    'quantity': row[14],
                                    'unit': row[15],
                                    'gw_kgs': row[16],
                                    'undg_code': row[17],
                                    'cus_code': row[18],
                                    'shipper_company': row[19],
                                    'shipper_address': row[20],
                                    'shipper_country': row[21],
                                    'shipper_city': row[22],
                                    'shipper_zip_code': row[23],
                                    'shipper_door_number': row[24],
                                    'consignee_company': row[25],
                                    'consignee_address': row[26],
                                    'consignee_country': row[27],
                                    'consignee_city': row[28],
                                    'consignee_zip_code': row[29],
                                    'consignee_door_number': row[30],
                                    'notify_company': row[31],
                                    'notify_address': row[32],
                                    'notify_country': row[33],
                                    'notify_city': row[34],
                                    'notify_zip_code': row[35],
                                    'notify_door_number': row[36],
                                })
                            
                for line in ics2_lines:
                    if line.get('seller_company') or line.get('quantity'):
                        self.env['ics2.line'].create(line)

                for line in operation.ics2_line_ids:
                   
                    if line.seller_company or line.quantity:
                        # fill basic data from the operation
                        if not line.declarant_eori:
                            line.declarant_eori = ics2_linktech_declarant_eori
                        if not line.carrier:
                            line.carrier = operation.shipping_line_id.name
                        if not line.place_of_receipt:
                            line.place_of_receipt = (operation.source_location_id.code or '')+ '-' + (operation.source_location_id.name or '')
                        if not line.place_of_delivery:
                            line.place_of_delivery = (operation.final_destination_id.code or '') + '-' + (operation.final_destination_id.name or '')
                        if not line.customs_office_of_first_entry:
                            line.customs_office_of_first_entry = operation.customs_office_of_first_entry.code
                        if not line.mbl_number:
                            line.mbl_number = operation.ics2_mbl_number
                        if not line.hbl_number:
                            line.hbl_number = operation.booking_hbl_number
                        if not line.vessel:
                            line.vessel = operation.vessel_id.name
                        if not line.voyage:
                            line.voyage = operation.voyage_no
                    # remove empty lines
                    else:
                        line.unlink()

class Ics2Lines(models.Model):
    _name = 'ics2.line'
    _description = 'Freight Operation ICS Lines'

    operation_id = fields.Many2one('freight.operation', string='Operation')
    ics2_type = fields.Selection(related='operation_id.ics2_type', string='ICS2 Type')
    declarant_eori = fields.Char(string='Declarant EORI')
    carrier = fields.Char(string='Carrier')
    customs_office_of_first_entry = fields.Char(string='Customs Office of First Entry')
    place_of_receipt = fields.Char(string='Place of Receipt')
    place_of_delivery = fields.Char(string='Place of Delivery')
    mbl_number = fields.Char(string='MBL #')
    hbl_number = fields.Char(string='HBL #')
    vessel = fields.Char(string='Vessel')
    voyage = fields.Char(string='Voyage')
    container_number = fields.Char(string='Container#')
    container_type = fields.Char(string='Container Type')
    marks = fields.Char(string='Marks')
    commodity = fields.Char(string='Commodity')
    hscode = fields.Char(string='HScode')
    quantity = fields.Char(string='Quantity')
    unit = fields.Char(string='Unit')
    gw_kgs = fields.Char(string='GW(KGS)')
    undg_code = fields.Char(string='UNDG Code')
    cus_code = fields.Char(string='CUS Code')
    shipper_company = fields.Char(string='Shipper Company')
    shipper_address = fields.Char(string='Shipper Address')
    shipper_country = fields.Char(string='Shipper Country')
    shipper_city = fields.Char(string='Shipper City')
    shipper_zip_code = fields.Char(string='Shipper Zip Code')
    shipper_door_number = fields.Char(string='Shipper Door#')
    consignee_company = fields.Char(string='Consignee Company')
    consignee_address = fields.Char(string='Consignee Address')
    consignee_country = fields.Char(string='Consignee Country')
    consignee_city = fields.Char(string='Consignee City')
    consignee_zip_code = fields.Char(string='Consignee Zip Code')
    consignee_door_number = fields.Char(string='Consignee Door#')
    consignee_eori = fields.Char(string='Consignee EORI')
    seller_company = fields.Char(string='Seller Company')
    seller_address = fields.Char(string='Seller Address')
    seller_country = fields.Char(string='Seller Country')
    seller_city = fields.Char(string='Seller City')
    seller_zip_code = fields.Char(string='Seller Zip Code')
    seller_door_number = fields.Char(string='Seller Door#')
    buyer_company = fields.Char(string='Buyer Company')
    buyer_address = fields.Char(string='Buyer Address')
    buyer_country = fields.Char(string='Buyer Country')
    buyer_city = fields.Char(string='Buyer City')
    buyer_zip_code = fields.Char(string='Buyer Zip Code')
    buyer_door_number = fields.Char(string='Buyer Door#')
    buyer_eori = fields.Char(string='Buyer EORI')
    notify_company = fields.Char(string='Notify Company')
    notify_address = fields.Char(string='Notify Address')
    notify_country = fields.Char(string='Notify Country')
    notify_city = fields.Char(string='Notify City')
    notify_zip_code = fields.Char(string='Notify Zip Code')
    notify_door_number = fields.Char(string='Notify Door#')

class LinktechLog(models.Model):
    _name = 'linktech.log'
    _description = 'Linktech Log'

    date = fields.Datetime(string='Date', default=fields.Datetime.now, required=True)
    log_type = fields.Selection([
        ('ics2_notification', 'ICS2 Notification'),
    ], string='Type', required=True)
    request_content = fields.Text(string='Content', required=True)
    decrypted_data = fields.Text(string='Decrypted Data')
    hbl_number = fields.Char(string='HBL #')
    mrn_number = fields.Char(string='MRN #')

    def action_decrypt_data(self):
        for record in self:
            data = json.loads(record.request_content)
            encrypted_data = data.get('data')
            encryption_key = self.env['ir.config_parameter'].sudo().get_param('asi_dr_asi_freight.ics2_linktech_encryption_key')
            
            decrypted_data = decrypt_data(encrypted_data, encryption_key)
            decrypted_data = rx.sub(r'\p{C}', '', decrypted_data)
            
            record.sudo().update({
                'decrypted_data': decrypted_data
            })

            # decrypted_data: 	{"fillingType":"ENS","entryType":"F15","noticeType":"RESULT","mblNo":"MEDUGQ782948","hblNo":"NBSE25030503","mrnNo":"25BE01000KTI2Y4AT0","declarantEori":"FRCN1215968050001","carrierEori":"FR39054982200083","code":"IE3R01","message":"ENS Registration Response","eventTime":"2025-03-28 12:35","customsTime":"2025-03-28 04:35"}

            if record.decrypted_data:
                try:
                    decrypted_data = json.loads(record.decrypted_data, strict=False)
                    record.sudo().update({
                        'hbl_number': decrypted_data.get('hblNo'),
                        'mrn_number': decrypted_data.get('mrnNo')
                    })

                    #look for freight.operation with name hbl_number
                    if decrypted_data.get('hblNo'):
                        operation = self.env['freight.operation'].sudo().search([('name', '=', decrypted_data.get('hblNo'))], limit=1)
                        if operation and  decrypted_data.get('mrnNo'):
                            operation.sudo().update({
                                'ics2_date': decrypted_data.get('eventTime'),
                                'ics2_number': decrypted_data.get('mrnNo'),
                            })

                            operation.ics2_certificate_to_download = True
                            try:
                                operation.action_ics2_download_certificate()
                            except Exception as e:
                                _logger.error(f"Error downloading ICS2 certificate: {e}")
                        else:
                            _logger.warning(f"Operation with HBL {decrypted_data.get('hblNo')} not found")
                except json.JSONDecodeError as e:
                    _logger.error(f"Error decoding JSON: {e}")
                    # record.sudo().update({
                    #     'decrypted_data': 'Error decoding JSON: ' + str(e)
                    # })
