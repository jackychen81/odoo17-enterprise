# Part of Odoo. See LICENSE file for full copyright and licensing details.
from collections import OrderedDict

import io

from PyPDF2 import PdfFileWriter, PdfFileReader
from PyPDF2.generic import NameObject, createStringObject
import base64

from odoo import models
from odoo.tools import format_amount, format_date, format_datetime, pdf


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf_prepare_streams(self, report_ref, data, res_ids=None):
        result = super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)
        if self._get_report(report_ref).report_name != 'dr_asi_freight.report_saleorder_movers':
            return result

        orders = self.env['sale.order'].browse(res_ids)

        for order in orders:
            initial_stream = result[order.id]['stream']
            if initial_stream:
                order_template = order.sale_order_template_id
                header_record = order_template if order_template.sale_header else order.company_id
                footer_record = order_template if order_template.sale_footer else order.company_id
                has_header = bool(header_record.sale_header)
                has_footer = bool(footer_record.sale_footer)
                included_product_docs = self.env['product.document']
                doc_line_id_mapping = {}
                for line in order.order_line:
                    product_product_docs = line.product_id.product_document_ids
                    product_template_docs = line.product_template_id.product_document_ids
                    doc_to_include = (
                        product_product_docs.filtered(lambda d: d.attached_on == 'inside')
                        or product_template_docs.filtered(lambda d: d.attached_on == 'inside')
                    )
                    included_product_docs = included_product_docs | doc_to_include
                    doc_line_id_mapping.update({doc.id: line.id for doc in doc_to_include})

                if (not has_header and not included_product_docs and not has_footer):
                    continue

                writer = PdfFileWriter()
                if has_header:
                    self._add_pages_to_writer(writer, base64.b64decode(header_record.sale_header))
                if included_product_docs:
                    for doc in included_product_docs:
                        self._add_pages_to_writer(
                            writer, base64.b64decode(doc.datas), doc_line_id_mapping[doc.id]
                        )
                self._add_pages_to_writer(writer, initial_stream.getvalue())
                if has_footer:
                    self._add_pages_to_writer(writer, base64.b64decode(footer_record.sale_footer))

                form_fields = self._get_form_fields_mapping(order, doc_line_id_mapping)
                pdf.fill_form_fields_pdf(writer, form_fields=form_fields)
                with io.BytesIO() as _buffer:
                    writer.write(_buffer)
                    stream = io.BytesIO(_buffer.getvalue())
                result[order.id].update({'stream': stream})
        return result

    def _add_pages_to_writer(self, writer, document, sol_id=None):
        prefix = f'{sol_id}_' if sol_id else ''
        reader = PdfFileReader(io.BytesIO(document), strict=False)
        sol_field_names = self._get_sol_form_fields_names()
        for page_id in range(0, reader.getNumPages()):
            page = reader.getPage(page_id)
            if sol_id and page.get('/Annots'):
                # Prefix all form fields in the document with the sale order line id.
                # This is necessary to avoid conflicts between fields with the same name.
                for j in range(0, len(page['/Annots'])):
                    reader_annot = page['/Annots'][j].getObject()
                    if reader_annot.get('/T') in sol_field_names:
                        reader_annot.update({
                            NameObject("/T"): createStringObject(prefix + reader_annot.get('/T'))
                        })
            writer.addPage(page)

    def _get_form_fields_mapping(self, order, doc_line_id_mapping=None):
        """ Dictionary mapping specific pdf fields name to Odoo fields data for a sale order.
        Override this method to add new fields to the mapping.

        :param recordset order: sale.order record
        :rtype: dict
        :return: mapping of fields name to Odoo fields data

        Note: order.ensure_one()
        """
        order.ensure_one()
        env = self.with_context(use_babel=True).env
        tz = order.partner_id.tz or self.env.user.tz or 'UTC'
        lang_code = order.partner_id.lang or self.env.user.lang
        form_fields_mapping = {
                    'name': order.name,
                    'partner_id__name': order.partner_id.name or '',
                    'partner_id__phone': order.partner_id.phone or '',
                    'partner_id__email': order.partner_id.email or '',
                    'user_id__name': order.user_id.name or '',
                    'amount_untaxed': format_amount(env, order.amount_untaxed, order.currency_id),
                    'amount_total': format_amount(env, order.amount_total, order.currency_id),
                    'delivery_date': format_datetime(env, order.commitment_date, tz=tz),
                    'validity_date': format_date(env, order.validity_date, lang_code=lang_code),
                    'proposal_date': format_date(env, order.proposal_date, lang_code=lang_code),
                    'client_order_ref': order.client_order_ref or '',
                    'preferred_packing_date': format_date(env, order.preferred_packing_date, lang_code=lang_code),
                    'etd_month': order.etd_month or '',
                    'etd_year': order.etd_year or '',
                    'payment_made_by': order.payment_made_by,
                    'cbm': order.cbm or '',
                    'shipment_method': order.shipment_method or '',
                    'shipment_type': order.shipment_type or '',
                    'nature_of_service': order.nature_of_service or '',
                    'packing_time': order.packing_time or '',
                    'insurance_proposal_rate': order.insurance_proposal_rate or '',
                    'container_type_id__name': order.container_type_id.name or '',
                    'container_count': order.container_count or '',
                    'operation_incoterms_id__name': order.operation_incoterms_id.name or '',
                    'pol_id__name': order.pol_id.name or '',
                    'pol_country_name': (order.pol_id.country.name or '') + ', ' + (order.pol_id.name or ''),
                    'pod_id__name': order.pod_id.name or '',
                    'pod_country_name': (order.pod_id.country.name or '') + ', ' + (order.pod_id.name or ''),
                    'origin_address_id__name': order.origin_address_id.name or '',
                    'origin_address_id__city': order.origin_address_id.city or '',
                    'origin_address_id__country_id__name': order.origin_address_id.country_id.name or '',
                    'origin_address_country_city': (order.origin_address_id.country_id.name or '') + ', ' + (order.origin_address_id.city or ''),
                    'destination_address_id__name': order.destination_address_id.name or '',
                    'destination_address_id__city': order.destination_address_id.city or '',
                    'destination_address_id__country_id__name': order.destination_address_id.country_id.name or '',
                    'destination_address_country_city': (order.destination_address_id.country_id.name or '') + ', ' + (order.destination_address_id.city or ''),
                    'total_regular_cost_of_service': order.total_regular_cost_of_service or '',
                    'additional_costs': order.additional_costs or '',
                    'currency_id__name': order.currency_id.name or ''
                }

        # Adding fields from each line, prefixed by the line_id to avoid conflicts
        lines_with_doc_ids = set(doc_line_id_mapping.values())
        for line in order.order_line.filtered(lambda sol: sol.id in lines_with_doc_ids):
            form_fields_mapping.update(self._get_sol_form_fields_mapping(line))

        return form_fields_mapping