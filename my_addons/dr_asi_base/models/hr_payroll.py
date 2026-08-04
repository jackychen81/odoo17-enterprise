# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
import logging
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    cost_center = fields.Selection(string='Cost Center', related='employee_id.cost_center', store=True)
    is_movers = fields.Boolean()
    last_move_id_update = fields.Datetime(string='Last Move ID Update', compute='_compute_last_move_id_update', store=True)

    @api.depends('move_id', 'move_id.state', 'cost_center')
    def _compute_last_move_id_update(self):
        for payslip in self:
            payslip.last_move_id_update = fields.Datetime.now()
            if payslip.move_id and payslip.move_id.state == 'draft':
                payslip.move_id.cost_center = payslip.cost_center

    def action_payslip_cancel(self):
        if (not self.env.user._is_system() and not self.env.user.has_group('hr_payroll.group_hr_payroll_manager')) and self.filtered(lambda slip: slip.state == 'done'):
            raise UserError(_("Cannot cancel a payslip that is done."))
        self.write({'state': 'cancel'})
        self.mapped('payslip_run_id').action_close()

    def action_payslip_done(self):
        current_cost_center = None
        for payslip in self:
            if not current_cost_center:
                current_cost_center = payslip.cost_center
            if not current_cost_center:
                raise UserError(_("Cost Center is required for Payslip."))
            if current_cost_center and current_cost_center != payslip.cost_center:
                raise UserError(_("Only one cost center per Payslip batch."))
        
        return super().action_payslip_done()

class HrPayslipInput(models.Model):
    _inherit = 'hr.payslip.input'

    manual_company_cost = fields.Float()