# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from random import choice
from string import digits
from json import dumps
import json
import datetime
from datetime import datetime as dt
from odoo.exceptions import UserError, ValidationError
from pytz import timezone

_logger = logging.getLogger(__name__)

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    country_code = fields.Char(string='Country Code', related='country_id.code', tracking=True, groups="hr.group_hr_user")
    china_ethnicity = fields.Selection([
        ('han', 'Han'),
        ('minority', 'Minority'),
    ], string='Ethnicity', tracking=True, groups="hr.group_hr_user")

    position_grade = fields.Selection([
        ('A', 'A (Executive Board)'),
        ('B', 'B (Area)'),
        ('C', 'C (Multi Branch)'),
        ('D', 'D (Single Branch)'),
        ('E', 'E (Manager)'),
        ('F', 'F (Supervisor)'),
        ('G', 'G (Specialist)'),
        ('H', 'H (Staff)')],
        string='Position Grade', tracking=True, groups="hr.group_hr_user")

    position_category = fields.Selection([
        ('A', 'A (Logistics)'),
        ('B', 'B (Back-office)')],
        string='Position Category', tracking=True, groups="hr.group_hr_user")

    probation_month = fields.Selection(string='Probation Month', selection=[
        ('0', '0'),
        ('1', '1'),
        ('2', '2'),
        ('3', '3'),
        ('4', '4'),
        ('5', '5'),
        ('6', '6'),
    ], default='0', tracking=True, groups="hr.group_hr_user", required=True)

    disability = fields.Boolean(string='Disability', tracking=True, groups="hr.group_hr_user")
    disability_grade = fields.Selection([
        ('1', 'Grade 1'),
        ('2', 'Grade 2'),
        ('3', 'Grade 3'),
        ('4', 'Grade 4'),
        ('5', 'Grade 5'),
        ('6', 'Grade 6'),
        ('7', 'Grade 7'),
        ('8', 'Grade 8'),
        ('9', 'Grade 9'),
        ('10', 'Grade 10')
        ] , string='Disability Grade', tracking=True, groups="hr.group_hr_user")
    work_related_injury = fields.Boolean(string='Work Related Injury', tracking=True, groups="hr.group_hr_user")

    recruitment_channel = fields.Selection([
        ('company_website', 'Company Website'),
        ('51job', '51job'),
        ('other_online_recruitment_websites', 'Other Online Recruitment Websites'),
        ('company_social_media_account', 'Company Social Media Account (Wechat, LinkedIn and etc.)'),
        ('job_fairs', 'Job Fairs'),
        ('campus_recruitment', 'Campus Recruitment'),
        ('headhunting', 'Headhunting'),
        ('labor_agent', 'Labor Agent'),
        ('internal_referral', 'Internal Referral'),
        ('re_hiring', 'Rehiring'),
        ('self_recommendation', 'Self Recommendation'),
        ('boss', 'BOSS'),
    ], string='Recruitment Channel', tracking=True, groups="hr.group_hr_user")

    contract_type = fields.Selection([
        ('labor_contract_fdc', 'Labor Contract - FDC'),
        ('labor_contract_udc', 'Labor Contract - UDC'),
        ('annex_to_labor_contract_amendment', 'Annex to Labor Contract - Amendment'),
        ('annex_to_labor_contract_extension', 'Annex to Labor Contract - Extension'),
        ('special_labor_service_agreement', 'Special Labor Service Agreement'),
        ('internship_agreement', 'Internship Agreement'),
        ('consultant_agreement', 'Consultant Agreement'),
        ('part_time_agreement', 'Part-time Agreement'),
        ('oral_agreement', 'Oral Agreement'),
        ('labor_dispatch_agreement', 'Labor Dispatch Agreement'),
        ('non_compete_agreement', 'Non-Compete Agreement'),
        ('training_agreement', 'Training Agreement'),
    ], string='Contract Type', tracking=True, groups="hr.group_hr_user")
    
    employee_contract_type = fields.Selection([
        ('full_time', 'Full-time'),
        ('part_time', 'Part-time'),
        ('intern', 'Intern'),
        ('dispatched', 'Dispatched'),
        ('apprentice', 'Apprentice'),
    ], string='Employee Contract Type', tracking=True, groups="hr.group_hr_user")

    localized_name = fields.Char(string='Localized Name', tracking=True, groups="hr.group_hr_user")
    localized_home_address = fields.Char(string='Localized Home Address', tracking=True, groups="hr.group_hr_user")
    localized_residence_address = fields.Char(string='Localized Residence Address', tracking=True, groups="hr.group_hr_user")
    official_hire_date = fields.Date(string='Official Hire Date', tracking=True, groups="hr.group_hr_user")
    history_first_hire_date = fields.Date(string='History First Hire Date', groups="hr.group_hr_user")
    work_seniority_first_date = fields.Date(string='Seniority First Date', groups="hr.group_hr_user")
    work_seniority_adjustment = fields.Float(string='Seniority Adjustment', groups="hr.group_hr_user")
    social_insurance_account = fields.Char(string='Social Insurance Account', tracking=True, groups="hr.group_hr_user")
    housing_fund_account = fields.Char(string='Housing Fund Account', tracking=True, groups="hr.group_hr_user")
    disability_card_number = fields.Char(string='Disability Card Number', tracking=True, groups="hr.group_hr_user")
    disability_card_due_date = fields.Date(string='Disability Card Due Date', tracking=True, groups="hr.group_hr_user")
    taxpayer_identification_number = fields.Char(string='Taxpayer Identification Number', tracking=True, groups="hr.group_hr_user")
    
    cost_center = fields.Selection([
        ('SHANGHAI BRANCH', 'SHANGHAI BRANCH'),
        ('NINGBO BRANCH', 'NINGBO BRANCH'),
        ('QINGDAO BRANCH', 'QINGDAO BRANCH'),
        ('XIAMEN BRANCH', 'XIAMEN BRANCH'),
        ('SHENZHEN BRANCH', 'SHENZHEN BRANCH'),
        ('HONGKONG BRANCH', 'HONGKONG BRANCH'),
        ('MOVERS', 'MOVERS'),
        ('SEA MGMT', 'SEA MGMT'),
        ('CAMBODIA BRANCH', 'CAMBODIA BRANCH'),
        ('VIETNAM BRANCH', 'VIETNAM BRANCH'),
        ('HQ', 'HQ'),
    ], string='Cost Center', tracking=True, groups="hr.group_hr_user")
    user_integration_level = fields.Char(groups="hr.group_hr_user")
    nationality = fields.Char(groups="hr.group_hr_user")
    staff_number = fields.Char(string='Staff Number', tracking=True, groups="hr.group_hr_user")
    bank_account2_id = fields.Many2one(
        'res.partner.bank', 'Bank Account Number (2)',
        domain="[('partner_id', '=', work_contact_id), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        groups="hr.group_hr_user",
        tracking=True,
        help='Employee bank account to pay salaries (2)')


    hr_employee_data_history_ids = fields.One2many('hr.employee.data.history', 'employee_id', string='Data History', groups="hr.group_hr_manager")

    personal_document_ids = fields.One2many(
        'hr.personal.document', 'employee_id',
        string='Personal Documents',
        # NO groups= — security is handled by record rules on hr.personal.document
    )
    personal_document_count = fields.Integer(
        string='Document Count',
        compute='_compute_personal_document_count',
        groups='hr.group_hr_user',
    )

    def _compute_personal_document_count(self):
        doc_data = self.env['hr.personal.document'].read_group(
            [('employee_id', 'in', self.ids)],
            ['employee_id'],
            ['employee_id'],
        )
        counts = {d['employee_id'][0]: d['employee_id_count'] for d in doc_data}
        for emp in self:
            emp.personal_document_count = counts.get(emp.id, 0)

    def send_missing_attendance_reminder(self, debug=False):
        """ Send reminder to employees who have checked out after 11:00 PM in the past week (Mon-Fri) or have missing attendance records. """
        debug_message = ''
        for employee in self:
            if employee.user_id:
                # will run on monday, check past week (mon-fri), if any punchout after 23:00 on any day, send reminder
                body = ''
                today = datetime.date.today()
                # Calculate the most recent completed work week (Monday-Friday)
                # If today is Monday (weekday=0), we want last week
                # If today is any other day, we still want last week (the most recently completed Mon-Fri)
                days_since_monday = today.weekday()
                # Go back to this week's Monday, then back 7 more days to get last Monday
                start_date = today - datetime.timedelta(days=days_since_monday + 7)
                end_date = start_date + datetime.timedelta(days=4)  # last week's Friday
                
                # Define the Asia/Shanghai timezone (GMT+8)
                tz = timezone('Asia/Shanghai')
                
                attendance_records = self.env['hr.attendance'].search([
                    ('employee_id', '=', employee.id),
                    ('check_out', '>=', start_date),
                    ('check_out', '<=', end_date + datetime.timedelta(days=1))  # include the whole day of end_date
                ])
                
                # Check for late checkouts considering GMT+8 timezone
                late_checkouts = []
                for record in attendance_records:
                    if record.check_out:
                        # Convert UTC time to GMT+8
                        local_checkout = record.check_out.replace(tzinfo=timezone('UTC')).astimezone(tz)
                        if local_checkout.hour >= 22:
                            late_checkouts.append((record, local_checkout))
                
                if late_checkouts:  
                    for record, local_time in late_checkouts:
                        body += f"- {local_time.strftime('%Y-%m-%d')} (Checked out at {local_time.strftime('%H:%M')})\n"
                
                # Check for missing attendance for the mon-fri period
                attendance_records = self.env['hr.attendance'].search([
                    ('employee_id', '=', employee.id),
                    ('check_in', '>=', start_date),
                    ('check_in', '<=', end_date + datetime.timedelta(days=1))  # include the whole day of end_date
                ])
                
                # Convert check-in times to GMT+7 to get the correct date
                attended_dates = set()
                for record in attendance_records:
                    if record.check_in:
                        local_checkin = record.check_in.replace(tzinfo=timezone('UTC')).astimezone(tz)
                        attended_dates.add(local_checkin.date())
                
                for single_date in (start_date + datetime.timedelta(n) for n in range(5)):  # iterate through Mon-Fri
                    if single_date not in attended_dates:
                        body += f"- {single_date.strftime('%Y-%m-%d')} (No attendance record)\n"

                if body:
                    body = 'Dear {},\n\nOur records indicate that you have missing or incomplete attendance data for the following dates last week:\n{}\nPlease ensure to complete your attendance records in a timely manner. Note that this notification does not account for approved time off applications, so please disregard if you were on leave during these dates.\n\nBest regards,\nHR Team'.format(employee.name, body)

                    if debug:
                        debug_message += f"Sending to {employee.user_id.login}:\n{body}\n\n"

                    else:
                        self.env['mail.mail'].create({
                            'subject': 'Reminder: Missing or Incomplete Attendance Records',
                            'body_html': body.replace('\n', '<br/>'),
                            'email_to': employee.work_email,
                            'email_from': self.env.user.email_formatted,
                        }).send()

        if debug and debug_message:
            raise UserError(debug_message)


class HrContract(models.Model):
    _inherit = 'hr.contract'

    cps = fields.Monetary(string='CPS', tracking=True, groups="hr.group_hr_user")
    sa = fields.Monetary(string='SA', tracking=True, groups="hr.group_hr_user")
    job_allowance = fields.Monetary(string='Job Allowance', tracking=True, groups="hr.group_hr_user")
    social_insurance = fields.Boolean(string='Social Insurance', tracking=True, groups="hr.group_hr_user")
    housing_fund = fields.Boolean(string='Housing Fund', tracking=True, groups="hr.group_hr_user")
    thirteen_pay = fields.Boolean(string='13Pay', tracking=True, groups="hr.group_hr_user")
    sales_commission_rule = fields.Boolean(string='Sales Commission Rule', tracking=True, groups="hr.group_hr_user")
    bonus = fields.Boolean(string='Bonus', tracking=True, groups="hr.group_hr_user")
    fringe_benefit_emi = fields.Monetary(string='Fringe Benefit - EMI', tracking=True, groups="hr.group_hr_user")
    fringe_benefit_phone = fields.Monetary(string='Fringe Benefit - Phone', tracking=True, groups="hr.group_hr_user")
    fringe_benefit_commuting = fields.Monetary(string='Fringe Benefit - Commuting', tracking=True, groups="hr.group_hr_user")
    fringe_benefit_rental = fields.Monetary(string='Fringe Benefit - Rental', tracking=True, groups="hr.group_hr_user")
    fringe_benefit_tuition = fields.Monetary(string='Fringe Benefit - Tuition', tracking=True, groups="hr.group_hr_user")
    fringe_benefit_flight = fields.Monetary(string='Fringe Benefit - Flight', tracking=True, groups="hr.group_hr_user")
    

class User(models.Model):
    _inherit = 'res.users'

    default_office_id = fields.Many2one('office', string='Default Office', tracking=True)

class HrEmployeeDataHistory(models.Model):
    _name = 'hr.employee.data.history'
    _description = 'HR Employee Data History'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)

    '''fields
    Effective Date	Change Item	Before	After	Remark

    Change Item selection:
        Company
        Department
        Job Position
        Manager
        Cost Center
        Position Category
        Position Grade
        GS/Wage
        Job Allowance
        13Pay
        CPS
        SA
        Fringe Benefit - Phone
        Fringe Benefit - Flight
        Fringe Benefit - Tuition
        Fringe Benefit - Rental
        Fringe Benefit - Commuting
        Fringe Benefit - EMI
    '''

    effective_date = fields.Date(string='Effective Date', required=True)
    before = fields.Char(string='Before', required=True)
    after = fields.Char(string='After', required=True)
    remark = fields.Text(string='Remark')
    change_item = fields.Selection([
        ('company', 'Company'),
        ('department', 'Department'),
        ('job_position', 'Job Position'),
        ('manager', 'Manager'),
        ('cost_center', 'Cost Center'),
        ('position_category', 'Position Category'),
        ('position_grade', 'Position Grade'),
        ('gs_wage', 'GS/Wage'),
        ('job_allowance', 'Job Allowance'),
        ('13pay', '13Pay'),
        ('cps', 'CPS'),
        ('sa', 'SA'),
        ('fringe_benefit_phone', 'Fringe Benefit - Phone'),
        ('fringe_benefit_flight', 'Fringe Benefit - Flight'),
        ('fringe_benefit_tuition', 'Fringe Benefit - Tuition'),
        ('fringe_benefit_rental', 'Fringe Benefit - Rental'),
        ('fringe_benefit_commuting', 'Fringe Benefit - Commuting'),
        ('fringe_benefit_emi', 'Fringe Benefit - EMI'),
    ], string='Change Item', required=True)

