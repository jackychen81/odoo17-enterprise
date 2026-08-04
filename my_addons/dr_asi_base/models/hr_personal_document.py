# -*- coding: utf-8 -*-
from odoo import api, fields, models


class HrEmployeePublic(models.Model):
    _inherit = 'hr.employee.public'

    personal_document_ids = fields.Many2many(
        'hr.personal.document',
        compute='_compute_personal_document_ids',
        string='Personal Documents',
    )

    def _compute_personal_document_ids(self):
        for rec in self:
            if rec.user_id.id == self.env.uid:
                rec.personal_document_ids = self.env['hr.personal.document'].search(
                    [('user_id', '=', self.env.uid)]
                )
            else:
                rec.personal_document_ids = self.env['hr.personal.document']


class HrPersonalDocument(models.Model):
    _name = 'hr.personal.document'
    _description = 'Employee Personal Document'
    _order = 'employee_id, document_type, name'

    name = fields.Char(string='Document Name', required=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee',
        required=True, ondelete='cascade', index=True,
        default=lambda self: self.env['hr.employee'].search(
            [('user_id', '=', self.env.uid)], limit=1
        ),
    )
    user_id = fields.Many2one(
        'res.users', string='Related User',
        required=False, readonly=True, index=True,
    )
    document_type = fields.Selection([
        ('id_card',          'ID Card'),
        ('passport',         'Passport'),
        ('work_permit',      'Work Permit'),
        ('diploma',          'Diploma'),
        ('bank_info',        'Bank Information'),
        ('social_insurance', 'Social Insurance'),
        ('medical',          'Medical'),
        ('other',            'Other'),
    ], string='Document Type', required=True, default='other')
    expiry_date = fields.Date(string='Expiry Date')
    file = fields.Binary(string='File', attachment=True, required=True)
    filename = fields.Char(string='Filename')
    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('user_id'):
                if vals.get('employee_id'):
                    employee = self.env['hr.employee'].browse(vals['employee_id'])
                    if employee.user_id:
                        vals['user_id'] = employee.user_id.id
                # Fallback: the person creating the document owns it
                if not vals.get('user_id'):
                    vals['user_id'] = self.env.uid
        return super().create(vals_list)
