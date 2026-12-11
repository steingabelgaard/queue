# Copyright 2019 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import json
from unittest.mock import patch

import freezegun
from dateutil.relativedelta import relativedelta

import odoo.tests.common as common
from odoo import fields

from odoo.addons.web.controllers.export import ExcelExport

data_csv = {
    "data": """{"format": "csv", "model": "res.partner",
            "fields": [{"name": "id", "label": "External ID"},
                    {"name": "display_name", "label": "Display Name"},
                    {"name": "email", "label": "Email"},
                    {"name": "phone", "label": "Phone"}],
            "ids": false,
            "domain": [],
            "context": {"lang": "en_US", "tz": "Europe/Brussels", "uid": 2},
            "import_compat": false,
            "user_ids": [6]
            }"""
}

data_xls = {
    "data": """{"format": "xlsx", "model": "res.partner",
            "fields": [{"name": "id", "label": "External ID"},
                    {"name": "display_name", "label": "Display Name"},
                    {"name": "email", "label": "Email"},
                    {"name": "phone", "label": "Phone"}],
            "ids": false,
            "domain": [],
            "context": {"lang": "en_US", "tz": "Europe/Brussels", "uid": 2},
            "import_compat": false,
            "user_ids": [6]
            }"""
}


class TestBaseExportAsync(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.delay_export_obj = self.env["delay.export"]
        self.job_obj = self.env["queue.job"]
        self.env.user.email = "base_export_async@example.com"

    def _params(self, data):
        params = json.loads(data.get("data"))
        params["user_ids"] = [self.env.user.id]
        return params

    def test_delay_export(self):
        """Check that the call create a new JOB"""
        nbr_job = len(self.job_obj.search([]))
        self.delay_export_obj.delay_export(data_csv)
        new_nbr_job = len(self.job_obj.search([]))
        self.assertEqual(new_nbr_job, nbr_job + 1)

    def test_export_csv(self):
        """Check that the export generate an attachment and email"""
        params = self._params(data_csv)
        mails = self.env["mail.mail"].search([])
        attachments = self.env["ir.attachment"].search([])
        self.delay_export_obj.export(params)
        new_mail = self.env["mail.mail"].search([]) - mails
        new_attachment = self.env["ir.attachment"].search([]) - attachments
        self.assertEqual(len(new_mail), 1)
        self.assertEqual(new_attachment.name, "res.partner.csv")
        # The attachment is accessible from any session thanks to the token
        self.assertTrue(new_attachment.access_token)
        self.assertIn("&amp;access_token=", new_mail.body)
        export_record = self.env["delay.export"].browse(new_attachment.res_id)
        self.assertEqual(export_record.model_description, "Contact")

    def test_export_default_user(self):
        """The current user receives the export when no user_ids are given"""
        params = json.loads(data_csv["data"])
        params.pop("user_ids")
        mails = self.env["mail.mail"].search([])
        self.delay_export_obj.export(params)
        new_mail = self.env["mail.mail"].search([]) - mails
        self.assertEqual(len(new_mail), 1)
        self.assertEqual(new_mail.recipient_ids, self.env.user.partner_id)

    def test_export_xls(self):
        """Check that the export generate an attachment and email"""
        params = self._params(data_xls)
        mails = self.env["mail.mail"].search([])
        attachments = self.env["ir.attachment"].search([])
        with patch.object(ExcelExport, "from_data", return_value=b"\x41\x42\x43\x44"):
            self.delay_export_obj.export(params)
        new_mail = self.env["mail.mail"].search([]) - mails
        new_attachment = self.env["ir.attachment"].search([]) - attachments
        self.assertEqual(len(new_mail), 1)
        self.assertEqual(new_attachment.name, "res.partner.xlsx")

    def test_cron_delete(self):
        """Check that cron delete attachment after TTL"""
        other_user = self.env["res.users"].create(
            {
                "login": "base_export_async_other_user",
                "name": "base_export_async_other_user",
                "email": "base_export_async_other@example.com",
                "group_ids": [(6, 0, self.env.ref("base.group_user").ids)],
            }
        )
        params = self._params(data_csv)
        params["user_ids"] = other_user.ids
        attachments = self.env["ir.attachment"].search([])
        self.delay_export_obj.export(params)
        new_attachment = self.env["ir.attachment"].search([]) - attachments
        time_to_live = (
            self.env["ir.config_parameter"].sudo().get_param("attachment.ttl", 7)
        )
        date_today = fields.Datetime.now()
        date_past_ttl = date_today + relativedelta(days=int(time_to_live))
        with freezegun.freeze_time(date_past_ttl):
            self.delay_export_obj.cron_delete()

        # The attachment must be deleted, even if the export belongs to
        # another user than the one running the cron.
        self.assertFalse(new_attachment.exists())

    def test_portal_export(self):
        """Check that we make attachments externally accessible for portal users"""
        portal_user = self.env["res.users"].create(
            {
                "login": "base_export_async_portal_user",
                "name": "base_export_async_portal_user",
                "email": "base_export_async_portal@example.com",
                "group_ids": self.env.ref("base.group_portal").ids,
            }
        )
        params = self._params(data_csv)
        params["user_ids"] = portal_user.ids
        attachments = self.env["ir.attachment"].search([])
        mails = self.env["mail.mail"].search([])
        self.delay_export_obj.export(params)
        new_attachment = self.env["ir.attachment"].search([]) - attachments
        self.assertTrue(new_attachment.access_token)
        new_mail = self.env["mail.mail"].search([]) - mails
        self.assertIn("&amp;access_token=", new_mail.body)
