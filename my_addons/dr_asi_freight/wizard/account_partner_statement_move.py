# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class AccountPartnerStatementMoveWizard(models.TransientModel):
    _name = "account.partner.statement.move.wizard"
    _description = "Account Partner Statement Move Wizard"

    account_partner_statement_id = fields.Many2one('account.partner.statement', required=True)
    partner_id = fields.Many2one('res.partner', related='account_partner_statement_id.partner_id', store=True)
    partner_ids = fields.Many2many('res.partner', related='account_partner_statement_id.partner_ids')
    add_move_ids = fields.Many2many('account.move', domain="[('amount_residual', '!=', 0),('can_be_added_to_statement', '=', True),'|','|','|', ('line_ids.partner_id.parent_id', 'in', partner_ids), ('line_ids.partner_id', 'in', partner_ids), ('partner_id.parent_id', 'in', partner_ids), ('partner_id', 'in', partner_ids), ('move_type', 'in', ['in_invoice', 'out_invoice', 'in_refund', 'out_refund', 'entry'])]")

    def action_add_moves(self):
        for wizard in self:
            if wizard.add_move_ids and wizard.account_partner_statement_id:
                for move in wizard.add_move_ids:
                    wizard.account_partner_statement_id.account_move_ids = ([(4, move.id)])
                    move.partner_statement_id = wizard.account_partner_statement_id.id