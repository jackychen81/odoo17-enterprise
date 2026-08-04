# -*- coding: utf-8 -*-
import logging
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError
from random import choice
from string import digits
from json import dumps
import json

_logger = logging.getLogger(__name__)

class ShipmentContainer(models.Model):
    _name = 'shipment.container'
    _description = 'Shipment Container'
    _order = 'sequence, id'