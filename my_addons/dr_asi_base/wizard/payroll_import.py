# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
import xlrd
import base64
import datetime

_logger = logging.getLogger(__name__)

class PayrollImportWizard(models.TransientModel):

    _name = "payroll.import.wizard"
    _description = "Payroll Import"

    payroll_file = fields.Binary(string='Payroll File', required=True)

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)

    year = fields.Char(string='Year', required=True, default=lambda self: datetime.datetime.now().strftime("%Y"))
    month = fields.Selection([
        ('01', 'January'),
        ('02', 'February'),
        ('03', 'March'),
        ('04', 'April'),
        ('05', 'May'),
        ('06', 'June'),
        ('07', 'July'),
        ('08', 'August'),
        ('09', 'September'),
        ('10', 'October'),
        ('11', 'November'),
        ('12', 'December')],
        string='Month',
        default=lambda self: datetime.datetime.now().strftime("%m"),
        required=True)


    def import_payroll(self):
        for wizard in self:
            if not wizard.payroll_file:
                raise UserError(_('Please select a file to import.'))
            if not wizard.year:
                raise UserError(_('Please select a year.'))
            if not wizard.month:
                raise UserError(_('Please select a month.'))
            if not wizard.company_id:
                raise UserError(_('Please select a company.'))

            #import the payroll file using xlrd
            #avoid error: module 'base64' has no attribute 'decodestring'
            workbook = xlrd.open_workbook(file_contents=base64.decodebytes(wizard.payroll_file))

            #get the first sheet
            sheet = workbook.sheet_by_index(0)

            #get the number of rows
            rows = sheet.nrows

            #get the number of columns
            cols = sheet.ncols

            #get the header row
            header_row = sheet.row_values(0)

            employee_structure_type_id = self.env['hr.payroll.structure.type'].search([('name', '=', 'Employee')], limit=1)
            import_pay_structure_id = self.env['hr.payroll.structure'].search([('name', '=', 'Import Payroll')], limit=1)
            if not import_pay_structure_id:
                # create
                import_pay_structure_id = self.env['hr.payroll.structure'].create({
                    'name': 'Import Payroll',
                    'code': 'IMPORT',
                    'type_id': employee_structure_type_id.id,
                })

            basic_category_id = self.env['hr.salary.rule.category'].search([('name', '=', 'Basic')], limit=1)

            for row in range(1, rows):
                '''
                J to to AE
                Gross Salary - Probation 	 Gross Salary 	  On/Off Board Adjustment 	 Job Allowance 	 Shift Deduction 	 Attendance Deduction 	 OT Pay 	 Balanced A/L Conversion 	 Other Paybacks 	 Other Deductions 	 Commission 	 13pay 	 Bonus 	  Total Gross Salary 	 S/I - Ind. 	 H/F - Ind. 	 IIT - GS 	 Adjustments After Tax 	 Total Net Salary 	 Compensation 	 IIT - Compensation 	 Net Salary Paid 
                
                AF to AR
                SA - Probation 	 SA 	  On/Off Board Adjustment (SA) 	 Shift Deduction (SA) 	 Attendance Deduction (SA) 	 OT Pay (SA) 	 Balanced A/L Conversion (SA) 	 Other Paybacks (SA) 	 Other Deductions (SA) 	 Commission (SA) 	 13pay (SA) 	 Bonus (SA) 	 Net Salary Paid (SA) 

                AS to BE
                S/I - Cpy. 	 H/F - Cpy. 	 HR Service Fee 	 Allowance - Phone (Limit) 	 Allowance - Commuting (Limit) 	 Allowance - Flight (Limit) 	 Allowance - Tuition (Limit) 	 Allowance - Rental (Limit) 	 Labor Union Fee 	 IIT - 13pay 	" Accrued
13pay "	 Accrued EMI 	" Accrued
Handicap Fee "
                '''
                gross_salary_probation = sheet.cell(row, 9).value
                gross_salary = sheet.cell(row, 10).value
                on_off_board_adjustment = sheet.cell(row, 11).value
                job_allowance = sheet.cell(row, 12).value
                shift_deduction = sheet.cell(row, 13).value
                attendance_deduction = sheet.cell(row, 14).value
                ot_pay = sheet.cell(row, 15).value
                balanced_al_conversion = sheet.cell(row, 16).value
                other_back_pay = sheet.cell(row, 17).value
                other_deductions = sheet.cell(row, 18).value
                commission = sheet.cell(row, 19).value
                thirteen_pay = sheet.cell(row, 20).value
                bonus = sheet.cell(row, 21).value
                total_gross_salary = sheet.cell(row, 22).value
                si_ind = sheet.cell(row, 23).value
                hf_ind = sheet.cell(row, 24).value
                mpf_ind = sheet.cell(row, 25).value

                iit_gs = sheet.cell(row, 26).value
                adjustments_after_tax = sheet.cell(row, 27).value
                total_net_salary = sheet.cell(row, 28).value
                seniority_pay = sheet.cell(row, 29).value

                compensation = sheet.cell(row, 30).value
                iit_compensation = sheet.cell(row, 31).value
                long_service_payoff = sheet.cell(row, 32).value
                net_salary_paid = sheet.cell(row, 33).value

                sa_probation = sheet.cell(row, 34).value
                sa_base = sheet.cell(row, 35).value
                on_off_board_adjustment_sa = sheet.cell(row, 36).value
                shift_deduction_sa = sheet.cell(row, 37).value
                attendance_deduction_sa = sheet.cell(row, 38).value
                ot_pay_sa = sheet.cell(row, 39).value
                balanced_al_conversion_sa = sheet.cell(row, 40).value
                other_back_pay_sa = sheet.cell(row, 41).value
                other_deductions_sa = sheet.cell(row, 42).value
                commission_sa = sheet.cell(row, 43).value
                seniority_pay_sa = sheet.cell(row, 44).value
                thirteen_pay_sa = sheet.cell(row, 45).value
                bonus_sa = sheet.cell(row, 46).value
                net_salary_paid_sa = sheet.cell(row, 46).value

                si_cpy = sheet.cell(row, 48).value
                hf_cpy = sheet.cell(row, 49).value
                mpf_cpy = sheet.cell(row, 50).value
                hr_service_fee = sheet.cell(row, 51).value
                allowance_phone_limit = sheet.cell(row, 52).value
                allowance_commuting_limit = sheet.cell(row, 53).value
                allowance_flight_limit = sheet.cell(row, 54).value
                allowance_tuition_limit = sheet.cell(row, 55).value
                allowance_rental_limit = sheet.cell(row, 56).value
                labor_union_fee = sheet.cell(row, 57).value
                iit_thirteen_pay = sheet.cell(row, 58).value
                bank_fee = sheet.cell(row, 59).value
                accrued_thirteen_pay = sheet.cell(row, 60).value
                accrued_emi = sheet.cell(row, 61).value
                accrued_seniority_pay = sheet.cell(row, 62).value
                accrued_handicap_fee = sheet.cell(row, 63).value
                company_cost = sheet.cell(row, 63).value

                employee_code = sheet.cell(row, 0).value
                employee = self.env['hr.employee'].search([('registration_number', '=', employee_code)])
                if not employee:
                    _logger.info('Employee with code %s not found.' % employee_code)
                    continue
                    #raise UserError(_('Employee with code %s not found.') % employee_code)
                else:
                    _logger.info('Employee with code %s found.' % employee_code)

                #check if batch exist for this month/year/company (use the name only)
                batch_id = self.env['hr.payslip.run'].search([('name', '=', wizard.company_id.name + ' ' + wizard.year + '/' + wizard.month + ' ' + (employee.cost_center or ''))])
                if batch_id and len(batch_id) > 0:
                    first_day = batch_id.date_start
                    last_day = batch_id.date_end
                    #_logger.info('Batch already exist for this month/year/company.')
                    #raise UserError(_('Batch already exist for this month/year/company.'))
                else:
                    # get proper first and last day of the month using the year / month and date library (avoid leap year issue)
                    
                    first_day = datetime.datetime.strptime(wizard.year + '-' + wizard.month + '-01', '%Y-%m-%d')
                    # for last day use next month and minus one day
                    if int(wizard.month) == 12:
                        last_day = datetime.datetime.strptime(wizard.year + '-12-31', '%Y-%m-%d')              
                    else:
                        last_day = datetime.datetime.strptime(wizard.year + '-' + str(int(wizard.month) + 1) + '-01', '%Y-%m-%d') - datetime.timedelta(days=1)                

                    batch_id = self.env['hr.payslip.run'].create({
                        'name': wizard.company_id.name + ' ' + wizard.year + '/' + wizard.month + ' ' + (employee.cost_center or ''),
                        'date_start': first_day,
                        'date_end': last_day,
                        'company_id': wizard.company_id.id,
                    })

                basic = 0
                if gross_salary_probation != '':
                    basic += float(gross_salary_probation)
                if gross_salary != '':
                    basic += float(gross_salary)

                sa = 0
                if sa_probation != '':
                    sa += float(sa_probation)
                if sa_base != '':
                    sa += float(sa_base)


                gross = total_gross_salary
                net = total_net_salary

                employee_log = 'Employee: %s' % sheet.cell(row, 0).value + '\n' + \
                    'Gross Salary - Probation: %s' % gross_salary_probation + '\n' + \
                    'Gross Salary: %s' % gross_salary + '\n' + \
                    'On/Off Board Adjustment: %s' % on_off_board_adjustment + '\n' + \
                    'Job Allowance: %s' % job_allowance + '\n' + \
                    'Shift Deduction: %s' % shift_deduction + '\n' + \
                    'Attendance Deduction: %s' % attendance_deduction + '\n' + \
                    'OT Pay: %s' % ot_pay + '\n' + \
                    'Balanced A/L Conversion: %s' % balanced_al_conversion + '\n' + \
                    'Other Paybacks: %s' % other_back_pay + '\n' + \
                    'Other Deductions: %s' % other_deductions + '\n' + \
                    'Commission: %s' % commission + '\n' + \
                    '13pay: %s' % thirteen_pay + '\n' + \
                    'Bonus: %s' % bonus + '\n' + \
                    'Total Gross Salary: %s' % total_gross_salary + '\n' + \
                    'S/I - Ind.: %s' % si_ind + '\n' + \
                    'H/F - Ind.: %s' % hf_ind + '\n' + \
                    'IIT - GS: %s' % iit_gs + '\n' + \
                    'Adjustments After Tax: %s' % adjustments_after_tax + '\n' + \
                    'Total Net Salary: %s' % total_net_salary + '\n' + \
                    'Compensation: %s' % compensation + '\n' + \
                    'IIT - Compensation: %s' % iit_compensation + '\n' + \
                    'Net Salary Paid: %s' % net_salary_paid

                
                
                #log to give the detail of all the values above
                _logger.info(employee_log)

                #check if payslip for employee in current batch
                payslip_id = self.env['hr.payslip'].search([('employee_id', '=', employee.id), ('payslip_run_id', '=', batch_id.id)])
                if payslip_id:
                    _logger.info('Payslip for employee %s already exist.' % employee.name)

                #create payslip mentioning company in name
                payslip_id = self.env['hr.payslip'].create({
                    'name': wizard.company_id.name + ' ' + employee.name + ' ' + wizard.year + '/' + wizard.month,
                    'employee_id': employee.id,
                    'payslip_run_id': batch_id.id,
                    'date_from': first_day,
                    'date_to': last_day,
                    'company_id': wizard.company_id.id,
                    'struct_id': import_pay_structure_id.id,
                })

                # mpf_ind,long_service_payoff,seniority_pay_sa,accrued_seniority_pay,bank_fee,mpf_cpy

                other_input_types = ['basic', 'on_off_board_adjustment', 'job_allowance', 'shift_deduction', 'attendance_deduction', 'ot_pay', 'balanced_al_conversion', 'other_back_pay', 'other_deductions', 'commission', 'thirteen_pay', 'bonus', 'gross', 'si_ind', 'hf_ind', 'iit_gs', 'adjustments_after_tax', 'net', 'seniority_pay', 'compensation', 'iit_compensation', 'net_salary_paid', 'sa', 'on_off_board_adjustment_sa', 'shift_deduction_sa', 'attendance_deduction_sa', 'ot_pay_sa', 'balanced_al_conversion_sa', 'other_back_pay_sa', 'other_deductions_sa', 'commission_sa', 'thirteen_pay_sa', 'bonus_sa', 'net_salary_paid_sa', 'si_cpy', 'hf_cpy', 'hr_service_fee', 'allowance_phone_limit', 'allowance_commuting_limit', 'allowance_flight_limit', 'allowance_tuition_limit', 'allowance_rental_limit', 'labor_union_fee', 'iit_thirteen_pay', 'accrued_thirteen_pay', 'accrued_emi', 'accrued_handicap_fee', 'mpf_ind', 'long_service_payoff', 'seniority_pay_sa', 'accrued_seniority_pay', 'bank_fee', 'mpf_cpy']
                rules = ['basic', 'on_off_board_adjustment', 'job_allowance', 'shift_deduction', 'attendance_deduction', 'ot_pay', 'balanced_al_conversion', 'other_back_pay', 'other_deductions', 'commission', 'thirteen_pay', 'bonus', 'gross', 'si_ind', 'hf_ind', 'iit_gs', 'adjustments_after_tax', 'net', 'seniority_pay', 'compensation', 'iit_compensation', 'net_salary_paid', 'sa', 'on_off_board_adjustment_sa', 'shift_deduction_sa', 'attendance_deduction_sa', 'ot_pay_sa', 'balanced_al_conversion_sa', 'other_back_pay_sa', 'other_deductions_sa', 'commission_sa', 'thirteen_pay_sa', 'bonus_sa', 'net_salary_paid_sa', 'si_cpy', 'hf_cpy', 'hr_service_fee', 'allowance_phone_limit', 'allowance_commuting_limit', 'allowance_flight_limit', 'allowance_tuition_limit', 'allowance_rental_limit', 'labor_union_fee', 'iit_thirteen_pay', 'accrued_thirteen_pay', 'accrued_emi', 'accrued_handicap_fee',  'mpf_ind', 'long_service_payoff', 'seniority_pay_sa', 'accrued_seniority_pay', 'bank_fee', 'mpf_cpy']

                for other_input_type in other_input_types:
                    #check if exist, if not create and add to payslip
                    input_type_id = self.env['hr.payslip.input.type'].search([('name', '=', other_input_type.upper())], limit=1)
                    if not input_type_id:
                        input_type_id = self.env['hr.payslip.input.type'].create({
                            'name': other_input_type,
                            'code': other_input_type.upper(),
                            'struct_ids': [(6, 0, [import_pay_structure_id.id])],
                        })

                    #check if rule exist, if not create
                    rule_id = self.env['hr.salary.rule'].search([('code', '=', other_input_type.upper()), ('struct_id', '=', import_pay_structure_id.id)], limit=1)
                    if not rule_id:
                        rule_id = self.env['hr.salary.rule'].create({
                            'name': other_input_type,
                            'code': other_input_type.upper(),
                            'sequence': 1,
                            'appears_on_payslip': True,
                            'condition_select': 'python',
                            'condition_python': 'result = \''+ other_input_type.upper() +'\' in inputs',
                            'amount_select': 'code',
                            'amount_python_compute': 'result = inputs[\'%s\'].amount' % other_input_type.upper(),
                            'struct_id': import_pay_structure_id.id,
                            'category_id': basic_category_id.id,
                        })

                    #create input line
                    input_line_id = self.env['hr.payslip.input'].create({
                        'name': other_input_type,
                        'code': other_input_type,
                        'payslip_id': payslip_id.id,
                        'input_type_id': input_type_id.id,
                        'amount': eval(other_input_type),
                        'manual_company_cost': company_cost
                    })

    