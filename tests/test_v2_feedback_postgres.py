"""Concurrent transitions against ephemeral PostgreSQL; never use production."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from cryptography.fernet import Fernet
from v2_feedback_store import Base, Store, Conflict, Limit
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

    def test_review_quota_initial_grants(self):
        for price, included in ((99000, 20), (199000, 50), (299000, 100)):
            owner = self.db.owner(f"plan{price}@example.invalid")
            ref = f"verified-order-{price}"
            a, b = self.parallel(
                lambda: self.db.grant_initial_review_quota(owner, ref, price),
                lambda: self.db.grant_initial_review_quota(owner, ref, price))
            self.assertEqual(a, b)
            self.assertEqual(a, {"included": included, "remaining": included,
                                 "used": 0, "initialized": True})
            with self.assertRaises(Conflict):
                self.db.grant_initial_review_quota(owner, ref + "-other", price)
            with self.assertRaises(Conflict):
                self.db.grant_initial_review_quota(self.db.owner("other@example.invalid"), ref, price)
        with self.assertRaises(ValueError):
            self.db.grant_initial_review_quota(self.db.owner("invalid@example.invalid"), "old-order", 39900)

    def test_review_quota_atomic_debits(self):
        owner = self.db.owner("quota@example.invalid")
        def submit(key, answer="synthetic", consent=True):
            return self.db.create(owner, key, "follow:0-0", answer, 1000, 86400,
                                  "test", consent, enforce_review_quota=True)
        with self.assertRaises(Limit):
            submit("not-yet-purchased")
        self.db.grant_initial_review_quota(owner, "verified-990", 99000)
        with self.assertRaises(ValueError):
            submit("missing-consent", consent=False)
        self.assertEqual(self.db.review_quota(owner)["remaining"], 20)
        a, b = self.parallel(lambda: submit("same-review"), lambda: submit("same-review"))
        self.assertEqual(a[0]["id"], b[0]["id"])
        self.assertEqual(sum((a[1], b[1])), 1)
        self.assertEqual(self.db.review_quota(owner)["remaining"], 19)
        with self.assertRaises(Conflict):
            submit("same-review", "different content")
        for i in range(18):
            submit(f"review-{i}")
        self.assertEqual(self.db.review_quota(owner)["remaining"], 1)
        def last(key):
            try:
                return submit(key)
            except Limit:
                return "limit"
        a, b = self.parallel(lambda: last("last-a"), lambda: last("last-b"))
        self.assertEqual(sum(x == "limit" for x in (a, b)), 1)
        self.assertEqual(self.db.review_quota(owner)["remaining"], 0)
        self.assertFalse(submit("same-review")[1])
        self.assertEqual(self.db.review_quota(owner)["used"], 20)
        self.db.purge(100000)
        with self.assertRaises(Conflict):
            self.db.create(owner, "same-review", "follow:0-0", "synthetic",
                           100001, 86400, "test", True, enforce_review_quota=True)

    def test_review_topups_only_after_exhaustion_and_idempotent(self):
        owner = self.db.owner("topup@example.invalid")
        other = self.db.owner("another@example.invalid")
        with self.assertRaises(Conflict):
            self.db.grant_review_topup(owner, "no-course", 49000)
        self.db.grant_initial_review_quota(owner, "course-order", 99000)
        with self.assertRaises(Conflict):
            self.db.grant_review_topup(owner, "too-early", 49000)
        for retired_price in (99000, 90000, 130000):
            with self.assertRaises(ValueError):
                self.db.grant_review_topup(owner, "bad-price", retired_price)
        n = 0
        def exhaust():
            nonlocal n
            for _ in range(self.db.review_quota(owner)["remaining"]):
                n += 1
                self.db.create(owner, f"topup-test-{n}", "follow:0-0", "synthetic",
                               1000, 86400, "test", True, enforce_review_quota=True)
        for price, credits in ((49000, 10), (89000, 20), (129000, 30), (49000, 10)):
            exhaust()
            ref = f"verified-topup-{n}"
            with self.assertRaises(Conflict):
                self.db.grant_review_topup(owner, "course-order", price)
            a, b = self.parallel(lambda: self.db.grant_review_topup(owner, ref, price),
                                 lambda: self.db.grant_review_topup(owner, ref, price))
            self.assertEqual(a, b)
            self.assertEqual(a["remaining"], credits)
            self.assertEqual(a["used"], n)
            self.assertEqual(a["included"], n + credits)
            self.assertEqual(self.db.grant_initial_review_quota(owner, "course-order", 99000), a)
            with self.assertRaises(Conflict):
                self.db.grant_review_topup(owner, ref + "-second", price)
            with self.assertRaises(Conflict):
                self.db.grant_review_topup(other, ref, price)
            exhaust()
            self.assertEqual(self.db.grant_review_topup(owner, ref, price)["remaining"], 0)

    def test_reserved_topups_single_order_per_exhausted_cycle(self):
        owner = self.db.owner("reservation@example.invalid")
        other = self.db.owner("other-reservation@example.invalid")
        reserve = lambda price: self.db.reserve_review_topup(owner, price)
        with self.assertRaises(Conflict):
            reserve(49000)
        self.db.grant_initial_review_quota(owner, "reserved-course", 99000)
        with self.assertRaises(Conflict):
            reserve(49000)
        with self.assertRaises(ValueError):
            reserve(90000)
        count = 0

        def exhaust():
            nonlocal count
            for _ in range(self.db.review_quota(owner)["remaining"]):
                count += 1
                self.db.create(owner, f"reservation-review-{count}", "follow:0-0",
                               "synthetic", 1000, 86400, "test", True,
                               enforce_review_quota=True)

        exhaust()
        a, b = self.parallel(lambda: reserve(49000), lambda: reserve(89000))
        self.assertEqual(sum(x == "conflict" for x in (a, b)), 1)
        ref, price = (b, 89000) if a == "conflict" else (a, 49000)
        a, b = self.parallel(lambda: reserve(price), lambda: reserve(price))
        self.assertEqual((a, b), (ref, ref))
        self.assertEqual(self.db.review_quota(owner)["remaining"], 0)
        with self.assertRaises(Conflict):
            self.db.grant_review_topup(owner, "unreserved", price)
        with self.assertRaises(Conflict):
            self.db.grant_review_topup(other, ref, price, require_reservation=True)
        with self.assertRaises(Conflict):
            self.db.grant_review_topup(owner, ref, 129000, require_reservation=True)
        grant = lambda: self.db.grant_review_topup(owner, ref, price, require_reservation=True)
        a, b = self.parallel(grant, grant)
        self.assertEqual(a, b)
        self.assertEqual(a["remaining"], {49000: 10, 89000: 20}[price])
        with self.assertRaises(Conflict):
            reserve(price)
        exhaust()
        next_ref = reserve(129000)
        self.assertNotEqual(next_ref, ref)
        self.assertEqual(grant()["remaining"], 0)
        self.assertEqual(self.db.grant_review_topup(
            owner, next_ref, 129000, require_reservation=True)["remaining"], 30)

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
