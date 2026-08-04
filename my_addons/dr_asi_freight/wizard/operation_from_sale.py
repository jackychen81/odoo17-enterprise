# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)

class OperationFromSaleWizard(models.TransientModel):

    _name = "operation.from.sale.wizard"
    _description = "Operation from Sale Wizard"


    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    from_company_id = fields.Many2one('res.company', string='From Company', required=True, default=lambda self: self.env.company)

    sale_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    direction = fields.Selection([('export','Export'),('import','Import'), ('inland', 'Inland')], string='Direction', required=True)

    customer_id = fields.Many2one('res.partner', string='Customer', required=True)
    operation_incoterm_id = fields.Many2one('freight.incoterms', string='Incoterm')
    transport = fields.Selection([
        ('ocean', 'Ocean'),
        ('air', 'Air'),
        ('rail', 'Rail'),
        ('truck', 'Truck'),
    ], string='Transport', required=True)

    operation = fields.Selection([('direct', 'Direct'), ('house', 'House'), ('master', 'Master'), ('house_master', 'House + Master')], string='Operation', required=True)

    pol_id = fields.Many2one('freight.port', string='POL', required=True)
    pod_id = fields.Many2one('freight.port', string='POD', required=True)

    container_type_id = fields.Many2one('freight.package', string='Container Types', domain="[('container', '=', True)]")
    container_count = fields.Integer(string='Container Count', default=1)
    salesperson_id = fields.Many2one('res.partner', string='Salesperson', domain=[('type', '=', 'salesperson')])

    volume = fields.Float(string='Volume')
    gross_weight = fields.Float(string='Gross Weight')
    number_of_packages_on_sale = fields.Char(string='Number of Packages', related='sale_id.number_of_packages')
    number_of_packages = fields.Integer(string='Number of Packages')
    package_type = fields.Many2one('freight.package', string='Package Type', domain="[('container', '=', False)]")

    place_of_receipt_id = fields.Many2one('res.partner', string='Place of Receipt')
    place_of_delivery_id = fields.Many2one('res.partner', string='Place of Delivery')
    shipping_for = fields.Selection([('client','Client'),('agent','Agent')], string='Shipping For', required=True)


    def create_operation_from_sale(self):
        for wizard in self:
            operation_id = self.env['freight.operation'].create({
                'company_id': wizard.company_id.id,
                'from_company_id': wizard.from_company_id.id,
                'sale_order_id': wizard.sale_id.id,
                'direction': wizard.direction,
                'shipping_for': wizard.shipping_for,
                'customer_id': wizard.customer_id.id,
                'incoterm': wizard.operation_incoterm_id.id,
                'transport': wizard.transport,
                'operation': wizard.operation,
                'source_location_id': wizard.pol_id.id,
                'destination_location_id': wizard.pod_id.id,
                'salesperson_id': wizard.salesperson_id.id,
                'volume': wizard.volume,
                'gross_weight': wizard.gross_weight,
                'package_count': wizard.number_of_packages,
                'package_type': wizard.package_type.id,
                'cargo_receiving_location_print': wizard.place_of_receipt_id.display_name,
                'final_destination_print': wizard.place_of_delivery_id.display_name,
            })

            operation_id.onchange_customer_id()
            operation_id._onchange_source_location_id()
            operation_id._onchange_place_of_receipt()
            operation_id._onchange_destination_location_id()

            for line in wizard.sale_id.order_line:
                if line.product_id:
                    self.env['freight.operation.charge'].create({
                        'direction': 'in',
                        'sale_line_id': line.id,
                        'shipment_id': operation_id.id,
                        'product_id': line.product_id.id,
                        'description': line.name,
                        'quantity': line.product_uom_qty,
                        'product_uom_id': line.product_uom.id,
                        'amount': line.price_unit,
                        'amount_currency_id': line.currency_id.id,
                    })

            if wizard.container_type_id and wizard.container_count:
                self.env['freight.operation.container'].create({
                    'freight_operation_id': operation_id.id,
                    'package_type_id': wizard.container_type_id.id,
                    'quantity': wizard.container_count,
                })

            return {
                'name': _('Operation'),
                'view_mode': 'form',
                'res_model': 'freight.operation',
                'res_id': operation_id.id,
                'type': 'ir.actions.act_window',
                'target': 'current',
            }



