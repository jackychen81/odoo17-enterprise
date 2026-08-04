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

# num2words import

from num2words import num2words

_logger = logging.getLogger(__name__)

# ShipsGo container movement event codes -> (shipment.log step, human label).
# Used by action_get_shipsgo_status to turn each container movement into a
# freight_log entry. Unknown codes fall back to no step + the raw code as label.
SHIPSGO_EVENT_MAP = {
    'EMSH': ('empty_to_shipper', 'Empty to Shipper'),
    'GTIN': ('gate_in', 'Gate In'),
    'LOAD': ('loading', 'Loaded on Vessel'),
    'DEPA': ('departure', 'Vessel Departure'),
    'ARRV': ('arrival', 'Vessel Arrival'),
    'DISC': ('discharge', 'Discharged from Vessel'),
    'GTOT': ('gate_out', 'Gate Out'),
    'EMRE': ('empty_return', 'Empty Return'),
}

# add copy list of fields from the above xml comment
FIELDS_TO_KEEP_ON_COPY = [
    'cargo_receiving_location_id', 'cargo_receiving_location_print', 'source_location_id', 'source_location_print', 'port_of_transshipment_id', 'port_of_transshipment_print', 'destination_location_id', 'destination_location_print', 'final_destination_id', 'final_destination_print', 'etd', 'eta', 'requirements_terms_selection', 'requirements_payment_type', 'requirements_payment_print', 'requirements_payment_detail', 'insurance_terms_selection', 'insurance_goods_value', 'insurance_goods_currency_id', 'insurance_ratio_client', 'total_package_in_words', 'booking_mbl_number', 'carrier_contract_no', 'shipping_line_id', 'airline_id', 'vessel_id', 'voyage_no', 'precarriage_details', 'no_of_bl', 'atd', 'ata', 'incoterm', 'incoterm_place', 'planning_container_ids', 'air_to_2', 'air_to_3', 'val_ppd', 'val_col', 'other_ppd', 'other_col', 'prepaid_weight_charge', 'prepaid_valuation_charge', 'prepaid_tax', 'prepaid_charge_due_agent', 'prepaid_charge_due_carrier', 'total_prepaid', 'commodity_item_no', 'other_charges', 'air_by_2', 'air_by_3', 'charge_code', 'declared_value_carriage', 'declared_value_customs', 'sci', 'collect_weight_charge', 'collect_valuation_charge', 'collect_tax', 'collect_charge_due_agent', 'collect_charge_due_carrier', 'total_collect', 'currency_conversion_charge', 'charge_destination', 'total_collect_charge', 'rate_charge', 'air_total',
    'customer_service_user_id', 'operation_user_id', 'agent_id', 'sale_agent_id', 'salesperson_id', 'shipper_id', 'shipper_address', 'consignee_id', 'consignee_address', 'notify_same_as_consignee', 'notify_id', 'notify_address', 'logistic_agent_id', 'logistic_agent_address', 'commodities_en', 'commodities_localized', 'shipping_mark_text', 'shipping_mark_text2', 'display_note_print', 'note_print', 'display_as_carrier', 'as_carrier_print', 'package_count', 'package_type', 'package_description', 'gross_weight', 'net_weight', 'volume', 'real_package_count', 'real_gross_weight', 'real_net_weight', 'real_volume', 'air_ratio', 'ar_chargeable_weight', 'ap_chargeable_weight', 'air_to_1', 'air_by_1', 'air_to_2', 'air_by_2', 'air_to_3', 'air_by_3', 'other_charges', 'commodity_item_no', 'rate_charge', 'air_total', 'air_currency_id', 'charge_code', 'val_ppd', 'val_col', 'other_ppd', 'other_col', 'declared_value_carriage', 'declared_value_customs', 'handling_information', 'sci', 'prepaid_weight_charge', 'prepaid_valuation_charge', 'prepaid_tax', 'prepaid_charge_due_agent', 'prepaid_charge_due_carrier', 'total_prepaid', 'currency_conversion_rate', 'collect_weight_charge', 'collect_valuation_charge', 'collect_tax', 'collect_charge_due_agent', 'collect_charge_due_carrier', 'total_collect', 'currency_conversion_charge', 'charge_destination', 'total_collect_charge',
]

FIELDS_TO_KEEP_ON_COPY_BOOKING = [
    'booking_agent_id', 'booking_terms_of_carriage', 'booking_so_no', 'airline_id', 'booking_delivery_date',
    'booking_mbl_number', 'booking_date', 'booking_delivery_method', 'booking_inbound_number', 'vessel_id',
    'booking_transit_port_id', 'booking_yard_cutoff_date', 'booking_departure_date', 'booking_hbl_number',
    'booking_payment_method', 'booking_third_party_payment', 'booking_release_date', 'voyage_no',
    'booking_port_of_discharge_id', 'booking_document_cutoff_date', 'booking_arrival_date',
    'booking_shipping_instruction', 'booking_shipper_id', 'booking_shipper_address', 'booking_consignee_id',
    'booking_consignee_address', 'booking_notify_id', 'booking_notify_address', 'booking_container_summary',
    'package_count', 'package_type', 'booking_contract_no', 'booking_weight_kg', 'booking_un_no',
    'booking_un_remark', 'booking_volume_m3', 'booking_temperature', 'booking_temperature_remarks',
    'booking_feeder_vessel_id', 'booking_feeder_voyage_no', 'booking_feeder_port_of_loading_id',
    'booking_feeder_port_of_arrival_id', 'booking_feeder_etd', 'booking_feeder_eta', 'booking_feeder_remarks',
    'cargo_receiving_location_id', 'cargo_receiving_location_print', 'source_location_id', 'source_location_print', 'port_of_transshipment_id', 'port_of_transshipment_print', 'destination_location_id', 'destination_location_print', 'final_destination_id', 'final_destination_print', 'etd', 'eta', 'requirements_terms_selection', 'requirements_payment_type', 'requirements_payment_print', 'requirements_payment_detail', 'insurance_terms_selection', 'insurance_goods_value', 'insurance_goods_currency_id', 'insurance_ratio_client', 'total_package_in_words', 'booking_mbl_number', 'carrier_contract_no', 'shipping_line_id', 'airline_id', 'vessel_id', 'voyage_no', 'precarriage_details', 'no_of_bl', 'atd', 'ata', 'incoterm', 'incoterm_place', 'planning_container_ids', 'air_to_2', 'air_to_3', 'val_ppd', 'val_col', 'other_ppd', 'other_col', 'prepaid_weight_charge', 'prepaid_valuation_charge', 'prepaid_tax', 'prepaid_charge_due_agent', 'prepaid_charge_due_carrier', 'total_prepaid', 'commodity_item_no', 'other_charges', 'air_by_2', 'air_by_3', 'charge_code', 'declared_value_carriage', 'declared_value_customs', 'sci', 'collect_weight_charge', 'collect_valuation_charge', 'collect_tax', 'collect_charge_due_agent', 'collect_charge_due_carrier', 'total_collect', 'currency_conversion_charge', 'charge_destination', 'total_collect_charge', 'rate_charge', 'air_total',
    'customer_service_user_id', 'operation_user_id', 'agent_id', 'sale_agent_id', 'salesperson_id', 'shipper_id', 'shipper_address', 'consignee_id', 'consignee_address', 'notify_same_as_consignee', 'notify_id', 'notify_address', 'logistic_agent_id', 'logistic_agent_address', 'commodities_en', 'commodities_localized', 'shipping_mark_text', 'shipping_mark_text2', 'display_note_print', 'note_print', 'display_as_carrier', 'as_carrier_print', 'package_count', 'package_type', 'package_description', 'gross_weight', 'net_weight', 'volume', 'real_package_count', 'real_gross_weight', 'real_net_weight', 'real_volume', 'air_ratio', 'ar_chargeable_weight', 'ap_chargeable_weight', 'air_to_1', 'air_by_1', 'air_to_2', 'air_by_2', 'air_to_3', 'air_by_3', 'other_charges', 'commodity_item_no', 'rate_charge', 'air_total', 'air_currency_id', 'charge_code', 'val_ppd', 'val_col', 'other_ppd', 'other_col', 'declared_value_carriage', 'declared_value_customs', 'handling_information', 'sci', 'prepaid_weight_charge', 'prepaid_valuation_charge', 'prepaid_tax', 'prepaid_charge_due_agent', 'prepaid_charge_due_carrier', 'total_prepaid', 'currency_conversion_rate', 'collect_weight_charge', 'collect_valuation_charge', 'collect_tax', 'collect_charge_due_agent', 'collect_charge_due_carrier', 'total_collect', 'currency_conversion_charge', 'charge_destination', 'total_collect_charge',
]

#    'cargo_receiving_location_id', 'cargo_receiving_location_print', 'source_location_id', 'source_location_print', 'port_of_transshipment_id', 'port_of_transshipment_print', 'destination_location_id', 'destination_location_print', 'final_destination_id', 'final_destination_print', 'etd', 'eta', 'requirements_terms_selection', 'requirements_payment_type', 'requirements_payment_print', 'requirements_payment_detail', 'insurance_terms_selection', 'insurance_goods_value', 'insurance_goods_currency_id', 'insurance_ratio_client', 'total_package_in_words', 'booking_mbl_number', 'carrier_contract_no', 'shipping_line_id', 'airline_id', 'vessel_id', 'voyage_no', 'precarriage_details', 'no_of_bl', 'atd', 'ata', 'incoterm', 'incoterm_place', 'planning_container_ids', 'air_to_2', 'air_to_3', 'air_currency_id', 'val_ppd', 'val_col', 'other_ppd', 'other_col', 'prepaid_weight_charge', 'prepaid_valuation_charge', 'prepaid_tax', 'prepaid_charge_due_agent', 'prepaid_charge_due_carrier', 'total_prepaid', 'commodity_item_no', 'other_charges', 'air_by_2', 'air_by_3', 'charge_code', 'declared_value_carriage', 'declared_value_customs', 'sci', 'collect_weight_charge', 'collect_valuation_charge', 'collect_tax', 'collect_charge_due_agent', 'collect_charge_due_carrier', 'total_collect', 'currency_conversion_charge', 'charge_destination', 'total_collect_charge', 'rate_charge', 'air_total'
#    'customer_service_user_id', 'operation_user_id', 'agent_id', 'sale_agent_id', 'salesperson_id', 'shipper_id', 'shipper_address', 'consignee_id', 'consignee_address', 'notify_same_as_consignee', 'notify_id', 'notify_address', 'logistic_agent_id', 'logistic_agent_address', 'commodities_en', 'commodities_localized', 'shipping_mark_text', 'shipping_mark_text2', 'display_note_print', 'note_print', 'display_as_carrier', 'as_carrier_print', 'package_count', 'package_type', 'package_description', 'gross_weight', 'net_weight', 'volume', 'real_package_count', 'real_gross_weight', 'real_net_weight', 'real_volume', 'air_ratio', 'ar_chargeable_weight', 'ap_chargeable_weight', 'air_to_1', 'air_by_1', 'air_to_2', 'air_by_2', 'air_to_3', 'air_by_3', 'other_charges', 'commodity_item_no', 'rate_charge', 'air_total', 'air_currency_id', 'charge_code', 'val_ppd', 'val_col', 'other_ppd', 'other_col', 'declared_value_carriage', 'declared_value_customs', 'handling_information', 'sci', 'prepaid_weight_charge', 'prepaid_valuation_charge', 'prepaid_tax', 'prepaid_charge_due_agent', 'prepaid_charge_due_carrier', 'total_prepaid', 'currency_conversion_rate', 'collect_weight_charge', 'collect_valuation_charge', 'collect_tax', 'collect_charge_due_agent', 'collect_charge_due_carrier', 'total_collect', 'currency_conversion_charge', 'charge_destination', 'total_collect_charge'

class FreightOperation(models.Model):
    _name = 'freight.operation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Freight Operation'
    _order = 'main_job_id desc, operation desc'

    main_job_id = fields.Many2one('freight.operation', compute='_compute_job_id', store=True)
    shipment_canceled = fields.Boolean()
    total_teu = fields.Float(string='TEU', compute='_compute_total_teu', store=True)
    file_number = fields.Char()

    prealert_email_status = fields.Selection([
        ('not_sent', 'Not Sent'),
        ('sent', 'Sent'),
    ], string='Pre-alert Status', default='not_sent', copy=False)
    prealert_email_date = fields.Datetime(string='Pre-alert Sent Date', readonly=True, copy=False)
    prealert_notes = fields.Char(string='Pre-alert Notes', copy=False)

    def action_send_prealert_email_wizard(self):
        self.ensure_one()
        WizardModel = self.env['send.prealert.email.wizard']
        defaults = WizardModel.with_context(default_operation_id=self.id).default_get(
            list(WizardModel._fields.keys())
        )
        wizard = WizardModel.create(defaults)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send Pre-alert to Client'),
            'res_model': 'send.prealert.email.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }
    cargo_receive_date = fields.Date()

    place_and_date_of_issue_manual = fields.Char()
    on_behalf_of_manual = fields.Char()

    can_surrender = fields.Boolean(compute='_compute_can_surrender')
    surrendered = fields.Boolean(readonly=True, copy=False)
    surrender_requested = fields.Boolean(readonly=True, copy=False)
    surrender_request_user_id = fields.Many2one('res.users', string='Surrender Request User', readonly=True, copy=False)
    def _compute_can_surrender(self):
        for rec in self:
            if rec.sudo().from_company_id.payable_approval_approver_id.id == self.env.user.id:
                rec.with_context(bypass_operation_status=True).can_surrender = True
            else:
                rec.with_context(bypass_operation_status=True).can_surrender = False


    can_reset_api_draft = fields.Boolean(compute='_compute_can_reset_api_draft')

    def _compute_can_reset_api_draft(self):
        for rec in self:
            can_reset_api_draft = False
            # only master can be reset to draft, if they have multiple house that are both in ('draft_sent', 'Draft sent'), ('prealert_sent', 'Prealert Sent')
            if rec.operation == 'master':
                house_operations = self.env['freight.operation'].search([('master_bill_id', '=', rec.id)])
                #only reset to draft if it's a mixed of draft_sent and prealert_sent if all of the same dont need to
                statuses = set(house_operations.mapped('sedis_api_status'))
                if statuses.issubset({'draft_sent', 'prealert_sent'}) and len(statuses) > 1:
                    can_reset_api_draft = True

            rec.with_context(bypass_operation_status=True).can_reset_api_draft = can_reset_api_draft

    def action_reset_api_draft(self):
        for rec in self:
            if rec.can_reset_api_draft:
                house_operations = self.env['freight.operation'].search([('master_bill_id', '=', rec.id)])
                for house in house_operations:
                    if house.sedis_api_status == 'prealert_sent':
                        house.with_context(bypass_operation_status=True).sedis_api_status = 'draft_sent'
            else:
                raise UserError(_('You are not authorized to reset to draft'))

    def action_request_surrender(self):
        for rec in self:
            # if rec.company_id.payable_approval_approver_id.id == self.env.user.id:
            #     rec.surrendered = True
            #     rec.surrender_requested = False
            #     rec.no_of_bl = '0'
            #     approver_id = rec.company_id.payable_approval_preparer_id
            #     self.env['mail.activity'].sudo().search([('res_id', '=', approval.id), ('res_model_id', '=', self.env['ir.model']._get('account.payable.approval').id), ('summary', '=', 'Please approve surrender')]).action_feedback()

            # else:
            if not rec.surrendered:
                # make activity to the payable_approval_approver_id to request surrender
                approver_id = rec.sudo().from_company_id.payable_approval_approver_id

                #close activity for approver
                if approver_id:
                    activity_id = self.env['mail.activity'].sudo().with_context(bypass_operation_status=True).create({
                        'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                        'summary': 'Please approve surrender',
                        'date_deadline': datetime.datetime.now(),
                        'res_id': rec.id,
                        'res_model_id': self.env['ir.model']._get('freight.operation').id,
                        'user_id': approver_id.id,
                    })
                    rec.with_context(bypass_operation_status=True).surrender_request_user_id = self.env.user.id
                else:
                    raise UserError(_('No approver found'))

    def action_approve_surrender(self):
        for rec in self:
            if rec.can_surrender:
                rec.with_context(bypass_operation_status=True).surrendered = True
                rec.with_context(bypass_operation_status=True).surrender_requested = False
                rec.with_context(bypass_operation_status=True).no_of_bl = '0'
                approver_id = rec.company_id.payable_approval_approver_id
                self.env['mail.activity'].sudo().search([('res_id', '=', rec.id), ('res_model_id', '=', self.env['ir.model']._get('freight.operation').id), ('summary', '=', 'Please approve surrender')]).with_context(bypass_operation_status=True).action_feedback()

                #send mail to the operation user to notify that the surrender has been approved
                to = rec.operation_user_id.email
                if to != rec.surrender_request_user_id.email:
                    to += ',' + rec.surrender_request_user_id.email

                subject = 'Surrender Approved for Job ' + (rec.name or '')
                mail_values = {
                    'subject': subject,
                    'body_html': subject,
                    'email_from': self.env.user.email,
                    'email_to': to,
                }

                mail = self.env['mail.mail'].sudo().create(mail_values)

                if mail:
                    mail.send()

            else:
                raise UserError(_('You are not authorized to surrender'))


    @api.depends('freight_packages','freight_packages.package')
    def _compute_total_teu(self):
        for operation_id in self:
            total_teu = 0
            if operation_id.operation in ['house_master', 'master', 'direct']:
                for package in operation_id.freight_packages:
                    total_teu += package.package.teu

            operation_id.total_teu = total_teu

    @api.depends('operation', 'master_bill_id')
    def _compute_job_id(self):
        for operation_id in self:
            main_job_id = None
            if operation_id.operation == 'house' and operation_id.master_bill_id:
                main_job_id = operation_id.master_bill_id

            if operation_id.operation != 'house':
                main_job_id = operation_id

            operation_id.main_job_id = main_job_id

    def _copy_basic_info_from_operation(self, from_operation_id = None):
        for operation_id in self:
            # get list of fields from FIELDS_TO_KEEP_ON_COPY
            fields = FIELDS_TO_KEEP_ON_COPY
            updateData = {}
            for field in fields:
                updateData[field] = getattr(from_operation_id, field)

            operation_id.update(updateData)

    def _copy_basic_info_booking_from_operation(self, from_operation_id = None):
        for operation_id in self:
            # get list of fields from FIELDS_TO_KEEP_ON_COPY
            fields = FIELDS_TO_KEEP_ON_COPY_BOOKING
            updateData = {}
            for field in fields:
                updateData[field] = getattr(from_operation_id, field)

            operation_id.update(updateData)

    location_domain = fields.Char(compute='_compute_location_domain', store=False)

    def _compute_location_domain(self):
        for rec in self:
            rec.location_domain = str([('air', '=', rec.transport == 'air'), ('ocean', '=', rec.transport == 'ocean')])

    default_package_id = fields.Many2one('freight.package', string='Default Package', compute='_compute_default_package_id_domain', store=False)
    package_domain = fields.Char(compute='_compute_default_package_id_domain', store=False)

    @api.onchange('transport')
    def _compute_default_package_id_domain(self):
        for rec in self:
            if rec.transport == 'air':
                rec.default_package_id = self.env['freight.package'].search([('code', '=', 'AIR')], limit=1)
                rec.package_domain = str([('air', '=', True)])
            else:
                rec.default_package_id = self.env['freight.package'].search([('code', '=', '40GP')], limit=1)
                rec.package_domain = str([('ocean', '=', True)])

    operation_history_ids = fields.One2many('freight.operation.history', 'operation_id', string='History', copy=False)
    total_package_in_words = fields.Char(compute='_compute_total_package_in_words', store=True)
    display_note_print = fields.Boolean()
    note_print = fields.Text(default='SHIPPER\'S PACK LOAD COUNT & SEAL\nSAID TO CONTAIN')
    split_from_operation_id = fields.Many2one('freight.operation', string='Split From Operation', copy=False)
    split_operation_ids = fields.One2many('freight.operation', 'split_from_operation_id', string='Split Operations', copy=False)
    notify_same_as_consignee = fields.Boolean()

    display_as_carrier = fields.Boolean()
    as_carrier_print = fields.Char(default='AS CARRIER')

    # AIR FIELDS 
    other_charges = fields.Text(default='AS ARRANGED')
    commodity_item_no = fields.Char()
    rate_charge = fields.Char(default='AS ARRANGED')
    air_total = fields.Char()
    air_to_1 = fields.Char()
    air_by_1 = fields.Char()

    air_to_2 = fields.Many2one('freight.port', string='To 2', domain="[('air', '=', True)]")
    air_by_2 = fields.Many2one('freight.airline', string='By 2')
    air_to_3 = fields.Many2one('freight.port', string='To 3', domain="[('air', '=', True)]")
    air_by_3 = fields.Many2one('freight.airline', string='By 3')

    air_currency_id = fields.Many2one('res.currency', string='Currency')
    charge_code = fields.Char()
    val_sel = fields.Selection(selection=[('CC', 'CC'), ('PP', 'PP')], string='WT/VAL')
    val_ppd = fields.Char()
    val_col = fields.Char()
    other_sel = fields.Selection(selection=[('CC', 'CC'), ('PP', 'PP')], string='Other')
    other_ppd = fields.Char()
    other_col = fields.Char()
    declared_value_carriage = fields.Char(default='N.V.D.')
    declared_value_customs = fields.Char(default='N.C.V.')
    handling_information = fields.Char()
    sci = fields.Char()

    prepaid_weight_charge = fields.Char(string="* Prepaid Weight Charge", default='AS ARRANGED')
    prepaid_valuation_charge = fields.Char()
    prepaid_tax = fields.Char()
    prepaid_charge_due_agent = fields.Char(string="* Prepaid Charge Due Agent", default='AS ARRANGED')
    prepaid_charge_due_carrier = fields.Char(string="* Prepaid Charge Due Carrier", default='AS ARRANGED')
    total_prepaid = fields.Char()
    currency_conversion_rate = fields.Char()

    collect_weight_charge = fields.Char(string="* Collect Weight Charge", default='AS ARRANGED')
    collect_valuation_charge = fields.Char()
    collect_tax = fields.Char()
    collect_charge_due_agent = fields.Char(string="* Collect Charge Due Agent", default='AS ARRANGED')
    collect_charge_due_carrier = fields.Char(string="* Collect Charge Due Carrier", default='AS ARRANGED')
    total_collect = fields.Char()
    currency_conversion_charge = fields.Char()
    charge_destination = fields.Char()
    total_collect_charge = fields.Char()
    manual_package_count_in_words = fields.Boolean()

    @api.onchange('notify_same_as_consignee', 'consignee_id', 'consignee_address')
    def onchange_notify_same_as_consignee(self):
        for rec in self:
            if rec.notify_same_as_consignee:
                rec.notify_id = rec.consignee_id
                rec.notify_address = rec.consignee_address

    @api.depends('package_count', 'package_type', 'manual_package_count_in_words')
    def _compute_total_package_in_words(self):
        for rec in self:
            if not rec.manual_package_count_in_words:
                rec.total_package_in_words = str(num2words(rec.package_count, lang='en').upper()) + ' ' + (rec.package_type.name and str(rec.package_type.name).upper() or '') + ', (' + str(round(rec.package_count))+') ' + (rec.package_type.name and str(rec.package_type.name).upper() or '')
            else:
                rec.total_package_in_words = rec.total_package_in_words

    def action_open(self):
        for rec in self:
            action = {
                'name': _('Operation'),
                'type': 'ir.actions.act_window',
                'res_model': 'freight.operation',
                'target': 'current',
                'view_mode': 'form',
                'res_id': rec.id,
            }
            return action
            
    def action_copy_to_entity(self):
        for rec in self:
            # open wizard
            action = {
                'name': _('Copy to Entity'),
                'type': 'ir.actions.act_window',
                'res_model': 'copy.to.entity.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': rec.id,
                }
            }

    def action_import_from_entity(self):
        for rec in self:
            # open wizard
            action = {
                'name': _('Import from Entity'),
                'type': 'ir.actions.act_window',
                'res_model': 'import.from.entity.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': rec.id,
                }
            }

    container_list_invoice = fields.Text(compute='_compute_container_list', store=True)
    container_list = fields.Char(string='Container List', compute='_compute_container_list', store=True)
    total_container_list = fields.Text(compute='_compute_container_list', store=True)
    container_list_front_page = fields.Text(compute='_compute_container_list', string='Container Type List', store=True)

    @api.depends('ocean_shipment_type', 'freight_packages', 'freight_operation_item_lines_house', 'freight_operation_item_lines_house.master_item_line_package_id', 'freight_packages.name')
    def _compute_container_list(self):
        for rec in self:
            container_list = []
            container_list_invoice = []
            total_container_list = []
            total_container_list_short = []
            container_list_front_page = ''
            
            if rec.operation == 'house':
                for package in rec.freight_operation_item_lines_house.mapped('master_item_line_package_id'):
                    container_list.append(package.name)
                    container_list_invoice.append(str(package.package.code) + ' - ' + str(package.name))

                rec.container_list = ', '.join(container_list)

                for freight_package_id in rec.freight_operation_item_lines_house.mapped('master_item_line_package_id').mapped('package'):
                    total_qty = len(rec.freight_operation_item_lines_house.mapped('master_item_line_package_id').filtered(lambda x: x.package == freight_package_id))
                    total_container_list.append(str(total_qty) + ' x ' + freight_package_id.name)
                    if rec.ocean_shipment_type in ['lcl', 'conso_lcl']:
                        total_container_list_short.append('LCL ' + str(total_qty) + ' x ' + freight_package_id.code)
                    else:
                        total_container_list_short.append(str(total_qty) + ' x ' + freight_package_id.code)

                if len(total_container_list) and rec.ocean_shipment_type in ['lcl', 'conso_lcl']:
                    rec.total_container_list = 'LCL'
                    rec.container_list_invoice = 'LCL'
                    for container in total_container_list:
                        rec.total_container_list += '\nPART OF' + '\n'+str(container)
                        
                    for container in container_list_invoice:
                        rec.container_list_invoice += '\nPART OF ' + str(container)

                    rec.container_list_front_page = '\n'.join(total_container_list_short)

                elif len(total_container_list) and rec.ocean_shipment_type in ['fcl']:
                    rec.total_container_list = ''
                    rec.container_list_invoice = ''
                    for container in total_container_list:
                        rec.total_container_list += '\n'+str(container)
                        
                    for container in container_list_invoice:
                        rec.container_list_invoice += '\n' + str(container)

                    rec.container_list_front_page = '\n'.join(total_container_list_short)

                else:
                    rec.total_container_list = ''
                    rec.container_list_invoice = '\n'.join(container_list_invoice)
                    rec.container_list_front_page = '\n'.join(total_container_list_short)

            else:
                for freight_package_id in rec.freight_packages:
                    container_list.append(freight_package_id.name)
                    container_list_invoice.append(str(freight_package_id.package.code) + ' - ' + str(freight_package_id.name))

                rec.container_list = ', '.join(container_list)

                for freight_package_id in rec.freight_packages.mapped('package'):
                    total_qty = len(rec.freight_packages.filtered(lambda x: x.package == freight_package_id))
                    total_container_list.append(str(total_qty) + ' x ' + freight_package_id.name)
                    total_container_list_short.append(str(total_qty) + ' x ' + (freight_package_id.code or ''))

                if rec.ocean_shipment_type in ['lcl', 'conso_lcl']:
                    rec.total_container_list = 'LCL\n'
                else:
                    rec.total_container_list = '\n'.join(total_container_list)
                rec.container_list_invoice = '\n'.join(container_list_invoice)
                rec.container_list_front_page = '\n'.join(total_container_list_short)

    @api.model
    def name_search(self, name, args=None, operator='ilike', limit=100):
        if name:
            args = args or []
            #  SHIPPING LINE /AIR LINE 
            args = ['|', '|', '|', '|', '|', '|', '|', '|', '|', '|', '|', '|', '|', '|', 
            ('consignee_id', operator, name), 
            ('shipper_id', operator, name),
            ('notify_id', operator, name),
            ('consignee_id', operator, name),
            ('source_location_id', operator, name),
            ('destination_location_id', operator, name),
            ('commodities_en', operator, name),
            ('etd', operator, name),
            ('customer_service_user_id', operator, name),
            ('operation_user_id', operator, name),
            ('customer_id', operator, name),
            ('container_list', operator, name),
            ('shipping_line_id', operator, name),
            ('airline_id', operator, name),
            ('vessel_id', operator, name),
            ] + args
        return super(FreightOperation, self).name_search(name='', args=args, operator=operator, limit=limit)

    @api.onchange('package_count', 'package_type', 'package_description', 'gross_weight', 'volume', 'commodities_en')
    def onchange_package(self):
        for rec in self:
            if rec.operation == 'house':
                if rec.transport == 'air':
                    package_type = self.env['freight.package'].search(
                        [('code', '=', 'AIR')], limit='1'
                    )
                else:
                    package_type = rec.package_type
                if len(rec.freight_operation_item_lines_house) == 0:
                    rec.freight_operation_item_lines_house =  [(0, 0, {
                        'name': rec.commodities_en_text,
                        'house_operation_id': rec.id,
                        'package': package_type.id,
                        'qty': rec.package_count,
                        'gross_weight': rec.gross_weight,
                        'volume': rec.volume,
                    })]
                if len(rec.freight_operation_item_lines_house) == 1:
                    rec.freight_operation_item_lines_house[0].update({
                        'name': rec.commodities_en_text,
                        'package': package_type.id,
                        'qty': rec.package_count,
                        'gross_weight': rec.gross_weight,
                        'volume': rec.volume,
                    })

    automated_shipsgo_tracking = fields.Boolean(string='Shipsgo Tracking', default=False)
    current_shipsgo_status = fields.Char()
    last_shipgso_data = fields.Text()
    shipsgo_livemap_url = fields.Char()

    def action_add_house_bill(self):
        for rec in self:
            action = {
                'name': _('Add House Bill'),
                'type': 'ir.actions.act_window',
                'res_model': 'add.house.bill.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_master_bill_id': rec.id,
                }
            }
            return action

    def action_get_shipsgo_status(self):
        for rec in self:
            container_number = None
            for freight_package_id in rec.freight_packages:
                if not container_number:
                    container_number = freight_package_id.name

            if not container_number:
                continue

            api_key = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.shipsgo_api_key', None)
            if not api_key:
                raise UserError(_('Please set the Shipsgo API Key in the settings'))

            base_url = 'https://api.shipsgo.com/v2'
            headers = {
                'Content-Type': 'application/json',
                'X-Shipsgo-User-Token': api_key,
            }

            # Create shipment (409 means already exists — both return the shipment id)
            post_body = {
                'reference': rec.name,
                'container_number': container_number,
            }
            if rec.booking_mbl_number:
                post_body['booking_number'] = rec.booking_mbl_number
            if rec.shipping_line_id.scac_code:
                post_body['carrier'] = rec.shipping_line_id.scac_code

            # raise error if one of the required fields for shipsgo api is missing
            if not rec.booking_mbl_number:
                raise UserError(_('Please set the MBL Number for the shipment'))
            if not rec.shipping_line_id.scac_code:
                raise UserError(_('Please set the SCAC Code for the shipping line'))

            create_response = requests.post(
                f'{base_url}/ocean/shipments',
                json=post_body,
                headers=headers,
            )
            _logger.info('=====SHIPSGO V2 CREATE=======')
            _logger.info(create_response.text)

            if create_response.status_code in (200, 409):
                shipsgo_id = create_response.json()['shipment']['id']
            else:
                raise UserError(_('Error creating Shipsgo shipment: ') + create_response.text)

            # Fetch full shipment details
            get_response = requests.get(
                f'{base_url}/ocean/shipments/{shipsgo_id}',
                headers=headers,
            )
            _logger.info('=====SHIPSGO V2 STATUS=======')
            _logger.info(get_response.text)

            if get_response.status_code != 200:
                raise UserError(_('Error getting Shipsgo status: ') + get_response.text)

            shipment = get_response.json()['shipment']
            rec.with_context(bypass_operation_status=True).last_shipgso_data = get_response.text

            status = shipment.get('status', '')

            embed_token = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.shipsgo_embed_token')
            if embed_token and container_number:
                rec.with_context(bypass_operation_status=True).shipsgo_livemap_url = (
                    f'https://embed.shipsgo.com/?token={embed_token}&transport=ocean&query={container_number}'
                )

            if status in ('NEW', 'INPROGRESS'):
                rec.with_context(bypass_operation_status=True).current_shipsgo_status = 'Initializing Shipment'
            else:
                rec.with_context(bypass_operation_status=True).current_shipsgo_status = status

                # Rebuild the tracking log from the ShipsGo container movements.
                # Only actual movements (status == 'ACT') are recorded; estimated
                # future events are skipped until they actually happen. Previously
                # imported entries are dropped and recreated so repeated updates
                # stay idempotent, while manually added entries (no shipsgo_event)
                # are left untouched.
                containers = shipment.get('containers') or []
                multi_container = len(containers) > 1
                log_commands = [
                    (2, log.id, 0)
                    for log in rec.freight_log.filtered(lambda l: l.shipsgo_event)
                ]
                for container in containers:
                    container_no = container.get('number')
                    for movement in container.get('movements') or []:
                        if movement.get('status') != 'ACT':
                            continue
                        timestamp = movement.get('timestamp')
                        if not timestamp:
                            continue

                        event = movement.get('event') or ''
                        step, label = SHIPSGO_EVENT_MAP.get(event, (False, event))
                        location_name = (movement.get('location') or {}).get('name', '')

                        description = label or event or '/'
                        vessel = (movement.get('vessel') or {}).get('name')
                        voyage = movement.get('voyage')
                        if vessel:
                            description = f'{description} - {vessel}'
                            if voyage:
                                description = f'{description} {voyage}'
                        if multi_container and container_no:
                            description = f'{description} [{container_no}]'

                        log_commands.append((0, 0, {
                            'date': timestamp[:10],
                            'step': step,
                            'location': location_name or '/',
                            'description': description,
                            'shipsgo_event': event,
                        }))

                rec.with_context(bypass_operation_status=True).freight_log = log_commands

    from_job_no = fields.Char(readonly=True)

    @api.onchange('logistic_agent_id')
    def _compute_is_sedis_api(self):
        for rec in self:
            if (rec.logistic_agent_id and rec.logistic_agent_id.is_sedis_api) or (rec.logistic_agent_id.parent_id and rec.logistic_agent_id.parent_id.is_sedis_api):
                rec.is_sedis_api = True
            else:
                rec.is_sedis_api = False

    is_sedis_api = fields.Boolean(compute='_compute_is_sedis_api')
    sedis_api_id = fields.Char(readonly=True, copy=False)
    sedis_api_data = fields.Char(readonly=True, copy=False)
    sedis_api_status = fields.Selection([('draft', 'Draft'), ('draft_sent', 'Draft sent'), ('prealert_sent', 'Prealert Sent')], string='Sedis API Status', default='draft', readonly=False, required=True, copy=False)
    sedis_can_send_prealert = fields.Boolean(compute='_compute_can_send_prealert')

    use_other_sedis_api_office = fields.Boolean()
    other_sedis_api_office_id = fields.Many2one('res.partner', string='Other Sedis API Office', domain="[('is_sedis_api', '=', True),('sedis_agence_code', '!=', False)]")

    def _compute_can_send_prealert(self):
        for rec in self:
            if rec.operation == 'master':
                rec.sedis_can_send_prealert = False
                if len(rec.house_bill_ids.filtered(lambda x: x.sedis_api_status in ['draft_sent','prealert_sent'] and not x.shipment_canceled)) == len(rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled)):
                    rec.sedis_can_send_prealert = True
                else:
                    rec.sedis_can_send_prealert = False
            elif rec.operation == 'house':
                rec.sedis_can_send_prealert = False
            else:
                if rec.sedis_api_status in ['draft']:
                    rec.sedis_can_send_prealert = False
                else:
                    rec.sedis_can_send_prealert = True

    def action_sedis_api_booking(self):
        for rec in self:
            rec.action_sedis_api(prealert=False)

    def action_sedis_api_prealert(self):
        for rec in self:
            rec.with_context(bypass_operation_status=True).action_sedis_api(prealert=True)

    def action_sedis_api(self, prealert=False):
        for rec in self:

            error_list = []

            if rec.operation == 'master':
                # for house in rec.house_bill_ids.filtered(lambda x: x.sedis_api_status == 'draft'):
                #     house.action_sedis_api_house(from_operation='master', prealert=prealert)
                if len(rec.house_bill_ids.filtered(lambda x: x.sedis_api_status == 'draft_sent' and not x.shipment_canceled)) == len(rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled)):
                    for house in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                        house.with_context(bypass_operation_status=True).action_sedis_api_house(from_operation='master', prealert=prealert)

                if len(rec.house_bill_ids.filtered(lambda x: x.sedis_api_status == 'prealert_sent' and not x.shipment_canceled)) == len(rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled)):
                    rec.with_context(bypass_operation_status=True).sedis_api_status = 'prealert_sent'
                    rec.send_sedis_prealert_email()

                # check if any of the house bill are missing ETA
                for house in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                    if prealert and not house.eta:
                        error_list.append(_('Please set ETA for House Bill: ') + house.name)
            
            # PREVENT SENDING IF NOT SET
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

            if len(error_list) and rec.operation != 'master':
                raise UserError('The following data is not set: ' + ', '.join(error_list))

            if rec.operation == 'house':
                rec.action_sedis_api_house(from_operation='house', prealert=prealert)

            if rec.operation == 'house_master':
                rec.action_sedis_api_house(from_operation='house_master', prealert=prealert)

                if rec.sedis_api_status == 'prealert_sent':
                    rec.send_sedis_prealert_email()

    def action_sedis_api_house(self, from_operation=None, prealert=False):
        for rec in self:
            if rec.is_sedis_api:

                if rec.use_other_sedis_api_office and rec.other_sedis_api_office_id.sedis_agence_code:
                    sedis_agence_code = rec.other_sedis_api_office_id.sedis_agence_code
                else:
                    sedis_agence_code = rec.logistic_agent_id.sedis_agence_code
                    if not sedis_agence_code:
                        sedis_agence_code = rec.logistic_agent_id.parent_id.sedis_agence_code

                if not sedis_agence_code:
                    raise UserError('The Logistic agent is not a Sedis Agency')

                sedis_api_endpoint_url = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_endpoint_url', None)
                sedis_api_token = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_token', None)
                sedis_api_enabled = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_enabled', False)
                sedis_api_prealert_email = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_prealert_email', '')

                transport_mode = rec.transport
                scac_code = rec.shipping_line_id.scac_code

                if rec.transport == 'ocean':
                    transport_mode = 'sea'
                    #scac_code = rec.shipping_line_id.scac_code

                if rec.transport == 'air':
                    transport_mode = 'air'
                    #scac_code = rec.airline_id.code

                if rec.transport == 'rail':
                    transport_mode = 'rail'

                if rec.transport == 'truck':
                    transport_mode = 'truck'

                lcl = rec.ocean_shipment_type in ['lcl', 'conso_lcl']

                incoterm_place = ''
                if rec.incoterm_place:
                    incoterm_place = rec.incoterm_place.name
                if not incoterm_place and rec.incoterm_place_manual:
                    incoterm_place = rec.incoterm_place_manual

                data = {
                    'Booking_Nr': rec.name or '',
                    'Booking_Master_Nr': rec.master_bill_id.name or '',
                    'Cargo_Ready_Date': rec.cargo_ready_date and str(rec.cargo_ready_date) or '',
                    'PO_Number': rec.po_no or '',
                    'SO_Number': rec.booking_so_no or '',
                    'Status': '',
                    'Company': { # CARRIER / envoyer les list a SEDIS (sea / air), si airline envoyer MU 
                        'SCAC': scac_code or '',
                        'Name': rec.shipping_line_id.name or '',
                        'AIRLINE_CODE': rec.airline_id.code or '',
                    },
                    'Office': { # ASI COMPANY IN ODOO
                        'ID': rec.company_id.company_letter_code or '',
                        'Name': rec.company_id.name or '',
                        'Address': rec.company_id.street or '',
                        'City': rec.company_id.city or '',
                        'Postal_Code': rec.company_id.zip or '',
                        'Country_Code': rec.company_id.country_id.code or ''
                    },
                    'Customer': { # CONSIGNEE
                        'ID': rec.consignee_id.vat or '',
                        'Name': rec.consignee_id.name or '',
                        'Address': rec.consignee_id.street or '',
                        'City': rec.consignee_id.city or '',
                        'Postal_Code': rec.consignee_id.zip or '',
                        'Country_Code': rec.consignee_id.country_id.code or ''
                    },
                    'Shipper': { # SHIPPER
                        'ID': rec.shipper_id.id or '',
                        'Name': rec.shipper_id.name or '',
                        'Address': rec.shipper_id.street or '',
                        'City': rec.shipper_id.city or '',
                        'Postal_Code': rec.shipper_id.zip or '',
                        'Country_Code': rec.shipper_id.country_id.code or ''
                    },
                    'Maker': { #
                    },
                    'CodeAgence': sedis_agence_code or '',
                    'Incoterm': rec.incoterm.code or '',
                    'Incoterm_Place': incoterm_place or '',
                    'Pol_Code': rec.source_location_id.code or '',
                    'Pod_Code': rec.destination_location_id.code or '',
                    'Transport_Mode': transport_mode or '',
                    'Container_List': [],
                    'Road': [
                        
                    ],
                    'ATD': rec.atd and str(rec.atd) or '',
                    'ATA': rec.ata and str(rec.ata) or '',
                    'Deal': rec.carrier_contract_no or '', # contrat company maritime
                    'OBL': rec.booking_mbl_number or '', # MBL
                    'TBL': rec.name or '', # HBL
                    'LCL': lcl,
                }
                road_count = 1
                
                if rec.booking_feeder_vessel_id:
                    data['Road'].append({
                        'POL_Code': rec.booking_feeder_port_of_loading_id.code or '',
                        'ETR': '',
                        'ETD': str((rec.booking_feeder_atd and rec.booking_feeder_atd.date()) or (rec.booking_feeder_etd and rec.booking_feeder_etd.date()) or ''),
                        'ETA': rec.booking_feeder_eta and str(rec.booking_feeder_eta.date()) or '',
                        'ENS': '',
                        'CLG': '',
                        'Vessel': {
                            'Vessel_Imo': rec.booking_feeder_vessel_id.code or '',
                            'Vessel_Name': rec.booking_feeder_vessel_id.name or'',
                            'ID': '',
                        },
                        'Transport_Mode': transport_mode or '',
                        'POD_Code': rec.booking_feeder_port_of_arrival_id.code or '',
                        'Road_Nr': road_count,
                        'Trip': '' # add airline ou company mari
                    })
                    road_count = road_count + 1


                if rec.port_of_transshipment_id:
                    data['Road'].append({
                        'POL_Code': rec.source_location_id.code or '',
                        'ETR': '',
                        'ETD': rec.etd and str(rec.etd) or '',
                        'ETA': rec.transhipment_arrival_date and str(rec.transhipment_arrival_date) or '',
                        'ENS': rec.booking_document_cutoff_date and str(rec.booking_document_cutoff_date or ''),
                        'CLG': rec.booking_yard_cutoff_date and str(rec.booking_yard_cutoff_date or ''),
                        'Vessel': {
                            'Vessel_Imo': '',
                            'Vessel_Name': rec.precarriage_details or '',
                            'ID': '',
                        },
                        'Transport_Mode': transport_mode or '',
                        'POD_Code': rec.port_of_transshipment_id.code or '',
                        'Road_Nr': road_count,
                        'Trip': '' # add airline ou company mari
                    })
                    road_count = road_count + 1
                    source_location_id = rec.port_of_transshipment_id

                    data['Road'].append({
                        'POL_Code': source_location_id.code or '',
                        'ETR': '',
                        'ETD': rec.transhipment_arrival_date and str(rec.transhipment_arrival_date) or '',
                        'ETA': rec.eta and str(rec.eta) or '',
                        'ENS': '',
                        'CLG': '',
                        'Vessel': {
                            'Vessel_Imo': rec.vessel_id.code or '',
                            'Vessel_Name': rec.vessel_id.name or'',
                            'Vessel_Mmsi': rec.vessel_id.global_zone or '',
                            'ID': '',
                        },
                        'Transport_Mode': transport_mode or '',
                        'POD_Code': rec.destination_location_id.code or '',
                        'Road_Nr': road_count,
                            'Trip': rec.voyage_no or '',
                        'Service_Line_Code': rec.shipping_line_service_code or ''
                    })
                else:
                    source_location_id = rec.source_location_id


                    data['Road'].append({
                        'POL_Code': source_location_id.code or '',
                        'ETR': '',
                        'ETD': rec.etd and str(rec.etd) or '',
                        'ETA': rec.eta and str(rec.eta) or '',
                        'ENS': rec.booking_document_cutoff_date and str(rec.booking_document_cutoff_date or ''),
                        'CLG': rec.booking_yard_cutoff_date and str(rec.booking_yard_cutoff_date or ''),
                        'Vessel': {
                            'Vessel_Imo': rec.vessel_id.code or '',
                            'Vessel_Name': rec.vessel_id.name or'',
                            'Vessel_Mmsi': rec.vessel_id.global_zone or '',
                            'ID': '',
                        },
                        'Transport_Mode': transport_mode or '',
                        'POD_Code': rec.destination_location_id.code or '',
                        'Road_Nr': road_count,
                        'Trip': rec.voyage_no or '',
                        'Service_Line_Code': rec.shipping_line_service_code or ''
                    })

                # fill 'Container_List': [],
                '''
                CONTAINER	ID	String	N ° container,  null possible
                CONTAINER	SEAL	String	N° plomb
                CONTAINER	TYPE	String	Type container (20 DR, HC DR, ..)
                CONTAINER	LCL	Boolean	LCL / FCL
                CONTAINER	VOLUME	Numeric	Volume container (m³)
                CONTAINER	WEIGHT	Numeric	Poids container (kg)
                CONTAINER	PACKAGE	Numeric	Nombre colis
                CONTAINER	PRODUCT_LIST	List <PRODUCT>	Liste produits
                PRODUCT	REFERENCE	String	Reference produit
                PRODUCT	DESCRIPTION	String	Description produit
                PRODUCT	ORDER_NAME	String	N° commande produit
                PRODUCT	QUANTITY_UNIT	Numeric	Quantité pièces
                PRODUCT	QUANTITY_PACKAGE	Numeric	Quantité colis
                PRODUCT	VOLUME	Numeric	Volume total (m³)
                PRODUCT	WEIGHT	Numeric	Poids total (kg)
                PRODUCT	LENGTH_PACKAGE	Numeric	Longueur colis (m)
                PRODUCT	HEIGHT_PACKAGE	Numeric	Hauteur colis (m)
                PRODUCT	WIDTH_PACKAGE	Numeric	Largeur colis (m)
                '''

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
                        for product in rec.freight_operation_item_lines_house.filtered(lambda x: x.master_item_line_package_id == None):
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

                if rec.operation in ['house_master','direct']:
                    packages = rec.freight_packages
                    
                total_teu = 0
                total_weight = 0
                total_volume = 0
                total_qty = 0
                
                need_teu_ratio = False
                for package in packages:
                    total_teu += package.package.teu
                    total_weight += package.gross_weight
                    total_volume += package.volume
                    total_qty += package.total_qty
                    if package.volume == 0 and package.gross_weight == 0:
                        need_teu_ratio = True

                for package in packages:
                    if need_teu_ratio and package.package.teu and total_teu:
                        ratio = package.package.teu / total_teu
                    else:
                        ratio = 1
                        
                    if ratio != 1:
                        data['Container_List'].append({
                            'ID': package.id,
                            'NAME': package.name or '',
                            'SEAL': package.carrier_seal or '',
                            'TYPE': package.package.name or '',
                            'LCL': lcl,
                            'VOLUME': (total_volume * ratio) or '',
                            'WEIGHT': (total_weight * ratio) or '',
                            'PACKAGE': (total_qty * ratio) or '',
                            'PRODUCT_LIST': []
                        })
                    else:
                        data['Container_List'].append({
                            'ID': package.id,
                            'NAME': package.name or '',
                            'SEAL': package.carrier_seal or '',
                            'TYPE': package.package.name or '',
                            'LCL': lcl,
                            'VOLUME': (package.volume * ratio) or '',
                            'WEIGHT': (package.gross_weight * ratio) or '',
                            'PACKAGE': (package.total_qty * ratio) or '',
                            'PRODUCT_LIST': []
                        })
                    # fill product
                    if rec.operation == 'house':
                        for product in rec.freight_operation_item_lines_house.filtered(lambda x: x.master_item_line_package_id == package):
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
                    elif rec.operation in ['house_master','direct']:
                        for product in package.freight_item_lines:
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
                
                if not rec.sedis_api_status or rec.sedis_api_status == 'draft':
                    data['Status'] = 'pending'

                if rec.sedis_api_status == 'draft_sent':
                    data['Status'] = 'revised'

                if prealert:
                    data['Status'] = 'prealert'

                if not sedis_api_enabled:
                    #prettify and raise the data as usererror
                    raise UserError(_('Data: %s') % json.dumps(data, indent=4))

                if sedis_api_enabled == 'True' and sedis_api_endpoint_url and sedis_api_token:
                    headers = {
                        'Authorization': 'Bearer ' + sedis_api_token,
                        'Content-Type': 'application/json'
                    }
                    _logger.info(data)

                    if not rec.sedis_api_status or rec.sedis_api_status in ['draft','draft_sent'] and not prealert:
                        response = requests.post(sedis_api_endpoint_url, headers=headers, data=json.dumps(data))
                        _logger.info('SEDIS RESPONSE DRAFT')
                        _logger.info(response.text)
                        response_data = json.loads(response.text)
                        rec.sedis_api_data = response_data
                        # if 'sedis_booking_number' in response_data and response_data['sedis_booking_number'] and not rec.sedis_api_id:
                        if 'sedis_booking_number' in response_data and response_data['sedis_booking_number']:
                            rec.sedis_api_id = response_data['sedis_booking_number']
                            rec.sedis_api_status = 'draft_sent'
                            self.env.cr.commit()
                            rec.send_sedis_booking_internal_email()
                        else:
                            if 'error_message' in response_data and response_data['error_message']:
                                raise UserError('Sedis Error: '+ str(response_data['error_message']))
                            else:
                                raise UserError('Sedis Error: '+ str(response_data))

                    elif rec.sedis_api_status == 'draft_sent' and prealert:
                        if from_operation == 'house':
                            raise UserError('Please send the prealert for the master bill')

                        response = requests.post(sedis_api_endpoint_url, headers=headers, data=json.dumps(data))
                        _logger.info('SEDIS RESPONSE PREALERT')
                        _logger.info(response.text)
                        response_data = json.loads(response.text)
                        rec.sedis_api_data = response_data
                        if 'sedis_booking_number' in response_data and response_data['sedis_booking_number'] and not rec.sedis_api_id:
                            rec.sedis_api_id = response_data['sedis_booking_number']
                            self.env.cr.commit()
                        elif 'statut' in response_data and response_data['statut'] != 'Error':
                            rec.sedis_api_status = 'prealert_sent'
                            self.env.cr.commit()
                        elif 'error_message' in response_data and response_data['error_message']:
                            raise UserError('Sedis Error: '+ str(response_data['error_message']))
                        else:
                            raise UserError('Sedis Error: '+ str(response_data))

    def send_sedis_prealert_email(self):
        for rec in self:
            sedis_api_prealert_email = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_prealert_email', '')

            if sedis_api_prealert_email:
                sedis_api_prealert_email = sedis_api_prealert_email + ';'

            if rec.company_id.extended_job_no:
                sedis_api_prealert_email += rec.from_company_id.operation_supervisor_email
            else:
                sedis_api_prealert_email += rec.company_id.operation_supervisor_email

            if not sedis_api_prealert_email and self.env.user.partner_id.email:
                    sedis_api_prealert_email += ';' + self.env.user.partner_id.email

            if self.env.user.partner_id.email and sedis_api_prealert_email and not (self.env.user.partner_id.email in sedis_api_prealert_email):
                sedis_api_prealert_email += ';' + self.env.user.partner_id.email

            if sedis_api_prealert_email:
                # send mail
                body = '''
Please find attached the pre-alert of this shipment.<br/>
                '''

                booking_payment_method = ''
                if rec.booking_payment_method:
                    booking_payment_method = dict(rec.fields_get(allfields=['booking_payment_method'])['booking_payment_method']['selection'])[rec.booking_payment_method]

                body += '''
MB/L NO.: ''' +  str(rec.booking_mbl_number or '') + '''<br/>
OP: '''+  str(rec.operation_user_id.name or '') +''' <br/>
Container No.: '''+ str(rec.container_list or '') +'''<br/>
                '''

                if rec.transport == 'air':
                    body += '''
Airline: '''+ str(rec.airline_id.code or '') + ' ' + str(rec.airline_id.name) +'''<br/>
VOY: '''+ str(rec.voyage_no or '') +'''<br/>
                    '''
                else:
                    body += '''
Ship company: '''+ str(rec.shipping_line_id.code or '') + ' ' + str(rec.shipping_line_id.name) +'''<br/>
VESSEL/VOY: ''' + str(rec.vessel_id.name or '') + ' ' + str(rec.voyage_no or '') +'''<br/>
                    '''
                
                body += '''
POL: '''+ str(rec.source_location_id.name or '') +'''<br/>
POD: '''+ str(rec.destination_location_id.name or '') +'''<br/>
ATD: '''+ str(rec.atd or '') +'''<br/>
ETA: '''+ str(rec.eta or '') +'''<br/>
MB/L is '''+ str(booking_payment_method or '') +'''<br/>
============================= <br/><br/>

                            '''

                if rec.operation == 'house_master':
                    body += '''
HB/L NO.: ''' +str(rec.name or '')+ '''<br/>
SHIPPER: '''+ str(rec.shipper_id.name or '') +'''<br/>
CONSIGNEE: '''+ str(rec.consignee_id.name or '') +'''<br/>
QTY: '''+ str(rec.package_count or '') + ''' ''' + str(rec.package_type.name or '') + '''<br/>
COMMODITY is '''+ str(rec.commodities_en and rec.commodities_en.strip().replace('<br/>', '') or '') +'''<br/>
SO NO.: '''+ str(rec.booking_so_no or '') +'''<br/>
HB/L is '''+ str(rec.requirements_payment_detail or '') +'''<br/>
'''
                elif rec.house_bill_ids:
                    for house_bill in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                            
                        body += '''
HB/L NO.: ''' +str(house_bill.name)+ '''<br/>
SHIPPER: '''+ str(house_bill.shipper_id.name or '') +'''<br/>
CONSIGNEE: '''+ str(house_bill.consignee_id.name or '') +'''<br/>
QTY: '''+ str(house_bill.package_count or '') + ''' ''' + str(house_bill.package_type.name or '') + '''<br/>
COMMODITY is '''+ str(house_bill.commodities_en and house_bill.commodities_en.strip().replace('<br/>', '') or '') +'''<br/>
SO NO.: '''+ str(house_bill.booking_so_no or '') +'''<br/>
HB/L is '''+ str(house_bill.requirements_payment_detail or '') +'''<br/>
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
                    attachment_id = self.env['ir.attachment'].with_context(temporary=True)
                    attachment_id = attachment_id.create(attachment_data)
                    attachment_ids.append(attachment_id.id)

                for house_bill in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                    for document in house_bill.document_ids.filtered(lambda x: x.to_send):
                        attachment_data = {
                            'name': document.name,
                            'type': 'binary',
                            'datas': document.file,
                            'res_model': 'mail.message',
                        }
                        document.to_send = False
                        attachment_id = self.env['ir.attachment'].with_context(temporary=True)
                        attachment_id = attachment_id.create(attachment_data)
                        attachment_ids.append(attachment_id.id)

                mail_values = {
                    'subject': 'Prealert ' + rec.name,
                    'body_html': body,
                    'email_from': rec.operation_user_id.email,
                    'email_to': sedis_api_prealert_email,
                    'attachment_ids': [(6, 0, attachment_ids)],
                }

                mail = self.env['mail.mail'].sudo().create(mail_values)

                if mail:
                    mail.send()

                body += rec.send_document_to_sedis_ftp(attachment_ids)

                # record note in chatter
                message_id = self.env['mail.message'].create({
                    'body': 'Prealert has been sent to %s :\n %s' % (sedis_api_prealert_email, body),
                    'model': 'freight.operation',
                    'res_id': rec.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

    def send_document_to_sedis_ftp(self, attachment_ids = None):
        sedis_ftp_server = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_server', None)
        sedis_ftp_port = int(self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_port', None))
        sedis_ftp_user = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_user', None)
        sedis_ftp_password = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_password', None)
        sedis_ftp_path = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_path', None)

        sedis_ftp_use_ftps = int(self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_use_ftps', None))
        sedis_ftp_port_ftps = int(self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_ftp_port_ftps', None))


        send_ftp = False
        body = ''
        try:
            if sedis_ftp_server and sedis_ftp_port and sedis_ftp_user and sedis_ftp_password and sedis_ftp_path:

                if sedis_ftp_use_ftps:
                    ftp = FTP_TLS()
                    ftp.connect(sedis_ftp_server, sedis_ftp_port_ftps)
                    ftp.prot_p()
                    ftp.af = socket.AF_INET6
                    ftp.login(sedis_ftp_user, sedis_ftp_password)
                    send_ftp = True

                else:
                    ftp = FTP()
                    ftp.connect(sedis_ftp_server, sedis_ftp_port)
                    ftp.login(sedis_ftp_user, sedis_ftp_password)
                    send_ftp = True

            
            for attachement_id in attachment_ids:
                # display name of attachments sents
                attachement_id = self.env['ir.attachment'].browse(attachement_id)
                body += '<br/>Attachment: ' + attachement_id.name
                # send files to FTP
                if send_ftp:
                    file_path = Path(sedis_ftp_path + attachement_id.name.replace('#','').replace(' ','_').replace('/','_'))
                    raw_data = base64.b64decode(attachement_id.datas)
                    file = io.BytesIO(raw_data)
                    file.seek(0)
                    ftp.storbinary(f'STOR {file_path}', file)

            if send_ftp:
                ftp.quit()
        except Exception as e:
            _logger.info('---FTP ERROR---')
            _logger.info(e)

        return body

    def send_sedis_booking_internal_email(self):
            for rec in self:
                sedis_api_booking_internal_email = ''

                if rec.company_id.extended_job_no:
                    sedis_api_booking_internal_email = rec.from_company_id.operation_supervisor_email
                else:
                    sedis_api_booking_internal_email = rec.company_id.operation_supervisor_email

                if not sedis_api_booking_internal_email and self.env.user.partner_id.email:
                        sedis_api_booking_internal_email = self.env.user.partner_id.email

                if self.env.user.partner_id.email and sedis_api_booking_internal_email and not (self.env.user.partner_id.email in sedis_api_booking_internal_email):
                    sedis_api_booking_internal_email += ';' + self.env.user.partner_id.email
    
                if sedis_api_booking_internal_email:
                    # send mail
                    body = '''
    SEDIS PreBooking Notification<br/>
                    '''
    
                    booking_payment_method = ''
                    if rec.booking_payment_method:
                        booking_payment_method = dict(rec.fields_get(allfields=['booking_payment_method'])['booking_payment_method']['selection'])[rec.booking_payment_method]
    
                    
                    incoterm_place = ''
                    if rec.incoterm_place:
                        incoterm_place = rec.incoterm_place.name
                    if not incoterm_place and rec.incoterm_place_manual:
                        incoterm_place = rec.incoterm_place_manual

                    
                    body += '''
    HB/L NO.: ''' +str(rec.name or '')+ '''<br/>
    SHIPPER: '''+ str(rec.shipper_id.name or '') +'''<br/>
    CONSIGNEE: '''+ str(rec.consignee_id.name or '') +'''<br/>
    POL: '''+ str(rec.source_location_id.name or '') +'''<br/>
    POD: '''+ str(rec.destination_location_id.name or '') +'''<br/>
    CARGO READY DATE: '''+ str(rec.cargo_ready_date or '') +'''<br/>
    ETD: '''+ str((rec.booking_feeder_atd and rec.booking_feeder_atd.date()) or (rec.booking_feeder_etd and rec.booking_feeder_etd.date()) or (rec.etd) or '') +'''<br/>
    ETA: '''+ str(rec.eta or '') +'''<br/>
    PO#: '''+ str(rec.po_no or '') +'''<br/>
    SO#: '''+ str(rec.booking_so_no or '') +'''<br/>
    QTY: '''+ str(rec.package_count or '') + ''' ''' + str(rec.package_type.name or '') + '''<br/>
    GROSS WEIGHT: '''+ str(rec.gross_weight or '') +''' KG<br/>
    VOLUME: '''+ str(rec.volume or '') +''' CBM<br/>
    INCOTERMS: '''+ str(rec.incoterm.name or '') + ' ' + str(incoterm_place or '') +'''<br/>
    PLANNING CONTAINER: '''
    
                    for container in rec.planning_container_ids:
                        body += str(container.quantity or '') + ' x ' + str(container.package_type_id.code or '') + '<br/>'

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
                        attachment_id = self.env['ir.attachment'].with_context(temporary=True)
                        attachment_id = attachment_id.create(attachment_data)
                        attachment_ids.append(attachment_id.id)

                    for house_bill in rec.house_bill_ids:
                        for document in house_bill.document_ids.filtered(lambda x: x.to_send):
                            attachment_data = {
                                'name': document.name,
                                'type': 'binary',
                                'datas': document.file,
                                'res_model': 'mail.message',
                            }
                            document.to_send = False
                            attachment_id = self.env['ir.attachment'].with_context(temporary=True)
                            attachment_id = attachment_id.create(attachment_data)
                            attachment_ids.append(attachment_id.id)

                    mail_values = {
                        'subject': 'PreBooking ' + rec.name,
                        'body_html': body,
                        'email_from': self.env.user.partner_id.email,
                        'email_to': sedis_api_booking_internal_email,
                        'attachment_ids': [(6, 0, attachment_ids)],
                    }

                    mail = self.env['mail.mail'].sudo().create(mail_values)
                    
                    body += rec.send_document_to_sedis_ftp(attachment_ids)

                    if mail:
                        mail.send()

                        message_id = self.env['mail.message'].create({
                            'body': 'PreBooking has been sent to sedis API and by mail to %s :\n %s' % (sedis_api_booking_internal_email, body),
                            'model': 'freight.operation',
                            'res_id': rec.id,
                            'message_type': 'comment',
                            'subtype_id': self.env.ref('mail.mt_comment').id,
                        })
                        
    def action_sedis_api_house_old(self):
        for rec in self:
            if rec.is_sedis_api:
                if not rec.logistic_agent_id.sedis_agence_code:
                    raise UserError('The customer contact is not a Sedis Agency')

                sedis_api_endpoint_url = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_endpoint_url', None)
                sedis_api_token = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_token', None)
                sedis_api_enabled = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_enabled', False)
                sedis_api_prealert_email = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.sedis_api_prealert_email', '')

                if rec.company_id.extended_job_no:
                    if rec.from_company_id.operation_supervisor_email:
                        sedis_api_prealert_email = ';' + rec.from_company_id.operation_supervisor_email
                else:
                    if rec.company_id.operation_supervisor_email:
                        sedis_api_prealert_email = ';' + rec.company_id.operation_supervisor_email

                if not sedis_api_prealert_email and self.env.user.partner_id.email:
                        sedis_api_prealert_email = self.env.user.partner_id.email

                if self.env.user.partner_id.email and sedis_api_prealert_email and not (self.env.user.partner_id.email in sedis_api_prealert_email):
                    sedis_api_prealert_email += ';' + self.env.user.partner_id.email

                transport_mode = rec.transport
                if rec.transport == 'ocean':
                    transport_mode = 'sea'

                data = {
                    'Booking_Nr': rec.name,
                    'Status': '',
                    'Company': { # CARRIER / envoyer les list a SEDIS (sea / air)
                        'SCAC': rec.shipping_line_id.code or '',
                        'Name': rec.shipping_line_id.name or '',
                    },
                    'Office': { # ASI COMPANY IN ODOO
                        'ID': rec.company_id.company_letter_code,
                        'Name': rec.company_id.name,
                        'Address': rec.company_id.street,
                        'City': rec.company_id.city,
                        'Postal_Code': rec.company_id.zip,
                        'Country_Code': rec.company_id.country_id.code
                    },
                    'Customer': { # CONSIGNEE
                        'ID': rec.consignee_id.vat,
                        'Name': rec.consignee_id.name,
                        'Address': rec.consignee_id.street,
                        'City': rec.consignee_id.city,
                        'Postal_Code': rec.consignee_id.zip,
                        'Country_Code': rec.consignee_id.country_id.code
                    },
                    'Shipper': { # SHIPPER
                        'ID': rec.shipper_id.id,
                        'Name': rec.shipper_id.name,
                        'Address': rec.shipper_id.street,
                        'City': rec.shipper_id.city,
                        'Postal_Code': rec.shipper_id.zip,
                        'Country_Code': rec.shipper_id.country_id.code
                    },
                    'Maker': { #
                    },
                    'CodeAgence': rec.customer_contact_id.sedis_agence_code,
                    'Incoterm': rec.incoterm.code or '',
                    'Incoterm_Place': rec.incoterm_place.name or '',
                    'Pol_Code': rec.source_location_id.code,
                    'Pod_Code': rec.destination_location_id.code,
                    'Transport_Mode': transport_mode,
                    'Container_List': [],
                    'Road': [
                        {
                            'POL_Code': rec.source_location_id.code or '',
                            'ETR': '',
                            'ETD': rec.etd and str(rec.etd) or '',
                            'ETA': rec.eta and str(rec.eta) or '',
                            'ENS': '',
                            'CLG': '',
                            'Vessel': {
                                'Vessel_Imo': rec.vessel_id.code or '',
                                'Vessel_Name': rec.vessel_id.name or'',
                                'ID': '',
                            },
                            'Transport_Mode': transport_mode or '',
                            'POD_Code': rec.destination_location_id.code or '',
                            'Road_Nr': 1,
                            'Trip': '' # add airline ou company mari
                        }
                    ],
                    'Deal': rec.carrier_contract_no, # contrat company maritime
                    'OBL': rec.booking_mbl_number, # MBL
                    'TBL': rec.name, # HBL
                }
                
                if not rec.sedis_api_status or rec.sedis_api_status == 'draft':
                    data['Status'] = 'pending'

                if rec.sedis_api_status == 'draft_sent' or rec.sedis_api_status == 'prealert_sent':
                    data['Status'] = 'revised'


                if not sedis_api_enabled:
                    #prettify and raise the data as usererror
                    raise UserError(_('Data: %s') % json.dumps(data, indent=4))

                if sedis_api_enabled == 'True' and sedis_api_endpoint_url and sedis_api_token:
                    headers = {
                        'Authorization': 'Bearer ' + sedis_api_token,
                        'Content-Type': 'application/json'
                    }
                    _logger.info(data)

                    if not rec.sedis_api_status or rec.sedis_api_status == 'draft':
                        response = requests.post(sedis_api_endpoint_url, headers=headers, data=json.dumps(data))
                        _logger.info(response.text)
                        response_data = json.loads(response.text)
                        rec.sedis_api_data = response_data
                        if response_data['sedis_booking_number'] and not rec.sedis_api_id:
                            rec.sedis_api_id = response_data['sedis_booking_number']
                        if response.status_code == 200:
                                rec.sedis_api_status = 'draft_sent'


                    elif rec.sedis_api_status == 'draft_sent' :
                        if sedis_api_prealert_email:
                            # send mail
                            body = '''
                            Please find attached the pre-alert of your shipment.<br/>
                            Booking number ''' + str(rec.sedis_api_id) + '''<br/>
                            '''

                            booking_payment_method = ''
                            if rec.booking_payment_method:
                                booking_payment_method = dict(rec.fields_get(allfields=['booking_payment_method'])['booking_payment_method']['selection'])[rec.booking_payment_method]

                            body += '''
MB/L NO.: ''' +  str(rec.booking_mbl_number or '') + '''<br/>
OP: '''+  str(rec.operation_user_id.name or '') +''' <br/>
Container No.: '''+ str(rec.container_list or '') +'''<br/>
Ship company: '''+ str(rec.shipping_line_id.code or '') + ' ' + str(rec.shipping_line_id.name) +'''<br/>
VESSEL/VOY: ''' + str(rec.vessel_id.name or '') + ' ' + str(rec.voyage_no or '') +'''<br/>
POL: '''+ str(rec.source_location_id.name or '') +'''<br/>
POD: '''+ str(rec.destination_location_id.name or '') +'''<br/>
ATD: '''+ str(rec.atd or '') +'''<br/>
ETA: '''+ str(rec.eta or '') +'''<br/>
MB/L is '''+ str(booking_payment_method or '') +'''<br/>
============================= <br/><br/>

                            '''

                            if rec.operation == 'house_master':
                                body += '''
HB/L NO.: ''' +str(rec.name or '')+ '''<br/>
SHIPPER: '''+ str(rec.shipper_id.name or '') +'''<br/>
CONSIGNEE: '''+ str(rec.consignee_id.name or '') +'''<br/>
QTY: '''+ str(rec.package_count or '') + ''' ''' + str(rec.package_type.name or '') + '''<br/>
COMMODITY is '''+ str(rec.commodities_en and rec.commodities_en.strip().replace('<br/>', '') or '') +'''<br/>
HB/L is '''+ str(rec.requirements_payment_detail or '') +'''<br/>
'''
                            elif rec.house_bill_ids:
                                for house_bill in rec.house_bill_ids:
                                      
                                    body += '''
HB/L NO.: ''' +str(house_bill.name)+ '''<br/>
SHIPPER: '''+ str(house_bill.shipper_id.name or '') +'''<br/>
CONSIGNEE: '''+ str(house_bill.consignee_id.name or '') +'''<br/>
QTY: '''+ str(house_bill.package_count or '') + ''' ''' + str(house_bill.package_type.name or '') + '''<br/>
COMMODITY is '''+ str(house_bill.commodities_en and house_bill.commodities_en.strip().replace('<br/>', '') or '') +'''<br/>
HB/L is '''+ str(house_bill.requirements_payment_detail or '') +'''<br/>
----------------- <br/>
                            '''

                            body += '''<br/><br/>
                            Best regards'''

                            attachment_ids = []
                            for document in rec.document_ids:
                                attachment_data = {
                                    'name': document.name,
                                    'type': 'binary',
                                    'datas': document.file,
                                    'res_model': 'mail.message',
                                }
                                attachment_id = self.env['ir.attachment'].with_context(temporary=True)
                                attachment_id = attachment_id.create(attachment_data)
                                attachment_ids.append(attachment_id.id)

                            for house_bill in rec.house_bill_ids:
                                for document in house_bill.document_ids:
                                    attachment_data = {
                                        'name': document.name,
                                        'type': 'binary',
                                        'datas': document.file,
                                        'res_model': 'mail.message',
                                    }
                                    attachment_id = self.env['ir.attachment'].with_context(temporary=True)
                                    attachment_id = attachment_id.create(attachment_data)
                                    attachment_ids.append(attachment_id.id)

                            mail_values = {
                                'subject': 'Prealert ' + rec.name,
                                'body_html': body,
                                'email_from': rec.operation_user_id.email,
                                'email_to': sedis_api_prealert_email,
                                'attachment_ids': [(6, 0, attachment_ids)],
                            }

                            mail = self.env['mail.mail'].create(mail_values)

                            if mail:
                                mail.send()

                        response = requests.post(sedis_api_endpoint_url, headers=headers, data=json.dumps(data))
                        _logger.info(response.text)
                        response_data = json.loads(response.text)
                        rec.sedis_api_data = response_data
                        if response_data['sedis_booking_number'] and not rec.sedis_api_id:
                            rec.sedis_api_id = response_data['sedis_booking_number']

                        if response.status_code == 200:
                            rec.sedis_api_status = 'prealert_sent'

                    elif rec.sedis_api_status == 'prealert_sent':
                        raise UserError('Already sent the prealert to SEDIS')

    # Ready > Confirmed > Audit > Completed
    operation_status = fields.Selection([('ready', 'Ready'), ('confirmed', 'Confirmed'), ('audit', 'Audit'), ('completed', 'Completed')], string='Operation Status', default='ready', tracking=1, copy=False)
    operation_status_audit_date = fields.Date(compute='_compute_operation_status_audit_date', store=True)
    operation_status_complete_date = fields.Date(compute='_compute_operation_status_complete_date', store=True)
    operation_ready_to_audit = fields.Boolean(string='RtA')

    @api.depends('operation_status')
    def _compute_operation_status_audit_date(self):
        for rec in self:
            if rec.operation_status == 'audit':
                rec.with_context(bypass_operation_status=True).operation_status_audit_date = fields.Date.today()

    @api.depends('operation_status')
    def _compute_operation_status_complete_date(self):
        for rec in self:
            if rec.operation_status == 'completed':
                rec.with_context(bypass_operation_status=True).operation_status_complete_date = fields.Date.today()
    
    lock_status = fields.Selection([('locked', 'Locked'), ('unlocked', 'Unlocked')], string='Lock Status', default='unlocked', copy=False)

    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    from_company_id = fields.Many2one('res.company', 'From Company', default=lambda self: self.env.company)

    @api.onchange('company_id')
    def _onchange_company_id(self):
        for operation in self:
            operation.from_company_id = operation.company_id

    company_id_extended_job_no = fields.Boolean(related='company_id.extended_job_no')
    office_id = fields.Many2one('office', 'Office', default=lambda self: self.env.user.default_office_id.id)

    def unlink_from_master_bill(self):
        for rec in self:
            rec.master_bill_id = False
            return
            
    def unlink(self):
        for rec in self:
            if rec.operation_status in ['ready', 'confirmed']:
                if rec.invoice_ids or rec.bill_ids:
                    raise UserError('You cannot delete an operation with posted invoices or bills')
            if rec.operation_status == 'completed':
                raise UserError('You cannot delete a completed operation')
            if rec.operation_status == 'audit':
                raise UserError('You cannot delete an operation in audit status')
            if rec.lock_status == 'locked':
                raise UserError('You cannot delete a locked operation')
        return super(FreightOperation, self).unlink()

    def action_add_charge_plan_in(self):
        for operation in self:
            action = {
                'name': _('Add AR Charge Plan'),
                'type': 'ir.actions.act_window',
                'res_model': 'add.charge.plan.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': operation.id,
                    'default_direction': 'in',
                }
            }
            return action

    def action_add_charge_plan_out(self):
        for operation in self:
            action = {
                'name': _('Add AP Charge Plan'),
                'type': 'ir.actions.act_window',
                'res_model': 'add.charge.plan.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': operation.id,
                    'default_direction': 'out',
                }
            }
            return action

    def action_invoice_charge_in(self):
        for operation in self:
            action = {
                'name': _('Invoice AR Charge'),
                'type': 'ir.actions.act_window',
                'res_model': 'invoice.charge.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': operation.id,
                    'default_direction': 'in',
                    'default_type': 'create',
                    #传递销售人员ID到发票向导中，以便在创建发票时自动填充销售人员字段。
                    #或者在发票向导中使用related='operation_id.salesperson_id'来关联销售人员字段，如:
                    #salesperson_id = fields.Many2one('res.partner', string='Sales Person', related='operation_id.salesperson_id')
                    'default_salesperson_id': operation.salesperson_id.id,
                }
            }
            return action

    def action_invoice_charge_out(self):
        for operation in self:
            action = {
                'name': _('Invoice AP Charge'),
                'type': 'ir.actions.act_window',
                'res_model': 'invoice.charge.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': operation.id,
                    'default_direction': 'out',
                    'default_type': 'create',
                }
            }
            return action

    def action_invoice_ps_charge(self):
        for operation in self:
            action = {
                'name': _('Create PS Invoice'),
                'type': 'ir.actions.act_window',
                'res_model': 'invoice.ps.charge.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_operation_id': operation.id,
                }
            }
            return action

    def action_lock(self):
        for rec in self:
            rec.lock_status = 'locked'

    def action_unlock(self):
        for rec in self:
            rec.lock_status = 'unlocked'


    ''' Main Data '''

    name = fields.Char(string='Name', copy=False)
    po_no = fields.Char()
    cargo_ready_date = fields.Date()
    sale_order_id = fields.Many2one('sale.order')

    agent_id = fields.Many2one('res.partner', 'Agent', domain=lambda self: ['|',('is_agent', '=', True),('parent_id.is_agent', '=', True)])
    salesperson_id = fields.Many2one('res.partner', 'Sales Person', domain=lambda self: [])
    salesperson_text = fields.Char(related='salesperson_id.name', string="Salesperson Name", store=True)
    sale_user_id = fields.Many2one('res.users', 'Sales User')
    sale_agent_id = fields.Many2one('res.partner', 'Sales Agent', domain=lambda self: ['|',('is_agent', '=', True),('parent_id.is_agent', '=', True)])
    customer_service_user_id = fields.Many2one('res.users', 'Customer Service User')
    operation_user_id = fields.Many2one('res.users', 'Operation User', domain=lambda self: [], required=True)

    customer_id = fields.Many2one('res.partner', 'Customer', domain=lambda self: [('is_company', '=', True)], tracking=True)
    customer_contact_id = fields.Many2one('res.partner')
    customer_contact_phone = fields.Char()

    master_bill_id = fields.Many2one('freight.operation', 'Master Bill', copy=False)
    house_bill_ids = fields.One2many('freight.operation', 'master_bill_id', 'House Bills', copy=False)
    shipper_id = fields.Many2one('res.partner', 'Shipper', domain=lambda self: ['|', ('is_shipper', '=', True) ,('parent_id.is_shipper', '=', True)])
    shipper_address = fields.Text()
    consignee_id = fields.Many2one('res.partner', 'Consignee', domain=lambda self: ['|', ('is_consignee', '=', True) ,('parent_id.is_consignee', '=', True)])
    consignee_address = fields.Text()
    notify_id = fields.Many2one('res.partner', 'Notify', domain=lambda self: ['|', ('is_notify', '=', True) ,('parent_id.is_notify', '=', True)])
    notify_address = fields.Text()
    logistic_agent_id = fields.Many2one('res.partner', 'Logistic Agent', domain=lambda self: ['|',('is_agent', '=', True),('parent_id.is_agent', '=', True)])
    logistic_agent_address = fields.Text()

    @api.onchange('customer_id')
    def onchange_customer_id(self):
        for rec in self:
            rec.customer_contact_id = rec.customer_id
            if rec.customer_id.salesperson_partner_id:
                rec.salesperson_id = rec.customer_id.salesperson_partner_id

    @api.onchange('customer_contact_id')
    def onchange_customer_contact_id(self):
        for rec in self:
            rec.customer_contact_phone = rec.customer_contact_id.phone

    @api.onchange('shipper_id')
    def onchange_shipper(self):
        for rec in self:
            if rec.shipper_id:
                rec.shipper_address = rec.with_context({'lang': "en_US"}).shipper_id.contact_address.replace('\n\n', '\n')
                if rec.operation in ['direct', 'master']:
                    rec.booking_shipper_id = rec.shipper_id
                    rec.booking_shipper_address = rec.with_context({'lang': "en_US"}).shipper_address.replace('\n\n', '\n')
                    rec.booking_shipper_address = rec.booking_shipper_address.upper()

    @api.onchange('consignee_id')
    def onchange_consignee(self):
        for rec in self:
            if rec.consignee_id:
                rec.consignee_address = rec.with_context({'lang': "en_US"}).consignee_id.contact_address.replace('\n\n', '\n')
                if rec.consignee_id.eori:
                    rec.consignee_address += '\nEORI: ' + rec.consignee_id.eori
                if rec.operation in ['direct', 'master']:
                    rec.booking_consignee_id = rec.consignee_id
                    rec.booking_consignee_address = rec.with_context({'lang': "en_US"}).consignee_address.replace('\n\n', '\n')
                    rec.booking_consignee_address = rec.booking_consignee_address.upper()
                    
    @api.onchange('notify_id')
    def onchange_notify(self):
        for rec in self:
            if rec.notify_id:
                rec.notify_address = rec.notify_id.with_context({'lang': "en_US"}).contact_address.replace('\n\n', '\n')
                if rec.operation in ['direct', 'master']:
                    rec.booking_notify_id = rec.notify_id
                    rec.booking_notify_address = rec.with_context({'lang': "en_US"}).notify_address.replace('\n\n', '\n')
                    rec.booking_notify_address = rec.booking_notify_address.upper()

    @api.onchange('logistic_agent_id')
    def onchange_logistic_agent_id(self):
        for rec in self:
            if rec.logistic_agent_id:
                rec.logistic_agent_address = rec.logistic_agent_id.with_context({'lang': "en_US"}).contact_address.replace('\n\n', '\n')

    @api.onchange('booking_shipper_id')   
    def onchange_booking_shipper_id(self):
        for rec in self:
            if rec.booking_shipper_id:
                rec.booking_shipper_address = rec.booking_shipper_id.with_context({'lang': "en_US"}).contact_address.replace('\n\n', '\n')

    @api.onchange('booking_consignee_id')
    def onchange_booking_consignee_id(self):
        for rec in self:
            if rec.booking_consignee_id:
                rec.booking_consignee_address = rec.booking_consignee_id.with_context({'lang': "en_US"}).contact_address.replace('\n\n', '\n')

    @api.onchange('booking_notify_id')
    def onchange_booking_notify_id(self):
        for rec in self:
            if rec.booking_notify_id:
                rec.booking_notify_address = rec.booking_notify_id.with_context({'lang': "en_US"}).contact_address.replace('\n\n', '\n')

    '''
    @api.onchange('shipping_line')
    def onchange_shipping_line:

    copy to booking tab automaticaly: master/master+house/direct
    vessel, port of loading, port of delivery, port of transhipping

    '''

    commodities_en = fields.Html('Commodities EN', copy=False)
    commodities_en_text = fields.Text(compute='_compute_commodities_en_text')

    def _compute_commodities_en_text(self):
        for rec in self:
            if rec.commodities_en:
                soup = BeautifulSoup(rec.commodities_en, features="lxml")
                rec.commodities_en_text = soup.get_text('\n')
            else:
                rec.commodities_en_text = ''

    commodities_localized = fields.Html('Commodities Localized', copy=False)
    shipping_mark_text = fields.Html(copy=False)
    shipping_mark_text_print = fields.Text(compute='_compute_shipping_mark_text_print')
    
    def _compute_shipping_mark_text_print(self):
        for rec in self:
            if rec.shipping_mark_text:
                soup = BeautifulSoup(rec.shipping_mark_text, features="lxml")
                rec.shipping_mark_text_print = soup.get_text('\n')
            else:
                rec.shipping_mark_text_print = ''

    shipping_mark_text2 = fields.Html(copy=False)
    shipping_mark_text2_print = fields.Text(compute='_compute_shipping_mark_text2_print')

    def _compute_shipping_mark_text2_print(self):
        for rec in self:
            if rec.shipping_mark_text2:
                soup = BeautifulSoup(rec.shipping_mark_text2, features="lxml")
                rec.shipping_mark_text2_print = soup.get_text('\n')
            else:
                rec.shipping_mark_text2_print = ''

    shipping_mark_document = fields.Binary(copy=False)
    package_count = fields.Float(string="Bill Package Count", copy=False)
    package_type = fields.Many2one('freight.package', string="Bill Package Type", copy=False)
    package_description = fields.Char(string="Package Remark", copy=False)
    gross_weight = fields.Float(string="Bill Gross Weight (kg)", copy=False)
    net_weight = fields.Float(string="Bill Net Weight (kg)", copy=False)
    volume_share = fields.Float(string="Volume Share", copy=False)
    real_package_count= fields.Float(string="Real Inbound Package Count", copy=False)
    real_gross_weight = fields.Float(string="Real Inbound Gross Weight (kg)", copy=False)
    real_volume = fields.Float(string="Real Inbound Volume", copy=False, digits=(16, 3))
    real_net_weight = fields.Float(string="Real Inbound Net Weight (kg)", copy=False)
    air_ratio = fields.Float(string="Air Ratio", copy=False)
    ap_chargeable_weight = fields.Float(string="AP Chargeable Weight (kg)", copy=False)
    ar_chargeable_weight = fields.Float(string="AR Chargeable Weight (kg)", copy=False)
    split_count = fields.Integer(default=0, copy=False)
    basic_information_update_message = fields.Text(string="Basic Information Update Message", compute='compute_basic_information_update_message', copy=False)    

    @api.onchange('gross_weight', 'package_count', 'package_type', 'volume', 'shipping_mark_text', 'commodities_en', 'consignee_address', 'shipper_address', 'notify_address', 'logistic_agent_address', 'shipping_mark_text2')
    def compute_basic_information_update_message(self):
        for operation in self:
            basic_information_update_message = ''
            
            if operation.operation == 'house':
                total_weight = operation.freight_operation_item_lines_house.mapped('gross_weight')
                total_volume = operation.freight_operation_item_lines_house.mapped('volume')
                total_package_count = operation.freight_operation_item_lines_house.mapped('qty')
                if round(operation.gross_weight,3) != round(sum(total_weight),3):
                    basic_information_update_message += 'Gross Weight: ' + str(operation.gross_weight) + ' is not matching loading plan ' + str(sum(total_weight)) + '\n'
                if round(operation.volume,3) != round(sum(total_volume),3):
                    basic_information_update_message += 'Volume: ' + str(operation.volume) + ' is not matching loading plan ' + str(sum(total_volume)) + '\n'
                if round(operation.package_count,3) != round(sum(total_package_count),3):
                    basic_information_update_message += 'Package Count: ' + str(operation.package_count) + ' is not matching loading plan ' + str(sum(total_package_count)) + '\n'

                # compare ETD/ETA to master
                if operation.master_bill_id:
                    if operation.master_bill_id.etd != operation.etd:
                        basic_information_update_message += 'ETD: ' + str(operation.etd) + ' is not matching master bill ' + str(operation.master_bill_id.name) + ' ' + str(operation.master_bill_id.etd) + '\n'
                    if operation.master_bill_id.eta != operation.eta:
                        basic_information_update_message += 'ETA: ' + str(operation.eta) + ' is not matching master bill ' + str(operation.master_bill_id.name) + ' ' + str(operation.master_bill_id.eta) + '\n'
            
                for freight_operation_item_line_house in operation.freight_operation_item_lines_house:
                    master_line_id = None
                    if freight_operation_item_line_house.master_item_line_ids:
                        master_line_id = freight_operation_item_line_house.master_item_line_ids[0]

                    
                    if master_line_id:
                        if freight_operation_item_line_house.qty != master_line_id.qty:
                            basic_information_update_message += 'House Quantity: ' + str(freight_operation_item_line_house.qty) + ' is not Master loading plan ' + str(master_line_id.qty) + '\n'
                        if freight_operation_item_line_house.gross_weight != master_line_id.gross_weight:
                            basic_information_update_message += 'House Gross Weight: ' + str(freight_operation_item_line_house.gross_weight) + ' is not matching Master loading plan ' + str(master_line_id.gross_weight) + '\n'
                        if freight_operation_item_line_house.volume != master_line_id.volume:
                            basic_information_update_message += 'House Volume: ' + str(freight_operation_item_line_house.volume) + ' is not matching Master loading plan ' + str(master_line_id.volume) + '\n'

            else:
                total_weight = operation.freight_packages.mapped('gross_weight')
                total_volume = operation.freight_packages.mapped('volume')
                total_package_count = operation.freight_packages.mapped('total_qty')
                if round(operation.gross_weight,3) != round(sum(total_weight),3):
                    basic_information_update_message += 'Gross Weight: ' + str(operation.gross_weight) + ' is not matching loading plan ' + str(sum(total_weight)) + '\n'
                if round(operation.volume,3) != round(sum(total_volume),3):
                    basic_information_update_message += 'Volume: ' + str(operation.volume) + ' is not matching loading plan ' + str(sum(total_volume)) + '\n'
                if round(operation.package_count,3) != round(sum(total_package_count),3):
                    basic_information_update_message += 'Package Count: ' + str(operation.package_count) + ' is not matching loading plan ' + str(sum(total_package_count)) + '\n'

            if operation.operation == 'master':
                fields_to_compare = ['etd', 'eta', 'vessel_id']
                for house_job_id in operation.house_bill_ids:
                    # do the same for etd and eta
                    if house_job_id.etd != operation.etd:
                        basic_information_update_message += 'ETD: ' + str(operation.etd) + ' is not matching house bill ' + str(house_job_id.name) + ' ' + str(house_job_id.etd) + '\n'
                    if house_job_id.eta != operation.eta:
                        basic_information_update_message += 'ETA: ' + str(operation.eta) + ' is not matching house bill ' + str(house_job_id.name) + ' ' + str(house_job_id.eta) + '\n'

                    for freight_operation_item_line_house in house_job_id.freight_operation_item_lines_house:
                        master_line_id = None
                        if freight_operation_item_line_house.master_item_line_ids:
                            master_line_id = freight_operation_item_line_house.master_item_line_ids[0]

                        '''
                        if master_line_id:
                            if freight_operation_item_line_house.quantity != master_line_id.quantity:
                                basic_information_update_message += 'Quantity: ' + str(freight_operation_item_line_house.quantity) + ' is not matching loading plan ' + str(master_line_id.quantity) + '\n'
                            if freight_operation_item_line_house.gross_weight != master_line_id.gross_weight:
                                basic_information_update_message += 'Gross Weight: ' + str(freight_operation_item_line_house.gross_weight) + ' is not matching loading plan ' + str(master_line_id.gross_weight) + '\n'
                            if freight_operation_item_line_house.volume != master_line_id.volume:
                                basic_information_update_message += 'Volume: ' + str(freight_operation_item_line_house.volume) + ' is not matching loading plan ' + str(master_line_id.volume) + '\n'
                        '''
            

            if operation.transport == 'air':
                if operation.commodities_en_text:
                    total_lines = 0
                    for line in operation.commodities_en_text.split('\n'):
                        if len(line) > 0:
                            total_lines += math.ceil(len(line) / 20)
                    if total_lines > 20:
                        basic_information_update_message += 'Commodities: ' + str(total_lines) + ' lines, HAWB might overflow\n'

                if operation.shipping_mark_text_print:
                    total_lines = 0
                    for line in operation.shipping_mark_text_print.split('\n'):
                        if len(line) > 0:
                            total_lines += math.ceil(len(line) / 35)
                    if total_lines > 20:
                        basic_information_update_message += 'Shipping Mark: ' + str(total_lines) + ' lines, HAWB might overflow\n'

            if operation.transport == 'ocean':
                if operation.commodities_en_text:
                    total_lines = 0
                    for line in operation.commodities_en_text.split('\n'):
                        if len(line) > 0:
                            total_lines += math.ceil(len(line) / 25)
                    if total_lines > 20:
                        basic_information_update_message += 'Commodities: ' + str(total_lines) + ' lines, HBL might overflow\n'

                if operation.shipping_mark_text_print:
                    total_lines = 0
                    for line in operation.shipping_mark_text_print.split('\n'):
                        if len(line) > 0:
                            total_lines += math.ceil(len(line) / 25)
                    if total_lines > 20:
                        basic_information_update_message += 'Shipping Mark: ' + str(total_lines) + ' lines, HBL might overflow\n'

            if operation.consignee_address:
                total_lines = len(operation.consignee_address.split('\n'))
                for line in operation.consignee_address.split('\n'):
                    if len(line) > 0:
                        total_lines += math.ceil(len(line) / 25)
                if total_lines > 10:
                    basic_information_update_message += 'Consignee Address: ' + str(total_lines) + ' lines, BL might overflow\n'

            if operation.notify_address:
                total_lines = 0
                for line in operation.notify_address.split('\n'):
                    if len(line) > 0:
                        total_lines += math.ceil(len(line) / 25)
                if total_lines > 10:
                    basic_information_update_message += 'Notify Address: ' + str(total_lines) + ' lines, BL might overflow\n'

            
            if operation.shipper_address:
                total_lines = 0
                for line in operation.shipper_address.split('\n'):
                    if len(line) > 0:
                        total_lines += math.ceil(len(line) / 25)
                if total_lines > 10:
                    basic_information_update_message += 'Shipper Address: ' + str(total_lines) + ' lines, BL might overflow\n'

            operation.basic_information_update_message = basic_information_update_message
            


    operation_charge_message = fields.Text(string="Operation Charge Message", compute='_compute_operation_charge_message_message', copy=False)
    
    @api.onchange('ar_ids', 'ar_ids.price_total', 'ar_ids.quantity', 'ar_ids.amount', 'ap_ids', 'ap_ids.price_total', 'ap_ids.quantity', 'ap_ids.amount')
    def _compute_operation_charge_message_message(self):
        for operation in self:
            # display message if a charge total is 0
            operation_charge_message = ''
            for ar_id in operation.ar_ids:
                if ar_id.price_total == 0:
                    operation_charge_message += 'AR Charge: ' + ar_id.description + ' is 0\n'
            for ap_id in operation.ap_ids:
                if ap_id.price_total == 0:
                    operation_charge_message += 'AP Charge: ' + ap_id.description + ' is 0\n'
            operation.operation_charge_message = operation_charge_message


    def update_data_from_master(self):
        for operation in self:
            if operation.master_bill_id:
                operation.etd = operation.master_bill_id.etd
                operation.eta = operation.master_bill_id.eta

                for freight_operation_item_line_house in operation.freight_operation_item_lines_house:
                    master_line_id = None
                    if freight_operation_item_line_house.master_item_line_ids:
                        master_line_id = freight_operation_item_line_house.master_item_line_ids[0]
                    if master_line_id:
                        freight_operation_item_line_house.qty = master_line_id.qty
                        freight_operation_item_line_house.gross_weight = master_line_id.gross_weight
                        freight_operation_item_line_house.volume = master_line_id.volume

    def update_data_from_house(self):
        for operation in self:
            if operation.house_bill_ids:
                total_weight = operation.house_bill_ids.mapped('gross_weight')
                total_volume = operation.house_bill_ids.mapped('volume')
                total_package_count = operation.house_bill_ids.mapped('package_count')
                if sum(total_weight):
                    operation.gross_weight = sum(total_weight)
                if sum(total_volume):
                    operation.volume = sum(total_volume)
                if sum(total_package_count):
                    operation.package_count = sum(total_package_count)

    def update_data_to_house(self):
        for operation in self:
            if operation.operation == 'master' and operation.house_bill_ids:
                for house in operation.house_bill_ids:
                    #etd eta
                    house.with_context(bypass_operation_status=True).update({
                        'etd': operation.etd,
                        'eta': operation.eta,
                        'atd': operation.atd,
                        'ata': operation.ata,
                        'vessel_id': operation.vessel_id.id,
                        'voyage_no': operation.voyage_no,
                        'shipping_line_id': operation.shipping_line_id.id,
                        'airline_id': operation.airline_id.id,
                        'carrier_contract_no': operation.carrier_contract_no,
                        'booking_date': operation.booking_date,
                        'booking_agent_id': operation.booking_agent_id,
                        'booking_terms_of_carriage': operation.booking_terms_of_carriage,
                        'booking_so_no': operation.booking_so_no,
                        'source_location_id': operation.source_location_id,
                        'source_location_print': operation.source_location_print,
                        'destination_location_id': operation.destination_location_id,
                        'destination_location_print': operation.destination_location_print,
                        'booking_mbl_number': operation.booking_mbl_number,
                        'booking_transit_port_id': operation.booking_transit_port_id,
                        'booking_yard_cutoff_date': operation.booking_yard_cutoff_date,
                        'booking_third_party_payment': operation.booking_third_party_payment,
                        'booking_release_date': operation.booking_release_date,
                        'voyage_no': operation.voyage_no,
                        'booking_payment_method': operation.booking_payment_method,
                        'booking_port_of_discharge_id': operation.booking_port_of_discharge_id,
                        'booking_document_cutoff_date': operation.booking_document_cutoff_date,
                        'booking_arrival_date': operation.booking_arrival_date,
                        'booking_shipping_instruction': operation.booking_shipping_instruction,
                        'booking_shipper_id': operation.booking_shipper_id,
                        'booking_shipper_address': operation.booking_shipper_address,
                        'booking_consignee_id': operation.booking_consignee_id,
                        'booking_consignee_address': operation.booking_consignee_address,
                        'booking_notify_id': operation.booking_notify_id,
                        'booking_notify_address': operation.booking_notify_address,
                        'shipping_line_service_code': operation.shipping_line_service_code,
                        'booking_feeder_voyage_no': operation.booking_feeder_voyage_no,
                        'booking_feeder_port_of_loading_id': operation.booking_feeder_port_of_loading_id,
                        'booking_feeder_port_of_arrival_id': operation.booking_feeder_port_of_arrival_id,
                        'booking_feeder_etd': operation.booking_feeder_etd,
                        'booking_feeder_eta': operation.booking_feeder_eta,
                        'booking_feeder_remarks': operation.booking_feeder_remarks,
                        'customs_office_of_first_entry': operation.customs_office_of_first_entry,
                    })

                    house._compute_container_list()

                    ''' 
                                  <field name="booking_feeder_vessel_id" options="{ 'no_create': True }" />
                                            <field name="booking_feeder_voyage_no"/>
                                            <field name="booking_feeder_port_of_loading_id" options="{ 'no_create': True }" />
                                            <field name="booking_feeder_port_of_arrival_id" options="{ 'no_create': True }" />
                                        </group>
                                        <group>
                                            <field name="booking_feeder_etd"/>
                                            <field name="booking_feeder_eta"/>
                                            <field name="booking_feeder_remarks"/>
                    '''

                    # for freight_operation_item_line_house in house.freight_operation_item_lines_house:
                    #     master_line_id = None
                    #     if freight_operation_item_line_house.master_item_line_ids:
                    #         master_line_id = freight_operation_item_line_house.master_item_line_ids[0]

                    #     if master_line_id:
                    #         freight_operation_item_line_house.quantity = master_line_id.quantity
                    #         freight_operation_item_line_house.gross_weight = master_line_id.gross_weight
                    #         freight_operation_item_line_house.volume = master_line_id.volume

    def update_loading_plan_to_house(self):
        for operation in self:
            if operation.house_bill_ids:
                for house in operation.house_bill_ids:
                    for freight_operation_item_line_house in house.freight_operation_item_lines_house:
                        master_line_id = None
                        if freight_operation_item_line_house.master_item_line_ids:
                            master_line_id = freight_operation_item_line_house.master_item_line_ids[0]

                        if master_line_id:
                            freight_operation_item_line_house.name = master_line_id.name
                            freight_operation_item_line_house.qty = master_line_id.qty
                            freight_operation_item_line_house.package = master_line_id.package
                            freight_operation_item_line_house.gross_weight = master_line_id.gross_weight
                            freight_operation_item_line_house.volume = master_line_id.volume
                            freight_operation_item_line_house.hs_code = master_line_id.hs_code
                            freight_operation_item_line_house.marks = master_line_id.marks
                    house.update_from_loading_plan()

    def update_from_loading_plan(self):
        for operation in self:
            if operation.operation == 'house':
                total_weight = operation.freight_operation_item_lines_house.mapped('gross_weight')
                total_volume = operation.freight_operation_item_lines_house.mapped('volume')
                total_package_count = operation.freight_operation_item_lines_house.mapped('qty')
                if sum(total_weight):
                    operation.gross_weight = sum(total_weight)
                if sum(total_volume):
                    operation.volume = sum(total_volume)
                if sum(total_package_count):
                    operation.package_count = sum(total_package_count)

                operation_package_type_count = len(operation.freight_operation_item_lines_house.mapped('package'))
                if operation_package_type_count == 1:
                    operation.package_type = operation.freight_operation_item_lines_house.mapped('package')[0]
                elif operation_package_type_count > 1:
                    # set to package type with the one with code "PACKAGE" 
                    operation.package_type = self.env['freight.package'].search([('code', '=', 'PACKAGES')], limit=1)




            else:
                total_weight = operation.freight_packages.mapped('gross_weight')
                total_volume = operation.freight_packages.mapped('volume')
                total_package_count = operation.freight_packages.mapped('total_qty')
                if sum(total_weight):
                    operation.gross_weight = sum(total_weight)
                if sum(total_volume):
                    operation.volume = sum(total_volume)
                if sum(total_package_count):
                    operation.package_count = sum(total_package_count)

                if operation.operation == 'master':
                    commodities_en = ''
                    for house_job_id in operation.house_bill_ids:
                        commodities_en += house_job_id.commodities_en
                        
                    operation.commodities_en = commodities_en


    @api.onchange('volume', 'gross_weight')
    def update_air_volume(self):
        for operation in self:
            ar_chargeable_weight = round(operation.volume / 0.006)
            if ar_chargeable_weight < operation.gross_weight:
                ar_chargeable_weight = operation.gross_weight
            operation.ar_chargeable_weight = ar_chargeable_weight

    @api.onchange('air_ratio', 'real_gross_weight', 'real_volume', 'ar_chargeable_weight')
    def update_air_ratio(self):
        for operation in self:
            if operation.air_ratio:
                ap_chargeable_weight = round((((operation.real_volume / 0.006) - operation.real_gross_weight) * operation.air_ratio) + operation.real_gross_weight)
            else:
                ap_chargeable_weight = round(operation.real_volume / 0.006)
            if ap_chargeable_weight < operation.real_gross_weight:
                    ap_chargeable_weight = operation.real_gross_weight
            operation.ap_chargeable_weight = ap_chargeable_weight


    volume = fields.Float(string="Volume (cbm)", copy=False, digits=(16, 3))

    etd = fields.Date('ETD', tracking=1, copy=False)
    eta = fields.Date('ETA', tracking=1, copy=False)
    atd = fields.Date('ATD', copy=False)
    ata = fields.Date('ATA', copy=False)
    '''
    MISSING:
    POR : place of receipt
    POL: place of loading
    POD: place of destination
    DEL:  port of destination
    final: final delivery address
    CLAUSE (in sea) 
    '''
    
    estimated_time_departure = fields.Date(string='z_estimated_time_departure', copy=False)
    estimated_time_arrival = fields.Date(string='z_estimated_time_arrival', copy=False)
    requirements_terms_text = fields.Char(string="Terms (t)", copy=False)
    requirements_terms_selection = fields.Selection(selection=[
        ('cy_cy', 'CY/CY'),
        ('cy_fo', 'CY/FO'),
        ('cy_cfs', 'CY/CFS'),
        ('cy_door', 'CY/DOOR'),
        ('cfs_cy', 'CFS/CY'),
        ('cfs_cfs', 'CFS/CFS'),
        ('cfs_door', 'CFS/DOOR'),
        ('door_door', 'DOOR/DOOR'),
        ('door_cy', 'DOOR/CY'),
        ('cy_lo', 'CY/LO'),
        ('fhd_include_duty', 'FHD INCLUDE DUTY'),
        ('fhd_exclude_duty', 'FHD EXCLUDE DUTY'),
        ('cy_sd', 'CY/SD'),
        ('cy_ramp', 'CY-RAMP'),
    ], string='Terms', copy=False)
    
    requirements_payment_type = fields.Selection(
        [
            ('freight_collect', 'FREIGHT COLLECT'),
            ('freight_prepaid', 'FREIGHT PREPAID'),
        ],
        string='Payment', copy=False
    )

    @api.onchange('requirements_payment_type')
    def _onchange_requirements_payment_type(self):
        for rec in self:
            if rec.requirements_payment_type == 'freight_collect':
                rec.requirements_payment_print = 'FREIGHT COLLECT'
            elif rec.requirements_payment_type == 'freight_prepaid':
                rec.requirements_payment_print = 'FREIGHT PREPAID'

    requirements_payment_print = fields.Text(string="Payment Detail (Print)")
    requirements_payment_detail = fields.Char(string="Payment Detail", copy=False)
    
    insurance_terms = fields.Char(string='Insurance Terms', copy=False)
    insurance_terms_selection = fields.Selection(selection=[
        ('all_risks', 'All Risks'),
        ('fpa', 'Free for Particular Average (FPA)'),
        ('wpa', 'With Particular Average (WPA)'),
    ], string='Insurance Terms Selection', copy=False)

    insurance_goods_value = fields.Monetary(string='Insurance Goods Value', currency_field='insurance_goods_currency_id', copy=False)
    insurance_goods_currency_id = fields.Many2one('res.currency', string='Insurance Goods Currency', copy=False)
    insurance_ratio_client = fields.Float(string='Insurance Ratio To Client', copy=False)

    planning_container_ids = fields.One2many('freight.operation.container', 'freight_operation_id', copy=False)

    #SEA
    carrier_contract_no = fields.Char('Carrier Contract No', copy=False)
    shipping_line_id = fields.Many2one('freight.shippingline', 'Shipping Line', copy=False)
    shipping_line_service_code = fields.Char('Shipping Line Service Code', copy=False)
    voyage_no = fields.Char('Voyage No', copy=False)
    vessel_id = fields.Many2one('freight.vessel', 'Vessel', copy=False)
    delivery_date = fields.Date(copy=False)

    ''' Booking Data '''
    booking_status = fields.Selection([('draft', 'Draft'), ('confirmed', 'Confirmed'), ('cancelled', 'Cancelled')], string='Booking Status', default='draft', copy=False)
    booking_agent_id = fields.Many2one('res.partner', 'Booking Agent', copy=False)
    booking_date = fields.Date('Booking Date', copy=False)
    # GET FROM JACKY
    booking_payment_method = fields.Selection([
            ('freight_collect', 'FREIGHT COLLECT'),
            ('freight_prepaid', 'FREIGHT PREPAID'),
        ], string='Payment Method', copy=False)

    booking_terms_of_carriage = fields.Selection([
        ('cy_cy', 'CY/CY'),
        ('cy_fo', 'CY/FO'),
        ('cy_cfs', 'CY/CFS'),
        ('cy_door', 'CY/DOOR'),
        ('cfs_cy', 'CFS/CY'),
        ('cfs_cfs', 'CFS/CFS'),
        ('cfs_door', 'CFS/DOOR'),
        ('door_door', 'DOOR/DOOR'),
        ('door_cy', 'DOOR/CY'),
        ('cy_lo', 'CY/LO'),
        ('fhd_include_duty', 'FHD INCLUDE DUTY'),
        ('fhd_exclude_duty', 'FHD EXCLUDE DUTY'),
        ('cy_sd', 'CY/SD'),
        ('cy_ramp', 'CY-RAMP'),
    ], string='Terms of Carriage', copy=False)

    booking_delivery_method = fields.Selection([], string='Delivery Method', copy=False)
    booking_third_party_payment = fields.Char(string='3rd party payment', copy=False)
    booking_sale_id = fields.Many2one('sale.order', '-SO No', copy=False)
    booking_so_no = fields.Char(copy=False)
    booking_inbound_number = fields.Char(string='Inbound Number', copy=False)
    booking_release_date = fields.Date(string='SO Release Date', copy=False)
    booking_voyage_no = fields.Char(string='Booking Voyage No', copy=False)
    booking_shipping_company_id = fields.Many2one('res.partner', 'Shipping Company', copy=False)
    booking_vessel_id = fields.Many2one('freight.vessel', 'Booking Vessel Name', copy=False)
    booking_port_of_loading_id = fields.Many2one('freight.port', 'Booking Port of Loading', copy=False)
    booking_port_of_loading_text = fields.Char('Booking Port of Loading Text', copy=False)
    booking_transit_port_id = fields.Many2one('freight.port', 'Booking Transit Port', copy=False)
    booking_transit_port_text = fields.Char('Booking Transit Port   Text', copy=False)
    booking_port_of_discharge_id = fields.Many2one('freight.port', 'Booking Port of Discharge', copy=False)
    booking_port_of_discharge_text = fields.Char('Booking Port of Discharge Text', copy=False)
    booking_delivery_date = fields.Date('Booking Delivery Date', copy=False)
    booking_yard_cutoff_date = fields.Date('Booking CY Cutoff Date', copy=False)
    booking_document_cutoff_date = fields.Date('Booking DOC Cutoff Date', copy=False)
    booking_departure_date = fields.Date('Booking ETD', copy=False)
    booking_arrival_date = fields.Date('Booking ETA', copy=False)
    booking_mbl_number = fields.Char('Booking MBL Number', copy=False)
    booking_hbl_number = fields.Char('Booking HBL Number', copy=False)
    booking_shipping_instruction = fields.Text('Booking Shipping Instruction', copy=False)
    booking_bl_description = fields.Text('Booking BL Description', copy=False)
    booking_customer_id = fields.Many2one('res.partner', 'Booking Customer', copy=False)
    booking_customer_contact_id = fields.Many2one('res.partner', 'Booking Customer Contact', copy=False)
    booking_consignee_id = fields.Many2one('res.partner', 'Booking Consignee', copy=False)
    booking_consignee_address = fields.Text('Booking Consignee Address', copy=False)
    booking_shipper_id = fields.Many2one('res.partner', 'Booking Shipper', copy=False)
    booking_shipper_address = fields.Text('Booking Shipper Address', copy=False)
    booking_notify_id = fields.Many2one('res.partner', 'Booking Notify', copy=False)
    booking_notify_address = fields.Text('Booking Notify Address', copy=False)
    booking_package_quantity = fields.Float('Booking Package Quantity', copy=False)
    booking_package_type = fields.Char('Booking Package Type', copy=False)
    booking_weight_kg = fields.Float('Booking Weight', copy=False)
    booking_volume_m3 = fields.Float('Booking Volume', copy=False)
    #auto update
    booking_container_summary = fields.Char(string="Total Containers Nb", copy=False)
    booking_contract_no = fields.Char(copy=False)
    booking_un_no = fields.Char(copy=False)
    booking_un_remark = fields.Char(copy=False)
    booking_temperature = fields.Char(copy=False)
    booking_temperature_remarks = fields.Char(copy=False)
    booking_feeder_vessel_id = fields.Many2one('freight.vessel', 'Feeder Vessel', copy=False)
    booking_feeder_voyage_no = fields.Char('Feeder Voyage No', copy=False)
    booking_feeder_port_of_loading_id = fields.Many2one('freight.port', 'Feeder Port of Loading', copy=False)
    booking_feeder_port_of_loading_print = fields.Char('Feeder Port of Loading Print', copy=False)
    booking_feeder_port_of_arrival_id = fields.Many2one('freight.port', 'Feeder Port of Arrival', copy=False)
    booking_feeder_etd = fields.Datetime('Feeder ETD', copy=False)
    booking_feeder_eta = fields.Datetime('Feeder ETA', copy=False)
    booking_feeder_atd = fields.Datetime('Feeder ATD', copy=False)
    booking_feeder_ata = fields.Datetime('Feeder ATA', copy=False)
    booking_feeder_remarks = fields.Text(copy=False)
    booking_feeder_print_bl = fields.Boolean(string='Feeder Print BL', copy=False)

    @api.onchange('booking_feeder_port_of_loading_id')
    def _onchange_booking_feeder_port_of_loading_id(self):
        for rec in self:
            if rec.booking_feeder_port_of_loading_id:
                rec.booking_feeder_port_of_loading_print = rec.booking_feeder_port_of_loading_id.name

    #LOADING PLAN
    freight_operation_item_lines_house = fields.One2many('freight.item.line', 'operation_id', copy=False)
    freight_operation_item_lines = fields.One2many('freight.item.line', compute='_compute_freight_operation_item_lines', copy=False)
    freight_operation_item_lines_master = fields.One2many('freight.item.line', compute='_compute_freight_operation_item_lines_master', copy=False)
    container_list_print = fields.Text(compute='_compute_container_list_print')
    
    def _compute_container_list_print(self):
        for operation in self:
            if operation.operation == 'house':
                container_list_print = ''
                for package in operation.freight_operation_item_lines_house.mapped('master_item_line_package_id'):
                    container_list_print += package.name + ' / ' + str(package.carrier_seal or '') + '\n'
                    total_gross_weight = sum(operation.freight_operation_item_lines_house.filtered(lambda r: r.master_item_line_package_id == package).mapped('gross_weight'))
                    total_quantity = sum(operation.freight_operation_item_lines_house.filtered(lambda r: r.master_item_line_package_id == package).mapped('qty'))
                    total_volume = sum(operation.freight_operation_item_lines_house.filtered(lambda r: r.master_item_line_package_id == package).mapped('volume'))

                    package_type = None
                    for line in package.freight_item_lines.filtered(lambda line: line.house_operation_id == operation):
                        if not package_type:
                            package_type = line.house_item_line_id.package_line_id.package
                            package_type = operation.package_type
                        elif package_type and package_type != line.house_item_line_id.package_line_id.package:
                            package_type = operation.package_type

                    if not package_type:
                        package_type = operation.package_type
                    
                    container_list_print += package.package.name + ' / ' + str(round(total_quantity)) + ' ' +  (package_type.name or '') +' / ' + '{:.3f}'.format(total_gross_weight) + ' KGS / ' + '{:.3f}'.format(total_volume) + ' CBM \n'

            else:
                container_list_print = ''
                for package in operation.freight_packages:
                    package_type = ''
                    for line in package.freight_item_lines:
                        if not package_type:
                            package_type = line.package
                        elif package_type and package_type != line.package:
                            package_type = operation.package_type

                    if not package_type:
                        package_type = operation.package_type

                    container_list_print += package.name + ' / ' + str(package.carrier_seal or '') + '\n'
                    container_list_print += package.package.name + ' / ' + str(round(package.total_qty)) + ' ' +  str(package_type.name or '')  +' / ' + '{:.3f}'.format(package.gross_weight) + ' KGS / ' + '{:.3f}'.format(package.volume) + ' CBM \n'
                operation.container_list_print = container_list_print
            operation.container_list_print = container_list_print

    def refresh_from_basic_data(self):
        for operation in self:
            if operation.transport != 'air':
                for planning_container_id in operation.planning_container_ids:
                    if planning_container_id.quantity > len(operation.freight_packages.filtered(lambda r: r.package == planning_container_id.package_type_id)):
                        #add difference to  operation.freight_packages
                        for i in range(0, planning_container_id.quantity):
                            if not len(operation.freight_packages.filtered(lambda r: r.package == planning_container_id.package_type_id)) == planning_container_id.quantity:
                                freight_package_line_id = self.env['freight.package.line'].create({
                                    'name': '#',
                                    'package': planning_container_id.package_type_id.id,
                                    'shipment_id': operation.id,
                                    'qty': 1
                                })
                                
            if operation.transport == 'air' and len(operation.freight_packages) == 0 and operation.operation in ['direct', 'house_master', 'master']:
                air_package_id = self.env['freight.package'].search([('code', '=', 'AIR')], limit="1")
                freight_package_line_id = self.env['freight.package.line'].create({
                    'name': air_package_id.name,
                    'package': air_package_id.id,
                    'shipment_id': operation.id,
                    'qty': 1
                })

            freight_package_line_id = None

            if len(operation.freight_packages):
                #raise UserError(len(operation.freight_packages))
                freight_package_line_id = operation.freight_packages[0]

            current_line_count = len(operation.freight_packages.mapped('freight_item_lines'))

            if not current_line_count and freight_package_line_id and operation.operation in ['direct', 'house_master']:
                #raise UserError('toto')
                self.env['freight.item.line'].create({
                    'operation_id': operation.id,
                    'name': operation.commodities_en_text,
                    'package': operation.package_type.id,
                    'qty': operation.package_count,
                    'gross_weight': operation.gross_weight,
                    'volume': operation.volume,
                    'package_line_id': freight_package_line_id.id,
                })

    def house_refresh_from_basic_data(self):
        for rec in self:
            if len(rec.freight_operation_item_lines_house) > 1:
                raise UserError('You can only refresh if there is only one line')
            rec.onchange_package()
            

    def _compute_freight_operation_item_lines(self):
        for rec in self:
            rec.freight_operation_item_lines = rec.freight_packages.mapped('freight_item_lines')

    def _compute_freight_operation_item_lines_master(self):
        for rec in self:
            rec.freight_operation_item_lines_master = rec.freight_packages_master.mapped('freight_item_lines')

    ''' HBL Data '''
    '''
    <group>
                                    <!--<field name="barcode"/>-->
                                    <field name="hbl_no"/>
                                    <field name="freight_hbl_pc"/>
                                    <field name="freight_mbl_pc"/>
                                    <!--<field name="other_pc"/>-->
                                    <field name="notes"/>
                                    <field name="house_commodities_en"/>
                                    <field name="house_commodities_localized"/>
                                </group>
                              
                                </group>
        '''


    def generate_loading_plan(self):
        for operation in self:
                print(123)
                '''
                if not operation.freight_packages.mapped('container_type_id').count() < planning_container_id.quantity:
                    #add difference to  operation.freight_packages
                    for i in range(0, planning_container_id.quantity):
                        if not operation.freight_packages.filtered( == :
                            self.env['operation.freight_packages'].create({
                                'container_type_id': planning_container_id.container_type_id.id,
                                'freight_operation_id': operation.id
                            })
                '''

    house_hbl_no = fields.Char(copy=False)
    house_terms = fields.Char(copy=False)
    house_precarriage = fields.Char(copy=False)
    house_pay_at = fields.Char(copy=False)

    house_shipper_id = fields.Many2one('res.partner', 'House Shipper', copy=False)
    house_shipper_address = fields.Text(copy=False)
    house_consignee_id = fields.Many2one('res.partner', 'House Consignee', copy=False)
    house_consignee_address = fields.Text(copy=False)
    house_notify_id = fields.Many2one('res.partner', 'House Notify', copy=False)
    house_notify_address = fields.Text(copy=False)
    house_notify2_id = fields.Many2one('res.partner', 'House Notify2', copy=False)
    house_notify2_address = fields.Text(copy=False)

    house_container_no = fields.Text(copy=False)
    house_commodities = fields.Html(copy=False)

    house_marks = fields.Html(copy=False)
    house_package_count = fields.Float(copy=False)
    house_package_type = fields.Char(copy=False)
    house_gross_weight = fields.Char(copy=False)
    house_volume = fields.Char(copy=False)
    house_total_say = fields.Char(copy=False)

    house_commodities_en = fields.Text('House Commodities EN', copy=False)
    house_commodities_localized = fields.Text('House Commodities Localized', copy=False)

    
    ''' MBL Data '''
    master_commodities_en = fields.Text('Master Commodities EN', copy=False)
    master_commodities_localized = fields.Text('Master Commodities Localized', copy=False)


    def generate_consolidation(self):
        for rec in self:
            return {
                'name': _('Consolidation'),
                'type': 'ir.actions.act_window',
                'view_mode': 'form',
                'res_model': 'freight.operation',
                'target': 'new',
                'context': {'default_parent_id': rec.id}
            }

    def _get_default_stage_id(self):
        return self.env['shipment.stage'].search([], order='sequence', limit=1)

    def _default_random_barcode(self):
        return "".join(choice(digits) for i in range(8))


    # contacts // address
 
    ''' OTHER '''
    ap_ids = fields.One2many('freight.operation.charge', 'shipment_id', domain=[('direction', '=', 'out')], copy=False)
    ar_ids = fields.One2many('freight.operation.charge', 'shipment_id', domain=[('direction', '=', 'in')], copy=False)
    ps_ids = fields.One2many('freight.operation.charge', 'shipment_id', domain=[('direction', '=', 'ps')], copy=False)
    cc_ps_operation_id = fields.Many2one('freight.operation', string='PS CC-Job', copy=False)
    ps_invoice_ids = fields.Many2many('account.move', compute='_compute_ps_invoice_ids', string='PS Invoices')

    invoice_ids = fields.Many2many('account.move', compute='_compute_invoice_bill_ids', copy=False, store=True, relation='freight_operation_invoice_rel')
    bill_ids = fields.Many2many('account.move', compute='_compute_invoice_bill_ids', copy=False, store=True, relation='freight_operation_bill_rel')

    @api.depends('ar_ids', 'ap_ids', 'ar_ids.invoice_id', 'ap_ids.invoice_id')
    def _compute_invoice_bill_ids(self):
        for operation in self:
            invoice_ids = []
            bill_ids = []
            for ar in operation.ar_ids:
                if ar.invoice_id and not ar.invoice_id.id in invoice_ids:
                    invoice_ids.append(ar.invoice_id.id)
            for ap in operation.ap_ids:
                if ap.invoice_id and not ap.invoice_id.id in bill_ids:
                    bill_ids.append(ap.invoice_id.id)

            invoices_to_add = self.env['account.move'].search([('freight_operation_id', '=', operation.id), ('move_type', 'in', ['out_invoice', 'out_refund'])])
            for invoice in invoices_to_add:
                if not invoice.id in invoice_ids:
                    invoice_ids.append(invoice.id)

            bills_to_add = self.env['account.move'].search([('freight_operation_id', '=', operation.id), ('move_type', 'in', ['in_invoice', 'in_refund'])])
            for bill in bills_to_add:
                if not bill.id in bill_ids:
                    bill_ids.append(bill.id)

            operation.with_context(bypass_operation_status=True).invoice_ids = [(6, 0, invoice_ids)]
            operation.with_context(bypass_operation_status=True).bill_ids = [(6, 0, bill_ids)]

    def compute_invoice_bill_ids(self):
        for operation in self:
            operation._compute_invoice_bill_ids()

    @api.depends('cc_ps_operation_id', 'cc_ps_operation_id.invoice_ids')
    def _compute_ps_invoice_ids(self):
        for operation in self:
            if operation.cc_ps_operation_id:
                operation.ps_invoice_ids = operation.cc_ps_operation_id.invoice_ids
            else:
                operation.ps_invoice_ids = self.env['account.move']

    consolidation_ids = fields.One2many('freight.operation', 'parent_id', copy=False)

    def action_ready(self):
        for rec in self:
            if rec.operation_status in ['ready','confirmed']:
                rec.with_context(bypass_operation_status=True).operation_status = 'ready'
            else:
                raise UserError('Please first set back to Confirmed')

    def action_confirm(self):
        for rec in self:
            if rec.operation_status in ['ready','confirmed']:
                rec.with_context(bypass_operation_status=True).operation_status = 'confirmed'
            else:
                if rec.operation_status == 'completed':
                    raise UserError('Please first reset to Audit Status')
                if self.user_has_groups('dr_asi_freight.freight_manager'):
                    rec.with_context(bypass_operation_status=True).operation_status = 'confirmed'
                else:
                    raise UserError('Only Operation Manager return to confirm')

    def action_audit(self):
        for rec in self:
            if rec.operation_status in ['ready']:
                raise UserError('Please first set to Confirmed')
            if rec.operation_status == 'completed':
                if self.user_has_groups('dr_asi_freight.freight_finance_manager'):
                    rec.with_context(bypass_operation_status=True).operation_status = 'audit'
                    rec.with_context(bypass_operation_status=True).operation_ready_to_audit = False

                else:
                    raise UserError('Only Finance Manager can reset to audit')
            if rec.operation_status == 'confirmed':
                rec.check_audit_fields()
                can_audit = True
                for ar in rec.ar_ids:
                    if not ar.invoice_id or ar.invoice_id.state != 'posted':
                        can_audit = False
                for ap in rec.ap_ids:
                    if not ap.invoice_id:
                        can_audit = False
                if not can_audit:
                    raise UserError('Please first invoice all AR and AP and make sure AR invoices are posted')
                if self.user_has_groups('dr_asi_freight.freight_manager'):
                    rec.with_context(bypass_operation_status=True).operation_status = 'audit'
                    rec.with_context(bypass_operation_status=True).operation_ready_to_audit = False
                    rec.with_context(bypass_operation_status=True).operation_status_audit_date = fields.Datetime.now()
                else:
                    raise UserError('Only Operation Manager can set to audit')

    def check_audit_fields(self):
        errors = []
        for operation in self:

            missing_fields = []
            # if not operation.shipping_for:
            #     missing_fields.append('shipping_for')
            # if not operation.customer_id:
            #     missing_fields.append('customer_id')
            # if not operation.customer_contact_id:
            #     missing_fields.append('customer_contact_id')
            # if not operation.source_location_id:
            #     missing_fields.append('source_location_id')

            # rewrite above using a list of field instead of lots of if

            #global
            fields_to_check = ['shipping_for', 'customer_id', 'customer_contact_id', 'source_location_id', 'destination_location_id',
                    'customer_service_user_id', 'operation_user_id', 'salesperson_id',
                    'shipper_id', 'shipper_address', 'consignee_id', 'consignee_address', 'notify_id', 'notify_address',
                    'commodities_en', 'package_count', 'package_type', 'gross_weight', 'volume',
                    'booking_mbl_number', 'voyage_no', 'etd', 'atd',
                ]

            for field in fields_to_check:
                if not getattr(operation, field):
                    missing_fields.append(field)


            # master and house+master
            if operation.operation in ['master', 'house_master']:
                fields_to_check = [
                    
                ]
                for field in fields_to_check:
                    if not getattr(operation, field):
                        missing_fields.append(field)

            #for sea
            if operation.transport == 'ocean':
                fields_to_check = [
                    'vessel_id', 'shipping_line_id'
                ]
                for field in fields_to_check:
                    if not getattr(operation, field):
                        missing_fields.append(field)

                if operation.operation in ['master', 'house_master']:
                    fields_to_check = [
                        'planning_container_ids'
                    ]
                    for field in fields_to_check:
                        if not getattr(operation, field):
                            missing_fields.append(field)

            #for air
            if operation.transport == 'air':
                fields_to_check = [
                    'airline_id'
                ]
                for field in fields_to_check:
                    if not getattr(operation, field):
                        missing_fields.append(field)


            # for import
            if operation.direction == 'import':
                fields_to_check = [
                ]
                for field in fields_to_check:
                    if not getattr(operation, field):
                        missing_fields.append(field)
            
            # for export 
            if operation.direction == 'export':
                fields_to_check = [
                ]
                for field in fields_to_check:
                    if not getattr(operation, field):
                        missing_fields.append(field)
                        
            
            # remove for movers:
            if operation.shipment_type == 'moving':
                fields_to_remove_from_check = ['customer_service_user_id', 'operation_user_id', 'shipper_id', 'shipper_address', 
                    'agent_id', 'agent_address', 'shipping_mark_text', 'shipping_line_id', 'vessel_id', 'voyage_no', 'planning_container_ids', 
                    'requirements_payment_type', 'requirements_terms_selection', 'atd'
                ]
                for field in fields_to_remove_from_check:
                    if field in missing_fields:
                        missing_fields.remove(field)

            # remove for truck:
            if operation.transport == 'truck':
                fields_to_remove_from_check = [
                    'notify_id', 'notify_address', 'shipping_mark_text', 'booking_mbl_number', 'voyage_no'
                ]
                for field in fields_to_remove_from_check:
                    if field in missing_fields:
                        missing_fields.remove(field)

            # remove for train:
            if operation.transport == 'rail':
                fields_to_remove_from_check = [
                    'booking_mbl_number', 'voyage_no'
                ]
                for field in fields_to_remove_from_check:
                    if field in missing_fields:
                        missing_fields.remove(field)

            # remove for express:
            if operation.shipment_type == 'express':
                fields_to_remove_from_check = [
                    'notify_id', 'notify_address', 'consignee_id', 'consignee_address', 'voyage_no'
                ]
                for field in fields_to_remove_from_check:
                    if field in missing_fields:
                        missing_fields.remove(field)

            # remove for import:
            if operation.direction == 'import':
                fields_to_remove_from_check = [
                    'notify_id', 'notify_address', 'shipping_mark_text', 'gross_weight', 'booking_mbl_number', 'voyage_no', 'vessel_id', 'shipping_line_id'
                ]
                for field in fields_to_remove_from_check:
                    if field in missing_fields:
                        missing_fields.remove(field)

            if missing_fields and not operation.shipment_canceled:
                # get string name for the fields:
                missing_fields = [self._fields[field].string for field in missing_fields] 
                errors.append('Please fill the following fields to audit job %s: %s' % (operation.name, ', '.join(missing_fields)))
                
        if errors:
            raise UserError('\n\n'.join(errors))

    def action_complete(self):
        for rec in self:
            if rec.operation_status in ['ready', 'confirmed']:
                raise UserError('Please first set to Confirmed')
            if rec.operation_status == 'audit':
                if self.user_has_groups('dr_asi_freight.freight_finance_manager'):
                    rec.with_context(bypass_operation_status=True).operation_status = 'completed'
                else:
                    raise UserError('Only Finance Manager can set to completed')

    def action_cancel(self):
        for rec in self:
            pass
            if rec.operation_status == 'draft':
                rec.operation_status = 'canceled'
            else:
                raise UserError('Only draft operation can be canceled')

    @api.model
    def write(self, vals):
        for rec in self:
            # get from system parameters
            bypass_operation_name = self.env['ir.config_parameter'].sudo().get_param('dr_asi_freight.bypass_operation_name')
            if rec.operation_status in ['audit', 'completed']:
                # check if context has 'bypass_operation_status'
                if len(vals) == 1 and 'document_ids' in vals:
                    pass
                else:
                    if not self.env.context.get('bypass_operation_status'):
                        if rec.name != bypass_operation_name:
                            field_names = []
                            for field in vals:
                                field_label = self._fields[field].string if field in self._fields else field
                                field_names.append(field_label)
                            fields_str = ', '.join(field_names)
                            raise UserError(f'Operation {rec.name} is already in {rec.operation_status} status. You cannot modify these fields: {fields_str}')
        return super(FreightOperation, self).write(vals)

    so_no = fields.Char(string='SO Number', copy=False)
    master_bill_shipper_address = fields.Text(string='Master Bill Shipper Address', related='master_bill_id.shipper_address', copy=False)
    master_bill_notify_address = fields.Text(string='Master Bill Notify Address', related='master_bill_id.notify_address', copy=False)
    master_bill_consignee_address = fields.Text(string='Master Bill Consignee Address', related='master_bill_id.consignee_address', copy=False)
    logistic_agent_id = fields.Many2one('res.partner', 'Logistic Agent', copy=False)
    logistic_agent_address = fields.Text(copy=False)
    shipping_for = fields.Selection([('client','Client'),('agent','Agent')], string='Shipping For', required=True)
    barcode = fields.Char(string="Barcode", help="ID used for shipment identification.", default=_default_random_barcode, copy=False)
    color = fields.Integer('Color', copy=False)
    stage_id = fields.Many2one('shipment.stage', 'Stage',default=_get_default_stage_id, group_expand='_read_group_stage_ids', copy=False)
    direction = fields.Selection([('export','Export'),('import','Import'), ('inland', 'Inland')], string='Direction')
    transport = fields.Selection([('ocean','Ocean'),('air','Air'),('rail','Rail'),('truck','Truck')], string='Transport')
    operation = fields.Selection([('direct', 'Direct'), ('house', 'House'), ('master', 'Master'), ('house_master', 'House + Master')], string='Operation')
    shipment_type = fields.Selection([('freight','Freight'),('express','Express'),('logistic','Logistic'),('moving','Moving')], string='Shipment Type')
    ocean_shipment_type = fields.Selection([('fcl','FCL'),('lcl','LCL'),('conso_lcl', 'Conso LCL')], string='Ocean Shipment Type')
    inland_shipment_type = fields.Selection([('ftl','FTL'),('ltl','LTL')], string='Inland Shipment Type')

    obl = fields.Char('OBL', help='Original Bill Of Landing', copy=False)
    mbl_no = fields.Char(copy=False)
    mawb_no = fields.Char('MAWB No', copy=False)
    airline_id = fields.Many2one('freight.airline', 'Airline', copy=False)
    flight_no = fields.Char('Flight No', copy=False)
    datetime = fields.Datetime('Date', copy=False)
    truck_ref = fields.Char('CMR/RWB#/PRO#', copy=False)
    trucker = fields.Many2one('freight.trucker', 'Trucker', copy=False)
    trucker_id = fields.Many2one('fleet.vehicle', 'Trucker Vehicle', copy=False)
    trucker_number = fields.Char('Trucker No', copy=False)
    freight_pc = fields.Selection([('collect','Collect'),('prepaid','Prepaid')],string="Freight PC", copy=False)
    freight_mbl_pc = fields.Selection([('collect','Collect'),('prepaid','Prepaid')],string="Freight MB/L PC")
    freight_hbl_pc = fields.Selection([('collect','Collect'),('prepaid','Prepaid')],string="Freight HB/L PC", copy=False)
    other_pc = fields.Selection([('collect','Collect'),('prepaid','Prepaid')],string="Other PC", copy=False)
    notes = fields.Text('Notes', copy=False)
    dangerous_goods = fields.Boolean('Dangerous Goods', copy=False)
    dangerous_goods_notes = fields.Text('Dangerous Goods Info', copy=False)
    
    move_type = fields.Many2one('freight.move.type', 'Move Type', copy=False)
    tracking_number = fields.Char('Tracking Number', copy=False)
    declaration_number = fields.Char('Declaration Number', copy=False)
    declaration_date = fields.Date('Declaration Date', copy=False)
    custom_clearnce_date = fields.Datetime('Customs Clearance Date', copy=False)
    customs_office_of_first_entry = fields.Many2one('res.country', 'Customs Office of First Entry', copy=False)
    freight_orders = fields.One2many('freight.order', 'shipment_id', copy=False)
    freight_packages = fields.One2many('freight.package.line', 'shipment_id', copy=False)
    freight_packages_master = fields.One2many('freight.package.line', compute='_compute_freight_packages_master', copy=False)
    freight_services = fields.One2many('freight.service', 'shipment_id', copy=False)

    def _compute_freight_packages_master(self):
        for rec in self:
            rec.freight_packages_master = rec.house_bill_ids.mapped('freight_packages')



    hbl_no = fields.Char('HB/L No', copy=False)
    precarriage_id = fields.Many2one('res.partner', 'Pre-Carriage', copy=False)
    precarriage_details = fields.Char('Pre-Carriage Details', copy=False)

    cargo_receiving_location_id = fields.Many2one('freight.port', 'Place of Receipt', index=True, copy=False)
    cargo_receiving_location_print = fields.Char('Place of Receipt (Print)', copy=False)

    @api.onchange('cargo_receiving_location_id')
    def _onchange_cargo_receiving_location_id(self):
        for rec in self:
            if rec.transport == 'air':
                rec.cargo_receiving_location_print = rec.cargo_receiving_location_id.iata_code or ''
            else:
                rec.cargo_receiving_location_print = rec.cargo_receiving_location_id.name and rec.cargo_receiving_location_id.name.upper() or ''

    place_of_receipt = fields.Many2one('freight.port', 'zz_place_of_receipt', copy=False)
    place_of_receipt_print = fields.Char('zz_place_of_receipt_print', copy=False)

    @api.onchange('place_of_receipt')
    def _onchange_place_of_receipt(self):
        for rec in self:
            if rec.transport == 'air':
                rec.place_of_receipt_print = rec.place_of_receipt.iata_code or ''
            else:
                rec.place_of_receipt_print = rec.place_of_receipt.name and rec.place_of_receipt.name.upper() or ''

    source_location_id = fields.Many2one('freight.port', 'Port of Loading', index=True, copy=False)
    source_location_print = fields.Char('Port of Loading (Print)', copy=False)

    @api.onchange('source_location_id')
    def _onchange_source_location_id(self):
        for rec in self:
            if rec.transport == 'air':
                rec.source_location_print = rec.source_location_id.iata_code or ''
            else:
                rec.source_location_print = rec.source_location_id.name and rec.source_location_id.name.upper() or ''

    port_of_transshipment_id = fields.Many2one('freight.port', 'Port of Transshipment', copy=False)
    port_of_transshipment_print = fields.Char('Port of Transshipment (Print)', copy=False)

    transhipment_arrival_date = fields.Date('Transhipment ETA', copy=False)
    transhipment_departure_date = fields.Date('Transhipment ETD', copy=False)

    @api.onchange('port_of_transshipment_id')
    def _onchange_port_of_transshipment_id(self):
        for rec in self:
            if rec.transport == 'air':
                rec.port_of_transshipment_print = rec.port_of_transshipment_id.iata_code or ''
            else:
                rec.port_of_transshipment_print = rec.port_of_transshipment_id.name and rec.port_of_transshipment_id.name.upper() or ''

    destination_location_id = fields.Many2one('freight.port', 'Port of Discharge', index=True, copy=False)
    destination_location_print = fields.Char('Port of Discharge (Print)', copy=False)

    @api.onchange('destination_location_id')
    def _onchange_destination_location_id(self):
        for rec in self:            
            if rec.transport == 'air':
                rec.destination_location_print = rec.destination_location_id.iata_code or ''
                rec.air_to_2 = rec.destination_location_id
            else:
                rec.destination_location_print = rec.destination_location_id.name and rec.destination_location_id.name.upper() or ''

    final_destination = fields.Char(string='Place of Delivery (DEPRECATED)', copy=False)

    final_destination_id = fields.Many2one('freight.port', 'Place of Delivery', copy=False)
    final_destination_print = fields.Char('Place of Delivery (Print)', copy=False)

    @api.onchange('final_destination_id')
    def _onchange_final_destination_id(self):
        for rec in self:
            if rec.transport == 'air':
                rec.final_destination_print = rec.final_destination_id.iata_code or ''
            else:
                rec.final_destination_print = rec.final_destination_id.name and rec.final_destination_id.name.upper() or ''
            

    no_of_bl = fields.Char(string='No. of Original Bill of Lading', copy=False)

    incoterm = fields.Many2one('freight.incoterms','Incoterm', copy=False)
    incoterm_place = fields.Many2one('freight.port', 'Incoterm Place', copy=False)
    incoterm_place_manual = fields.Char('Incoterm Place Manual', copy=False)
    freight_routes = fields.One2many('freight.route', 'shipment_id', copy=False)
    freight_log = fields.One2many('shipment.log', 'shipment_id', copy=False)
    parent_id = fields.Many2one('freight.operation', 'Parent', copy=False)
    shipments_ids = fields.One2many('freight.operation', 'parent_id', copy=False)
    service_count = fields.Float('Services Count', compute='_compute_invoice', copy=False)
    invoice_count = fields.Float('Invoice Count', compute='_compute_invoice', copy=False)
    vendor_bill_count = fields.Float('Vendor Bill Count', compute='_compute_invoice', copy=False)
    
    invoice_residual = fields.Float('Invoice Residual',compute='compute_total_amount', store=True, copy=False)
    bills_residual = fields.Float('Bills Residual', compute='compute_total_amount', store=True, copy=False)
    invoice_paid_amount = fields.Float('Invoice Paid Amount', compute='compute_total_amount', store=True, copy=False)
    bills_paid_amount = fields.Float('Bills', compute='compute_total_amount', store=True, copy=False)
    actual_margin = fields.Float('Actual Margin', compute='compute_total_amount', store=True, copy=False)
    actual_margin_ratio = fields.Float('Actual Margin Ratio', compute='compute_total_amount', store=True, copy=False)
    sale_orders = fields.One2many('sale.order', 'freight_id', copy=False)
    booking_id = fields.Many2one('freight.booking', copy=False)
    service_quote_count = fields.Float('Quote Count', compute='_compute_invoice', copy=False)
    service_booking_count = fields.Float('Booking Count', compute='_compute_invoice', copy=False)
    operation_picking_ids = fields.One2many(
        'stock.picking',
        'freight_operation_id',
        string='Pickings'
    , copy=False)
    operation_product_id = fields.Many2one(
        'product.product',
        'Shipment Product'
    , copy=False)
    freight_nbr_moves_in = fields.Integer(
        compute='_compute_freight_nbr_moves',
        compute_sudo=False,
        help="Number of incoming stock moves in the past 12 months"
    , copy=False)
    freight_nbr_moves_out = fields.Integer(
        compute='_compute_freight_nbr_moves',
        compute_sudo=False,
        help="Number of outgoing stock moves in the past 12 months"
    , copy=False)
    
    def _compute_freight_nbr_moves(self):
        res = defaultdict(dict)
        incoming_moves = self.env['stock.move.line'].read_group([
                ('product_id', 'in', self.operation_product_id.ids),
                ('state', '=', 'done'),
                ('picking_code', '=', 'incoming'),
                ('date', '>=', fields.Datetime.now() - relativedelta(years=1))
            ], ['product_id'], ['product_id'])
        outgoing_moves = self.env['stock.move.line'].read_group([
                ('product_id', 'in', self.operation_product_id.ids),
                ('state', '=', 'done'),
                ('picking_code', '=', 'outgoing'),
                ('date', '>=', fields.Datetime.now() - relativedelta(years=1))
            ], ['product_id'], ['product_id'])
        for move in incoming_moves:
            res[move['product_id'][0]]['moves_in'] = int(move['product_id_count'])
        for move in outgoing_moves:
            res[move['product_id'][0]]['moves_out'] = int(move['product_id_count'])
        for operation in self:
            operation_res = res.get(operation.operation_product_id.id) or {}
            operation.freight_nbr_moves_in = operation_res.get('moves_in', 0)
            operation.freight_nbr_moves_out = operation_res.get('moves_out', 0)


    total_charge_receivable = fields.Float(compute='compute_total_amount', store=True, copy=False)
    total_charge_payable = fields.Float(compute='compute_total_amount', store=True, copy=False)
    charge_margin = fields.Float(compute='compute_total_amount', store=True, copy=False)
    charge_margin_ratio = fields.Float(compute='compute_total_amount', store=True, copy=False)
    total_invoiced = fields.Float('Total Invoiced(Receivables)', compute='compute_total_amount', store=True, copy=False)
    total_bills = fields.Float('Total Bills(Payables)', compute='compute_total_amount', store=True, copy=False)
    margin = fields.Float("Margin", compute='compute_total_amount', store=True, copy=False)
    margin_ratio = fields.Float("Margin Ratio", compute='compute_total_amount', store=True, copy=False)

    total_charge_receivable_before_ps = fields.Float('AR Before PS', compute='_compute_before_ps', store=True, copy=False)
    charge_margin_before_ps = fields.Float('Charge Margin Before PS', compute='_compute_before_ps', store=True, copy=False)
    charge_margin_ratio_before_ps = fields.Float('Charge Margin % Before PS', compute='_compute_before_ps', store=True, copy=False)
    total_invoiced_before_ps = fields.Float('Total Invoiced Before PS', compute='_compute_before_ps', store=True, copy=False)
    margin_before_ps = fields.Float('Margin Before PS', compute='_compute_before_ps', store=True, copy=False)
    margin_ratio_before_ps = fields.Float('Margin % Before PS', compute='_compute_before_ps', store=True, copy=False)

    master_total_charge_receivable = fields.Float(string="Master total AR", store=True, copy=False, compute='compute_total_amount')
    master_total_charge_payable = fields.Float(string="Master total AP", store=True, copy=False, compute='compute_total_amount')
    master_charge_margin = fields.Float(string="Master Charge Margin", store=True, copy=False, compute='compute_total_amount')
    master_charge_margin_ratio = fields.Float(string="Master Margin %", store=True, copy=False, compute='compute_total_amount')
    master_total_invoiced = fields.Float('Master Total Invoice', store=True, copy=False, compute='compute_total_amount')
    master_total_bills = fields.Float('Master Total Bills', store=True, copy=False, compute='compute_total_amount')
    master_margin = fields.Float("Master Margin", store=True, copy=False, compute='compute_total_amount')
    master_margin_ratio = fields.Float("Master Margin Ratio", store=True, copy=False, compute='compute_total_amount')
    need_to_recompute_total_amount = fields.Boolean('Need to recompute total amount', copy=False, compute='_compute_need_to_recompute_total_amount', store=True)

    @api.depends('freight_services','ar_ids','ap_ids','invoice_ids.state','bill_ids.state')
    def _compute_need_to_recompute_total_amount(self):
        for operation in self:
            operation.with_context(bypass_operation_status=True).need_to_recompute_total_amount = True
        
    # @api.depends('freight_services','ar_ids','ap_ids','total_invoiced','total_bills','invoice_residual','bills_residual','invoice_ids.state','bill_ids.state')
    def compute_total_amount(self):
        for order in self:
            invoice_amount_usd = 0.0
            bill_amount_usd = 0.0
            invoice_residual_usd = 0.0
            bills_residual_usd = 0.0
            invoice_paid_usd = 0.0
            bills_paid_usd = 0.0
            total_charge_receivable_usd = 0.0
            total_charge_payable_usd = 0.0
            charge_margin_ratio = 0.0
            margin_ratio = 0.0
            actual_margin_ratio = 0.0

            '''
            master_total_charge_receivable = 0.0
            master_total_charge_payable = 0.0
            master_charge_margin = 0.0
            master_charge_margin_ratio = 0.0
            master_total_invoiced = 0.0
            master_total_bills = 0.0
            master_margin = 0.0
            master_margin_ratio = 0.0
            '''

            master_invoice_amount_usd = 0.0
            master_bill_amount_usd = 0.0
            master_invoice_residual_usd = 0.0
            master_bills_residual_usd = 0.0
            master_invoice_paid_usd = 0.0
            master_bills_paid_usd = 0.0
            master_total_charge_receivable_usd = 0.0
            master_total_charge_payable_usd = 0.0
            master_charge_margin_ratio = 0.0
            master_margin_ratio = 0.0
            master_actual_margin_ratio = 0.0

            for ar_charge in order.ar_ids:                
                total_charge_receivable_usd += ar_charge.price_total_usd
                if order.operation == 'master':
                    master_total_charge_receivable_usd += ar_charge.price_total_usd

            for ap_charge in order.ap_ids:
                total_charge_payable_usd -= ap_charge.price_total_usd
                if order.operation == 'master':
                    master_total_charge_payable_usd -= ap_charge.price_total_usd

            if order.operation == 'master':
                for house_bill_id in order.house_bill_ids:
                    for house_ar_charge in house_bill_id.ar_ids:
                        #total_charge_receivable_usd += house_ar_charge.price_total_usd
                        master_total_charge_receivable_usd += house_ar_charge.price_total_usd
                    for house_ap_charge in house_bill_id.ap_ids:
                        #total_charge_payable_usd -= house_ap_charge.price_total_usd
                        master_total_charge_payable_usd -= house_ap_charge.price_total_usd

            all_operations_ids = []
            all_operations_ids.append(order.id)
            operation_id = order.id

            invoices = self.env['account.move'].sudo().search([('freight_operation_id', '=', order.id), ('move_type', 'in', ['out_invoice','out_refund']),('state', 'in', ['draft','posted'])])
            for invoice in invoices:
                invoice_amount_usd += invoice.amount_total_in_usd_signed
                invoice_residual_usd += invoice.amount_residual_in_usd_signed
                if order.operation == 'master':
                    master_invoice_amount_usd += invoice.amount_total_in_usd_signed
                    master_invoice_residual_usd += invoice.amount_residual_in_usd_signed

            bills = self.env['account.move'].sudo().search([('freight_operation_id', '=', order.id), ('move_type', 'in', ['in_invoice','in_refund']),('state', 'in', ['draft','posted'])])
            for bill in bills:
                bill_amount_usd += bill.amount_total_in_usd_signed
                bills_residual_usd += bill.amount_residual_in_usd_signed
                if order.operation == 'master':
                    master_bill_amount_usd += bill.amount_total_in_usd_signed
                    master_bills_residual_usd += bill.amount_residual_in_usd_signed

            if order.operation == 'master':
                house_invoices = self.env['account.move'].sudo().search([('freight_operation_id.master_bill_id', '=', order.id), ('move_type', 'in', ['out_invoice','out_refund']),('state', 'in', ['draft','posted'])])
                for invoice in house_invoices:
                    master_invoice_amount_usd += invoice.amount_total_in_usd_signed
                    master_invoice_residual_usd += invoice.amount_residual_in_usd_signed

                house_bills = self.env['account.move'].sudo().search([('freight_operation_id.master_bill_id', '=', order.id), ('move_type', 'in', ['in_invoice','in_refund']),('state', 'in', ['draft','posted'])])
                for bill in house_bills:
                    master_bill_amount_usd += bill.amount_total_in_usd_signed
                    master_bills_residual_usd += bill.amount_residual_in_usd_signed

            # for accounting
            order.with_context(bypass_operation_status=True).total_charge_receivable = total_charge_receivable_usd
            order.with_context(bypass_operation_status=True).total_charge_payable = total_charge_payable_usd
            order.with_context(bypass_operation_status=True).charge_margin = total_charge_receivable_usd + total_charge_payable_usd
            
            order.with_context(bypass_operation_status=True).total_invoiced = invoice_amount_usd
            order.with_context(bypass_operation_status=True).total_bills = bill_amount_usd
            order.with_context(bypass_operation_status=True).margin =  invoice_amount_usd + bill_amount_usd

            order.with_context(bypass_operation_status=True).invoice_residual = invoice_residual_usd
            order.with_context(bypass_operation_status=True).invoice_paid_amount = invoice_amount_usd - invoice_residual_usd

            order.with_context(bypass_operation_status=True).bills_residual = bills_residual_usd
            order.with_context(bypass_operation_status=True).bills_paid_amount = bill_amount_usd - bills_residual_usd

            order.with_context(bypass_operation_status=True).actual_margin = order.invoice_paid_amount + order.bills_paid_amount

            if order.total_charge_receivable:
                order.with_context(bypass_operation_status=True).charge_margin_ratio = order.charge_margin / order.total_charge_receivable
            else:
                order.with_context(bypass_operation_status=True).charge_margin_ratio = 0.0

            if order.total_invoiced:
                order.with_context(bypass_operation_status=True).margin_ratio = order.margin / order.total_invoiced
            else:
                order.with_context(bypass_operation_status=True).margin_ratio = 0.0

            if order.invoice_paid_amount:
                order.with_context(bypass_operation_status=True).actual_margin_ratio = order.actual_margin / order.invoice_paid_amount
            else:
                order.with_context(bypass_operation_status=True).actual_margin_ratio = 0.0

            # for master
            order.with_context(bypass_operation_status=True).master_total_charge_receivable = master_total_charge_receivable_usd
            order.with_context(bypass_operation_status=True).master_total_charge_payable = master_total_charge_payable_usd
            order.with_context(bypass_operation_status=True).master_charge_margin = master_total_charge_receivable_usd + master_total_charge_payable_usd
            order.with_context(bypass_operation_status=True).master_total_invoiced = master_invoice_amount_usd
            order.with_context(bypass_operation_status=True).master_total_bills = master_bill_amount_usd
            order.with_context(bypass_operation_status=True).master_margin = master_invoice_amount_usd + master_bill_amount_usd

            if order.master_total_charge_receivable:  # if order.master_total_charge_receivable:
                order.with_context(bypass_operation_status=True).master_charge_margin_ratio = order.master_charge_margin / order.master_total_charge_receivable
            else:
                order.with_context(bypass_operation_status=True).master_charge_margin_ratio = 0.0

            if order.master_total_invoiced:
                order.with_context(bypass_operation_status=True).master_margin_ratio = order.master_margin / order.master_total_invoiced
            else:
                order.with_context(bypass_operation_status=True).master_margin_ratio = 0.0

    @api.depends(
        'ar_ids.price_total_usd', 'ap_ids.price_total_usd', 'ps_ids.price_total_usd',
        'cc_ps_operation_id', 'cc_ps_operation_id.invoice_ids.state',
        'cc_ps_operation_id.invoice_ids.amount_total_in_usd_signed',
        'invoice_ids.amount_total_in_usd_signed', 'invoice_ids.state',
        'bill_ids.amount_total_in_usd_signed', 'bill_ids.state',
    )
    def _compute_before_ps(self):
        for order in self:
            total_charge_receivable_usd = sum(c.price_total_usd for c in order.ar_ids)
            total_charge_payable_usd = -sum(c.price_total_usd for c in order.ap_ids)
            total_ps_charge_usd = sum(c.price_total_usd for c in order.ps_ids)

            total_charge_receivable_before_ps_usd = total_charge_receivable_usd - total_ps_charge_usd
            charge_margin_before_ps_usd = total_charge_receivable_before_ps_usd + total_charge_payable_usd

            invoice_amount_usd = sum(
                inv.amount_total_in_usd_signed
                for inv in order.invoice_ids
                if inv.state in ('draft', 'posted') and inv.move_type == 'out_invoice'
            )
            bill_amount_usd = -sum(
                bill.amount_total_in_usd_signed
                for bill in order.bill_ids
                if bill.state in ('draft', 'posted') and bill.move_type == 'in_invoice'
            )

            ps_invoice_amount_usd = 0.0
            if order.cc_ps_operation_id:
                ps_invoices = self.env['account.move'].sudo().search([
                    ('freight_operation_id', '=', order.cc_ps_operation_id.id),
                    ('move_type', 'in', ['out_invoice', 'out_refund']),
                    ('state', 'in', ['draft', 'posted']),
                ])
                for ps_inv in ps_invoices:
                    ps_invoice_amount_usd += ps_inv.amount_total_in_usd_signed

            total_invoiced_before_ps_usd = invoice_amount_usd - ps_invoice_amount_usd
            margin_before_ps_usd = total_invoiced_before_ps_usd - bill_amount_usd

            order.total_charge_receivable_before_ps = total_charge_receivable_before_ps_usd
            order.charge_margin_before_ps = charge_margin_before_ps_usd
            order.charge_margin_ratio_before_ps = (
                charge_margin_before_ps_usd / total_charge_receivable_before_ps_usd
                if total_charge_receivable_before_ps_usd else 0.0
            )
            order.total_invoiced_before_ps = total_invoiced_before_ps_usd
            order.margin_before_ps = margin_before_ps_usd
            order.margin_ratio_before_ps = (
                margin_before_ps_usd / total_invoiced_before_ps_usd
                if total_invoiced_before_ps_usd else 0.0
            )

    @api.model
    def _read_group_stage_ids(self,stages,domain,order):
        stage_ids = self.env['shipment.stage'].search([])
        return stage_ids

    @api.depends('freight_services')
    def _compute_invoice(self):
        for order in self:
            order.service_count = len(order.freight_services)
            order.service_quote_count = len(order.sale_orders)
            order.invoice_count = self.env['account.move'].sudo().search_count([('freight_operation_id','=', order.id),('move_type','=', 'out_invoice')])
            order.vendor_bill_count  = self.env['account.move'].sudo().search_count([('freight_operation_id','=', order.id),('move_type','=', 'in_invoice')])
            order.service_booking_count = 1 if self.booking_id else 0

    @api.depends('freight_routes.picking_id')
    def _compute_picking_ids(self):
        for rec in self:
            rec.picking_ids = rec.freight_routes.picking_id

    def button_services(self):
        services = self.mapped('freight_services')
        action = self.env["ir.actions.actions"]._for_xml_id("dr_asi_freight.view_freight_service_action")
        action['context'] = {'default_shipment_id': self.id}
        action['domain'] = [('id', 'in', services.ids)]
        return action

    def button_services_quotes(self):
        action = {
            'name': _('Sales Order(s)'),
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'target': 'current',
        }
        action['context'] = {'default_freight_id': self.id}
        sale_order_ids = self.sale_orders.ids
        if len(sale_order_ids) == 1:
            action['res_id'] = sale_order_ids[0]
            action['view_mode'] = 'form'
        else:
            action['view_mode'] = 'tree,form'
            action['domain'] = [('id', 'in', sale_order_ids)]
        return action

    def button_services_bookings(self):
        action = {
            'name': _('Booking'),
            'type': 'ir.actions.act_window',
            'res_model': 'freight.booking',
            'target': 'current',
        }
        action['domain'] =[('id', '=', self.booking_id.id)]
        booking_id = self.booking_id.id
        action['res_id'] = booking_id
        action['view_mode'] = 'form'
        return action

    def button_customer_invoices(self):
        invoices = self.env['account.move'].sudo().search([('freight_operation_id', '=', self.id), ('move_type', '=', 'out_invoice')])
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_out_invoice_type")
        action['context'] = {'default_freight_operation_id': self.id,'default_move_type': 'out_invoice',}
        if len(invoices) == 1:
            form_view = [(self.env.ref('account.view_move_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = invoices.id
        else:
            action['domain'] = [('id', 'in', invoices.ids)]
        return action

    def button_vendor_bills(self):
        invoices = self.env['account.move'].sudo().search([('freight_operation_id', '=', self.id), ('move_type', '=', 'in_invoice')])
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_in_invoice_type")
        action['context'] = {'default_freight_operation_id': self.id, 'default_move_type': 'in_invoice', }
        if len(invoices) == 1:
            form_view = [(self.env.ref('account.view_move_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = invoices.id
        else:
            action['domain'] = [('id', 'in', invoices.ids)]
        return action

    @api.model
    def create(self, values):
        if not values.get('name', False) or values['name'] == _('New'):
            '''
            if values.get('operation') == 'master':
                values['name'] = self.env['ir.sequence'].next_by_code('freight.operation') or _('New')
            elif values.get('operation') == 'house':
                values['name'] = self.env['ir.sequence'].next_by_code('operation.house') or _('New')
            elif values.get('operation') == 'direct':
                values['name'] = self.env['ir.sequence'].next_by_code('operation.direct') or _('New')
            '''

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

            current_year = fields.Datetime.now().strftime('%y')
            current_month = fields.Datetime.now().strftime('%m')
            
            current_sequence = values['name'] = self.env['ir.sequence'].next_by_code('operation') or _('New')

            '''
                    A(ASI)C(CHINA) S(SEA)/A(Air)/Land(LO)  E(Export)/I(Import) (all inland LO)
            get list from jacky
            23 (year) 09 (month) 0001 (job number)
            '''
            company_id = self.env['res.company'].sudo().browse(values.get('company_id', False))
            from_company_id = self.env['res.company'].sudo().browse(values.get('from_company_id', False))
            if company_id.extended_job_no and from_company_id and from_company_id != company_id:
                name = str(company_id.sudo().company_letter_code or 'XX') + str(from_company_id.sudo().company_letter_code or 'XX') + transport + direction + current_year + current_month + str(current_sequence).zfill(4)
            else:
                name = str(company_id.sudo().company_letter_code or 'XX') + transport + direction + current_year + current_month + str(current_sequence).zfill(4)

            values['name'] = name
            values['booking_hbl_number'] = name

        id_data = super(FreightOperation, self).create(values).id
        id = self.env['freight.operation'].browse(id_data)
        '''
        if not values.get('name', False) or values['name'] == _('New'):
            if values.get('operation') == 'master':
                values['name'] = self.env['ir.sequence'].next_by_code('operation.master') or _('New')
            elif values.get('operation') == 'house':
                values['name'] = self.env['ir.sequence'].next_by_code('operation.house') or _('New')
            elif values.get('operation') == 'direct':
                values['name'] = self.env['ir.sequence'].next_by_code('operation.direct') or _('New')
        if values.get('name', False) and not values.get('tracking_number', False):
            values['tracking_number'] = values.get('name', False)
        id_data = super(FreightOperation, self).create(values).id
        id = self.env['freight.operation'].browse(id_data)
        if id.transport == 'air':
            self.env['freight.route'].create({'source_location_id': id.source_location_id.id,
                                              'destination_location_id': id.destination_location_id.id,
                                              'main_carriage': True,
                                              'transport':id.transport,
                                              'mawb_no': id.mawb_no,
                                              'airline_id': id.airline_id.id,
                                              'flight_no': id.flight_no,
                                              'shipment_id': id.id})
        if id.transport == 'ocean':
            self.env['freight.route'].create({'source_location_id': id.source_location_id.id,
                                              'destination_location_id': id.destination_location_id.id,
                                              'main_carriage': True,
                                              'transport':id.transport,
                                              'shipping_line_id': id.shipping_line_id.id,
                                              'vessel_id': id.vessel_id.id,
                                              'obl': id.obl,
                                              'shipment_id': id.id})
        if id.transport == 'land':
            self.env['freight.route'].create({'source_location_id': id.source_location_id.id,
                                              'destination_location_id': id.destination_location_id.id,
                                              'main_carriage': True,
                                              'transport':id.transport,
                                              'truck_ref': id.truck_ref,
                                              'trucker': id.trucker.id,
                                              'trucker_number': id.trucker_number,
                                              'shipment_id': id.id})
        if 'default_booking_id' in self._context.keys():
            book = self.env['freight.booking'].browse(self._context.get('default_booking_id'))
            book.freight_id = id.id
        '''
        return id

    @api.depends('transport')
    @api.onchange('source_location_id')
    def onchange_source_location_id(self):
        for line in self:
            if line.transport == 'air':
                return {'domain': {'source_location_id': [('air', '=', True)]}}
            elif line.transport == 'ocean':
                return {'domain': {'source_location_id': [('ocean', '=', True)]}}
            elif line.transport == 'land':
                return {'domain': {'source_location_id': [('land', '=', True)]}}

    @api.depends('transport')
    @api.onchange('destination_location_id')
    def onchange_destination_location_id(self):
        for line in self:
            if line.transport == 'air':
                return {'domain': {'destination_location_id': [('air', '=', True)]}}
            elif line.transport == 'ocean':
                return {'domain': {'destination_location_id': [('ocean', '=', True)]}}
            elif line.transport == 'land':
                return {'domain': {'destination_location_id': [('land', '=', True)]}}

    @api.depends('transport')
    @api.onchange('trucker_id')
    def _onchange_trucker_id(self):
        if self.trucker_id:
            self.trucker_number = self.trucker_id.license_plate

    def generate_from_the_orders(self):
        for line in self:
            packages = []
            for order in line.freight_orders:
                packages.append((0, 0, {'name': order.name,
                                        'package':order.package.id,
                                        'qty': order.qty,
                                        'volume': order.volume,
                                        'gross_weight': order.gross_weight,
                                        'shipment_id':line.id,
                                        'type':order.type}))
            self.freight_packages.unlink()
            self.write({'freight_packages':packages})

    def action_view_freight_stock_move_lines(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("stock.stock_move_line_action")
        action['domain'] = [('product_id', '=', self.operation_product_id.id)]
        return action

    document_ids = fields.One2many('freight.operation.document', 'operation_id', copy=False)