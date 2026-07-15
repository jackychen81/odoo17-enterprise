# models/hr_attendance.py
from odoo import api, fields, models

class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    missing_request_ids = fields.One2many('attendance.missing.request', 'attendance_id', string='补签申请')
    has_missing_request = fields.Boolean(string='有补签申请', compute='_compute_has_missing_request')
    has_approved_missing_request = fields.Boolean(
        string='有已批准的补签申请',
        compute='_compute_has_approved_missing_request',
        store=False,
    )
    
    @api.depends('missing_request_ids')
    def _compute_has_missing_request(self):
        for record in self:
            record.has_missing_request = bool(record.missing_request_ids)
  
    @api.depends('missing_request_ids.state')
    def _compute_has_approved_missing_request(self):
        for record in self:
            record.has_approved_missing_request = any(
                req.state == 'approved' for req in record.missing_request_ids
            )
    
    def action_open_missing_wizard(self):
        """打开补签申请Wizard"""
        return {
            'type': 'ir.actions.act_window',
            'name': '补签申请',
            'res_model': 'attendance.missing.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_attendance_id': self.id,
                'default_employee_id': self.employee_id.id,
                'default_request_start_time': self.check_in,
                'default_request_end_time': self.check_out or self.check_in,
            }
        }