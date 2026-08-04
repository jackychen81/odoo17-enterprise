# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class InvoiceChargeWizard(models.TransientModel):

    _name = "invoice.charge.wizard"
    _description = "Invoice Charge"

    operation_id = fields.Many2one('freight.operation', string='Master Operation')
    direction = fields.Selection([('in', 'In'), ('out', 'Out')], string='Direction')
    type = fields.Selection([('create', 'Create'), ('assign', 'Assign')], default='create', string='Type')
    ar_type = fields.Selection([('invoice', 'Customer Invoice'), ('credit_note', 'Customer Credit Note')], default='invoice')
    ap_type = fields.Selection([('bill', 'Vendor Bill'), ('vendor_refund', 'Vendor Refund')], default='bill')
    account_move_id = fields.Many2one('account.move', string='Invoice')
    available_charge_ids = fields.Many2many('freight.operation.charge', string='Available Charge', compute='_compute_available_charge_ids')
    charge_ids = fields.Many2many('freight.operation.charge')
    company_id = fields.Many2one('res.company', related='operation_id.company_id')
    
    #Create a new field for salesperson_id to replace invoice_user_id in the invoice charge wizard model.
    #salesperson_id = fields.Many2one('res.partner', string='Sales Person', related='operation_id.salesperson_id')
    #使用以上字段用related='operation_id.salesperson_id'关联起来代替下面字段定义，不用在wizard中单独选择销售员，直接使用operation_id中的销售员id
    salesperson_id = fields.Many2one('res.partner', string='Sales Person')

    @api.onchange('operation_id', 'direction')
    def _compute_available_charge_ids(self):
        for wizard in self:
            wizard.available_charge_ids = []
            if wizard.direction == 'out':
                wizard.available_charge_ids = wizard.operation_id.ap_ids.filtered(lambda charge: not charge.invoice_line_id and charge.partner_id)
            if wizard.direction == 'in':
                wizard.available_charge_ids = wizard.operation_id.ar_ids.filtered(lambda charge: not charge.invoice_line_id and charge.partner_id)

    def invoice_charge(self):
        for wizard in self:
            # create invoice
            sign = 1
            if wizard.direction == 'in':
                move_type = 'out_invoice'
                if wizard.ar_type == 'invoice':
                    move_type = 'out_invoice'
                if wizard.ar_type == 'credit_note':
                    move_type = 'out_refund'
                    sign = -1

            if wizard.direction == 'out':
                move_type = 'in_invoice'
                if wizard.ap_type == 'bill':
                    move_type = 'in_invoice'
                if wizard.ap_type == 'vendor_refund':
                    move_type = 'in_refund'
                    sign = -1


            partner_id = None
            for charge in wizard.charge_ids:
                if not partner_id:
                    partner_id = charge.partner_id.id
                if partner_id != charge.partner_id.id:
                    raise UserError(_('You cannot invoice charges with different partners'))

            currency_id = None
            for charge in wizard.charge_ids:
                if not charge.amount_currency_id:
                    raise UserError(_('You cannot invoice charges without a currency'))
                if not currency_id:
                    currency_id = charge.amount_currency_id.id
                if currency_id != charge.amount_currency_id.id:
                    raise UserError(_('You cannot invoice charges with different currencies'))

            if not partner_id:
                raise UserError(_('You cannot invoice charges without a partner'))

            if wizard.type == 'create':
                invoice_lines = []
                for charge in wizard.charge_ids:
                    if charge.product_id.property_account_income_id.id:
                        account = charge.product_id.property_account_income_id.id
                    elif charge.product_id.categ_id.property_account_income_categ_id.id:
                        account = charge.product_id.categ_id.property_account_income_categ_id.id
                    invoice_lines.append((0,0, {
                        'name': charge.description,
                        'account_id': account,
                        'operation_charge_id': charge.id,
                        'quantity': charge.quantity,
                        'price_unit': charge.amount * sign,
                        'product_id': charge.product_id.id,
                        'price_subtotal': charge.amount,
                        'tax_ids': charge.tax_ids.ids,
                        'product_uom_id': charge.product_uom_id.id
                    }))

                invoice = self.env['account.move'].sudo().create({
                    'partner_id': partner_id,
                    'move_type': move_type,
                    'invoice_line_ids': invoice_lines,
                    'currency_id': currency_id,
                    'freight_operation_id': wizard.operation_id.id,
                    'company_id': wizard.operation_id.company_id.id,
                    # Add salesperson_id into created Invoice form
                    'salesperson_id': wizard.salesperson_id.id,
                })

                message = None
                if invoice.move_type == 'out_invoice':
                    message = 'Invoice '+invoice.name+' created'
                if invoice.move_type == 'in_invoice':
                    message = 'Bill '+invoice.name+' created'

                if message:
                    self.env['freight.operation.history'].sudo().create({
                        'operation_id': charge.shipment_id.id,
                        'change_time': fields.Datetime.now(),
                        'name': message,
                        'user_id': self.env.uid,
                    })
                
                for invoice_line in invoice.invoice_line_ids:
                    if invoice_line.operation_charge_id:
                        invoice_line.operation_charge_id.write({'invoice_line_id': invoice_line.id})
                    invoice_line.sudo().compute_account_id()

            if wizard.type == 'assign':
                invoice = wizard.account_move_id
                if invoice.partner_id.id != partner_id:
                    raise UserError(_('You cannot assign charges from different partners to this invoice'))

                if invoice.currency_id.id != currency_id:
                    raise UserError(_('You cannot assign charges from different currencies to this invoice'))

                tax_ids = None
                for invoice_line_id in invoice.invoice_line_ids:
                    tax_ids = invoice_line_id.tax_ids

                for charge in wizard.charge_ids:
                    if charge.tax_ids != tax_ids:
                        if not invoice.company_id.allow_charge_to_account_move_multiple_taxes:
                            raise UserError(_('You cannot assign charges with different tax rates on this invoice'))


                    if charge.product_id.property_account_income_id.id:
                        account = charge.product_id.property_account_income_id.id
                    elif charge.product_id.categ_id.property_account_income_categ_id.id:
                        account = charge.product_id.categ_id.property_account_income_categ_id.id

                    invoice.sudo().write({'invoice_line_ids': [(0,0, {
                        'name': charge.description,
                        'account_id': account,
                        'operation_charge_id': charge.id,
                        'quantity': charge.quantity,
                        'product_uom_id': charge.product_uom_id.id,
                        'price_unit': charge.amount * sign,
                        'product_id': charge.product_id.id,
                        'price_subtotal': charge.amount,
                        'tax_ids': charge.tax_ids.ids,
                    })]})

                for invoice_line in invoice.invoice_line_ids:
                    if invoice_line.operation_charge_id:
                        invoice_line.operation_charge_id.write({'invoice_line_id': invoice_line.id})
                    invoice_line.sudo().compute_account_id()
                    
            return {'type': 'ir.actions.act_window_close'}