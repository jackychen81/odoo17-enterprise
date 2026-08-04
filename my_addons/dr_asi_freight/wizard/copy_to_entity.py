# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class CopyToEntityWizard(models.TransientModel):

    _name = "copy.to.entity.wizard"
    _description = "Copy To Entity"

    operation_id = fields.Many2one('freight.operation', string='Operation')
    company_id = fields.Many2one('res.company', string='To Company')
    
    def copy_to_entity(self):
        for wizard in self:
            if wizard.operation_id and wizard.company_id:
                copy_operation_id = wizard.operation_id.sudo().copy({'company_id': wizard.company_id.id, 'from_company_id': wizard.operation_id.company_id.id})
                copy_operation_id.name = 'CC' + wizard.operation_id.name

                #look if there is an operation with the same name, if there is raise error:
                operation_with_same_name = self.env['freight.operation'].search([('name', '=', copy_operation_id.name), ('company_id', '=', copy_operation_id.company_id.id)])
                if len(operation_with_same_name) > 1:
                    raise UserError('There is already a job with the same name in the company %s' % (copy_operation_id.company_id.name))

                copy_operation_id._copy_basic_info_booking_from_operation(wizard.operation_id)

                message_id = self.env['mail.message'].create({
                    'body': 'Job has been sent to %s with Job# %s' % (wizard.company_id.name, copy_operation_id.name),
                    'model': 'freight.operation',
                    'res_id': wizard.operation_id.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

                message_id = self.env['mail.message'].create({
                    'body': 'Job has been created from %s with Job# %s' % (wizard.operation_id.company_id.name, wizard.operation_id.name),
                    'model': 'freight.operation',
                    'res_id': copy_operation_id.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

                for ar_charge in wizard.operation_id.ar_ids:
                    if ar_charge.partner_id == wizard.company_id.partner_id:
                        # create ap_charge for tax 0%
                        tax_0 = self.env['account.tax'].sudo().search([('company_id', '=', wizard.company_id.id), ('amount', '=', 0)])

                        operation_charge = self.env['freight.operation.charge'].sudo().create({
                            'direction': 'out',
                            'shipment_id': copy_operation_id.id,
                            'product_id': ar_charge.product_id.id,
                            'description': ar_charge.description,
                            'partner_id': wizard.operation_id.company_id.partner_id.id,
                            'quantity': ar_charge.quantity,
                            'product_uom_id': ar_charge.product_uom_id.id,
                            'amount': ar_charge.amount,
                            'amount_currency_id': ar_charge.amount_currency_id.id,
                        })

                for ap_charge in wizard.operation_id.ap_ids:
                    if ap_charge.partner_id == wizard.company_id.partner_id:
                        # create ar_charge
                        operation_charge = self.env['freight.operation.charge'].sudo().create({
                            'direction': 'in',
                            'shipment_id': copy_operation_id.id,
                            'product_id': ap_charge.product_id.id,
                            'description': ap_charge.description,
                            'partner_id': wizard.operation_id.company_id.partner_id.id,
                            'quantity': ap_charge.quantity,
                            'product_uom_id': ap_charge.product_uom_id.id,
                            'amount': ap_charge.amount,
                            'amount_currency_id': ap_charge.amount_currency_id.id,
                        })
                        
            return {'type': 'ir.actions.act_window_close'}
            