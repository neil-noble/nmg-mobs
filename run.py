"""Command line for the workflow.

  build   fetch from PeopleTray, write out/index.html (dashboard) and the email parts
  due     is today's email still owed? (writes due=yes|no to $GITHUB_OUTPUT)
  send    email the report built by `build`
  alert   email a failure notice

The repo is public: nothing here prints a name. Logs carry counts only.
"""
import argparse
import json
import os
import smtplib
import sys
import urllib.request
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

import config as C
import dashboard
import lock
import nmg_mail
import peopletray
import powerbi_feed
import render
from model import assess, assess_all, build_people


def now_awst():
    return datetime.now(C.AWST)


def cmd_build(args):
    now = now_awst()
    today = now.date()
    end = today + timedelta(days=C.LOOKAHEAD_DAYS - 1)
    horizon = today + timedelta(days=C.HORIZON_DAYS - 1)
    people = build_people(peopletray.fetch_compliance())
    # One pull out to the horizon serves both: the email reads its 14 days, the dashboard all of it.
    # From the start of PeopleTray's history: past trips show who has been on site.
    history_start = date.fromisoformat(C.HISTORY_START)
    flights = peopletray.fetch_flight_bookings(history_start, horizon)
    rooms = peopletray.fetch_room_bookings(history_start, horizon)
    report = assess(people, flights, rooms, today)
    workforce = assess_all(people, flights, rooms, today)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # The contractor dashboard is locked with the team password too (Neil, 2026-12-18): it lists
    # names with medical / D&A / police status, so the public site repo holds only ciphertext.
    _write_locked(dashboard.page(workforce, now), workforce, out, C.TITLE,
                  "Mobilisation compliance for contracting partners. Enter the team password to open it.",
                  "mobs-pw")
    _write_power_bi_feed(workforce, now, "POWERBI_FEED")
    nmg = _build_nmg_page(people, flights, rooms, today, now, out)
    _write_power_bi_feed(nmg, now, "POWERBI_NMG_FEED")
    (out / "email.html").write_text(render.email_html(report), encoding="utf-8")
    (out / "email.txt").write_text(render.email_text(report), encoding="utf-8")
    (out / "subject.txt").write_text(render.email_subject(report, today), encoding="utf-8")
    if args.correct_ids:
        # A corrected re-send: a note naming the people wrongly listed goes above the report.
        # Only employee IDs come in (public repo); names are looked up here and never printed.
        ids = [i.strip() for i in args.correct_ids.split(",") if i.strip()]
        missing = [i for i in ids if i not in people]
        if missing:
            sys.exit(f"correction: {len(missing)} employee id(s) not in PeopleTray")
        prefix, note_html, note_text = render.correction([people[i].name for i in ids], args.correct_item,
                                                         date.fromisoformat(args.correct_sent))
        for name, note in (("email.html", note_html), ("email.txt", note_text + "\n\n")):
            (out / name).write_text(note + (out / name).read_text(encoding="utf-8"), encoding="utf-8")
        (out / "subject.txt").write_text(prefix + (out / "subject.txt").read_text(encoding="utf-8"),
                                         encoding="utf-8")
        print(f"correction note added for {len(ids)} person(s)")
    print(f"{len(people)} profiles; window {today} to {end}; booked {report.booked_count}: "
          f"cleared {len(report.cleared)}, not cleared {len(report.not_cleared)}, "
          f"no work role {len(report.no_role)}, unmatched {len(report.unmatched)}, "
          f"excluded by employer {len(report.excluded)}")
    booked = sum(1 for w in workforce.workers if w.next)
    print(f"dashboard: {len(workforce.workers)} workers (booked to {horizon} {booked}, no booking "
          f"{len(workforce.workers) - booked}), unmatched {len(workforce.unmatched)}, "
          f"excluded by employer {workforce.excluded}")
    print(f"NMG employees page: {len(nmg.workers)} employees (booked "
          f"{sum(1 for w in nmg.workers if w.next)}, not cleared {sum(w.status == 'n' for w in nmg.workers)}, "
          f"no work role {sum(w.status == 'r' for w in nmg.workers)}), unmatched {len(nmg.unmatched)}")
    uninducted = workforce.uninducted_on_site()
    print(f"no site induction: on site now {sum(w.on_site for w in uninducted)}, "
          f"been to site {sum(not w.on_site for w in uninducted)}")
    print("missing by item: " + ", ".join(f"{k} {v}" for k, v in report.gap_counts().items()))


def _write_power_bi_feed(workforce, now, setting):
    """A dashboard's people as tables for its Power BI copy (only when `setting` names a file).

    A fault here is a warning: it never stops the dashboard or the email. Only its type is printed,
    because the message could hold a name."""
    path = os.environ.get(setting, "").strip()
    if not path:
        return
    try:
        powerbi_feed.write_feed(dashboard.data(workforce), f"{workforce.horizon:%d %b %Y}", now, path)
        print("Power BI feed written")
    except Exception as err:
        print(f"::warning::Power BI feed not written ({type(err).__name__})")


def _build_nmg_page(people, flights, rooms, today, now, out):
    """The NMG-employees-only dashboard, locked with the team password (Neil, 2026-12-15).

    Only the encrypted page is written under out/nmg/. Without TEAM_PASSWORD a local run writes a plain
    preview beside it instead (out/ is never committed); in Actions a missing password fails the build."""
    nmg = assess_all(people, flights, rooms, today, only_employers=C.NMG_ONLY_EMPLOYERS)
    inner = dashboard.page(nmg, now, title=C.NMG_TITLE, heading=C.NMG_HEADING, lede=C.NMG_LEDE)
    _write_locked(inner, nmg, out / C.NMG_PAGE_DIR, C.NMG_TITLE,
                  "Mobilisation compliance for New Murchison Gold employees. "
                  "Enter the team password to open it.", "mobs-nmg-pw")
    return nmg


def _write_locked(inner, workforce, folder, title, blurb, store_key):
    """Write folder/index.html encrypted with the shared NMG team password (TEAM_PASSWORD).

    Without the password a local run writes an unlocked preview.html beside it instead (out/ is never
    committed); in Actions a missing password fails the build, so nothing plain is ever published."""
    folder.mkdir(parents=True, exist_ok=True)
    password = os.environ.get("TEAM_PASSWORD", "").strip()
    if password:
        page = lock.locked_page(inner, password, title, blurb, store_key)
        if any(w.person.name in page for w in workforce.workers):
            sys.exit(f"{title}: a name leaked past the encryption")
        (folder / "index.html").write_text(page, encoding="utf-8")
    elif os.environ.get("GITHUB_ACTIONS"):
        sys.exit(f"TEAM_PASSWORD is not set: {title} cannot be locked")
    else:
        (folder / "preview.html").write_text(inner, encoding="utf-8")
        print(f"TEAM_PASSWORD not set: wrote an unlocked local preview of {title} only")


def _output(**values):
    """Step outputs for the workflow (a no-op when run by hand)."""
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as fh:
        fh.writelines(f"{k}={v}\n" for k, v in values.items())


def _marker_exists(name, repo, token):
    url = f"https://api.github.com/repos/{repo}/actions/artifacts?name={name}&per_page=1"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())["total_count"] > 0


def cmd_due(args):
    now = now_awst()
    marker = C.SENT_MARKER.format(date=now.date().isoformat())
    if args.force:
        due, why = True, "forced"
    elif now.hour < C.SEND_AT_HOUR:
        due, why = False, f"before {C.SEND_AT_HOUR:02d}:00 AWST"
    elif _marker_exists(marker, os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]):
        due, why = False, "already sent today"
    else:
        due, why = True, "not yet sent today"
    print(f"email due: {'yes' if due else 'no'} ({why})")
    _output(due="yes" if due else "no", marker=marker)


def _recipients():
    to = [a.strip() for a in os.environ.get("MOBS_REPORT_TO", "").split(",") if a.strip()]
    if not to:
        sys.exit("MOBS_REPORT_TO is not set")
    return to


def _send(subject, text, html, to, nmg=False):
    """nmg: the daily report goes from the NMG address through Mailjet if it can (nmg_mail.py)."""
    user, password = os.environ.get("BREVO_USERNAME", ""), os.environ.get("BREVO_PASSWORD", "")
    if not user or not password:
        sys.exit("BREVO_USERNAME / BREVO_PASSWORD are not set")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((C.FROM_NAME, C.FROM_ADDRESS))
    msg["To"] = ", ".join(to)
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    if nmg and nmg_mail.send_report(msg, to) is not None:
        return
    with smtplib.SMTP(C.SMTP_HOST, C.SMTP_PORT, timeout=60) as server:
        server.starttls()
        server.login(user, password)
        server.send_message(msg, from_addr=C.FROM_ADDRESS, to_addrs=to)


def cmd_send(args):
    out = Path(args.out)
    to = _recipients()
    _send((out / "subject.txt").read_text(encoding="utf-8"),
          (out / "email.txt").read_text(encoding="utf-8"),
          (out / "email.html").read_text(encoding="utf-8"), to, nmg=True)
    print(f"report emailed to {len(to)} recipient(s)")


def cmd_alert(args):
    """At most one failure alert a day: a PeopleTray outage would otherwise alert every hour."""
    marker = C.ALERT_MARKER.format(date=now_awst().date().isoformat())
    if _marker_exists(marker, os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]):
        print("failure alert already sent today")
        _output(alerted="no", marker=marker)
        return
    run_url = os.environ.get("RUN_URL", "")
    _send("Mobilisation compliance check FAILED",
          f"The mobilisation compliance build failed, so the dashboard and/or today's email may be stale.\n\n"
          f"Run log: {run_url}\n", None, _recipients())
    print("failure alert sent")
    _output(alerted="yes", marker=marker)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--out", default="out")
    p.add_argument("--correct-ids", default="", help="employee IDs wrongly listed in an earlier email")
    p.add_argument("--correct-item", default="")
    p.add_argument("--correct-sent", default="", help="date the wrong email went out, YYYY-MM-DD")
    p.set_defaults(fn=cmd_build)
    p = sub.add_parser("due")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_due)
    p = sub.add_parser("send")
    p.add_argument("--out", default="out")
    p.set_defaults(fn=cmd_send)
    sub.add_parser("alert").set_defaults(fn=cmd_alert)
    args = parser.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
