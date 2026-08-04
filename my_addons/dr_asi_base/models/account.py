# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    partner_ufida_code = fields.Char(string='Partner Ufida Code', related='partner_id.ufida_code', store=True, readonly=True, copy=False)
    voucher_number = fields.Char()
    currency_name = fields.Char(related='currency_id.name', string='Currency Name', store=True, readonly=True, copy=False)

    usd_currency_id = fields.Many2one('res.currency', default=lambda self: self.env.ref('base.USD'), string='USD Currency', readonly=True)
    amount_usd = fields.Monetary(string='Amount USD', currency_field='usd_currency_id', compute='_compute_amount_usd', store=False, digits=(16, 5))
    cost_center = fields.Selection([
        ('SHANGHAI BRANCH', 'SHANGHAI BRANCH'),
        ('NINGBO BRANCH', 'NINGBO BRANCH'),
        ('QINGDAO BRANCH', 'QINGDAO BRANCH'),
        ('XIAMEN BRANCH', 'XIAMEN BRANCH'),
        ('SHENZHEN BRANCH', 'SHENZHEN BRANCH'),
        ('HONGKONG BRANCH', 'HONGKONG BRANCH'),
        ('MOVERS', 'MOVERS'),
        ('SEA MGMT', 'SEA MGMT'),
        ('CAMBODIA BRANCH', 'CAMBODIA BRANCH'),
        ('VIETNAM BRANCH', 'VIETNAM BRANCH'),
        ('HQ', 'HQ'),
    ], string='Cost Center', store=True, readonly=False, copy=False)

    def _compute_amount_usd(self):
        for line in self:
            line.amount_usd = line.company_id.currency_id._convert(line.balance, line.usd_currency_id, line.company_id, line.date or fields.Date.today())

class AccountMove(models.Model):
    _inherit = 'account.move'

    usd_currency_id = fields.Many2one('res.currency', default=lambda self: self.env.ref('base.USD'), string='USD Currency', readonly=True)
    amount_total_in_usd_signed = fields.Monetary(string='Total in USD', currency_field='usd_currency_id', compute='_compute_amount_total_in_usd_signed', store=True, digits=(16, 5))
    amount_residual_in_currency_signed = fields.Monetary(string='Residual in Currency', currency_field='currency_id', compute='_compute_amount_total_in_usd_signed', store=True, digits=(16, 5))
    first_payment_date = fields.Date(string='First Payment Date', copy=False)
    
    def compute_first_payment_date(self):
        for move in self:
            if move.state == 'posted' and move.is_invoice(include_receipts=True):
                reconciled_partials = move.sudo()._get_all_reconciled_invoice_partials()
                first_payment_date = False
                for reconciled_partial in reconciled_partials:
                    counterpart_line = reconciled_partial['aml']
                    if not first_payment_date:
                        first_payment_date = counterpart_line.date
                    else:
                        if counterpart_line.date < first_payment_date:
                            first_payment_date = counterpart_line.date
                move.first_payment_date = first_payment_date

    def calculate_amount_total_in_other_currency_signed(self, currency_id):
        for move in self:
            sign = move.direction_sign
            amount_total_in_other_currency = move.currency_id._convert(abs(move.amount_total), currency_id, move.company_id, move.date or fields.Date.today())
            return abs(amount_total_in_other_currency) if move.move_type == 'entry' else -(sign * amount_total_in_other_currency)

    cost_center = fields.Selection([
        ('SHANGHAI BRANCH', 'SHANGHAI BRANCH'),
        ('NINGBO BRANCH', 'NINGBO BRANCH'),
        ('QINGDAO BRANCH', 'QINGDAO BRANCH'),
        ('XIAMEN BRANCH', 'XIAMEN BRANCH'),
        ('SHENZHEN BRANCH', 'SHENZHEN BRANCH'),
        ('HONGKONG BRANCH', 'HONGKONG BRANCH'),
        ('MOVERS', 'MOVERS'),
        ('SEA MGMT', 'SEA MGMT'),
        ('CAMBODIA BRANCH', 'CAMBODIA BRANCH'),
        ('VIETNAM BRANCH', 'VIETNAM BRANCH'),
        ('HQ', 'HQ'),
    ], string='Cost Center')

    @api.onchange('cost_center')
    def _onchange_cost_center(self):
        for move in self:
            for line in move.line_ids:
                line.cost_center = move.cost_center

    partner_ufida_code = fields.Char(string='Partner Ufida Code', related='partner_id.ufida_code', store=True, readonly=True, copy=False)

    def compute_amount_total_in_usd_signed(self):
        for move in self:
            move._compute_amount_total_in_usd_signed()

    @api.depends('amount_total', 'amount_total_signed')
    def _compute_amount_total_in_usd_signed(self):
        for move in self:
            sign = move.direction_sign
            amount_total_in_usd = move.currency_id._convert(move.amount_total_in_currency_signed, self.env.ref('base.USD'), move.company_id, move.date or fields.Date.today())
            amount_residual_in_usd = move.currency_id._convert(move.amount_residual_in_currency_signed, self.env.ref('base.USD'), move.company_id, move.date or fields.Date.today())
            # if move.move_type in ['entry', 'out_invoice', 'in_refund']:
            #     amount_total_in_usd = amount_total_in_usd
            # if move.move_type in ['out_refund', 'in_invoice']:
            #     amount_total_in_usd = - amount_total_in_usd
            #move.amount_total_in_usd_signed = abs(amount_total_in_usd) if move.move_type == 'entry' else -(sign * amount_total_in_usd)
            move.amount_total_in_usd_signed = amount_total_in_usd
            move.amount_residual_in_usd_signed = amount_residual_in_usd

    amount_total_signed_vnd = fields.Monetary(string='Total in VND', compute='_compute_amount_total_signed_vnd', store=False)

    amount_residual_in_currency_signed = fields.Monetary(string='Residual in Currency', currency_field='currency_id', compute='_compute_amount_residual_in_currency_signed', store=False, digits=(16, 5))

    @api.depends('amount_residual', 'amount_residual_signed')
    def _compute_amount_residual_in_currency_signed(self):
        for move in self:
            #use amount residual field, and only adjust the sign to be the same as the amount_total_in_currency_signed, dont use direction sign and no convert
            if move.amount_total_in_currency_signed == 0:
                move.amount_residual_in_currency_signed = 0
            else:
                move.amount_residual_in_currency_signed = move.amount_residual * (move.amount_total_in_currency_signed / abs(move.amount_total_in_currency_signed))

    usd_manual_recompute = fields.Boolean(string='USD Manual Recompute', default=False)

    @api.depends('amount_total_signed')
    def _compute_amount_total_signed_vnd(self):
        for move in self:
            move.amount_total_signed_vnd = move.with_company(move.company_id).currency_id._convert(move.amount_total_in_currency_signed, self.env.ref('base.VND'), move.company_id, move.date or fields.Date.today())

class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    state = fields.Selection(selection=[
        ('draft', 'Draft'),
        ('posted', 'Posted'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', related='move_line_id.move_id.state', store=True, readonly=True, copy=False)

    usd_currency_id = fields.Many2one('res.currency', default=lambda self: self.env.ref('base.USD'), string='USD Currency', readonly=True)
    amount_usd = fields.Monetary(string='Amount USD', currency_field='usd_currency_id', compute='_compute_amount_usd', store=False)

    def _compute_amount_usd(self):
        for line in self:
            line.amount_usd = line.currency_id._convert(line.amount, self.env.ref('base.USD'), line.company_id, line.date or fields.Date.today())


class AccountAccount(models.Model):
    _inherit = 'account.account'


    @api.constrains('account_type')
    def _check_account_is_bank_journal_bank_account(self):
        self.env['account.account'].flush_model(['account_type'])
        self.env['account.journal'].flush_model(['type', 'default_account_id'])
        self._cr.execute('''
            SELECT journal.id
              FROM account_journal journal
              JOIN account_account account ON journal.default_account_id = account.id
             WHERE account.account_type IN ('asset_receivable', 'liability_payable')
               AND account.id IN %s
             LIMIT 1;
        ''', [tuple(self.ids)])

        # if self._cr.fetchone():
        #     raise ValidationError(_("You cannot change the type of an account set as Bank Account on a journal to Receivable or Payable."))

class AccountAsset(models.Model):
    _inherit = 'account.asset'

    cost_center = fields.Selection([
        ('SHANGHAI BRANCH', 'SHANGHAI BRANCH'),
        ('NINGBO BRANCH', 'NINGBO BRANCH'),
        ('QINGDAO BRANCH', 'QINGDAO BRANCH'),
        ('XIAMEN BRANCH', 'XIAMEN BRANCH'),
        ('SHENZHEN BRANCH', 'SHENZHEN BRANCH'),
        ('HONGKONG BRANCH', 'HONGKONG BRANCH'),
        ('MOVERS', 'MOVERS'),
        ('SEA MGMT', 'SEA MGMT'),
        ('CAMBODIA BRANCH', 'CAMBODIA BRANCH'),
        ('VIETNAM BRANCH', 'VIETNAM BRANCH'),
        ('HQ', 'HQ'),
    ], string='Cost Center', store=True, readonly=False, copy=False)



