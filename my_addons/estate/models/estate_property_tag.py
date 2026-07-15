from odoo import api, fields, models

class EstatePropertyTag(models.Model):
    _name = 'estate.property.tag'
    _description = 'My Property Tags'
    _order = "name"

    name = fields.Char(string='Property Tag',required=True)
    color = fields.Integer(string='Color')
    property_ids = fields.Many2many('estate.property')
    property_count = fields.Integer(string='Property Count',compute="_compute_count")

    _sql_constraints = [
        ('name_unique','unique(name)','A property tag name and property type name must be unique')
    ]

    @api.depends("property_ids")
    def _compute_count(self):
        for record in self:
            print(record)