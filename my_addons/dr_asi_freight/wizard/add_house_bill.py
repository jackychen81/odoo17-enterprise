# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class AddHouseConsoWizard(models.TransientModel):

    _name = "add.house.bill.wizard"
    _description = "Add House Bill"

    master_bill_id = fields.Many2one('freight.operation', string='Master Operation')
    available_house_ids = fields.Many2many('freight.operation', string='Available House Bills', compute='_compute_available_house_ids')
    house_to_add_ids = fields.Many2many('freight.operation', string='House Bills to Add')

    @api.onchange('master_bill_id')
    def _compute_available_house_ids(self):
        for wizard in self:
            wizard.available_house_ids = self.env['freight.operation'].search([
                ('master_bill_id', '=', None),
                ('operation', '=', 'house'),
                ('transport', '=', wizard.master_bill_id.transport),
                ('company_id', '=', wizard.master_bill_id.company_id.id)
            ])

    def add_house_bills(self):
        for wizard in self:
            for house_to_add_id in wizard.house_to_add_ids:
                house_to_add_id.update({
                    'master_bill_id': wizard.master_bill_id.id,
                })
            return {'type': 'ir.actions.act_window_close'}

            