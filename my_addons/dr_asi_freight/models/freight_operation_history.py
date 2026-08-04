# -*- coding: utf-8 -*-
import logging
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, SUPERUSER_ID


_logger = logging.getLogger(__name__)

class FreightOperationHistory(models.Model):
    _name = 'freight.operation.history'
    _description = 'Freight Operation History'

    name = fields.Char(string='Name', tracking=True)
    operation_id = fields.Many2one('freight.operation', string='Operation', tracking=True)
    user_id = fields.Many2one('res.users', string='User', tracking=True)
    change_time = fields.Datetime(string='Change Time', tracking=True)

    