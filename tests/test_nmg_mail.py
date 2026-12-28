import contextlib
import io
import smtplib
import unittest
from email.message import EmailMessage

import nmg_mail

ENV = {"MAILJET_API_KEY": "k", "MAILJET_SECRET_KEY": "s", "MAILJET_FROM": "nmg@example.invalid"}


class FakeSMTP:
    """Records sends; fail = 'login' (before acceptance) or 'quit' (after it)."""
    fail, sent = None, []

    def __init__(self, host, port, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.fail == "quit" and exc[0] is None:
            raise smtplib.SMTPServerDisconnected("closed")

    def starttls(self):
        pass

    def login(self, user, password):
        if self.fail == "login":
            raise smtplib.SMTPAuthenticationError(535, b"no nmg@example.invalid")

    def send_message(self, msg, from_addr, to_addrs):
        self.sent.append((self.host, msg["From"], from_addr, to_addrs))
        return {}


class SendReport(unittest.TestCase):
    def send(self, fail=None, env=ENV):
        self.smtp = type("Smtp", (FakeSMTP,), {"fail": fail, "sent": []})
        self.msg = EmailMessage()
        self.msg["From"] = "NMG Report <esa@example.invalid>"
        self.msg["To"] = "a@example.invalid"
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out):
            return nmg_mail.send_report(self.msg, ["a@example.invalid"], self.smtp, env)

    def test_goes_from_the_nmg_address_and_keeps_the_name(self):
        self.assertEqual(self.send(), {})
        self.assertEqual(self.smtp.sent, [(nmg_mail.HOST, "NMG Report <nmg@example.invalid>",
                                           "nmg@example.invalid", ["a@example.invalid"])])
        self.assertIn("esa@example.invalid", self.msg["From"])   # untouched, for the fallback

    def test_off_without_all_three_secrets(self):
        self.assertIsNone(self.send(env={**ENV, "MAILJET_FROM": ""}))
        self.assertEqual(self.smtp.sent, [])

    def test_failure_before_acceptance_asks_for_the_fallback(self):
        self.assertIsNone(self.send(fail="login"))
        self.assertNotIn("@", self.out.getvalue())

    def test_failure_after_acceptance_is_not_sent_twice(self):
        self.assertEqual(self.send(fail="quit"), {})
        self.assertEqual(len(self.smtp.sent), 1)


if __name__ == "__main__":
    unittest.main()
