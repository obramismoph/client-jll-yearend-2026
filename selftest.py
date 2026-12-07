"""Self-test for the ONE JLL Year-End Party 2026 RSVP site (TOOL_STANDARD rule 4).
Runs without a database or network. Usage: python selftest.py
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FORM_LINES = [  # the client's Google Form dropdown, 2026-11-09
    "Business Support", "Capital Markets", "Leasing Advisory", "PDS", "Property Management",
    "Research & Strategic Consulting", "Workplace Management", "VIP Guest", "Others",
]
TEXT_FILES = ["index.html", "admin.html", "css/style.css", "js/config.js", "js/rsvp.js",
              "js/admin.js", "js/scanner.js", "supabase/migrations/0001_init.sql",
              "supabase/migrations/0002_email_status.sql", "supabase/migrations/0003_service_role_grant.sql", "supabase/migrations/0004_delete_guest.sql", "supabase/migrations/0005_table_assignment.sql", "supabase/migrations/0006_employee_number.sql", "supabase/migrations/0007_employee_required.sql", "supabase/migrations/0009_close_registration.sql", "supabase/migrations/0010_wm_account.sql",
              "supabase/functions/send-confirmation/index.ts", "README.md"]
checks = []


def check(name, ok, detail=""):
    checks.append(ok)
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not detail else ": " + detail))


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


# 1. files exist
for rel in TEXT_FILES + ["assets/poster.jpg", ".gitignore"]:
    check("exists " + rel, (ROOT / rel).is_file())

# 2. every local script/css/img referenced by the pages exists
for page in ["index.html", "admin.html"]:
    html = read(page)
    refs = re.findall(r'(?:src|href)="((?!https?:|#|mailto:)[^"?]+\.(?:js|css|jpg|png))(?:\?[^"]*)?"', html)
    for ref in refs:
        check(f"{page} references {ref}", (ROOT / ref).is_file())
    check(page + " has viewport meta", 'name="viewport"' in html)
    check(page + " has doctype", html.lstrip().lower().startswith("<!doctype html>"))

# 2b. cache-busting: every local css/js link carries the same ?v= stamp in both pages
stamps = set(re.findall(r'(?:css/style\.css|js/\w+\.js)\?v=([A-Za-z0-9]+)"', read("index.html") + read("admin.html")))
check("asset links carry the same ?v= stamp", len(stamps) == 1, f"{stamps}")

# 3. JavaScript parses
for js in ["js/config.js", "js/rsvp.js", "js/admin.js", "js/scanner.js"]:
    r = subprocess.run(["node", "--check", str(ROOT / js)], capture_output=True, text=True)
    check("node --check " + js, r.returncode == 0, r.stderr.strip()[:200])

# 4. business lines match the Google Form exactly, in order
cfg = read("js/config.js")
m = re.search(r"BUSINESS_LINES:\s*\[(.*?)\]", cfg, re.S)
lines = re.findall(r"'([^']+)'", m.group(1)) if m else []
check("business lines match the Google Form", lines == FORM_LINES, f"{lines}")

# 5. no secrets, no service-role key, placeholders are the YOUR_ pattern
check("config has no service_role or Resend key", "service_role" not in cfg and not re.search(r"\bre_[A-Za-z0-9_]{20,}", cfg) and not re.search(r"eyJ[A-Za-z0-9_-]{30,}\.eyJ", cfg))
check("config has the Supabase and contact settings", all(k in cfg for k in ["SUPABASE_URL", "SUPABASE_ANON_KEY", "CONTACT_EMAIL"]))
for rel in TEXT_FILES:
    txt = read(rel)
    check("no secret-looking token in " + rel, not re.search(r"(sb_secret_[A-Za-z0-9]|service_role['\"]?\s*[:=]\s*['\"]?eyJ|sk_live_|re_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{20,})", txt))

# 6. no em dashes anywhere (ORIGIN rule)
for rel in TEXT_FILES:
    check("no em dash in " + rel, "—" not in read(rel))

# 7. schema: RLS, explicit grants, guest functions granted to anon, anon has no table rights
sql = read("supabase/migrations/0001_init.sql")
check("schema enables RLS", "enable row level security" in sql)
check("schema revokes table from anon", re.search(r"revoke all on table public\.rsvps from anon", sql) is not None)
check("schema grants authenticated", "grant select, insert, update on table public.rsvps to authenticated" in sql)
for fn in ["rsvp_register", "rsvp_lookup", "rsvp_mark_emailed"]:
    check(f"0001 defines and grants {fn}", f"function public.{fn}(" in sql and re.search(rf"grant execute on function public\.{fn}\(.*to anon, authenticated", sql) is not None)
check("schema functions are security definer", sql.count("security definer") >= 3)

# 8. the pages call the functions the schema defines
rsvp_js = read("js/rsvp.js")
for fn in ["rsvp_register", "rsvp_lookup"]:
    check(f"rsvp.js calls {fn}", f"rpc('{fn}'" in rsvp_js)
check("rsvp.js never reads the table directly", ".from('rsvps')" not in rsvp_js)
for rel in ["index.html", "admin.html", "js/rsvp.js", "js/admin.js", "js/config.js"]:
    check("no EmailJS left in " + rel, "emailjs" not in read(rel).lower())

# 8b. Resend path: migration 0002, the edge function, the dashboard resend button
m2 = read("supabase/migrations/0002_email_status.sql")
check("0002 adds email_attempts and email_error", "email_attempts" in m2 and "email_error" in m2)
check("0002 drops rsvp_mark_emailed", "drop function if exists public.rsvp_mark_emailed" in m2)
check("0002 schedules the hourly catch-up", "cron.schedule" in m2 and "send-confirmation" in m2)
check("0003 grants the table to service_role", "grant all on table public.rsvps to service_role" in read("supabase/migrations/0003_service_role_grant.sql"))
fn_src = read("supabase/functions/send-confirmation/index.ts")
check("function reads RESEND_API_KEY from secrets", 'Deno.env.get("RESEND_API_KEY")' in fn_src and not re.search(r"\bre_[A-Za-z0-9_]{20,}", fn_src))
check("function re-reads the row and skips sent ones", 'from("rsvps").select("*")' in fn_src and "already sent" in fn_src)
check("function answers CORS preflight for the dashboard", 'req.method === "OPTIONS"' in fn_src and "Access-Control-Allow-Origin" in fn_src)
check("function replies to the committee mailbox", "eventmastersxjll@gmail.com" in fn_src)
check("function venue matches config", "Golden Bay Fresh Seafood Restaurant, Pasay City" in fn_src and "Golden Bay Fresh Seafood Restaurant, Pasay City" in cfg)
m4 = read("supabase/migrations/0004_delete_guest.sql")
check("0004 limits delete to rsvp_admins by policy", "admins delete guests" in m4 and "rsvp_admins" in m4 and "for delete to authenticated" in m4)
check("0004 logs every deletion", "rsvp_log_deletion" in m4 and "before delete on public.rsvps" in m4)
check("0004 lists eventmastersxjll as the admin", "eventmastersxjll@gmail.com" in m4)
m5 = read("supabase/migrations/0005_table_assignment.sql")
check("0005 adds table_no limited to 1..55", "table_no smallint" in m5 and "between 1 and 55" in m5)
m6 = read("supabase/migrations/0006_employee_number.sql")
check("0006 adds employee_no and passes it through rsvp_register", "employee_no text" in m6 and "p_employee text default null" in m6 and "to anon, authenticated" in m6)
m7 = read("supabase/migrations/0007_employee_required.sql")
check("0007 requires the employee number for every RSVP, after the duplicate check", "Please enter your employee number" in m7 and "if p_employee is null then" in m7 and "VIP Guest'" not in m7 and m7.index("if found then") < m7.index("Please enter your employee number") and "to anon, authenticated" in m7)
rs = read("js/rsvp.js")
check("form requires the employee number for everyone; walk-ins stay optional", "const needEmp = !employeeNo;" in rs and "NO_EMPLOYEE_NO" not in rs and "setErr('employeeNo', needEmp)" in rs and 'id="err-employeeNo"' in read("index.html") and "Employee number (optional)" in read("admin.html"))
admin_js = read("js/admin.js")
check("employee number is in the form, the RPC call, the guest list, the CSV and walk-ins", 'id="employeeNo"' in read("index.html") and "p_employee" in read("js/rsvp.js") and "employee_no" in admin_js and "'Employee no.'" in admin_js and 'id="wEmp"' in read("admin.html"))
check("guest list has no Table dropdown (removed 2026-11-10)", "tblsel" not in admin_js and "table_no" not in admin_js and "table_no" not in read("js/scanner.js"))
check("guest list has an Edit button and modal that saves with update()", "data-edit" in admin_js and "askEdit" in admin_js and 'id="editModal"' in read("admin.html") and ".update(patch).eq('id', editId)" in admin_js)
check("admin.js shows Delete only when canDelete and confirms first", "canDelete ? " in admin_js and "askDelete" in admin_js and "delModal" in read("admin.html"))
check("admin.js has the Resend button calling the function", "functions.invoke('send-confirmation'" in admin_js)
check("admin.js shows email status", "emailMark" in admin_js)
check("function carries the client's thank-you text", "Thank you for confirming your attendance" in fn_src and "Diosdado Macapagal" in fn_src)
idx = read("index.html")
check("index.html has the done pop-up", 'id="doneModal"' in idx and "No need to register again" in idx)
check("pop-up tells guests to check their spam folder", "PLEASE CHECK YOUR SPAM FOLDER" in idx)
check("rsvp.js opens the pop-up after a new RSVP", "showDone(res)" in rsvp_js)
check("scanner id pattern matches walk-in ids too", "JLL-W?" in read("js/scanner.js"))

m9 = read("supabase/migrations/0009_close_registration.sql")
check("0009 closes registration after the duplicate check", "select false" in m9 and m9.index("'duplicate', true") < m9.index("if not public.rsvp_is_open()") < m9.index("insert into public.rsvps"))
check("page is closed: flag off, notice present, submit guarded, QR finder kept", "REGISTRATION_OPEN: false" in read("js/config.js") and 'id="closedView"' in read("index.html") and "if(!isOpen) return;" in read("js/rsvp.js") and 'id="findLink"' in read("index.html"))

check("dashboard has a Special RSVP entry tab with a business line select, opens from #special", 'data-tab="special"' in read("admin.html") and 'id="spForm"' in read("admin.html") and 'id="vLine"' in read("admin.html") and "business_line: $('vLine').value" in admin_js and "(special|vip)" in admin_js)

check("Workplace Management account: column, list with Others, dropdown on special entry, edit and walk-in, saved and exported", "add column if not exists account text" in read("supabase/migrations/0010_wm_account.sql") and "'Visa',\n    'Others'" in cfg and all('id="%sAcct"' % p in read("admin.html") for p in "evw") and all("account: acctOf('%s')" % p in admin_js for p in "evw") and "'Business line','Account'" in admin_js)

check("sign-in setup runs once", "if(me) return;" in admin_js)

# 9. size limits (TOOL_STANDARD rule 3), soft at 450 lines
for rel in TEXT_FILES:
    n = read(rel).count("\n") + 1
    check(f"{rel} under 450 lines ({n})", n <= 450)

# 10. the form fields the client asked for are all present
idx = read("index.html")
for fid in ["lastName", "firstName", "businessLine", "email", "contact"]:
    check(f"index.html has field {fid}", f'id="{fid}"' in idx)

total, passed = len(checks), sum(checks)
print(f"\n{passed}/{total} checks passed")
sys.exit(0 if passed == total else 1)
