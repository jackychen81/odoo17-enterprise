
import datetime
import base64
import logging
import requests

from odoo import models, fields, api, _
from odoo.exceptions import UserError

from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5

import json

_logger = logging.getLogger(__name__)


class AccountFapiao(models.Model):
    _name = 'account.fapiao'
    _description = 'Fapiao'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(copy=False, readonly=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    freight_operation_ids = fields.Many2many('freight.operation', string='Job #', compute='_compute_freight_operation_ids', store=True)

    @api.depends('account_move_ids', 'account_move_ids.freight_operation_id')
    def _compute_freight_operation_ids(self):
        for fapiao in self:
            fapiao.freight_operation_ids = fapiao.account_move_ids.mapped('freight_operation_id')

    @api.model
    def create(self, vals):
        # use sequence account.fapiao.request for the name
        vals['name'] = self.env['ir.sequence'].next_by_code('account.fapiao.request') or _('New')
        return super(AccountFapiao, self).create(vals)

    date = fields.Date()
    is_readonly = fields.Boolean(compute='_compute_is_readonly', store=False)

    def _compute_is_readonly(self):
        for fapiao in self:
            if fapiao.status in ['draft']:
                fapiao.is_readonly = False
            elif fapiao.status in ['submitted_finance', 'sent_to_jinren_cloud']:
                if self.env.user.has_group('dr_asi_freight.fapiao_manager'):
                    fapiao.is_readonly = False
                else:
                    fapiao.is_readonly = True
            else:
                fapiao.is_readonly = True

    is_fapiao_manager = fields.Boolean(compute='_compute_is_fapiao_manager', store=False)

    def _compute_is_fapiao_manager(self):
        for fapiao in self:
            
            if self.user_has_groups('dr_asi_freight.fapiao_manager'):
                fapiao.is_fapiao_manager = True
            else:
                fapiao.is_fapiao_manager = False

    finance_visible = fields.Boolean(compute='_compute_finance_visible')
    
    def _compute_finance_visible(self):
        for fapiao in self:
            if self.user_has_groups('dr_asi_freight.fapiao_manager'):
                fapiao.finance_visible = True
            else:
                fapiao.finance_visible = False

    status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted_finance', 'Submitted to Finance'),
        ('sent_to_jinren_cloud', 'Sent To Jinren Cloud'),
        ('issued', 'Issued'),
        ('void', 'Void')
    ], copy=False, default='draft')
    fapiao_number = fields.Char(readonly=True, copy=False)
    fapiao_url = fields.Char(readonly=True, copy=False)
    partner_id = fields.Many2one('res.partner', required=True, copy=False)
    partner_vat = fields.Char(related='partner_id.vat', string='VAT', store=True, readonly=True, copy=False)
    partner_invoice_name = fields.Char(related='partner_id.company_localized_name', string='Invoice Name', store=True, readonly=True, copy=False)
    account_move_ids = fields.Many2many('account.move', 'account_fapiao_move_rel', 'fapiao_id', 'move_id', string='Invoices', copy=False)
    invoice_line_ids = fields.Many2many('account.move.line', compute='_compute_invoice_line_ids')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.ref('base.CNY'), copy=False)
    original_currency_id = fields.Many2one('res.currency', copy=False)
    vat_id = fields.Many2one('account.tax', string='VAT', domain=[('type_tax_use', '=', 'sale'), ('company_id', '=', lambda self: self.company_id.id)], copy=False)
    total_amount = fields.Monetary(copy=False)
    total_vat_amount = fields.Monetary(copy=False)
    remarks = fields.Text(copy=False)
    item_title = fields.Selection([
        ('international_freight_forwarding', '国际货物运输代理服务'),
        ('local_freight_forwarding', '国内货物运输代理服务'),
        ('service', '服务费'),
        ('domestic_transportation', '代理报关服务'),
    ])
    exchange_rate = fields.Float()

    def unlink(self):
        for fapiao in self:
            if fapiao.status in ['sent_to_jinren_cloud', 'issued', 'void']:
                raise UserError(_("You cannot delete a fapiao that is already sent to Jinren Cloud or issued."))
        return super(AccountFapiao, self).unlink()

    tax_class_code = fields.Char()

    def action_generate_remarks(self):
        for fapiao in self:
            remarks = ''
            if len(fapiao.account_move_ids.mapped('freight_operation_id')) > 1:
                remarks = ', '.join(fapiao.account_move_ids.mapped('freight_operation_id').mapped('name'))
            elif len(fapiao.account_move_ids.mapped('freight_operation_id')) == 1:
                #Can we set remarks as below full message: Job Number, Package Number XX ctns, Gross Weight XX KG, Volume in CBM, Container Type, Vessle Name, ETD, POL. POD, OP Name
                freight_operation_id = fapiao.account_move_ids[0].freight_operation_id
                remarks = f'{freight_operation_id.name}, {freight_operation_id.package_count} CTNS, GW {freight_operation_id.gross_weight} KG, {freight_operation_id.volume} CBM, {freight_operation_id.container_list_front_page}, VESSEL: {freight_operation_id.vessel_id.name}, ETD: {freight_operation_id.etd}, ATD: {freight_operation_id.atd}, POL: {freight_operation_id.source_location_id.name}, POD: {freight_operation_id.destination_location_id.name}, OP NAME: {freight_operation_id.operation_user_id.name }'
            fapiao.remarks = remarks

    @api.onchange('item_title')
    def _onchange_item_title(self):
        for fapiao in self:
            if fapiao.item_title == 'international_freight_forwarding':
                fapiao.tax_class_code = '30408020102'
            elif fapiao.item_title == 'service':
                fapiao.tax_class_code = '30499000'
            elif fapiao.item_title == 'local_freight_forwarding':
                fapiao.tax_class_code = '30408020101'
            if fapiao.item_title == 'domestic_transportation':
                fapiao.tax_class_code = '30408020200'

    @api.onchange('account_move_ids')
    def _onchange_account_move_ids(self):
        for fapiao in self:
            if fapiao.status not in ['issued', 'void']:
                remarks = ''
                if len(fapiao.account_move_ids.mapped('freight_operation_id')) > 1:
                    remarks = ','.join(fapiao.account_move_ids.mapped('freight_operation_id').mapped('name'))
                elif len(fapiao.account_move_ids.mapped('freight_operation_id')) == 1:
                    remarks = fapiao.account_move_ids.mapped('freight_operation_id').name
                fapiao.remarks = remarks

    def compute_total_amount(self):
        for fapiao in self:
            fapiao._compute_total_amount()

    @api.onchange('vat_id', 'exchange_rate', 'invoice_line_ids')
    def _compute_total_amount(self):
        for fapiao in self:
            if fapiao.status not in ['issued', 'void']:
                total_amount = 0
                total_vat_amount = 0
                vat_id = fapiao.vat_id
                for invoice_line in fapiao.invoice_line_ids.filtered(lambda invoice_line: vat_id in invoice_line.tax_ids):
                    if fapiao.exchange_rate and invoice_line.move_id.currency_id != fapiao.currency_id:
                        total_amount += invoice_line.price_total * fapiao.exchange_rate
                    else:
                        total_amount += invoice_line.price_total
                    total_vat_amount += invoice_line.price_total - invoice_line.price_subtotal

                fapiao.total_amount = total_amount
                fapiao.total_vat_amount = total_vat_amount

    def notify_operation_users(self):
        for fapiao in self:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
            email_from = self.env['ir.config_parameter'].sudo().get_param('mail.bounce.alias', '')
            for operation_id in fapiao.freight_operation_ids:
                operation_user_id = operation_id.operation_user_id
                at_users = ''
                # if operation_id.operation_user_id:
                #     '''<a href="baseurl/web#model=res.partner&amp;id=7" class="o_mail_redirect" data-oe-id="7" data-oe-model="res.partner" target="_blank">@Marc Demo</a>'''
                #     at_users += '<a href="'+base_url+'/web#model=res.partner&amp;id='+str(operation_user_id.id)+'" class="o_mail_redirect" data-oe-id="'+str(operation_user_id.id)+'" data-oe-model="res.partner" target="_blank">@'+operation_user_id.name+'</a> '
                
                # if operation_id.customer_service_user_id and operation_id.operation_user_id != operation_id.customer_service_user_id:
                #     at_users += '<a href="'+base_url+'/web#model=res.partner&amp;id='+str(operation_id.customer_service_user_id.id)+'" class="o_mail_redirect" data-oe-id="'+str(operation_id.customer_service_user_id.id)+'" data-oe-model="res.partner" target="_blank">@'+operation_id.customer_service_user_id.name+'</a> '
                
                # use fapiao create_uid
                at_users += '<a href="'+base_url+'/web#model=res.partner&amp;id='+str(fapiao.create_uid.partner_id.id)+'" class="o_mail_redirect" data-oe-id="'+str(fapiao.create_uid.partner_id.id)+'" data-oe-model="res.partner" target="_blank">@'+fapiao.create_uid.partner_id.name+'</a> '
                send_to_partner_ids = [fapiao.create_uid.partner_id.id]
                if operation_user_id and operation_user_id.partner_id != fapiao.create_uid.partner_id:
                    at_users += '<a href="'+base_url+'/web#model=res.partner&amp;id='+str(operation_user_id.partner_id.id)+'" class="o_mail_redirect" data-oe-id="'+str(operation_user_id.partner_id.id)+'" data-oe-model="res.partner" target="_blank">@'+operation_user_id.partner_id.name+'</a> '
                    send_to_partner_ids.append(operation_user_id.partner_id.id)

                if fapiao.fapiao_number and fapiao.fapiao_url:
                    '''<p>The backorder <a href="#" data-oe-model="stock.picking" data-oe-id="23">CHIC1/IN/00005</a> has been created.</p>'''
                    '''<span><a href="http://localhost:8069/web#model=res.partner&amp;id=7" class="o_mail_redirect" data-oe-id="7" data-oe-model="res.partner" target="_blank">@Marc Demo</a> test</span>'''
                    # add note on operation @operation_user_id with message Fapiao {fapiao.name} has been issued with number {fapiao.fapiao_number}. The pdf can be downloaded from {fapiao.fapiao_url}.',
                    # force send an actual email
                    message_id = self.env['mail.message'].sudo().create({
                        'body': f'{ at_users } Fapiao {fapiao.name} has been issued with number {fapiao.fapiao_number}. The pdf can be downloaded from <a target="_blank" href="{fapiao.fapiao_url}">{fapiao.fapiao_url}</a>.',
                        'res_id': operation_id.id,
                        'subtype_id': self.env.ref('mail.mt_note').id,
                        'model': 'freight.operation',
                        'email_from': email_from,
                        'partner_ids': send_to_partner_ids,
                    })

                    mail_values = {
                        'subject': 'Fapiao Issuance Notification for job '+ (operation_id.name or ''),
                        'body_html': message_id.body,
                        'email_to': False,  # Since we're using partner_ids, you don't need to explicitly set email_to
                        'recipient_ids': [(4, pid) for pid in send_to_partner_ids],  # Add recipients
                        'attachment_ids': [],  # Add any attachment if needed
                    }
                    mail_mail = self.env['mail.mail'].sudo().create(mail_values)
                    mail_mail.send()


                    for account_move_id in fapiao.account_move_ids:
                        if not account_move_id.fapiao and fapiao.fapiao_number:
                            account_move_id.fapiao = fapiao.fapiao_number
                        if not account_move_id.fapiao_url and fapiao.fapiao_url:
                            account_move_id.fapiao_url = fapiao.fapiao_url

    def _compute_invoice_line_ids(self):
        for fapiao in self:
            vat_id = fapiao.vat_id
            fapiao.invoice_line_ids = fapiao.account_move_ids.mapped('line_ids').filtered(lambda invoice_line: vat_id in invoice_line.tax_ids)
    
    def action_open_statement_move_wizard(self):
        return {
            'name': _('Add Statement Move'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.partner.statement.move.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_partner_statement_id': self.id,
                'default_partner_id': self.partner_id.id,
            }
        }

    def action_draft(self):
        for statement in self:
            if statement.status == 'submitted_finance':
                statement.status = 'draft'


    def action_submit_to_finance(self):
        for fapiao in self:
            if fapiao.status == 'draft':
                for account_move_id in fapiao.account_move_ids:
                    for account_move_fapiao in account_move_id.fapiao_ids:
                        if account_move_fapiao.status != 'void' and fapiao != account_move_fapiao:
                            raise UserError(_("You cannot submit a fapiao that already linked and not voided."))

                fapiao.status = 'submitted_finance'

    def action_send_to_jinren_cloud(self):
        for fapiao in self:
            if self.user_has_groups('dr_asi_freight.fapiao_manager'):
                fapiao.status = 'sent_to_jinren_cloud'
                fapiao.send_fapiao_to_jinren_cloud()

    def action_void(self):
        for fapiao in self:
            if self.user_has_groups('dr_asi_freight.fapiao_manager'):
                fapiao.status = 'void'
                for account_move_id in fapiao.account_move_ids:
                    account_move_id.fapiao = ''
                    account_move_id.fapiao_url = ''

    @api.depends('move_ids')
    def _compute_total_amount_currency(self):
        for statement in self:
            total_amount_currency = 0
            for move in statement.move_ids:
                total_amount_currency += statement.currency_id._convert(move.amount_total, move.currency_id, move.company_id, move.date or fields.Date.today())

            statement.total_amount_currency = total_amount_currency

    def action_post(self):
        for statement in self:
            statement.move_ids.write({'state': 'posted'})


    def rsa_public_key_to_xml(public_key):
        try:
            if not public_key:
                return ""
            if "<RSAKeyValue>" in public_key:
                return public_key
            # Try to parse the key in java format
            try:
                key = RSA.import_key(base64.b64decode(public_key))
            except:
                key = None
            # If parsing in java format fails, try to parse in pem format
            if not key:
                try:
                    pem_key = public_key
                    if "BEGIN RSA PRIVATE KEY" not in pem_key:
                        pem_key = "-----BEGIN RSA PRIVATE KEY-----\n" + public_key + "\n-----END RSA PRIVATE KEY-----"
                    key = RSA.import_key(pem_key)
                except:
                    key = None
            # If parsing fails, return the original key
            if not key:
                return public_key
            # Output the key in XML format
            return f"<RSAKeyValue><Modulus>{base64.b64encode(key.n.to_bytes((key.n.bit_length() + 7) // 8, 'big')).decode()}</Modulus><Exponent>{base64.b64encode(key.e.to_bytes((key.e.bit_length() + 7) // 8, 'big')).decode()}</Exponent></RSAKeyValue>"
        except:
            return "error"

    def rsa_private_key_to_xml(private_key):
        try:
            if not private_key:
                return ""
            if "<RSAKeyValue>" in private_key:
                return private_key
            # Try to parse the key in java format
            try:
                key = RSA.import_key(base64.b64decode(private_key))
            except:
                key = None
            # If parsing in java format fails, try to parse in pem format
            if not key:
                try:
                    pem_key = private_key
                    if "BEGIN RSA PRIVATE KEY" not in pem_key:
                        pem_key = "-----BEGIN RSA PRIVATE KEY-----\n" + private_key + "\n-----END RSA PRIVATE KEY-----"
                    key = RSA.import_key(pem_key)
                except:
                    key = None
            # If parsing fails, return the original key
            if not key:
                return private_key
            # Output the key in XML format
            return f"<RSAKeyValue><Modulus>{base64.b64encode(key.n.to_bytes((key.n.bit_length() + 7) // 8, 'big')).decode()}</Modulus><Exponent>{base64.b64encode(key.e.to_bytes((key.e.bit_length() + 7) // 8, 'big')).decode()}</Exponent><P>{base64.b64encode(key.p.to_bytes((key.p.bit_length() + 7) // 8, 'big')).decode()}</P><Q>{base64.b64encode(key.q.to_bytes((key.q.bit_length() + 7) // 8, 'big')).decode()}</Q><DP>{base64.b64encode(key.dmp1.to_bytes((key.dmp1.bit_length() + 7) // 8, 'big')).decode()}</DP><DQ>{base64.b64encode(key.dmq1.to_bytes((key.dmq1.bit_length() + 7) // 8, 'big')).decode()}</DQ><InverseQ>{base64.b64encode(key.iqmp.to_bytes((key.iqmp.bit_length() + 7) // 8, 'big')).decode()}</InverseQ><D>{base64.b64encode(key.d.to_bytes((key.d.bit_length() + 7) // 8, 'big')).decode()}</D></RSAKeyValue>"
        except:
            return None


    def rsa_encrypt(self, raw_input, public_key):
        if not raw_input:
            return ""
        if not public_key:
            raise ValueError("Invalid Public Key")
        key = RSA.import_key(public_key)
        cipher = PKCS1_v1_5.new(key)
        buffer_size = int(key.size_in_bytes() / 8 - 11)
        encrypted_bytes = b""
        for i in range(0, len(raw_input), buffer_size):
            encrypted_bytes += cipher.encrypt(raw_input[i:i+buffer_size].encode())
        return base64.b64encode(encrypted_bytes).decode()

    def rsa_decrypt(self, encrypted_input, private_key):
        if not encrypted_input:
            return ""
        if not private_key:
            raise ValueError("Invalid Private Key")
        key = RSA.import_key(private_key)
        cipher = PKCS1_v1_5.new(key)
        buffer_size = int(key.size_in_bytes())
        raw_bytes = b""
        encrypted_input = base64.b64decode(encrypted_input)
        for i in range(0, len(encrypted_input), buffer_size):
            if len(encrypted_input[i:i+buffer_size]) != 128:
                break
            raw_bytes += cipher.decrypt(encrypted_input[i:i+buffer_size], None)
        return raw_bytes.decode()


    def action_check_status(self):
        for fapiao in self:
            company_id = fapiao.company_id

            if not company_id.jinren_private_key or not company_id.jinren_public_key or not company_id.jinren_tenant_code or not company_id.jinren_email:
                raise UserError(_("Please set Jinren Cloud keys, tenant code or email in the company settings."))

            if not fapiao.name:
                raise UserError(_("No Fapiao Request Number"))

            public_key = company_id.jinren_public_key
            private_key = company_id.jinren_private_key

            public_key = "-----BEGIN PUBLIC KEY-----\n" + public_key + "\n-----END PUBLIC KEY-----"
            private_key = "-----BEGIN RSA PRIVATE KEY-----\n" + private_key + "\n-----END RSA PRIVATE KEY-----"

            invoicing_data = '{'
            invoicing_data += '"InvoiceNo": "'+fapiao.name+'"'
            invoicing_data += '}'

            encrypted_data = self.rsa_encrypt(invoicing_data, public_key)

            #_logger.info(encrypted_data)

            # push data to jinren cloud on http://cloud.jinren.net/api/invoice-call-back/kp-history with content type application/json

            post_data = {
                "TenantCode": company_id.jinren_tenant_code,
                "Data": encrypted_data
            }

            request = requests.post('http://cloud.jinren.net/api/invoice-call-back/kp-history', json=post_data)

            # raise request.text but first decode for unicode characters so we dont see '\u5355\u636E\u53F7\u7801\u5DF2\u5B58\u5728' in the answer but proper chinese
            data = request.text.encode('utf-8').decode('unicode-escape')
            '''
            data example:
            {"statusCode":200,"data":[{"invoiceNo":"ODOO202400000002","vatCode":"","vatNo":"24312000000062947474","vatDate":"2024-03-08","vatAmt":140.00,"vatTaxAmt":0.00,"vatAmtIncludeTax":140.00,"pdfUrl":"https://dppt.shanghai.chinatax.gov.cn:8443/v/2_24312000000062947474_2024030810440700341530"}],"succeeded":true,"errors":null,"extras":null,"timestamp":1710226818}
            '''
            # avoid "'str' object has no attribute 'get'" on data
            data = json.loads(data)

            # save vatNo in fapiao
            _logger.info(f"Fapiao check status response: {data}")
            if data and data.get('data') and len(data.get('data')) > 0:
                fapiao.fapiao_number = data.get('data')[0].get('vatNo', '')

                # download the pdf and attach it to the fapiao
                fapiao_url = data.get('data')[0].get('pdfUrl', '')
                if fapiao_url:
                    fapiao.fapiao_url = fapiao_url

                for account_move_id in fapiao.account_move_ids:
                    if not account_move_id.fapiao and fapiao.fapiao_number:
                        account_move_id.fapiao = fapiao.fapiao_number
                    if not account_move_id.fapiao_url and fapiao.fapiao_url:
                        account_move_id.fapiao_url = fapiao.fapiao_url

                if fapiao.fapiao_number:
                    if fapiao.status != 'issued':
                        fapiao.notify_operation_users()
                    fapiao.status = 'issued'

            else:
                _logger.warning(f"No data returned for fapiao {fapiao.name}")
            
    def action_open_manual_issue_wizard(self):
        self.ensure_one()
        if not self.env.user.has_group('dr_asi_freight.fapiao_manual_override'):
            raise UserError('Only Fapiao Manual Override users can manually issue fapiaos.')
        action = self.env.ref('dr_asi_freight.action_account_fapiao_manual_issue').read()[0]
        action['context'] = {
            'active_id': self.id,
            'default_fapiao_id': self.id,
            'default_fapiao_number': self.fapiao_number,
            'default_fapiao_url': self.fapiao_url,
        }
        return action


    def send_fapiao_to_jinren_cloud(self):
        for fapiao in self:
            company_id = fapiao.company_id

            if not company_id.jinren_private_key or not company_id.jinren_public_key or not company_id.jinren_tenant_code or not company_id.jinren_email:
                raise UserError(_("Please set Jinren Cloud keys, tenant code or email in the company settings."))

            if not fapiao.name:
                raise UserError(_("No Fapiao Request Number"))

            # SH KEYS
            #public_key = '''MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDW3TkaG5wLrEgQ0Bz1/2S+ZIio/QsO9lzC9K4a0aZFYb7gc3dGvYcWqZc0gTPnm35seRqioNidMKTZYzZgfI4MNdYXweoGmwXUwy8oT3oIUuAFU8+2BwCZswnDAcuR0iY9arISoC5xNHV6dr/9FJJwWE+hYbTRsom9/9vSPFNEmQIDAQAB'''
            #private_key = '''MIICdgIBADANBgkqhkiG9w0BAQEFAASCAmAwggJcAgEAAoGBANbdORobnAusSBDQHPX/ZL5kiKj9Cw72XML0rhrRpkVhvuBzd0a9hxaplzSBM+ebfmx5GqKg2J0wpNljNmB8jgw11hfB6gabBdTDLyhPeghS4AVTz7YHAJmzCcMBy5HSJj1qshKgLnE0dXp2v/0UknBYT6FhtNGyib3/29I8U0SZAgMBAAECgYAEpxtj8ddyDJkuPVt125cdD69CkuGI7D57qEcW5JWoU01fWJDA0ueDJElWb+UlraEnYdijpJOxlQqU0d2tFDVn4HWCNBYJrP7o/CserUQra2g4Nxwr5rty9Kikki54VR/JnrsyF4NfNnW9jkj7NyzWezGUyOgN5EhClE/a+c/9swJBAOxtizlk3FuLXlQbg5pZa9npACy0hKtQF1YAeILV4XilCexFipZLEjnItkRmmtX4ccKbVIZJ33vrXXvJrItcgvMCQQDoprF3MIQa39BXya6t8IjTlaYehzZ8jAl7/CvkTNBC39xNmivaXNI/QrnKKyykJm2T2+3iodm1y2iez2HKSMVDAkBMjG8uZwSdszMYYkwq1lcAF9uRneTynpzfoIlkOyGkcTMUR7PGU4oUIXM6FEp/itAyZR5p2FM+iQcchECUYqCXAkEA16S61emIaYiPCvAME3niuYv6gE2AOY1rtRqWbHSujW4GO3/tqedjkfN9VmESbcyYwPaX1vuCWrmB7cH3uJIfFQJAQgzQa/56y4oBWEVFS2tK1dvOkbTnowyGpXFMqka1ECDaFQwammsP45vno6tDPYdXGoOdfOrCSe1webgjL76Xew=='''
            
            customer_address = fapiao.partner_id.street or ''

            public_key = company_id.jinren_public_key
            private_key = company_id.jinren_private_key

            public_key = "-----BEGIN PUBLIC KEY-----\n" + public_key + "\n-----END PUBLIC KEY-----"
            private_key = "-----BEGIN RSA PRIVATE KEY-----\n" + private_key + "\n-----END RSA PRIVATE KEY-----"

            invoicing_data = '{'
            invoicing_data += '"InvoiceNo": "'+fapiao.name+'",'
            invoicing_data += '"InvoiceType": "",'
            invoicing_data += '"InvoiceDate": "' + str(fapiao.date or '') + '",'
            invoicing_data += '"CustomerCode": "",'
            invoicing_data += '"CustomerName": "'+str(fapiao.partner_invoice_name or '')+'",'
            invoicing_data += '"TaxNo": "'+str(fapiao.partner_vat or '')+'",'
            invoicing_data += '"AddrTel": "'+customer_address+'",'
            invoicing_data += '"BankAcc": "工行武进路支行 1001213919200153483",'
            invoicing_data += '"Remark": "'+(fapiao.remarks or '')+'",'
            invoicing_data += '"MachineNo": 0,'
            invoicing_data += '"MobilePhone": "18622446655",'
            invoicing_data += '"Email": "'+str(company_id.jinren_email or '')+'",'
            invoicing_data += '"Payee": "",'
            invoicing_data += '"Checker": "",'
            invoicing_data += '"Issuer": "",'
            if fapiao.original_currency_id.name == 'CNY':
                invoicing_data += '"Rvc3": "人民币",'
            elif fapiao.original_currency_id.name == 'USD':
                invoicing_data += '"Rvc3": "美元",'
            elif fapiao.original_currency_id.name == 'EUR':
                invoicing_data += '"Rvc3": "欧元",'
            else:
                invoicing_data += '"Rvc3": "",'

            

            invoicing_data += '"DetailList": ['
            
            # for line in fapiao.invoice_line_ids:
            #     invoicing_data += '{'
            #     invoicing_data += f'"ItemName": "{line.name}",'
            #     invoicing_data += f'"ItemSpec": "{line.name}",'
            #     invoicing_data += f'"ItemUnit": "Piece",'
            #     invoicing_data += f'"Qty": {line.quantity},'
            #     invoicing_data += f'"Price": {line.price_unit},'
            #     invoicing_data += f'"Amt": {line.price_subtotal},'
            #     invoicing_data += f'"TaxRate": {line.tax_ids.amount},'
            #     invoicing_data += f'"TaxAmt": {line.price_tax},'
            #     invoicing_data += f'"PriceIncludeTax": {line.price_total},'
            #     invoicing_data += f'"AmtIncludeTax": {line.price_total},'
            #     invoicing_data += f'"TaxCode": "13333333",'
            #     invoicing_data += f'"ItemProperty": 0,'
            #     invoicing_data += f'"OrderNum": 0'
            #     invoicing_data += '},'

            '''
            vat_id = fields.Many2one('account.tax', string='VAT')
            total_amount = fields.Monetary(compute='_compute_total_amount', store=False)
            total_vat_amount = fields.Monetary(compute='_compute_total_amount', store=False)

            '''
            # get the name of the selection item_title, not the code
            if fapiao.item_title:
                item_title = dict(fapiao._fields['item_title'].selection).get(fapiao.item_title)
            else:
                item_title = ''

            invoicing_data += '{'
            invoicing_data += f'"ItemName": "{item_title}",'
            invoicing_data += f'"ItemSpec": "",'
            invoicing_data += f'"ItemUnit": "票",'
            invoicing_data += f'"Qty": 1,'
            invoicing_data += f'"Price": {fapiao.total_amount - fapiao.total_vat_amount},'
            invoicing_data += f'"Amt": {fapiao.total_amount - fapiao.total_vat_amount},'
            invoicing_data += f'"TaxRate": {fapiao.vat_id.amount / 100},'
            invoicing_data += f'"TaxAmt": {fapiao.total_vat_amount},'
            invoicing_data += f'"PriceIncludeTax": {fapiao.total_amount},'
            invoicing_data += f'"AmtIncludeTax": {fapiao.total_amount},'
            invoicing_data += f'"TaxCode": "{fapiao.tax_class_code}",'
            invoicing_data += f'"ItemProperty": 0,'
            invoicing_data += f'"OrderNum": 0'
            invoicing_data += '}'
            invoicing_data += ']'
            invoicing_data += '}'

            encrypted_data = self.rsa_encrypt(invoicing_data, public_key)

            #_logger.info(encrypted_data)

            # push data to jinren cloud on http://cloud.jinren.net/api/invoice/push-invoice with content type application/json
            post_data = {
                "TenantCode": company_id.jinren_tenant_code,
                "Data": encrypted_data
            }

            request = requests.post('http://cloud.jinren.net/api/invoice/push-invoice', json=post_data)
            _logger.info(request.text)
            # raise request.text but first decode for unicode characters so we dont see '\u5355\u636E\u53F7\u7801\u5DF2\u5B58\u5728' in the answer but proper chinese
            # raise UserError(request.text.encode('utf-8').decode('unicode-escape'))
            decrypted_data = self.rsa_decrypt(encrypted_data, private_key)
            #_logger.info(decrypted_data)
    

class ResCompany(models.Model):
    _inherit = 'res.company'

    jinren_private_key = fields.Char()
    jinren_public_key = fields.Char()
    jinren_tenant_code = fields.Char()
    jinren_email = fields.Char()