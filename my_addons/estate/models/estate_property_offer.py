from datetime import timedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EstatePropertyOffer(models.Model):
    _name = 'estate.property.offer'
    _description = 'My Property Offer'
    _order = 'price desc'

    property_id = fields.Many2one('estate.property',string='Property',ondelete="cascade",required=True)
    price = fields.Float(string="Price")
    status = fields.Selection([('accept', 'Accept'),('refuse','Refuse')],readonly=True,string="Status",copy=False)
    partner_id = fields.Many2one('res.partner',string="Parent",required=True)
    validity = fields.Integer(string="Validity",default=7)
    date_deadline = fields.Date(string="Deadline",compute="_compute_date_deadline",inverse="_inverse_date_deadline")
    property_type_id = fields.Many2one(related='property_id.property_type_id',store=True)

    @api.depends("create_date","validity")
    def _compute_date_deadline(self):
        for record in self:
            if record.create_date and record.validity:
                record.date_deadline = record.create_date + timedelta(days=record.validity)
            else:
                record.date_deadline = fields.Date.today() + timedelta(days=record.validity)


    def _inverse_date_deadline(self):
        for record in self:
            if record.date_deadline and record.date_deadline > record.create_date.date():
                record.validity = (record.date_deadline - record.create_date.date()).days
            else:
                raise ValidationError("DeadLine不能小于当前日期")

    def action_accept(self):
        for record in self:
            record.status = 'accept'
            record.property_id.status = 'offer_accepted'
            record.property_id.selling_price = record.price
            record.property_id.partner_id = self.partner_id

    def action_refuse(self):
        for record in self:
            record.status = 'refuse'
            record.property_id.status = 'offer_received'

    _sql_constraints = [
        ('check_price','CHECK(price > 0)','An offer price must be strictly positive')
    ]

    @api.constrains('status')
    def _check_only_one_accept(self):
        for order in self.mapped('property_id'):
            accept_lines = order.offer_ids.filtered(lambda l: l.status == 'accept')
            if len(accept_lines) > 1:
                raise ValidationError("每个订单只能有一条接受状态的明细行！")

    def write(self, vals):
        if 'status' in vals and vals['status'] == 'accept':
            for record in self:
                other_lines = record.property_id.offer_ids - record
                # 注意：避免在 other_lines 中可能包含当前记录（上面已排除）
                other_lines.write({'status': 'refuse'})
        return super().write(vals)

    #作用：装饰器，表示该方法可以一次处理多个记录的创建（批量创建）。它会接收一个字典列表 vals_list，每个字典对应一条要创建的记录。相比 @api.model，此装饰器能提升批量创建的性能。
    @api.model_create_multi
    #作用：重写模型的原生 create 方法。当通过 Odoo 创建该模型的记录时，会调用此方法（而不是父类的 create）。参数 vals_list 是一个列表，每个元素是包含字段初始值的字典。
    def create(self,vals_list):
        """vals_list为当前需要创建行的数据，在创建报价时，将房屋状态设置为offer_received,如果用户尝试输入一个低于现有报价时，则引发错误"""
        # 先校验所有记录，确保数据合法
        for vals in vals_list:
            #作用：从 vals 字典中获取 property_id 字段的值（即关联的房产记录的 ID）。如果该字段未提供，则返回 None。
            property_id = vals.get('property_id')
            if not property_id:
                continue  # 或抛出错误，视业务需求
            #作用：使用 browse 方法根据 property_id 获取对应的 estate.property 记录对象。如果 property_id 是 None，则 property 将是一个空记录集
            property = self.env['estate.property'].browse(property_id)
            #作用：从 vals 中获取 price 字段的值（报价金额）。
            price = vals.get('price')
            if price < property.best_price:
                raise ValidationError("新报价必须大于现有报价")
            # 注意：不要在这里直接修改 property.state，而是在创建完成后统一处理
        # 调用父类创建所有记录
        records = super().create(vals_list)
        # 创建成功后，将关联的房产状态改为 'offer_received'
        for record in records:
            if record.property_id:
                record.property_id.status = 'offer_received'
                print(record.property_id.status)
        return records

