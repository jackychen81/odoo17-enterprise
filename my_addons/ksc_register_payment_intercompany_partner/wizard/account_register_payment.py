from collections import defaultdict
from datetime import datetime

from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.tools import frozendict


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"
    
    payment_type = fields.Selection([
        ('outbound', 'Send Money'),
        ('inbound', 'Receive Money'),
    ], string='Payment Type', store=True, copy=False,
        compute='_compute_from_lines')
    partner_type = fields.Selection([
        ('customer', 'Customer'),
        ('supplier', 'Vendor'),
    ], store=True, copy=False,
        compute='_compute_from_lines')
    source_amount = fields.Monetary(
        string="Amount to Pay (company currency)", store=True, copy=False,
        currency_field='company_currency_id',
        compute='_compute_from_lines')
    source_amount_currency = fields.Monetary(
        string="Amount to Pay (foreign currency)", store=True, copy=False,
        currency_field='source_currency_id',
        compute='_compute_from_lines')
    source_currency_id = fields.Many2one('res.currency',
        string='Source Currency', store=True, copy=False,
        compute='_compute_from_lines',
        help="The payment's currency.")
    can_edit_wizard = fields.Boolean(store=True, copy=False,
        compute='_compute_from_lines',
        help="Technical field used to indicate the user can edit the wizard content such as the amount.")
    can_group_payments = fields.Boolean(store=True, copy=False,
        compute='_compute_from_lines',
        help="Technical field used to indicate the user can see the 'group_payments' box.")
    # company_id = fields.Many2one('res.company', store=True, copy=False, readonly=False,
    #     compute='_compute_from_lines')
    company_id = fields.Many2one('res.company', required=True, store=True, copy=False, compute=False,
                                 domain=lambda self: "[('id','in',%s)]" % self._context.get('allowed_company_ids'))
    partner_id = fields.Many2one('res.partner',
        string="Customer/Vendor", store=True, copy=False, ondelete='restrict',
        compute='_compute_from_lines')
    journal_id = fields.Many2one('account.journal', store=True, readonly=False,
                                 compute=False,
        domain="[('company_id', '=', company_id), ('type', 'in', ('bank', 'cash'))]")
    group_payment = fields.Boolean(string="Group Payments", store=True, readonly=True,
        compute='_compute_group_payment',
        help="Only one payment will be created by partner (bank)/ currency.")

    invoice_bill_ids = fields.Many2many("unique.invoice.bills",'unique_invoice_bills_acc_pay_reg_rel','invoice_bill_id',
                                        'account_payment_register_id',"Unique Invoices/Bills")
    
    @api.depends('source_amount', 'source_amount_currency', 'source_currency_id', 'company_id', 'currency_id',
                 'payment_date')
    def _compute_amount(self):
        for wizard in self:
            if wizard.invoice_bill_ids:
                amount = 0
                for inv_bill in wizard.invoice_bill_ids:
                    amount += inv_bill.total_amount
                wizard.amount = amount
            else:
                if wizard.source_currency_id == wizard.currency_id:
                    # Same currency.
                    wizard.amount = wizard.source_amount_currency
                elif wizard.currency_id == wizard.company_id.currency_id:
                    # Payment expressed on the company's currency.
                    wizard.amount = wizard.source_amount
                else:
                    # Foreign currency on payment different than the one set on the journal entries.
                    amount_payment_currency = wizard.company_id.currency_id._convert(wizard.source_amount, wizard.currency_id, wizard.company_id, wizard.payment_date)
                    wizard.amount = amount_payment_currency
    
    @api.depends('can_edit_wizard')
    def _compute_group_payment(self):
        for wizard in self:
            if wizard.can_edit_wizard:
                batches = wizard._get_batches()
                wizard.group_payment = len(batches[0]['lines'].move_id) >= 1
            else:
                wizard.group_payment = True

    @api.depends('line_ids')
    def _compute_from_lines(self):
        ''' Load initial values from the account.moves passed through the context. '''
        for wizard in self:
            batches = wizard._get_batches()
            batch_result = batches[0]
            wizard_values_from_batch = wizard._get_wizard_values_from_batch(batch_result)
            if len(batches) == 1:
                # == Single batch to be mounted on the view ==
                wizard.update(wizard_values_from_batch)

                wizard.can_edit_wizard = True
                wizard.can_group_payments = len(batch_result['lines']) != 1
            else:
                # == Multiple batches: The wizard is not editable  ==
                wizard.update({
                    # 'company_id': batches[0]['lines'][0].company_id._accessible_branches()[:1].id,
                    'partner_id': False,
                    'partner_type': False,
                    'payment_type': wizard_values_from_batch['payment_type'],
                    'source_currency_id': False,
                    'source_amount': False,
                    'source_amount_currency': False,
                })
                wizard.can_edit_wizard = False
                wizard.can_group_payments = any(len(batch_result['lines']) != 1 for batch_result in batches)

    def _get_batches(self):
        ''' Group the account.move.line linked to the wizard together.
        :return: A list of batches, each one containing:
            * key_values:   The key as a dictionary used to group the journal items together.
            * moves:        An account.move recordset.
        '''
        self.ensure_one()

        lines = self.line_ids._origin

        # if len(lines.company_id) > 1:
        #     raise UserError(_("You can't create payments for entries belonging to different companies."))
        if not lines:
            raise UserError(_("You can't open the register payment wizard without at least one receivable/payable line."))

        batches = defaultdict(lambda: {'lines': self.env['account.move.line']})
        banks_per_partner = defaultdict(lambda: {'inbound': set(), 'outbound': set()})
        for line in lines:
            batch_key = self._get_line_batch_key(line)
            vals = batches[frozendict(batch_key)]
            vals['payment_values'] = batch_key
            vals['lines'] += line
            banks_per_partner[batch_key['partner_id']]['inbound' if line.balance > 0.0 else 'outbound'].add(
                batch_key['partner_bank_id']
            )

        partner_unique_inbound = {p for p, b in banks_per_partner.items() if len(b['inbound']) == 1}
        partner_unique_outbound = {p for p, b in banks_per_partner.items() if len(b['outbound']) == 1}

        # Compute 'payment_type'.
        batch_vals = []
        seen_keys = set()
        for i, key in enumerate(list(batches)):
            if key in seen_keys:
                continue
            vals = batches[key]
            lines = vals['lines']
            merge = (
                    batch_key['partner_id'] in partner_unique_inbound
                    and batch_key['partner_id'] in partner_unique_outbound
            )
            if merge:
                for other_key in list(batches)[i + 1:]:
                    if other_key in seen_keys:
                        continue
                    other_vals = batches[other_key]
                    if all(
                            other_vals['payment_values'][k] == v
                            for k, v in vals['payment_values'].items()
                            if k not in ('partner_bank_id', 'payment_type')
                    ):
                        # add the lines in this batch and mark as seen
                        lines += other_vals['lines']
                        seen_keys.add(other_key)
            balance = sum(lines.mapped('balance'))
            vals['payment_values']['payment_type'] = 'inbound' if balance > 0.0 else 'outbound'
            if merge:
                partner_banks = banks_per_partner[batch_key['partner_id']]
                vals['partner_bank_id'] = partner_banks[vals['payment_values']['payment_type']]
                vals['lines'] = lines
            batch_vals.append(vals)
        return batch_vals

    @api.model
    def _get_line_batch_key(self, line):
        ''' Turn the line passed as parameter to a dictionary defining on which way the lines
        will be grouped together.
        :return: A python dictionary.
        '''
        move = line.move_id

        partner_bank_account = self.env['res.partner.bank']
        if move.is_invoice(include_receipts=True):
            partner_bank_account = move.partner_bank_id._origin

        return {
            'partner_id': line.partner_id.id,
            # 'account_id': line.account_id.id,
            'currency_id': line.currency_id.id,
            'partner_bank_id': partner_bank_account.id,
            'partner_type': 'customer' if line.account_type == 'asset_receivable' else 'supplier',
        }

    @api.model
    def _get_batch_available_partner_banks(self, batch_result, journal):
        payment_values = batch_result['payment_values']
        company = batch_result['lines'][0].company_id._accessible_branches()[:1]

        # A specific bank account is set on the journal. The user must use this one.
        if payment_values['payment_type'] == 'inbound':
            # Receiving money on a bank account linked to the journal.
            return journal.bank_account_id
        else:
            # Sending money to a bank account owned by a partner.
            return batch_result['lines'].partner_id.bank_ids.filtered(
                lambda x: x.company_id.id in (False, company.id))._origin

    @api.model
    def _get_wizard_values_from_batch(self, batch_result):
        ''' Extract values from the batch passed as parameter (see '_get_batches')
        to be mounted in the wizard view.
        :param batch_result:    A batch returned by '_get_batches'.
        :return:                A dictionary containing valid fields
        '''
        # key_values = batch_result['key_values']
        payment_values = batch_result['payment_values']
        lines = batch_result['lines']
        company = lines[0].company_id

        source_amount = abs(sum(lines.mapped('amount_residual')))
        if payment_values['currency_id'] == company.currency_id.id:
            source_amount_currency = source_amount
        else:
            source_amount_currency = abs(sum(lines.mapped('amount_residual_currency')))

        return {
            # 'company_id': company.id,
            'partner_id': payment_values['partner_id'],
            'partner_type': payment_values['partner_type'],
            'payment_type': payment_values['payment_type'],
            'source_currency_id': payment_values['currency_id'],
            'source_amount': source_amount,
            'source_amount_currency': source_amount_currency,
        }
    
    @api.model
    def default_get(self, fields_list):
        # OVERRIDE
        res = {'payment_date': datetime.now().date(), 'payment_difference_handling': 'open', 'writeoff_label': 'Discount Taken'}
        if 'line_ids' in fields_list and 'line_ids' not in res:
            # Retrieve moves to pay from the context.
            if self._context.get('active_model') == 'account.move':
                lines = self.env['account.move'].browse(self._context.get('active_ids', [])).line_ids
            elif self._context.get('active_model') == 'account.move.line':
                lines = self.env['account.move.line'].browse(self._context.get('active_ids', []))
            else:
                raise UserError(_(
                    "The register payment wizard should only be called on account.move or account.move.line records."
                ))
            if 'journal_id' in res and not self.env['account.journal'].browse(res['journal_id']).filtered_domain([
                *self.env['account.journal']._check_company_domain(lines.company_id),
                ('type', 'in', ('bank', 'cash')),
            ]):
                # default can be inherited from the list view, should be computed instead
                del res['journal_id']
            # Keep lines having a residual amount to pay.
            available_lines = self.env['account.move.line']
            valid_account_types = self.env['account.payment']._get_valid_payment_account_types()
            for line in lines:
                if line.move_id.state != 'posted':
                    raise UserError(_("You can only register payment for posted journal entries."))

                if line.account_type not in valid_account_types:
                    continue
                if line.currency_id:
                    if line.currency_id.is_zero(line.amount_residual_currency):
                        continue
                else:
                    if line.company_currency_id.is_zero(line.amount_residual):
                        continue
                available_lines |= line
            # update uniq
            unique_partner_list = []
            for line in available_lines:
                if line.partner_id.id not in unique_partner_list:
                    unique_partner_list.append(line.partner_id.id)
            partner_dict = {}
            for partner_id in unique_partner_list:
                companylist=[]
                recordlist=[]
                payment_amount = 0
                for line in available_lines:
                    if line.partner_id.id == partner_id:
                        recordlist.append(line.move_id.id)
                        payment_amount += ((line.credit if line.debit == 0 else line.debit) or (line.debit if line.credit == 0 else line.credit))
                        if line.company_id not in companylist:
                            companylist.append(line.company_id.id)
                partner_dict.update({partner_id:{'company_list': companylist, 'record_list': recordlist, 'payment_amount': payment_amount}})
            unique_invoice_bills_ids = self.env['unique.invoice.bills']
            for k, v in partner_dict.items():
                # for comp in :
                move_ids = self.env['account.move'].search([('id', 'in', v['record_list']),('company_id','in',v['company_list'])])
                total_amount = 0.0
                for mv in move_ids:
                    if mv.invoice_payment_term_id:
                        total_amount += mv.due_today
                    else:
                        total_amount += mv.amount_total
                unique_inv_bill_id = self.env['unique.invoice.bills'].create({'partner_id': k, 'account_move_ids': [(6,0,move_ids.ids)], 'company_ids': [(6,0,v['company_list'])], 'total_amount': total_amount})
                unique_invoice_bills_ids |= unique_inv_bill_id
            # end
            # Check.
            if not available_lines:
                raise UserError(_("You can't register a payment because there is nothing left to pay on the selected journal items."))
            # if len(lines.company_id.root_id) > 1:
            #     raise UserError(_("You can't create payments for entries belonging to different companies."))
            if len(set(available_lines.mapped('account_type'))) > 1:
                raise UserError(_("You can't register payments for journal items being either all inbound, either all outbound."))

            # res['line_ids'] = [(6, 0, available_lines.ids)]
            res['line_ids'] = [(6, 0, available_lines.ids)]
            res['invoice_bill_ids'] = [(6, 0, unique_invoice_bills_ids.ids)]
            if self.payment_difference > 0:
                res['payment_difference_handling'] = 'reconcile'
        # res = super().default_get(fields_list)
        return res

    def _create_payment_vals_from_wizard(self, batch_result):
        payment_vals = {
            'date': self.payment_date,
            'amount': self.amount,
            'payment_type': self.payment_type,
            'partner_type': self.partner_type or batch_result['payment_values']['partner_type'],
            'ref': self.communication,
            'journal_id': self.journal_id.id,
            'company_id': self.company_id.id,
            'currency_id': self.currency_id.id,
            'partner_id': self.partner_id.id or batch_result['payment_values']['partner_id'],
            'partner_bank_id': self.partner_bank_id.id,
            'payment_method_line_id': self.payment_method_line_id.id,
            'destination_account_id': self.line_ids[0].account_id.id,
            'write_off_line_vals': [],
        }

        if self.payment_difference_handling == 'reconcile':
            if self.early_payment_discount_mode:
                epd_aml_values_list = []
                for aml in batch_result['lines']:
                    if aml.move_id._is_eligible_for_early_payment_discount(self.currency_id, self.payment_date):
                        epd_aml_values_list.append({
                            'aml': aml,
                            'amount_currency': -aml.amount_residual_currency,
                            'balance': aml.currency_id._convert(-aml.amount_residual_currency, aml.company_currency_id, date=self.payment_date),
                        })

                open_amount_currency = self.payment_difference * (-1 if self.payment_type == 'outbound' else 1)
                open_balance = self.currency_id._convert(open_amount_currency, self.company_id.currency_id, self.company_id, self.payment_date)
                early_payment_values = self.env['account.move']._get_invoice_counterpart_amls_for_early_payment_discount(epd_aml_values_list, open_balance)
                for aml_values_list in early_payment_values.values():
                    payment_vals['write_off_line_vals'] += aml_values_list

            elif not self.currency_id.is_zero(self.payment_difference):
                if self.payment_type == 'inbound':
                    # Receive money.
                    write_off_amount_currency = self.payment_difference
                else: # if self.payment_type == 'outbound':
                    # Send money.
                    write_off_amount_currency = -self.payment_difference

                payment_vals['write_off_line_vals'].append({
                    'name': self.writeoff_label,
                    'account_id': self.writeoff_account_id.id,
                    'partner_id': self.partner_id.id,
                    'currency_id': self.currency_id.id,
                    'amount_currency': write_off_amount_currency,
                    'balance': self.currency_id._convert(write_off_amount_currency, self.company_id.currency_id, self.company_id, self.payment_date),
                })
        return payment_vals

    def _create_payments(self):
        self.ensure_one()
        all_batches = self._get_batches()
        batches = []
        # Skip batches that are not valid (bank account not trusted but required)
        for batch in all_batches:
            batch_account = self._get_batch_account(batch)
            if self.require_partner_bank_account and not batch_account.allow_out_payment:
                continue
            batches.append(batch)

        if not batches:
            raise UserError(
                _('To record payments with %s, the recipient bank account must be manually validated. You should go on the partner bank account in order to validate it.',
                  self.payment_method_line_id.name))

        first_batch_result = batches[0]
        edit_mode = (len(first_batch_result['lines']) == 1 or self.group_payment)
        # edit_mode = self.can_edit_wizard and (len(first_batch_result['lines']) == 1 or self.group_payment)
        to_process = []

        if edit_mode:
            payment_vals = self._create_payment_vals_from_wizard(first_batch_result)
            to_process.append({
                'create_vals': payment_vals,
                'to_reconcile': first_batch_result['lines'],
                'batch': first_batch_result,
            })
        else:
            # Don't group payments: Create one batch per move.
            if not self.group_payment:
                new_batches = []
                for batch_result in batches:
                    for line in batch_result['lines']:
                        new_batches.append({
                            **batch_result,
                            'payment_values': {
                                **batch_result['payment_values'],
                                'payment_type': 'inbound' if line.balance > 0 else 'outbound'
                            },
                            'lines': line,
                        })
                batches = new_batches

            for batch_result in batches:
                payment_vals = self._create_payment_vals_from_batch(batch_result)
                to_process.append({
                    'create_vals': payment_vals,
                    'to_reconcile': batch_result['lines'],
                    'batch': batch_result,
                })

        # create intercompany journal entries if the payment company and journal item entry is different.
        intercompany_journal_entries_list = []
        intercompany_moves = []
        for inv_bill in self.invoice_bill_ids:
            intercompany_companies_list = []
            for comp_id in inv_bill.company_ids:
                if comp_id != self.company_id:
                    intercompany_companies_list.append(comp_id)
            for comp_id in intercompany_companies_list:
                journal_lines = []
                intercompany_total_amount = 0.0
                #Get intercompany amount
                intercompany_move_names_list = []
                intercompany_move_ids = inv_bill.account_move_ids.filtered(lambda mv: mv.company_id == comp_id).sorted(lambda m: m.id)
                intercompany_moves.append(intercompany_move_ids)
                for move in intercompany_move_ids:
                    intercompany_total_amount += move.amount_total
                    if move.move_type == 'out_invoice':
                        if move.payment_reference:
                            intercompany_move_names_list.append(move.payment_reference)
                        elif move.ref:
                            intercompany_move_names_list.append(move.ref)
                    if move.move_type == 'in_invoice':
                        if move.payment_reference:
                            intercompany_move_names_list.append(move.payment_reference)
                        elif move.ref:
                            intercompany_move_names_list.append(move.ref)
                intercompany_move_name = ' '.join([nm for nm in intercompany_move_names_list])
                #search intercompany account
                move_type = inv_bill.account_move_ids.mapped('move_type')[0]
                int_comp_acc_id = self.env['account.account'].search([('name','ilike','Intercompany'),('company_id','=',self.company_id.id)], limit=1)
                acc_rec_id = self.env['account.account'].search([('name','=','Account Receivable'),('company_id','=',self.company_id.id)], limit=1)
                acc_pay_id = self.env['account.account'].search([('name','=','Account Payable'),('company_id','=',self.company_id.id)], limit=1)
                int_acc_journal_id = self.env['account.journal'].search([('name','ilike','Intercompany Transactions'),('company_id','=',self.company_id.id)], limit=1)
                if not int_comp_acc_id:
                    raise UserError(_("Please create an intercompany account with 'Intercompany' as name'!"))
                if not acc_rec_id:
                    raise UserError(_("Please create a receivable account for %s company with 'Account Receivable' as name!",comp_id.id))
                if not acc_pay_id:
                    raise UserError(_("Please create a payable account for %s company with 'Account Payable' as name!",comp_id.id))
                if not int_acc_journal_id:
                    raise UserError(_("Please create an inter-company account journal for %s company with 'Intercompany Transactions' as name!",comp_id.id))
                #Vendor Bill or Refund
                if move_type in ['in_invoice', 'in_refund']:
                    journal_lines.append((0, 0, {
                        'partner_id': inv_bill.partner_id.id,
                        'account_id': acc_pay_id.id,
                        'debit': intercompany_total_amount,
                        'credit': 0
                    }))
                    journal_lines.append((0, 0, {
                        'partner_id': inv_bill.partner_id.id,
                        'account_id': int_comp_acc_id.id,
                        'debit': 0,
                        'credit': intercompany_total_amount
                    }))
                if move_type in ['out_invoice','out_refund']:
                    journal_lines.append((0, 0, {
                        'partner_id': inv_bill.partner_id.id,
                        'account_id': acc_rec_id.id,
                        'debit': 0,
                        'credit': intercompany_total_amount
                    }))
                    journal_lines.append((0, 0, {
                        'partner_id': inv_bill.partner_id.id,
                        'account_id': int_comp_acc_id.id,
                        'debit': intercompany_total_amount,
                        'credit': 0
                    }))
                #Post the intercompany journal entry after creating it
                inter_comp_journal_entry = self.env['account.move'].create({
                        'partner_id': inv_bill.partner_id.id,
                        'invoice_date': self.payment_date,
                        'invoice_date_due': self.payment_date,
                        'company_id': comp_id.id,
                        'journal_id': int_acc_journal_id.id,
                        'move_type': 'entry',
                        'name': False,
                        'ref': intercompany_move_name,
                        'line_ids': journal_lines
                    })
                intercompany_journal_entries_list.append(inter_comp_journal_entry)
                inter_comp_journal_entry.action_post()
            #find the receivable or payable account for payment of particular selected company in wizard.
            dest_acc_rec_id = self.env['account.account'].search([('name','=','Account Receivable'),('company_id','=',self.company_id.id)], limit=1)
            dest_acc_pay_id = self.env['account.account'].search([('name','=','Account Payable'),('company_id','=',self.company_id.id)], limit=1)
            if not dest_acc_rec_id:
                raise UserError(_("Please create a receivable account for %s company with 'Account Receivable' as name!",self.company_id.id))
            if not dest_acc_pay_id:
                raise UserError(_("Please create a payable account for %s company with 'Account Payable' as name!",self.company_id.id))
            # Update payment method for payments list for creating payments
            for val in to_process:
                pay_val = val['create_vals']
                if pay_val['payment_type'] == 'outbound':
                    pay_val.update({'payment_method_line_id': inv_bill.vendor_payment_method.id, 'destination_account_id': dest_acc_pay_id.id})
                    intercompany_journal_entries_ids_list = []
                    if intercompany_journal_entries_list:
                        for int_jrnl_entry in intercompany_journal_entries_list:
                            if any(int_move_nm for int_move_nm in intercompany_move_names_list):
                                intercompany_journal_entries_ids_list.append(int_jrnl_entry.id)
                            else:
                                continue
                    pay_val.update({'intercompany_move_ids': [(6,0,intercompany_journal_entries_ids_list)]})
                if pay_val['payment_type'] == 'inbound':
                    pay_val.update({'payment_method_line_id': inv_bill.customer_payment_method.id, 'destination_account_id': dest_acc_rec_id.id})
                    intercompany_journal_entries_ids_list = []
                    if intercompany_journal_entries_list:
                        for int_jrnl_entry in intercompany_journal_entries_list:
                            if any(int_move_nm for int_move_nm in intercompany_move_names_list):
                                intercompany_journal_entries_ids_list.append(int_jrnl_entry.id)
                            else:
                                continue
                    pay_val.update({'intercompany_move_ids': [(6,0,intercompany_journal_entries_ids_list)]})
        # payments = self.env['account.payment'].create(payment_vals_list)
        # for int_je in intercompany_journal_entries_list:
        #     move_line_id = self.env['account.move.line'].search([('move_id','=',int_je.id)], limit=1)
        #     intercompany_moves_amount_total = 0.0
        #     for mv in intercompany_moves:
        #         for mv1 in mv:
        #             intercompany_moves_amount_total += mv1.amount_total
        #         if int_je.amount_total == intercompany_moves_amount_total:
        #             for mv2 in mv:
        #                 mv2.js_assign_outstanding_line(move_line_id.id)
        #         intercompany_moves.remove(mv)

        payments = self._init_payments(to_process, edit_mode=edit_mode)
        self._post_payments(to_process, edit_mode=edit_mode)
        self._reconcile_payments(to_process, edit_mode=edit_mode)
        return payments
    
    @api.onchange('company_id')
    def _onchange_company_id(self):
        domain = [
                ('type', 'in', ('bank', 'cash')),
                ('company_id', '=', self.company_id.id),
            ]
        journal = None
        if self.source_currency_id:
            journal = self.env['account.journal'].search(domain + [('currency_id', '=', self.source_currency_id.id)])
        if not journal:
            journal = self.env['account.journal'].search(domain)
        if self.payment_difference and self.payment_difference > 0.0:
            self.payment_difference_handling = 'reconcile'
        if self.payment_difference and self.payment_difference_handling == 'reconcile':
            if self.company_id.discount_account_id:
                self.writeoff_account_id = self.company_id.discount_account_id.id
            else:
                self.writeoff_account_id = None
        res = {}
        res['domain'] = {'journal_id': [('id','in',journal.ids)]}
        return res


class UniqueInvoiceBill(models.TransientModel):
    _name = "unique.invoice.bills"
    _description = 'Unique Invoice/Bill'
    
    partner_id = fields.Many2one("res.partner")
    account_move_ids = fields.Many2many("account.move",'unique_invoice_bill_account_move_rel','unique_inv_bill_id',
                                        'account_move_id', "Moves")
    company_id = fields.Many2one("res.company", string="Company")
    company_ids = fields.Many2many("res.company", 'res_company_unique_invoice_bills_rel','company_id',
                                   'unique_invoice_bills_id', string="Companies")
    total_amount = fields.Float(string="Amount")
    customer_payment_method = fields.Many2one(related="partner_id.customer_payment_method",
                                              string="Customer Payment Method", readonly=False)
    vendor_payment_method = fields.Many2one(related="partner_id.vendor_payment_method", string="Vendor Payment Method",
                                            readonly=False)

