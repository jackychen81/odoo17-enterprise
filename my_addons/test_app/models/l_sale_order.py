from odoo import api,models,fields

class LSaleOrder(models.Model):
    _name='l.sale.order'
    _order='id desc'
    _description = 'My Sales Order'

#    @api.depends('note') #当compute的store为True时，必须添加@api.depends()
#    def _compute_name(self):
#        print(self)
#        for record in self:
#            print(record.state + ":" + str(record.id))
#            if record.state and record.id:
#                record.name = f'{record.state}/{str(record.id)}'
#            else:
#                record.name = 'New Order'

    name = fields.Char(string='单号',help='这是我的单号')
    note = fields.Html(string='备注',required=True)
    validate = fields.Date(string='有效日期', default=fields.Date.today(), readonly=True)
#    sequence = fields.Integer(string='整数')
#    qty = fields.Float(string='浮点数',copy=False)
#    is_bool = fields.Boolean(string='布尔')
    payment_term = fields.Selection([('now','立即付款'),
                              ('1day','1天'),
                              ('10days','10天')],string='付款条款',default='now')
    partner_id = fields.Many2one('res.partner',string='客户')
#    date_02 = fields.Datetime(string='时间日期',default=fields.Datetime.now())
#    image = fields.Image(string='图片')
#     binary = fields.Binary(string='文件')
    line_ids = fields.One2many('l.sale.order.line','order_id')#该字段不会存储到数据库
    status = fields.Selection([('draft','草稿'),('confirm','确认')],string='状态')

    def open_wizard(self):
        #for record in self:
            return {
                'type': 'ir.actions.act_window',  # 动作类型为窗口动作 [reference:0]
                'res_model': 'l.sale.order.wizard',  # 向导模型的 _name [reference:1]
                'view_mode': 'form',  # 以表单模式打开 [reference:2]
                'target': 'new',  # 以弹窗形式显示 [reference:3]
                'view_id': False,  # 使用模型的默认视图
                'context': {
                    'active_ids': self.ids,  # 传递当前选中记录的ID [reference:4]
                    'active_model': self._name,  # 传递当前模型名称
                }
            }

