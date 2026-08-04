# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError
import pyodbc
import re

class PartnerSubmission(models.Model):
    _name = 'partner.submission'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Partner Submission'

    partner_id = fields.Many2one('res.partner', readonly=True, copy=False)

    status = fields.Selection(
        [
            ('draft', 'Draft'),
            ('submitted_bm', 'Submitted Branch Manager'),
            ('submitted_finance', 'Submitted Finance'),
            ('approved', 'Approved'),
        ],
        string='Status',
        default='draft',
        copy=False,
        tracking=True,
    )

    submitted_to_ufida = fields.Boolean(string='Submitted to UFIDA', readonly=True)
    name = fields.Char(required=True, copy=False, default='')
    name_chinese = fields.Char() # CusLPerson
    name_short = fields.Char(string='Short Name (UFIDA)', required=True, size=59)
    ufida_code = fields.Char(readonly=True, copy=False)
    ufida_category_code = fields.Char()
    memo = fields.Text()
    preferred_language_id = fields.Many2one('res.lang', string='Preferred Language')
    remarks = fields.Html()
    address = fields.Char()
    city = fields.Char()
    state_id = fields.Many2one('res.country.state')
    country_id = fields.Many2one('res.country')
    currency_id = fields.Many2one('res.currency')
    zip = fields.Char()
    phone = fields.Char()
    mobile = fields.Char()
    email = fields.Char()

    @api.onchange('email')
    def _onchange_email(self):
        for submission in self:
            if submission.email:
                if not re.match(r'[\w\.-]+@[\w\.-]+\.\w+', submission.email):
                    raise UserError('Invalid email address')

    @api.onchange('contact_mail')
    def _onchange_contact_email(self):
        for submission in self:
            if submission.contact_mail:
                if not re.match(r'[\w\.-]+@[\w\.-]+\.\w+', submission.contact_mail):
                    raise UserError('Invalid contact email address')

    @api.onchange('finance_contact_mail')
    def _onchange_finance_contact_email(self):
        for submission in self:
            if submission.finance_contact_mail:
                if not re.match(r'[\w\.-]+@[\w\.-]+\.\w+', submission.finance_contact_mail):
                    raise UserError('Invalid finance email address')
    
    website = fields.Char()
    invoice_name = fields.Char()
    vat = fields.Char(string='VAT Number', copy=False)
    eori = fields.Char(string='EORI Number', copy=False)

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
        ]
    )

    credit_before_after = fields.Selection(
        [
            ('before', 'Before'),
            ('after', 'After'),
        ]
    )

    credit_days_limited = fields.Integer()

    credit_limit_currency_id = fields.Many2one('res.currency', domain="[('name', 'in', ['CNY','USD','EUR'])]", required=True, default=lambda self: self.env.ref('base.CNY'))
    credit_limit_amount = fields.Monetary(currency_field='credit_limit_currency_id')

    salesperson_partner_id = fields.Many2one('res.partner', string='Salesperson Partner', tracking=True)

    is_sea = fields.Boolean(string='Sea', tracking=True)
    is_air = fields.Boolean(string='Air', tracking=True)

    contact_name = fields.Char()
    contact_title_id = fields.Many2one('res.partner.title')
    contact_phone = fields.Char()
    contact_fax = fields.Char()
    contact_mobile = fields.Char()
    contact_mail = fields.Char()
    contact_bl_address = fields.Char(string="Contact Bill Address")

    finance_contact_name = fields.Char()
    finance_contact_phone = fields.Char()
    finance_contact_mail = fields.Char()

    shipping_contact_name = fields.Char()
    shipping_address = fields.Char()
    shipping_city = fields.Char()
    shipping_state_id = fields.Many2one('res.country.state')
    shipping_country_id = fields.Many2one('res.country')
    shipping_zip = fields.Char()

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
        ]
    )

    is_business = fields.Boolean(string='Is Business', default=True)
    from_system = fields.Char(readonly=True, default="ODOO")
    sedis_code = fields.Char(readonly=True)


    manager_approve_date = fields.Date(readonly=True)
    finance_approve_date = fields.Date(readonly=True)
    approve_date = fields.Date(readonly=True)
    manager_approve_user_id = fields.Many2one('res.users', readonly=True)
    finance_approve_user_id = fields.Many2one('res.users', readonly=True)
    approve_user_id = fields.Many2one('res.users', readonly=True)
    
    def action_reset_to_draft(self):
        for submission in self:
            if submission.status == 'approved':
                raise UserError('Cannot reset to draft if already approved')
            submission.status = 'draft'

    def action_submit_to_manager(self):
        for submission in self:
            if submission.vat:
                vat_partner_ids = self.env['res.partner'].sudo().search([('vat', '=', submission.vat)])
                if vat_partner_ids:
                    raise UserError('Partner with this VAT already exists')
            
            # check if exist in ufida
            submission._check_if_exists_in_ufida()

            # check if short name > 60 characters:
            if submission.name_short and len(submission.name_short) > 59:
                raise UserError('Short name cannot be more than 60 characters')

            submission.status = 'submitted_bm'

            employee_id = self.env['hr.employee'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)
            if employee_id:
                partner_submission_manager_user_id = employee_id.company_id.partner_submission_manager_user_id
                if partner_submission_manager_user_id:
                    self.env['mail.activity'].sudo().create({
                        'res_id': submission.id,
                        'res_model_id': self.env['ir.model'].sudo().search([('model', '=', 'partner.submission')]).id,
                        'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                        'summary': 'Manager Approval',
                        'date_deadline': fields.Date.today(),
                        'user_id': partner_submission_manager_user_id.id,
                    })
                else:
                    raise UserError('No manager is set in employee company settings, please contact HR')

    def action_submit_to_finance(self):
        for submission in self:
            # return error if not part of group partner_submission_manager_approval (use group ref)
            partner_submission_manager_approval_group_id = self.env.ref('dr_asi_freight.partner_submission_manager_approval').id
            if partner_submission_manager_approval_group_id not in self.env.user.groups_id.ids:
                raise UserError('You are not authorized to submit to finance')
            submission.status = 'submitted_finance'
            submission.manager_approve_date = fields.Date.today()
            submission.manager_approve_user_id = self.env.user.id

            employee_id = self.env['hr.employee'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)
            if employee_id:
                partner_submission_finance_user_id = employee_id.company_id.partner_submission_finance_user_id
                if partner_submission_finance_user_id:
                    self.env['mail.activity'].sudo().create({
                        'res_id': submission.id,
                        'res_model_id': self.env['ir.model'].sudo().search([('model', '=', 'partner.submission')]).id,
                        'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                        'summary': 'Finance Approval',
                        'date_deadline': fields.Date.today(),
                        'user_id': partner_submission_finance_user_id.id,
                    })
                else:
                    raise UserError('No manager is set in employee company settings, please contact HR')


    need_finance_approval = fields.Boolean(compute='_compute_need_finance_approval')

    @api.onchange('credit_limit_currency_id', 'credit_limit_amount', 'credit_days_limited')
    def _compute_need_finance_approval(self):
        for submission in self:
            need_finance_approval = False
            if submission.credit_limit_currency_id and submission.credit_limit_amount:
                if submission.credit_limit_currency_id.name == 'CNY' and submission.credit_limit_amount > 70000:
                    need_finance_approval = True
                if submission.credit_limit_currency_id.name == 'USD' and submission.credit_limit_amount > 10000:
                    need_finance_approval = True
                if submission.credit_limit_currency_id.name == 'EUR' and submission.credit_limit_amount > 10000:
                    need_finance_approval = True
            
            if submission.credit_days_limited and submission.credit_days_limited >= 30:
                need_finance_approval = True
            submission.need_finance_approval = need_finance_approval


    def action_approve(self):
        for submission in self:
            # return error if not part of group partner_submission_finance_approval (use group ref)
            partner_submission_finance_approval_group_id = self.env.ref('dr_asi_freight.partner_submission_finance_approval').id
            partner_submission_manager_approval_group_id = self.env.ref('dr_asi_freight.partner_submission_manager_approval').id

            if not (partner_submission_finance_approval_group_id in self.env.user.groups_id.ids or self.env.context.get('bypass_submission_permission', False) or (partner_submission_manager_approval_group_id in self.env.user.groups_id.ids and not submission.need_finance_approval)):
                raise UserError('You are not authorized to approve')
            submission.status = 'approved'
            submission.approve_date = fields.Date.today()
            submission.approve_user_id = self.env.user.id
            submission.partner_id = self.env['res.partner'].sudo().create(
                {
                    'name': submission.name,
                    'is_company': True,
                    'ufida_code': submission.ufida_code,
                    'ufida_category_code': submission.ufida_category_code,
                    'memo': submission.memo,
                    'street': submission.address,
                    'city': submission.city,
                    'state_id': submission.state_id.id,
                    'country_id': submission.country_id.id,
                    'partner_currency_id': submission.currency_id.id,
                    'zip': submission.zip,
                    'vat': submission.vat,
                    'eori': submission.eori,
                    'phone': submission.phone,
                    'mobile': submission.mobile,
                    'email': submission.email,
                    'website': submission.website,
                    'company_localized_name': submission.invoice_name,
                    'comment': submission.remarks,
                    'is_consignee': submission.is_consignee,
                    'is_shipper': submission.is_shipper,
                    'is_notify': submission.is_notify,
                    'is_agent': submission.is_agent,
                    'is_carrier': submission.is_carrier,
                    'is_customs_broker': submission.is_customs_broker,
                    'is_booking_agent': submission.is_booking_agent,
                    'is_destination_agent': submission.is_destination_agent,
                    'is_consignor': submission.is_consignor,
                    'is_local': submission.is_local,
                    'is_insurer': submission.is_insurer,
                    'is_stock': submission.is_stock,
                    'is_others': submission.is_others,
                    'is_sea': submission.is_sea,
                    'is_air': submission.is_air,
                    'is_sedis_api': submission.is_sedis_api,
                    'is_salesperson': submission.is_salesperson,
                    'is_business': submission.is_business,
                    'vat_rate': submission.vat_rate,
                    'credit_date_type': submission.credit_date_type,
                    'credit_before_after': submission.credit_before_after,
                    'credit_days_limited': submission.credit_days_limited,
                    'credit_limit_currency_id': submission.credit_limit_currency_id.id,
                    'credit_limit_amount': submission.credit_limit_amount,
                    'salesperson_partner_id': submission.salesperson_partner_id.id,
                }
            )

            #create contact and finance partner under the new partner
            if submission.contact_name:
                self.env['res.partner'].sudo().create(
                    {
                        'name': submission.contact_name,
                        'title': submission.contact_title_id.id,
                        'phone': submission.contact_phone,
                        'mobile': submission.contact_mobile,
                        'email': submission.contact_mail,
                        'parent_id': submission.partner_id.id,
                        'type': 'contact'
                    }
                )
            
            if submission.finance_contact_name:
                self.env['res.partner'].sudo().create(
                    {
                        'name': submission.finance_contact_name,
                        'phone': submission.finance_contact_phone,
                        'email': submission.finance_contact_mail,
                        'parent_id': submission.partner_id.id,
                        'type': 'invoice',
                    }
                )

            if submission.shipping_contact_name or submission.shipping_address:
                self.env['res.partner'].sudo().create(
                    {
                        'name': submission.shipping_contact_name,
                        'street': submission.shipping_address,
                        'city': submission.shipping_city,
                        'state_id': submission.shipping_state_id.id,
                        'country_id': submission.shipping_country_id.id,
                        'zip': submission.shipping_zip,
                        'parent_id': submission.partner_id.id,
                        'type': 'delivery',
                    }
                )

            submission.submit_to_ufida()

            submission.partner_id.sudo().update({
                'ufida_code': submission.ufida_code
            })



    def _get_ufida_db_connection(self):
        # create the contact in Ufida
        ufida_db_ip = '10.0.8.38'
        ufida_db_port = '1433'
        ufida_db_user = 'odoo'
        ufida_db_password = 'Abcd1234'
        #ufida_db_name = 'UFDATA_004_2021'
        #ufida_db_name = 'UFDATA_999_2024'
        # get from system param
        ufida_db_name = self.env['ir.config_parameter'].sudo().get_param('ufida.ufida_db_name')
        if not ufida_db_name:
            raise UserError('Set ufida db name')

        db_connection = pyodbc.connect(
            'DRIVER={ODBC Driver 18 for SQL Server};SERVER=' + ufida_db_ip + ',' + ufida_db_port + ';DATABASE=' + ufida_db_name + ';UID=' + ufida_db_user + ';PWD=' + ufida_db_password + ';TrustServerCertificate=yes'
        )

        return db_connection


    def _check_if_exists_in_ufida(self):
        for submission in self:
            cursor = submission._get_ufida_db_connection().cursor()

            if submission.invoice_name:
                cursor.execute(
                    '''
                    select cCusCode, cCusName, cCusAbbName, cCusLPerson from Customer where cCusCode = ? or cCusName = ? or cCusAbbName = ? or cCusLPerson = ?
                    ''',
                    (
                        submission.ufida_code or '',
                        submission.name or '',
                        submission.name_short or '',
                        submission.invoice_name or '',
                    )
                )
            else:
                cursor.execute(
                    '''
                    select cCusCode, cCusName, cCusAbbName, cCusLPerson from Customer where cCusCode = ? or cCusName = ? or cCusAbbName = ?
                    ''',
                    (
                        submission.ufida_code or '',
                        submission.name or '',
                        submission.name_short or '',
                    )
                )

            existing_row = cursor.fetchone()
            if existing_row:
                cursor.close()
                # raise error with the record info
                raise UserError('The following record already exists in UFIDA: ' + str(existing_row))


    def submit_to_ufida(self):
        for submission in self:
            
            submission._check_if_exists_in_ufida()
            db_connection = submission._get_ufida_db_connection()
            cursor = db_connection.cursor()

            last_ufida_code = self.env['ir.config_parameter'].sudo().get_param('ufida.last_ufida_code')
            if not last_ufida_code:
                raise UserError('Set last ufida code')
            last_ufida_code = int(last_ufida_code) + 1
            self.env['ir.config_parameter'].sudo().set_param('ufida.last_ufida_code', last_ufida_code)

            cursor.execute(
                '''
                insert into Customer (
                    cCusCode,
                    cCusName,
                    cCusAbbName,
                    cCCCode,
                    cMemo,
                    cCusLPerson,
                    dCusDevDate,
                    ccusexch_name,
                    ccusmngtypecode
                ) values (
                    ?,
                    ?,
                    ?,
                    '0201',
                    ?,
                    ?,
                    ?,
                    case when ?='CNY' then '人民币' when ?='EUR' then 'EURO' else ? end,
                    '999'
                )
                ''',
                (
                    last_ufida_code,
                    submission.name,
                    submission.name_short,
                    submission.create_uid.name,
                    submission.invoice_name or '',
                    submission.create_date,
                    submission.credit_limit_currency_id.name or '',
                    submission.credit_limit_currency_id.name or '',
                    submission.credit_limit_currency_id.name or '',
                )
            )

            db_connection.commit()
            submission.ufida_code = last_ufida_code
            submission.submitted_to_ufida = True
            cursor.close()