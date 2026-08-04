# -*- coding: utf-8 -*-
from odoo import models, fields, api, _

class AccountReport(models.Model):
    _inherit = 'account.report'

    filter_use_local_accounting_date = fields.Boolean(
        string="Use Local Accounting Date",
        default=True,
        help="If active, this report will allow filtering by Local Accounting Date."
    )

    def _get_options_initializers_in_sequence(self):
        res = super()._get_options_initializers_in_sequence()
        res.append(self._init_options_local_accounting_date)
        return res

    def _init_options_local_accounting_date(self, options, previous_options=None):
        if not self.filter_use_local_accounting_date:
            return

        options['use_local_accounting_date'] = (previous_options or {}).get('use_local_accounting_date', False)

    def _get_options_date_domain(self, options, date_scope):
        domain = super()._get_options_date_domain(options, date_scope)
        
        if options.get('use_local_accounting_date'):
            # Replace 'date' with 'local_accounting_date' in the domain
            new_domain = []
            for leaf in domain:
                if isinstance(leaf, (tuple, list)) and leaf[0] == 'date':
                    new_domain.append(('local_accounting_date', leaf[1], leaf[2]))
                else:
                    new_domain.append(leaf)
            return new_domain
        
        return domain

    def get_report_information(self, options):
        info = super().get_report_information(options)
        info['filters']['show_use_local_accounting_date'] = self.filter_use_local_accounting_date
        return info

