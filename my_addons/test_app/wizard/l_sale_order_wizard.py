from odoo import fields,models

class LSaleOrderWizard(models.TransientModel):
    _name = 'l.sale.order.wizard'
    _description = 'L Sale Order Wizard'

    name = fields.Char(string='我是第一个向导')
    type = fields.Selection([('A','型号1'),('B','型号2')],string='类型',default='A')