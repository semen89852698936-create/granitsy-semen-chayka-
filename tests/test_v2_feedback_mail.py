import unittest
from unittest.mock import Mock, patch
from sqlalchemy import create_engine
from cryptography.fernet import Fernet
from v2_feedback_store import Store
from v2_feedback_lifecycle import MIN_DELAY, TARGET_DELAY


class ReviewMailTests(unittest.TestCase):
    def setUp(self):
        self.db = Store(create_engine("sqlite://"), Fernet.generate_key(), b"x"*32)
        self.email = "synthetic@example.invalid"
        self.owner = self.db.owner(self.email)
        self.sender = Mock()

    def create(self, key="synthetic-key", delay=0):
        with patch("v2_feedback_store.secrets.randbelow", return_value=delay):
            return self.db.create(self.owner, key, "follow:0-0", "synthetic", 100, 86400, "test", True, email=self.email)[0]["id"]

    def test_delivery_waits_for_due_and_approval(self):
        id = self.create(delay=123)
        due = 100 + MIN_DELAY + 123
        self.db.deliver_due(due, self.sender)
        self.sender.assert_not_called()
        self.db.approve(id, 101, "verified", False, author_verified=True)
        self.db.deliver_due(due-1, self.sender)
        self.sender.assert_not_called()
        self.assertEqual(self.db.deliver_due(due, self.sender)["sent"], 1)
        self.db.deliver_due(due+1, self.sender)
        self.sender.assert_called_once()
        self.assertEqual(self.sender.call_args.args[0], self.email)

    def test_cancel_and_failure_no_automatic_duplicate(self):
        id = self.create("cancel")
        self.db.approve(id, 101, "verified", False, author_verified=True)
        self.db.cancel(self.owner, id, 102)
        self.db.deliver_due(100+TARGET_DELAY, self.sender)
        self.sender.assert_not_called()
        id = self.create("failure", TARGET_DELAY-MIN_DELAY)
        self.db.approve(id, 101, "verified", False, author_verified=True)
        self.sender.side_effect = RuntimeError("synthetic")
        self.assertEqual(self.db.deliver_due(100+TARGET_DELAY, self.sender)["failed"], 1)
        self.db.deliver_due(101+TARGET_DELAY, self.sender)
        self.sender.assert_called_once()
