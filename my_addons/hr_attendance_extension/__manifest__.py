{
    'name': 'HR Attendance Extension',
    'version': '1.0',
    'category': 'Human Resources',
    'summary': 'att_apply',
    'description': """
        员工考勤补签申请功能
        - 员工可申请补签
        - 邮件通知经理审批
        - 邮件内嵌审批按钮
        - 审批结果邮件通知员工
    """,
    'depends': ['hr_attendance','mail'],
    'data': [
        'security/ir.model.access.csv',
        'data/sequence_data.xml',
        'data/email_template_data.xml',
        'views/hr_attendance_view.xml',
        'views/attendance_missing_request_view.xml',
        'wizard/attendance_missing_wizard_view.xml',
        'views/attendance_approve_templates.xml',
    ],
    'controllers': ['controllers/main.py'],
    'author': 'Jacky',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
