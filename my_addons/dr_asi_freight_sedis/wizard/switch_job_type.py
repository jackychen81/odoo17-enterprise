# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class SwitchJobTypeWizard(models.TransientModel):

    _name = "switch.job.type.wizard"
    _description = "Swith Job Type"

    operation_id = fields.Many2one('freight.operation', string='Split Operation')
    operation = fields.Selection(selection=[('direct', 'Direct'), ('house', 'House'), ('house_master', 'House+Master')], string='Job Type', required=True)
  
    def switch_job_type(self):
        for wizard in self:
            wizard.operation_id.split_count = wizard.operation_id.split_count + 1

            if wizard.operation_id.sedis_api_status in ['prealert_sent']:
                raise UserError('You cannot change the job type of a job once the prealert has been sent with Sedis API')

            if wizard.operation == wizard.operation_id.operation:
                raise UserError('Need to chose a different job type than the current one')

            if wizard.operation == 'master':
                raise UserError('Can only change job of types: direct / house / house + master')

            #get wizard.operation full name, not the selection code
            operation_type = wizard.operation
            operation_type_name = operation_type

            wizard.operation_id.update({
                'operation': operation_type
            })

            message_id = self.env['mail.message'].create({
                'body': 'Job type has been changed to: %s' % (operation_type_name),
                'model': 'freight.operation',
                'res_id': wizard.operation_id.id,
                'message_type': 'comment',
                'subtype_id': self.env.ref('mail.mt_comment').id,
            })

            # close window
            return {'type': 'ir.actions.act_window_close'}
