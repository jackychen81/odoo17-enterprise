# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class SplitJobWizard(models.TransientModel):

    _name = "split.job.wizard"
    _description = "Split Job"

    operation_id = fields.Many2one('freight.operation', string='Split Operation')
  
    def split_job(self):
        for wizard in self:
            wizard.operation_id.split_count = wizard.operation_id.split_count + 1
            split_job_id = wizard.operation_id.copy()
            split_job_id.name = wizard.operation_id.name + '/' + str(wizard.operation_id.split_count)
            split_job_id.split_from_operation_id = wizard.operation_id

            split_job_id._copy_basic_info_booking_from_operation(wizard.operation_id)
            '''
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
            '''
            message_id = self.env['mail.message'].create({
                'body': 'Job has been split to Job# %s' % (split_job_id.name),
                'model': 'freight.operation',
                'res_id': wizard.operation_id.id,
                'message_type': 'comment',
                'subtype_id': self.env.ref('mail.mt_comment').id,
            })

            message_id = self.env['mail.message'].create({
                'body': 'Job has been created from %s with Job# %s' % (wizard.operation_id.name, split_job_id.name),
                'model': 'freight.operation',
                'res_id': split_job_id.id,
                'message_type': 'comment',
                'subtype_id': self.env.ref('mail.mt_comment').id,
            })

            # go to the new job created
            return {
                'name': _('Operation'),
                'view_mode': 'form',
                'res_model': 'freight.operation',
                'type': 'ir.actions.act_window',
                'res_id': split_job_id.id,
                'context': self.env.context,
            }


