# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from random import choice
from string import digits
from json import dumps
import json
import datetime
from datetime import datetime as dt
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class HrAppraisalKpi(models.Model):
    _name = 'hr.appraisal.kpi'
    _description = 'HR Appraisal KPI'

    #make fields except self rating readonly if not from hrmanager group
    appraisal_id = fields.Many2one('hr.appraisal', string='Appraisal', tracking=True)
    name = fields.Text(string='KPI')
    bottom_line = fields.Text(string='Bottom Line')
    target = fields.Text(string='Target')
    # make readonly except for group hr_manager
    score_a = fields.Text(string='A (3,2)')
    score_b = fields.Text(string='B (1.9,1)')
    score_c = fields.Text(string='C (0.9, -0.9)')
    score_d = fields.Text(string='D (-1, -1.9)')
    score_e = fields.Text(string='E (-2, -3)')
    weight = fields.Float(string='Weight %')

    self_rating = fields.Float(string='Self Rating (-3, 3)', tracking=True)
    manager_rating = fields.Float(string='Manager Rating (-3, 3)', tracking=True)
    is_direct_manager = fields.Boolean(string='Is Direct Manager', compute='_compute_is_direct_manager')

    last_self_rating_update = fields.Datetime(string='Last Self Rating Update', compute='_compute_last_self_rating_update', store="True")
    last_manager_rating_update = fields.Datetime(string='Last Manager Rating Update', compute='_compute_last_manager_rating_update', store="True")

    is_hr_manager = fields.Boolean(string='Is HR Manager', compute='_compute_is_hr_manager')

    def _compute_is_hr_manager(self):
        for appraisal in self:
            appraisal.is_hr_manager = self.env.user.has_group('hr.group_hr_manager')

    @api.depends('appraisal_id.employee_id.parent_id')
    def _compute_is_direct_manager(self):
        for kpi in self:
            kpi.is_direct_manager = kpi.appraisal_id.employee_id.parent_id in (self.env.user.employee_ids)

    @api.depends('self_rating')
    def _compute_last_self_rating_update(self):
        for kpi in self:
            kpi.last_self_rating_update = fields.Datetime.now()
            self.env['mail.message'].sudo().create({
                    'body': 'Self Rating for KPI %s has been changed to %s' % (kpi.name, kpi.self_rating),
                    'model': 'hr.appraisal',
                    'res_id': kpi.appraisal_id.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })
       
    @api.depends('manager_rating')
    def _compute_last_manager_rating_update(self):
        for kpi in self:
            kpi.last_manager_rating_update = fields.Datetime.now()
            self.env['mail.message'].sudo().create({
                    'body': 'Manager Rating for KPI %s has been changed to %s' % (kpi.name, kpi.manager_rating),
                    'model': 'hr.appraisal',
                    'res_id': kpi.appraisal_id.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

class HrAppraisal(models.Model):
    _inherit = 'hr.appraisal'

    kpi_ids = fields.One2many('hr.appraisal.kpi', 'appraisal_id', string='KPIs')
    average_rating = fields.Float(string='Average Rating', compute='_compute_ratings')
    final_rating_average = fields.Float(string='Final Rating Average', compute='_compute_ratings')
    performance_ranking = fields.Char(string='Performance Ranking', compute='_compute_ratings')
    company_appraisal_text = fields.Text(string='Company Appraisal Text', related='company_id.appraisal_text')

    is_hr_manager = fields.Boolean(string='Is HR Manager', compute='_compute_is_hr_manager')

    def _compute_is_hr_manager(self):
        for appraisal in self:
            appraisal.is_hr_manager = self.env.user.has_group('hr.group_hr_manager')

    def _compute_ratings(self):
        for appraisal in self:
            total_weight = 0
            total_self_rating = 0
            total_manager_rating = 0
            average_rating = 0
            for kpi in appraisal.kpi_ids:
                total_weight += kpi.weight
                total_self_rating += kpi.self_rating
                total_manager_rating += kpi.manager_rating
                average_rating += kpi.weight * kpi.manager_rating
            
            appraisal.average_rating = average_rating
            final_rating_average = (average_rating * 0.25) - ((-3) * 0.25)
            appraisal.final_rating_average = final_rating_average
            if final_rating_average > 1.25:
                appraisal.performance_ranking = 'A'
            elif final_rating_average > 1.00:
                appraisal.performance_ranking = 'B'
            elif final_rating_average > 0.50:
                appraisal.performance_ranking = 'C'
            elif final_rating_average > 0.25:
                appraisal.performance_ranking = 'D'
            else:
                appraisal.performance_ranking = 'E'


class ResCompany(models.Model):
    _inherit = 'res.company'

    appraisal_text = fields.Text(string='Appraisal Text')