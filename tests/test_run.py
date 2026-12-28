from datetime import datetime

import pytest

import config as C
import run


@pytest.fixture
def gh(monkeypatch, tmp_path):
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GH_TOKEN", "t")
    return out


def _due(monkeypatch, gh, hour, sent, force=False):
    monkeypatch.setattr(run, "now_awst", lambda: datetime(2026, 10, 24, hour, 5, tzinfo=C.AWST))
    monkeypatch.setattr(run, "_marker_exists", lambda name, repo, token: sent)
    run.main(["due"] + (["--force"] if force else []))
    return dict(line.split("=", 1) for line in gh.read_text().splitlines())


def test_not_due_before_five(monkeypatch, gh):
    assert _due(monkeypatch, gh, 4, sent=False)["due"] == "no"


def test_due_at_five(monkeypatch, gh):
    assert _due(monkeypatch, gh, 5, sent=False)["due"] == "yes"


def test_due_after_five_until_sent(monkeypatch, gh):
    out = _due(monkeypatch, gh, 9, sent=False)
    assert out == {"due": "yes", "marker": "mobs-sent-2026-10-24"}


def test_not_due_once_sent(monkeypatch, gh):
    assert _due(monkeypatch, gh, 9, sent=True)["due"] == "no"


def test_force_sends_regardless(monkeypatch, gh):
    assert _due(monkeypatch, gh, 3, sent=True, force=True)["due"] == "yes"


# ── which route the report takes ──────────────────────────────────────────────
@pytest.fixture
def sent(monkeypatch):
    calls = []
    for name in ("MAILJET_API_KEY", "MAILJET_SECRET_KEY", "MAILJET_FROM"):
        monkeypatch.setenv(name, "nmg@example.invalid")
    monkeypatch.setenv("BREVO_USERNAME", "u")
    monkeypatch.setenv("BREVO_PASSWORD", "p")
    monkeypatch.setattr(run, "_deliver", lambda host, port, user, pw, sender, *rest: calls.append((host, sender)))
    return calls


def test_report_goes_from_the_nmg_address_through_mailjet(sent):
    assert run._send_report("s", "t", None, ["a@example.invalid"]) == "Mailjet"
    assert sent == [(C.MAILJET_HOST, "nmg@example.invalid")]


def test_report_uses_brevo_without_mailjet_secrets(sent, monkeypatch):
    monkeypatch.setenv("MAILJET_FROM", "")
    assert run._send_report("s", "t", None, ["a@example.invalid"]) == "Brevo"
    assert sent == [(C.SMTP_HOST, C.FROM_ADDRESS)]


def test_report_falls_back_to_brevo_and_logs_no_address(sent, monkeypatch, capsys):
    def deliver(host, port, user, pw, sender, *rest):
        if host == C.MAILJET_HOST:
            raise run.smtplib.SMTPSenderRefused(550, b"no", sender)
        sent.append((host, sender))
    monkeypatch.setattr(run, "_deliver", deliver)
    assert run._send_report("s", "t", None, ["a@example.invalid"]) == "Brevo"
    assert sent == [(C.SMTP_HOST, C.FROM_ADDRESS)]
    assert "@" not in capsys.readouterr().out


def test_alert_route_stays_on_brevo(sent):
    run._send("s", "t", None, ["a@example.invalid"])
    assert sent == [(C.SMTP_HOST, C.FROM_ADDRESS)]
