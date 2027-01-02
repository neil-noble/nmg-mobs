from datetime import date

import config as C
from model import assess, assess_all, build_people, row_state

TODAY = date(2026, 10, 24)


def comp(eid, name, status, role="*Permanent / Long Term Worker", **kw):
    row = {"employeeId": eid, "firstName": kw.get("first", "Ann"), "lastName": kw.get("last", "SMITH"),
           "employer": kw.get("employer", "NMG"), "workgroup": kw.get("workgroup", "CPO"), "workEmail": kw.get("email", f"{eid}@x.au"),
           "workRole": role, "complianceName": name, "complianceStatus": status,
           "competencyName": None, "competencyStatus": None, "competencyDocumentUploaded": False}
    return row


def induction(eid, status, uploaded, role="*Permanent / Long Term Worker", **kw):
    row = comp(eid, None, None, role, **kw)
    row.update(competencyName="Crown Prince Project Site Induction", competencyStatus=status,
               competencyDocumentUploaded=uploaded)
    return row


def full_set(eid, role="*Permanent / Long Term Worker", medical="Pre Employment Medical", **kw):
    return [comp(eid, medical, "Does not expire", role, **kw),
            comp(eid, "Drug and Alcohol Screen", "Expiry on 01-Jan-2027", role, **kw),
            comp(eid, "National Police Clearance", "Does not expire", role, **kw),
            comp(eid, "Drivers License - C (Car)", "Expiring on 30-Oct-2026", role, **kw),
            induction(eid, "Competent", True, role, **kw)]


def flight(first, last, day, email="", **kw):
    return {"flightDate": f"{day}T00:00:00", "firstName": first, "lastName": last, "workEmail": email,
            "employer": "NMG", "departurePort": "Perth", "arrivalPort": "Meekathara",
            "bookingStatus": kw.get("status", "Booked"), "cancel": kw.get("cancel", False)}


def room(eid, day, camp="Westgold Camp"):
    return {"dateOfBooking": f"{day}T00:00:00", "employeeId": eid, "roomCamp": camp,
            "personFirstName": "X", "personLastName": "Y", "employer": "NMG"}


def test_row_states():
    assert row_state(comp("1", "X", "No document added")) == C.MISSING
    assert row_state(comp("1", "X", "Expired on 01-Jan-2026")) == C.EXPIRED
    assert row_state(comp("1", "X", "Expiring on 01-Nov-2026")) == C.OK
    assert row_state(comp("1", "X", "Something new")) == C.MISSING      # unknown never reads as cleared
    # Blank status = entered with no expiry date (2026-12-10): held if a number or issue date is recorded
    licence = "Drivers License - C (Car)"
    assert row_state({**comp("1", licence, ""), "complianceDocumentNumber": "6043293"}) == C.OK
    assert row_state({**comp("1", licence, None), "complianceIssueDate": "2026-12-01T00:00:00"}) == C.OK
    assert row_state({**comp("1", licence, ""), "complianceDocumentNumber": " "}) == C.MISSING
    assert row_state(comp("1", licence, "")) == C.MISSING
    assert row_state({**comp("1", licence, ""), "complianceDocumentNumber": "1",
                      "complianceExpiryDate": "2026-01-01T00:00:00"}) == C.MISSING
    assert row_state(induction("1", "Competent", True)) == C.OK
    assert row_state(induction("1", "Competent", False)) == C.NO_DOCUMENT
    assert row_state(induction("1", "WR Requirement", False)) == C.MISSING
    assert row_state(induction("1", "Expired", True)) == C.EXPIRED


def test_complete_person_is_cleared():
    people = build_people(full_set("1"))
    report = assess(people, [flight("Ann", "SMITH", "2026-10-26", "1@x.au")], [], TODAY)
    assert [b.person.employee_id for b in report.cleared] == ["1"]
    assert report.not_cleared == []


def test_missing_item_is_flagged():
    rows = full_set("1")
    rows[2] = comp("1", "National Police Clearance", "No document added")
    report = assess(build_people(rows), [flight("Ann", "SMITH", "2026-10-26", "1@x.au")], [], TODAY)
    assert report.not_cleared[0].person.gaps() == {C.POLICE: C.MISSING}
    assert report.gap_counts()[C.POLICE] == 1


def test_best_row_wins_across_work_roles():
    rows = full_set("1") + [comp("1", "National Police Clearance", "No document added", "ERT Member")]
    assert build_people(rows)["1"].gaps() == {}


def test_item_absent_from_work_role_is_a_gap():
    rows = [r for r in full_set("1") if r["complianceName"] != "Drivers License - C (Car)"]
    assert build_people(rows)["1"].gaps() == {C.LICENCE: C.NOT_ON_ROLE}


def test_stw_medical_declaration_satisfies_medical():
    people = build_people(full_set("1", role="*Short Term Worker (STW)", medical="Medical Declaration"))
    assert people["1"].gaps() == {}


def test_medical_declaration_does_not_satisfy_long_term_worker():
    people = build_people(full_set("1", medical="Medical Declaration"))
    assert people["1"].gaps() == {C.MEDICAL: C.NOT_ON_ROLE}


def test_no_work_role_listed_separately():
    rows = [comp("1", "Some Other Thing", "Does not expire", role="")]
    report = assess(build_people(rows), [], [room("1", "2026-10-25")], TODAY)
    assert [b.person.employee_id for b in report.no_role] == ["1"]
    assert report.not_cleared == [] and report.cleared == []


def test_window_and_cancellations():
    people = build_people(full_set("1"))
    flights = [flight("Ann", "SMITH", "2026-10-23", "1@x.au"),                 # yesterday
               flight("Ann", "SMITH", "2026-11-07", "1@x.au"),                 # day 15 - outside
               flight("Ann", "SMITH", "2026-10-30", "1@x.au", cancel=True),
               flight("Ann", "SMITH", "2026-10-30", "1@x.au", status="Cancelled")]
    assert assess(people, flights, [], TODAY).booked_count == 0
    assert assess(people, [flight("Ann", "SMITH", "2026-11-06", "1@x.au")], [], TODAY).booked_count == 1


def test_flight_matched_by_unique_name_when_email_differs():
    people = build_people(full_set("1"))
    report = assess(people, [flight("ann", "Smith", "2026-10-26", "personal@gmail.com")], [], TODAY)
    assert len(report.cleared) == 1


def test_ambiguous_name_is_unmatched():
    rows = full_set("1") + full_set("2")
    report = assess(build_people(rows), [flight("Ann", "SMITH", "2026-10-26", "nobody@x.au")], [], TODAY)
    assert [u.name for u in report.unmatched] == ["SMITH, Ann"]


def test_room_nights_collapse_to_first_night():
    people = build_people(full_set("1"))
    rooms = [room("1", "2026-10-26"), room("1", "2026-10-25"), room("1", "2026-10-27")]
    booked = assess(people, [], rooms, TODAY).cleared[0]
    assert len(booked.bookings) == 1
    assert booked.first.day == date(2026, 10, 25)
    assert booked.first.detail == "Westgold Camp, 3 night(s)"


def test_by_employer_counts():
    rows = full_set("1", employer="A") + full_set("2", employer="B", first="Bo", last="JONES", email="2@x.au")
    rows[2] = comp("1", "National Police Clearance", "No document added", employer="A")
    flights = [flight("Ann", "SMITH", "2026-10-26", "1@x.au"), flight("Bo", "JONES", "2026-10-26", "2@x.au")]
    assert assess(build_people(rows), flights, [], TODAY).by_employer() == [("A", 1, 1), ("B", 1, 0)]


def test_excluded_employers():
    # NMG Ltd and Meeka Metals: out entirely, whatever their status (Neil, 2026-11-15). Case does not matter.
    nmg, meeka, wg = dict(employer="new murchison gold ltd"), dict(employer="Meeka Metals"), dict(employer="WestGold")
    rows = (full_set("1", **nmg)                                                        # NMG cleared: out
            + full_set("2", first="Bo", last="MEEKA", email="2@x.au", **meeka)          # Meeka cleared: out
            + full_set("6", first="Fi", last="OTHER", email="6@x.au", employer="Drill West")
            + [comp("3", "Other", "Does not expire", role="", first="Cy", last="WG", email="3@x.au", **wg),
               comp("4", "Other", "Does not expire", role="", first="Di", last="NMGNOROLE", email="4@x.au", **nmg)])
    flights = [flight("Ann", "SMITH", "2026-10-26", "1@x.au"), flight("Bo", "MEEKA", "2026-10-26", "2@x.au"),
               flight("Fi", "OTHER", "2026-10-26", "6@x.au"),
               flight("Gus", "NOPROFILE", "2026-10-26", "g@x.au") | {"employer": "Meeka Metals"}]   # unmatched: out
    r = assess(build_people(rows), flights, [room("3", "2026-10-25"), room("4", "2026-10-25")], TODAY)
    assert [b.person.last for b in r.cleared] == ["OTHER"]
    assert r.no_role == [] and r.unmatched == []                                    # WestGold no-role still out
    assert sorted(b.person.last for b in r.excluded) == ["MEEKA", "NMGNOROLE", "SMITH", "WG"]
    assert r.booked_count == 1

def test_excluded_people_by_id():
    # Individuals out of the dashboard and the email, bookings included (Neil, 2027-01-02)
    eid = C.EXCLUDED_EMPLOYEE_IDS[0]
    rows = full_set(eid, employer="") + full_set("2", first="Bo", last="KEEP", email="2@x.au", employer="")
    people = build_people(rows)
    flights = [flight("Ann", "SMITH", "2026-10-26"), flight("Bo", "KEEP", "2026-10-26", "2@x.au")]
    rooms = [room(eid, "2026-10-25")]
    r = assess(people, flights, rooms, TODAY)
    assert [b.person.last for b in r.cleared] == ["KEEP"] and r.not_cleared == r.no_role == r.unmatched == []
    wf = assess_all(people, flights, rooms, TODAY)
    assert [w.person.last for w in wf.workers] == ["KEEP"] and wf.unmatched == []


def test_all_workers_listed_with_next_booking():
    rows = (full_set("1") + full_set("2", first="Bo", last="LATER", email="2@x.au")
            + full_set("3", first="Cy", last="NONE", email="3@x.au"))
    flights = [flight("Ann", "SMITH", "2026-10-26", "1@x.au"), flight("Bo", "LATER", "2026-12-20", "2@x.au"),
               flight("Bo", "LATER", "2026-10-01", "2@x.au")]               # past flights are ignored
    wf = assess_all(build_people(rows), flights, [], TODAY)
    by = {w.person.last: w for w in wf.workers}
    assert set(by) == {"SMITH", "LATER", "NONE"}
    assert wf.in_window(by["SMITH"]) and not wf.in_window(by["LATER"])
    assert by["LATER"].next.day == date(2026, 12, 20)
    assert by["NONE"].next is None and not wf.in_window(by["NONE"])
    assert [w.person.last for w in wf.workers] == ["SMITH", "LATER", "NONE"]   # booked soonest first


def test_all_workers_keep_the_employer_exclusions():
    nmg = dict(employer="New Murchison Gold Ltd")
    rows = (full_set("1", **nmg) + full_set("2", first="Bo", last="KEEP", email="2@x.au", employer="Drill West")
            + [comp("3", "Other", "Does not expire", role="", first="Cy", last="WG", email="3@x.au",
                    employer="westgold")])
    wf = assess_all(build_people(rows), [], [], TODAY)
    assert [w.person.last for w in wf.workers] == ["KEEP"]
    assert wf.excluded == 2


def test_nmg_page_holds_only_nmg_employees():
    # NMG employees page (Neil, 2026-12-15): only New Murchison Gold Ltd, whatever their status; everyone
    # else out, blank employer included. Not-cleared and no-work-role NMG people stay on it.
    nmg = dict(employer="new murchison gold ltd ")
    rows = (full_set("1", **nmg)
            + [comp("2", "Pre Employment Medical", "No document added", first="Bo", last="GAP", email="2@x.au", **nmg),
               comp("3", "Other", "Does not expire", role="", first="Cy", last="NOROLE", email="3@x.au", **nmg)]
            + full_set("4", first="Di", last="CONTRACTOR", email="4@x.au", employer="Drill West")
            + full_set("5", first="Ed", last="BLANK", email="5@x.au", employer="")
            + full_set("6", first="Fi", last="MEEKA", email="6@x.au", employer="Meeka Metals"))
    flights = [flight("Gus", "NMGNOPROFILE", "2026-10-26", "g@x.au") | {"employer": "New Murchison Gold Ltd"},
               flight("Hal", "OTHERNOPROFILE", "2026-10-26", "h@x.au") | {"employer": "Drill West"}]
    wf = assess_all(build_people(rows), flights, [], TODAY, only_employers=C.NMG_ONLY_EMPLOYERS)
    assert sorted(w.person.last for w in wf.workers) == ["GAP", "NOROLE", "SMITH"]
    assert {w.person.last: w.status for w in wf.workers} == {"GAP": "n", "NOROLE": "r", "SMITH": "c"}
    assert [u.name for u in wf.unmatched] == ["NMGNOPROFILE, Gus"]
    assert wf.excluded == 3
    # The normal page is unchanged: no NMG person on it.
    assert sorted(w.person.last for w in assess_all(build_people(rows), flights, [], TODAY).workers) == \
        ["BLANK", "CONTRACTOR"]

def test_separate_stays_are_separate_bookings():
    people = build_people(full_set("1"))
    rooms = [room("1", "2026-10-25"), room("1", "2026-10-26"), room("1", "2026-11-20"), room("1", "2026-11-21")]
    w = assess_all(people, [], rooms, TODAY).workers[0]
    assert [(b.day, b.detail) for b in w.bookings] == [(date(2026, 10, 25), "Westgold Camp, 2 night(s)"),
                                                        (date(2026, 11, 20), "Westgold Camp, 2 night(s)")]
    # the email's window view still reads one stay per person
    assert len(assess(people, [], rooms, TODAY).cleared[0].bookings) == 1


def test_on_site_without_induction():
    rows = (full_set("1")                                                       # inducted: never listed
            + full_set("2", first="Bo", last="NOW", email="2@x.au")
            + full_set("3", first="Cy", last="PAST", email="3@x.au")
            + full_set("4", first="Di", last="NEVER", email="4@x.au")
            + [comp("5", "Other", "Does not expire", role="", first="Ed", last="NOROLE", email="5@x.au")])
    for i, r in enumerate(rows):
        if r.get("competencyName") and r["employeeId"] in ("2", "3", "4"):
            rows[i] = induction(r["employeeId"], "WR Requirement", False, first=r["firstName"], last=r["lastName"],
                                email=r["workEmail"])
    rooms = [room("1", "2026-10-24"), room("2", "2026-10-23"), room("2", "2026-10-24"), room("5", "2026-09-01"),
             room("4", "2026-10-30")]                                           # future only: not been to site
    flights = [flight("Cy", "PAST", "2026-08-01", "3@x.au") | {"arrivalPort": "Meekathara"},
               flight("Cy", "PAST", "2026-09-01", "3@x.au") | {"arrivalPort": "Perth"}]  # flying home is not a trip in
    wf = assess_all(build_people(rows), flights, rooms, TODAY)
    found = [(w.person.last, w.on_site, w.last_on_site) for w in wf.uninducted_on_site()]
    assert found == [("NOW", True, date(2026, 10, 24)), ("NOROLE", False, date(2026, 9, 1)),
                     ("PAST", False, date(2026, 8, 1))]


def test_placeholder_profiles_are_ignored():
    rows = full_set("1") + [comp("9", "Other", "Does not expire", role="", first="External", last="BOOKING-FIVE",
                                 email="", employer="Commercial Hotel")]
    rooms = [room("9", "2026-10-24"), room("1", "2026-10-24")]
    people = build_people(rows)
    r = assess(people, [], rooms, TODAY)
    assert r.booked_count == 1 and r.unmatched == []
    wf = assess_all(people, [], rooms, TODAY)
    assert [w.person.last for w in wf.workers] == ["SMITH"] and wf.unmatched == []


def test_perth_workgroup_left_out_of_contractor_page_and_email():
    # Neil, 2026-12-16: workgroup starting PER (Perth office) is out of the dashboard and the email,
    # blank employer included; the NMG employees page keeps its NMG Perth staff.
    per = dict(workgroup="PER - Administration")
    rows = (full_set("1", employer="", **per)
            + full_set("2", first="Bo", last="KEEP", email="2@x.au", employer="")
            + full_set("3", first="Cy", last="NMGPER", email="3@x.au", employer="New Murchison Gold Ltd",
                       workgroup="PER - Management"))
    people = build_people(rows)
    flights = [flight("Ann", "SMITH", "2026-10-26", "1@x.au"), flight("Bo", "KEEP", "2026-10-26", "2@x.au")]
    wf = assess_all(people, flights, [], TODAY)
    assert [w.person.last for w in wf.workers] == ["KEEP"]
    r = assess(people, flights, [], TODAY)
    assert [b.person.last for b in r.cleared] == ["KEEP"]
    assert [b.person.last for b in r.excluded] == ["SMITH"]
    nmg = assess_all(people, flights, [], TODAY, only_employers=C.NMG_ONLY_EMPLOYERS)
    assert [w.person.last for w in nmg.workers] == ["NMGPER"]
