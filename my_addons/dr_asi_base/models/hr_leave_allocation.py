# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models

class HolidaysAllocation(models.Model):
    _inherit = "hr.leave.allocation"

    overtime_date = fields.Date()

class HolidaysRequest(models.Model):
    _inherit = "hr.leave"

    employee_text = fields.Char(compute='_compute_employee_text')
    
    def _compute_employee_text(self):
        for leave in self:
            leave.employee_text = leave.sudo().employee_id.name
