# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class AccountPartnerStatementAdjustWizard(models.TransientModel):
    _name = "account.partner.statement.adjust.wizard"
    _description = "Account Partner Statement Adjust Wizard"

    type = fields.Selection(selection=[
        ('add', 'Add'),
        ('keep', 'Keep'),
    ], default='add')
    account_partner_statement_id = fields.Many2one('account.partner.statement', required=True)
    move_ids_text = fields.Text()

    def action_adjust_moves(self):
        for wizard in self:
            if wizard.move_ids_text and wizard.account_partner_statement_id:
                #split move_ids_text by line and make a array of name
                move_ids = wizard.move_ids_text.split('\n')
                
                if wizard.type == 'keep':
                    for move_id in wizard.account_partner_statement_id.move_ids:
                        if move_id.name not in move_ids:
                            move_id.partner_statement_id = False

                    for move_id in wizard.account_partner_statement_id.account_move_ids:
                        if move_id.name not in move_ids:
                            wizard.account_partner_statement_id.account_move_ids = [(3, move_id.id)]

                if wizard.type == 'add':
                    # search if move id exist, if yes add it to the list
                    for move_id in move_ids:
                        move = self.env['account.move'].search([('partner_statement_id', 'in', [None, wizard.account_partner_statement_id.id]), ('name', '=', move_id), ('partner_id', 'in', wizard.account_partner_statement_id.partner_ids.ids)], limit=1)
                        if move:
                            if move.partner_statement_id and move.partner_statement_id != wizard.account_partner_statement_id:
                                pass
                                #raise UserError('move %s already in statement %s' % (move_id, move.partner_statement_id.name))
                            else:
                                move.partner_statement_id = wizard.account_partner_statement_id
                        else:
                            pass
                            #raise UserError(_('Move ID %s not found') % move_id) 
                        
                        move = self.env['account.move'].search([('name', '=', move_id), ('partner_id', 'in', wizard.account_partner_statement_id.partner_ids.ids)], limit=1)
                        if move:
                            wizard.account_partner_statement_id.account_move_ids = [(4, move.id)]
