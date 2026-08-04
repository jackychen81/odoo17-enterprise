# -*- coding: utf-8 -*-
import logging
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError
from random import choice
from string import digits
from json import dumps
import re
import json
import datetime
import requests

_logger = logging.getLogger(__name__)

class ResPartner(models.Model):
    _inherit = 'res.partner'

    shipper = fields.Boolean(string='Is a Vendor', default=False, help="Check this box if this contact is a vendor.")

class ShipmentStage(models.Model):
    _name = 'shipment.stage'
    _description = 'shipment Stage'
    _order = 'sequence, id'
    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer('Sequence', default=10)

class ShipmentLog(models.Model):
    _name = 'shipment.log'
    _description = 'Shipment Stage'
    _order = 'date, id'

    date = fields.Date('Date')
    step = fields.Selection(
        [
            ('empty_to_shipper', 'Empty to Shipper'),
            ('gate_in', 'Gate In'),
            ('loading', 'Loading'),
            ('departure', 'Departure'),
            ('arrival', 'Arrival'),
            ('discharge', 'Discharge'),
            ('gate_out', 'Gate Out'),
            ('empty_return', 'Empty Return'),
            ('delivery', 'Delivery')
        ],
        string='Step')
    location = fields.Char(required=True, translate=True)
    description = fields.Char(required=True, translate=True)
    # Raw ShipsGo movement event code (EMSH, GTIN, LOAD, ...). Set only on entries
    # imported from the ShipsGo tracking API; empty for manually added entries.
    shipsgo_event = fields.Char(string='Shipsgo Event', readonly=True)
    shipment_id = fields.Many2one('freight.operation', string='Shipment ID')

class SaleOrder(models.Model):
    _inherit = 'sale.order'
    freight_id = fields.Many2one('freight.operation', string='Freight')

class FreightChargePlan(models.Model):
    _name = 'freight.charge.plan'
    _description = 'Freight Charge Plan'

    name = fields.Char(required=True, translate=True)
    direction = fields.Selection([('in', 'In'), ('out', 'Out')], string='Direction', required=True)
    company_ids = fields.Many2many('res.company', string='Companies', help='Show for all companies if left empty')
    item_ids = fields.One2many('freight.charge.plan.item', 'plan_id', string='Items')

class FreightChargePlanItem(models.Model):
    _name = 'freight.charge.plan.item'
    _description = 'Freight Charge Plan Item'
    _rec_name = 'description'

    name = fields.Char(translate=True)
    product_id = fields.Many2one('product.product', string='Product', required=True)
    description = fields.Char()
    quantity = fields.Float('Quantity')
    product_uom_id = fields.Many2one(
        comodel_name='uom.uom',
        string='UoM',
        compute='_compute_product_uom_id', store=True, readonly=False, precompute=True,
        domain="[('category_id', '=', product_uom_category_id)]",
        ondelete="restrict",
    )

    @api.depends('product_id', 'plan_id.company_ids')
    def _compute_product_uom_id(self):
        for charge in self:
            charge.product_uom_id = charge.product_id.uom_id

            if charge.plan_id.direction == 'in':
                    #look for a 0% sale tax in system for that company
                    tax_ids = self.env['account.tax'].search([('amount', '=', 0), ('type_tax_use', '=', 'sale'), ('company_id', '=', charge.plan_id.company_ids.ids)])
                    charge.tax_ids = tax_ids
            if charge.plan_id.direction == 'out':
                #look for a 0% purchase tax in system for that company
                tax_ids = self.env['account.tax'].search([('amount', '=', 0), ('type_tax_use', '=', 'purchase'), ('company_id', '=', charge.plan_id.company_ids.ids)])
                charge.tax_ids = tax_ids
            
    product_uom_category_id = fields.Many2one(
        comodel_name='uom.category',
        related='product_id.uom_id.category_id',
    )
    amount = fields.Float('Amount')
    tax_ids = fields.Many2many('account.tax', string='Taxes')
    amount_currency_id = fields.Many2one('res.currency', string='Currency')
    partner_id = fields.Many2one('res.partner', string='Partner')
    plan_id = fields.Many2one('freight.charge.plan', string='Charge Plan')

    @api.onchange('product_id')
    def onchange_product_id(self):
        for item in self:
            item.description = item.product_id.name


class FreightOperationCharge(models.Model):
    _name = 'freight.operation.charge'
    _description = 'Freight Operation Charge'
    _rec_name = 'description'


    def copy(self, default=None):
        raise UserError(_('Duplicating charge is not allowed.'))

    product_id = fields.Many2one('product.product', string='Product', required=True)
    sale_line_id = fields.Many2one('sale.order.line', string='Sale Line')
    invoice_line_id = fields.Many2one('account.move.line', string='Invoice Line')
    invoice_line_currency_id = fields.Many2one('res.currency', related='invoice_line_id.currency_id', string='Invoice Line Currency')
    invoice_line_balance = fields.Monetary('Invoice Line Balance', related='invoice_line_id.balance', currency_field='invoice_line_currency_id')
    invoice_line_tax = fields.Monetary('Invoice Line Tax', related='invoice_line_id.tax_base_amount', currency_field='invoice_line_currency_id')
    invoice_line_amount_in_currency = fields.Monetary('Invoice Line Amount in Currency', related='invoice_line_id.amount_currency', currency_field='invoice_line_currency_id')
    invoice_id = fields.Many2one('account.move', related='invoice_line_id.move_id', string='Invoice', store=True)
    invoice_local_accounting_date = fields.Date(related='invoice_id.local_accounting_date', string='Invoice Local Accounting Date', store=True)

    invoice_fapiao = fields.Char(related='invoice_id.fapiao', string='Invoice Fapiao', store=True)
    description = fields.Char()
    quantity = fields.Float('Quantity', digits='Product Unit of Measure')
    product_uom_id = fields.Many2one(
        comodel_name='uom.uom',
        string='UoM',
        compute='_compute_product_uom_id', store=True, readonly=False, precompute=True,
        domain="[('category_id', '=', product_uom_category_id)]",
        ondelete="restrict",
    )
    company_id = fields.Many2one('res.company', string='Company', related='shipment_id.company_id', store=True)

    def action_switch_to_chinese_name(self):
        for charge in self:
            if charge.product_id.product_tmpl_id.chinese_name:
                charge.description = charge.product_id.product_tmpl_id.chinese_name

    def action_switch_to_english_name(self):
        for charge in self:
                charge.description = charge.product_id.product_tmpl_id.name

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        for charge in self:
            charge.product_uom_id = charge.product_id.uom_id
            if not charge.tax_ids:
                if charge.direction in ('in', 'ps'):
                    #look for a 0% sale tax in system for that company
                    tax_ids = self.env['account.tax'].search([('amount', '=', 0), ('type_tax_use', '=', 'sale'), ('company_id', '=', charge.company_id.id)])
                    charge.tax_ids = tax_ids
                if charge.direction == 'out':
                    #look for a 0% purchase tax in system for that company
                    tax_ids = self.env['account.tax'].search([('amount', '=', 0), ('type_tax_use', '=', 'purchase'), ('company_id', '=', charge.company_id.id)])
                    charge.tax_ids = tax_ids

    product_uom_category_id = fields.Many2one(
        comodel_name='uom.category',
        related='product_id.uom_id.category_id',
    )

    amount = fields.Float('Amount', digits='Product Price')
    amount_currency_id = fields.Many2one('res.currency', string='Currency')
    partner_id = fields.Many2one('res.partner', string='Partner', domain="[('is_company', '=', True)]")
    tax_ids = fields.Many2many('account.tax', string='Taxes', required=True)
    direction = fields.Selection([('in', 'In'), ('out', 'Out'), ('ps', 'Profit Share')], string='Direction')
    shipment_id = fields.Many2one('freight.operation', string='Shipment ID')
    shipment_etd = fields.Date('ETD', related='shipment_id.etd', store=True)
    shipment_eta = fields.Date('ETA', related='shipment_id.eta', store=True)
    shipment_customer = fields.Many2one('res.partner', related='shipment_id.customer_id', store=True)
    shipment_operation_status = fields.Selection([('draft', 'Draft'), ('confirmed', 'Confirmed'), ('in_progress', 'In Progress'), ('done', 'Done')], related='shipment_id.operation_status', store=True)
    shipment_operation = fields.Selection([('direct', 'Direct'), ('house_master', 'House Master'), ('master', 'Master'), ('direct', 'Direct')], related='shipment_id.operation', store=True)
    shipment_mbl = fields.Char('MB/L', related='shipment_id.booking_mbl_number', store=True)
    shipment_container_list = fields.Char('Container List', related='shipment_id.container_list')
    shipment_vessel = fields.Many2one('freight.vessel', related='shipment_id.vessel_id')
    shipment_airline = fields.Many2one('freight.airline', related='shipment_id.airline_id')
    shipment_gross_weight = fields.Float('Gross Weight', related='shipment_id.gross_weight')
    shipment_volume = fields.Float('Volume', related='shipment_id.volume')
    shipment_pol = fields.Many2one('freight.port', string='POL', related='shipment_id.source_location_id')
    shipment_pod = fields.Many2one('freight.port', string='POD', related='shipment_id.destination_location_id')
    shipment_container_type = fields.Text('Container Type', related='shipment_id.container_list_front_page')
    shipment_salesperson = fields.Many2one('res.partner', related='shipment_id.salesperson_id')
    shipment_operation_user = fields.Many2one('res.users', related='shipment_id.operation_user_id')
    shipment_customer_service_user = fields.Many2one('res.users', related='shipment_id.customer_service_user_id')
    price_subtotal = fields.Float(compute='_compute_amount', store=True)
    price_tax = fields.Float(compute='_compute_amount', store=True)
    price_total = fields.Float(compute='_compute_amount', store=True)
    price_total_usd = fields.Float(compute='_compute_amount', store=True)
    last_invoice_sync = fields.Datetime(compute='_compute_amount', store=True)

    @api.depends('quantity', 'amount', 'tax_ids', 'amount_currency_id', 'company_id', 'shipment_id.etd')
    def _compute_amount(self):
        usd_currency_id = self.env['res.currency'].search([('name', '=', 'USD')], limit=1)
        for charge in self:
            tax_results = self.env['account.tax']._compute_taxes([charge._convert_to_tax_base_line_dict()])
            totals = list(tax_results['totals'].values())[0]
            amount_untaxed = totals['amount_untaxed']
            amount_tax = totals['amount_tax']

            charge.update({
                'price_subtotal': amount_untaxed,
                'price_tax': amount_tax,
                'price_total': amount_untaxed + amount_tax,
                'price_total_usd': charge.amount_currency_id._convert(amount_untaxed + amount_tax, usd_currency_id, charge.company_id, charge.shipment_id.etd or fields.Date.today()),
            })

            
            account_move_line_ids = self.env['account.move.line'].sudo().search([('operation_charge_id', '=', charge.id)])
            for account_move_line_id in account_move_line_ids:
                if account_move_line_id.move_id.state == 'draft':
                    try:
                        # account_move_line_id.sudo().write({
                        #     'quantity': charge.quantity,
                        #     'price_unit': charge.amount,
                        #     'tax_ids': charge.tax_ids,
                        # })
                        _logger.info('Updating account move line: %s from bill %s', account_move_line_id.name, account_move_line_id.move_id.name)
                    except:
                        pass
                    account_move_line_id.sudo().compute_account_id()


    @api.onchange('product_uom_id')
    def onchange_product_uom_id(self):
        for charge in self:
            if charge.product_uom_id:
                # get KG uom id
                if charge.product_uom_id.name in ['kg','KG'] and charge.shipment_id.transport == 'air':
                    if charge.direction == 'in' and charge.shipment_id.ar_chargeable_weight:
                        charge.quantity = charge.shipment_id.ar_chargeable_weight
                    if charge.direction == 'out' and charge.shipment_id.ap_chargeable_weight:
                        charge.quantity = charge.shipment_id.ap_chargeable_weight        

                if charge.product_uom_id.name in ['cbm','CBM'] and charge.shipment_id.transport == 'ocean':
                    charge.quantity = charge.shipment_id.volume

                if charge.product_uom_id.name in ['cntr','CNTR'] and charge.shipment_id.operation in ['direct','house_master','master']:
                    charge.quantity = len(charge.shipment_id.freight_packages)

    def write(self, vals):
        for charge in self:
            messages = []

            if charge.direction == 'in':
                message_base = 'AR Charge ' + (charge.description or charge.product_id.name or '') + ' '
            else:
                message_base = 'AP Charge ' + (charge.description or charge.product_id.name or '') + ' '

            posted_locked_fields = ['product_id', 'quantity', 'amount', 'currency_id', 'tax_ids', 'partner_id', 'amount_currency_id', 'product_uom_id']
            for field in posted_locked_fields:
                if field in vals and charge.invoice_line_id and charge.invoice_line_id.move_id.state == 'posted':
                    raise UserError(_('You cannot change a charge that is already invoiced and posted'))

            if 'tax_ids' in vals:
                if len(charge.tax_ids.mapped('id')) > 1 and not self.env.context.get('bypass_tax_limit', False):
                    raise UserError(_('You cannot have more than one tax on a charge. (operation: %s)', charge.shipment_id.name))

            if 'description' in vals:
                if charge.invoice_line_id:
                    charge.invoice_line_id.name = vals['description']
            if 'quantity' in vals:
                messages.append(message_base + 'Quantity changed from ' + str(self.quantity) + ' to ' + str(vals['quantity']))
            if 'amount' in vals:
                messages.append(message_base + 'Amount changed from ' + str(self.amount) + ' to ' + str(vals['amount']))
            if 'currency_id' in vals:
                currency_id = self.env['res.currency'].sudo().browse(vals['currency_id'])
                messages.append(message_base + 'Currency changed from ' + str(self.currency_id.name) + ' to ' + str(currency_id.name))
            if messages:
                self.env['freight.operation.history'].sudo().create({
                    'operation_id': charge.shipment_id.id,
                    'change_time': fields.Datetime.now(),
                    'name': ', '.join(messages),
                    'user_id': self.env.uid,
                })
        res = super(FreightOperationCharge, self).write(vals)
        return res

    @api.model
    def create(self, vals):
        # check if more than 2 taxes are selected
        if 'tax_ids' in vals:
            if len(vals['tax_ids']) > 1:
                raise UserError(_('You cannot have more than one tax on a charge.'))

        res = super(FreightOperationCharge, self).create(vals)
        return res

    def _convert_to_tax_base_line_dict(self):
        """ Convert the current record to a dictionary in order to use the generic taxes computation method
        defined on account.tax.

        :return: A python dictionary.
        """
        self.ensure_one()
        return self.env['account.tax']._convert_to_tax_base_line_dict(
            self,
            partner=self.partner_id,
            currency=self.amount_currency_id,
            product=self.product_id,
            taxes=self.tax_ids,
            price_unit=self.amount,
            quantity=self.quantity,
            discount=0,
            price_subtotal=self.price_subtotal,
        )

    @api.onchange('product_id')
    def onchange_product_id(self):
        for item in self:
            item.description = item.product_id.name

    
    def unlink(self):
        for charge in self:
            if charge.invoice_line_id:
                raise UserError(_('You cannot delete a charge that is already invoiced'))
        return super().unlink()





class FreightOperationDocument(models.Model):
    _name = 'freight.operation.document'
    _description = 'Freight Operation Document'

    name = fields.Char(string='Name', compute='_compute_name', store=True)
    file = fields.Binary(string='File')
    filename= fields.Char(string='Filename')
    to_send = fields.Boolean(string='To Send', default=True)
    is_pdf = fields.Boolean(compute='_compute_name')

    def action_to_send(self):
        for document in self:
            document.to_send = True

    @api.depends('file','document_type', 'operation_id')
    def _compute_name(self):
        for document in self:
            # use the selection name not the code
            if document.file:
                try:
                    extension = '.' + document.filename.split('.')[-1]
                except:
                    extension = ''
                if document.document_type:
                    document.name = (dict(self.fields_get(['document_type'])['document_type']['selection'])[document.document_type] or '') + ' - ' + (document.operation_id.name or '')
                else:
                    document.name = document.operation_id.name or ''

                # check if document.id is an integer
                document.name = document.name + ' #' + str(document.id or '') + extension
                if extension and extension in ['.pdf','.PDF']:
                    document.is_pdf = True
                else:
                    document.is_pdf = False

            else:
                document.name = ''
                document.is_pdf = False
            

    document_type = fields.Selection(selection=[
        ('hbl_draft', 'HB/L DRAFT'),
        ('hbl_tlx', 'HB/L TLX RELEASE'),
        ('hbl_copy', 'HB/L COPY'),
        ('mbl_draft', 'MB/L DRAFT'),
        ('mbl_waybill', 'MB/L WAYBILL'),
        ('mbl_copy', 'MB/L COPY'),
        ('packing_list', 'PACKING LIST'),
        ('commercial_invoice', 'COMMERICAL INVOICE'),
        ('freight_invoice', 'FREIGHT INVOICE'),
        ('hawb', 'HAWB'),
        ('mawb', 'MAWB'),
        ('ics2', 'ICS2'),
        ('packing_list', 'PACKING LIST'),
        ('shipper_booking', 'SHIPPER BOOKING'),
        ('master_bill_booking', 'MASTER BILL BOOKING'),
        ('forwarder_cargo_receipts', 'FORWARDER CARGO RECEIPTS'),
        ('container_loading_plan', 'CONTAINER LOADING PLAN'),
        ('sales_quotation', 'SALES QUOTATION'),
        ('manifest', 'MANIFEST'),
        ('commercial_invoice', 'COMMERCIAL INVOICE'),
        ('freight_invoice', 'FREIGHT INVOICE'),
        ('carrier_booking_information', 'CARRIER BOOKING CONFIRMATION'),
        ('gl', 'G/L'),
        ('supplier_invoice', 'SUPPLIER INVOICE'),
        ('certificate_of_origin','CERTIFICATE OF ORIGIN'),
        ('msds', 'MSDS'),
        ('certification_docs', 'CERTIFICATION DOCS')
    ])
    operation_id = fields.Many2one('freight.operation', 'Shipment ID')

class FreightTrucker(models.Model):
    _name = 'freight.trucker'
    _description = 'Freight Trucker'

    name = fields.Char(string='Name')

class FreightPackageLine(models.Model):
    _name = 'freight.package.line'
    _description = 'Freight Package Line'

    tare_weight = fields.Float('Tare Weight (KG)')


    def action_add_from_house(self):
        for line in self:
            #return  action add_house_conso_wizard
            action = {
                'name': _('Add from House'),
                'type': 'ir.actions.act_window',
                'res_model': 'add.house.conso.wizard',
                'target': 'new',
                'view_mode': 'form',
                'context': {
                    'default_master_operation_id': line.shipment_id.id,
                    'default_freight_package_id': line.id,
                }
            }

            return action
            '''
            for house in line.house_bill_ids:
                for package in house.freight_packages:
                    packages.append((0, 0, {'name': package.name,
                                            'package':package.package.id,
                                            'qty': package.qty,
                                            'volume': package.volume,
                                            'gross_weight': package.gross_weight,
                                            'shipment_id':line.shipment_id.id,
                                            'type':package.type}))
            self.freight_item_lines.unlink()
            self.write({'freight_item_lines':packages})
            '''
    
    name = fields.Char(string='Description', required=True)
    transport = fields.Selection(([('air','Air'),('ocean','Ocean'),('land','Land')]), string='Transport')
    shipment_transport = fields.Selection([('ocean','Ocean'),('air','Air'),('rail','Rail'),('truck','Truck')], string='Transport', related='shipment_id.transport', store=True)
    shipment_id = fields.Many2one('freight.operation', 'Shipment ID')
    operation_id_operation = fields.Selection(related='shipment_id.operation')

    total_qty = fields.Float(compute='_compute_total_data', store=True)

    @api.depends('freight_item_lines', 'freight_item_lines.qty', 'freight_item_lines.gross_weight', 'freight_item_lines.volume')
    def _compute_total_data(self):
        for line in self:
            line.total_qty = sum(line.freight_item_lines.mapped('qty'))
            line.gross_weight = sum(line.freight_item_lines.mapped('gross_weight'))
            line.volume = sum(line.freight_item_lines.mapped('volume'))

    package = fields.Many2one('freight.package', 'Package', required=True)
    type = fields.Selection(([('dry','Dry'),('reefer','Reefer')]),string="Operation")
    volume = fields.Float('Volume (CBM)', digits=(16, 3))
    gross_weight = fields.Float('Gross Weight (KG)')
    qty = fields.Float('Quantity', required=True)
    harmonize = fields.Char('Harmonize')
    temperature = fields.Char('Temperature')
    vgm = fields.Float('VGM (KG)', help='Verified gross mass')
    carrier_seal = fields.Char('Carrier Seal')
    shipper_seal = fields.Char('Shipper Seal')
    reference = fields.Char('Reference')
    dangerous_goods = fields.Boolean('Dangerous Goods')
    class_number = fields.Char('Class Number')
    un_number = fields.Char('UN Number', help='UN numbers are four-digit numbers that identify hazardous materials, and articles in the framework of international transport')
    Package_group = fields.Char('Packaging Group:')
    imdg_code = fields.Char('IMDG Code', help='International Maritime Dangerous Goods Code')
    flash_point = fields.Char('Flash Point')
    material_description = fields.Text('Material Description')
    freight_item_lines = fields.One2many('freight.item.line', 'package_line_id')
    route_id = fields.Many2one('freight.route', 'Route')

    @api.model
    def search(self, args, offset=0, limit=None, order=None, count=False):
        if self.env.context.get('shipment_id_domain', False):
            args.append(('shipment_id', '=', self.env.context.get('shipment_id_domain', False)))
        return super(FreightPackageLine, self).search(args, offset=offset, limit=limit, order=order, count=count)

    @api.onchange('package')
    def onchange_package_id(self):
        for line in self:
            if line.shipment_id.transport == 'air':
                if not line.name and line.package.code == 'AIR':
                    line.name = 'Air Shipment'
                return {'domain': {'package': [('air', '=', True)]}}

            if line.shipment_id.transport == 'ocean':
                return {'domain': {'package': [('ocean', '=', True)]}}
            if line.shipment_id.transport == 'rail':
                return {'domain': {'package': [('land', '=', True)]}}
            if line.shipment_id.transport == 'truck':
                return {'domain': {'package': [('land', '=', True)]}}
                
    @api.onchange('shipment_id')
    def onchange_shipment_id(self):
        for line in self:
            if line.shipment_id.transport == 'air':
                return {'domain': {'package': [('air', '=', True)]}}
            if line.shipment_id.transport == 'ocean':
                return {'domain': {'package': [('ocean', '=', True)]}}
            if line.shipment_id.transport == 'land':
                return {'domain': {'package': [('land', '=', True)]}}

    @api.onchange('freight_item_lines')
    def onchange_freight_item_lines(self):
        for line in self:
            line.volume = sum(line.freight_item_lines.mapped('volume'))
            line.gross_weight = sum(line.freight_item_lines.mapped('gross_weight'))

class FreightOperationContainer(models.Model):
    _name = 'freight.operation.container'

    #get from jacky whole list
    freight_operation_id = fields.Many2one('freight.operation', 'Freight Operation')
    package_type = fields.Selection([('20','20'),('40','40'),('40HC','40HC'),('45','45')], string='Container Type')
    package_type_id = fields.Many2one('freight.package', 'Package Type')
    quantity = fields.Integer('Quantity')

class FreightOperationLoadingPlan(models.Model):
    _name = 'freight.operation.loading.plan'

class FreightItemLine(models.Model):
    _name = 'freight.item.line'
    _description = 'Freight Item Line'

    name = fields.Char(string='Description')
    master_package_id = fields.Many2one('freight.package.line', 'Master Package Line')
    house_operation_id = fields.Many2one('freight.operation', 'House Operation')
    house_item_line_id = fields.Many2one('freight.item.line', 'House Line')
    master_item_line_ids = fields.One2many('freight.item.line', 'house_item_line_id')
    master_item_line_package_id = fields.Many2one('freight.package.line', 'Master Package Line', compute="_compute_master_item_line_count", store=True)
    master_item_line_operation_id = fields.Many2one('freight.operation', related="master_item_line_package_id.shipment_id", store=True)
    master_item_line_count = fields.Integer(compute="_compute_master_item_line_count", store=True)
    
    package_count = fields.Integer('Package Count')
    package_type = fields.Many2one('freight.package', 'Package Type')
    hs_code = fields.Char('HS Code')
    undg_code = fields.Char('UNDG Code')
    cus_code = fields.Char('CUS Code')
    marks = fields.Char('Marks')
    # make sure there can be only one master_item_line_ids linked, and remove the olds one when adding a new one
    


    @api.onchange('gross_weight', 'volume')
    def onchange_volume_weight(self):
        for line in self:
            line.package_line_id.volume = sum(line.mapped('volume'))
            line.package_line_id.gross_weight = sum(line.mapped('gross_weight'))

    @api.depends('master_item_line_ids')
    def _compute_master_item_line_count(self):
        for rec in self:
            rec.master_item_line_count = len(rec.master_item_line_ids)
            if rec.master_item_line_count:
                rec.master_item_line_package_id = rec.master_item_line_ids[0].package_line_id.id
            else:
                rec.master_item_line_package_id = None
    

    package_line_id = fields.Many2one('freight.package.line', 'Shipment ID')
    shipment_transport = fields.Selection([('ocean','Ocean'),('air','Air'),('rail','Rail'),('truck','Truck')], string='Transport', related='package_line_id.shipment_id.transport', store=True)
    package = fields.Many2one('freight.package', 'Package')
    dimensions = fields.Char()
    operation_id = fields.Many2one('freight.operation', 'Shipment ID')
    operation_id_operation = fields.Selection(related='operation_id.operation')

    type = fields.Selection(([('dry','Dry'),('reefer','Reefer')]),string="Operation")
    volume = fields.Float('Volume (CBM)', digits=(16, 3))
    gross_weight = fields.Float('Gross Weight (KG)')
    net_weight = fields.Float('Net Weight (KG)')
    qty = fields.Float('Quantity')

    @api.onchange('package')
    def onchange_package_id(self):
        for line in self:
            if line.package_line_id.shipment_id.transport == 'air':
                return {'domain': {'package': [('air', '=', True)]}}
            if line.package_line_id.shipment_id.transport == 'ocean':
                return {'domain': {'package': [('ocean', '=', True)]}}
            if line.package_line_id.shipment_id.transport == 'land':
                return {'domain': {'package': [('land', '=', True)]}}

class FreightOrder(models.Model):
    _name = 'freight.order'
    _description = 'Freight Order'

    shipment_id = fields.Many2one('freight.operation', 'Shipment ID')
    transport = fields.Selection(([('air','Air'),('ocean','Ocean'),('land','Land')]), string='Transport')
    name = fields.Char(string='Description', required=True)
    package = fields.Many2one('freight.package', 'Package', required=True)
    type = fields.Selection(([('dry','Dry'),('reefer','Reefer')]),string="Operation")
    volume = fields.Float('Volume (CBM)', digits=(16, 3))
    gross_weight = fields.Float('Gross Weight (KG)')
    qty = fields.Float('Quantity')

    @api.onchange('package')
    def onchange_package_id(self):
        for line in self:
            if line.shipment_id.transport == 'air':
                return {'domain': {'package': [('air', '=', True)]}}
            if line.shipment_id.transport == 'ocean':
                return {'domain': {'package': [('ocean', '=', True)]}}
            if line.shipment_id.transport == 'land':
                return {'domain': {'package': [('land', '=', True)]}}

class FreightService(models.Model):
    _name = 'freight.service'
    _description = 'Freight Service'

    service_id = fields.Many2one('product.product', 'Service', domain="[('type','=','service')]")
    currency_id = fields.Many2one('res.currency', 'Currency')
    name = fields.Char(string='Description')
    cost = fields.Float('Cost')
    sale = fields.Float('Sale')
    qty = fields.Float('Quantity')
    partner_id = fields.Many2one('res.partner', 'Vendor')
    route_id = fields.Many2one('freight.route', 'Route')
    shipment_id = fields.Many2one('freight.operation', 'Shipment ID')
    customer_invoice = fields.Many2one('account.move')
    vendor_invoice = fields.Many2one('account.move')
    invoiced = fields.Boolean('Invoiced')
    vendor_invoiced = fields.Boolean('Vendor Invoiced')

class FreightRoute(models.Model):
    _name = 'freight.route'
    _description = 'Freight Route'

    name=fields.Char('Description', compute='compute_name')
    type = fields.Selection([('pickup', 'Pickup'), ('oncarriage', 'On Carriage'), ('precarriage', 'Pre Carriage'),('delivery', 'Delivery'), ('to_warehouse', 'To Warehouse'), ('from_warehouse', 'From Warehouse')], string='Type')
    shipment_id = fields.Many2one('freight.operation', 'Shipment ID')
    transport = fields.Selection([('air','Air'),('ocean','Ocean'),('land','Land')], string='Transport')
    ocean_shipment_type = fields.Selection([('fcl','FCL'),('lcl','LCL'),('conso', 'Conso')], string='Ocean Shipment Type')
    inland_shipment_type = fields.Selection([('ftl','FTL'),('ltl','LTL')], string='Inland Shipment Type')
    shipper_id = fields.Many2one('res.partner', 'Shipper')
    consignee_id = fields.Many2one('res.partner', 'Consignee')
    source_location_id = fields.Many2one('freight.port', 'Source Location')
    destination_location_id = fields.Many2one('freight.port', 'Destination Location')
    obl = fields.Char('OBL', help='Original Bill Of Lading')
    shipping_line_id = fields.Many2one('res.partner','Shipping Line')
    voyage_no = fields.Char('Voyage No')
    vessel_id = fields.Many2one('freight.vessel', 'Vessel')
    mawb_no = fields.Char('MAWB No')
    airline_id = fields.Many2one('freight.airline', 'Airline')
    flight_no = fields.Char('Flight No')
    datetime = fields.Datetime('Date')
    truck_ref = fields.Char('CMR/RWB#/PRO#:')
    trucker = fields.Many2one('freight.trucker', 'Trucker')
    trucker_id = fields.Many2one('fleet.vehicle', 'Trucker')
    trucker_number = fields.Char(string='Trucker No')
    etd = fields.Datetime('ETD')
    eta = fields.Datetime('ETA')
    atd = fields.Datetime('ATD')
    ata = fields.Datetime('ATA')
    package_ids = fields.One2many('freight.package.line', 'route_id')
    freight_services = fields.One2many('freight.service', 'route_id')
    main_carriage = fields.Boolean('Main Carriage')
    picking_id = fields.Many2one(
        'stock.picking',
        string='Picking'
    )
    from_warehouse_id = fields.Many2one(
        'stock.warehouse',
        'From Warehouse',
    )
    to_warehouse_id = fields.Many2one(
        'stock.warehouse',
        'To Warehouse',
    )
    from_location_id = fields.Many2one(
        'stock.location',
        'From Location'
    )
    to_location_id = fields.Many2one(
        'stock.location',
        'To Location'
    )
    partner_id = fields.Many2one(
        'res.partner',
        'Address'
    )
    shipping_date = fields.Datetime(
        'Shipping  Date'
    )
    picking_group_id = fields.Many2one(
        'procurement.group',
        string="Procurement Group",
        copy=False
    )
    
    @api.depends('transport')
    @api.onchange('trucker_id')
    def _onchange_trucker_id(self):
        if self.trucker_id:
            self.trucker_number = self.trucker_id.license_plate

    @api.model
    def create(self, values):
        id = super(FreightRoute, self).create(values)
        id.freight_services.write({'shipment_id':id.shipment_id.id})
        return id

    def write(self, vals):
        res = super(FreightRoute, self).write(vals)
        self.freight_services.write({'shipment_id': self.shipment_id.id})
        return res

    def compute_name(self):
        for line in self:
            if line.main_carriage:
                line.name = 'Main carriage'
            elif line.type:
                line.name = line.type
            else:
                line.name = '/'

    def _get_picking_type_in(self):
        picking_type = self.env['stock.picking.type'].search([('code', '=', 'incoming'), ('warehouse_id', '=', self.to_warehouse_id.id),('warehouse_id.company_id', '=', self.env.company.id)])
        if not picking_type:
            picking_type = self.env['stock.picking.type'].search([('code', '=', 'incoming'), '|', ('warehouse_id', '=', self.to_warehouse_id.id), ('warehouse_id', '=', False)])
        return picking_type[:1]

    def _get_picking_type_out(self):
        picking_type = self.env['stock.picking.type'].search([('code', '=', 'outgoing'), ('warehouse_id', '=', self.from_warehouse_id.id),('warehouse_id.company_id', '=', self.env.company.id)])
        if not picking_type:
            picking_type = self.env['stock.picking.type'].search([('code', '=', 'outgoing'), '|', ('warehouse_id', '=', self.from_warehouse_id.id), ('warehouse_id', '=', False)])
        return picking_type[:1]
    
    def _get_destination_location(self, picking_type_id):
        self.ensure_one()
        return picking_type_id.default_location_dest_id.id
    
    def _get_src_location(self, picking_type_id):
        self.ensure_one()
        return picking_type_id.default_location_src_id.id

    #                  CREATE STOCK PICKING IN

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty):
        self.ensure_one()
#        self._check_orderpoint_picking_type()
        product = self.shipment_id.operation_product_id.with_context(lang=self.env.user.lang)
        date_planned = self.shipping_date
        return {
            'name': (self.shipment_id.name or ''),
            'product_id': product.id,
            'date': date_planned,
            'date_deadline': date_planned,
            'location_id': self.partner_id.property_stock_supplier.id,
            'location_dest_id': self._get_destination_location(picking.picking_type_id),
            'picking_id': picking.id,
            'partner_id': self.partner_id.id,
            'move_dest_ids': [],
            'state': 'draft',
            'company_id': self.env.company.id,
            'price_unit': 1.0,
            'picking_type_id': picking.picking_type_id.id,
            'group_id': self.picking_group_id.id,
            'origin': self.shipment_id.name,
            'description_picking': product.description_pickingin or self.shipment_id.name,
            'warehouse_id': self.to_warehouse_id.id,
            'product_uom_qty': 1.0,
            'product_uom': product.uom_id.id,
        }

    def _create_operation_product(self):
        product = self.env['product.product'].create({
            'name': self.shipment_id.name,
            'shipment_ok': True,
            'detailed_type': 'product',
        })
        return product

    def action_create_stock_picking_in(self):
        self._check_stock_picking()
        StockPicking = self.env['stock.picking']

        if not self.shipment_id.operation_product_id:
            self.shipment_id.operation_product_id = self._create_operation_product()
        if not self.picking_group_id:
            self.picking_group_id = self.picking_group_id.create({
                'name': self.shipment_id.name,
                'partner_id': self.partner_id.id
            })
        if not self.partner_id.property_stock_supplier.id:
            raise UserError(_("You must set a Vendor Location for this partner %s or Customer/Vendor is not set on Route", self.partner_id.name))

        picking_type_id = self._get_picking_type_in()
        pick_vals = {
            'picking_type_id': picking_type_id.id,
            'partner_id': self.partner_id.id,
            'user_id': False,
            'date': self.shipping_date,
            'origin': self.shipment_id.name,
            'location_dest_id': self._get_destination_location(picking_type_id),
            'location_id': self.partner_id.property_stock_supplier.id,
            'company_id': self.env.company.id,
            'freight_operation_id': self.shipment_id.id
        }
        picking = StockPicking.with_user(SUPERUSER_ID).create(pick_vals)
        move_vals = self._prepare_stock_move_vals(picking, 1.0, 1)
        move_id = self.env['stock.move'].create(move_vals)
        self.picking_id = picking.id

    #                  CREATE STOCK PICKING OUT 

    def _prepare_stock_move_vals_out(self, picking, price_unit, product_uom_qty):
        self.ensure_one()
#        self._check_orderpoint_picking_type()
        product = self.shipment_id.operation_product_id.with_context(lang=self.env.user.lang)
        date_planned = self.shipping_date
        return {
            'name': (self.shipment_id.name or ''),
            'product_id': product.id,
            'date': date_planned,
            'date_deadline': date_planned,
            'location_id': self._get_src_location(picking.picking_type_id),
            'location_dest_id': self.partner_id.property_stock_customer.id,
            'picking_id': picking.id,
            'partner_id': self.partner_id.id,
            'move_dest_ids': [],
            'state': 'draft',
            'company_id': self.env.company.id,
            'price_unit': 1.0,
            'picking_type_id': picking.picking_type_id.id,
            'group_id': self.picking_group_id.id,
            'origin': self.shipment_id.name,
            'description_picking': product.description_pickingin or self.shipment_id.name,
            'warehouse_id': self.from_warehouse_id.id,
            'product_uom_qty': 1.0,
            'product_uom': product.uom_id.id,
        }

    def action_create_stock_picking_out(self):
        self.ensure_one()
        self._check_stock_picking()
        StockPicking = self.env['stock.picking']

        if not self.shipment_id.operation_product_id:
            self.shipment_id.operation_product_id = self._create_operation_product()
        if not self.picking_group_id:
            self.picking_group_id = self.picking_group_id.create({
                'name': self.shipment_id.name,
                'partner_id': self.partner_id.id
            })
        if not self.partner_id.property_stock_customer.id:
            raise UserError(_("You must set a Customer Location for this partner %s", self.partner_id.name))

        picking_type_id = self._get_picking_type_out()
        pick_vals = {
            'picking_type_id': picking_type_id.id,
            'partner_id': self.partner_id.id,
            'user_id': False,
            'date': self.shipping_date,
            'origin': self.shipment_id.name,
            'location_dest_id': self.partner_id.property_stock_customer.id,
            'location_id': self._get_src_location(picking_type_id),
            'company_id': self.env.company.id,
            'freight_operation_id': self.shipment_id.id
        }
        picking = StockPicking.with_user(SUPERUSER_ID).create(pick_vals)
        move_vals = self._prepare_stock_move_vals_out(picking, 1.0, 1)
        move_id = self.env['stock.move'].create(move_vals)
        self.picking_id = picking.id


    @api.model
    def create(self, values):
        res = super(FreightRoute, self).create(values)
        if res.type == 'to_warehouse':
            res.action_create_stock_picking_in()
        elif res.type == 'from_warehouse':
            res.action_create_stock_picking_out()
        return res

    @api.onchange('type')
    def onchange_type(self):
        for line in self:
            if line.type == 'precarriage':
                line.destination_location_id = line.shipment_id.source_location_id
            if line.type == 'oncarriage':
                line.source_location_id = line.shipment_id.destination_location_id

    def _check_stock_picking(self):
        if self.picking_id:
            raise ValidationError(_('You have already created stock picking once %s') %(self.picking_id.name))


class FreightRouteService(models.Model):
    _name = 'freight.route.service'
    _description = 'Freight Route Service'

    service_id = fields.Many2one('product.product', 'Service', domain="[('type','=','service')]")
    currency_id = fields.Many2one('res.currency', 'Currency')
    name = fields.Char(string='Description')
    cost = fields.Float('Cost')
    sale = fields.Float('Sale')
    partner_id = fields.Many2one('res.partner', 'Vendor')

class FreightPort(models.Model):
    _name = 'freight.port'
    _description = 'Freight Port'

    code = fields.Char(string='Code')
    iata_code = fields.Char(string='IATA')

    name = fields.Char(string='Name')
    country = fields.Many2one('res.country', 'Country')
    state = fields.Many2one('res.country.state', 'Fed. State', domain="[('country_id', '=', country)]")
    air = fields.Boolean(string='Air')
    ocean = fields.Boolean(string='Ocean')
    land = fields.Boolean(string='Land')
    active = fields.Boolean(default=True, string='Active')
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)

    @api.depends('iata_code', 'code', 'name')
    def _compute_display_name(self):
        for line in self:
            if line.air == True:
                line.display_name = (line.iata_code or '') + ' - ' + (line.name or '')
            else:
                line.display_name = (line.code or '') + ' - ' + (line.name or '')

    @api.model
    def name_search(self, name, args=None, operator='ilike', limit=100):
        if name:
            args = args or []
            args = ['|', ('code', operator, name), ('name', operator, name)] + args
        return super(FreightPort, self).name_search(name='', args=args, operator=operator, limit=limit)


class FreightVessel(models.Model):
    _name = 'freight.vessel'
    _description = 'Freight Vessel'

    code = fields.Char(string='Code')
    name = fields.Char(string='Name')
    global_zone = fields.Char(string='Global Zone')
    country = fields.Many2one('res.country', 'Country')
    active = fields.Boolean(default=True, string='Active')

class FreightAirline(models.Model):
    _name = 'freight.airline'
    _description = 'Freight Airline'

    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)
    code = fields.Char(string='Code')
    name = fields.Char(string='Name')
    icao = fields.Char(string='ICAO')
    country = fields.Many2one('res.country', 'Country')
    active = fields.Boolean(default=True, string='Active')

    #search name by code,name
    @api.model
    def name_search(self, name, args=None, operator='ilike', limit=100):
        if name:
            args = args or []
            args = ['|', ('code', operator, name), ('name', operator, name)] + args
        return super(FreightAirline, self).name_search(name='', args=args, operator=operator, limit=limit)

    @api.depends('name', 'code')
    def _compute_display_name(self):
        for line in self:
            line.display_name = (line.code or '')

class FreightShippingline(models.Model):
    _name = 'freight.shippingline'
    _description = 'Freight Shippingline'
    _rec_name = 'code'
    
    code = fields.Char(string='Code')
    scac_code = fields.Char(string='SCAC')
    shipsgo_code = fields.Char(string='Shipsgo Code')
    name = fields.Char(string='Name')
    country = fields.Many2one('res.country', 'Country')
    active = fields.Boolean(default=True, string='Active')
    eori = fields.Char(string='EORI')
    ics2_ready = fields.Boolean(string='ICS2 Ready')
    ics2_keep_scac_code = fields.Boolean(string='ICS2 Keep SCAC Code')

class FreightIncoterms(models.Model):
    _name = 'freight.incoterms'
    _description = 'Freight Incoterms'

    code = fields.Char(string='Code')
    name = fields.Char(string='Name',  help="International Commercial Terms are a series of predefined commercial terms used in international transactions.")
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)
    active = fields.Boolean(default=True, string='Active')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = line.code

    # search by code (even as many2one)
    @api.model
    def name_search(self, name, args=None, operator='ilike', limit=100):
        if name:
            args = args or []
            args = ['|', ('code', operator, name), ('name', operator, name)] + args
        return super(FreightIncoterms, self).name_search(name='', args=args, operator=operator, limit=limit)

class FreightPackage(models.Model):
    _name = 'freight.package'
    _description = 'Freight Package'
    _order = 'sequence'

    code = fields.Char(string='Code')
    name = fields.Char(string='Name')
    container = fields.Boolean('Is Container?')
    refrigerated = fields.Boolean('Refrigerated')
    active = fields.Boolean(default=True, string='Active')
    size = fields.Float('Size')
    volume = fields.Float('Volume', digits=(16, 3))
    air = fields.Boolean(string='Air')
    ocean = fields.Boolean(string='Ocean')
    land = fields.Boolean(string='Land')
    teu = fields.Float('TEU')
    sequence = fields.Integer('Sequence')

class FreightMoveType(models.Model):
    _name = 'freight.move.type'
    _description = 'Freight Move Type'

    code = fields.Char(string='Code')
    name = fields.Char(string='Name')
    active = fields.Boolean(default=True, string='Active')
