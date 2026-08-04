# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import datetime
from itertools import islice
import json
import xml.etree.ElementTree as ET
import logging
import re
import werkzeug.utils
from werkzeug.wrappers import Request, Response
import base64
import csv
import sys
import io
import tempfile

from odoo import fields
from odoo import http
from odoo.http import request, route
from odoo import http, tools, _
from odoo.addons.web.controllers.main import WebClient, Binary#, Home
from odoo.addons.web.controllers.home import Home
from odoo.tools.misc import clean_context


SITEMAP_CACHE_TIME = datetime.timedelta(hours=12)
from datetime import datetime as dt
_logger = logging.getLogger(__name__)


class LinkTech(http.Controller):
    #return raw data from the request
    @http.route(['/asi_freight/linktech_ics2_notification'], type='json', auth='public', website=False, csrf=False, cors='*')
    def linktech_ics2_notification(self):
        request_content = json.loads(request.httprequest.data)
        linktech_log = request.env['linktech.log'].sudo().create({
            'date': fields.Datetime.now(),
            'log_type': 'ics2_notification',
            'request_content': json.dumps(request_content)
        })

        try:
            linktech_log.sudo().action_decrypt_data()
        except Exception as e:
            _logger.error(f"Error decrypting data: {e}")

        return {'status': 'success'}