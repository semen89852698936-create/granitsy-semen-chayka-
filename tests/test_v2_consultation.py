"""Synthetic tests for free consultation scheduling and access."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask
from sqlalchemy import create_engine
from cryptography.fernet import Fernet
from werkzeug.security import generate_password_hash
from v2_feedback_store import Store, Conflict
from v2_consultation import Consultations
import v2_feedback_routes as api

URL="https://localhost"
BASE="/api/v2/feedback"
ORIGIN={"Origin":URL,"Sec-Fetch-Site":"same-origin"}


class ConsultationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        engine=create_engine("sqlite:///"+str(Path(tmp.name)/"test.db"),hide_parameters=True)
        self.addCleanup(engine.dispose)
        self.db=Store(engine,Fernet.generate_key(),b"k"*32)
        self.now=100000
        cfg=("test",b"",b"",generate_password_hash("synthetic"),"review-v1",86400*30)
        for key,value in (("settings",cfg),("store",self.db),("consultation_settings",(86400*30,30,"consult-v1","https://example.invalid/privacy"))):
            p=patch.object(api,key,return_value=value);p.start();self.addCleanup(p.stop)
        p=patch.object(api,"now",side_effect=lambda:self.now);p.start();self.addCleanup(p.stop)
        p=patch.object(api.paid,"session_email",side_effect=lambda token:{"A":"a@example.invalid","B":"b@example.invalid"}.get(token));p.start();self.addCleanup(p.stop)
        app=Flask(__name__);app.register_blueprint(api.bp);app.register_blueprint(api.ui)
        self.client=app.test_client();self.other=app.test_client();self.author=app.test_client()
        self.client.set_cookie(api.paid.COOKIE_NAME,"A",domain="localhost")
        self.other.set_cookie(api.paid.COOKIE_NAME,"B",domain="localhost")
        self.data={"request_id":"synthetic-consult-001","timezone":"UTC","slots":[self.now+7200],"consent":True,"policy_version":"consult-v1"}

    def call(self,method,path,data=None,client=None):
        return (client or self.client).open(BASE+path,method=method,json=data,headers=ORIGIN,base_url=URL)

    def create(self):
        r=self.call("POST","/consultations",self.data)
        self.assertEqual(r.status_code,201,r.json)
        return r.json["id"]

    def login(self):
        self.assertEqual(self.call("POST","/author/login",{"password":"synthetic"},self.author).status_code,200)

    def change(self,id,action,slot):
        return self.call("POST","/author/consultations/"+id,{"action":action,"slot":slot,"confirm":True},self.author)

    def test_schedule(self):
        self.assertEqual(self.call("GET","/consultations/status").json["duration_minutes"],30)
        self.assertEqual(self.call("POST","/consultations",{**self.data,"consent":False}).status_code,400)
        self.assertEqual(self.call("POST","/consultations",{**self.data,"portrait":"not permitted"}).status_code,400)
        id=self.create()
        self.assertEqual(self.call("POST","/consultations",self.data).json["id"],id)
        self.assertEqual(self.call("GET","/consultations/"+id,client=self.other).status_code,404)
        self.assertEqual(self.call("GET","/author/consultations").status_code,401)
        self.login()
        slot=self.now+7200
        self.assertEqual(self.change(id,"confirm",slot).status_code,409)
        self.assertEqual(self.change(id,"propose",slot).json["status"],"proposed")
        self.assertEqual(self.call("POST","/consultations/"+id+"/respond",{"action":"accept","slot":slot+60}).status_code,409)
        self.assertEqual(self.call("POST","/consultations/"+id+"/respond",{"action":"accept","slot":slot}).json["status"],"accepted")
        self.assertEqual(self.change(id,"confirm",slot).json["status"],"confirmed")
        other=self.call("POST","/consultations",{**self.data,"request_id":"synthetic-consult-002"},self.other).json["id"]
        self.change(other,"propose",slot+60)
        self.call("POST","/consultations/"+other+"/respond",{"action":"accept","slot":slot+60},self.other)
        self.assertEqual(self.change(other,"confirm",slot+60).status_code,409)
        self.assertEqual(self.call("DELETE","/consultations/"+id,client=self.other).status_code,404)
        self.assertEqual(self.call("DELETE","/consultations/"+id).json["status"],"cancelled")
        self.assertEqual(self.change(other,"confirm",slot+60).json["status"],"confirmed")

    def test_invitation_release(self):
        data={"request_id":"synthetic-answer-001","source":"follow:0-0","answer":"Вымышленный ответ",
              "consent":True,"policy_version":"review-v1","urgent":False}
        id=self.call("POST","/requests",data).json["id"]
        self.login()
        with patch.object(api,"consultation_mail_ready",return_value=True):
            self.assertEqual(self.call("POST","/author/requests/"+id+"/approve",
                {"text":"Учебный ответ","confirm":True,"consultation_invited":True},self.author).status_code,200)
        self.assertNotIn("consultation_invited",self.call("GET","/requests/"+id).json)
        self.now+=3*3600
        self.assertTrue(self.call("GET","/requests/"+id).json["consultation_invited"])

    def test_disabled(self):
        with patch.object(api,"consultation_settings",return_value=None):
            self.assertEqual(self.call("POST","/consultations",self.data).status_code,404)
            r=self.client.get("/v2/consultation",base_url=URL)
            self.assertEqual(r.status_code,302)
            self.assertTrue(r.location.endswith("/v2#consultation"))
        for path in ("/v2/author/consultations",):
            r=self.client.get(path,base_url=URL)
            self.assertEqual(r.status_code,200)
            self.assertIn("no-store",r.headers["Cache-Control"]);r.close()


if __name__=="__main__":
    unittest.main()
