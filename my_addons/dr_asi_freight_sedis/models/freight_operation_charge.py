# -*- coding: utf-8 -*-
import logging
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError
from random import choice
from string import digits
from json import dumps
import re
import json
import datetime
import requests

_logger = logging.getLogger(__name__)

class FreightOperationCharge(models.Model):
    _inherit = 'freight.operation.charge'

    #shipment_operation = fields.Selection([('direct', 'Direct'), ('master', 'Master'), ('direct', 'Direct')], related='shipment_id.operation', store=True)