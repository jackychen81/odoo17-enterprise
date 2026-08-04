# -*- coding: utf-8 -*-
import logging
import base64
from datetime import datetime
from lxml import etree
import ftplib
import ssl
from io import BytesIO

try:
    import paramiko
except ImportError:
    paramiko = None

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class FreightOperation(models.Model):
    _inherit = 'freight.operation'

    # CargoSoft-specific computed field
    is_cargosoft_api = fields.Boolean(
        string='Is CargoSoft API',
        compute='_compute_is_cargosoft_api',
        store=True,
    )

    @api.depends('freight_api_credential_id', 'freight_api_credential_id.provider')
    def _compute_is_cargosoft_api(self):
        for rec in self:
            credential = rec._get_api_credential(provider='cargosoft')
            rec.is_cargosoft_api = bool(credential)

    def _compute_can_send_api_prealert(self):
        """CargoSoft prealert logic.

        The prealert can be sent directly from draft (no separate prebooking
        step required for CargoSoft).
        """
        super()._compute_can_send_api_prealert()
        for rec in self:
            if not rec.is_cargosoft_api:
                continue
            rec.can_send_api_prealert = not rec.api_status or rec.api_status in ['draft', 'sent', 'confirmed']

    def _compute_can_reset_api_status(self):
        """CargoSoft reset logic"""
        super()._compute_can_reset_api_status()
        for rec in self:
            if not rec.is_cargosoft_api:
                continue
            rec.can_reset_api_status = rec.api_status in ['sent', 'confirmed', 'error']

    def action_send_api_booking(self):
        """Send CargoSoft booking"""
        for rec in self:
            if rec.is_cargosoft_api:
                rec._send_cargosoft_booking()
            else:
                super().action_send_api_booking()

    def action_send_api_prealert(self):
        """Send CargoSoft prealert"""
        for rec in self:
            if rec.is_cargosoft_api:
                rec._send_cargosoft_prealert()
            else:
                super().action_send_api_prealert()

    def _send_cargosoft_booking(self):
        """Send booking XML to CargoSoft FTP"""
        self.ensure_one()

        if self.operation == 'master':
            houses = self.house_bill_ids.filtered(lambda x: not x.shipment_canceled)
            for house in houses:
                house.with_context(bypass_operation_status=True)._send_cargosoft_booking()
            # Update master status if all houses were sent successfully
            sent_houses = houses.filtered(lambda x: x.api_status == 'sent')
            if len(sent_houses) == len(houses) and len(houses) > 0:
                self.with_context(bypass_operation_status=True).write({'api_status': 'sent'})
            return

        credential = self._get_api_credential(provider='cargosoft')
        if not credential:
            raise UserError(_('No CargoSoft credential found for this operation'))

        # Validate required fields
        errors = []
        if not self.name:
            errors.append(_("Booking Number is missing"))
        if not self.shipper_id:
            errors.append(_("Shipper is missing"))
        if not self.consignee_id:
            errors.append(_("Consignee is missing"))
        
        if errors:
             raise UserError("\n".join(errors))

        # Generate XML
        xml_content = self._generate_cargosoft_xml()
        
        # Upload to FTP
        filename = f"{self.name}.xml"
        
        # Check for Debug Mode
        if credential.cargosoft_debug_mode:
            self.env['freight.api.log'].log_request(
                credential=credential,
                endpoint='FTP_DEBUG',
                method='POST',
                request_body=xml_content.decode('utf-8') if isinstance(xml_content, bytes) else xml_content,
                state='success',
                error_message="Debug Mode: XML generated but not uploaded.",
                operation=self
            )
            # Simulate success update
            # self.write({
            #     'api_status': 'sent', 
            #     'api_booking_id': self.name,
            # })
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Debug Success"),
                    'message': _("XML generated and logged (Debug Mode)."),
                    'type': 'success',
                    'sticky': False,
                }
            }

        self._upload_xml_to_ftp(xml_content, filename, credential)
        
        self.env['freight.api.log'].log_request(
            credential=credential,
            endpoint='FTP_UPLOAD',
            method='POST',
            request_body=xml_content.decode('utf-8') if isinstance(xml_content, bytes) else xml_content,
            state='success',
            error_message=False,
            operation=self
        )
        
        # Update status
        self.write({
            'api_status': 'sent', 
            'api_booking_id': self.name,
        })

        # Send booking notification email
        self.send_cargosoft_booking_email()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Success"),
                'message': _("Booking XML uploaded to CargoSoft successfully."),
                'type': 'success',
                'sticky': False,
            }
        }

    def _send_cargosoft_prealert(self):
        """Send prealert to CargoSoft API"""
        self.ensure_one()
        # For now reusing booking logic or just sending docs
        # Implementation of full prealert logic with email would go here
        return self._send_cargosoft_booking()

    def send_cargosoft_booking_email(self):
        """Send CargoSoft booking notification email (internal)"""
        for rec in self:
            credential = rec._get_api_credential(provider='cargosoft')
            email_to = credential.prealert_email if credential else ''

            if email_to:
                email_to = email_to + ';'

            if rec.company_id.extended_job_no:
                email_to += rec.from_company_id.operation_supervisor_email or ''
            else:
                email_to += rec.company_id.operation_supervisor_email or ''

            if not email_to and self.env.user.partner_id.email:
                email_to = self.env.user.partner_id.email

            if self.env.user.partner_id.email and email_to and \
               self.env.user.partner_id.email not in email_to:
                email_to += ';' + self.env.user.partner_id.email

            if not email_to:
                return

            incoterm_place = ''
            if rec.incoterm_place:
                incoterm_place = rec.incoterm_place.name
            if not incoterm_place and rec.incoterm_place_manual:
                incoterm_place = rec.incoterm_place_manual

            body = '''
CargoSoft Prealert Notification<br/>
            '''

            body += '''
HB/L NO.: ''' + str(rec.name or '') + '''<br/>
SHIPPER: ''' + str(rec.shipper_id.name or '' if rec.shipper_id else '') + '''<br/>
CONSIGNEE: ''' + str(rec.consignee_id.name or '' if rec.consignee_id else '') + '''<br/>
POL: ''' + str(rec.source_location_id.name or '' if rec.source_location_id else '') + '''<br/>
POD: ''' + str(rec.destination_location_id.name or '' if rec.destination_location_id else '') + '''<br/>
CARGO READY DATE: ''' + str(rec.cargo_ready_date or '') + '''<br/>
ETD: ''' + str((rec.booking_feeder_atd and rec.booking_feeder_atd.date()) or
               (rec.booking_feeder_etd and rec.booking_feeder_etd.date()) or
               (rec.etd) or '') + '''<br/>
ETA: ''' + str(rec.eta or '') + '''<br/>
QTY: ''' + str(rec.package_count or '') + ''' ''' + str(rec.package_type.name or '' if rec.package_type else '') + '''<br/>
GROSS WEIGHT: ''' + str(rec.gross_weight or '') + ''' KG<br/>
VOLUME: ''' + str(rec.volume or '') + ''' CBM<br/>
INCOTERMS: ''' + str(rec.incoterm.name or '' if rec.incoterm else '') + ' ' + str(incoterm_place or '') + '''<br/>
PLANNING CONTAINER: '''

            for container in rec.planning_container_ids:
                body += str(container.quantity or '') + ' x ' + str(container.package_type_id.code or '' if container.package_type_id else '') + '<br/>'

            body += '''<br/><br/>
Best regards'''

            # Attach documents flagged "to send" to the prealert email
            attachment_ids = []
            for document in rec.document_ids.filtered(lambda x: x.to_send):
                attachment = self.env['ir.attachment'].with_context(temporary=True).create({
                    'name': document.name,
                    'type': 'binary',
                    'datas': document.file,
                    'res_model': 'mail.message',
                })
                document.to_send = False
                attachment_ids.append(attachment.id)
                body += '<br/>Attachment: ' + attachment.name

            for house_bill in rec.house_bill_ids.filtered(lambda x: not x.shipment_canceled):
                for document in house_bill.document_ids.filtered(lambda x: x.to_send):
                    attachment = self.env['ir.attachment'].with_context(temporary=True).create({
                        'name': document.name,
                        'type': 'binary',
                        'datas': document.file,
                        'res_model': 'mail.message',
                    })
                    document.to_send = False
                    attachment_ids.append(attachment.id)
                    body += '<br/>Attachment: ' + attachment.name

            mail_values = {
                'subject': 'CargoSoft Prealert ' + rec.name,
                'body_html': body,
                'email_from': self.env.user.partner_id.email or '',
                'email_to': email_to,
                'attachment_ids': [(6, 0, attachment_ids)],
            }

            mail = self.env['mail.mail'].sudo().create(mail_values)
            if mail:
                mail.send()
                self.env['mail.message'].create({
                    'body': 'CargoSoft Prealert has been sent and notified by mail to %s :\n %s' % (
                        email_to, body
                    ),
                    'model': 'freight.operation',
                    'res_id': rec.id,
                    'message_type': 'comment',
                    'subtype_id': self.env.ref('mail.mt_comment').id,
                })

    def _generate_cargosoft_xml(self):
        """Generate CargoSoftFile XML content"""
        self.ensure_one()
        
        root = etree.Element("CargoSoftFile", version="7.8.3", nsmap={'xsi': "http://www.w3.org/2001/XMLSchema-instance"})
        
        # Message Header
        msg = etree.SubElement(root, "Message")
        etree.SubElement(msg, "SenderID").text = (self.company_id.name or "")[:30]
        etree.SubElement(msg, "ReceiverID").text = "CARGOSOFT"
        etree.SubElement(msg, "MessageID").text = self.name
        
        msg_date = etree.SubElement(msg, "MessageDate")
        now = datetime.now()
        etree.SubElement(msg_date, "Date").text = now.strftime("%Y-%m-%d")
        etree.SubElement(msg_date, "Time").text = now.strftime("%H:%M:%S")
        
        # File Data
        file_elem = etree.SubElement(root, "File", function="create")
        
        # FileNumber
        file_num = etree.SubElement(file_elem, "FileNumber")
        etree.SubElement(file_num, "Number").text = self.name or ""
        etree.SubElement(file_num, "Company").text = "Heinrich Dehn Internationale Spedition GmbH"
        etree.SubElement(file_num, "Office").text = "G4540"
        
        # Mode of transport
        trans_mode = None
        if self.transport == 'ocean': trans_mode = 'sea'
        elif self.transport == 'air': trans_mode = 'air'
        elif self.transport == 'rail': trans_mode = 'rail'
        elif self.transport == 'truck': trans_mode = 'road'
        
        if not trans_mode:
            raise UserError(_("Unsupported transport mode for CargoSoft XML"))
        
        mot = etree.SubElement(file_elem, "ModeOfTransport")
        mot.set("BlAwbTyp", "OBL")
        mot.text = trans_mode
        
        # TermsOfDelivery
        if self.incoterm:
            tod = etree.SubElement(file_elem, "TermsOfDelivery")
            etree.SubElement(tod, "Code").text = self.incoterm.code
            etree.SubElement(tod, "Description").text = self.incoterm.name
        else:
            raise UserError(_("Incoterm is required for CargoSoft XML"))
            
        # Movement
        movement_code = "FCL"
        if self.ocean_shipment_type in ['lcl', 'conso_lcl']:
            movement_code = "LCL"
        mov = etree.SubElement(file_elem, "Movement")
        etree.SubElement(mov, "Code").text = movement_code
        etree.SubElement(mov, "Description").text = "Full Container Load" if movement_code == "FCL" else "Less than Container Load"

        # Addresses
        addresses_elem = etree.SubElement(file_elem, "Addresses")

        def add_address_coded(parent, cs_code, type_code):
            """Add an address node using CargoSoft Codes."""
            if not cs_code:
                return
            addr = etree.SubElement(parent, "Address", type=type_code)
            codes = etree.SubElement(addr, "Codes")
            etree.SubElement(codes, "Code", type="cs").text = cs_code

        def add_address_formatted(parent, partner, type_code):
            """Add an address node using the Formated structure."""
            if not partner:
                return
            addr = etree.SubElement(parent, "Address", type=type_code)
            fmt = etree.SubElement(addr, "Formated", type="String")
            etree.SubElement(fmt, "Name").text = partner.name or ""
            if partner.street:
                etree.SubElement(fmt, "Street").text = partner.street
            if partner.zip:
                etree.SubElement(fmt, "PostalCode").text = partner.zip
            if partner.city:
                etree.SubElement(fmt, "City").text = partner.city
            if partner.country_id:
                cntry = etree.SubElement(fmt, "Country")
                etree.SubElement(cntry, "CountryCode").text = partner.country_id.code
                etree.SubElement(cntry, "Name").text = partner.country_id.name

        # CZ = Shipper (formatted address)
        if self.shipper_id:
            add_address_formatted(addresses_elem, self.shipper_id, "CZ")
        # CN = Consignee (CargoSoft code via partner.ref)
        if self.consignee_id:
            add_address_coded(addresses_elem, "G1848", "CN")
        # NY = Notify Party (formatted address)
        if self.notify_id:
            add_address_formatted(addresses_elem, self.notify_id, "NY")
        # AUFGEB = Orderer/Client (CargoSoft code via partner.ref)
        if self.customer_id:
            add_address_coded(addresses_elem, "G1848", "AUFGEB")
        # FF = Forwarder (company office code)
        add_address_coded(addresses_elem, "G4540", "FF")
        # NL = Import Forwarder (company office code)
        add_address_coded(addresses_elem, "G4540", "NL")
        # AGT = Agent / Export Forwarder
        if self.agent_id:
            add_address_coded(addresses_elem, "G1973", "AGT")
        
        # References
        refs_elem = etree.SubElement(file_elem, "References")
        # SCAC code (carrier)
        scac_code = None
        if self.shipping_line_id and hasattr(self.shipping_line_id, 'scac_code'):
            scac_code = self.shipping_line_id.scac_code
        elif self.airline_id and hasattr(self.airline_id, 'code'):
            scac_code = self.airline_id.code
        if scac_code:
            etree.SubElement(refs_elem, "Reference", type="scac").text = scac_code
        if self.name:
            etree.SubElement(refs_elem, "Reference", type="bookingnr").text = self.name
        if self.booking_mbl_number: 
            etree.SubElement(refs_elem, "Reference", type="obl").text = self.booking_mbl_number
        if self.name: # HBL
             etree.SubElement(refs_elem, "Reference", type="hbl").text = self.name
             
        # Transports
        transports_elem = etree.SubElement(file_elem, "Transports")
        tr = etree.SubElement(transports_elem, "Transport", type="main", modeOfTransport=trans_mode, direction="import")
        
        props = etree.SubElement(tr, "TransportProperties")
        if self.vessel_id:
            etree.SubElement(props, "TransportProperty", type="vessel").text = self.vessel_id.name
        if self.voyage_no:
            etree.SubElement(props, "TransportProperty", type="voyage").text = self.voyage_no
            
        if self.source_location_id:
            frm = etree.SubElement(tr, "From")
            if self.source_location_id.code:
                codes = etree.SubElement(frm, "Codes")
                etree.SubElement(codes, "Code", type="unloc").text = self.source_location_id.code
            etree.SubElement(frm, "Name").text = self.source_location_id.name
            if self.etd:
                 etree.SubElement(frm, "Estimated").text = self.etd.strftime('%Y-%m-%dT%H:%M:%S')
            if self.source_location_id.country:
                 etree.SubElement(frm, "CountryCode").text = self.source_location_id.country.code

        if self.destination_location_id:
            to_elem = etree.SubElement(tr, "To")
            if self.destination_location_id.code:
                codes = etree.SubElement(to_elem, "Codes")
                etree.SubElement(codes, "Code", type="unloc").text = self.destination_location_id.code
            etree.SubElement(to_elem, "Name").text = self.destination_location_id.name
            if self.eta:
                 etree.SubElement(to_elem, "Estimated").text = self.eta.strftime('%Y-%m-%dT%H:%M:%S')
            if self.destination_location_id.country:
                 etree.SubElement(to_elem, "CountryCode").text = self.destination_location_id.country.code

        # Containers & Goods
        containers_elem = etree.SubElement(file_elem, "Containers")
        goods_elem = etree.SubElement(file_elem, "Goods")

        # Determine packages
        packages = self.freight_packages
        if self.operation == 'house' and not packages and hasattr(self, 'freight_operation_item_lines_house'):
             packages = self.freight_operation_item_lines_house.mapped('master_item_line_package_id')

        for container in packages:
            # Container Node
            cnt = etree.SubElement(containers_elem, "Container")
            etree.SubElement(cnt, "Number").text = container.name or ""
            if container.carrier_seal:
                etree.SubElement(cnt, "SealNo").text = container.carrier_seal
            
            if container.package:
                sz = etree.SubElement(cnt, "Size")
                code_val = container.package.code or container.package.name
                etree.SubElement(sz, "Code", type="iso").text = code_val
                
            etree.SubElement(cnt, "Full").text = "true" 
            if self.incoterm:
                etree.SubElement(cnt, "Incoterm").text = self.incoterm.code
            
            # Determine items
            items = container.freight_item_lines
            if self.operation == 'house' and hasattr(self, 'freight_operation_item_lines_house'):
                 items = self.freight_operation_item_lines_house.filtered(lambda x: x.master_item_line_package_id == container)

            # NetWeight 
            c_net_weight = sum(l.net_weight for l in items) or 0.0
            etree.SubElement(cnt, "NetWeight").text = str(c_net_weight)

            # Goods Wrapper
            good_wrapper = etree.SubElement(goods_elem, "Good")
            pkg_wrapper = etree.SubElement(good_wrapper, "Packaging")
            if container.package:
                 etree.SubElement(pkg_wrapper, "Code", type="iso").text = container.package.code or container.package.name
            
            etree.SubElement(good_wrapper, "GrossWeight", unit="KGM").text = str(container.gross_weight or 0.0)
            
            ref_c = etree.SubElement(good_wrapper, "RefContainers")
            etree.SubElement(ref_c, "ContainerNumber").text = container.name
            
            inner_goods = etree.SubElement(good_wrapper, "Goods")
            
            for item in items:
                g = etree.SubElement(inner_goods, "Good")
                pkg = etree.SubElement(g, "Packaging")
                etree.SubElement(pkg, "Quantity").text = str(round(item.qty or 0))
                if item.package:
                     etree.SubElement(pkg, "Code", type="un").text = "CT"
                else:
                     etree.SubElement(pkg, "Code", type="un").text = "CT"
                
                etree.SubElement(g, "Description").text = item.name or ""
                etree.SubElement(g, "GrossWeight", unit="KGM").text = str(item.gross_weight or 0.0)
                etree.SubElement(g, "NetWeight", unit="KGM").text = str(item.net_weight or 0.0)
                etree.SubElement(g, "Volume", unit="MTQ").text = str(item.volume or 0.0)
                
                ref_ci = etree.SubElement(g, "RefContainers")
                etree.SubElement(ref_ci, "ContainerNumber").text = container.name

        # StatusEvents
        status_events_elem = etree.SubElement(file_elem, "StatusEvents")

        def add_status_event(parent, event_type, date_value):
            if not date_value:
                return
            se = etree.SubElement(parent, "StatusEvent", type=event_type)
            actual = etree.SubElement(se, "ActualEventDate")
            etree.SubElement(actual, "DateTime").text = date_value.strftime('%Y-%m-%dT%H:%M:%S') if hasattr(date_value, 'strftime') else str(date_value) + 'T00:00:00'

        add_status_event(status_events_elem, "BOOKING_PLACED", self.booking_date)
        add_status_event(status_events_elem, "BOOKING_RELEASED", self.booking_release_date)
        add_status_event(status_events_elem, "CARGO_READY_DATE", self.cargo_ready_date)

        return etree.tostring(root, pretty_print=True, xml_declaration=True, encoding='UTF-8')

    def _upload_xml_to_ftp(self, xml_content, filename, credential):
        """Upload content via FTP, FTPS, or SFTP depending on credential configuration."""
        if not credential.ftp_server:
            raise UserError(_("Server is not configured in the credential."))

        protocol = credential.ftp_protocol or 'ftp'

        if protocol == 'sftp':
            self._upload_via_sftp(xml_content, filename, credential)
        elif protocol == 'ftps':
            self._upload_via_ftps(xml_content, filename, credential)
        else:
            self._upload_via_ftp(xml_content, filename, credential)

    def _upload_via_ftp(self, xml_content, filename, credential):
        """Upload via plain FTP."""
        try:
            ftp = ftplib.FTP()
            ftp.connect(credential.ftp_server, credential.ftp_port or 21)
            ftp.login(credential.ftp_user, credential.ftp_password)

            ftp_path = credential.ftp_path or '/'
            if ftp_path and ftp_path != '/':
                ftp.cwd(ftp_path)

            bio = BytesIO(xml_content)
            ftp.storbinary(f'STOR {filename}', bio)
            ftp.quit()

            _logger.info("FTP upload successful: %s", filename)
        except Exception as e:
            _logger.exception("FTP Upload Failed")
            raise UserError(_("FTP Upload Failed: %s") % str(e))

    def _upload_via_ftps(self, xml_content, filename, credential):
        """Upload via FTPS (FTP over TLS)."""
        try:
            ftp = ftplib.FTP_TLS()
            ftp.connect(credential.ftp_server, credential.ftp_port or 990)
            ftp.login(credential.ftp_user, credential.ftp_password)
            ftp.prot_p()  # Secure data connection

            ftp_path = credential.ftp_path or '/'
            if ftp_path and ftp_path != '/':
                ftp.cwd(ftp_path)

            bio = BytesIO(xml_content)
            ftp.storbinary(f'STOR {filename}', bio)
            ftp.quit()

            _logger.info("FTPS upload successful: %s", filename)
        except Exception as e:
            _logger.exception("FTPS Upload Failed")
            raise UserError(_("FTPS Upload Failed: %s") % str(e))

    def _upload_via_sftp(self, xml_content, filename, credential):
        """Upload via SFTP (SSH File Transfer Protocol) using paramiko.SSHClient."""
        if paramiko is None:
            raise UserError(_(
                "The 'paramiko' Python package is required for SFTP transfers. "
                "Please install it: pip install paramiko"
            ))

        client = paramiko.SSHClient()
        if credential.sftp_host_key_check:
            client.load_system_host_keys()
        else:
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        sftp = None
        try:
            host = credential.ftp_server
            port = credential.ftp_port or 22
            remote_path = credential.ftp_path or '/'

            connect_kwargs = {
                'hostname': host,
                'port': port,
                'username': credential.ftp_user,
                'allow_agent': False,
                'look_for_keys': False,
            }

            if credential.sftp_private_key:
                key_file = BytesIO(credential.sftp_private_key.encode('utf-8'))
                try:
                    pkey = paramiko.RSAKey.from_private_key(key_file)
                except paramiko.SSHException:
                    key_file.seek(0)
                    try:
                        pkey = paramiko.Ed25519Key.from_private_key(key_file)
                    except paramiko.SSHException:
                        key_file.seek(0)
                        pkey = paramiko.ECDSAKey.from_private_key(key_file)
                connect_kwargs['pkey'] = pkey
            else:
                connect_kwargs['password'] = credential.ftp_password

            client.connect(**connect_kwargs)
            sftp = client.open_sftp()

            if remote_path and remote_path != '/':
                sftp.chdir(remote_path)

            bio = BytesIO(xml_content)
            sftp.putfo(bio, filename)

            _logger.info("SFTP upload successful: %s to %s:%s%s", filename, host, port, remote_path)

        except paramiko.AuthenticationException as e:
            _logger.exception("SFTP Authentication Failed")
            raise UserError(_("SFTP Authentication Failed: %s") % str(e))
        except paramiko.SSHException as e:
            _logger.exception("SFTP SSH Error")
            raise UserError(_("SFTP SSH Error: %s") % str(e))
        except Exception as e:
            _logger.exception("SFTP Upload Failed")
            raise UserError(_("SFTP Upload Failed: %s") % str(e))
        finally:
            if sftp:
                sftp.close()
            client.close()

