# -*- coding: utf-8 -*-
from odoo import fields, models, _, api
from odoo.exceptions import UserError
import logging
_logger = logging.getLogger(__name__)


class InvoicePSChargeWizard(models.TransientModel):

    _name = "invoice.ps.charge.wizard"
    _description = "Create PS (Profit Share) Invoice"

    operation_id = fields.Many2one('freight.operation', string='Operation')
    available_charge_ids = fields.Many2many(
        'freight.operation.charge',
        'invoice_ps_wizard_avail_rel',
        string='Available PS Charges',
        compute='_compute_available_charge_ids',
    )
    charge_ids = fields.Many2many(
        'freight.operation.charge',
        'invoice_ps_wizard_charge_rel',
        string='PS Charges to Invoice',
    )
    company_id = fields.Many2one('res.company', related='operation_id.company_id')

    @api.onchange('operation_id')
    def _compute_available_charge_ids(self):
        for wizard in self:
            wizard.available_charge_ids = wizard.operation_id.ps_ids.filtered(
                lambda c: not c.invoice_line_id and c.partner_id
            )

    def create_ps_invoice(self):
        for wizard in self:
            if not wizard.charge_ids:
                raise UserError(_('Please select at least one PS charge to invoice.'))

            # Validate same partner
            partner_id = None
            for charge in wizard.charge_ids:
                if not partner_id:
                    partner_id = charge.partner_id.id
                elif partner_id != charge.partner_id.id:
                    raise UserError(_('All PS charges must have the same partner.'))

            if not partner_id:
                raise UserError(_('PS charges must have a partner.'))

            # Validate same currency
            currency_id = None
            for charge in wizard.charge_ids:
                if not charge.amount_currency_id:
                    raise UserError(_('All PS charges must have a currency.'))
                if not currency_id:
                    currency_id = charge.amount_currency_id.id
                elif currency_id != charge.amount_currency_id.id:
                    raise UserError(_('All PS charges must have the same currency.'))

            operation = wizard.operation_id
            branch_code = operation.company_id.company_letter_code or 'XX'

            # Find SEA company (company_letter_code = 'SA')
            sea_company = self.env['res.company'].sudo().search(
                [('company_letter_code', '=', 'SA')], limit=1
            )
            if not sea_company:
                raise UserError(_(
                    'Cannot find the SEA company (company_letter_code = "SA"). '
                    'Please configure it.'
                ))

            # Create or reuse CC-job in SEA
            cc_job = operation.cc_ps_operation_id
            if not cc_job:
                cc_job = operation.sudo().copy({
                    'company_id': sea_company.id,
                    'from_company_id': operation.company_id.id,
                    'cc_ps_operation_id': False,
                })
                cc_job.name = 'CC' + operation.name

                # Check for duplicate name in SEA company
                same_name_ops = self.env['freight.operation'].sudo().search([
                    ('name', '=', cc_job.name),
                    ('company_id', '=', sea_company.id),
                    ('id', '!=', cc_job.id),
                ])
                if same_name_ops:
                    cc_job.sudo().unlink()
                    raise UserError(_(
                        'There is already a job with the name %s in company %s.'
                    ) % (cc_job.name, sea_company.name))

                operation.with_context(bypass_operation_status=True).cc_ps_operation_id = cc_job.id

                self.env['mail.message'].sudo().create({
                    'body': 'PS CC-Job %s created in %s' % (cc_job.name, sea_company.name),
                    'model': 'freight.operation',
                    'res_id': operation.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })
                self.env['mail.message'].sudo().create({
                    'body': 'PS CC-Job created from %s (%s)' % (
                        operation.company_id.name, operation.name
                    ),
                    'model': 'freight.operation',
                    'res_id': cc_job.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

            # Remove all copied charges from CC-job; we replace them with
            # fresh AR charges built from the PS charges (company-correct taxes).
            existing_cc_charges = self.env['freight.operation.charge'].sudo().search([
                ('shipment_id', '=', cc_job.id),
            ])
            existing_cc_charges.sudo().unlink()

            # Create fresh AR charges on the CC-job from the selected PS charges.
            # company_id is derived from shipment_id.company_id (SEA), so
            # _compute_product_uom_id will auto-assign the SEA 0% sale tax.
            cc_ar_charges = self.env['freight.operation.charge']
            for charge in wizard.charge_ids:
                cc_ar_charge = self.env['freight.operation.charge'].sudo().create({
                    'shipment_id': cc_job.id,
                    'direction': 'in',
                    'product_id': charge.product_id.id,
                    'description': charge.description,
                    'quantity': charge.quantity,
                    'amount': charge.amount,
                    'amount_currency_id': charge.amount_currency_id.id,
                    'partner_id': charge.partner_id.id,
                })
                cc_ar_charges |= cc_ar_charge

            # Find or create the PS journal in SEA company
            # Journal name: "PS SHA", invoice sequence prefix: SS/SHA/
            journal_name = 'PS %s' % branch_code
            journal_code = ('PS' + branch_code)[:5]
            ps_journal = self.env['account.journal'].sudo().search([
                ('name', '=', journal_name),
                ('company_id', '=', sea_company.id),
                ('type', '=', 'sale'),
            ], limit=1)

            if not ps_journal:
                ps_journal = self.env['account.journal'].sudo().create({
                    'name': journal_name,
                    'code': journal_code,
                    'type': 'sale',
                    'company_id': sea_company.id,
                })

            # Build invoice lines from the fresh CC-job AR charges
            invoice_lines = []
            ps_charges_in_order = list(wizard.charge_ids)
            for cc_ar_charge in cc_ar_charges:
                product_in_sea = cc_ar_charge.product_id.with_company(sea_company)
                account_id = (
                    product_in_sea.property_account_income_id.id
                    or product_in_sea.categ_id.property_account_income_categ_id.id
                )
                if not account_id:
                    raise UserError(_(
                        'Product %s has no income account configured for company %s.'
                    ) % (cc_ar_charge.product_id.name, sea_company.name))

                invoice_lines.append((0, 0, {
                    'name': cc_ar_charge.description,
                    'account_id': account_id,
                    'operation_charge_id': cc_ar_charge.id,
                    'quantity': cc_ar_charge.quantity,
                    'price_unit': cc_ar_charge.amount,
                    'product_id': cc_ar_charge.product_id.id,
                    'tax_ids': cc_ar_charge.tax_ids.ids,
                    'product_uom_id': cc_ar_charge.product_uom_id.id,
                }))

            # Create PS invoice in SEA company, linked to CC-job
            invoice = self.env['account.move'].with_company(sea_company).sudo().create({
                'partner_id': partner_id,
                'move_type': 'out_invoice',
                'invoice_line_ids': invoice_lines,
                'currency_id': currency_id,
                'freight_operation_id': cc_job.id,
                'company_id': sea_company.id,
                'journal_id': ps_journal.id,
            })

            # Link invoice lines to CC AR charges; also mark source PS charges as invoiced
            ps_charges_iter = iter(wizard.charge_ids)
            for invoice_line in invoice.invoice_line_ids:
                invoice_line.sudo().compute_account_id()
                if invoice_line.operation_charge_id:
                    # Link CC AR charge to this invoice line
                    invoice_line.operation_charge_id.write({'invoice_line_id': invoice_line.id})
                    # Also link the source PS charge so the PS panel shows invoiced status
                    source_ps_charge = next(ps_charges_iter, None)
                    if source_ps_charge:
                        source_ps_charge.sudo().write({'invoice_line_id': invoice_line.id})

            # Log history on source operation
            self.env['freight.operation.history'].sudo().create({
                'operation_id': operation.id,
                'change_time': fields.Datetime.now(),
                'name': 'PS Invoice %s created in %s' % (invoice.name, sea_company.name),
                'user_id': self.env.uid,
            })

            return {'type': 'ir.actions.act_window_close'}
