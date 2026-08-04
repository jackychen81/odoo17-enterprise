# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

class SaleOrder(models.Model):
    _inherit = 'sale.order'
    
    is_movers = fields.Boolean(string="Movers Order")
    direction = fields.Selection([('export','Export'),('import','Import'), ('inland', 'Inland')], string='Direction')
    freight_operation_ids = fields.One2many('freight.operation', 'sale_order_id', string='Operations')

    # action to return the mail.message list view with only the message associated current order
    def action_display_messages(self):
        for order in self:
            return {
                'name': _('Messages'),
                'view_mode': 'tree,form',
                'res_model': 'mail.message',
                'domain': [('model', '=', 'sale.order'), ('res_id', '=', order.id)],
                'type': 'ir.actions.act_window',
            }

    def action_operation_from_sale(self):
        for rec in self:
            # open wizard
            # to set add default:
            '''
    container_count = fields.Integer(string='Container Count', default=1)
    salesperson_id = fields.Many2one('res.partner', string='Salesperson', domain=[('type', '=', 'salesperson')])

    volume = fields.Float(string='Volume')
    gross_weight = fields.Float(string='Gross Weight')
    number_of_packages = fields.Integer(string='Number of Packages')
    place_of_receipt = fields.Char(string='Place of Receipt')
    place_of_delivery = fields.Char(string='Place of Delivery')
            '''
            action = {
                'name': _("Operation from Sale"),
                'type': 'ir.actions.act_window',
                'res_model': 'operation.from.sale.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_sale_id': rec.id,
                    'default_direction': rec.direction,
                    'default_customer_id': rec.partner_id.id,
                    'default_operation_incoterm_id': rec.operation_incoterms_id.id,
                    'default_transport': rec.shipment_method,
                    'default_pol_id': rec.pol_id.id,
                    'default_pod_id': rec.pod_id.id,
                    'default_container_type_id': rec.container_type_id.id,
                    'default_container_count': rec.container_count,
                    'default_salesperson_id': rec.user_id.partner_id.id,
                    'default_volume': rec.cbm,
                    'default_gross_weight': rec.gross_weight,
                    'default_number_of_packages_on_sale': rec.number_of_packages,
                    'default_place_of_receipt_id': rec.origin_address_id.id,
                    'default_place_of_delivery_id': rec.destination_address_id.id,

                }
            }
            return action

    lead_source = fields.Char()
    survey_date = fields.Date()
    proposal_date = fields.Date()
    preferred_packing_date = fields.Date()
    etd_month = fields.Char(string='ETD Month')
    etd_year = fields.Char(string='ETD Year')
    payment_made_by = fields.Char()
    cbm = fields.Float()
    shipment_method = fields.Selection([
        ('ocean', 'Ocean'),
        ('air', 'Air'),
        ('rail', 'Rail'),
        ('truck', 'Truck'),
    ], string='Shipment Method')
    subject = fields.Char(help="Subject of the order")
    ocean_shipment_type = fields.Selection([('fcl','FCL'),('lcl','LCL'),('conso_lcl', 'Conso LCL')], string='Ocean Shipment Type')
    shipment_type = fields.Char(string='Shipment Type (Movers)')
    nature_of_service = fields.Char()
    packing_time = fields.Integer(string='Packing Time (in days)')
    insurance_proposal_rate = fields.Char()
    container_type_id = fields.Many2one('freight.package', string='Container Type', domain="[('container', '=', True)]")
    container_count = fields.Float()
    operation_incoterms_id = fields.Many2one('freight.incoterms', string='Operation Incoterms')
    pol_id = fields.Many2one('freight.port', string='POL')
    pod_id = fields.Many2one('freight.port', string='POD')

    origin_address_id = fields.Many2one('res.partner', string='Origin Address')
    destination_address_id = fields.Many2one('res.partner', string='Destination Address')

    total_regular_cost_of_service = fields.Char()
    additional_costs = fields.Char()

    gross_weight = fields.Float(string='Gross Weight (KG)')
    number_of_packages = fields.Char()