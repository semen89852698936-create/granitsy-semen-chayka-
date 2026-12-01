"""Synthetic email-only consultation tests; no real messages."""
import os
import unittest
from unittest.mock import patch
from flask import Flask
import v2_consultation_mail as mail

URL="https://localhost"
PATH="/api/v2/consultation-mail"
DATA={"first_name":"Тест","last_name":"Примеров","phone":"+10000000000","messenger":"telegram","reason":"Учебный пример обращения","consent":True}
ENV={"V2_CONSULTATION_MAIL_ENABLED":"1","V2_CONSULTATION_EMAIL":"author@example.invalid","V2_CONSULTATION_PRIVACY_URL":"https://example.invalid/privacy","MAIL_FROM":"sender@example.invalid","RESEND_API_KEY":"synthetic","DATABASE_URL":"postgresql://unused","PAID_ACCESS_SECRET":"x"*32}


class MailTests(unittest.TestCase):
    def setUp(self):
        app=Flask(__name__)
        app.register_blueprint(mail.bp)
        self.client=app.test_client()
        self.env=patch.dict(os.environ,ENV,clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def post(self,data=DATA,origin=URL):
        return self.client.post(PATH,base_url=URL,json=data,headers={"Origin":origin})

    def test_delivery(self):
        with patch.object(mail.paid,"rate_allowed",return_value=True), patch.object(mail.paid,"send_email") as send:
            r=self.post()
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.json["sent"])
            send.assert_called_once_with("author@example.invalid","Заявка на бесплатную онлайн-консультацию","Имя: Тест\nФамилия: Примеров\nТелефон: +10000000000\nПредпочтительный мессенджер: Telegram\n\nПричина обращения:\nУчебный пример обращения")

    def test_closed_invalid_and_failure(self):
        with patch.object(mail.paid,"send_email") as send, patch.object(mail.paid,"rate_allowed",return_value=True):
            for bad in ({**DATA,"phone":"123"},{"phone":"+10000000000","messenger":"telegram","consent":False},{**DATA,"slot":1},{**DATA,"messenger":"unknown"},{**DATA,"messenger":"viber"},{**DATA,"messenger":"other"},{**DATA,"reason":"   "},{**DATA,"reason":"а"*1001},{**DATA,"reason":123},{**DATA,"first_name":" "},{**DATA,"last_name":""},{**DATA,"last_name":"а"*81},{**DATA,"first_name":"Имя\nФамилия"}):
                self.assertEqual(self.post(bad).status_code,400)
            self.assertEqual(self.post(origin="https://else.invalid").status_code,403)
            with patch.dict(os.environ,{"V2_CONSULTATION_EMAIL":""}):
                self.assertEqual(self.post().status_code,503)
                self.assertFalse(self.client.get(PATH,base_url=URL).json["available"])
            send.assert_not_called()
            send.side_effect=RuntimeError("synthetic delivery error")
            self.assertEqual(self.post().status_code,503)
        with patch.object(mail.paid,"rate_allowed",return_value=False),patch.object(mail.paid,"send_email") as send:
            self.assertEqual(self.post().status_code,429)
            send.assert_not_called()

    def test_paid_access(self):
        with patch.object(mail.paid,"enabled",return_value=True),patch.object(mail.paid,"session_email",return_value=None),patch.object(mail.paid,"send_email") as send:
            self.assertEqual(self.post().status_code,401)
            send.assert_not_called()


if __name__=="__main__":
    unittest.main()
