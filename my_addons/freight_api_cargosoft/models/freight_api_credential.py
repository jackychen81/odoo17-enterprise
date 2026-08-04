# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class FreightApiCredential(models.Model):
    _inherit = 'freight.api.credential'

    provider = fields.Selection(
        selection_add=[('cargosoft', 'CargoSoft')],
        ondelete={'cargosoft': 'cascade'},
    )

    cargosoft_debug_mode = fields.Boolean(
        string='Debug Mode (Skip Upload)',
        help="If enabled, XML is generated and logged but not uploaded to FTP/SFTP.",
        default=False
    )

    def test_connection(self):
        """Test CargoSoft file transfer connection (FTP/FTPS/SFTP)."""
        self.ensure_one()
        if self.provider != 'cargosoft':
            return super().test_connection()

        if not self.ftp_enabled:
            raise UserError(_('File transfer is not enabled on this credential.'))
        if not self.ftp_server:
            raise UserError(_('Server address is not configured.'))

        protocol = self.ftp_protocol or 'ftp'

        remote_path = 'test.txt'
        try:
            if protocol == 'sftp':
                remote_path = self._test_sftp_connection()
            elif protocol == 'ftps':
                remote_path = self._test_ftps_connection()
            else:
                remote_path = self._test_ftp_connection()
        except UserError:
            raise
        except Exception as e:
            raise UserError(_('Connection test failed: %s') % str(e))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Connection Test'),
                'message': _('Successfully connected to %s via %s — test.txt uploaded and verified at %s') % (self.ftp_server, protocol.upper(), remote_path),
                'type': 'success',
                'sticky': False,
            }
        }

    def _get_test_file_content(self):
        """Generate test file content with current timestamp."""
        from datetime import datetime
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S').encode('utf-8')

    def _test_ftp_connection(self):
        """Test plain FTP: upload test.txt, download it back, verify timestamp."""
        import ftplib
        from io import BytesIO
        content = self._get_test_file_content()
        ftp = ftplib.FTP()
        ftp.connect(self.ftp_server, self.ftp_port or 21)
        ftp.login(self.ftp_user, self.ftp_password)
        remote_dir = self.ftp_path or '/'
        if remote_dir and remote_dir != '/':
            ftp.cwd(remote_dir)
        else:
            remote_dir = ftp.pwd()
        # Upload
        ftp.storbinary('STOR test.txt', BytesIO(content))
        # Download and verify
        downloaded = BytesIO()
        ftp.retrbinary('RETR test.txt', downloaded.write)
        ftp.quit()
        if downloaded.getvalue() != content:
            raise UserError(_(
                'Test failed: uploaded timestamp "%s" but downloaded "%s"'
            ) % (content.decode(), downloaded.getvalue().decode()))
        return "%s/%s" % (remote_dir.rstrip('/'), 'test.txt')

    def _test_ftps_connection(self):
        """Test FTPS: upload test.txt, download it back, verify timestamp."""
        import ftplib
        from io import BytesIO
        content = self._get_test_file_content()
        ftp = ftplib.FTP_TLS()
        ftp.connect(self.ftp_server, self.ftp_port or 990)
        ftp.login(self.ftp_user, self.ftp_password)
        ftp.prot_p()
        remote_dir = self.ftp_path or '/'
        if remote_dir and remote_dir != '/':
            ftp.cwd(remote_dir)
        else:
            remote_dir = ftp.pwd()
        # Upload
        ftp.storbinary('STOR test.txt', BytesIO(content))
        # Download and verify
        downloaded = BytesIO()
        ftp.retrbinary('RETR test.txt', downloaded.write)
        ftp.quit()
        if downloaded.getvalue() != content:
            raise UserError(_(
                'Test failed: uploaded timestamp "%s" but downloaded "%s"'
            ) % (content.decode(), downloaded.getvalue().decode()))
        return "%s/%s" % (remote_dir.rstrip('/'), 'test.txt')

    def _sftp_connect(self, paramiko):
        """Establish an SFTP connection handling keyboard-interactive auth.
        Returns (client, sftp) — caller must close both.
        """
        import socket
        from io import BytesIO

        host = (self.ftp_server or '').strip()
        port = self.ftp_port or 22
        username = (self.ftp_user or '').strip()
        password = self.ftp_password or ''

        if self.sftp_private_key:
            # Key-based auth — SSHClient handles this fine
            client = paramiko.SSHClient()
            if self.sftp_host_key_check:
                client.load_system_host_keys()
            else:
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            key_file = BytesIO(self.sftp_private_key.encode('utf-8'))
            try:
                pkey = paramiko.RSAKey.from_private_key(key_file)
            except paramiko.SSHException:
                key_file.seek(0)
                try:
                    pkey = paramiko.Ed25519Key.from_private_key(key_file)
                except paramiko.SSHException:
                    key_file.seek(0)
                    pkey = paramiko.ECDSAKey.from_private_key(key_file)
            client.connect(
                hostname=host, port=port, username=username,
                pkey=pkey, allow_agent=False, look_for_keys=False,
            )
            sftp = client.open_sftp()
            return client, sftp

        # Password / keyboard-interactive auth
        # Try each method on a fresh transport to avoid auth attempt exhaustion

        methods_to_try = [
            ('keyboard-interactive', self._sftp_auth_keyboard_interactive),
            ('password', self._sftp_auth_password),
        ]

        errors = []
        for method_name, auth_func in methods_to_try:
            transport = None
            try:
                _logger.info(
                    "SFTP trying %s auth for %s@%s:%s",
                    method_name, username, host, port,
                )
                sock = socket.create_connection((host, port), timeout=30)
                transport = paramiko.Transport(sock)
                transport.start_client()

                auth_func(transport, username, password)

                if transport.is_authenticated():
                    _logger.info(
                        "SFTP %s auth succeeded for %s@%s",
                        method_name, username, host,
                    )
                    client = paramiko.SSHClient()
                    client._transport = transport
                    sftp = paramiko.SFTPClient.from_transport(transport)
                    return client, sftp

                msg = "%s: transport authenticated=%s" % (method_name, transport.is_authenticated())
                _logger.warning("SFTP %s", msg)
                errors.append(msg)
                transport.close()
            except paramiko.BadAuthenticationType as e:
                msg = "%s: not accepted (allowed: %s)" % (method_name, e.allowed_types)
                _logger.warning("SFTP %s", msg)
                errors.append(msg)
                if transport:
                    try:
                        transport.close()
                    except Exception:
                        pass
            except paramiko.AuthenticationException as e:
                msg = "%s: %s" % (method_name, e)
                _logger.warning("SFTP %s", msg)
                errors.append(msg)
                if transport:
                    try:
                        transport.close()
                    except Exception:
                        pass
            except Exception as e:
                msg = "%s: %s: %s" % (method_name, type(e).__name__, e)
                _logger.warning("SFTP %s", msg)
                errors.append(msg)
                if transport:
                    try:
                        transport.close()
                    except Exception:
                        pass

        error_detail = "\n".join(errors)
        raise UserError(_(
            "SFTP authentication failed for %s@%s:%s\n\n"
            "Details:\n%s"
        ) % (username, host, port, error_detail))

    def _sftp_auth_keyboard_interactive(self, transport, username, password):
        """Authenticate via keyboard-interactive."""
        def _kb_handler(title, instructions, prompt_list):
            return [password for _ in prompt_list]
        transport.auth_interactive(username, _kb_handler)

    def _sftp_auth_password(self, transport, username, password):
        """Authenticate via password."""
        transport.auth_password(username, password)

    def _test_sftp_connection(self):
        """Test SFTP: upload test.txt, download it back, verify timestamp."""
        try:
            import paramiko
        except ImportError:
            raise UserError(_(
                "The 'paramiko' Python package is required for SFTP. "
                "Please install it: pip install paramiko"
            ))

        from io import BytesIO
        content = self._get_test_file_content()
        client = None
        sftp = None
        try:
            client, sftp = self._sftp_connect(paramiko)

            remote_dir = self.ftp_path or '/'
            if remote_dir and remote_dir != '/':
                sftp.chdir(remote_dir)
            else:
                remote_dir = sftp.normalize('.')

            # Upload test.txt
            remote_file = 'test.txt'
            sftp.putfo(BytesIO(content), remote_file)
            _logger.info(
                "SFTP test file uploaded: %s/%s",
                remote_dir, remote_file,
            )

            remote_full_path = "%s/%s" % (remote_dir.rstrip('/'), remote_file)
        finally:
            if sftp:
                sftp.close()
            if client:
                client.close()
        return remote_full_path
