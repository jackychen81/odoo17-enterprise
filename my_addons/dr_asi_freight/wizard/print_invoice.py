# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
from odoo.http import request
 
_logger = logging.getLogger(__name__)

class PrintInvoiceWizard(models.TransientModel):

    _name = "print.invoice.wizard"
    _description = "Print Invoice Wizard"

    account_move_ids = fields.Many2many('account.move', string='Invoices')
    fiscal_position_id = fields.Many2one('account.fiscal.position', string='Fiscal Position')

    def print_invoice(self):
        for wizard in self:
            _logger.info('==PRINT INVOICE==')

            datas = {
                'fiscal_position_id': wizard.fiscal_position_id.id,
            }

            return self.env.ref('account.account_invoices').with_context(fiscal_position_id_note=wizard.fiscal_position_id.note).report_action(wizard.account_move_ids)


