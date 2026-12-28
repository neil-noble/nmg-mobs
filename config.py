"""Every tunable for the NMG mobilisation compliance check lives here."""
from zoneinfo import ZoneInfo

AWST = ZoneInfo("Australia/Perth")

# ── PeopleTray ────────────────────────────────────────────────────────────────
PT_BASE_URL = "https://api-peopletray.azurewebsites.net"
COMPLIANCE_PATH = "/api/v2/powerbi/personworkrolecompetencycompliance"
FLIGHTS_PATH = "/api/v2/powerbi/flightbookings"
ROOMS_PATH = "/api/v2/powerbi/roombookings"

#: Bookings from today up to this many days ahead are checked (Neil, 2026-10-24).
LOOKAHEAD_DAYS = 14
#: Site history (who is or has been on site) is read from this day; PeopleTray's bookings start June 2025.
HISTORY_START = "2025-06-01"
#: A past flight arriving here counts as a trip to site, as does any room night (Neil, 2026-11-15).
SITE_PORT = "Meekathara"   # PeopleTray's spelling
INDUCTION_SOURCE = "Crown Prince Project Site Induction"
#: PeopleTray placeholder profiles (hotel booking slots "External BOOKING-FIVE", "Dummy ACCOUNT 01") are not
#: people: their bookings and rows are ignored everywhere (2026-11-15). Matched on the stripped first name.
PLACEHOLDER_FIRST_NAMES = ("External", "Dummy")
#: The dashboard lists every worker with their next booking up to this many days ahead (Neil, 2026-11-15).
HORIZON_DAYS = 365

# ── The five mobilisation items (Neil, 2026-10-24) ────────────────────────────
MEDICAL = "Medical"
DRUG_ALCOHOL = "D&A Screen"
POLICE = "Police Clearance"
LICENCE = "Driver's Licence"
INDUCTION = "Induction"
ITEMS = (MEDICAL, DRUG_ALCOHOL, POLICE, LICENCE, INDUCTION)

#: PeopleTray compliance / competency name -> item. Medical is special-cased in model.py.
SOURCE_NAMES = {
    "Pre Employment Medical": MEDICAL,
    "Medical Declaration": MEDICAL,
    "Drug and Alcohol Screen": DRUG_ALCOHOL,
    "National Police Clearance": POLICE,
    "Drivers License - C (Car)": LICENCE,
    "Crown Prince Project Site Induction": INDUCTION,
}
PRE_EMPLOYMENT_MEDICAL = "Pre Employment Medical"
MEDICAL_DECLARATION = "Medical Declaration"
#: Short Term Workers need a Medical Declaration instead of a Pre Employment Medical (Neil, 2026-10-24).
STW_ROLE_PREFIX = "*Short Term Worker"

# ── Employers left out of a section (Neil, 2026-10-24) ────────────────────────
# Matched case-insensitively against the PeopleTray employer. People left out appear nowhere on
# the dashboard or in the email, and are not counted.
#: Left out entirely, whatever their status, on the dashboard and in the email (Neil, 2026-11-15).
ALL_EXCLUDED_EMPLOYERS = ("New Murchison Gold Ltd", "Meeka Metals")
NOT_CLEARED_EXCLUDED_EMPLOYERS = ("New Murchison Gold Ltd",)
NO_ROLE_EXCLUDED_EMPLOYERS = ("Meeka Metals", "WestGold")
#: Perth-based personnel: a PeopleTray workgroup starting with this (PER - Administration / Finance /
#: Management) is left out of the contractor dashboard AND the email, whatever the employer (blank
#: included) or status (Neil, 2026-12-16). Not applied to the NMG employees page. Case-insensitive.
PERTH_WORKGROUP_PREFIX = "PER"

# ── Item states ───────────────────────────────────────────────────────────────
OK = "ok"
MISSING = "missing"              # "No document added" / competency "WR Requirement"
EXPIRED = "expired"
NO_DOCUMENT = "no document"      # competency marked Competent, but nothing uploaded
NOT_ON_ROLE = "not on work role" # the person's work role does not ask for it at all

# ── Email ─────────────────────────────────────────────────────────────────────
SMTP_HOST = "smtp-relay.brevo.com"
SMTP_PORT = 587
FROM_ADDRESS = "neil.noble@emergencyservicesaustralia.com.au"
FROM_NAME = "NMG Mobilisation Compliance"
#: Trial (Neil, 2026-12-29): the daily report goes from his NMG address through Mailjet while the
#: MAILJET_* secrets are set; without them, or if Mailjet refuses it, it goes by the route above.
MAILJET_HOST = "in-v3.mailjet.com"
MAILJET_PORT = 587
SUBJECT = "Mobilisation compliance - {count} booked {noun} not cleared - {date}"
#: Daily report time; the first hourly build at or after it sends the email.
SEND_AT_HOUR = 5   # Neil, 2026-10-25 (was 6)
SENT_MARKER = "mobs-sent-{date}"
ALERT_MARKER = "mobs-alerted-{date}"

# ── Dashboard ─────────────────────────────────────────────────────────────────
TITLE = "NMG Mobilisation Compliance"
DASHBOARD_URL = "https://www.emergencyservicesaustralia.com.au/nmgmobs"
LEDE = ("Every Crown Prince worker in PeopleTray against the five mobilisation items: medical, "
        "D&A screen, police clearance, driver's licence and site induction.")

# ── NMG employees page (Neil, 2026-12-15) ──────────────────────────────────────
# A second dashboard, same rules and design, holding ONLY these employers (everyone else, blank
# employer included, is left out). It names NMG staff, so it is published encrypted behind the
# shared NMG team password (secret TEAM_PASSWORD) at nmg-mobs-site/nmg/.
NMG_ONLY_EMPLOYERS = ("New Murchison Gold Ltd",)
NMG_TITLE = "NMG Employee Mobilisation Compliance"
NMG_HEADING = "NMG employee mobilisation"
NMG_LEDE = ("Every New Murchison Gold employee in PeopleTray against the five mobilisation items: medical, "
            "D&A screen, police clearance, driver's licence and site induction.")
NMG_PAGE_DIR = "nmg"
