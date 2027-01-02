"""The contractor dashboard's people as flat tables, for a Power BI report that mirrors the page.

Nothing is decided here: every status comes from dashboard.data(). Power BI only counts and filters,
as the page's own script does. The file holds names, so it is never committed or uploaded as an artifact."""
import json
import os
from datetime import date, datetime
from pathlib import Path

VERSION = 1
STATUS = {"c": "Cleared", "n": "Not cleared", "r": "No work role", "u": "Not matched"}
STATE = {"ok": "✓", "missing": "Missing", "expired": "Expired", "nodoc": "No document", "norole": "Not on role"}
GAPS = ("missing", "expired", "nodoc", "norole")
GROUPS = ("Booked in the next 14 days", "Booked later", "No booking")
ITEM_COLUMNS = ("Medical", "DAScreen", "Police", "Licence", "Induction")
SCHEMA = {
    "People": {"PersonKey": "int", "Name": "text", "Employer": "text", "Status": "text", "StatusOrder": "int",
               "Bookings": "text", "BookingsOrder": "int", "DayOrder": "int", "NextBooking": "text",
               "Booking": "text", **{c: "text" for c in ITEM_COLUMNS}, "ListOrder": "int", "OnSite": "text",
               "LastOnSite": "text", "SiteInduction": "text", "SiteOrder": "int"},
    "Gaps": {"PersonKey": "int", "Item": "text", "ItemOrder": "int", "Gap": "text", "GapOrder": "int"},
    "Days": {"DayOrder": "int", "Day": "text"},
    "Texts": {"Panel": "text", "Value": "text"},
}


def _day(iso, year=None):
    if not iso:
        return "No booking"
    d = date.fromisoformat(iso)
    return f"{d:%a} {d.day} {d:%b}" + (f" {d.year}" if year and d.year != year else "")


def _alpha(text):
    """Alphabetical as a browser sorts it: a hyphen comes before a comma."""
    return text.casefold().replace("-", "!")


def build_feed(d, horizon, generated: datetime):
    people, days = d["people"], d["days"]
    year = int(days[0][:4])
    by_day = lambda i: (not people[i]["d"], people[i]["d"] or "", _alpha(people[i]["n"]))
    # the not-cleared list reads by employer first; every other list by next booking
    order = sorted(range(len(people)), key=lambda i: ((_alpha(people[i]["e"]),) if people[i]["s"] == "n" else ("",))
                   + by_day(i))
    place = {i: n for n, i in enumerate(order)}
    site = [i for i, p in enumerate(people) if p["ls"] and p["ind"] and p["ind"] != "ok"]
    site.sort(key=lambda i: (not people[i]["os"], -date.fromisoformat(people[i]["ls"]).toordinal(),
                             _alpha(people[i]["n"])))
    rank = {i: n + 1 for n, i in enumerate(site)}
    rows, gaps = [], []
    for i, p in enumerate(people):
        group = 2 if not p["d"] else 0 if p["w"] else 1
        states = [STATE[s] for s in p["st"]] if p["st"] else [""] * len(ITEM_COLUMNS)
        rows.append({
            "PersonKey": i, "Name": p["n"], "Employer": p["e"], "Status": STATUS[p["s"]],
            "StatusOrder": list(STATUS).index(p["s"]), "Bookings": GROUPS[group], "BookingsOrder": group,
            "DayOrder": days.index(p["d"]) if p["w"] else -1, "NextBooking": _day(p["d"]),
            "Booking": (p["b"] + (f" +{p['m']} more" if p["m"] else "")) if p["d"] else "–",
            **dict(zip(ITEM_COLUMNS, states)), "ListOrder": place[i],
            "OnSite": ("On site now" if p["os"] else "Been to site") if i in rank else "",
            "LastOnSite": _day(p["ls"], year) if i in rank else "",
            "SiteInduction": STATE[p["ind"]] if i in rank else "", "SiteOrder": rank.get(i, 0)})
        if p["s"] == "n":
            gaps += [{"PersonKey": i, "Item": d["items"][k], "ItemOrder": k, "Gap": STATE[s], "GapOrder": GAPS.index(s)}
                     for k, s in enumerate(p["st"]) if s != "ok"]
    labels = [f"{date.fromisoformat(x):%a} {date.fromisoformat(x).day}" for x in days]
    labels[0] = f"Today {date.fromisoformat(days[0]).day}"
    return {"People": rows, "Gaps": gaps, # -1 = no booking in these days: its own row, so Power BI never adds a "(Blank)" day
            "Days": [{"DayOrder": -1, "Day": "Not in these days"}] + [{"DayOrder": n, "Day": x} for n, x in enumerate(labels)],
            "Texts": [{"Panel": "Updated", "Value": f"{generated:%a} {generated.day} {generated:%b %Y} · {generated:%H:%M} AWST"},
                      {"Panel": "Horizon", "Value": horizon}]}


def write_feed(d, horizon, generated, path):
    """Write the feed whole or not at all."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps({"version": VERSION, "tables": build_feed(d, horizon, generated)}, ensure_ascii=False),
                    encoding="utf-8")
    os.replace(part, path)
