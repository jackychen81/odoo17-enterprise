# -*- coding: utf-8 -*-
import logging
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import ValidationError, UserError
from bs4 import BeautifulSoup
from random import choice
from string import digits
from json import dumps
import json
import datetime
import requests
import math
import socket
from ftplib import FTP, FTP_TLS
from pathlib import Path
import io
import base64
from num2words import num2words



class PartnerSubmission(models.Model):
    _inherit = 'partner.submission'

    name_short = fields.Char(string='Short Name', required=False, size=59)

    def _check_if_exists_in_ufida(self):
        pass

    def submit_to_ufida(self):
        pass