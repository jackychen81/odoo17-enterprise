from odoo import fields,models,api

class LSaleOrderLine(models.Model):
    _name = 'l.sale.order.line'
    _description = '测试销售单明细行'

    @api.depends('unit_price','qty')
    def _compute_total_amount(self):
        for order in self:
            if order.qty and order.unit_price:
                order.total_amount = order.qty * order.unit_price
            else:
                order.total_amount = 0

    name = fields.Char(string='明细行')
    # ondelete="set null"默认/可以省略不写，不删除行信息。ondelete="cascade",删除表头同时删除表体。ondelete="restrict",在表体有数据时禁止删除表头。
    order_id = fields.Many2one('l.sale.order',ondelete="cascade")
    product_id = fields.Many2one('product.product')
    unit_price = fields.Float(string='单价',digits='Product Price')
    qty = fields.Float(string='数量')
    total_amount = fields.Float(string='总价',digits='Product Price',compute='_compute_total_amount',store=True)
    tax_ids = fields.Many2many('account.tax',
                               'account_tax_l_sale_order_line_rel',
                               'l_sale_order_line_id',
                               'account_tax_id',
                               string='税项')
    def add_button(self):
        """创建新税率到account_tax表中，并且添加该税率引用到l_sale_order_line中间表的tax_id字段上"""
        self.tax_ids = [(0,0,{'name':'21%','amount':21.0})]

    def update_button(self):
        """更新指定id税率到account_tax表中，并且更改后的税率引用到l_sale_order_line中间表的tax_id字段上"""
        for tax in self.tax_ids:
            if tax.name =='21%':
                self.tax_ids = [(1, tax.id, {'name': '4%', 'amount': 4.0})]

    def del_button(self):
        """删除指定id税率从account_tax表中，并且也删除该税率引用到l_sale_order_line中间表的tax_id字段上"""
        for tax in self.tax_ids:
            print(tax.name)
            if tax.name =='4%':
                self.tax_ids = [(2, tax.id, 0)]

    def remove_button(self):
        """删除该税率引用到l_sale_order_line中间表的tax_id字段上,但不会删除指定id税率从account_tax表中"""
        for tax in self.tax_ids:
            if tax.name =='4%':
                self.tax_ids = [(3,tax.id,0)]

    def import_button(self):
        """引入account_tax已有的tax_id到l_sale_order_line中间表的tax_id字段上"""
        self.tax_ids = [(4,7,0)]

    def remove_all_button(self):
        """移除中间表里所有该行相关的tax_id"""
        self.tax_ids = [(5, 0, 0)]

    def replace_button(self):
        """替换该行所有的tax_id,相当于先执行self.tax_ids = [(5, 0, 0)]，再执行self.tax_ids = [(4,7,0)]"""
        self.tax_ids = [(6, 0, [1,2,3,7,9])]