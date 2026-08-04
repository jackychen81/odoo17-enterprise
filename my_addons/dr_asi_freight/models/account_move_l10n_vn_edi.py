# -*- coding: utf-8 -*-
from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _l10n_vn_edi_get_credentials_company(self):
        """ EXTENDS 'l10n_vn_edi_viettel'.

        The SInvoice credential and token fields on res.company (l10n_vn_edi_username,
        l10n_vn_edi_password, l10n_vn_edi_token, l10n_vn_edi_token_expiry) are restricted to the
        Settings group (base.group_system). The "Send & Print" flow, however, can be run by any
        accounting user, who legitimately needs to *use* (but not see) those credentials to
        authenticate against the SInvoice API.

        Running the lookup in sudo also returns a sudo-ed company record, so the caller
        (_l10n_vn_edi_get_access_token) can read the stored token and write a refreshed one back
        without hitting an AccessError.
        """
        return super(AccountMove, self.sudo())._l10n_vn_edi_get_credentials_company()

    def _l10n_vn_edi_check_invoice_configuration(self):
        """ EXTENDS 'l10n_vn_edi_viettel'.

        The base implementation reads the Settings-restricted credential fields directly on the
        company, which raises an AccessError for non-admin accounting users. This method only
        performs read-only validation, so we run it in sudo to avoid the spurious access error.
        """
        return super(AccountMove, self.sudo())._l10n_vn_edi_check_invoice_configuration()
