# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class JobBatchStatusUpdateWizard(models.TransientModel):
    _name = "job.batch.status.update.wizard"
    _description = "Job Batch Status Update Wizard"

    freight_operation_ids = fields.Many2many('freight.operation', string="Jobs")
    type = fields.Selection([('operation', 'Operation'), ('accounting', 'Accounting')], string='Type', required=True)
    operation_status = fields.Selection([('confirmed', 'Confirmed'), ('audit', 'Audit')], string='Operation Status', default='audit', copy=False)
    accounting_status = fields.Selection([('audit', 'Audit'), ('completed', 'Complete')], string='Accounting Status', default='audit', copy=False)
    local_accounting_date = fields.Date()


    def job_batch_update(self):
        for wizard in self:
            # check if current user is in group 'Freight Operations Manager'
            if wizard.type == 'operation' and wizard.operation_status and not self.env.user.has_group('dr_asi_freight.freight_manager'):
                raise UserError(_("Only users in the group 'Freight Operations Manager' can update job batch status."))
            if wizard.type == 'operation' and wizard.freight_operation_ids and wizard.operation_status:
                if wizard.operation_status == 'confirmed':
                    for operation in wizard.freight_operation_ids:
                        if operation.operation_status != 'audit':
                            raise UserError(_("Only audit operations can be reset to confirmed."))
                        operation.with_context(bypass_operation_status=True).operation_status = 'confirmed'
                if wizard.operation_status == 'audit':
                    wizard.freight_operation_ids.check_audit_fields()
                    for operation in wizard.freight_operation_ids:
                        if operation.operation_status not in ['ready', 'confirmed']:
                            raise UserError(_("Only ready and confirmed operations can be set to audit."))

                        can_audit = True
                        for ar in operation.ar_ids:
                            if not ar.invoice_id or ar.invoice_id.state != 'posted':
                                can_audit = False
                            if not can_audit:
                                raise UserError('Please first invoice all AR and make sure they are posted')
                                
                        operation.operation_ready_to_audit = False
                        operation.operation_status = 'audit'

            if wizard.type == 'accounting' and not self.env.user.has_group('dr_asi_freight.freight_finance_manager'):
                raise UserError(_("Only users in the group 'Finance Manager' can update job batch status."))

            if wizard.type == 'accounting' and wizard.freight_operation_ids and wizard.accounting_status:
                if wizard.accounting_status == 'audit':
                    for operation in wizard.freight_operation_ids:
                        if operation.operation_status != 'completed':
                            raise UserError(_("Only completed operations can be reset to audit."))
                        operation.with_context(bypass_operation_status=True).operation_status = 'audit'
                if wizard.accounting_status == 'completed':
                    for operation in wizard.freight_operation_ids:
                        if operation.operation_status != 'audit':
                            raise UserError(_("Only audit operations can be set to completed."))
                        operation.with_context(bypass_operation_status=True).operation_status = 'completed'

            if wizard.type == 'accounting' and wizard.freight_operation_ids and wizard.local_accounting_date:
                for invoice in wizard.freight_operation_ids.invoice_ids: 
                    if not invoice.local_accounting_date:
                        invoice.local_accounting_date = wizard.local_accounting_date
                for bill in wizard.freight_operation_ids.bill_ids:
                    if not bill.local_accounting_date:
                        bill.local_accounting_date = wizard.local_accounting_date


