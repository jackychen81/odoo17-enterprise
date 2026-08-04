# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class AccountPartnerStatementMoveRemoveWizard(models.TransientModel):
    _name = "account.partner.statement.move.remove.wizard"
    _description = "Account Partner Statement Move Remove Wizard"

    account_partner_statement_id = fields.Many2one('account.partner.statement', required=True)
    available_move_ids = fields.Many2many('account.move', related='account_partner_statement_id.account_move_ids')
    remove_move_ids = fields.Many2many('account.move', domain="[('can_be_added_to_statement', '=', True),'|',('partner_id.parent_id', 'in', partner_ids), ('partner_id', 'in', partner_ids), ('move_type', 'in', ['in_invoice', 'out_invoice', 'in_refund', 'out_refund'])]")

    def action_remove_moves(self):
        for wizard in self:
            if wizard.remove_move_ids and wizard.account_partner_statement_id:
                for move in wizard.remove_move_ids:
                    wizard.account_partner_statement_id.account_move_ids = ([(3, move.id)])
                    move.partner_statement_id = None