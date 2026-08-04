# -*- coding: utf-8 -*-
from odoo import models


class ApprovalRequest(models.Model):
    _inherit = 'approval.request'

    def action_duplicate(self):
        self.ensure_one()
        new = self.copy()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'approval.request',
            'res_id': new.id,
            'view_mode': 'form',
            'target': 'current',
        }
