# -*- coding: utf-8 -*-
from odoo import fields, models, api, _
import logging
from datetime import datetime

_logger = logging.getLogger(__name__)


class SendPrealertEmailWizardDocument(models.TransientModel):
    _name = 'send.prealert.email.wizard.document'
    _description = 'Pre-alert Wizard Document Line'

    wizard_id = fields.Many2one('send.prealert.email.wizard', ondelete='cascade')
    document_id = fields.Many2one('freight.operation.document', string='Document')
    name = fields.Char(related='document_id.name', string='Name', store=True)
    include_in_email = fields.Boolean(string='Include', default=False)


class SendPrealertEmailWizard(models.TransientModel):
    _name = 'send.prealert.email.wizard'
    _description = 'Send Pre-alert Email to Client'

    operation_id = fields.Many2one('freight.operation', string='Operation', required=True)
    customer_id = fields.Many2one('res.partner', related='operation_id.customer_id', string='Customer', readonly=True)
    recipient_emails = fields.Char(string='To')
    subject = fields.Char(string='Subject')
    body = fields.Html(string='Body')
    document_line_ids = fields.One2many(
        'send.prealert.email.wizard.document',
        'wizard_id',
        string='Operation Documents',
    )
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'send_prealert_email_wizard_attachment_rel',
        'wizard_id', 'attachment_id',
        string='Attachments',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        operation_id = self._context.get('default_operation_id')
        if not operation_id:
            return res

        operation = self.env['freight.operation'].browse(operation_id)
        customer = operation.customer_id
        # Get any child partners of the customer that are marked as is_prealert_contact
        contact_ids = operation.customer_id.child_ids.filtered(lambda p: p.is_prealert_contact)
        # Subject
        res['subject'] = _('Pre-Alert - %s') % (operation.name or '')

        # Body
        lines = [
            '<p>Dear %s,</p>' % (customer.name if customer else _('Sir/Madam')),
            '<p>%s</p>' % _('Please find below the pre-alert details for your shipment:'),
            '<table style="border-collapse:collapse;">',
            '<tr><td style="padding:2px 8px;"><b>%s</b></td><td style="padding:2px 8px;">%s</td></tr>' % (_('Job #'), operation.name or ''),
        ]
        if operation.file_number:
            lines.append('<tr><td style="padding:2px 8px;"><b>%s</b></td><td style="padding:2px 8px;">%s</td></tr>' % (_('File #'), operation.file_number))
        if operation.shipper_id:
            lines.append('<tr><td style="padding:2px 8px;"><b>%s</b></td><td style="padding:2px 8px;">%s</td></tr>' % (_('Shipper'), operation.shipper_id.name))
        if operation.consignee_id:
            lines.append('<tr><td style="padding:2px 8px;"><b>%s</b></td><td style="padding:2px 8px;">%s</td></tr>' % (_('Consignee'), operation.consignee_id.name))
        if operation.source_location_id:
            lines.append('<tr><td style="padding:2px 8px;"><b>%s</b></td><td style="padding:2px 8px;">%s</td></tr>' % (_('Origin'), operation.source_location_id.name))
        if operation.destination_location_id:
            lines.append('<tr><td style="padding:2px 8px;"><b>%s</b></td><td style="padding:2px 8px;">%s</td></tr>' % (_('Destination'), operation.destination_location_id.name))
        lines.append('</table>')

        # Shipment detail block
        lines.append('<br/>')
        lines.append('<table style="border-collapse:collapse;">')
        if operation.operation == 'master':
            if operation.transport == 'air':
                lines.append('<tr><td style="padding:2px 8px;"><b>MAWB NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_mbl_number or ''))
            else:
                lines.append('<tr><td style="padding:2px 8px;"><b>MB/L NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_mbl_number or ''))

        elif operation.operation == 'house_master':
            if operation.transport == 'air':
                lines.append('<tr><td style="padding:2px 8px;"><b>MAWB NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_mbl_number or ''))
                lines.append('<tr><td style="padding:2px 8px;"><b>HAWB NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_hbl_number or ''))
            else:
                lines.append('<tr><td style="padding:2px 8px;"><b>MB/L NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_mbl_number or ''))
                lines.append('<tr><td style="padding:2px 8px;"><b>HB/L NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_hbl_number or ''))

        else:
            if operation.transport == 'air':
                lines.append('<tr><td style="padding:2px 8px;"><b>HAWB NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_hbl_number or ''))
            else:
                lines.append('<tr><td style="padding:2px 8px;"><b>HB/L NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_hbl_number or ''))

            
        lines.append('<tr><td style="padding:2px 8px;"><b>SHIPPER</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.shipper_id.name if operation.shipper_id else ''))
        lines.append('<tr><td style="padding:2px 8px;"><b>CONSIGNEE</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.consignee_id.name if operation.consignee_id else ''))
        lines.append('<tr><td style="padding:2px 8px;"><b>POL</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.source_location_id.name if operation.source_location_id else ''))
        lines.append('<tr><td style="padding:2px 8px;"><b>POD</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.destination_location_id.name if operation.destination_location_id else ''))
        lines.append('<tr><td style="padding:2px 8px;"><b>CARGO READY DATE</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.cargo_ready_date or ''))
        lines.append('<tr><td style="padding:2px 8px;"><b>ETD</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.etd or ''))
        lines.append('<tr><td style="padding:2px 8px;"><b>ETA</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.eta or ''))
        
        if operation.operation != 'master':
            lines.append('<tr><td style="padding:2px 8px;"><b>PO#</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.po_no or ''))
            lines.append('<tr><td style="padding:2px 8px;"><b>SO#</b></td><td style="padding:2px 8px;">%s</td></tr>' % (operation.booking_so_no or ''))

            if operation.package_count:
                lines.append('<tr><td style="padding:2px 8px;"><b>QTY</b></td><td style="padding:2px 8px;">%s %s</td></tr>' % (operation.package_count, operation.package_type.name if operation.package_type else ''))
            if operation.gross_weight:
                lines.append('<tr><td style="padding:2px 8px;"><b>GROSS WEIGHT</b></td><td style="padding:2px 8px;">%s KG</td></tr>' % operation.gross_weight)
            if operation.volume:
                lines.append('<tr><td style="padding:2px 8px;"><b>VOLUME</b></td><td style="padding:2px 8px;">%s CBM</td></tr>' % operation.volume)
            if operation.incoterm:
                incoterm_place = operation.incoterm_place.name if operation.incoterm_place else (operation.incoterm_place_manual or '')
                lines.append('<tr><td style="padding:2px 8px;"><b>INCOTERMS</b></td><td style="padding:2px 8px;">%s %s</td></tr>' % (operation.incoterm.name, incoterm_place))
        
        if operation.container_list:
            lines.append('<tr><td style="padding:2px 8px;"><b>CONTAINER</b></td><td style="padding:2px 8px;">%s</td></tr>' % operation.container_list)
        lines.append('</table>')

        # If this is a master operation, append a detail block for each active house bill
        if operation.operation == 'master' and operation.house_bill_ids:
            for house_bill in operation.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                lines.append('<br/><hr style="border:none;border-top:1px solid #ccc;"/>')
                lines.append('<table style="border-collapse:collapse;">')
                if house_bill.transport == 'air':
                    lines.append('<tr><td style="padding:2px 8px;"><b>HAWB NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.name or ''))
                else:
                    lines.append('<tr><td style="padding:2px 8px;"><b>HB/L NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.name or ''))
                lines.append('<tr><td style="padding:2px 8px;"><b>SHIPPER</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.shipper_id.name if house_bill.shipper_id else ''))
                lines.append('<tr><td style="padding:2px 8px;"><b>CONSIGNEE</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.consignee_id.name if house_bill.consignee_id else ''))
                if house_bill.package_count:
                    lines.append('<tr><td style="padding:2px 8px;"><b>QTY</b></td><td style="padding:2px 8px;">%s %s</td></tr>' % (house_bill.package_count, house_bill.package_type.name if house_bill.package_type else ''))
                if house_bill.commodities_en:
                    lines.append('<tr><td style="padding:2px 8px;"><b>COMMODITY</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.commodities_en.strip().replace('<br/>', '') or ''))
                if house_bill.booking_so_no:
                    lines.append('<tr><td style="padding:2px 8px;"><b>SO NO.</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.booking_so_no or ''))
                if house_bill.requirements_payment_detail:
                    lines.append('<tr><td style="padding:2px 8px;"><b>HB/L is</b></td><td style="padding:2px 8px;">%s</td></tr>' % (house_bill.requirements_payment_detail or ''))
                lines.append('</table>')

        user = self.env.user
        signature_lines = [_('Best regards,'), user.name or '']
        if user.email:
            signature_lines.append(user.email)
        # append operation company name
        operation_company = operation.company_id or self.env.company
        if operation_company.name:
            signature_lines.append(operation_company.name)
            
        lines += [
            '<br/>',
            '<p>%s</p>' % _('Please find the attached documents for reference.'),
            '<p>%s</p>' % '<br/>'.join(signature_lines),
        ]
        res['body'] = '\n'.join(lines)

        # Recipients — customer, customer contact, operation user, current user (no duplicates)
        seen_emails = set()
        emails = []

        def _add_email(addr):
            if addr:
                for part in addr.replace(',', ';').split(';'):
                    part = part.strip()
                    if not part:
                        continue
                    normalized = part.lower()
                    if normalized not in seen_emails:
                        seen_emails.add(normalized)
                        emails.append(part)

        if customer:
            _add_email(customer.email)
        if operation.customer_contact_id and operation.customer_contact_id.id != customer.id:
            _add_email(operation.customer_contact_id.email)
        if operation.operation_user_id:
            _add_email(operation.operation_user_id.email)
        _add_email(user.email)
        # Add emails from any is_prealert_contact set for this customer       
        if contact_ids:
            for contact in contact_ids:
                if contact.is_prealert_contact:
                    _add_email(contact.email)
                    

        if operation.company_id.extended_job_no:
            if operation.from_company_id.operation_supervisor_email:
                _add_email(operation.from_company_id.operation_supervisor_email)
        else:
            if operation.company_id.operation_supervisor_email:
                _add_email(operation.company_id.operation_supervisor_email)

        if emails:
            res['recipient_emails'] = ';'.join(emails)

        # Populate document lines from operation documents (all with a file, default not included)
        doc_lines = []
        for doc in operation.document_ids.filtered(lambda d: d.file):
            doc_lines.append((0, 0, {
                'document_id': doc.id,
                'include_in_email': False,
            }))

        # If master, add all the document lines from house bills as well
        if operation.operation == 'master':
            for house_bill in operation.house_bill_ids:
                for doc in house_bill.document_ids.filtered(lambda d: d.file):
                    doc_lines.append((0, 0, {
                        'document_id': doc.id,
                        'include_in_email': False,
                    }))

        if doc_lines:
            res['document_line_ids'] = doc_lines

        return res

    def action_send_email(self):
        self.ensure_one()

        # Build attachment list: manual attachments + selected operation documents
        all_attachment_ids = list(self.attachment_ids.ids)
        for line in self.document_line_ids.filtered(lambda l: l.include_in_email):
            if line.document_id.file:
                att = self.env['ir.attachment'].sudo().create({
                    'name': line.document_id.name or line.document_id.filename or 'document',
                    'datas': line.document_id.file,
                    'res_model': self._name,
                    'res_id': self.id,
                    'type': 'binary',
                })
                all_attachment_ids.append(att.id)

        mail = self.env['mail.mail'].sudo().create({
            'subject': self.subject,
            'body_html': self.body,
            'email_to': self.recipient_emails,
            'attachment_ids': [(6, 0, all_attachment_ids)],
            'auto_delete': False,
        })
        mail.sudo().send()

        # Update prealert email status and date on the operation
        self.operation_id.with_context(bypass_operation_status=True).write({
            'prealert_email_status': 'sent',
            'prealert_email_date': datetime.now(),
        })

        # Log full email body in the operation chatter
        self.env['mail.message'].create({
            'body': _('Pre-alert email sent to %s:<br/>%s') % (self.recipient_emails, self.body),
            'model': 'freight.operation',
            'res_id': self.operation_id.id,
            'message_type': 'comment',
            'subtype_id': self.env.ref('mail.mt_comment').id,
        })

        return {'type': 'ir.actions.act_window_close'}
