# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from textwrap import shorten
from odoo.tools import format_date, html2plaintext
import logging
import json


_logger = logging.getLogger(__name__)

class AccountMove(models.Model):
    _inherit = 'account.move'

    def reset_to_draft_bypass_balance(self):
        for move in self:
            if move.state == 'posted' and 'IC' in move.name and sum(move.line_ids.mapped('credit')) != sum(move.line_ids.mapped('debit')):
                difference = sum(move.line_ids.mapped('credit')) - sum(move.line_ids.mapped('debit'))
                if difference > 0:
                    # find first line with account name "Bank Charge" or "Exchange Loss" and add the difference to it
                    for line in move.line_ids:
                        if line.account_id.name in ['Bank Charge', 'Exchange Loss'] and line.credit:
                            line.with_context(bypass_balance=True).credit += difference
                            break
                if difference < 0:
                    # find first line with account name "Bank Charge" or "Exchange Loss" and add the difference to it
                    for line in move.line_ids:
                        if line.account_id.name in ['Bank Charge', 'Exchange Loss'] and line.debit:
                            line.with_context(bypass_balance=True).debit += difference
                            break
                        
    #Create a new field for salesperson_id to replace invoice_user_id in the account.move model.
    salesperson_id = fields.Many2one('res.partner', string='Sales Person', store=True)
    
    draft_invoice_number = fields.Char(readonly=True, compute='_compute_draft_invoice_number', store=True)
    fapiao_url = fields.Char(string='Fapiao URL', readonly=True)
    fapiao = fields.Char(string='Fapiao Number', size=2585, copy=False, tracking=True)
    fapiao_ids = fields.Many2many('account.fapiao', 'account_fapiao_move_rel', 'move_id', 'fapiao_id', string='Fapiao', copy=False)
    posted_date = fields.Date()
    local_accounting_date = fields.Date(string='Local Accounting Date', store=True)
    ufida_cashflow_code = fields.Selection([
        ('01', '01 Cash received from sales of goods and rendering of services'),
        ('02', '02 Refund of taxes paid'),
        ('03', '03 Other cash received from activities relating to operation'),
        ('04', '04 Cash paid for goods and services'),
        ('05', '05 Cash paid to and on behalf of employees'),
        ('06', '06 Taxes paid'),
        ('07', '07 Other cash paid relating to operating activities'),
        ('08', '08 Cash received from withdraw of investment'),
        ('09', '09 Cash received from gain of investment revenue'),
        ('10', '10 Net cash received from disposal of fixed assets, intangible assets and other long term assets'),
        ('11', '11 Net cash received from disposals of subsidiaries'),
        ('12', '12 Other cash received from activities relating to investment'),
        ('13', '13 Cash paid for purchase of fixed assets .intangible assets and other long term assets'),
        ('14', '14 Cash paid for investment'),
        ('15', '15 Net cash payments for acquisitions of subsidiaries and other business units'),
        ('16', '16 Other cash paid for activities relating to financing'),
        ('17', '17 Cash received by absorbing investment'),
        ('18', '18 Cash acquired from borrowing'),
        ('19', '19 Other cash received from activities relating to financing'),
        ('20', '20 Cash paid for debt redemption'),
        ('21', '21 Cash paid for distribution of dividend or profit or payment of interest'),
        ('22', '22 Other cash paid for activities relating to financing'),
        ('23', '23 Effect of foreign exchange rate changes on cash'),
        ('24', '24 Changes of cash and cash equivalents'),
    ], string='UFIDA Cashflow Code', compute="_compute_ufida_cashflow_code", store=True)


    @api.depends('line_ids', 'line_ids.ufida_cashflow_code')
    def _compute_ufida_cashflow_code(self):
        for move in self:
            ufida_cashflow_code = None
            for line in move.line_ids.filtered(lambda line: line.ufida_cashflow_code):
                if not move.ufida_cashflow_code:
                    ufida_cashflow_code = line.ufida_cashflow_code

                if ufida_cashflow_code:
                    move.ufida_cashflow_code = move.ufida_cashflow_code

                    for line in move.line_ids.filtered(lambda line: not line.ufida_cashflow_code):
                        line.ufida_cashflow_code = ufida_cashflow_code
            move.ufida_cashflow_code = ufida_cashflow_code

    # @api.depends('date', 'freight_operation_id', 'freight_operation_id.operation_status_complete_date')
    # def _compute_local_accounting_date(self):
    #     for move in self:
    #         if move.freight_operation_id and move.freight_operation_id.operation_status_complete_date:
    #             move.local_accounting_date = move.freight_operation_id.operation_status_complete_date.replace(day=1)
    #         elif move.freight_operation_id and not move.freight_operation_id.operation_status_complete_date:
    #             move.local_accounting_date = False
    #         else:
    #             move.local_accounting_date = move.date and move.date.replace(day=1) or False

    @api.constrains('fapiao')
    def _check_fapiao(self):
        for record in self:
            pass

    def button_draft(self):
        for move in self:
            if move.freight_operation_id and not self.user_has_groups('account.group_account_manager'):
                raise UserError('You can not reset to draft')
        return super().button_draft()

    def action_post(self):
        for move in self:
            if move.move_type in ['out_invoice','out_receipt','out_refund'] and not move.fiscal_position_id:
                raise UserError('Please choose a fiscal position for bank information')
        res = super(AccountMove, self).action_post()
        for move in self:
            move.posted_date = fields.Datetime.now()

    @api.depends('company_id')
    def _compute_draft_invoice_number(self):
        for move in self:
            if move.move_type == 'out_invoice':
                last_draft_invoice_number = self.env['ir.sequence'].with_company(move.company_id.id).next_by_code('account.draft.invoice')
                last_draft_invoice_number = 'D' + (move.company_id.company_letter_code or 'XX') + (last_draft_invoice_number or '')
                move.draft_invoice_number = last_draft_invoice_number

    def _get_move_display_name(self, show_ref=False):
        ''' Helper to get the display name of an invoice depending of its type.
        :param show_ref:    A flag indicating of the display name must include or not the journal entry reference.
        :return:            A string representing the invoice.
        '''
        self.ensure_one()
        name = ''
        if self.state == 'draft' and self.draft_invoice_number:
            name += self.draft_invoice_number

        elif self.state == 'draft':
            name += {
                'out_invoice': _('Draft Invoice'),
                'out_refund': _('Draft Credit Note'),
                'in_invoice': _('Draft Bill'),
                'in_refund': _('Draft Vendor Credit Note'),
                'out_receipt': _('Draft Sales Receipt'),
                'in_receipt': _('Draft Purchase Receipt'),
                'entry': _('Draft Entry'),
            }[self.move_type]
            name += ' '
        if not self.name or self.name == '/':
            name += '(* %s)' % str(self.id)
        else:
            name += self.name
            if self.env.context.get('input_full_display_name'):
                if self.partner_id:
                    name += f', {self.partner_id.name}'
                if self.date:
                    name += f', {format_date(self.env, self.date)}'

        if show_ref and self.freight_operation_id:
            name += f" - {shorten(self.freight_operation_id.name, width=50)} "
        if show_ref and self.ref:
            name += f" ({shorten(self.ref, width=50)})"
        
        return name

    is_reimbursement = fields.Boolean()
    is_movers = fields.Boolean(string="Movers Invoice")
    is_debit_note = fields.Boolean(string="Debit Note")

    freight_operation_id = fields.Many2one('freight.operation', string='Freight operation')
    freight_operation_operation_status = fields.Selection(related='freight_operation_id.operation_status', string='Operation Status')
    freight_operation_audit_date = fields.Date(related='freight_operation_id.operation_status_audit_date')
    freight_operation_complete_date = fields.Date(related='freight_operation_id.operation_status_complete_date')
    pol = fields.Many2one(related='freight_operation_id.source_location_id')
    pod = fields.Many2one(related='freight_operation_id.destination_location_id')
    etd = fields.Date(related='freight_operation_id.etd')
    eta = fields.Date(related='freight_operation_id.eta')
    mbl_number = fields.Char(related='freight_operation_id.booking_mbl_number', string="MBL/MAWB")
    amount_residual_in_usd_signed = fields.Monetary(currency_field='company_currency_id', string='Residual Amount in USD', compute='_compute_amount_residual_in_usd_signed', store=True)

    @api.depends('amount_residual', 'company_currency_id')
    def _compute_amount_residual_in_usd_signed(self):
        for move in self:
            usd_currency_id = self.env['res.currency'].search([('name', '=', 'USD')], limit=1)
            if move.move_type in ['out_invoice', 'in_refund']:
                move.amount_residual_in_usd_signed = move.currency_id._convert(move.amount_residual, usd_currency_id, move.company_id, move.date)
            if move.move_type in ['in_invoice', 'out_refund']:
                move.amount_residual_in_usd_signed = -move.currency_id._convert(move.amount_residual, usd_currency_id, move.company_id, move.date)

    def action_switch_to_chinese_name(self):
        for move in self:
            for line in move.invoice_line_ids:
                if line.product_id and line.product_id.product_tmpl_id.chinese_name:
                    if move.state == 'draft':
                        line.name = line.product_id.product_tmpl_id.chinese_name
                    else:
                        raise UserError('You can only switch lines to Chinese Name in Draft State')

    def action_switch_to_english_name(self):
        for move in self:
            for line in move.invoice_line_ids:
                if line.product_id and line.product_id.product_tmpl_id.name:
                    if move.state == 'draft':
                        line.name = line.product_id.product_tmpl_id.name
                    else:
                        raise UserError('You can only switch lines to English Name in Draft State')
                
    def open_move(self):
        for move in self:
            #open the account move form for that record
            return {
                'name': _('Journal Entry'),
                'view_mode': 'form',
                'view_id': self.env.ref('account.view_move_form').id,
                'res_model': 'account.move',
                'type': 'ir.actions.act_window',
                'res_id': move.id,
                'context': self.env.context,
            }
            
    def print_invoice(self):
        for move in self:
            # print the invoice using the default printing action
            return self.env.ref('account.account_invoices').report_action(move)

    '''
    @api.depends('posted_before', 'state', 'journal_id', 'date')
    def _compute_name(self):
        self = self.sorted(lambda m: (m.date, m.ref or '', m.id))

        for move in self:
            move_has_name = move.name and move.name != '/'
            if move_has_name or move.state != 'posted':
                if not move.posted_before and not move._sequence_matches_date():
                    if move._get_last_sequence(lock=False):
                        # The name does not match the date and the move is not the first in the period:
                        # Reset to draft
                        move.name = False
                        continue
                else:
                    if move_has_name and move.posted_before or not move_has_name and move._get_last_sequence(lock=False):
                        # The move either
                        # - has a name and was posted before, or
                        # - doesn't have a name, but is not the first in the period
                        # so we don't recompute the name
                        continue
            if move.date and (not move_has_name or not move._sequence_matches_date()):
                move._set_next_sequence()
            
                
        self.filtered(lambda m: not m.name and not move.quick_edit_mode).name = '/'
        for move in self:
            if move.name == '/':
                move._set_next_sequence()
                
        self._inverse_name()
    '''

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    operation_charge_id = fields.Many2one('freight.operation.charge', string='Operation Charge', readonly=True)
    freight_operation_id = fields.Many2one(related='move_id.freight_operation_id', string='Freight Operation', store=True)
    freight_operation_operation_status = fields.Selection(related='move_id.freight_operation_id.operation_status', string='Operation Status')
    freight_operation_audit_date = fields.Date(related='move_id.freight_operation_id.operation_status_audit_date')
    freight_operation_complete_date = fields.Date(related='move_id.freight_operation_id.operation_status_complete_date')
    last_operation_charge_update = fields.Datetime(string='Last Operation Charge Update', compute='_update_operation_charge', store=True)
    ufida_account_code = fields.Char(string='U8 COA', compute='_compute_ufida_account_code', store=True)
    ufida_account_name = fields.Char(string='U8 Acct', compute='_compute_ufida_account_code', store=True)
    last_cost_center_compute_date = fields.Datetime(compute='_compute_last_cost_center_compute_date', store=True)
    local_accounting_date = fields.Date(related='move_id.local_accounting_date', store=True, index=True)
    local_matching_number = fields.Char(string='Local Matching Number', compute='_compute_local_matching_number', store=True)


    amount_currency_value = fields.Float(
        string='Amount in Currency Value',
        group_operator='sum',
        compute='_compute_amount_currency_value',
        store=True,
    )   
    
    @api.depends('amount_currency')
    def _compute_amount_currency_value(self):
        for line in self:
            line.amount_currency_value = line.amount_currency
          
    @api.depends('matching_number')
    def _compute_local_matching_number(self):
        for line in self:
            if line.matching_number:
                line.local_matching_number = line.matching_number

            else:
                for move_line in line.move_id.line_ids:
                    if move_line.matching_number:
                        line.local_matching_number = move_line.matching_number

    @api.depends('freight_operation_id.company_id', 'freight_operation_id.from_company_id', 'freight_operation_id.from_company_id.cost_center', 'freight_operation_id.shipment_type', 'account_id')
    def _compute_last_cost_center_compute_date(self):
        for line in self:
            if line.account_id.code and (('6001' in line.account_id.code) or ('6401' in line.account_id.code)):
                # 'freight' 'express' 'logistic' 'moving'
                if line.freight_operation_id.shipment_type == 'moving':
                    line.sudo().cost_center = 'MOVERS'

                else:
                    if line.freight_operation_id.from_company_id.cost_center:
                        line.sudo().cost_center = line.sudo().freight_operation_id.from_company_id.cost_center

            line.sudo().last_cost_center_compute_date = fields.Datetime.now()

    #overload _compute_account_id

    def compute_account_id(self):
        for line in self:
            line._compute_account_id()


    @api.depends('operation_charge_id.shipment_id.direction','operation_charge_id.shipment_id.transport','operation_charge_id.shipment_id.shipment_type','operation_charge_id.tax_ids','operation_charge_id.shipment_id.company_id','move_id.company_id','move_id.move_type','tax_ids')
    def _compute_account_id(self):
        for line in self:
            account_id = None
            
            if line.move_id.freight_operation_id:
                #do the account mapping
                account_code = None
                direction = line.operation_charge_id.shipment_id.direction
                transport = None
                if line.operation_charge_id.shipment_id.transport == 'ocean':
                    transport = 'sea'
                if line.operation_charge_id.shipment_id.transport == 'air':
                    transport = 'air'
                if line.operation_charge_id.shipment_id.transport in ['rail', 'truck']:
                    transport = 'land'

                type = None

                domain = [('import_export', '=', direction), ('transport_mode', '=', transport)]
               
                if line.operation_charge_id.shipment_id.shipment_type == 'moving':
                    type = 'movers'
                    domain.append(('is_movers', '=', True))
                if line.operation_charge_id.shipment_id.shipment_type == 'logistic':
                    type = 'logistics'
                    domain.append(('is_logistics', '=', True))
                if line.operation_charge_id.shipment_id.shipment_type == 'express':
                    type = 'express'
                    domain.append(('is_express', '=', True))
                if line.operation_charge_id.shipment_id.shipment_type == 'freight':
                    domain.append(('is_express', '=', False))
                    domain.append(('is_logistics', '=', False))
                    domain.append(('is_movers', '=', False))

                tax_rate = line.tax_ids.mapped('amount') and line.tax_ids.mapped('amount')[0] or 0
                domain.append(('tax_rate', '=', tax_rate))
                domain.append(('company_ids', '=', line.move_id.company_id.id))


                #_logger.info(domain)

                account_product_mapping_id = self.env['account.product.mapping.line'].search(domain, limit=1)

                # add exception for vietnam dont add 00
                if line.move_id.company_id.id == 22:
                    suffix = ''
                else:
                    suffix = '00'

                if account_product_mapping_id and line.product_id in account_product_mapping_id.account_mapping_id.product_ids:
                    if line.move_id.move_type in ['out_invoice', 'out_refund']:
                        account_code = (account_product_mapping_id.ar_account_code or '') + suffix
                    if line.move_id.move_type in ['in_invoice', 'in_refund']:
                        account_code = (account_product_mapping_id.ap_account_code or '') + suffix
                 

                #_logger.info(account_code)

                if account_code:
                    account_id = self.env['account.account'].sudo().search([('code', '=', str(account_code)), ('company_id', '=', line.move_id.company_id.id)], limit=1)
                    #_logger.info(account_id)
                    if account_id:
                        line.account_id = account_id                    

            if not account_id:
                super(AccountMoveLine, line)._compute_account_id()
        

    @api.depends('account_id', 'account_id.ufida_code', 'currency_id', 'account_id.ufida_use_currency_code','account_id.ufida_currency_code_ids')
    def _compute_ufida_account_code(self):
        for line in self:
            if line.account_id:
                if not line.account_id.ufida_use_currency_code:
                    line.ufida_account_code = line.account_id.ufida_code
                else:
                    for currency in line.account_id.ufida_currency_code_ids:
                        if currency.currency_id.id == line.currency_id.id:
                            line.ufida_account_code = currency.ufida_code

                if not line.ufida_account_code:
                    line.ufida_account_code = line.account_id.ufida_code

                line.ufida_account_name = ''
                if line.ufida_account_code and len(line.ufida_account_code) >= 4:
                    line.ufida_account_name = line.ufida_account_code[:4]

                account_code = line.account_id.code
                if len(account_code) > 4:
                    _logger.info(account_code[:4])
                    if account_code[:4] == '1122':
                        line.ufida_cashflow_code = '01'

                    if account_code[:4] == '2202':
                        line.ufida_cashflow_code = '04'

                if len(account_code) > 6:
                    if account_code[:6] == '660302':
                        line.ufida_cashflow_code = '07'

                if not line.ufida_cashflow_code and line.account_id.ufida_cashflow_code:
                    line.ufida_cashflow_code = line.account_id.ufida_cashflow_code

                if not line.ufida_cashflow_code:
                    # get other move lines
                    if len(line.move_id.line_ids) == 2:
                        for other_line in line.move_id.line_ids:
                            if other_line.id != line.id:
                                if other_line.account_id.code and len(other_line.account_id.code) > 6 and other_line.account_id.code[:6] == '660302':
                                    line.ufida_cashflow_code = '07'
                                elif other_line.account_id.ufida_cashflow_code and line.account_type == 'asset_cash':
                                    line.ufida_cashflow_code = other_line.account_id.ufida_cashflow_code



    ufida_cashflow_code = fields.Selection([
        ('01', '01 Cash received from sales of goods and rendering of services'),
        ('02', '02 Refund of taxes paid'),
        ('03', '03 Other cash received from activities relating to operation'),
        ('04', '04 Cash paid for goods and services'),
        ('05', '05 Cash paid to and on behalf of employees'),
        ('06', '06 Taxes paid'),
        ('07', '07 Other cash paid relating to operating activities'),
        ('08', '08 Cash received from withdraw of investment'),
        ('09', '09 Cash received from gain of investment revenue'),
        ('10', '10 Net cash received from disposal of fixed assets, intangible assets and other long term assets'),
        ('11', '11 Net cash received from disposals of subsidiaries'),
        ('12', '12 Other cash received from activities relating to investment'),
        ('13', '13 Cash paid for purchase of fixed assets .intangible assets and other long term assets'),
        ('14', '14 Cash paid for investment'),
        ('15', '15 Net cash payments for acquisitions of subsidiaries and other business units'),
        ('16', '16 Other cash paid for activities relating to financing'),
        ('17', '17 Cash received by absorbing investment'),
        ('18', '18 Cash acquired from borrowing'),
        ('19', '19 Other cash received from activities relating to financing'),
        ('20', '20 Cash paid for debt redemption'),
        ('21', '21 Cash paid for distribution of dividend or profit or payment of interest'),
        ('22', '22 Other cash paid for activities relating to financing'),
        ('23', '23 Effect of foreign exchange rate changes on cash'),
        ('24', '24 Changes of cash and cash equivalents'),
    ], string='UFIDA Cashflow Code')

    @api.depends('operation_charge_id.quantity', 'operation_charge_id.amount', 'operation_charge_id.tax_ids')
    def _update_operation_charge(self):
        for line in self:
            if line.operation_charge_id:
                line.last_operation_charge_update = fields.Datetime.now()
                if line.move_id.state == 'draft':
                    if line.move_id.move_type in ['out_refund', 'in_refund']:
                        line.price_unit = -line.operation_charge_id.amount
                    else:
                        line.price_unit = line.operation_charge_id.amount
                    line.quantity = line.operation_charge_id.quantity
                    line.tax_ids = line.operation_charge_id.tax_ids

    @api.onchange('quantity', 'price_unit', 'tax_ids', 'operation_charge_id', 'product_id')
    def _onchange_operation_charge(self):
        if self.operation_charge_id:
            raise UserError('Operation Charge please update the charge amounts from the freight operations')
        if self.display_type == 'product' and self.move_id.freight_operation_id and self.product_id and not self.operation_charge_id:
            raise UserError('You can only add new charge from the freight operation')


    @api.depends('move_id', 'ref', 'product_id')
    def _compute_display_name(self):
        for line in self:
            line.display_name = " ".join(
                element for element in (
                    line.move_id.name,
                    ('[' + line.move_id.freight_operation_id.name +']') if line.move_id.freight_operation_id else '',
                    line.ref and f"({line.ref})",
                    line.name or line.product_id.display_name,
                ) if element
            )

class AccountAccount(models.Model):
    _inherit = 'account.account'

    ufida_code = fields.Char(string='Ufida Code')
    ufida_cashflow_code = fields.Selection([
        ('01', '01 Cash received from sales of goods and rendering of services'),
        ('02', '02 Refund of taxes paid'),
        ('03', '03 Other cash received from activities relating to operation'),
        ('04', '04 Cash paid for goods and services'),
        ('05', '05 Cash paid to and on behalf of employees'),
        ('06', '06 Taxes paid'),
        ('07', '07 Other cash paid relating to operating activities'),
        ('08', '08 Cash received from withdraw of investment'),
        ('09', '09 Cash received from gain of investment revenue'),
        ('10', '10 Net cash received from disposal of fixed assets, intangible assets and other long term assets'),
        ('11', '11 Net cash received from disposals of subsidiaries'),
        ('12', '12 Other cash received from activities relating to investment'),
        ('13', '13 Cash paid for purchase of fixed assets .intangible assets and other long term assets'),
        ('14', '14 Cash paid for investment'),
        ('15', '15 Net cash payments for acquisitions of subsidiaries and other business units'),
        ('16', '16 Other cash paid for activities relating to financing'),
        ('17', '17 Cash received by absorbing investment'),
        ('18', '18 Cash acquired from borrowing'),
        ('19', '19 Other cash received from activities relating to financing'),
        ('20', '20 Cash paid for debt redemption'),
        ('21', '21 Cash paid for distribution of dividend or profit or payment of interest'),
        ('22', '22 Other cash paid for activities relating to financing'),
        ('23', '23 Effect of foreign exchange rate changes on cash'),
        ('24', '24 Changes of cash and cash equivalents'),
    ], string='UFIDA Cashflow Code')
        
    ufida_use_currency_code = fields.Boolean(string='Use Currency Code')
    ufida_currency_code_ids = fields.Many2many('account.ufida.currency.account', relation='account_ufida_currency_account_rel', column1='account_id', column2='currency_id', string='Currency Accounts')

class AccountUfidaCurrencyAccount(models.Model):
    _name = 'account.ufida.currency.account'

    account_ids = fields.Many2many('account.account', relation='account_ufida_currency_account_rel', column1='currency_id', column2='account_id', string='Currency Accounts')
    currency_id = fields.Many2one('res.currency', string='Currency')
    ufida_code = fields.Char(string='Ufida Code')

class AccountProductMapping(models.Model):
    _name = 'account.product.mapping'

    name = fields.Char(string='Name')
    product_ids = fields.Many2many('product.product', string='Products')
    line_ids = fields.One2many('account.product.mapping.line', 'account_mapping_id', string='Lines')

class AccountProductMappingLine(models.Model):
    _name = 'account.product.mapping.line'   

    account_mapping_id = fields.Many2one('account.product.mapping', string='Account Mapping')
    company_ids = fields.Many2many('res.company', string='Companies')
    import_export = fields.Selection([
        ('import', 'Import'),
        ('export', 'Export'),
        ('inland', 'Inland')
    ], string='Import/Export/Inland')
    tax_rate = fields.Float(string='Tax Rate', digits=(16, 4))
    transport_mode = fields.Selection([
        ('sea', 'Sea'),
        ('air', 'Air'),
        ('land', 'Land'),
    ], string='Transport Mode')
    is_movers = fields.Boolean(string='Is Movers')
    is_logistics = fields.Boolean(string='Is Logistics')
    is_express = fields.Boolean(string='Is Express')
    ar_account_code = fields.Char(string='AR Account Code')
    ap_account_code = fields.Char(string='AP Account Code')


class ValidateAccountMove(models.TransientModel):
    _inherit = "validate.account.move"
    _description = "Validate Account Move"

    def validate_move(self):
        if self._context.get('active_model') == 'account.move':
            domain = [('id', 'in', self._context.get('active_ids', [])), ('state', '=', 'draft')]
        elif self._context.get('active_model') == 'account.journal':
            domain = [('journal_id', '=', self._context.get('active_id')), ('state', '=', 'draft')]
        else:
            raise UserError(_("Missing 'active_model' in context."))

        moves = self.env['account.move'].search(domain).filtered('line_ids')
        for move in moves:
            if move.local_accounting_date and not move.invoice_date:
                move.sudo().update({
                    'invoice_date': move.local_accounting_date
                })
        if not moves:
            raise UserError(_('There are no journal items in the draft state to post.'))
        if self.force_post:
            moves.auto_post = 'no'
        moves._post(not self.force_post)
        return {'type': 'ir.actions.act_window_close'}


class AccountBankStatementLine(models.Model):
    _inherit = 'account.bank.statement.line'

    account_partner_statement_text = fields.Char()

    def _get_st_line_strings_for_matching(self, allowed_fields=None):
        """ Collect the strings that could be used on the statement line to perform some matching.

        :param allowed_fields: A explicit list of fields to consider.
        :return: A list of strings.
        """
        self.ensure_one()

        st_line_text_values = []
        if not allowed_fields or 'payment_ref' in allowed_fields:
            if self.payment_ref:
                st_line_text_values.append(self.payment_ref)
        if not allowed_fields or 'narration' in allowed_fields:
            value = html2plaintext(self.narration or "")
            if value:
                st_line_text_values.append(value)
        if not allowed_fields or 'ref' in allowed_fields:
            if self.ref:
                st_line_text_values.append(self.ref)
        if not allowed_fields or 'partner_statement_number' in allowed_fields:
            if self.account_partner_statement_text:
                st_line_text_values.append(self.account_partner_statement_text)
                
        return st_line_text_values



# account.reconcile.model
class AccountReconcileModel(models.Model):
    _inherit = 'account.reconcile.model'

    match_text_location_partner_statement = fields.Boolean()

    def _get_st_line_text_values_for_matching(self, st_line):
        """ Collect the strings that could be used on the statement line to perform some matching.
        :param st_line: The current statement line.
        :return: A list of strings.
        """
        self.ensure_one()
        allowed_fields = []
        if self.match_text_location_label:
            allowed_fields.append('payment_ref')
        if self.match_text_location_note:
            allowed_fields.append('narration')
        if self.match_text_location_reference:
            allowed_fields.append('ref')
        if self.match_text_location_partner_statement:
            allowed_fields.append('partner_statement_number')

        return st_line._get_st_line_strings_for_matching(allowed_fields=allowed_fields)


    def _get_invoice_matching_partner_statement_candidates(self, st_line, partner):
        """ Find a match between the bank transaction and some sale orders. If none of them are invoiced, there are
        returned to display a message to the user allowing him to show the matched sale orders.
        If some of them are already matched, the journal items are suggested to the user.

        :param st_line: A statement line.
        :param partner: The partner to consider.
        :return:
            {'allow_auto_reconcile': <bool>, 'amls': <account.move.line>} if some sale orders are invoiced.
            {'sale_orders': <sale.order>} otherwise.
        """
        assert self.rule_type == 'invoice_matching'
        for model in ('account.move', 'account.move.line'):
            self.env[model].flush_model()


        # if not self.match_text_location_partner_statement:
        #     raise UserError(self.name)

        numerical_tokens, exact_tokens, _text_tokens = self._get_invoice_matching_st_line_tokens(st_line)

        #raise UserError(self._get_st_line_text_values_for_matching(st_line))

        # if numerical_tokens:
        #     raise UserError(numerical_tokens)
        # if exact_tokens:
        #     raise UserError(numerical_tokens)
        # if _text_tokens:
        #     raise UserError(_text_tokens)

        results = { }
        if self.match_text_location_partner_statement:
            # raise UserError(self.match_text_location_partner_statement)
            aml_domain = st_line._get_default_amls_matching_domain()
            aml_domain.append(('partner_statement_number', 'in', _text_tokens))
            amls = self.env['account.move.line'].search(aml_domain)
            results['amls'] = amls
            results['allow_auto_reconcile'] = True

        return results

        # Find the sale orders that are not yet invoiced or already invoices.
        # domain = [
        #     ('company_id', '=', st_line.company_id.id),
        #     '|',
        #     ('invoice_status', 'in', ('to invoice', 'invoiced')),
        #     ('state', '=', 'sent'),
        #     '|',
        #     ('name', 'in', exact_tokens),
        #     ('name', 'in', text_tokens),
        # ]
        # sale_orders = self.env['sale.order'].search(domain)
        # if sale_orders:
        #     results = {'sale_orders': sale_orders}

        #     # Find some related invoices.
        #     aml_domain = self._get_invoice_matching_amls_domain(st_line, partner)
        #     invoices = sale_orders.invoice_ids
        #     if not invoices:
        #         # The sale orders are not yet invoiced. Return them to allow the user to invoice them from
        #         # the bank reco widget.
        #         return results

        #     amls = invoices.line_ids.filtered_domain(aml_domain)
        #     if not amls:
        #         # The invoices are all already reconciled. Don't match anything and let the others rules trying
        #         # to match potential payments instead.
        #         return

        #     results['amls'] = amls
        #     results['allow_auto_reconcile'] = True

        #     return results

    def _get_invoice_matching_rules_map(self):
        # EXTENDS account
        res = super()._get_invoice_matching_rules_map()
        res[0].append(self._get_invoice_matching_partner_statement_candidates)

        return res