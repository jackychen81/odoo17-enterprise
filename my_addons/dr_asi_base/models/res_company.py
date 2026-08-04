# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from random import choice
from string import digits
from json import dumps
import json
import datetime
from datetime import datetime as dt

_logger = logging.getLogger(__name__)

class Company(models.Model):
    _inherit = 'res.company'

    sa_manager_id = fields.Many2one('res.users', string='SA Expense Manager', tracking=True)
    hr_manager_id = fields.Many2one('res.users', string='HR Expense Manager', tracking=True)
    company_letter_code = fields.Char(string='Company Letter Code', tracking=True)
    office_ids = fields.One2many('office', 'company_id', string='Offices')
    sedis_id = fields.Integer(string='Sedis ID', tracking=True)
    extended_job_no = fields.Boolean()
    city_english = fields.Char()
    discount_account_id = fields.Many2one("account.account", string="Discount Account", domain=lambda self: "[('company_id.id', '=', id)]")
    intercompany_account_id = fields.Many2one("account.account", string="Intercompany Account", domain=lambda self: "[('company_id.id', '=', id)]")
    bank_charge_account_id = fields.Many2one("account.account", string="Bank Charge Account", domain=lambda self: "[('company_id.id', '=', id)]")
    intercompany_journal_id = fields.Many2one("account.journal", string="Intercompany Journal", domain=lambda self: "[('company_id.id', '=', id)]")
    hide_invoice_exchange_rate = fields.Boolean()
    allow_charge_to_account_move_multiple_taxes = fields.Boolean()
    is_movers = fields.Boolean('Is Movers')

    company_print_logo = fields.Image()
    
    cost_center = fields.Selection([
        ('SHANGHAI BRANCH', 'SHANGHAI BRANCH'),
        ('NINGBO BRANCH', 'NINGBO BRANCH'),
        ('QINGDAO BRANCH', 'QINGDAO BRANCH'),
        ('XIAMEN BRANCH', 'XIAMEN BRANCH'),
        ('SHENZHEN BRANCH', 'SHENZHEN BRANCH'),
        ('HONGKONG BRANCH', 'HONGKONG BRANCH'),
        ('CAMBODIA BRANCH', 'CAMBODIA BRANCH'),
        ('VIETNAM BRANCH', 'VIETNAM BRANCH'),
    ])

    bl_tc_col1 = fields.Html()
    bl_tc_col2 = fields.Html()

    company_bl_signature = fields.Image()
    company_bl_stamp = fields.Image()

    partner_submission_manager_user_id = fields.Many2one('res.users')
    partner_submission_finance_user_id = fields.Many2one('res.users')

    statement_footer = fields.Html()
    statement_from_name = fields.Char()
    statement_from_email = fields.Char()

    operation_supervisor_email = fields.Char()

    payable_approval_approver_id = fields.Many2one('res.users')
    payable_finance_approval_approver_id = fields.Many2one('res.users')
    payable_approval_preparer_id = fields.Many2one('res.users')
    payable_approval_final_approver_id = fields.Many2one('res.users')


    ics2_linktech_declarant_contact_id = fields.Many2one('res.partner', string='ICS2 Declarant Contact')
    ics2_linktech_declarant_name = fields.Char(string='ICS2 Declarant Name')
    ics2_linktech_declarant_eori = fields.Char(string='ICS2 Declarant EORI')
    ics2_linktech_declarant_address = fields.Char(string='ICS2 Declarant Address')
    ics2_linktech_declarant_street = fields.Char(string='ICS2 Declarant Street')
    ics2_linktech_declarant_city = fields.Char(string='ICS2 Declarant City')
    ics2_linktech_declarant_country_code = fields.Char(string='ICS2 Declarant Country Code')
    ics2_linktech_declarant_post_code = fields.Char(string='ICS2 Declarant Post Code')
    
    ics2_linktech_declarant_email = fields.Char(string='ICS2 Declarant Email')
    ics2_linktech_trade_code = fields.Char()
    ics2_linktech_company_code = fields.Char()
    ics2_linktech_encryption_key = fields.Char()
    


class Office(models.Model):
    _name = 'office'

    company_id = fields.Many2one('res.company', string='Company')
    name = fields.Char(string='Office Name', tracking=True)
    code = fields.Char(string='Office Code', tracking=True)

