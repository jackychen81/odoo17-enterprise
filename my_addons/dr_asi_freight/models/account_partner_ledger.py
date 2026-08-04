# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import json

from odoo import api, models, _, fields
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools.misc import format_date, get_lang

from datetime import timedelta
from collections import defaultdict


class PartnerLedgerCustomHandler(models.AbstractModel):
    _inherit = 'account.partner.ledger.report.handler'

    def _get_additional_column_aml_values(self):
        """
        Allows customization of additional fields in the partner ledger query.
    
        This method is intended to be overridden by other modules to add custom fields
        to the partner ledger query. By default, it returns an empty string.
        """
        return "account_move_line.currency_name AS currency_name,"
    
    