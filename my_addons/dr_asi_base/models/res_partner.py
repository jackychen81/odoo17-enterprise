# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from random import choice
from string import digits
from json import dumps
import json
import datetime
from datetime import datetime as dt
import pyodbc

_logger = logging.getLogger(__name__)

class Partner(models.Model):
    _inherit = 'res.partner'

    is_prealert_contract = fields.Boolean(string='Is Prealert Contract')
    salesperson_partner_id = fields.Many2one('res.partner', string='Salesperson Partner', tracking=True)
    is_consignee = fields.Boolean(string='Is Consignee', tracking=True)
    is_shipper = fields.Boolean(string='Is Shipper', tracking=True)
    is_notify = fields.Boolean(string='Is Notify', tracking=True)
    is_agent = fields.Boolean(string='Is Agent', tracking=True)
    is_carrier = fields.Boolean(string='Is Carrier', tracking=True)
    is_customs_broker = fields.Boolean(string='Is Customs Broker', tracking=True)
    is_booking_agent = fields.Boolean(string='Is Booking Agent', tracking=True)
    is_destination_agent = fields.Boolean(string='Is Destination Agent', tracking=True)
    is_consignor = fields.Boolean(string='Is Consignor', tracking=True)
    is_local = fields.Boolean(string='Is Local', tracking=True)
    is_insurer = fields.Boolean(string='Is Insurer', tracking=True)
    is_stock = fields.Boolean(string='Is Stock', tracking=True)
    is_others = fields.Boolean(string='Is Others', tracking=True)
    is_sedis_api = fields.Boolean(string='Is Sedis API', tracking=True)
    is_salesperson = fields.Boolean(string='Is Salesperson', tracking=True)
    is_db_company_partner = fields.Boolean(string='Is DB Company Partner', tracking=True)
    is_sea = fields.Boolean(string='Is Sea', tracking=True)
    is_air = fields.Boolean(string='Is Air', tracking=True)
    ufida_code = fields.Char(string='Ufida Code', tracking=True)
    ufida_category_code = fields.Char(string='Ufida Category Code', tracking=True)
    is_buy_bill_vendor = fields.Boolean(string='Is Buy Bill Vendor', tracking=True)
    memo = fields.Text(string='Memo', tracking=True)
    partner_currency_id = fields.Many2one('res.currency', string='Partner Currency', tracking=True)
    is_business = fields.Boolean(string='Is Business', tracking=True)
    vat_rate = fields.Selection(
        [
            ('0', '0%'),
            ('1', '1%'),
            ('3', '3%'),
            ('5', '5%'),
            ('6', '6%'),
            ('8', '8% (VN special)'),
            ('9', '9%'),
            ('10', '10% (KH & VN special)'),
            ('11', '11%'),
            ('13', '13%'),
        ],
        string='VAT Rate', tracking=True
    )

    credit_date_type = fields.Selection(
        [
            ('operation_date', 'Operation Date'),
            ('account_date', 'Account Date'),
            ('invoice_date', 'Invoice Date'),
            ('loading_date', 'Loading Date'),
            ('etd', 'ETD'),
            ('eta', 'ETA'),
            ('charge_input_date', 'Charge Input Date'),
            ('entrust_date', 'Entrust Date'),
            ('barge_date', 'Barge Date'),
        ],
        string='Credit Date Type',
        tracking=True
    )

    credit_before_after = fields.Selection(
        [
            ('before', 'Before'),
            ('after', 'After'),
        ],
        string='Credit Before After',
        tracking=True
    )

    credit_days_limited = fields.Integer(string='Credit Days Limited', tracking=True)
    credit_limit_currency_id = fields.Many2one('res.currency', string='Credit Limit Currency', tracking=True)
    credit_limit_amount = fields.Monetary(currency_field='credit_limit_currency_id', string='Credit Limit Amount', tracking=True)

    eori = fields.Char()
    invoice_name = fields.Char()
    sedis_agence_code = fields.Char(string='Sedis Agence Code', tracking=True)
    company_localized_name = fields.Char(string='Company Localized Name', tracking=True)
    import_ref = fields.Char(string='Import Ref')
    customer_payment_method = fields.Many2one("account.payment.method",string="Customer Payment Method", domain=[('payment_type','=','inbound')])
    vendor_payment_method = fields.Many2one("account.payment.method", string="Vendor Payment Method", domain=[('payment_type','=','outbound')])
    

    @api.onchange('is_booking_agent','is_destination_agent')
    def _onchange_is_booking_agent(self):
        for contact in self:
            if contact.is_booking_agent or contact.is_destination_agent:
                contact.is_agent = True
