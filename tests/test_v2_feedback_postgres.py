"""Concurrent transitions against ephemeral PostgreSQL; never use production."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from cryptography.fernet import Fernet
from v2_feedback_store import Base, Store, Conflict
from v2_consultation import Consultations

URL = os.getenv("V2_FEEDBACK_TEST_DB","")


@unittest.skipUnless(URL, "Dedicated PostgreSQL test DB not supplied")
class PostgresTests(unittest.TestCase):
    def setUp(self):
        u=make_url(URL)
        if u.host not in ("localhost","127.0.0.1") or u.database!="granitsy_feedback_test":
            raise RuntimeError("Only isolated local test database allowed")
        self.engine=create_engine(URL, hide_parameters=True)
        self.addCleanup(self.engine.dispose)
        Base.metadata.drop_all(self.engine)
        self.db=Store(self.engine,Fernet.generate_key(),b"p"*32)

    def parallel(self, f, g):
        barrier=Barrier(2)
        def run(fn):
            barrier.wait(timeout=10)
            try: return fn()
            except Conflict: return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.submit(run,f),pool.submit(run,g)
            return a.result(timeout=20),b.result(timeout=20)

    def test_idempotency_and_competing_approval(self):
        owner=self.db.owner("test@example.invalid")
        create=lambda:self.db.create(owner,"same-request-identifier","follow:0-0","synthetic",1000,86400,"test",True)
        a,b=self.parallel(create,create)
        self.assertEqual(a[0]["id"],b[0]["id"])
        self.assertEqual(sum([a[1],b[1]]),1)
        id=a[0]["id"]
        approve=lambda:self.db.approve(id,1001,"verified",False,author_verified=True)
        a,b=self.parallel(approve,approve)
        self.assertEqual(sum(x=="conflict" for x in (a,b)),1)
        self.assertEqual(self.db.participant(owner,id,12000)["text"],"verified")

    def test_cancel_race_and_rate(self):
        owner=self.db.owner("test@example.invalid")
        item,_=self.db.create(owner,"another-request-identifier","follow:0-1","synthetic",1000,86400,"test",True)
        id=item["id"]
        self.parallel(lambda:self.db.approve(id,1001,"verified",False,author_verified=True),
                      lambda:self.db.cancel(owner,id,1001))
        self.assertEqual(self.db.participant(owner,id,12000)["status"],"cancelled")
        self.assertIsNone(self.db.author_detail(id,12000))
        a,b=self.parallel(lambda:self.db.allow("rate","identity",1000,1,600),
                          lambda:self.db.allow("rate","identity",1000,1,600))
        self.assertEqual(sum([a,b]),1)

    def test_consultation_overlapping_confirmations(self):
        consult=Consultations(self.db)
        owners=[self.db.owner("a@example.invalid"),self.db.owner("b@example.invalid")]
        ids=[]
        for i,owner in enumerate(owners):
            r,_=consult.create(owner,"synthetic-consultation-"+str(i),"UTC",[20000],1000,86400,"test",40)
            ids.append(r["id"])
            consult.change(r["id"],1001,"propose",slot=20000+i*60)
            consult.change(r["id"],1002,"accept",owner=owner,slot=20000+i*60)
        a,b=self.parallel(lambda:consult.change(ids[0],1003,"confirm",slot=20000),
                          lambda:consult.change(ids[1],1003,"confirm",slot=20060))
        self.assertEqual(sum(x=="conflict" for x in (a,b)),1)
        self.assertEqual(sum(consult.get(x,1004)["status"]=="confirmed" for x in ids),1)


if __name__=="__main__":
    unittest.main()
