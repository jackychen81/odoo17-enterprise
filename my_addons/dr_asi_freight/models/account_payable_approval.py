import datetime
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import json


class AccountMove(models.Model):
    _inherit = 'account.move'

    payable_approval_id = fields.Many2one('account.payable.approval', copy=False)
    payable_approval_status = fields.Selection(related='payable_approval_id.status', store=True)

    def action_unlink_payable_approval(self):
        for move in self:
            payable_approve_id = None
            if move.payable_approval_id:
                payable_approve_id = move.payable_approval_id
            move.payable_approval_id = False
            if payable_approve_id:
                payable_approve_id._onchange_company_currency_partner()


class AccountPayableApproval(models.Model):
    _name = 'account.payable.approval'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    
    is_freight_payable_approval = fields.Boolean(default=False, string='Is Freight Payable Approval', tracking=True)

    display_currency_warning = fields.Boolean(compute='_compute_display_currency_warning')

    @api.depends('currency_id', 'move_ids', 'move_ids.currency_id')
    def _compute_display_currency_warning(self):
        for approval in self:
            approval_currency_id = approval.currency_id
            display_currency_warning = False
            for move_id in approval.move_ids:
                if move_id.currency_id != approval_currency_id:
                    display_currency_warning = True

            approval.display_currency_warning = display_currency_warning

    freight_operation_ids = fields.Many2many('freight.operation', string='Freight Operations', compute='_compute_freight_operations', store=False)
    related_freight_operation_ids = fields.Many2many('freight.operation', string='Related Freight Operations', compute='_compute_freight_operations', store=False)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    from_company_id = fields.Many2one('res.company', default=lambda self: self.company_id, required=True)
    company_id_extended_job_no = fields.Boolean(related='company_id.extended_job_no', store=True)
    employee_id = fields.Many2one('hr.employee', string='Request Employee', default=lambda self: self.env.user.employee_id, required=True)

    payment_method = fields.Selection(
        [('cash', 'Cash'), ('tt', 'TT'), ('cheque', 'Cheque')],
        default='tt', required=True)

    payment_method_manual = fields.Char()

    @api.onchange('company_id')
    def onchange_company_id(self):
        for approval in self:
            approval.from_company_id = approval.company_id

    def _compute_freight_operations(self):
        for approval in self:
            approval.freight_operation_ids = approval.move_ids.mapped('freight_operation_id')

            related_freight_operations = self.env['freight.operation']
            for operation in approval.freight_operation_ids:
                # search for any operation that reference this operation and which is not in approval.freight_operation_ids and related_freight_operations yet
                related_operations = self.env['freight.operation'].search([('main_job_id', '=', operation.id), ('id', 'not in', approval.freight_operation_ids.ids + related_freight_operations.ids)])
                related_freight_operations += related_operations

                related_operations = self.env['freight.operation'].search([('parent_id', '=', operation.id), ('id', 'not in', approval.freight_operation_ids.ids + related_freight_operations.ids)])
                related_freight_operations += related_operations

                related_operations = self.env['freight.operation'].search([('split_from_operation_id', '=', operation.id), ('id', 'not in', approval.freight_operation_ids.ids + related_freight_operations.ids)])
                related_freight_operations += related_operations
                
                # find copy job (same name but start with CC) and add to related_freight_operations
                copy_operations = self.env['freight.operation'].search([('name', 'like', 'CC' + operation.name), ('id', 'not in', approval.freight_operation_ids.ids + related_freight_operations.ids)])
                related_freight_operations += copy_operations

                # find the master if it's a house job and add to related_freight_operations
                if operation.operation == 'house':
                    master_operation = operation.main_job_id
                    if master_operation and master_operation.id not in approval.freight_operation_ids.ids and master_operation.id not in related_freight_operations.ids:
                        related_freight_operations += master_operation

                # if jobname start with CC find any job without CC and add to related_freight_operations
                if operation.name.startswith('CC'):
                    copy_operations = self.env['freight.operation'].search([('name', '=', operation.name[2:]), ('id', 'not in', approval.freight_operation_ids.ids + related_freight_operations.ids)])
                    related_freight_operations += copy_operations

            approval.related_freight_operation_ids = related_freight_operations
            
    deadline = fields.Date()
    exchange_rate = fields.Char()
    localized_partner_name = fields.Char()
    remarks = fields.Text()

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        for approval in self:
            approval.localized_partner_name = approval.partner_id.company_localized_name

    cost_center = fields.Selection([
        ('SHANGHAI BRANCH', 'SHANGHAI BRANCH'),
        ('NINGBO BRANCH', 'NINGBO BRANCH'),
        ('QINGDAO BRANCH', 'QINGDAO BRANCH'),
        ('XIAMEN BRANCH', 'XIAMEN BRANCH'),
        ('SHENZHEN BRANCH', 'SHENZHEN BRANCH'),
        ('HONGKONG BRANCH', 'HONGKONG BRANCH'),
        ('MOVERS', 'MOVERS'),
        ('SEA MGMT', 'SEA MGMT'),
        ('CAMBODIA BRANCH', 'CAMBODIA BRANCH'),
        ('VIETNAM BRANCH', 'VIETNAM BRANCH'),
        ('HQ', 'HQ'),
    ], string='Cost Center', tracking=True)

    name = fields.Char(copy=False)

    # @api.model
    # def create(self, vals):
    #     if 'name' not in vals or not vals['name']:
    #         vals['name'] = self.env['ir.sequence'].next_by_code('payable.approval')
    #     return super(AccountPayableApproval, self).create(vals)

    date = fields.Date()
    status = fields.Selection([
        ('draft', 'Draft'),
        ('to_approve', 'To Approve'),
        ('finance_approved', 'Finance Approved'),
        ('approved', 'Approved'),
        ('payment_ready', 'Payment Ready'),
        ('done', 'Done')
    ], default='draft', tracking=True)
    partner_id = fields.Many2one('res.partner', required=True)
    partner_ids = fields.Many2many('res.partner', required=True)
    move_ids = fields.One2many('account.move', 'payable_approval_id', readonly=True, copy=False)
    currency_id = fields.Many2one('res.currency', required=True, default=lambda self: self.env.company.currency_id)
    total_amount_currency  = fields.Monetary(compute='_compute_total_amount_currency', store=True)
    total_amount_currency_manual_rate = fields.Monetary()

    @api.onchange('company_id', 'currency_id', 'partner_id', 'total_amount_currency', 'move_ids', 'total_amount_currency_manual_rate')
    def _onchange_company_currency_partner(self):
        for approval in self:
            amount = approval.total_amount_currency
            if approval.display_currency_warning:
                amount = approval.total_amount_currency_manual_rate
            approval.name = (approval.company_id.company_letter_code or '') + ' - ' + (approval.partner_id.name or '') + ' - ' + str(amount or '') + ' ' + (approval.currency_id.name or '')
            if approval.is_freight_payable_approval:
                if not approval.remarks:
                    approval.remarks = 'Buy Bill'
                if not approval.date:
                    approval.date = fields.Date.today()
                if not approval.cost_center:
                    approval.cost_center = approval.company_id.cost_center

    def total_amount_currency_data(self):
        total_amount_currency_data = []

        for move in self.move_ids:
            currency_name = move.currency_id.name
            amount = -move.amount_total_in_currency_signed
            found = False
            for data in total_amount_currency_data:
                if data['currency_name'] == currency_name:
                    data['amount'] += amount
                    found = True
                    break
            if not found:
                total_amount_currency_data.append({
                    'currency_name': currency_name,
                    'amount': amount,
                })
        return total_amount_currency_data

    total_amount_currency_data_json = fields.Char(_('Total Amount Currency Data'), compute='_compute_total_amount_currency_data')

    def _compute_total_amount_currency_data(self):
        for approval in self:
            total_amount_currency_data = approval.total_amount_currency_data()
            approval.total_amount_currency_data_json = json.dumps(total_amount_currency_data)
            

    @api.onchange('partner_ids')
    def _onchange_partner_ids(self):
        for approval in self:
            if approval.partner_id.id not in approval.partner_ids.ids:
                approval.partner_id = None
            if len(approval.partner_ids) > 0 and not approval.partner_id:
                if approval.partner_id.id not in approval.partner_ids.ids:
                    approval.partner_id = approval.partner_ids[0]

    def action_open_payable_approval_move_wizard(self):
        return {
            'name': _('Add Payable Approval Move'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payable.approval.move.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_payable_approval_id': self.id,
                'default_partner_id': self.partner_id.id,
            }
        }

    def action_open_payable_approval_import_statement_wizard(self):
        return {
            'name': _('Add Payable Approval Import Statement'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payable.approval.import.statement.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_account_payable_approval_id': self.id,
                'default_partner_id': self.partner_id.id,
            }
        }

    def action_post_draft_bill(self):
        for approval in self:
            for move in approval.move_ids:
                if move.state == 'draft':
                    move.action_post()

    def action_draft(self):
        for approval in self:
            if approval.status in ['approved', 'payment_ready', 'done'] and not self.env.user.has_group('dr_asi_freight.freight_payable_approval_reset'):
                raise UserError('You cannot move this payable approval back to draft from its current status (%s).' % approval.status)
            approval.status = 'draft'

    def action_to_approve(self):
        for approval in self:
            if approval.status in ['approved', 'payment_ready', 'done'] and not self.env.user.has_group('dr_asi_freight.freight_payable_approval_reset'):
                raise UserError('You cannot move this payable approval back to draft from its current status (%s).' % approval.status)
            
            approval.status = 'to_approve'
            deadline = approval.deadline or datetime.datetime.now()
            # branch manager qui recoit sa demande, lie au manager de payment approval au nivdau de la societe

            if approval.is_freight_payable_approval:
                approver_id = approval.sudo().from_company_id.payable_finance_approval_approver_id
                activity_id = self.env['mail.activity'].sudo().create({
                    'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                    'summary': 'Please approve freight payable approval (finance)',
                    'date_deadline': deadline,
                    'res_id': approval.id,
                    'res_model_id': self.env['ir.model']._get('account.payable.approval').id,
                    'user_id': approver_id.id,
                })

            else:
                approver_id = approval.sudo().from_company_id.payable_approval_approver_id
                activity_id = self.env['mail.activity'].sudo().create({
                    'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                    'summary': 'Please approve payable approval',
                    'date_deadline': deadline,
                    'res_id': approval.id,
                    'res_model_id': self.env['ir.model']._get('account.payable.approval').id,
                    'user_id': approver_id.id,
                })


    def action_approved(self):
        for approval in self:
            if approval.status in ['approved', 'payment_ready', 'done'] and not self.env.user.has_group('dr_asi_freight.freight_payable_approval_reset'):
                raise UserError('You cannot move this payable approval back to draft from its current status (%s).' % approval.status)
            
            deadline = approval.deadline or datetime.datetime.now()

            if approval.status == 'to_approve' and approval.is_freight_payable_approval:
                
                if approval.sudo().from_company_id.payable_finance_approval_approver_id.id == self.env.user.id:
                    approval.status = 'finance_approved'

                    approver_id = approval.sudo().from_company_id.payable_approval_approver_id
                    activity_id = self.env['mail.activity'].sudo().create({
                        'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                        'summary': 'Please approve freight payable approval',
                        'date_deadline': deadline,
                        'res_id': approval.id,
                        'res_model_id': self.env['ir.model']._get('account.payable.approval').id,
                        'user_id': approver_id.id,
                    })
                else:
                    raise UserError('You are not authorized to approve this payable approval (finance).')

            elif ((approval.status == 'to_approve' and not approval.is_freight_payable_approval) or (approval.status == 'finance_approved' and approval.is_freight_payable_approval)):
                if approval.from_company_id.payable_approval_approver_id.id == self.env.user.id:
                    approval.status = 'approved'
                    # action to be done by the payment preparer on commapny
                    preparer_id = approval.sudo().from_company_id.payable_approval_preparer_id

                    #close activity for approver
                    self.env['mail.activity'].sudo().search([('res_id', '=', approval.id), ('res_model_id', '=', self.env['ir.model']._get('account.payable.approval').id), ('summary', '=', 'Please approve payable approval')]).action_feedback()
                    
                    activity_id = self.env['mail.activity'].sudo().create({
                        'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                        'summary': 'Please prepare payment',
                        'date_deadline': deadline,
                        'res_id': approval.id,
                        'res_model_id': self.env['ir.model']._get('account.payable.approval').id,
                        'user_id': preparer_id.id,
                    })
                else:
                    raise UserError('You are not authorized to approve this payable approval.')

            else:
                raise UserError('This payable approval is not in a valid state for approval.')

    def action_payment_ready(self):
        for approval in self:
            # allow internal transition even when write is guarded by context

            approval.with_context(bypass_payable_approval_write=True).write({'status': 'payment_ready'})
            
            final_approver_id = approval.sudo().from_company_id.payable_approval_final_approver_id
            
            #close activity for preparer
            self.env['mail.activity'].sudo().search([('res_id', '=', approval.id), ('res_model_id', '=', self.env['ir.model']._get('account.payable.approval').id), ('summary', '=', 'Please prepare payment')]).action_feedback()

            activity_id = self.env['mail.activity'].sudo().create({
                'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                'summary': 'Please approve final payment',
                'date_deadline': datetime.datetime.now(),
                'res_id': approval.id,
                'res_model_id': self.env['ir.model']._get('account.payable.approval').id,
                'user_id': final_approver_id.id,
            })

    def action_done(self):
        for approval in self:

            #close activity for final approver
            self.env['mail.activity'].sudo().search([('res_id', '=', approval.id), ('res_model_id', '=', self.env['ir.model']._get('account.payable.approval').id), ('summary', '=', 'Please approve final payment')]).action_feedback()
            # allow internal transition even when write is guarded by context
            approval.with_context(bypass_payable_approval_write=True).write({'status': 'done'})

    def write(self, vals):
        """Prevent external writes when the approval is already approved/payment_ready/done.

        To bypass this guard use context key 'bypass_payable_approval_write'=True (used internally
        by action methods that need to progress the workflow).
        """
        # If bypass flag present, allow write
        if self.env.context.get('bypass_payable_approval_write'):
            return super(AccountPayableApproval, self).write(vals)

        # Determine if any record would be transitioning or being modified while in a locked state
        locked_states = ('approved', 'payment_ready', 'done')
        for rec in self:
            # if record currently in locked state and write attempts to change any field
            # (other than status field when moving backwards which we still want to forbid), block it
            if rec.status in locked_states and not self.env.user.has_group('dr_asi_freight.freight_payable_approval_reset'):
                # allow no writes at all on locked records
                raise UserError('This payable approval cannot be modified when its status is %s.' % rec.status)

        return super(AccountPayableApproval, self).write(vals)

    def compute_total_amount_currency(self):
        for approval in self:
            approval._compute_total_amount_currency()

    @api.depends('move_ids')
    def _compute_total_amount_currency(self):
        for approval in self:
            total_amount_currency = 0
            
            for move in approval.move_ids:
                total_amount_currency -= approval.currency_id._convert(move.amount_total_in_currency_signed, move.currency_id, move.company_id, move.date or fields.Date.today())

            approval.total_amount_currency = total_amount_currency

            if approval.is_freight_payable_approval:
                approval._onchange_company_currency_partner()

    # def action_post(self):
    #     for approval in self:
    #         approval.move_ids.write({'state': 'posted'})

    #over load unlink

    def unlink(self):
        for approval in self:
            if approval.status != 'draft':
                raise UserError('You cannot delete a payable approval that is not in draft status.')
        return super(AccountPayableApproval, self).unlink()