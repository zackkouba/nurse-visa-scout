#!/usr/bin/env python3
"""Fill the user's email template for each hospital, and record drafts in the tracker.

Three steps, run from the user's "Nurse Job Search" folder:

  pick     Choose today's hospitals from tracker.csv and write
           data/outreach_candidates.csv with a blank personal_line column
           and the research Claude needs to write that line.

  render   Fill template.md for each candidate (personal_line filled in by
           Claude), check that no {{placeholder}} is left, and write
           data/outreach_drafts.json: one entry per email, ready for Gmail.

  Practice mode: when profile.md says "test_mode: yes", every draft is
  addressed to test_recipient (or my_email) instead of the hospital, the
  subject starts with [TEST], and the body starts with a line saying who it
  would have gone to. Real recruiters are never put on a draft.

  record   After the Gmail drafts exist, read data/outreach_drafted.csv
           (hospital, city, state, draft_id, thread_id) and mark those rows
           in tracker.csv as drafted.

Uses only the Python standard library.

Examples:
  python3 outreach.py pick
  python3 outreach.py render
  python3 outreach.py record
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import shutil
import sys

PROFILE_KEYS = ["my_name", "my_unit", "my_hospital", "my_city", "my_school", "start_month",
                "my_phone", "resume_link"]
TRACKER_KEYS = ["hospital", "recruiter_name", "role_title", "role_link", "city"]
ALLOWED = set(PROFILE_KEYS + TRACKER_KEYS + ["personal_line"])
# Optional fields: when blank, the line holding them is cleaned up instead of failing.
OPTIONAL = {"my_phone", "resume_link"}
PLACEHOLDER = re.compile(r"{{\s*([a-zA-Z_]+)\s*}}")
CANDIDATE_FIELDS = ["hospital", "city", "state", "contact_name", "contact_email", "role_title",
                    "role_link", "score", "score_evidence", "intl_program", "top_role_title",
                    "open_roles", "personal_line"]
DEFAULT_GREETING = "Nurse Recruitment Team"
DEFAULT_ROLE = "Registered Nurse"


def read_profile(path):
    prof = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*-\s*([a-z_]+)\s*:\s*(.*)$", line)
            if m:
                prof[m.group(1)] = m.group(2).strip()
    return prof


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), [dict(x) for x in r]


def write_csv(path, header, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in header})
    os.replace(tmp, path)


def yes(v):
    return (v or "").strip().lower() in {"yes", "y", "true", "1"}


def key(r):
    return ((r.get("hospital") or "").strip().lower(), (r.get("city") or "").strip().lower(),
            (r.get("state") or "").strip().lower())


def first_name(full):
    full = re.sub(r"\b(Dr|Mr|Ms|Mrs|Mx)\.?\s+", "", (full or "").strip())
    full = re.sub(r",.*$", "", full)  # drop ", RN, BSN"
    return full.split()[0] if full.split() else ""


def pick(args):
    prof = read_profile(args.profile)
    _, rows = read_csv(args.tracker)
    today = args.today
    cap = int(re.sub(r"\D", "", prof.get("daily_email_cap", "") or "") or 15)
    allow_guessed = yes(prof.get("allow_guessed_emails"))
    drafted_today = sum(1 for r in rows if (r.get("first_drafted") or "") == today)
    room = max(0, cap - drafted_today)

    used = {}  # email -> hospital already contacted (or picked)
    for r in rows:
        if (r.get("first_drafted") or r.get("first_sent")) and r.get("contact_email"):
            used[r["contact_email"].strip().lower()] = r["hospital"]

    rank = {"high": 0, "medium": 1, "unknown": 2, "low": 3}
    eligible, skipped = [], []
    for r in rows:
        email = (r.get("contact_email") or "").strip()
        status = (r.get("status") or "").strip().lower()
        if status == "skip" or r.get("first_drafted") or r.get("first_sent") or r.get("replied"):
            continue
        if not email or "@" not in email:
            continue
        if not yes(r.get("email_verified")) and not allow_guessed:
            skipped.append(f"{r['hospital']}: email not verified on the hospital's site")
            continue
        if (r.get("score") or "").strip().lower() == "low" and not args.include_low:
            skipped.append(f"{r['hospital']}: Low sponsorship score")
            continue
        if email.lower() in used:
            skipped.append(f"{r['hospital']}: same contact as {used[email.lower()]}, already emailed")
            continue
        eligible.append(r)
    eligible.sort(key=lambda r: (rank.get((r.get("score") or "unknown").strip().lower(), 2),
                                 -int(re.sub(r"\D", "", r.get("h1b_rn_filings") or "") or 0)))

    chosen = []
    for r in eligible:
        email = r["contact_email"].strip().lower()
        if email in used:
            skipped.append(f"{r['hospital']}: same contact as {used[email]}, picked today")
            continue
        if len(chosen) >= room:
            skipped.append(f"{r['hospital']}: over today's cap of {cap}, will go next time")
            continue
        used[email] = r["hospital"]
        chosen.append({
            "hospital": r.get("hospital", ""), "city": r.get("city", ""), "state": r.get("state", ""),
            "contact_name": r.get("contact_name", ""), "contact_email": r["contact_email"].strip(),
            "role_title": r.get("top_role_title") or "", "role_link": r.get("top_role_link") or r.get("careers_url") or "",
            "score": r.get("score", ""), "score_evidence": r.get("score_evidence", ""),
            "intl_program": r.get("intl_program", ""), "top_role_title": r.get("top_role_title", ""),
            "open_roles": r.get("open_roles", ""), "personal_line": "",
        })

    os.makedirs(os.path.dirname(args.candidates) or ".", exist_ok=True)
    write_csv(args.candidates, CANDIDATE_FIELDS, chosen)
    print(json.dumps({"picked": [c["hospital"] for c in chosen], "cap": cap,
                      "already_drafted_today": drafted_today, "skipped": skipped,
                      "candidates_file": args.candidates}, indent=2))


def clean_blank_optional(text):
    """Tidy lines left over after optional fields were blank, e.g. '(612) 555 | '."""
    out = []
    for line in text.split("\n"):
        line = re.sub(r"\s*\|\s*$", "", line)
        line = re.sub(r"^\s*\|\s*", "", line)
        line = re.sub(r"\(\s*\)", "", line)
        out.append(line.rstrip())
    return "\n".join(out)


def render_one(template, values):
    missing = []

    def sub(m):
        name = m.group(1)
        if name not in ALLOWED:
            missing.append(f"unknown placeholder {{{{{name}}}}}")
            return m.group(0)
        v = (values.get(name) or "").strip()
        if not v and name not in OPTIONAL:
            missing.append(name)
            return m.group(0)
        return v

    text = PLACEHOLDER.sub(sub, template)
    text = clean_blank_optional(text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    lines = text.split("\n")
    if not lines[0].lower().startswith("subject:"):
        missing.append("first line of template.md must be 'Subject: ...'")
        return None, None, missing
    subject = lines[0].split(":", 1)[1].strip()
    body = "\n".join(lines[1:]).strip() + "\n"
    return subject, body, missing


def test_settings(prof):
    """Return the practice-mode recipient, or None when practice mode is off."""
    if not yes(prof.get("test_mode")):
        return None
    to = (prof.get("test_recipient") or prof.get("my_email") or "").strip()
    if "@" not in to:
        sys.exit("Practice mode is on but profile.md has no test_recipient or my_email.")
    return to


def render(args):
    prof = read_profile(args.profile)
    test_to = test_settings(prof)
    with open(args.template, encoding="utf-8") as f:
        template = f.read()
    _, cands = read_csv(args.candidates)
    drafts, problems = [], []
    for c in cands:
        values = {k: prof.get(k, "") for k in PROFILE_KEYS}
        values.update({
            "hospital": c.get("hospital", ""),
            "city": c.get("city", ""),
            "recruiter_name": first_name(c.get("contact_name")) or DEFAULT_GREETING,
            "role_title": c.get("role_title") or DEFAULT_ROLE,
            "role_link": c.get("role_link", ""),
            "personal_line": c.get("personal_line", ""),
        })
        subject, body, missing = render_one(template, values)
        if missing:
            problems.append({"hospital": c.get("hospital"), "missing": missing})
            continue
        to = c["contact_email"]
        if test_to:
            body = f"[TEST: in real use this would go to {to}]\n\n" + body
            subject = "[TEST] " + subject
            to = test_to
        drafts.append({"hospital": c["hospital"], "city": c.get("city", ""), "state": c.get("state", ""),
                       "to": to, "subject": subject, "body": body,
                       "personal_line": values["personal_line"], "test_mode": bool(test_to)})
    with open(args.drafts, "w", encoding="utf-8") as f:
        json.dump(drafts, f, indent=2, ensure_ascii=False)
    print(json.dumps({"ready": len(drafts), "problems": problems, "drafts_file": args.drafts,
                      "practice_mode": bool(test_to), "all_drafts_go_to": test_to or "each hospital's contact"},
                     indent=2))
    if problems and not drafts:
        sys.exit(1)


def record(args):
    header, rows = read_csv(args.tracker)
    for c in ("draft_id", "thread_id"):
        if c not in header:
            header.insert(header.index("notes") if "notes" in header else len(header), c)
    _, done = read_csv(args.drafted)
    shutil.copyfile(args.tracker, os.path.join(os.path.dirname(args.tracker) or ".", "tracker.backup.csv"))
    index = {key(r): r for r in rows}
    marked, missing = [], []
    for d in done:
        r = index.get(key(d))
        if not r:
            missing.append(d.get("hospital"))
            continue
        r["first_drafted"] = args.today
        r["status"] = "drafted"
        r["draft_id"] = (d.get("draft_id") or "").strip()
        r["thread_id"] = (d.get("thread_id") or "").strip()
        marked.append(r["hospital"])
    write_csv(args.tracker, header, rows)
    print(json.dumps({"marked_drafted": marked, "not_found_in_tracker": missing}, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["pick", "render", "record"])
    p.add_argument("--folder", default=".", help="The user's job search folder (default: current folder)")
    p.add_argument("--include-low", action="store_true", help="Also email hospitals scored Low")
    p.add_argument("--today", default=dt.date.today().isoformat(), help=argparse.SUPPRESS)
    args = p.parse_args()
    f = os.path.expanduser(args.folder)
    args.profile = os.path.join(f, "profile.md")
    args.template = os.path.join(f, "template.md")
    args.tracker = os.path.join(f, "tracker.csv")
    args.candidates = os.path.join(f, "data", "outreach_candidates.csv")
    args.drafts = os.path.join(f, "data", "outreach_drafts.json")
    args.drafted = os.path.join(f, "data", "outreach_drafted.csv")
    need = {"pick": [args.profile, args.tracker], "render": [args.profile, args.template, args.candidates],
            "record": [args.tracker, args.drafted]}[args.step]
    for path in need:
        if not os.path.exists(path):
            sys.exit(f"Missing {path}. Run Setup (and Scout) first.")
    {"pick": pick, "render": render, "record": record}[args.step](args)


if __name__ == "__main__":
    main()
