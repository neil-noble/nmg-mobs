"""Send an NMG report from Neil's NMG address through Mailjet (Neil, 2026-12-29).

The same file is used in every NMG reporting project. It is on when the three MAILJET_* secrets
are set. If they are missing, or Mailjet refuses the message, send_report returns None and the
caller sends through Brevo from the ESA address instead. Failure alerts do not use this route.
"""
import copy
import os
import smtplib
from email.utils import formataddr, parseaddr

HOST, PORT = "in-v3.mailjet.com", 587


def send_report(msg, recipients, smtp_factory=None, env=os.environ):
    """Refused recipients ({} = none) once Mailjet has the message, or None if it was not sent."""
    key, secret, sender = (env.get(n, "") for n in ("MAILJET_API_KEY", "MAILJET_SECRET_KEY", "MAILJET_FROM"))
    if not (key and secret and sender):
        return None
    out = copy.deepcopy(msg)
    del out["From"]
    out["From"] = formataddr((parseaddr(str(msg["From"]))[0], sender))
    refused = None
    try:
        with (smtp_factory or smtplib.SMTP)(HOST, PORT, timeout=60) as server:
            server.starttls()
            server.login(key, secret)
            refused = server.send_message(out, from_addr=sender, to_addrs=list(recipients)) or {}
    except Exception as err:
        # Type only: SMTP errors can quote addresses. If the message was already accepted, only
        # closing the connection failed, and sending again would email everyone twice.
        if refused is None:
            print(f"::warning::Mailjet send failed ({type(err).__name__}); using Brevo instead")
            return None
    print(f"Accepted by Mailjet for {len(recipients) - len(refused)} recipient(s)")
    return refused
