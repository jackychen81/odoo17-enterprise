# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class AccountMoveSelectWizard(models.TransientModel):

    _name = "account.move.select.wizard"
    _description = "Account Move Select Wizard"

    text_select = fields.Text(string='Select Account Moves', required=True)

    def action_select_move(self):
        for wizard in self:
            if not wizard.text_select:
                raise UserError('Please enter the account moves to select')
            else:
                # split by new line
                account_moves = wizard.text_select.split('\n')
                account_move_ids = []
                for account_move in account_moves:
                    account_move = account_move.strip()
                    if account_move:
                        account_move_id = self.env['account.move'].search([('name', '=', account_move)], limit=1)
                        if account_move_id:
                            account_move_ids.append(account_move_id.id)
                        else:
                            raise UserError('Account Move %s not found' % account_move)

                if account_move_ids:
                    return {
                        'type': 'ir.actions.act_window',
                        'name': _('Selected Account Moves'),
                        'res_model': 'account.move',
                        'view_mode': 'tree,form',
                        'domain': [('id', 'in', account_move_ids)],
                        'context': "{'create': False}"
                    }
                else:
                    raise UserError('No account moves found')
                