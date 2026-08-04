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
    direction = fields.Selection([('in', 'In'), ('out', 'Out')], string='Direction')

    available_charge_plan_ids = fields.One2many('freight.charge.plan', string='Available Charge Plan', compute='_compute_available_charge_plan_ids')
    plan_to_add_id = fields.Many2one('freight.charge.plan', string='Charge Plan to Add')

    @api.onchange('direction')
    def _compute_available_charge_plan_ids(self):
        for wizard in self:
            wizard.available_charge_plan_ids = self.env['freight.charge.plan'].search([('direction', '=', wizard.direction)])
            

    def add_charge_plan(self):
        for wizard in self:
            for charge in wizard.plan_to_add_id.item_ids:
                self.env['freight.operation.charge'].create({
                    'direction': wizard.direction,
                    'shipment_id': wizard.operation_id.id,
                    'product_id': charge.product_id.id,
                    'description': charge.description,
                    'partner_id': charge.partner_id.id,
                    'tax_ids': charge.tax_ids.ids,
                    'quantity': charge.quantity,
                    'product_uom_id': charge.product_uom_id.id,
                    'amount': charge.amount,
                    'amount_currency_id': charge.amount_currency_id.id,
                })
            return {'type': 'ir.actions.act_window_close'}

