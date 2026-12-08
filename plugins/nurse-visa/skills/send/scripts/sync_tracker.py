#!/usr/bin/env python3
"""Copy what happened in Gmail (approved, sent, deleted) into tracker.csv.

Claude checks Gmail, then writes data/gmail_events.csv with one row per change:

  thread_id,event,date,kind
  18c2f...,sent,2026-12-09,first

  event   approved | sent | deleted
  date    YYYY-MM-DD (defaults to today)
  kind    first | followup (optional; worked out from the tracker when blank)

Rows are matched to the tracker by thread_id. The script backs up the tracker,
applies each event once (running it twice changes nothing), and prints a
summary. It also lists tracker rows still waiting in Gmail ("pending"), so
Claude knows which drafts to check.

Uses only the Python standard library.

Examples:
  python3 sync_tracker.py pending
  python3 sync_tracker.py apply
"""

import argparse
import csv
import datetime as dt
import json
import os
import shutil
import sys

WAITING = {"drafted", "approved", "followup drafted", "followup approved"}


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


def kind_of(row, given):
    given = (given or "").strip().lower()
    if given in {"first", "followup"}:
        return given
    if (row.get("first_sent") or "").strip() and (row.get("followup_drafted") or "").strip():
        return "followup"
    return "first"


def pending(args):
    _, rows = read_csv(args.tracker)
    out = [{"hospital": r.get("hospital"), "city": r.get("city"), "status": r.get("status"),
            "to": r.get("contact_email"), "draft_id": r.get("draft_id"), "thread_id": r.get("thread_id")}
           for r in rows if (r.get("status") or "").strip().lower() in WAITING]
    print(json.dumps({"waiting_in_gmail": out}, indent=2))


def apply(args):
    header, rows = read_csv(args.tracker)
    _, events = read_csv(args.events)
    shutil.copyfile(args.tracker, os.path.join(os.path.dirname(args.tracker) or ".", "tracker.backup.csv"))
    by_thread = {}
    for r in rows:
        t = (r.get("thread_id") or "").strip()
        if t:
            by_thread[t] = r
    report = {"approved": [], "sent": [], "deleted": [], "unchanged": [], "unknown_threads": []}
    for e in events:
        t = (e.get("thread_id") or "").strip()
        event = (e.get("event") or "").strip().lower()
        date = (e.get("date") or "").strip() or args.today
        r = by_thread.get(t)
        if not r:
            report["unknown_threads"].append(t)
            continue
        k = kind_of(r, e.get("kind"))
        name = r.get("hospital")
        status = (r.get("status") or "").strip().lower()
        if event == "sent":
            col = "first_sent" if k == "first" else "followup_sent"
            if (r.get(col) or "").strip():
                report["unchanged"].append(name)
                continue
            r[col] = date
            if status not in {"replied", "skip"}:
                r["status"] = "sent" if k == "first" else "followed up"
            r["draft_id"] = ""
            report["sent"].append(f"{name} ({k})")
        elif event == "approved":
            target = "approved" if k == "first" else "followup approved"
            if status in {"drafted", "followup drafted"}:
                r["status"] = target
                report["approved"].append(f"{name} ({k})")
            else:
                report["unchanged"].append(name)
        elif event == "deleted":
            if status not in WAITING:
                report["unchanged"].append(name)
                continue
            note = f"{k} draft deleted in Gmail {date}"
            r["notes"] = "; ".join(x for x in [(r.get("notes") or "").strip(), note] if x)
            r["draft_id"] = ""
            # A deleted first email means "don't contact"; a deleted follow-up just ends the thread.
            r["status"] = "skip" if k == "first" else "sent"
            report["deleted"].append(f"{name} ({k})")
        else:
            sys.exit(f"Unknown event '{event}' for thread {t}: use approved, sent or deleted")
    write_csv(args.tracker, header, rows)
    print(json.dumps(report, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["pending", "apply"])
    p.add_argument("--folder", default=".", help="The user's job search folder (default: current folder)")
    p.add_argument("--today", default=dt.date.today().isoformat(), help=argparse.SUPPRESS)
    args = p.parse_args()
    f = os.path.expanduser(args.folder)
    args.tracker = os.path.join(f, "tracker.csv")
    args.events = os.path.join(f, "data", "gmail_events.csv")
    for path in [args.tracker] + ([args.events] if args.step == "apply" else []):
        if not os.path.exists(path):
            sys.exit(f"Missing {path}.")
    {"pending": pending, "apply": apply}[args.step](args)


if __name__ == "__main__":
    main()
