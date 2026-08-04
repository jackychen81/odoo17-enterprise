# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class AccountPartnerStatementUpdateFapiaoNoWizard(models.TransientModel):
    _name = "account.partner.statement.update.fapiao.no.wizard"
    _description = "Account Partner Statement Update Fapiao No Wizard"

    account_partner_statement_id = fields.Many2one('account.partner.statement', required=True)
    fapiao_no = fields.Char(string='Fapiao #')
    force_update = fields.Boolean(string='Force Update')
    available_move_ids = fields.Many2many('account.move', related='account_partner_statement_id.account_move_ids')
    update_move_ids = fields.Many2many('account.move', relation='partner_statement_update_fapiao_wizard_rel', domain="[('id', 'in', available_move_ids.ids), ('partner_statement_id', '!=', account_partner_statement_id)]")

    def action_update_fapiao_no(self):
        for wizard in self:
            if wizard.update_move_ids and wizard.fapiao_no:
                for move_id in wizard.update_move_ids:
                    if wizard.force_update or not move_id.fapiao:
                        move_id.fapiao = wizard.fapiao_no
                        move_id.partner_statement_id = wizard.account_partner_statement_id.id
                    else:
                        raise UserError(_('Fapiao # already exists for %s') % move_id.name)