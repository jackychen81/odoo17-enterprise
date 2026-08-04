# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class GroupOffsetWizardLine(models.TransientModel):
    _name = "group.offset.wizard.line"
    _description = "Group Offset Line"

    group_offset_id = fields.Many2one('group.offset.wizard', string='Group Offset', required=True)
    currency_id = fields.Many2one('res.currency', related='group_offset_id.currency_id', string='Trans Currency', readonly=True)
    move_currency_id = fields.Many2one('res.currency', related='move_id.currency_id', string='INV Cur', readonly=True)
    move_company_currency_id = fields.Many2one('res.currency', related='move_id.company_id.currency_id', string='Company Currency', readonly=True)
    move_id = fields.Many2one('account.move', string='Move', required=True)
    move_partner_id = fields.Many2one('res.partner', related='move_id.partner_id', string='INV Partner', readonly=True)


    amount_left_to_offset = fields.Monetary(related='move_id.amount_residual', string='INV Amt Left Cur', readonly=True, currency_field='move_currency_id')
    amount_to_offset = fields.Monetary(required=True, string="INV To offset Cur", currency_field='move_currency_id')

    invoice_payment_date_rate = fields.Float(compute='_compute_line_data', string='INV Payment Date Rate', store=False, digits=(12, 6))
    invoice_payment_date_amount = fields.Monetary(compute='_compute_line_data', string='INV Payment Date Amt', store=False, currency_field='currency_id')

    invoice_history_rate = fields.Float(compute='_compute_line_data', string='INV History Rate', store=False, digits=(12, 6))
    offset_company_history_rate = fields.Float(compute='_compute_line_data', string='Offset Company History Rate', store=False, digits=(12, 6))
    amount_to_offset_in_company_currency = fields.Monetary(compute='_compute_line_data', string='Amount to Offset in Primary Company Currency', store=False, currency_field='move_company_currency_id')
    group_offset_company_id = fields.Many2one('res.company', related='group_offset_id.offset_company_id', string='Group Offset Company', store=True)
    group_offset_company_currency_id = fields.Many2one('res.currency', related='group_offset_id.offset_company_id.currency_id', string='Primary Company Cur', readonly=True)
    amount_to_offset_in_group_offset_company_currency = fields.Monetary(compute='_compute_line_data', string='Offset in Primary Company Cur', currency_field='group_offset_company_currency_id')
    transfer_amount = fields.Monetary(string='Trans Amt', compute='_compute_line_data', store=False, currency_field='currency_id')
    transfer_rate = fields.Float(string='Trans Rate', compute='_compute_line_data', store=False, digits=(12, 6))

    @api.depends('amount_to_offset', 'group_offset_company_id', 'group_offset_id.currency_id', 'group_offset_id.payment_date')
    def _compute_line_data(self):
        for line in self:

            # Invoice Rate
            invoice_rate = self.env['res.currency.rate'].search([
                ('currency_id', '=', line.move_currency_id.id),
                ('company_id', '=', line.move_id.company_id.id),
                ('name', '<=', line.move_id.date),
            ], order='name desc', limit=1)

            line.invoice_history_rate = invoice_rate.rate if invoice_rate else 1

            invoice_payment_rate = self.env['res.currency.rate'].search([
                ('currency_id', '=', line.move_currency_id.id),
                ('company_id', '=', line.move_id.company_id.id),
                ('name', '<=', line.group_offset_id.payment_date),
            ], order='name desc', limit=1)

            line.invoice_payment_date_rate = invoice_payment_rate.rate if invoice_payment_rate else 1
            line.invoice_payment_date_amount = line.amount_to_offset / (invoice_payment_rate.rate / line.invoice_history_rate if invoice_payment_rate else 1)

            # Transfer Rate
            transfer_rate_local = self.env['res.currency.rate'].search([
                ('currency_id', '=', line.move_id.currency_id.id),
                ('company_id', '=', line.group_offset_company_id.id),
                ('name', '<=', line.move_id.date or line.move_id.date),
            ], order='name desc', limit=1)

            transfer_rate_currency = self.env['res.currency.rate'].search([
                ('currency_id', '=', line.currency_id.id),
                ('company_id', '=', line.group_offset_company_id.id),
                ('name', '<=', line.move_id.date or line.move_id.date),
            ], order='name desc', limit=1)

            transfer_rate = ((transfer_rate_local.rate or 1) / (transfer_rate_currency.rate or 1)) or 1

            line.transfer_rate = transfer_rate
            line.transfer_amount = line.amount_to_offset / transfer_rate

            # Offset Company Rate

            primary_rate = self.env['res.currency.rate'].search([
                ('currency_id', '=', line.move_currency_id.id),
                ('company_id', '=', line.group_offset_company_id.id),
                ('name', '<=', line.group_offset_id.payment_date),
            ], order='name desc', limit=1)

            line.offset_company_history_rate  = primary_rate.rate if primary_rate else 1

            line.amount_to_offset_in_group_offset_company_currency = line.amount_to_offset / (primary_rate.rate if primary_rate else 1)
            
            # unused now
            line.amount_to_offset_in_company_currency = 1
            

    @api.onchange('move_id')
    def _onchange_move_id(self):
        for line in self:
            #convert move id amount to group_offset_currency_id
            line.amount_to_offset = line.currency_id._convert(line.move_id.amount_total, line.move_id.currency_id, line.move_id.company_id, line.move_id.date or fields.Date.today())


class GroupOffsetWizard(models.TransientModel):
    _name = "group.offset.wizard"
    _description = "Group Offset"

    name = fields.Char()
    direction = fields.Selection(selection=[
        ('inbound', 'Receive'),
        ('outbound', 'Payment')
    ], string='Status', default='inbound', required=True)
    partner_id = fields.Many2one('res.partner', string='Partner', required=True)
    partner_ids = fields.Many2many('res.partner', string='Partners')


    @api.onchange('partner_ids')
    def _onchange_partner_ids(self):
        for group_offset in self:
            if group_offset.partner_id not in group_offset.partner_ids:
                group_offset.partner_id = None
            if len(group_offset.partner_ids) > 0 and not group_offset.partner_id:
                group_offset.partner_id = group_offset.partner_ids[0]

    @api.onchange('move_ids')
    def _onchange_move_ids(self):
        for group_offset in self:
            for move in group_offset.move_ids:
                if move.partner_id not in group_offset.partner_ids:
                    group_offset.partner_ids += move.partner_id

    offset_company_id = fields.Many2one('res.company', string='Primary Company', required=True)
    offset_company_currency_id = fields.Many2one('res.currency', related='offset_company_id.currency_id', string='Primary Company Cur', readonly=True)
    amount = fields.Monetary(required=True)
    amount_primary_currency = fields.Monetary(required=True, currency_field='offset_company_currency_id', string='Amount Primary Cur', compute='_compute_bank_charge_amount')
    amount_primary_rate = fields.Float(string='Amount Primary Rate', compute='_compute_bank_charge_amount', store=False, digits=(12, 6))
    bank_charge_amount_payment_currency = fields.Monetary(compute='_compute_bank_charge_amount', string='Bank Charge Payment Cur', store=False, currency_field='currency_id')
    bank_charge_amount_primary_currency = fields.Monetary(compute='_compute_bank_charge_amount', string='Bank Charge Primary Cur', store=False, currency_field='offset_company_currency_id')
    exchange_profit_loss = fields.Monetary(string='Exchange P/L', compute='_compute_bank_charge_amount', store=False, currency_field='offset_company_currency_id')
    rounding_offset = fields.Float(string='Rounding Offset', digits=(12, 6), default=0.0)

    @api.depends('amount', 'offset_company_id', 'payment_date', 'offset_company_currency_id', 'offset_company_id', 'offset_line_ids', 'currency_id', 'direction')
    def _compute_bank_charge_amount(self):
        for group_offset in self:
            if group_offset.offset_company_id and group_offset.currency_id:
                group_offset.amount_primary_rate = group_offset.currency_id._convert(1, group_offset.offset_company_currency_id, group_offset.offset_company_id, group_offset.payment_date, round=False)
                group_offset.amount_primary_currency = group_offset.amount * group_offset.amount_primary_rate
                group_offset.bank_charge_amount_payment_currency = sum([line.transfer_amount for line in group_offset.offset_line_ids]) - group_offset.amount
                group_offset.bank_charge_amount_primary_currency = group_offset.bank_charge_amount_payment_currency * group_offset.amount_primary_rate
                group_offset.exchange_profit_loss = group_offset.amount_primary_currency + group_offset.bank_charge_amount_primary_currency - sum([line.amount_to_offset_in_group_offset_company_currency for line in group_offset.offset_line_ids])

                if group_offset.direction == 'inbound' and group_offset.bank_charge_amount_primary_currency < 0:
                    group_offset.exchange_profit_loss = group_offset.exchange_profit_loss - group_offset.bank_charge_amount_primary_currency
                    group_offset.bank_charge_amount_primary_currency = 0

                if group_offset.direction == 'outbound' and group_offset.bank_charge_amount_primary_currency:
                    group_offset.exchange_profit_loss = - group_offset.exchange_profit_loss + group_offset.bank_charge_amount_primary_currency
                    group_offset.bank_charge_amount_primary_currency = 0

            else:
                group_offset.amount_primary_rate = 0
                group_offset.amount_primary_currency = 0
                group_offset.bank_charge_amount_payment_currency = 0
                group_offset.bank_charge_amount_primary_currency = 0
                group_offset.exchange_profit_loss = 0

    currency_id = fields.Many2one('res.currency', required=True)
    move_ids = fields.Many2many('account.move', string='Moves', required=True)
    offset_line_ids = fields.One2many('group.offset.wizard.line', 'group_offset_id', string='Offset Lines')
    payment_date = fields.Date(required=True, default=fields.Date.today())
    journal_id = fields.Many2one('account.journal', string='Journal', required=True)

    @api.onchange('offset_company_id')
    def _onchange_offset_company_id(self):
        for wizard in self:
            wizard.currency_id = wizard.offset_company_id.currency_id
            wizard.journal_id = wizard.offset_company_id.intercompany_journal_id

    def generate_lines(self):
        for wizard in self:
            for move_id in wizard.move_ids:

                amount_to_offset = 0
                if wizard.direction == 'outbound':
                    if move_id.move_type in ['in_invoice', 'out_refund']:
                        amount_to_offset = move_id.amount_residual
                    if move_id.move_type in ['out_invoice', 'in_refund']:
                        amount_to_offset = - move_id.amount_residual

                if wizard.direction == 'inbound':
                    if move_id.move_type in ['in_invoice', 'out_refund']:
                        amount_to_offset = - move_id.amount_residual
                    if move_id.move_type in ['out_invoice', 'in_refund']:
                        amount_to_offset = move_id.amount_residual

                wizard.offset_line_ids.create({
                    'group_offset_id': wizard.id,
                    'move_id': move_id.id,
                    'amount_to_offset': amount_to_offset,
                })

            # prevent close window
            return {
            'view_mode': 'form',
            'res_model': wizard._name,
            'res_id': wizard.id,
            'type': 'ir.actions.act_window',
            }

    def action_group_offset(self):
        for wizard in self:
            
            move_ids = wizard.move_ids
            # loop through every move, and make a directionary for everycompany and track of how much is owned per
            company_dict = {}

            for offset_line_id in wizard.offset_line_ids:
                move = offset_line_id.move_id
                company = move.company_id
                currency = move.currency_id

                if company not in company_dict:
                    company_dict[company] = {}

                if currency not in company_dict[company]:
                    company_dict[company][currency] = {
                        'move_ids': [],
                        'amount': 0,
                        'amount_local': 0,
                    }

                # Append move to the list of moves under the specific company and currency
                company_dict[company][currency]['move_ids'].append(move)

                # Update the total amount per currency for each company
                company_dict[company][currency]['amount'] += offset_line_id.amount_to_offset
                company_dict[company][currency]['amount_local'] += offset_line_id.amount_to_offset_in_group_offset_company_currency
                    

            #create new account.move to receive money on offset_company_id

            move_id = self.env['account.move'].create({
                'name': wizard.name,
                'date': wizard.payment_date,
                'journal_id': wizard.journal_id.id,
                'company_id': wizard.offset_company_id.id,
                'ref': wizard.name,
                'move_type': 'entry',
            })
            
            outstanding_receipt_account_id = wizard.offset_company_id.account_journal_payment_debit_account_id
            outstanding_payment_account_id = wizard.offset_company_id.account_journal_payment_credit_account_id
            intercompany_account_id = wizard.offset_company_id.intercompany_account_id
            bank_charge_account_id = wizard.offset_company_id.bank_charge_account_id


            if wizard.direction == 'inbound':
                debit = 0
                credit = 0
                if wizard.amount > 0:
                    debit = wizard.amount_primary_currency
                if wizard.amount < 0:
                    credit = - wizard.amount_primary_currency
                payment_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                    'name': wizard.name,
                    'move_id': move_id.id,
                    'account_id': outstanding_receipt_account_id.id,
                    'partner_id': wizard.partner_id.id,
                    'amount_currency': wizard.amount,
                    'currency_id': wizard.currency_id.id,
                    'debit': debit,
                    'credit': credit
                })
            if wizard.direction == 'outbound':
                debit = 0
                credit = 0
                if wizard.amount > 0:
                    credit = wizard.amount_primary_currency
                if wizard.amount < 0:
                    debit = - wizard.amount_primary_currency
                payment_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                    'name': wizard.name,
                    'move_id': move_id.id,
                    'account_id': outstanding_payment_account_id.id,
                    'partner_id': wizard.partner_id.id,
                    'amount_currency': - wizard.amount,
                    'currency_id': wizard.currency_id.id,
                    'debit': debit,
                    'credit': credit
                })
            
            # company_bank_charge_amount = ((1/(len(company_dict))) * wizard.bank_charge_amount_primary_currency)
            # company_exchange_profit_loss_amount = ((1/(len(company_dict))) * wizard.exchange_profit_loss)
            company_bank_charge_amount = wizard.bank_charge_amount_primary_currency

            company_exchange_profit_loss_amount = wizard.exchange_profit_loss

            total_bank_charge_amount = 0
            company_bank_charge_line_ids = self.env['account.move.line']
            company_exchange_profit_loss_line_ids = self.env['account.move.line']


            for company, currencies in company_dict.items():
                for currency, data in currencies.items():
                    direction_sign = 1 if wizard.direction == 'inbound' else -1

                    amount_currency = -data['amount'] * direction_sign
                    amount_local = -data['amount_local'] * direction_sign
                    debit = 0
                    credit = 0
                    if amount_local > 0:
                        debit = amount_local
                    if amount_local < 0:
                        credit = - amount_local

                    intercompany_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                        'name': wizard.name,
                        'move_id': move_id.id,
                        'account_id': intercompany_account_id.id,
                        'partner_id': company.partner_id.id,
                        'amount_currency': amount_currency,
                        'currency_id': currency.id,
                        'debit': debit,
                        'credit': credit
                    })


            if company_bank_charge_amount > 0:
                bank_charge_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                    'name': wizard.name,
                    'move_id': move_id.id,
                    'account_id': bank_charge_account_id.id,
                    'partner_id': None,
                    'amount_currency': company_bank_charge_amount,
                    'cost_center': 'HQ',
                    'currency_id': wizard.offset_company_currency_id.id
                })
                company_bank_charge_line_ids = company_bank_charge_line_ids + bank_charge_line_id


            if company_exchange_profit_loss_amount < 0:
                if wizard.direction == 'outbound':
                    expense_currency_exchange_account_id = wizard.offset_company_id.expense_currency_exchange_account_id
                    company_exchange_profit_loss_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                        'name': wizard.name,
                        'move_id': move_id.id,
                        'account_id': expense_currency_exchange_account_id.id,
                        'partner_id': None,
                        'amount_currency': - company_exchange_profit_loss_amount + wizard.rounding_offset,
                        'cost_center': 'HQ',
                        'currency_id': wizard.offset_company_currency_id.id
                    })
                    company_exchange_profit_loss_line_ids = company_exchange_profit_loss_line_ids + company_exchange_profit_loss_line_id

                else:
                    expense_currency_exchange_account_id = wizard.offset_company_id.expense_currency_exchange_account_id
                    company_exchange_profit_loss_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                        'name': wizard.name,
                        'move_id': move_id.id,
                        'account_id': expense_currency_exchange_account_id.id,
                        'partner_id': None,
                        'amount_currency': - company_exchange_profit_loss_amount + wizard.rounding_offset,
                        'cost_center': 'HQ',
                        'currency_id': wizard.offset_company_currency_id.id
                    })
                    company_exchange_profit_loss_line_ids = company_exchange_profit_loss_line_ids + company_exchange_profit_loss_line_id

                
            if company_exchange_profit_loss_amount > 0:
                if wizard.direction == 'outbound':
                    expense_currency_exchange_account_id = wizard.offset_company_id.expense_currency_exchange_account_id
                    company_exchange_profit_loss_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                        'name': wizard.name,
                        'move_id': move_id.id,
                        'account_id': expense_currency_exchange_account_id.id,
                        'partner_id': None,
                        'amount_currency': - company_exchange_profit_loss_amount + wizard.rounding_offset,
                        'currency_id': wizard.offset_company_currency_id.id,
                        'cost_center': 'HQ'
                    })
                    company_exchange_profit_loss_line_ids = company_exchange_profit_loss_line_ids + company_exchange_profit_loss_line_id
                else:
                    income_currency_exchange_account_id = wizard.offset_company_id.income_currency_exchange_account_id
                    company_exchange_profit_loss_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                        'name': wizard.name,
                        'move_id': move_id.id,
                        'account_id': income_currency_exchange_account_id.id,
                        'partner_id': None,
                        'amount_currency': - company_exchange_profit_loss_amount + wizard.rounding_offset,
                        'currency_id': wizard.offset_company_currency_id.id,
                        'cost_center': 'HQ'
                    })
                    company_exchange_profit_loss_line_ids = company_exchange_profit_loss_line_ids + company_exchange_profit_loss_line_id

        
            # if sum(company_bank_charge_line_ids.mapped('amount_currency')) != wizard.bank_charge_amount_primary_currency and company_bank_charge_amount > 0:
            #     company_bank_charge_line_ids[0].with_context(check_move_validity=False).amount_currency = company_bank_charge_line_ids[0].amount_currency + (wizard.bank_charge_amount_primary_currency - sum(company_bank_charge_line_ids.mapped('amount_currency')))
            
            # exchange_sign = 1
            # if wizard.direction == 'inbound':
            #     if company_exchange_profit_loss_amount > 0:
            #         exchange_sign = -1
            #         sum_company_exchange_profit_loss_line_ids = - sum(company_exchange_profit_loss_line_ids.mapped('amount_currency'))
            #     else:
            #         sum_company_exchange_profit_loss_line_ids = sum(company_exchange_profit_loss_line_ids.mapped('amount_currency'))

            # if wizard.direction == 'outbound':
            #     if company_exchange_profit_loss_amount > 0:
            #         sum_company_exchange_profit_loss_line_ids = - sum(company_exchange_profit_loss_line_ids.mapped('amount_currency'))
            #     else:
            #         sum_company_exchange_profit_loss_line_ids = sum(company_exchange_profit_loss_line_ids.mapped('amount_currency'))
                
            # if company_exchange_profit_loss_line_ids:
            #     current_amount = company_exchange_profit_loss_line_ids[0].amount_currency

            #     has_error_1 = False
            #     has_error_2 = False
            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = sum_company_exchange_profit_loss_line_ids + current_amount + wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = sum_company_exchange_profit_loss_line_ids + current_amount - wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = sum_company_exchange_profit_loss_line_ids - current_amount + wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass
                
            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = sum_company_exchange_profit_loss_line_ids - current_amount - wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = - sum_company_exchange_profit_loss_line_ids + current_amount + wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = - sum_company_exchange_profit_loss_line_ids + current_amount - wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = - sum_company_exchange_profit_loss_line_ids - current_amount + wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         try:
            #             company_exchange_profit_loss_line_ids[0].with_context(check_move_validity=False).amount_currency = - sum_company_exchange_profit_loss_line_ids - current_amount - wizard.exchange_profit_loss
            #             move_id.action_post()
            #         except:
            #             pass

            #     if move_id.state != 'posted':
            #         raise UserError('Cannot offset the exchange profit/loss')

            # else:

            _logger.info('GROUP OFFSET POSTING '+ str(move_id.id))
            for move_line in move_id.line_ids:
                # add label, credit, debit, amount_currency, currency_id, partner_id to log
                _logger.info('GROUP OFFSET POSTING ACCOUNT: '+ str(move_line.account_id.name) + ' / CREDIT: ' + str(move_line.credit) + ' / DEBIT: ' + str(move_line.debit) + ' / AMOUNT CURRENCY: ' + str(move_line.amount_currency) + ' / CURRENCY: ' + str(move_line.currency_id.name) + ' / PARTNER ID: ' + str(move_line.partner_id.name))
            # self.env.cr.commit()
            # _logger.info('FORCED POSTED '+ str(move_id.id))
            move_id.action_post()

                
            move_ids = move_ids + move_id

            #self.env.cr.commit()
            #move_id.action_post()
            #break
            
            if wizard.direction == 'inbound':
                for line in wizard.offset_line_ids:
                    if line.amount_to_offset:
                        # register payment for those account moves
                        line_move_id = line.move_id
                        # if not posted post it
                        if line_move_id.state == 'draft':
                            line_move_id.action_post()
                        if line_move_id.state == 'cancel':
                            raise UserError('Cannot offset cancelled invoice: ' + line_move_id.name)
                        journal_id = line_move_id.company_id.intercompany_journal_id
                        payment_move_id = self.env['account.move'].create({
                            'date': wizard.payment_date,
                            'journal_id': journal_id.id,
                            'company_id': line_move_id.company_id.id,
                            'ref': move_id.name,
                            'move_type': 'entry',
                        })

                        move_ids = move_ids + payment_move_id

                        intercompany_amount = line.amount_to_offset

                        if line_move_id.move_type in ['out_invoice', 'out_refund']:
                            payment_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.with_company(line_move_id.company_id).partner_id.property_account_receivable_id.id,
                                'partner_id': line_move_id.partner_id.id,
                                'amount_currency': - line.amount_to_offset,
                                'currency_id': line_move_id.currency_id.id,
                            })

                            intercompany_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.company_id.intercompany_account_id.id,
                                'partner_id': wizard.offset_company_id.partner_id.id,
                                'amount_currency': intercompany_amount,
                                'currency_id': line_move_id.currency_id.id,
                            })

                            payment_move_id.action_post()

                            line_ids_to_reconcile = payment_move_id.line_ids.filtered(lambda l: l.account_id == line_move_id.with_company(line_move_id.company_id).partner_id.property_account_receivable_id)
                            if len(line_ids_to_reconcile) != 1:
                                raise UserError('Cannot reconcile payment move: ' + payment_move_id.name)
                            else:
                                for line_id in line_ids_to_reconcile:
                                    line_move_id.js_assign_outstanding_line(line_id.id)

                        else:
                            payment_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.with_company(line_move_id.company_id).partner_id.property_account_payable_id.id,
                                'partner_id': line_move_id.partner_id.id,
                                'amount_currency': - line.amount_to_offset,
                                'currency_id': line_move_id.currency_id.id,
                            })

                            intercompany_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.company_id.intercompany_account_id.id,
                                'partner_id': wizard.offset_company_id.partner_id.id,
                                'amount_currency': intercompany_amount,
                                'currency_id': line_move_id.currency_id.id,
                            })

                            payment_move_id.action_post()

                            line_ids_to_reconcile = payment_move_id.line_ids.filtered(lambda l: l.account_id == line_move_id.with_company(line_move_id.company_id).partner_id.property_account_payable_id)
                            if len(line_ids_to_reconcile) != 1:
                                raise UserError('Cannot reconcile payment move: ' + payment_move_id.name)
                            else:
                                for line_id in line_ids_to_reconcile:
                                    line_move_id.js_assign_outstanding_line(line_id.id)

            if wizard.direction == 'outbound':
                for line in wizard.offset_line_ids:
                    if line.amount_to_offset:
                        # register payment for those account moves
                        line_move_id = line.move_id
                        # if not posted post it
                        if line_move_id.state == 'draft':
                            line_move_id.action_post()
                        if line_move_id.state == 'cancel':
                            raise UserError('Cannot offset cancelled invoice: ' + line_move_id.name)
                        journal_id = line_move_id.company_id.intercompany_journal_id
                        payment_move_id = self.env['account.move'].create({
                            'date': wizard.payment_date,
                            'journal_id': journal_id.id,
                            'company_id': line_move_id.company_id.id,
                            'ref': move_id.name,
                            'move_type': 'entry',
                        })

                        move_ids = move_ids + payment_move_id

                        intercompany_amount = line.amount_to_offset

                        if line_move_id.move_type in ['in_invoice', 'in_refund']:

                            payment_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.with_company(line_move_id.company_id).partner_id.property_account_payable_id.id,
                                'partner_id': line_move_id.partner_id.id,
                                'amount_currency': line.amount_to_offset,
                                'currency_id': line_move_id.currency_id.id,
                            })


                            intercompany_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.company_id.intercompany_account_id.id,
                                'partner_id': wizard.offset_company_id.partner_id.id,
                                'amount_currency': - intercompany_amount,
                                'currency_id': line_move_id.currency_id.id,
                            })

                            payment_move_id.action_post()

                            line_ids_to_reconcile = payment_move_id.line_ids.filtered(lambda l: l.account_id == line_move_id.with_company(line_move_id.company_id).partner_id.property_account_payable_id)
                            if len(line_ids_to_reconcile) != 1:
                                raise UserError('Cannot reconcile payment move: ' + payment_move_id.name)
                            else:
                                for line_id in line_ids_to_reconcile:
                                    line_move_id.js_assign_outstanding_line(line_id.id)

                        else:
                            payment_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.with_company(line_move_id.company_id).partner_id.property_account_receivable_id.id,
                                'partner_id': line_move_id.partner_id.id,
                                'amount_currency': line.amount_to_offset,
                                'currency_id': line_move_id.currency_id.id,
                            })


                            intercompany_line_id = self.env['account.move.line'].with_context(check_move_validity=False).create({
                                'name': line_move_id.name + (line_move_id.freight_operation_id and ((" - " + line_move_id.freight_operation_id.name) or '')),
                                'move_id': payment_move_id.id,
                                'account_id': line_move_id.company_id.intercompany_account_id.id,
                                'partner_id': wizard.offset_company_id.partner_id.id,
                                'amount_currency': - intercompany_amount,
                                'currency_id': line_move_id.currency_id.id,
                            })

                            payment_move_id.action_post()

                            line_ids_to_reconcile = payment_move_id.line_ids.filtered(lambda l: l.account_id == line_move_id.with_company(line_move_id.company_id).partner_id.property_account_receivable_id)
                            if len(line_ids_to_reconcile) != 1:
                                raise UserError('Cannot reconcile payment move: ' + payment_move_id.name)
                            else:
                                for line_id in line_ids_to_reconcile:
                                    line_move_id.js_assign_outstanding_line(line_id.id)
                        

            self.env.cr.execute(
                "DELETE FROM group_offset_wizard_line WHERE group_offset_id = %s",
                (wizard.id,),
            )
            self.env.cr.execute(
                "DELETE FROM group_offset_wizard WHERE id = %s",
                (wizard.id,),
            )

            # return to invoices list action
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'view_mode': 'tree,form',
                'view_type': 'form',
                'domain': [('id', 'in', move_ids.ids)],
                'target': 'current',
            }
