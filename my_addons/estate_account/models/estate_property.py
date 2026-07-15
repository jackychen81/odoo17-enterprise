from odoo import Command,models

class EstateProperty(models.Model):
    _inherit = 'estate.property'

    def sold_action(self):
        #print("this is a child class")
        vals = {
            'partner_id':self.partner_id.id,
            'move_type':'out_invoice',
            'invoice_line_ids':[
                Command.create({
                    'name':'销售额',
                    'quantity':1,
                    'tax_ids':[1],
                    'price_unit':self.selling_price,
                }),
                Command.create({
                    'name': 'administrative fees',
                    'quantity': 1,
                    'price_unit': 100,
                })
            ]
        }
        self.env["account.move"].create(vals)
        #return super().sold_action()