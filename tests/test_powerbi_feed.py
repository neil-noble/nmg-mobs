import json
from datetime import datetime

import powerbi_feed as F
import run


def person(name, employer, status, day=None, in_window=False, states=None, **more):
    return {"n": name, "e": employer, "s": status, "d": day, "b": "Flight: A to B" if day else "", "m": 0,
            "w": in_window, "st": states, "ls": None, "os": False, "ind": None, **more}


DATA = {"items": ["Medical", "D&A Screen", "Police Clearance", "Driver's Licence", "Induction"],
        "days": ["2027-01-02", "2027-01-03"],
        "people": [
            person("ZED, Ann", "Alpha", "n", states=["ok", "missing", "ok", "expired", "norole"], ls="2026-12-20", ind="norole"),
            person("ABLE, Bo", "Beta", "n", "2027-01-02", True, ["nodoc", "ok", "ok", "ok", "ok"], m=2),
            person("CEE, Di", "Alpha", "c", "2027-02-01", False, ["ok"] * 5),
            person("DEE, Ed", "Alpha", "r", ls="2027-01-02", os=True, ind="missing"),
            person("EFF, Flo", "Gamma", "u", "2027-01-03", True)]}


def build():
    return F.build_feed(DATA, "01 Jan 2028", datetime(2027, 1, 2, 19, 38))


def test_every_table_has_exactly_the_schema_columns():
    feed = build()
    assert set(feed) == set(F.SCHEMA)
    for table, rows in feed.items():
        assert all(set(r) == set(F.SCHEMA[table]) for r in rows), table


def test_not_cleared_list_reads_by_employer_then_booking():
    chase = sorted((r for r in build()["People"] if r["Status"] == "Not cleared"), key=lambda r: r["ListOrder"])
    assert [r["Name"] for r in chase] == ["ZED, Ann", "ABLE, Bo"]
    assert chase[1]["Booking"] == "Flight: A to B +2 more" and chase[1]["NextBooking"] == "Sat 2 Jan"


def test_site_list_is_on_site_now_first_and_others_are_left_off():
    rows = {r["Name"]: r for r in build()["People"]}
    assert (rows["DEE, Ed"]["SiteOrder"], rows["ZED, Ann"]["SiteOrder"], rows["CEE, Di"]["SiteOrder"]) == (1, 2, 0)
    assert rows["DEE, Ed"]["OnSite"] == "On site now" and rows["ZED, Ann"]["LastOnSite"] == "Sun 20 Dec 2026"


def test_gaps_only_for_people_not_cleared():
    gaps = build()["Gaps"]
    assert [(g["PersonKey"], g["Item"], g["Gap"]) for g in gaps] == [
        (0, "D&A Screen", "Missing"), (0, "Driver's Licence", "Expired"), (0, "Induction", "Not on role"),
        (1, "Medical", "No document")]


def test_every_day_order_has_a_day_and_groups_follow_the_booking():
    feed = build()
    assert {r["DayOrder"] for r in feed["People"]} <= {d["DayOrder"] for d in feed["Days"]}
    assert [r["Bookings"] for r in feed["People"]] == [F.GROUPS[i] for i in (2, 0, 1, 2, 0)]


def test_write_feed_is_whole(tmp_path):
    F.write_feed(DATA, "x", datetime(2027, 1, 2), tmp_path / "a" / "f.json")
    assert json.loads((tmp_path / "a" / "f.json").read_text(encoding="utf-8"))["version"] == F.VERSION
    assert [p.name for p in (tmp_path / "a").iterdir()] == ["f.json"]


def test_a_feed_fault_only_warns_and_never_prints_a_name(monkeypatch, capsys, tmp_path):
    def boom(workforce):
        raise ValueError("ZED, Ann")
    monkeypatch.setenv("POWERBI_FEED", str(tmp_path / "f.json"))
    monkeypatch.setattr(run.dashboard, "data", boom)
    run._write_power_bi_feed(type("W", (), {"horizon": datetime(2028, 1, 1)})(), datetime(2027, 1, 2), "POWERBI_FEED")
    out = capsys.readouterr().out
    assert "::warning::" in out and "ZED" not in out and not (tmp_path / "f.json").exists()


def test_no_feed_is_written_unless_asked(monkeypatch, capsys):
    monkeypatch.delenv("POWERBI_FEED", raising=False)
    run._write_power_bi_feed(None, None, "POWERBI_FEED")
    assert capsys.readouterr().out == ""


def test_each_dashboard_writes_only_its_own_file(monkeypatch, tmp_path):
    monkeypatch.delenv("POWERBI_FEED", raising=False)
    monkeypatch.setenv("POWERBI_NMG_FEED", str(tmp_path / "nmg.json"))
    monkeypatch.setattr(run.dashboard, "data", lambda workforce: DATA)
    wf = type("W", (), {"horizon": datetime(2028, 1, 1)})()
    run._write_power_bi_feed(wf, datetime(2027, 1, 2), "POWERBI_FEED")
    assert not list(tmp_path.iterdir())
    run._write_power_bi_feed(wf, datetime(2027, 1, 2), "POWERBI_NMG_FEED")
    assert [p.name for p in tmp_path.iterdir()] == ["nmg.json"]
