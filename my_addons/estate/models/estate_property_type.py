from odoo import api,fields,models

class EstatePropertyType(models.Model):
    _name = 'estate.property.type'
    _description = 'My Property Type'
    _order = 'sequence'

    name = fields.Char(string='Property Type',required=True)
    property_ids = fields.One2many('estate.property','property_type_id',string='Property Types')
    sequence = fields.Integer(string='Sequence',default=10)
    offer_ids = fields.One2many('estate.property.offer','property_type_id',string='Offers')
    offer_count = fields.Integer(string='Offer Count',compute="_compute_offer_count")

    @api.depends("offer_ids")
    def _compute_offer_count(self):
        for offer in self:
            offer.offer_count = len(offer["offer_ids"])