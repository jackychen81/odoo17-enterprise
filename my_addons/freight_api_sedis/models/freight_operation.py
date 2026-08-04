# -*- coding: utf-8 -*-
import logging
import json
import requests
import socket
import base64
import io
import time
from pathlib import Path
from ftplib import FTP, FTP_TLS

try:
    import paramiko
except ImportError:
    paramiko = None

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FreightOperation(models.Model):
    _inherit = 'freight.operation'

    # SEDIS-specific: extend api_status with prealert_sent
    api_status = fields.Selection(
        selection_add=[
            ('prealert_sent', 'Prealert Sent'),
        ],
        ondelete={'prealert_sent': 'set default'},
    )

    # SEDIS-specific computed field
    is_sedis_api = fields.Boolean(
        string='Is SEDIS API',
        compute='_compute_is_sedis_api',
        store=True,
    )

    @api.depends('freight_api_credential_id', 'freight_api_credential_id.provider')
    def _compute_is_sedis_api(self):
        for rec in self:
            credential = rec._get_api_credential(provider='sedis')
            rec.is_sedis_api = bool(credential)

    def _compute_can_send_api_prealert(self):
        """SEDIS prealert logic"""
        super()._compute_can_send_api_prealert()
        for rec in self:
            if not rec.is_sedis_api:
                continue
            if rec.operation == 'master':
                rec.can_send_api_prealert = False
                active_houses = rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled)
                ready_houses = active_houses.filtered(
                    lambda x: x.api_status in ['sent', 'prealert_sent']
                )
                if len(ready_houses) == len(active_houses) and len(active_houses) > 0:
                    rec.can_send_api_prealert = True
            elif rec.operation == 'house':
                rec.can_send_api_prealert = False
            else:
                rec.can_send_api_prealert = rec.api_status not in ['draft', False]

    def _compute_can_reset_api_status(self):
        """SEDIS reset logic"""
        super()._compute_can_reset_api_status()
        for rec in self:
            if not rec.is_sedis_api:
                continue
            can_reset = False
            if rec.operation == 'master':
                house_operations = self.env['freight.operation'].search([
                    ('master_bill_id', '=', rec.id)
                ])
                statuses = set(house_operations.mapped('api_status'))
                if statuses.issubset({'sent', 'prealert_sent'}) and len(statuses) > 1:
                    can_reset = True
            rec.with_context(bypass_operation_status=True).can_reset_api_status = can_reset

    def action_reset_api_status(self):
        """Reset SEDIS API status"""
        for rec in self:
            if rec.is_sedis_api and rec.can_reset_api_status:
                house_operations = self.env['freight.operation'].search([
                    ('master_bill_id', '=', rec.id)
                ])
                for house in house_operations:
                    if house.api_status == 'prealert_sent':
                        house.with_context(bypass_operation_status=True).api_status = 'sent'
            else:
                super().action_reset_api_status()

    def action_send_api_booking(self):
        """Send SEDIS booking"""
        for rec in self:
            if rec.is_sedis_api:
                rec.action_sedis_api(prealert=False)
            else:
                super().action_send_api_booking()

    def action_send_api_prealert(self):
        """Send SEDIS prealert"""
        for rec in self:
            if rec.is_sedis_api:
                rec.with_context(bypass_operation_status=True).action_sedis_api(prealert=True)
            else:
                super().action_send_api_prealert()

    def action_sedis_api(self, prealert=False):
        for rec in self:
            error_list = []

            if rec.operation == 'master':
                active_houses = rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled)
                ready_houses = active_houses.filtered(lambda x: x.api_status == 'sent')
                
                if len(ready_houses) == len(active_houses):
                    for house in active_houses:
                        house.with_context(bypass_operation_status=True).action_sedis_api_house(
                            from_operation='master', prealert=prealert
                        )

                sent_houses = active_houses.filtered(lambda x: x.api_status == 'prealert_sent')
                if len(sent_houses) == len(active_houses):
                    rec.with_context(bypass_operation_status=True).api_status = 'prealert_sent'
                    rec.send_sedis_prealert_email()

                # Check ETA for all houses
                for house in active_houses:
                    if prealert and not house.eta:
                        error_list.append(_('Please set ETA for House Bill: ') + house.name)

            # Validation
            if prealert and not rec.eta:
                error_list.append(_('Please set ETA before sending prealert'))

            if not rec.cargo_ready_date:
                error_list.append('Cargo Ready Date')

            if not rec.consignee_id.vat:
                error_list.append('Consignee (with proper VAT number)')

            if not rec.incoterm:
                error_list.append('Incoterm')

            if not rec.commodities_en:
                error_list.append('Commodities')

            if not rec.source_location_id:
                error_list.append('POL')

            if not rec.destination_location_id:
                error_list.append('POD')

            if not rec.package_count:
                error_list.append('Package Count')

            if not rec.gross_weight:
                error_list.append('Gross Weight')

            if not rec.volume:
                error_list.append('Volume')

            if rec.operation != 'house' and not len(rec.freight_packages):
                error_list.append('Initial Packing List Data')

            if rec.operation == 'house' and not len(rec.freight_operation_item_lines_house):
                error_list.append('Initial Packing List Data')

            if error_list and rec.operation != 'master':
                raise UserError('The following data is not set: ' + ', '.join(error_list))

            if rec.operation == 'house':
                rec.action_sedis_api_house(from_operation='house', prealert=prealert)

            if rec.operation == 'house_master':
                rec.action_sedis_api_house(from_operation='house_master', prealert=prealert)
                if rec.api_status == 'prealert_sent':
                    rec.send_sedis_prealert_email()

    def action_sedis_api_house(self, from_operation=None, prealert=False):
        for rec in self:
            if not rec.is_sedis_api:
                continue

            credential = rec._get_api_credential(provider='sedis')
            if not credential:
                raise UserError(_('No SEDIS credential found for this operation'))

            sedis_agence_code = credential.agency_code
            if not sedis_agence_code:
                raise UserError(_('The SEDIS credential does not have an agency code configured'))

            if not credential.api_enabled:
                # Debug mode - show data without sending
                data = rec._prepare_sedis_payload(sedis_agence_code, prealert)
                raise UserError(_('SEDIS API disabled. Data: %s') % json.dumps(data, indent=4))

            if not credential.api_endpoint or not credential.api_token:
                raise UserError(_('SEDIS API endpoint or token not configured'))

            # Prepare and send data
            data = rec._prepare_sedis_payload(sedis_agence_code, prealert)
            headers = {
                'Authorization': 'Bearer ' + credential.api_token,
                'Content-Type': 'application/json'
            }
            
            _logger.info('SEDIS API Request: %s', data)

            if not rec.api_status or rec.api_status in ['draft', 'sent'] and not prealert:
                start_time = time.time()
                try:
                    response = requests.post(
                        credential.api_endpoint, 
                        headers=headers, 
                        data=json.dumps(data)
                    )
                    duration_ms = int((time.time() - start_time) * 1000)
                    self.env['freight.api.log'].log_request(
                        credential=credential,
                        endpoint=credential.api_endpoint,
                        method='POST',
                        request_headers=headers,
                        request_body=data,
                        response_code=response.status_code,
                        response_headers=dict(response.headers),
                        response_body=response.text,
                        duration_ms=duration_ms,
                        state='success' if response.ok else 'error',
                        operation=rec
                    )
                except Exception as e:
                    duration_ms = int((time.time() - start_time) * 1000)
                    self.env['freight.api.log'].log_request(
                        credential=credential,
                        endpoint=credential.api_endpoint,
                        method='POST',
                        request_headers=headers,
                        request_body=data,
                        duration_ms=duration_ms,
                        state='error',
                        error_message=str(e),
                        operation=rec
                    )
                    raise e

                _logger.info('SEDIS RESPONSE DRAFT: %s', response.text)
                response_data = json.loads(response.text)
                rec.api_response_data = str(response_data)
                
                if 'sedis_booking_number' in response_data and response_data['sedis_booking_number']:
                    rec.api_booking_id = response_data['sedis_booking_number']
                    rec.api_status = 'sent'
                    self.env.cr.commit()
                    rec.send_sedis_booking_internal_email()
                else:
                    if 'error_message' in response_data and response_data['error_message']:
                        raise UserError('SEDIS Error: ' + str(response_data['error_message']))
                    else:
                        raise UserError('SEDIS Error: ' + str(response_data))

            elif rec.api_status == 'sent' and prealert:
                if from_operation == 'house':
                    raise UserError(_('Please send the prealert for the master bill'))

                start_time = time.time()
                try:
                    response = requests.post(
                        credential.api_endpoint, 
                        headers=headers, 
                        data=json.dumps(data)
                    )
                    duration_ms = int((time.time() - start_time) * 1000)
                    self.env['freight.api.log'].log_request(
                        credential=credential,
                        endpoint=credential.api_endpoint,
                        method='POST',
                        request_headers=headers,
                        request_body=data,
                        response_code=response.status_code,
                        response_headers=dict(response.headers),
                        response_body=response.text,
                        duration_ms=duration_ms,
                        state='success' if response.ok else 'error',
                        operation=rec
                    )
                except Exception as e:
                    duration_ms = int((time.time() - start_time) * 1000)
                    self.env['freight.api.log'].log_request(
                        credential=credential,
                        endpoint=credential.api_endpoint,
                        method='POST',
                        request_headers=headers,
                        request_body=data,
                        duration_ms=duration_ms,
                        state='error',
                        error_message=str(e),
                        operation=rec
                    )
                    raise e

                _logger.info('SEDIS RESPONSE PREALERT: %s', response.text)
                response_data = json.loads(response.text)
                rec.api_response_data = str(response_data)
                
                if 'sedis_booking_number' in response_data and response_data['sedis_booking_number'] and not rec.api_booking_id:
                    rec.api_booking_id = response_data['sedis_booking_number']
                    self.env.cr.commit()
                elif 'statut' in response_data and response_data['statut'] != 'Error':
                    rec.api_status = 'prealert_sent'
                    self.env.cr.commit()
                elif 'error_message' in response_data and response_data['error_message']:
                    raise UserError('SEDIS Error: ' + str(response_data['error_message']))
                else:
                    raise UserError('SEDIS Error: ' + str(response_data))

    def _prepare_sedis_payload(self, sedis_agence_code, prealert=False):
        """Prepare SEDIS API payload"""
        self.ensure_one()
        rec = self

        transport_mode = rec.transport
        scac_code = rec.shipping_line_id.scac_code if rec.shipping_line_id else ''

        if rec.transport == 'ocean':
            transport_mode = 'sea'
        elif rec.transport == 'air':
            transport_mode = 'air'
        elif rec.transport == 'rail':
            transport_mode = 'rail'
        elif rec.transport == 'truck':
            transport_mode = 'truck'

        lcl = rec.ocean_shipment_type in ['lcl', 'conso_lcl']

        incoterm_place = ''
        if rec.incoterm_place:
            incoterm_place = rec.incoterm_place.name
        if not incoterm_place and rec.incoterm_place_manual:
            incoterm_place = rec.incoterm_place_manual

        data = {
            'Booking_Nr': rec.name or '',
            'Booking_Master_Nr': rec.master_bill_id.name or '' if rec.master_bill_id else '',
            'Cargo_Ready_Date': rec.cargo_ready_date and str(rec.cargo_ready_date) or '',
            'PO_Number': rec.po_no or '',
            'SO_Number': rec.booking_so_no or '',
            'Status': '',
            'Company': {
                'SCAC': scac_code or '',
                'Name': rec.shipping_line_id.name or '' if rec.shipping_line_id else '',
                'AIRLINE_CODE': rec.airline_id.code or '' if rec.airline_id else '',
            },
            'Office': {
                'ID': rec.company_id.company_letter_code or '',
                'Name': rec.company_id.name or '',
                'Address': rec.company_id.street or '',
                'City': rec.company_id.city or '',
                'Postal_Code': rec.company_id.zip or '',
                'Country_Code': rec.company_id.country_id.code or '' if rec.company_id.country_id else ''
            },
            'Customer': {
                'ID': rec.consignee_id.vat or '' if rec.consignee_id else '',
                'Name': rec.consignee_id.name or '' if rec.consignee_id else '',
                'Address': rec.consignee_id.street or '' if rec.consignee_id else '',
                'City': rec.consignee_id.city or '' if rec.consignee_id else '',
                'Postal_Code': rec.consignee_id.zip or '' if rec.consignee_id else '',
                'Country_Code': rec.consignee_id.country_id.code or '' if rec.consignee_id and rec.consignee_id.country_id else ''
            },
            'Shipper': {
                'ID': rec.shipper_id.id or '' if rec.shipper_id else '',
                'Name': rec.shipper_id.name or '' if rec.shipper_id else '',
                'Address': rec.shipper_id.street or '' if rec.shipper_id else '',
                'City': rec.shipper_id.city or '' if rec.shipper_id else '',
                'Postal_Code': rec.shipper_id.zip or '' if rec.shipper_id else '',
                'Country_Code': rec.shipper_id.country_id.code or '' if rec.shipper_id and rec.shipper_id.country_id else ''
            },
            'Maker': {},
            'CodeAgence': sedis_agence_code or '',
            'Incoterm': rec.incoterm.code or '' if rec.incoterm else '',
            'Incoterm_Place': incoterm_place or '',
            'Pol_Code': rec.source_location_id.code or '' if rec.source_location_id else '',
            'Pod_Code': rec.destination_location_id.code or '' if rec.destination_location_id else '',
            'Transport_Mode': transport_mode or '',
            'Container_List': [],
            'Road': [],
            'ATD': rec.atd and str(rec.atd) or '',
            'ATA': rec.ata and str(rec.ata) or '',
            'Deal': rec.carrier_contract_no or '',
            'OBL': rec.booking_mbl_number or '',
            'TBL': rec.name or '',
            'LCL': lcl,
        }

        # Build Road data
        road_count = 1
        
        if rec.booking_feeder_vessel_id:
            data['Road'].append({
                'POL_Code': rec.booking_feeder_port_of_loading_id.code or '' if rec.booking_feeder_port_of_loading_id else '',
                'ETR': '',
                'ETD': str((rec.booking_feeder_atd and rec.booking_feeder_atd.date()) or 
                          (rec.booking_feeder_etd and rec.booking_feeder_etd.date()) or ''),
                'ETA': rec.booking_feeder_eta and str(rec.booking_feeder_eta.date()) or '',
                'ENS': '',
                'CLG': '',
                'Vessel': {
                    'Vessel_Imo': rec.booking_feeder_vessel_id.code or '',
                    'Vessel_Name': rec.booking_feeder_vessel_id.name or '',
                    'ID': '',
                },
                'Transport_Mode': transport_mode or '',
                'POD_Code': rec.booking_feeder_port_of_arrival_id.code or '' if rec.booking_feeder_port_of_arrival_id else '',
                'Road_Nr': road_count,
                'Trip': ''
            })
            road_count += 1

        if rec.port_of_transshipment_id:
            data['Road'].append({
                'POL_Code': rec.source_location_id.code or '' if rec.source_location_id else '',
                'ETR': '',
                'ETD': rec.etd and str(rec.etd) or '',
                'ETA': rec.transhipment_arrival_date and str(rec.transhipment_arrival_date) or '',
                'ENS': rec.booking_document_cutoff_date and str(rec.booking_document_cutoff_date) or '',
                'CLG': rec.booking_yard_cutoff_date and str(rec.booking_yard_cutoff_date) or '',
                'Vessel': {
                    'Vessel_Imo': '',
                    'Vessel_Name': rec.precarriage_details or '',
                    'ID': '',
                },
                'Transport_Mode': transport_mode or '',
                'POD_Code': rec.port_of_transshipment_id.code or '',
                'Road_Nr': road_count,
                'Trip': ''
            })
            road_count += 1
            source_location = rec.port_of_transshipment_id

            data['Road'].append({
                'POL_Code': source_location.code or '',
                'ETR': '',
                'ETD': rec.transhipment_arrival_date and str(rec.transhipment_arrival_date) or '',
                'ETA': rec.eta and str(rec.eta) or '',
                'ENS': '',
                'CLG': '',
                'Vessel': {
                    'Vessel_Imo': rec.vessel_id.code or '' if rec.vessel_id else '',
                    'Vessel_Name': rec.vessel_id.name or '' if rec.vessel_id else '',
                    'Vessel_Mmsi': rec.vessel_id.global_zone or '' if rec.vessel_id else '',
                    'ID': '',
                },
                'Transport_Mode': transport_mode or '',
                'POD_Code': rec.destination_location_id.code or '' if rec.destination_location_id else '',
                'Road_Nr': road_count,
                'Trip': rec.voyage_no or '',
                'Service_Line_Code': rec.shipping_line_service_code or '' if hasattr(rec, 'shipping_line_service_code') else ''
            })
        else:
            source_location = rec.source_location_id
            data['Road'].append({
                'POL_Code': source_location.code or '' if source_location else '',
                'ETR': '',
                'ETD': rec.etd and str(rec.etd) or '',
                'ETA': rec.eta and str(rec.eta) or '',
                'ENS': rec.booking_document_cutoff_date and str(rec.booking_document_cutoff_date) or '',
                'CLG': rec.booking_yard_cutoff_date and str(rec.booking_yard_cutoff_date) or '',
                'Vessel': {
                    'Vessel_Imo': rec.vessel_id.code or '' if rec.vessel_id else '',
                    'Vessel_Name': rec.vessel_id.name or '' if rec.vessel_id else '',
                    'Vessel_Mmsi': rec.vessel_id.global_zone or '' if rec.vessel_id else '',
                    'ID': '',
                },
                'Transport_Mode': transport_mode or '',
                'POD_Code': rec.destination_location_id.code or '' if rec.destination_location_id else '',
                'Road_Nr': road_count,
                'Trip': rec.voyage_no or '',
                'Service_Line_Code': rec.shipping_line_service_code or '' if hasattr(rec, 'shipping_line_service_code') else ''
            })

        # Build Container List
        if rec.operation == 'house':
            packages = rec.freight_operation_item_lines_house.mapped('master_item_line_package_id')
            if not packages:
                data['Container_List'].append({
                    'ID': '#',
                    'NAME': '#',
                    'SEAL': '',
                    'TYPE': '',
                    'LCL': True,
                    'VOLUME': rec.volume or '',
                    'WEIGHT': rec.gross_weight or '',
                    'PACKAGE': rec.package_count or '',
                    'PRODUCT_LIST': []
                })
                for product in rec.freight_operation_item_lines_house.filtered(
                    lambda x: not x.master_item_line_package_id
                ):
                    data['Container_List'][-1]['PRODUCT_LIST'].append({
                        'REFERENCE': product.name or '',
                        'DESCRIPTION': '',
                        'ORDER_NAME': '',
                        'QUANTITY_UNIT': '',
                        'QUANTITY_PACKAGE': product.qty or '',
                        'VOLUME': product.volume or '',
                        'WEIGHT': product.gross_weight or '',
                        'LENGTH_PACKAGE': '',
                        'HEIGHT_PACKAGE': '',
                        'WIDTH_PACKAGE': '',
                    })
        elif rec.operation in ['house_master', 'direct']:
            packages = rec.freight_packages
        else:
            packages = rec.freight_packages

        # Calculate ratios for container distribution
        total_teu = sum(p.package.teu for p in packages if p.package)
        total_weight = sum(p.gross_weight for p in packages)
        total_volume = sum(p.volume for p in packages)
        total_qty = sum(p.total_qty for p in packages)
        
        need_teu_ratio = False
        for package in packages:
            if package.volume == 0 and package.gross_weight == 0:
                need_teu_ratio = True
                break

        for package in packages:
            if need_teu_ratio and package.package and package.package.teu and total_teu:
                ratio = package.package.teu / total_teu
            else:
                ratio = 1

            if ratio != 1:
                container_data = {
                    'ID': package.id,
                    'NAME': package.name or '',
                    'SEAL': package.carrier_seal or '',
                    'TYPE': package.package.name or '' if package.package else '',
                    'LCL': lcl,
                    'VOLUME': (total_volume * ratio) or '',
                    'WEIGHT': (total_weight * ratio) or '',
                    'PACKAGE': (total_qty * ratio) or '',
                    'PRODUCT_LIST': []
                }
            else:
                container_data = {
                    'ID': package.id,
                    'NAME': package.name or '',
                    'SEAL': package.carrier_seal or '',
                    'TYPE': package.package.name or '' if package.package else '',
                    'LCL': lcl,
                    'VOLUME': (package.volume * ratio) or '',
                    'WEIGHT': (package.gross_weight * ratio) or '',
                    'PACKAGE': (package.total_qty * ratio) or '',
                    'PRODUCT_LIST': []
                }
            
            data['Container_List'].append(container_data)

            # Fill products
            if rec.operation == 'house':
                for product in rec.freight_operation_item_lines_house.filtered(
                    lambda x: x.master_item_line_package_id == package
                ):
                    container_data['PRODUCT_LIST'].append({
                        'REFERENCE': product.name or '',
                        'DESCRIPTION': '',
                        'ORDER_NAME': '',
                        'QUANTITY_UNIT': '',
                        'QUANTITY_PACKAGE': product.qty or '',
                        'VOLUME': product.volume or '',
                        'WEIGHT': product.gross_weight or '',
                        'LENGTH_PACKAGE': '',
                        'HEIGHT_PACKAGE': '',
                        'WIDTH_PACKAGE': '',
                    })
            elif rec.operation in ['house_master', 'direct']:
                for product in package.freight_item_lines:
                    container_data['PRODUCT_LIST'].append({
                        'REFERENCE': product.name or '',
                        'DESCRIPTION': '',
                        'ORDER_NAME': '',
                        'QUANTITY_UNIT': '',
                        'QUANTITY_PACKAGE': product.qty or '',
                        'VOLUME': product.volume or '',
                        'WEIGHT': product.gross_weight or '',
                        'LENGTH_PACKAGE': '',
                        'HEIGHT_PACKAGE': '',
                        'WIDTH_PACKAGE': '',
                    })

        # Set status
        if not rec.api_status or rec.api_status == 'draft':
            data['Status'] = 'pending'
        elif rec.api_status == 'sent':
            data['Status'] = 'revised'
        
        if prealert:
            data['Status'] = 'prealert'

        return data

    def send_sedis_prealert_email(self):
        """Send SEDIS prealert email notification"""
        for rec in self:
            credential = rec._get_api_credential(provider='sedis')
            sedis_api_prealert_email = credential.prealert_email if credential else ''

            if sedis_api_prealert_email:
                sedis_api_prealert_email = sedis_api_prealert_email + ';'

            if rec.company_id.extended_job_no:
                sedis_api_prealert_email += rec.from_company_id.operation_supervisor_email or ''
            else:
                sedis_api_prealert_email += rec.company_id.operation_supervisor_email or ''

            if not sedis_api_prealert_email and self.env.user.partner_id.email:
                sedis_api_prealert_email += ';' + self.env.user.partner_id.email

            if self.env.user.partner_id.email and sedis_api_prealert_email and \
               self.env.user.partner_id.email not in sedis_api_prealert_email:
                sedis_api_prealert_email += ';' + self.env.user.partner_id.email

            if not sedis_api_prealert_email:
                return

            body = '''
Please find attached the pre-alert of this shipment.<br/>
            '''

            booking_payment_method = ''
            if rec.booking_payment_method:
                booking_payment_method = dict(
                    rec.fields_get(allfields=['booking_payment_method'])['booking_payment_method']['selection']
                ).get(rec.booking_payment_method, '')

            body += '''
MB/L NO.: ''' + str(rec.booking_mbl_number or '') + '''<br/>
OP: ''' + str(rec.operation_user_id.name or '') + ''' <br/>
Container No.: ''' + str(rec.container_list or '') + '''<br/>
            '''

            if rec.transport == 'air':
                body += '''
Airline: ''' + str(rec.airline_id.code or '') + ' ' + str(rec.airline_id.name if rec.airline_id else '') + '''<br/>
VOY: ''' + str(rec.voyage_no or '') + '''<br/>
                '''
            else:
                body += '''
Ship company: ''' + str(rec.shipping_line_id.code or '' if rec.shipping_line_id else '') + ' ' + str(rec.shipping_line_id.name if rec.shipping_line_id else '') + '''<br/>
VESSEL/VOY: ''' + str(rec.vessel_id.name or '' if rec.vessel_id else '') + ' ' + str(rec.voyage_no or '') + '''<br/>
                '''

            body += '''
POL: ''' + str(rec.source_location_id.name or '' if rec.source_location_id else '') + '''<br/>
POD: ''' + str(rec.destination_location_id.name or '' if rec.destination_location_id else '') + '''<br/>
ATD: ''' + str(rec.atd or '') + '''<br/>
ETA: ''' + str(rec.eta or '') + '''<br/>
MB/L is ''' + str(booking_payment_method or '') + '''<br/>
============================= <br/><br/>
            '''

            if rec.operation == 'house_master':
                body += '''
HB/L NO.: ''' + str(rec.name or '') + '''<br/>
SHIPPER: ''' + str(rec.shipper_id.name or '' if rec.shipper_id else '') + '''<br/>
CONSIGNEE: ''' + str(rec.consignee_id.name or '' if rec.consignee_id else '') + '''<br/>
QTY: ''' + str(rec.package_count or '') + ''' ''' + str(rec.package_type.name or '' if rec.package_type else '') + '''<br/>
COMMODITY is ''' + str(rec.commodities_en and rec.commodities_en.strip().replace('<br/>', '') or '') + '''<br/>
SO NO.: ''' + str(rec.booking_so_no or '') + '''<br/>
HB/L is ''' + str(rec.requirements_payment_detail or '') + '''<br/>
'''
            elif rec.house_bill_ids:
                for house_bill in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                    body += '''
HB/L NO.: ''' + str(house_bill.name) + '''<br/>
SHIPPER: ''' + str(house_bill.shipper_id.name or '' if house_bill.shipper_id else '') + '''<br/>
CONSIGNEE: ''' + str(house_bill.consignee_id.name or '' if house_bill.consignee_id else '') + '''<br/>
QTY: ''' + str(house_bill.package_count or '') + ''' ''' + str(house_bill.package_type.name or '' if house_bill.package_type else '') + '''<br/>
COMMODITY is ''' + str(house_bill.commodities_en and house_bill.commodities_en.strip().replace('<br/>', '') or '') + '''<br/>
SO NO.: ''' + str(house_bill.booking_so_no or '') + '''<br/>
HB/L is ''' + str(house_bill.requirements_payment_detail or '') + '''<br/>
----------------- <br/>
                    '''

            body += '''<br/><br/>
Best regards'''

            attachment_ids = []
            for document in rec.document_ids.filtered(lambda x: x.to_send):
                attachment_data = {
                    'name': document.name,
                    'type': 'binary',
                    'datas': document.file,
                    'res_model': 'mail.message',
                }
                document.to_send = False
                attachment = self.env['ir.attachment'].with_context(temporary=True).create(attachment_data)
                attachment_ids.append(attachment.id)

            for house_bill in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                for document in house_bill.document_ids.filtered(lambda x: x.to_send):
                    attachment_data = {
                        'name': document.name,
                        'type': 'binary',
                        'datas': document.file,
                        'res_model': 'mail.message',
                    }
                    document.to_send = False
                    attachment = self.env['ir.attachment'].with_context(temporary=True).create(attachment_data)
                    attachment_ids.append(attachment.id)

            mail_values = {
                'subject': 'Prealert ' + rec.name,
                'body_html': body,
                'email_from': rec.operation_user_id.email if rec.operation_user_id else '',
                'email_to': sedis_api_prealert_email,
                'attachment_ids': [(6, 0, attachment_ids)],
            }

            mail = self.env['mail.mail'].sudo().create(mail_values)
            if mail:
                mail.send()

            body += rec.send_document_to_sedis_ftp(attachment_ids)

            # Record note in chatter
            self.env['mail.message'].create({
                'body': 'Prealert has been sent to %s :\n %s' % (sedis_api_prealert_email, body),
                'model': 'freight.operation',
                'res_id': rec.id,
                'message_type': 'comment',
                'subtype_id': self.env.ref('mail.mt_comment').id,
            })

    def send_document_to_sedis_ftp(self, attachment_ids=None):
        """Upload documents to SEDIS FTP server"""
        credential = self._get_api_credential(provider='sedis')
        if not credential or not credential.ftp_enabled:
            return ''

        ftp_server = credential.ftp_server
        ftp_port = credential.ftp_port
        ftp_user = credential.ftp_user
        ftp_password = credential.ftp_password
        ftp_path = credential.ftp_path
        ftp_protocol = credential.ftp_protocol or 'ftp'

        body = ''
        send_ftp = False
        ftp = None
        sftp = None
        client = None

        try:
            if ftp_server and ftp_port and ftp_user and ftp_password and ftp_path:
                if ftp_protocol == 'ftps':
                    ftp = FTP_TLS()
                    ftp.connect(ftp_server, ftp_port)
                    ftp.prot_p()
                    ftp.af = socket.AF_INET6
                    ftp.login(ftp_user, ftp_password)
                    send_ftp = True
                elif ftp_protocol == 'sftp':
                    if paramiko is None:
                        raise UserError(_("The 'paramiko' Python package is required for SFTP transfers."))

                    client = paramiko.SSHClient()
                    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

                    if credential.sftp_private_key:
                        key_file = io.BytesIO(credential.sftp_private_key.encode('utf-8'))
                        try:
                            pkey = paramiko.RSAKey.from_private_key(key_file)
                        except paramiko.SSHException:
                            key_file.seek(0)
                            try:
                                pkey = paramiko.Ed25519Key.from_private_key(key_file)
                            except paramiko.SSHException:
                                key_file.seek(0)
                                pkey = paramiko.ECDSAKey.from_private_key(key_file)
                        client.connect(
                            hostname=ftp_server,
                            port=ftp_port,
                            username=ftp_user,
                            pkey=pkey,
                            allow_agent=False,
                            look_for_keys=False,
                        )
                    else:
                        client.connect(
                            hostname=ftp_server,
                            port=ftp_port,
                            username=ftp_user,
                            password=ftp_password,
                            allow_agent=False,
                            look_for_keys=False,
                        )

                    sftp = client.open_sftp()
                    send_ftp = True
                else:
                    ftp = FTP()
                    ftp.connect(ftp_server, ftp_port)
                    ftp.login(ftp_user, ftp_password)
                    send_ftp = True

            for attachment_id in attachment_ids or []:
                attachment = self.env['ir.attachment'].browse(attachment_id)
                body += '<br/>Attachment: ' + attachment.name
                
                if send_ftp:
                    file_name = attachment.name.replace('#', '').replace(' ', '_').replace('/', '_')
                    raw_data = base64.b64decode(attachment.datas)
                    file = io.BytesIO(raw_data)
                    file.seek(0)
                    if ftp_protocol == 'sftp':
                        remote_path = '%s%s' % (ftp_path, file_name)
                        sftp.putfo(file, remote_path)
                    else:
                        file_path = Path(ftp_path + file_name)
                        ftp.storbinary(f'STOR {file_path}', file)

            if send_ftp and ftp:
                ftp.quit()
            if send_ftp and sftp:
                sftp.close()
            if send_ftp and client:
                client.close()
        except Exception as e:
            _logger.info('---FTP ERROR---')
            _logger.info(e)
        finally:
            try:
                if sftp:
                    sftp.close()
            except Exception:
                pass
            try:
                if client:
                    client.close()
            except Exception:
                pass

        return body

    def send_sedis_booking_internal_email(self):
        """Send internal booking notification email"""
        for rec in self:
            sedis_api_booking_internal_email = ''

            if rec.company_id.extended_job_no:
                sedis_api_booking_internal_email = rec.from_company_id.operation_supervisor_email or ''
            else:
                sedis_api_booking_internal_email = rec.company_id.operation_supervisor_email or ''

            if not sedis_api_booking_internal_email and self.env.user.partner_id.email:
                sedis_api_booking_internal_email = self.env.user.partner_id.email

            if self.env.user.partner_id.email and sedis_api_booking_internal_email and \
               self.env.user.partner_id.email not in sedis_api_booking_internal_email:
                sedis_api_booking_internal_email += ';' + self.env.user.partner_id.email

            if not sedis_api_booking_internal_email:
                return

            body = '''
SEDIS PreBooking Notification<br/>
            '''

            booking_payment_method = ''
            if rec.booking_payment_method:
                booking_payment_method = dict(
                    rec.fields_get(allfields=['booking_payment_method'])['booking_payment_method']['selection']
                ).get(rec.booking_payment_method, '')

            incoterm_place = ''
            if rec.incoterm_place:
                incoterm_place = rec.incoterm_place.name
            if not incoterm_place and rec.incoterm_place_manual:
                incoterm_place = rec.incoterm_place_manual

            body += '''
HB/L NO.: ''' + str(rec.name or '') + '''<br/>
SHIPPER: ''' + str(rec.shipper_id.name or '' if rec.shipper_id else '') + '''<br/>
CONSIGNEE: ''' + str(rec.consignee_id.name or '' if rec.consignee_id else '') + '''<br/>
POL: ''' + str(rec.source_location_id.name or '' if rec.source_location_id else '') + '''<br/>
POD: ''' + str(rec.destination_location_id.name or '' if rec.destination_location_id else '') + '''<br/>
CARGO READY DATE: ''' + str(rec.cargo_ready_date or '') + '''<br/>
ETD: ''' + str((rec.booking_feeder_atd and rec.booking_feeder_atd.date()) or 
               (rec.booking_feeder_etd and rec.booking_feeder_etd.date()) or 
               (rec.etd) or '') + '''<br/>
ETA: ''' + str(rec.eta or '') + '''<br/>
PO#: ''' + str(rec.po_no or '') + '''<br/>
SO#: ''' + str(rec.booking_so_no or '') + '''<br/>
QTY: ''' + str(rec.package_count or '') + ''' ''' + str(rec.package_type.name or '' if rec.package_type else '') + '''<br/>
GROSS WEIGHT: ''' + str(rec.gross_weight or '') + ''' KG<br/>
VOLUME: ''' + str(rec.volume or '') + ''' CBM<br/>
INCOTERMS: ''' + str(rec.incoterm.name or '' if rec.incoterm else '') + ' ' + str(incoterm_place or '') + '''<br/>
PLANNING CONTAINER: '''

            for container in rec.planning_container_ids:
                body += str(container.quantity or '') + ' x ' + str(container.package_type_id.code or '' if container.package_type_id else '') + '<br/>'

            body += '''<br/><br/>
Best regards'''

            attachment_ids = []
            for document in rec.document_ids.filtered(lambda x: x.to_send):
                attachment_data = {
                    'name': document.name,
                    'type': 'binary',
                    'datas': document.file,
                    'res_model': 'mail.message',
                }
                document.to_send = False
                attachment = self.env['ir.attachment'].with_context(temporary=True).create(attachment_data)
                attachment_ids.append(attachment.id)

            for house_bill in rec.house_bill_ids:
                for document in house_bill.document_ids.filtered(lambda x: x.to_send):
                    attachment_data = {
                        'name': document.name,
                        'type': 'binary',
                        'datas': document.file,
                        'res_model': 'mail.message',
                    }
                    document.to_send = False
                    attachment = self.env['ir.attachment'].with_context(temporary=True).create(attachment_data)
                    attachment_ids.append(attachment.id)

            mail_values = {
                'subject': 'PreBooking ' + rec.name,
                'body_html': body,
                'email_from': self.env.user.partner_id.email or '',
                'email_to': sedis_api_booking_internal_email,
                'attachment_ids': [(6, 0, attachment_ids)],
            }

            mail = self.env['mail.mail'].sudo().create(mail_values)

            body += rec.send_document_to_sedis_ftp(attachment_ids)

            if mail:
                mail.send()
                self.env['mail.message'].create({
                    'body': 'PreBooking has been sent to SEDIS API and by mail to %s :\n %s' % (
                        sedis_api_booking_internal_email, body
                    ),
                    'model': 'freight.operation',
                    'res_id': rec.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })
