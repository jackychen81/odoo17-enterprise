from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountFapiaoManualIssueWizard(models.TransientModel):
    _name = 'account.fapiao.manual.issue.wizard'
    _description = 'Manually Issue Fapiao'

    fapiao_id = fields.Many2one(
        'account.fapiao',
        string='Fapiao',
        required=True,
        default=lambda self: self._default_fapiao(),
    )
    fapiao_number = fields.Char(string='Fapiao Number', required=True)
    fapiao_url = fields.Char(string='Fapiao URL', required=True)
    notify_operations = fields.Boolean(
        string='Notify Operation Users',
        default=True,
        help='Send a notification to the related operation team after issuing the fapiao.'
    )

    @api.model
    def _default_fapiao(self):
        active_id = self.env.context.get('active_id')
        if active_id:
            return self.env['account.fapiao'].browse(active_id)
        return None

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group('dr_asi_freight.fapiao_manual_override'):
            raise UserError('Only Fapiao Manual Override users can manually issue fapiaos.')
        fapiao = self.fapiao_id
        if not fapiao or fapiao.status != 'sent_to_jinren_cloud':
            raise UserError('The selected fapiao cannot be manually issued.')

        fapiao.write({
            'fapiao_number': self.fapiao_number,
            'fapiao_url': self.fapiao_url,
            'status': 'issued',
        })

        for move in fapiao.account_move_ids:
            if self.fapiao_number:
                move.fapiao = self.fapiao_number
            if self.fapiao_url:
                move.fapiao_url = self.fapiao_url

        body = _('Fapiao manually issued with number %s') % self.fapiao_number
        if self.fapiao_url:
            body += ' ' + _('PDF: <a href="%(url)s" target="_blank">%(url)s</a>') % {'url': self.fapiao_url}
        fapiao.message_post(body=body)

        if self.notify_operations:
            fapiao.notify_operation_users()

        return {'type': 'ir.actions.act_window_close'}
