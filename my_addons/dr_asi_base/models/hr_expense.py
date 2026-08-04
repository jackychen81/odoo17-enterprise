# Part of Odoo. See LICENSE file for full copyright and licensing details.

import re
from markupsafe import Markup
import werkzeug

from odoo import api, fields, Command, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_date
from odoo.tools import email_split, float_repr, float_round, is_html_empty


class HrExpense(models.Model):
    _inherit = 'hr.expense'

class HrExpenseSheet(models.Model):
    _inherit = 'hr.expense.sheet'

    is_movers = fields.Boolean()

    cash_advance_closed = fields.Boolean(
        string="Cash Advance Closed",
        copy=False,
        default=False,
        readonly=True,
        tracking=True,
    )

    def action_toggle_cash_advance(self):
        self.ensure_one()
        # check user is in group accounting cashier
        if not self.env.user.has_group('dr_asi_base.cash_advance_manager'):
            raise UserError(_("You are ont allowed to close cash advance."))
        self.cash_advance_closed = not self.cash_advance_closed

    # @api.model
    # def _default_journal_id(self):
    #     """
    #          The journal is determining the company of the accounting entries generated from expense.
    #          We need to force journal company and expense sheet company to be the same.
    #     """
    #     company_journal_id = self.env.company.expense_journal_id
    #     if company_journal_id:
    #         return company_journal_id.id
    #     default_company_id = self.default_get(['company_id'])['company_id']
    #     journal = self.env['account.journal'].search([
    #         *self.env['account.journal']._check_company_domain(default_company_id),
    #         ('type', '=', 'purchase'),
    #     ], limit=1)

    #     # override for SA
    #     for expense_line_id in self.expense_line_ids:
    #         if 'SA - ' in expense_line_id.product_id.name and self.company_id.sa_manager_id:
    #             # look for journal for current company containing "SA Expenses"
    #             raise UserError('EXPENSE JOURNAL')
    #             expense_journal = self.env['account.journal'].search([
    #                 *self.env['account.journal']._check_company_domain(default_company_id),
    #                 ('type', '=', 'purchase'),
    #                 ('name', 'ilike', 'SA Expenses'),
    #             ], limit=1)
    #             if expense_journal:
    #                 return expense_journal.id

    #     return journal.id

    # employee_journal_id = fields.Many2one(
    #     comodel_name='account.journal',
    #     string="Journal",
    #     default=_default_journal_id,
    #     check_company=True,
    #     domain=[('type', '=', 'purchase')],
    #     help="The journal used when the expense is paid by employee.",
    # )

    @api.depends('employee_id', 'employee_id.department_id', 'expense_line_ids.product_id')
    def _compute_from_employee_id(self):
        for sheet in self:
            sheet.department_id = sheet.sudo().employee_id.department_id
            sheet.user_id = sheet.sudo().employee_id.expense_manager_id or sheet.sudo().employee_id.parent_id.user_id

            # override for SA
            for expense_line_id in sheet.sudo().expense_line_ids:
                if 'SA - ' in expense_line_id.product_id.name and sheet.company_id.sa_manager_id:
                    sheet.user_id = sheet.company_id.sa_manager_id

                    expense_journal_id = self.env['account.journal'].search([
                    *self.env['account.journal']._check_company_domain(sheet.company_id.id),
                    ('type', '=', 'purchase'),
                    ('name', 'ilike', 'SA Expenses')
                    ], limit='1')
                    if expense_journal_id:
                        sheet.employee_journal_id = expense_journal_id

                if 'HR - ' in expense_line_id.product_id.name and sheet.company_id.sa_manager_id:
                    sheet.user_id = sheet.company_id.hr_manager_id

                    expense_journal_id = self.env['account.journal'].search([
                    *self.env['account.journal']._check_company_domain(sheet.company_id.id),
                    ('type', '=', 'purchase'),
                    ('name', 'ilike', 'HR Expenses')
                    ], limit='1')
                    if expense_journal_id:
                        sheet.employee_journal_id = expense_journal_id