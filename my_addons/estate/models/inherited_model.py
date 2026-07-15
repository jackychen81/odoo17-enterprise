from odoo import api, fields, models

class InheritedModel(models.Model):
    _inherit = "res.users"

    property_ids = fields.One2many("estate.property",
                                   "seller_id",
                                   string="My Property",
                                   domain=['|',('status', '=', 'new'),('status', '=', 'offer_received')])