# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import base64

from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError

class ApprovalCategory(models.Model):
    _inherit = 'approval.category'
    _check_company_auto = False
    
    all_companies = fields.Boolean(
        string='All Companies', default=False,
        help='If checked, this approval category will be available for all companies.')

    company_id = fields.Many2one(
        'res.company', 'Company', copy=False,
        required=False, index=True, default=lambda s: s.env.company)
