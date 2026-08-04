from odoo import models


class HrJob(models.Model):
    _name = 'hr.job'
    _inherit = ['hr.job', 'mail.activity.mixin']
