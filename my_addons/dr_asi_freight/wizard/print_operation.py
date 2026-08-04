# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
from odoo.http import request
 
_logger = logging.getLogger(__name__)

class PrintOperationWizard(models.TransientModel):

    _name = "print.operation.wizard"
    _description = "Print Operation Wizard"

    operation_id = fields.Many2one('freight.operation', string='Master Operation')
    operation_transport = fields.Selection(related='operation_id.transport')
    print_type = fields.Selection([
        ('draft', 'Draft'),
        ('original', 'Original'),
        ('copy', 'Copy'),
        ('surrender', 'Surrender'),
    ],
    default='draft',
    required=True)
    is_surrender = fields.Boolean('Surrender')
    is_onboard = fields.Boolean('On Board')
    is_signature = fields.Boolean('Sign')
    is_telex = fields.Boolean('Telex Release')

    tableclass = fields.Char(compute='_compute_tableclass')

    @api.onchange('print_type')
    def _compute_tableclass(self):
        for wizard in self:
            tableclass = 'blablbal'
            if wizard.print_type == 'draft':
                tableclass = 'draft_stamp'
            if wizard.print_type == 'original':
                tableclass = 'original_stamp'
            if wizard.print_type == 'copy':
                tableclass = 'copy_stamp'
            if wizard.print_type == 'surrender':
                tableclass = 'surrendered_stamp'
            wizard.tableclass = tableclass

    def print_operation(self):
        for wizard in self:
            _logger.info('==PRINT OPERATION==')
            #operation_ids = self.env['freight.operation'].browse([wizard.operation_id.id])
            report_name = 'dr_asi_freight.print_operation'

            if wizard.print_type == 'surrender' and not wizard.operation_id.surrendered:
                raise UserError(_('This operation is not surrendered yet'))

            if wizard.print_type == 'surrender' and wizard.operation_id.surrendered:
                wizard.with_context(bypass_operation_status=True).operation_id.write({'no_of_bl': '0'})

            if wizard.print_type == 'original' and not wizard.operation_id.surrendered:
                wizard.with_context(bypass_operation_status=True).operation_id.write({'no_of_bl': 'THREE'})

            datas = {
                'is_surrender': wizard.print_type == 'surrender',
                'is_onboard': wizard.is_onboard,
                'is_signature': wizard.is_signature
            }

            if wizard.operation_id.transport == 'air':
                return self.env.ref('dr_asi_freight.print_operation_wizard_report_hidpi').report_action(wizard)

            if wizard.operation_id.transport in ['ocean','rail','truck']:
                return self.env.ref('dr_asi_freight.print_operation_wizard_report').report_action(wizard)


