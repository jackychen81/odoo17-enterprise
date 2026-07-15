from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

class EstateProperty(models.Model):
    _name = 'estate.property'
    _description = 'Estate Property'
    _order = 'id desc'

    @api.depends("living_area","garden_area")
    def _compute_total_area(self):
        for record in self:
            if record.living_area and record.garden and record.garden_area:
                record.total_area = record.living_area + record.garden_area
            elif record.living_area and not record.garden:
                record.total_area = record.living_area
            else:
                record.total_area = 0

    @api.onchange("garden")
    def _onchange_garden(self):
        """onchange不会遍历self。depends回遍历self，需要for循环"""
        if self.garden:
            self.garden_area = 10
            self.total_area = self.living_area + self.garden_area
        else:
            self.garden_area = 0
            self.total_area = self.living_area + self.garden_area

    name = fields.Char(string='Title',required=True)
    expected_price = fields.Float(string='期望价格',required=True)
    active = fields.Boolean(string='Active')
    available_date = fields.Date(string='Available Date',default=fields.Date.today())
    selling_price = fields.Float(string='Selling Price',readonly=True)
    description = fields.Html(string='Description')
    postcode = fields.Char(string='Postcode')
    status = fields.Selection([('new','New'),('offer_received','Offer Received'),('offer_accepted','Offer Accepted'),('sold','Sold'),('canceled','Canceled')],
                              string='Status',default='new')
    partner_id = fields.Many2one('res.partner', string='Buyer', )
    property_type_id = fields.Many2one('estate.property.type',string='Property Type')
    seller_id = fields.Many2one('res.users',string='Seller',default=lambda self: self.env.user.id)
    property_tag_ids = fields.Many2many('estate.property.tag',string='Property Tags')
    offer_ids = fields.One2many('estate.property.offer','property_id',string='Offers')
    best_price = fields.Float(string='Best Offer',compute="_compute_best_price",readonly=True)
    garden = fields.Boolean(string='Garden')
    living_area = fields.Integer(string='Living Area')
    garden_area = fields.Integer(string='Garden Area')
    total_area = fields.Integer(string='Total Area',compute="_compute_total_area",readonly=True,store=True)
    alert = fields.Boolean(string='Alert')

    @api.depends("offer_ids.price")
    def _compute_best_price(self):
        """计算best_price"""
        for record in self:
            if record.offer_ids:
                record.best_price = max(record.offer_ids.mapped("price"))
                #_price = record.offer_ids.mapped("price")
                #price_str = ','.join(str(p) for p in _price)
                #print(price_str)
            else:
                record.best_price = 0.0
                record.status = 'new'

    @api.onchange("alert")
    def _onchange_alert(self):
        if self.alert:
            return {'warning':{
                'title': "警告",
                'message': "不许动！"
                }
            }
        return None

    def sold_action(self):
        for record in self:
            if record.status == 'offer_accepted':
                record.status = 'sold'
            else:
                raise UserError("报价未确认不能出售")

    def canceled_action(self):
        for record in self:
            if record.status != 'sold':
                record.status = 'canceled'
                record.offer_ids.status = 'refuse'
            else:
                raise UserError("状态为已出售不能取消")

    _sql_constraints = [
        ('check_expected_price','CHECK(expected_price > 0)','A property expected price must be strictly positive'),
        ('check_selling_price','CHECK(selling_price >= 0)','A property selling price must be positive')
    ]

    # @api.depends("offer_ids")
    # def _compute_status(self):
    #     """如有offer_ids，status改为offer_received，否则status为new，selling_price=0.0,partner_id为空"""
    #     for record in self:
    #         if record.offer_ids:
    #             record.status = 'offer_received'
    #         else:
    #             record.status = 'new'
    #             record.selling_price = 0.0
    #             record.partner_id = ""

    @api.constrains('selling_price','expected_price')
    def _check_selling_price(self):
        """根据selling_price，expected_price，售价不能低于期望价格的90%"""
        for record in self:
            if record.selling_price and record.expected_price:
                if record.selling_price < record.expected_price * 0.9:
                    raise ValidationError("The selling price cannot be lower than 90% of the expected price")

    @api.ondelete(at_uninstall=False)
    def _unlink_except_new_canceled(self):
        """不能删除状态为新建或者取消的订单"""
        for record in self:
            if record.status not in('new','canceled'):
                raise UserError("不能删除状态为新建或者取消的订单")