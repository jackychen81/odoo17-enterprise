# controllers/main.py
from odoo import http
from odoo.http import request

class AttendanceMissingController(http.Controller):

    @http.route('/attendance/approve/<int:request_id>', type='http', auth='user', website=True)
    def attendance_approve(self, request_id, action=None, **kwargs):
        """处理邮件中的审批按钮点击"""
        missing_request = request.env['attendance.missing.request'].sudo().browse(request_id)
        
        if not missing_request.exists():
            return request.render('hr_attendance_extension.attendance_approve_error', {
                'error': '该补签申请不存在或已被删除。'
            })
        
        if missing_request.state != 'submitted':
            return request.render('hr_attendance_extension.attendance_approve_error', {
                'error': f'该申请已处理，当前状态为：{dict(missing_request._fields["state"].selection).get(missing_request.state)}'
            })
        
        # 检查当前用户是否是审批经理
        if request.env.user.employee_id != missing_request.manager_id:
            return request.render('hr_attendance_extension.attendance_approve_error', {
                'error': '您没有权限审批此申请。'
            })
        
        if action == 'approve':
            missing_request.action_approve()
            message = '已成功批准该补签申请。'
        elif action == 'reject':
            missing_request.action_reject()
            message = '已拒绝该补签申请。'
        else:
            message = '无效的操作。'
        
        return request.render('hr_attendance_extension.attendance_approve_result', {
            'request': missing_request,
            'message': message,
        })