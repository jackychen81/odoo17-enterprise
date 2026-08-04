# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class AddHouseConsoWizard(models.TransientModel):

    _name = "add.house.conso.wizard"
    _description = "Add House Conso"

    master_operation_id = fields.Many2one('freight.operation', string='Master Operation')
    freight_package_id = fields.Many2one('freight.package.line', string='Freight Package')
    available_conso_lines = fields.One2many('freight.item.line', string='Available Conso Lines', compute='_compute_available_conso_lines')
    conso_line_to_add_ids = fields.Many2many('freight.item.line', string='Conso Lines to Add')

    @api.onchange('master_operation_id')
    def _compute_available_conso_lines(self):
        for wizard in self:
            wizard.available_conso_lines = wizard.master_operation_id.house_bill_ids.freight_operation_item_lines_house.filtered(lambda x: not x.master_item_line_package_id)

    def add_conso_lines(self):
        for wizard in self:
            for conso_line_to_add_id in wizard.conso_line_to_add_ids:
                # search if a conso line already exist, if not create it
                conso_line = self.env['freight.item.line'].search([
                    ('house_operation_id', '=', conso_line_to_add_id.operation_id.id),
                    ('house_item_line_id', '=', conso_line_to_add_id.id),
                    ('master_package_id', '=', None)
                ], limit=1)
                if conso_line:
                    conso_line.update({
                        'package_line_id': wizard.freight_package_id.id,
                        'name': conso_line_to_add_id.name,
                        'gross_weight': conso_line_to_add_id.gross_weight,
                        'volume': conso_line_to_add_id.volume,
                        'qty': conso_line_to_add_id.qty,
                        'package': conso_line_to_add_id.package.id,
                        'hs_code': conso_line_to_add_id.hs_code,
                        'marks': conso_line_to_add_id.marks,
                        'master_package_id': wizard.freight_package_id.id,
                    })

                else:
                    self.env['freight.item.line'].create({
                        'package_line_id': wizard.freight_package_id.id,
                        'house_operation_id': conso_line_to_add_id.operation_id.id,
                        'house_item_line_id': conso_line_to_add_id.id,
                        'master_package_id': wizard.freight_package_id.id,
                        'name': conso_line_to_add_id.name,
                        'gross_weight': conso_line_to_add_id.gross_weight,
                        'volume': conso_line_to_add_id.volume,
                        'qty': conso_line_to_add_id.qty,
                        'package': conso_line_to_add_id.package.id,
                        'hs_code': conso_line_to_add_id.hs_code,
                        'marks': conso_line_to_add_id.marks,
                    })
            return {'type': 'ir.actions.act_window_close'}
