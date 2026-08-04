# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    freight_api_credential_ids = fields.One2many(
        'freight.api.credential',
        'partner_id',
        string='Freight API Credentials',
    )
    
    is_freight_api = fields.Boolean(
        string='Has Freight API',
        compute='_compute_is_freight_api',
        store=True,
        help="Indicates if this partner has active freight API credentials",
    )

    @api.depends('freight_api_credential_ids', 'freight_api_credential_ids.active')
    def _compute_is_freight_api(self):
        for partner in self:
            partner.is_freight_api = bool(
                partner.freight_api_credential_ids.filtered(lambda c: c.active)
            )
