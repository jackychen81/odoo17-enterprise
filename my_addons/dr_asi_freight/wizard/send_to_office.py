# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class SendToOfficeWizard(models.TransientModel):

    _name = "send.to.office.wizard"
    _description = "Send To Office"

    operation_id = fields.Many2one('freight.operation', string='Operation')
    partner_company_id = fields.Many2one('res.partner', string='To Company', domain=[('is_db_company_partner', '=', True)], required=True)
    job_no = fields.Char(related='operation_id.name')

    def send_to_office(self):
        for wizard in self:
            if wizard.operation_id and wizard.partner_company_id:
                # check if a company exists with partner_company_id as the partner_id, use sudo to bypass access rights and find all companies
                company_id = self.env['res.company'].sudo().search([('partner_id', '=', wizard.partner_company_id.id)], limit=1)
                if not company_id:
                    raise UserError('No company found for this partner')

                direction = 'export'
                if wizard.operation_id.direction == 'export':
                    direction = 'import'
                if wizard.operation_id.direction == 'import':
                    direction = 'export'

                send_operation_id = wizard.operation_id.sudo().copy({'company_id': company_id.id, 'from_company_id': wizard.operation_id.company_id.id, 'from_job_no': wizard.job_no, 'direction': direction })

                send_operation_id._copy_basic_info_from_operation(wizard.operation_id)

                send_operation_id.sudo().update({
                    'customer_service_user_id': None,
                    'operation_user_id': None
                })

                message_id = self.env['mail.message'].sudo().create({
                    'body': 'Job has been created on %s with Job# %s' % (company_id.sudo().name, send_operation_id.sudo().name),
                    'model': 'freight.operation',
                    'res_id': wizard.operation_id.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

                message_id = self.env['mail.message'].sudo().create({
                    'body': 'Job has been created from %s with Job# %s' % (wizard.operation_id.company_id.name, wizard.operation_id.name),
                    'model': 'freight.operation',
                    'res_id': send_operation_id.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

                for ar_charge in wizard.operation_id.ar_ids:
                    if ar_charge.partner_id == company_id.sudo().partner_id:
                        # create ap_charge
                        operation_charge = self.env['freight.operation.charge'].create({
                            'direction': 'out',
                            'shipment_id': send_operation_id.id,
                            'product_id': ar_charge.product_id.id,
                            'description': ar_charge.description,
                            'partner_id': wizard.operation_id.company_id.partner_id.id,
                            'quantity': ar_charge.quantity,
                            'product_uom_id': ar_charge.product_uom_id.id,
                            'amount': ar_charge.amount,
                            'amount_currency_id': ar_charge.amount_currency_id.id,
                        })

                for ap_charge in wizard.operation_id.ap_ids:
                    if ap_charge.partner_id == company_id.sudo().partner_id:
                        # create ar_charge
                        operation_charge = self.env['freight.operation.charge'].create({
                            'direction': 'in',
                            'shipment_id': send_operation_id.id,
                            'product_id': ap_charge.product_id.id,
                            'description': ap_charge.description,
                            'partner_id': wizard.operation_id.company_id.partner_id.id,
                            'quantity': ap_charge.quantity,
                            'product_uom_id': ap_charge.product_uom_id.id,
                            'amount': ap_charge.amount,
                            'amount_currency_id': ap_charge.amount_currency_id.id,
                        })

            return {'type': 'ir.actions.act_window_close'}
            