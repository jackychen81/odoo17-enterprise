# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    shipsgo_api_key = fields.Char(
        string='Shipsgo API Key',
        config_parameter='dr_asi_freight.shipsgo_api_key',
    )
    shipsgo_embed_token = fields.Char(
        string='Shipsgo Embed Token',
        config_parameter='dr_asi_freight.shipsgo_embed_token',
    )
