# models/attendance_missing_request.py
from odoo import api, fields, models

class AttendanceMissingRequest(models.Model):
    _name = 'attendance.missing.request'
    _description = '补签申请'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='申请编号', required=True, copy=False, readonly=True,
                       default=lambda self: self.env['ir.sequence'].next_by_code('attendance.missing.request'))
    
    employee_id = fields.Many2one('hr.employee', string='员工', required=True, readonly=True,
                                  default=lambda self: self.env.user.employee_id)
    department_id = fields.Many2one('hr.department', string='部门', related='employee_id.department_id', store=True)
    
    attendance_id = fields.Many2one('hr.attendance', string='考勤记录', required=True)
    
    missing_date = fields.Datetime(string='补签日期', related='attendance_id.check_in', store=True)
    request_start_time = fields.Datetime(string='申请开始时间', required=True)
    request_end_time = fields.Datetime(string='申请结束时间', required=True)
    
    reason = fields.Text(string='补签原因', required=True)
    
    state = fields.Selection([
        ('draft', '草稿'),
        ('submitted', '已提交'),
        ('approved', '已批准'),
        ('rejected', '已拒绝')
    ], string='状态', default='draft', tracking=True)
    
    manager_id = fields.Many2one('hr.employee', string='审批经理', compute='_compute_manager_id', store=True)
    
    @api.depends('employee_id')
    def _compute_manager_id(self):
        for record in self:
            record.manager_id = record.employee_id.parent_id
    
    def action_submit(self):
        """提交申请"""
        self.state = 'submitted'
        
        # 1. 为经理创建一个“待审批”活动
        if self.manager_id and self.manager_id.user_id:
            self.activity_schedule(
                'mail.mail_activity_data_todo',  # 活动类型XML ID
                summary=f'补签申请待审批: {self.name}',
                note=f'员工 {self.employee_id.name} 提交了补签申请，请审批。\n原因: {self.reason}',
                user_id=self.manager_id.user_id.id,
        )
        # 2. 发送邮件给经理
        self._send_approval_email()
    
    def action_approve(self):
        """批准申请，将补签时间更新到考勤记录"""
        for rec in self:
            if rec.attendance_id:
                rec.attendance_id.sudo().write({
                    'check_in': rec.request_start_time,
                    'check_out': rec.request_end_time,
                })
            rec.state = 'approved'
            rec.activity_feedback(['mail.mail_activity_data_todo'])
            rec._send_result_email('approved')
    
    def action_reject(self):
        """拒绝申请（不更新考勤）"""
        for rec in self:
            rec.state = 'rejected'
            rec.activity_feedback(['mail.mail_activity_data_todo'])
            rec._send_result_email('rejected')
    
    def _send_approval_email(self):
        """发送审批邮件给经理"""
        template = self.env.ref('hr_attendance_extension.email_template_attendance_approval')
        template.send_mail(self.id, force_send=True)
    
    def _send_result_email(self, result):
        """发送审批结果邮件给员工"""
        template_ref = 'email_template_attendance_approved' if result == 'approved' else 'email_template_attendance_rejected'
        template = self.env.ref(f'hr_attendance_extension.{template_ref}')
        template.send_mail(self.id, force_send=True)