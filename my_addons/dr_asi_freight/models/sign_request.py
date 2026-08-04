# -*- coding: utf-8 -*-
from odoo import models, fields


class SignRequest(models.Model):
    _inherit = 'sign.request'

    is_movers = fields.Boolean(string="Movers", default=False)
