#!/usr/bin/env python3
"""Offline tests for the plugin's scripts. No network, no Gmail, no real emails.

Run from anywhere:
  python3 tests/run_tests.py
"""

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "nurse-visa")
EXAMPLES = os.path.join(PLUGIN, "examples")
H1B = os.path.join(PLUGIN, "skills", "scout", "scripts", "h1b_rn_sponsors.py")
UPSERT = os.path.join(PLUGIN, "skills", "scout", "scripts", "tracker_upsert.py")
OUTREACH = os.path.join(PLUGIN, "skills", "outreach", "scripts", "outreach.py")
SYNC = os.path.join(PLUGIN, "skills", "send", "scripts", "sync_tracker.py")
SCHEDULED = os.path.join(PLUGIN, "skills", "send", "scripts", "scheduled_prompt.py")
TODAY = "2026-12-08"


def run(script, *args, cwd=None, ok=True):
    p = subprocess.run([sys.executable, script, *args], cwd=cwd, capture_output=True, text=True)
    if ok and p.returncode != 0:
        raise AssertionError(f"{os.path.basename(script)} {' '.join(args)} failed:\n{p.stderr}{p.stdout}")
    return p


def out_json(p):
    return json.loads(p.stdout)


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def header_of(path):
    with open(path, newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


def write_rows(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in header})


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="nurse-visa-test-")
        os.makedirs(os.path.join(self.dir, "data"))
        self.header = header_of(os.path.join(EXAMPLES, "tracker.csv"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, *p):
        return os.path.join(self.dir, *p)

    def profile(self, **changes):
        with open(os.path.join(EXAMPLES, "profile-example.md"), encoding="utf-8") as f:
            text = f.read()
        for k, v in changes.items():
            lines = []
            for line in text.split("\n"):
                if line.startswith(f"- {k}:"):
                    line = f"- {k}: {v}"
                lines.append(line)
            text = "\n".join(lines)
        with open(self.path("profile.md"), "w", encoding="utf-8") as f:
            f.write(text)
        shutil.copy(os.path.join(EXAMPLES, "template-example.md"), self.path("template.md"))


class ExampleFiles(Base):
    def test_json_files_parse(self):
        for p in [os.path.join(ROOT, ".claude-plugin", "marketplace.json"),
                  os.path.join(PLUGIN, ".claude-plugin", "plugin.json"),
                  os.path.join(PLUGIN, "skills", "scout", "scripts", "metros.json")]:
            with open(p, encoding="utf-8") as f:
                json.load(f)

    def test_practice_tracker_matches_real_header_and_uses_fake_addresses(self):
        practice = os.path.join(EXAMPLES, "practice", "tracker.csv")
        self.assertEqual(header_of(practice), self.header)
        for r in read_rows(practice):
            domain = r["contact_email"].split("@")[1]
            self.assertIn(domain, {"example.com", "example.org", "example.net"})

    def test_profile_example_defaults_to_real_mode(self):
        with open(os.path.join(EXAMPLES, "profile-example.md"), encoding="utf-8") as f:
            self.assertIn("- test_mode: no", f.read())


class H1BScript(Base):
    def test_filters_rn_filings_by_metro(self):
        rows = [
            # case, status, decision date (Excel serial), soc, employer, city, state, wage, unit, visa
            ("I-1", "Certified", "46295", "29-1141.00", "SAINT ANTHONY HOSPITAL", "Chicago", "IL", "45", "Hour", "H-1B"),
            ("I-2", "Certified", "2026-05-01", "29-1141.03", "Saint Anthony Hospital", "CHICAGO", "ILLINOIS", "93600", "Year", "H-1B"),
            ("I-2", "Certified", "2026-05-01", "29-1141.03", "Saint Anthony Hospital", "Chicago", "IL", "93600", "Year", "H-1B"),
            ("I-3", "Denied", "2026-03-01", "29-1141.00", "Mayo Clinic", "Rochester", "MN", "90000", "Year", "H-1B"),
            ("I-4", "Certified", "2026-03-01", "15-1252.00", "Big Tech", "Chicago", "IL", "150000", "Year", "H-1B"),
            ("I-5", "Certified", "2026-03-01", "29-1141.00", "Evanston Hospital", "Evanston", "IL", "80000", "Year", "E-3 Australian"),
        ]
        src = self.path("lca.csv")
        with open(src, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["CASE_NUMBER", "CASE_STATUS", "DECISION_DATE", "SOC_CODE", "EMPLOYER_NAME",
                        "WORKSITE_CITY", "WORKSITE_STATE", "WAGE_RATE_OF_PAY_FROM", "WAGE_UNIT_OF_PAY", "VISA_CLASS"])
            w.writerows(rows)
        out = self.path("out.csv")
        run(H1B, "--file", src, "--metro", "Chicago", "--city", "Rochester,MN", "--out", out)
        got = {(r["metro"], r["employer"]): r for r in read_rows(out)}
        self.assertEqual(set(got), {("Chicago", "Saint Anthony Hospital"), ("Rochester", "Mayo Clinic")})
        sah = got[("Chicago", "Saint Anthony Hospital")]
        self.assertEqual(sah["rn_filings"], "2")  # duplicate case number counted once
        self.assertEqual(sah["certified"], "2")
        self.assertEqual(sah["latest_decision"], "2026-09-30")  # Excel serial 46295
        self.assertEqual(got[("Rochester", "Mayo Clinic")]["denied"], "1")

    def test_unknown_metro_fails_clearly(self):
        p = run(H1B, "--file", "x.csv", "--metro", "Atlantis", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Unknown metro", p.stdout + p.stderr)


class TrackerUpsert(Base):
    def test_spelling_variants_update_one_row_and_keep_outreach(self):
        tracker = self.path("tracker.csv")
        write_rows(tracker, self.header, [
            {"hospital": "Saint Anthony Hospital", "city": "Chicago", "state": "IL", "score": "Medium",
             "status": "sent", "first_sent": "2026-12-01", "notes": "met at career fair"},
            {"hospital": "Rush University Medical Center", "city": "Chicago", "state": "IL", "status": "skip"},
        ])
        updates = self.path("data", "scout_results.csv")
        write_rows(updates, self.header, [
            {"hospital": "St. Anthony Hospital", "city": "Chicago", "state": "IL", "score": "High",
             "contact_email": "a@example.com"},
            {"hospital": "Rush University Medical Center", "city": "Chicago", "state": "IL", "score": "High"},
            {"hospital": "Denver Health Medical Center", "city": "Denver", "state": "CO", "contact_email": "d@example.com"},
        ])
        rep = out_json(run(UPSERT, "--tracker", tracker, "--updates", updates, "--today", TODAY))
        self.assertEqual(rep["added"], ["Denver Health Medical Center"])
        rows = {r["hospital"]: r for r in read_rows(tracker)}
        self.assertEqual(len(rows), 3)
        sah = rows["Saint Anthony Hospital"]
        self.assertEqual((sah["score"], sah["status"], sah["first_sent"], sah["notes"]),
                         ("High", "sent", "2026-12-01", "met at career fair"))
        self.assertEqual(rows["Rush University Medical Center"]["score"], "")  # skip left alone
        self.assertEqual(rows["Denver Health Medical Center"]["status"], "ready")
        self.assertTrue(os.path.exists(self.path("tracker.backup.csv")))

    def test_possible_duplicates_and_remembered_answers(self):
        tracker = self.path("tracker.csv")
        write_rows(tracker, self.header, [
            {"hospital": "Ann & Robert H. Lurie Children's Hospital of Chicago", "city": "Chicago", "state": "IL"},
            {"hospital": "Indiana University Health Methodist Hospital", "city": "Indianapolis", "state": "IN"},
        ])
        updates = self.path("data", "scout_results.csv")
        write_rows(updates, self.header, [
            {"hospital": "Lurie Children's Hospital", "city": "Chicago", "state": "IL"},
            {"hospital": "Indiana University Health University Hospital", "city": "Indianapolis", "state": "IN"},
        ])
        rep = out_json(run(UPSERT, "--tracker", tracker, "--updates", updates, "--today", TODAY))
        self.assertEqual(len(rep["possible_duplicates"]), 2)
        run(UPSERT, "--tracker", tracker, "--merge", "Lurie Children's Hospital",
            "--into", "Ann & Robert H. Lurie Children's Hospital of Chicago")
        run(UPSERT, "--tracker", tracker, "--not-duplicate", "Indiana University Health Methodist Hospital",
            "Indiana University Health University Hospital")
        rep = out_json(run(UPSERT, "--tracker", tracker, "--updates", updates, "--today", TODAY))
        self.assertEqual(rep["added"], [])
        self.assertEqual(rep["possible_duplicates"], [])
        self.assertEqual(len(read_rows(tracker)), 3)


class Outreach(Base):
    def tracker(self, rows):
        write_rows(self.path("tracker.csv"), self.header, rows)

    def fill_personal_lines(self):
        p = self.path("data", "outreach_candidates.csv")
        rows = read_rows(p)
        for r in rows:
            r["personal_line"] = f"A true sentence about {r['hospital']}."
        write_rows(p, list(rows[0].keys()), rows)

    def base_rows(self):
        return [
            {"hospital": "A Hospital", "city": "Chicago", "state": "IL", "score": "High", "status": "ready",
             "contact_name": "Ann Lee, RN", "contact_email": "ann@a.example", "email_verified": "yes",
             "top_role_title": "ICU RN", "top_role_link": "https://a.example/job"},
            {"hospital": "B Hospital", "city": "Chicago", "state": "IL", "score": "Medium", "status": "ready",
             "contact_email": "hr@b.example", "email_verified": "yes", "careers_url": "https://b.example/careers"},
            {"hospital": "B Sister Hospital", "city": "Chicago", "state": "IL", "score": "Medium", "status": "ready",
             "contact_email": "hr@b.example", "email_verified": "yes", "careers_url": "https://b2.example"},
            {"hospital": "Guessed", "city": "Chicago", "state": "IL", "score": "High", "status": "ready",
             "contact_email": "x@g.example", "email_verified": "no"},
            {"hospital": "Low One", "city": "Chicago", "state": "IL", "score": "Low", "status": "ready",
             "contact_email": "x@l.example", "email_verified": "yes"},
            {"hospital": "Already", "city": "Chicago", "state": "IL", "score": "High", "status": "drafted",
             "contact_email": "x@d.example", "email_verified": "yes", "first_drafted": "2026-12-01"},
        ]

    def test_pick_render_record_real_mode(self):
        self.profile(daily_email_cap="15", my_phone="")
        self.tracker(self.base_rows())
        rep = out_json(run(OUTREACH, "pick", "--today", TODAY, cwd=self.dir))
        self.assertEqual(rep["picked"], ["A Hospital", "B Hospital"])
        self.fill_personal_lines()
        rep = out_json(run(OUTREACH, "render", cwd=self.dir))
        self.assertFalse(rep["practice_mode"])
        with open(self.path("data", "outreach_drafts.json"), encoding="utf-8") as f:
            drafts = json.load(f)
        a = drafts[0]
        self.assertEqual(a["to"], "ann@a.example")
        self.assertEqual(a["subject"], "ICU RN interested in ICU RN at A Hospital")
        self.assertIn("Hi Ann,", a["body"])
        self.assertIn("(https://a.example/job)", a["body"])
        self.assertNotIn("{{", a["body"])
        self.assertIn("Hi Nurse Recruitment Team,", drafts[1]["body"])
        self.assertIn("Registered Nurse role (https://b.example/careers)", drafts[1]["body"])

        write_rows(self.path("data", "outreach_drafted.csv"), ["hospital", "city", "state", "draft_id", "thread_id"],
                   [{"hospital": "A Hospital", "city": "Chicago", "state": "IL", "draft_id": "r1", "thread_id": "t1"}])
        run(OUTREACH, "record", "--today", TODAY, cwd=self.dir)
        rows = {r["hospital"]: r for r in read_rows(self.path("tracker.csv"))}
        self.assertEqual((rows["A Hospital"]["status"], rows["A Hospital"]["thread_id"]), ("drafted", "t1"))
        rep = out_json(run(OUTREACH, "pick", "--today", TODAY, cwd=self.dir))
        self.assertNotIn("A Hospital", rep["picked"])  # never drafted twice

    def test_daily_cap(self):
        self.profile(daily_email_cap="1")
        self.tracker(self.base_rows())
        rep = out_json(run(OUTREACH, "pick", "--today", TODAY, cwd=self.dir))
        self.assertEqual(rep["picked"], ["A Hospital"])

    def test_practice_mode_never_addresses_a_hospital(self):
        self.profile(test_mode="yes", test_recipient="me@example.com")
        self.tracker(self.base_rows())
        run(OUTREACH, "pick", "--today", TODAY, cwd=self.dir)
        self.fill_personal_lines()
        rep = out_json(run(OUTREACH, "render", cwd=self.dir))
        self.assertTrue(rep["practice_mode"])
        with open(self.path("data", "outreach_drafts.json"), encoding="utf-8") as f:
            drafts = json.load(f)
        self.assertTrue(drafts)
        for d in drafts:
            self.assertEqual(d["to"], "me@example.com")
            self.assertTrue(d["subject"].startswith("[TEST] "))
            self.assertTrue(d["body"].startswith("[TEST: in real use this would go to "))

    def test_practice_tracker_works_end_to_end(self):
        self.profile(test_mode="yes", test_recipient="me@example.com")
        shutil.copy(os.path.join(EXAMPLES, "practice", "tracker.csv"), self.path("tracker.csv"))
        rep = out_json(run(OUTREACH, "pick", "--today", TODAY, cwd=self.dir))
        self.assertEqual(len(rep["picked"]), 3)
        self.fill_personal_lines()
        rep = out_json(run(OUTREACH, "render", cwd=self.dir))
        self.assertEqual(rep["ready"], 3)


class SyncTracker(Base):
    def test_events_apply_once(self):
        write_rows(self.path("tracker.csv"), self.header, [
            {"hospital": "A", "city": "X", "state": "IL", "status": "drafted", "thread_id": "t1", "draft_id": "r1"},
            {"hospital": "B", "city": "X", "state": "IL", "status": "drafted", "thread_id": "t2", "draft_id": "r2"},
            {"hospital": "C", "city": "X", "state": "IL", "status": "drafted", "thread_id": "t3", "draft_id": "r3"},
        ])
        pend = out_json(run(SYNC, "pending", cwd=self.dir))
        self.assertEqual(len(pend["waiting_in_gmail"]), 3)
        events = self.path("data", "gmail_events.csv")
        write_rows(events, ["thread_id", "event", "date", "kind"], [
            {"thread_id": "t1", "event": "approved"},
            {"thread_id": "t2", "event": "sent", "date": "2026-12-09"},
            {"thread_id": "t3", "event": "deleted"},
        ])
        run(SYNC, "apply", "--today", TODAY, cwd=self.dir)
        rep = out_json(run(SYNC, "apply", "--today", TODAY, cwd=self.dir))
        self.assertEqual(rep["sent"], [])  # second run changes nothing
        rows = {r["hospital"]: r for r in read_rows(self.path("tracker.csv"))}
        self.assertEqual(rows["A"]["status"], "approved")
        self.assertEqual((rows["B"]["status"], rows["B"]["first_sent"]), ("sent", "2026-12-09"))
        self.assertEqual(rows["C"]["status"], "skip")
        self.assertIn("deleted", rows["C"]["notes"])


class ScheduledPrompt(Base):
    def test_real_mode_bakes_in_settings(self):
        self.profile(my_email="nurse@example.com", daily_email_cap="12")
        task = out_json(run(SCHEDULED, "--json", cwd=self.dir))
        self.assertFalse(task["practice_mode"])
        self.assertEqual((task["frequency"], task["time"]), ("On weekdays", "7:48 AM"))
        text = task["instructions"]
        self.assertIn("addressed to nurse@example.com", text)  # never sends to the user's own address
        self.assertIn("send at most 12", text)
        self.assertIn('label:nurse-visa-approved', text)
        self.assertNotIn("{", text)

    def test_practice_mode_only_sends_to_practice_address(self):
        self.profile(my_email="nurse@example.com", test_mode="yes", test_recipient="practice@example.com")
        task = out_json(run(SCHEDULED, "--json", cwd=self.dir))
        self.assertTrue(task["practice_mode"])
        self.assertIn("PRACTICE", task["name"])
        self.assertIn("exactly practice@example.com", task["instructions"])
        self.assertIn("Hold back every other draft", task["instructions"])

    def test_missing_email_fails(self):
        self.profile(my_email="")
        p = run(SCHEDULED, cwd=self.dir, ok=False)
        self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
