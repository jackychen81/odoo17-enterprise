# wizards/attendance_missing_wizard.py
from odoo import api, fields, models

class AttendanceMissingWizard(models.TransientModel):
    _name = 'attendance.missing.wizard'
    _description = '补签申请向导'

    attendance_id = fields.Many2one('hr.attendance', string='考勤记录', required=True)
    employee_id = fields.Many2one('hr.employee', string='员工', required=True)
    request_start_time = fields.Datetime(string='申请开始时间', required=True)
    request_end_time = fields.Datetime(string='申请结束时间', required=True)
    reason = fields.Text(string='补签原因', required=True)
    
    
    
    def action_submit(self):
        """提交补签申请"""
        # 创建补签申请记录
        request = self.env['attendance.missing.request'].create({
            'attendance_id': self.attendance_id.id,
            'employee_id': self.employee_id.id,
            'request_start_time': self.request_start_time,
            'request_end_time': self.request_end_time,
            'reason': self.reason,
        })
        request.action_submit()
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'attendance.missing.request',
            'res_id': request.id,
            'view_mode': 'form',
            'target': 'current',
        }