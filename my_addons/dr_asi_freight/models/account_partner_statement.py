
import datetime

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

class AccountMove(models.Model):
    _inherit = 'account.move'

    partner_statement_id = fields.Many2one('account.partner.statement', copy=False)
    partner_statement_ids = fields.Many2many('account.partner.statement', 'account_partner_statement_move_rel', 'move_id', 'statement_id', string='Partner Statements', copy=False)
    partner_statement_number = fields.Char(related='partner_statement_id.name', store=True)

    can_be_added_to_statement = fields.Boolean(string='Can be added to statement', compute='_compute_can_be_added_to_statement', store=True)

    @api.depends('partner_statement_ids', 'partner_statement_ids.status', 'amount_residual')
    def _compute_can_be_added_to_statement(self):
        for move in self:
            if move.amount_residual != 0 and not move.partner_statement_ids or not move.partner_statement_ids.filtered(lambda statement: statement.status == 'draft'):
                move.can_be_added_to_statement = True
            else:
                move.can_be_added_to_statement = False

    def action_unlink_partner_statement(self):
        for move in self:
            move.partner_statement_id = False

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    partner_statement_id = fields.Many2one('account.partner.statement', related='move_id.partner_statement_id', store=True)
    partner_statement_number = fields.Char(related='partner_statement_id.name', store=True)
    company_localized_name = fields.Char(related='move_id.partner_id.company_localized_name', store=True)

class AccountPartnerStatement(models.Model):
    _name = 'account.partner.statement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    
    name = fields.Char(copy=False, readonly=True, default=lambda self: _('New'))

    @api.model
    def create(self, vals):
        if 'name' not in vals or not vals['name']:
            vals['name'] = self.env['ir.sequence'].next_by_code('account.partner.statement')
        return super(AccountPartnerStatement, self).create(vals)

    date = fields.Date()
    status = fields.Selection([
        ('draft', 'Draft'),
        ('closed','Closed'),
    ], default='draft')

    def action_close(self):
        for statement in self:
            statement.status = 'closed'

    def action_draft(self):
        for statement in self:
            statement.status = 'draft'

    partner_id = fields.Many2one('res.partner', required=True)
    partner_ids = fields.Many2many('res.partner', required=True)

    partner_address = fields.Char()
    partner_contact = fields.Char()
    partner_tel = fields.Char()
    partner_mail_address = fields.Char()
    partner_fax = fields.Char()

    bill_fapiao_number = fields.Char()
    bill_post_date = fields.Date(default=fields.Date.today)

    usd_currency_rate = fields.Float(string='USD Rate', default=1.0, digits=(12, 5))
    eur_currency_rate = fields.Float(string='EUR Rate', default=1.0, digits=(12, 5))
    cny_currency_rate = fields.Float(string='CNY Rate', default=1.0, digits=(12, 5))
    hkd_currency_rate = fields.Float(string='HKD Rate', default=1.0, digits=(12, 5))
    aud_currency_rate = fields.Float(string='AUD Rate', default=1.0, digits=(12, 5))
    gbp_currency_rate = fields.Float(string='GBP Rate', default=1.0, digits=(12, 5))
    sgd_currency_rate = fields.Float(string='SGD Rate', default=1.0, digits=(12, 5))
    vnd_currency_rate = fields.Float(string='VND Rate', default=1.0, digits=(12, 5))
    chf_currency_rate = fields.Float(string='CHF Rate', default=1.0, digits=(12, 5))

    @api.onchange('date','company_id','currency_id')
    def _onchange_date_company_currency(self):
        for statement in self:
            if statement.date and statement.company_id and statement.currency_id:

                if statement.currency_id == statement.company_id.currency_id:
                    base_statement_rate = 1
                else:
                    base_statement_rate = self.env['res.currency.rate'].search([
                        ('currency_id', '=', statement.currency_id.id),
                        ('name', '<=', statement.date),
                        ('company_id', '=', statement.company_id.id)
                        ], limit=1)

                    if base_statement_rate:
                        base_statement_rate = 1 / base_statement_rate.rate
                    else:
                        base_statement_rate = 1

                statement_rates = ['usd_currency_rate', 'eur_currency_rate', 'cny_currency_rate', 'hkd_currency_rate', 'aud_currency_rate', 'gbp_currency_rate', 'sgd_currency_rate', 'vnd_currency_rate', 'chf_currency_rate']
                
                for statement_rate in statement_rates:
                    currency_code = statement_rate.split('_')[0].upper()
                    currency_id = self.env['res.currency'].search([('name', '=', currency_code)], limit=1)

                    _logger.info(currency_id.name)

                    rate = self.env['res.currency.rate'].search([
                        ('currency_id', '=', currency_id.id),
                        ('name', '<=', statement.date),
                        ('company_id', '=', statement.company_id.id)
                        ], limit=1)

                    if currency_id == statement.currency_id:
                        rate = 1.0
                    elif statement.currency_id != statement.company_id.currency_id and currency_id == statement.company_id.currency_id:
                        rate = self.env['res.currency.rate'].search([
                            ('currency_id', '=', statement.currency_id.id),
                            ('name', '<=', statement.date),
                            ('company_id', '=', statement.company_id.id)
                            ], limit=1)
                        if rate:
                            rate = 1 / rate.rate

                    elif statement.currency_id != statement.company_id.currency_id:
                        rate = self.env['res.currency.rate'].search([
                            ('currency_id', '=', currency_id.id),
                            ('name', '<=', statement.date),
                            ('company_id', '=', statement.company_id.id)
                            ], limit=1)
                        if rate:
                            rate = rate.rate * base_statement_rate
                    else:
                        rate = rate.rate * base_statement_rate
                    

                    if rate:
                        statement.update({
                            statement_rate: rate
                        })

    @api.onchange('partner_ids')
    def _onchange_partner_ids(self):
        for statement in self:
            if statement.partner_id not in statement.partner_ids:
                statement.partner_id = None
            if len(statement.partner_ids) > 0 and not statement.partner_id:
                statement.partner_id = statement.partner_ids[0]
            
    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        for statement in self:
            # get first contact partner
            contact_id = None
            if statement.partner_id.is_company:
                contact_id = self.env['res.partner'].search([('parent_id', '=', statement.partner_id.id), ('type', '=', 'contact')], limit=1)
            
            if not contact_id:
                contact_id = statement.partner_id

            statement.partner_address = (contact_id.street or '') + ' ' + (contact_id.street2 or '') + ' ' + (contact_id.city or '') + ' ' + (contact_id.zip or '') + ' ' + (contact_id.country_id.name or '')
            statement.partner_contact = contact_id.name
            statement.partner_tel = contact_id.phone
            statement.partner_mail_address = contact_id.email
        
    move_ids = fields.One2many('account.move', 'partner_statement_id', readonly=True, copy=False)
    account_move_ids = fields.Many2many('account.move', 'account_partner_statement_move_rel', 'statement_id', 'move_id', string='Account Moves', copy=False)
    currency_id = fields.Many2one('res.currency', required=True, default=lambda self: self.env.company.currency_id)
    total_amount_currency  = fields.Monetary(compute='_compute_total_amount_currency', store=True)
    total_amount_usd  = fields.Monetary(compute='_compute_total_amount_usd', store=False)

    total_amount_currency_residual = fields.Monetary(compute='_compute_total_amount_currency', store=True)
    total_amount_usd_residual  = fields.Monetary(compute='_compute_total_amount_usd', store=False)


    # default company as company id defined in system params
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env['ir.config_parameter'].sudo().get_param('asi_freight.statement_company_id', 1) or 1)
    fiscal_position_id = fields.Many2one('account.fiscal.position', string='Fiscal Position')

    @api.onchange('company_id')
    def _onchange_company_id(self):
        for statement in self:
            fiscal_position_id = self.env['account.fiscal.position'].search([('company_id', '=', statement.company_id.id)], limit=1)
            if fiscal_position_id:
                statement.fiscal_position_id = fiscal_position_id

    def action_open_statement_move_wizard(self):
        return {
            'name': _('Add Statement Move'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.partner.statement.move.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_partner_statement_id': self.id,
                'default_partner_id': self.partner_id.id,
            }
        }

    def action_open_statement_remove_wizard(self):
        return {
            'name': _('Remove Statement Move'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.partner.statement.move.remove.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_partner_statement_id': self.id,
            }
        }
        

    def action_open_statement_keep_wizard(self):
        return {
            'name': _('Keep Statement Move'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.partner.statement.adjust.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_type': 'keep',
                'default_account_partner_statement_id': self.id,
            }
        }

    def action_open_statement_add_wizard(self):
        return {
            'name': _('Add Statement Move'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.partner.statement.adjust.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_type': 'add',
                'default_account_partner_statement_id': self.id,
            }
        }

    def action_open_update_fapiao_no_wizard(self):
        return {
            'name': _('Fapiao # Update'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.partner.statement.update.fapiao.no.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_type': 'add',
                'default_account_partner_statement_id': self.id,
            }
        }


    def action_draft(self):
        for statement in self:
            statement.status = 'draft'

    def action_to_approve(self):
        for statement in self:
            statement.status = 'to_approve'

    def action_approved(self):
        for statement in self:
            statement.status = 'approved'

    def action_payment_ready(self):
        for statement in self:
            statement.status = 'payment_ready'

            user_id = self.env['res.users'].sudo().search([('login', '=', 'igal.chreky@asi-logistics.asia')], limit=1).id
            activity_id = self.env['mail.activity'].sudo().create({
                'activity_type_id': 4,
                'note': 'Payment Ready',
                'res_id': statement.id,
                'res_model_id': self.env['ir.model']._get('account.partner.statement').id,
                'user_id': user_id,
                'date_deadline': datetime.datetime.now()
            })

    def action_done(self):
        for statement in self:
            statement.status = 'done'

    def convert_move_in_statement_currency_with_manual_rates(self, move):
        #first convert in statement company currency
        if move.currency_id == self.currency_id:
            move_amount_company_currency = move.amount_residual
        else:
           # convert using one of the above rate if matching
            if move.currency_id.name == 'USD':
                move_amount_company_currency = move.amount_residual / self.usd_currency_rate
            elif move.currency_id.name == 'EUR':
                move_amount_company_currency = move.amount_residual / self.eur_currency_rate
            elif move.currency_id.name == 'CNY':
                move_amount_company_currency = move.amount_residual / self.cny_currency_rate
            elif move.currency_id.name == 'HKD':
                move_amount_company_currency = move.amount_residual / self.hkd_currency_rate
            elif move.currency_id.name == 'AUD':
                move_amount_company_currency = move.amount_residual / self.aud_currency_rate
            elif move.currency_id.name == 'GBP':
                move_amount_company_currency = move.amount_residual / self.gbp_currency_rate
            elif move.currency_id.name == 'SGD':
                move_amount_company_currency = move.amount_residual / self.sgd_currency_rate
            elif move.currency_id.name == 'VND':
                move_amount_company_currency = move.amount_residual / self.vnd_currency_rate
            elif move.currency_id.name == 'CHF':
                move_amount_company_currency = move.amount_residual / self.chf_currency_rate

        # if move is negative, keep it negative
        if move.amount_total_in_usd_signed < 0:
            sign = -1
        else:
            sign = 1

        return move_amount_company_currency * sign

    @api.depends('account_move_ids', 'account_move_ids.partner_statement_id', 'move_ids', 'move_ids.partner_statement_id', 'usd_currency_rate', 'eur_currency_rate', 'cny_currency_rate', 'hkd_currency_rate', 'aud_currency_rate', 'gbp_currency_rate', 'sgd_currency_rate', 'vnd_currency_rate', 'chf_currency_rate')
    def _compute_total_amount_currency(self):
        for statement in self:
            total_amount_currency = 0
            total_amount_currency_residual = 0
            for move in statement.account_move_ids:
                #first convert in statement currency
                move_amount_company_currency = move.currency_id._convert(move.amount_total, statement.currency_id, statement.company_id, statement.date)
                
                '''
                usd_currency_rate = fields.Float(string='USD Rate', default=1.0, digits=(12, 5))
                eur_currency_rate = fields.Float(string='EUR Rate', default=1.0, digits=(12, 5))
                cny_currency_rate = fields.Float(string='CNY Rate', default=1.0, digits=(12, 5))
                hkd_currency_rate = fields.Float(string='HKD Rate', default=1.0, digits=(12, 5))
                aud_currency_rate = fields.Float(string='AUD Rate', default=1.0, digits=(12, 5))
                gbp_currency_rate = fields.Float(string='GBP Rate', default=1.0, digits=(12, 5))
                sgd_currency_rate = fields.Float(string='SGD Rate', default=1.0, digits=(12, 5))
                vnd_currency_rate = fields.Float(string='VND Rate', default=1.0, digits=(12, 5))
                chf_currency_rate = fields.Float(string='CHF Rate', default=1.0, digits=(12, 5))
                '''
                #convert using one of the above rate if matching
                if move.currency_id.name == 'USD':
                    move_amount_statement_currency = move.amount_total / statement.usd_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.usd_currency_rate
                elif move.currency_id.name == 'EUR':
                    move_amount_statement_currency = move.amount_total / statement.eur_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.eur_currency_rate
                elif move.currency_id.name == 'CNY':
                    move_amount_statement_currency = move.amount_total / statement.cny_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.cny_currency_rate
                elif move.currency_id.name == 'HKD':
                    move_amount_statement_currency = move.amount_total / statement.hkd_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.hkd_currency_rate
                elif move.currency_id.name == 'AUD':
                    move_amount_statement_currency = move.amount_total / statement.aud_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.aud_currency_rate
                elif move.currency_id.name == 'GBP':
                    move_amount_statement_currency = move.amount_total / statement.gbp_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.gbp_currency_rate
                elif move.currency_id.name == 'SGD':
                    move_amount_statement_currency = move.amount_total / statement.sgd_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.sgd_currency_rate
                elif move.currency_id.name == 'VND':
                    move_amount_statement_currency = move.amount_total / statement.vnd_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.vnd_currency_rate
                elif move.currency_id.name == 'CHF':
                    move_amount_statement_currency = move.amount_total / statement.chf_currency_rate
                    move_amount_statement_currency_residual = move.amount_residual / statement.chf_currency_rate
                else:
                    move_amount_statement_currency = move.amount_total
                    move_amount_statement_currency_residual = move.amount_residual
                    
                if move.amount_total_in_usd_signed < 0:
                    sign = -1
                else:
                    sign = 1

                total_amount_currency += move_amount_statement_currency * sign
                total_amount_currency_residual += move_amount_statement_currency_residual * sign

            statement.total_amount_currency = total_amount_currency
            statement.total_amount_currency_residual = total_amount_currency_residual

    @api.depends('move_ids', 'move_ids.partner_statement_id', 'usd_currency_rate', 'eur_currency_rate', 'cny_currency_rate', 'hkd_currency_rate', 'aud_currency_rate', 'gbp_currency_rate', 'sgd_currency_rate', 'vnd_currency_rate', 'chf_currency_rate')
    def _compute_total_amount_usd(self):
        for statement in self:
            total_amount_usd = 0
            total_amount_usd_residual = 0
            for move in statement.account_move_ids:
                #first convert in statement currency
                move_amount_usd = move.amount_total_in_usd_signed
                total_amount_usd += move_amount_usd
                move_amount_usd_residual = move.amount_residual_in_usd_signed
                total_amount_usd_residual += move_amount_usd_residual
            statement.total_amount_usd = total_amount_usd
            statement.total_amount_usd_residual = total_amount_usd_residual
    
    def action_post_draft_bill(self):
        for statement in self:
            for move in statement.move_ids:
                if not move.invoice_date:
                    move.invoice_date = statement.bill_post_date
                if move.move_type in ['in_invoice']:
                    if not move.fapiao and statement.bill_fapiao_number:
                        move.fapiao = statement.bill_fapiao_number
                if move.state == 'draft':
                    move.action_post()