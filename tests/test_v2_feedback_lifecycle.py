import unittest
from v2_feedback_lifecycle import (submit, approve, cancel, status,
    participant_view, Status, MIN_DELAY, TARGET_DELAY, SIGNATURE)

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.r = submit(100, True)

    def test_consent(self):
        for value in (False, None, 1, "yes"):
            with self.assertRaises(ValueError):
                submit(100, value)

    def test_only_verified_author(self):
        with self.assertRaises(PermissionError):
            approve(self.r, 101, "Тест", author_verified=False)
        with self.assertRaises(ValueError):
            approve(self.r, 101, " ", author_verified=True)

    def test_early_approval_stays_hidden(self):
        r = approve(self.r, 101, "Учебный разбор", author_verified=True,
                    consultation_invited=True)
        self.assertEqual(participant_view(r, 100 + MIN_DELAY - 1),
                         {"status": "approved_waiting"})
        view = participant_view(r, 100 + MIN_DELAY)
        self.assertEqual(view["signature"], SIGNATURE)
        self.assertEqual(view["text"], "Учебный разбор")
        self.assertTrue(view["consultation_invited"])

    def test_overdue_never_fakes_author(self):
        self.assertEqual(status(self.r, 100 + TARGET_DELAY - 1), Status.PENDING)
        view = participant_view(self.r, 100 + TARGET_DELAY)
        self.assertEqual(view["status"], "delayed")
        self.assertNotIn("signature", view)
        self.assertNotIn("text", view)
        r = approve(self.r, 100 + TARGET_DELAY + 10, "Ответ", author_verified=True)
        self.assertEqual(status(r, 100 + TARGET_DELAY + 9), Status.APPROVED_WAITING)
        self.assertEqual(status(r, 100 + TARGET_DELAY + 10), Status.AVAILABLE)

    def test_cancel_hides_reply_and_invitation(self):
        r = approve(self.r, 101, "Тест", author_verified=True, consultation_invited=True)
        r = cancel(r)
        self.assertIsNone(r.approved_text)
        self.assertEqual(participant_view(r, 100 + TARGET_DELAY), {"status": "cancelled"})
        with self.assertRaises(ValueError):
            approve(r, 102, "Ответ", author_verified=True)

    def test_no_overwrite_or_backdated_approval(self):
        with self.assertRaises(ValueError):
            approve(self.r, 99, "Ответ", author_verified=True)
        r = approve(self.r, 101, "Ответ", author_verified=True)
        with self.assertRaises(ValueError):
            approve(r, 102, "Другой ответ", author_verified=True)

if __name__ == "__main__":
    unittest.main()
