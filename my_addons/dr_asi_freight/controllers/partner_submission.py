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


class ParnerSubmission(http.Controller):

    #return raw data from the request
    @http.route(['/asi_freight/partner_submission'], type='json', auth='public', website=False, csrf=False, cors='*')
    def partner_submission(self):

        request_content = json.loads(request.httprequest.data)

        '''
        client specs:

        CLIENT	Pays_Firme	String	2	entité France ou Belgique	BE
        CLIENT	Code	String	14	Référence du client	F123456789
        CLIENT	Nom	Date	30	Nom du client	Toy ETS
        CLIENT	Adresse1	Date	50	Adresse première ligne	Zoning A 22
        CLIENT	Adresse2	String	50	Adresse seconde ligne	57, rue du centre
        CLIENT	Code_Postal	String	10	Code postal	76520
        CLIENT	Ville	String	50	Localité	Franqueville-Saint-Pierre
        CLIENT	Code_Pays	String	2	Code du pays	FR
        CLIENT	Telephone	String	20	Tel	06 25 14 15 25
        CLIENT	Site_Web	String	50	Site internet	www.toyets.test.fr
        CLIENT	Email	String	50	Adresse email	info@toyets.fr
        CLIENT	Num_TVA	String	20	Identification TVA	FR32 123456789
        '''
        
        #get the values from the request
        country_code = request_content.get('country_code')
        sedis_code = request_content.get('sedis_code')
        name = request_content.get('name')
        address1 = request_content.get('address1')
        address2 = request_content.get('address2')
        zip = request_content.get('zip')
        city = request_content.get('city')
        phone = request_content.get('phone')
        website = request_content.get('website')
        email = request_content.get('email')
        vat = request_content.get('vat')
        eori = request_content.get('eori')
        from_system = request_content.get('from_system')

        '''
        url: https://www.asi-logistics.asia/asi_freight/partner_submission
        type: POST
        content-type: application/json

        {
            "country_code": "BE",
            "external_code": "F123456789",
            "name": "Toy ETS",
            "address1": "Zoning A 22",
            "address2": "57, rue du centre",
            "zip": "76520",
            "city": "Franqueville-Saint-Pierre",
            "phone": "06 25 14 15 25",
            "website": "www.toyets.test.fr",
            "email": "info@toyets.fr",
            "vat": "FR32 123456789",
            "eori": "FR32 123456789",
            "from_system": "HD"
        }
        '''

        if not name or not address1 or not zip or not city or not phone or not vat:
            return json.dumps({'status':'error', 'partner_submission_id': '', 'error': 'Please fill in all fields'})

        vat_partner_ids = request.env['res.partner'].sudo().search([('vat', '=', vat)])
        if vat_partner_ids:
            return json.dumps({'status':'error', 'partner_submission_id': '', 'error': 'Partner with this VAT already exists'})


        country_id = request.env['res.country'].sudo().search([('code', '=', country_code)], limit=1)

        if len(name) > 97:
            name = name[:97]

        name_short = name
        if len(name_short) > 59:
                name_short = name_short[:59]

        values = {
            'sedis_code': sedis_code,
            'name': name,
            'name_short': name_short,
            'invoice_name': name,
            'country_id': country_id.id or False,
            'address': address1 or '' + ' ' + address2 or '',
            'zip': zip,
            'city': city,
            'phone': phone,
            'website': website,
            'email': email,
            'vat': vat,
            'eori': eori,
            'from_system': from_system,
            'is_consignee': True,
        }

        # create new partner sumbission with those values:
        partner_submission = request.env['partner.submission'].sudo().create(values)

        if partner_submission.from_system == 'SEDIS':
            context = clean_context(request.env.context)
            context.update({
                'bypass_submission_permission': True,
            })

            partner_submission.sudo().with_context(context).action_approve()

        '''
        context = clean_context(self.env.context)
        context.update({
            'mail_create_nosubscribe': True,
            'mail_auto_subscribe_no_notify': True,
        })
        sheets = super(HrExpenseSheet, self.with_context(context)).create(vals_list)
        '''

        #return json object with status success and the partner_submission id
        return json.dumps({'status':'success', 'partner_submission_id': partner_submission.id, 'error': ''})