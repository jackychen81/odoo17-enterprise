# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class AccountPayableApprovalMoveWizard(models.TransientModel):
    _name = "account.payable.approval.move.wizard"
    _description = "Account Payable Approval Move Wizard"

    account_payable_approval_id = fields.Many2one('account.payable.approval', required=True)
    partner_id = fields.Many2one('res.partner', related='account_payable_approval_id.partner_id', store=True)
    partner_ids = fields.Many2many('res.partner', related='account_payable_approval_id.partner_ids')
    add_move_ids = fields.Many2many('account.move', domain="[('partner_id', 'in', partner_ids), ('payable_approval_id', '=', False)]")

    def action_add_moves(self):
        for wizard in self:
            if wizard.add_move_ids and wizard.account_payable_approval_id:
                for move in wizard.add_move_ids:
                    move.payable_approval_id = wizard.account_payable_approval_id.id
                wizard.account_payable_approval_id._onchange_company_currency_partner()