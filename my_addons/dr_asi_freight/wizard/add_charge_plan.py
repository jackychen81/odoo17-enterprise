# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class AddChargePlanWizard(models.TransientModel):

    _name = "add.charge.plan.wizard"
    _description = "Add Charge Plan"

    operation_id = fields.Many2one('freight.operation', string='Master Operation')
    company_id = fields.Many2one('res.company', related='operation_id.company_id', string='Company', readonly=True)
    direction = fields.Selection([('in', 'In'), ('out', 'Out')], string='Direction', required=True)
    available_charge_plan_ids = fields.One2many('freight.charge.plan', string='Available Charge Plan', compute='_compute_available_charge_plan_ids')
    plan_to_add_id = fields.Many2one('freight.charge.plan', string='Charge Plan to Add')
    partner_id = fields.Many2one('res.partner', string="Override Partner")
    use_chinese_name = fields.Boolean()

    @api.onchange('direction')
    def _compute_available_charge_plan_ids(self):
        for wizard in self:
            wizard.available_charge_plan_ids = self.env['freight.charge.plan'].search([
                ('direction', '=', wizard.direction),
                '|',
                ('company_ids', '=', False),
                ('company_ids', '=', wizard.operation_id.company_id.id),
            ])

    def add_charge_plan(self):
        for wizard in self:
            for charge in wizard.plan_to_add_id.item_ids:
                if wizard.partner_id:
                    partner_id = wizard.partner_id
                else:
                    partner_id = charge.partner_id

                tax_ids = []
                for tax_id in charge.tax_ids:
                    if tax_id.company_id == wizard.company_id:
                        tax_ids.append(tax_id.id)

                if not tax_ids:
                    if wizard.plan_to_add_id.direction == 'in':
                        tax_ids = self.env['account.tax'].search([('amount', '=', 0), ('type_tax_use', '=', 'sale'), ('company_id', '=', wizard.company_id.id)]).ids

                    if wizard.plan_to_add_id.direction == 'out':
                        tax_ids = self.env['account.tax'].search([('amount', '=', 0), ('type_tax_use', '=', 'purchase'), ('company_id', '=', wizard.company_id.id)]).ids

                operation_charge = self.env['freight.operation.charge'].create({
                    'direction': wizard.direction,
                    'shipment_id': wizard.operation_id.id,
                    'product_id': charge.product_id.id,
                    'description': charge.description,
                    'partner_id': partner_id.id,
                    'tax_ids': [(6, 0, tax_ids)],
                    'quantity': charge.quantity,
                    'product_uom_id': charge.product_uom_id.id,
                    'amount': charge.amount,
                    'amount_currency_id': charge.amount_currency_id.id,
                })
                operation_charge.onchange_product_uom_id()
                if wizard.use_chinese_name and charge.product_id.product_tmpl_id.chinese_name:
                    operation_charge.update({
                        'description': charge.product_id.product_tmpl_id.chinese_name
                    })
            return {'type': 'ir.actions.act_window_close'}



