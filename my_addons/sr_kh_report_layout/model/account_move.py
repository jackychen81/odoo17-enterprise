from odoo import api, fields, models, _

class AccountMove(models.Model):
    _inherit = 'account.move'

    amount_total_signed_khr = fields.Monetary(string='Total in KHR', compute='_compute_amount_total_signed_khr', store=True)

    @api.depends('amount_total_signed')
    def _compute_amount_total_signed_khr(self):
        for move in self:
            khr_currency_id = self.env['res.currency'].search([('name', '=', 'KHR')], limit=1)
            move.amount_total_signed_khr = move.currency_id._convert(move.amount_total_signed, khr_currency_id, move.company_id, move.date, round=False)
