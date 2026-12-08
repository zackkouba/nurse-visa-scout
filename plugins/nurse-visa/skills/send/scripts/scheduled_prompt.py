#!/usr/bin/env python3
"""Write the instructions for the user's 7:48 AM scheduled send task.

The scheduled task runs in the cloud with only the Gmail connector: it cannot
read the user's folder. So everything it needs (the user's own address, the
daily cap, practice mode) is written into its instructions here, from
profile.md, and the user pastes them into the task (or Claude creates the task
with them).

Run from the user's "Nurse Job Search" folder:
  python3 scheduled_prompt.py            # prints the task name, schedule and instructions
  python3 scheduled_prompt.py --json     # the same as JSON
"""

import argparse
import json
import os
import re
import sys

REAL = """You are running the user's scheduled Nurse Visa send. Nobody is watching this run, so follow these rules exactly and do nothing else.

Goal: send the Gmail drafts the user already approved, then stop.

1. Call list_labels and find the label IDs for nurse-visa/approved, nurse-visa/queued and nurse-visa/sent. If nurse-visa/approved does not exist, report "Nothing approved" and stop.
2. Call list_drafts with query "label:nurse-visa-approved" and view DRAFT_VIEW_FULL. Page through nextPageToken. If there are none, report "Nothing approved" and stop.
3. Hold back (do not send) any draft that:
   - has more than one recipient, or any cc or bcc;
   - is addressed to {own} (the user's own address; test emails are only sent when the user asks in chat);
   - has a subject starting with "[TEST]".
4. Of the drafts left, send at most {cap}, oldest first. Leave the rest approved for the next weekday.
5. Send each one with send_message using only its draftId. After each send:
   - add the nurse-visa/sent label to the sent message with label_message, and remove nurse-visa/approved and nurse-visa/queued with unlabel_message;
   - wait about 30 seconds before the next one.
   If a send fails, stop and report it. Do not retry.
6. Never use reply or forward, never create, edit or delete drafts, never change recipients, and never send anything not labeled nurse-visa/approved.
7. Finish with a short report: how many were sent and to whom, and anything held back with the reason."""

PRACTICE = """You are running the user's scheduled Nurse Visa send in PRACTICE MODE. Nobody is watching this run, so follow these rules exactly and do nothing else.

Goal: send approved practice drafts, which must go only to {test_to}, then stop.

1. Call list_labels and find the label IDs for nurse-visa/approved, nurse-visa/queued and nurse-visa/sent. If nurse-visa/approved does not exist, report "Nothing approved" and stop.
2. Call list_drafts with query "label:nurse-visa-approved" and view DRAFT_VIEW_FULL. Page through nextPageToken. If there are none, report "Nothing approved" and stop.
3. Send ONLY drafts whose single recipient is exactly {test_to}, with no cc or bcc, and whose subject starts with "[TEST]". Hold back every other draft, even though it is approved, and do not touch its labels.
4. Send at most {cap}, oldest first.
5. Send each one with send_message using only its draftId. After each send:
   - add the nurse-visa/sent label to the sent message with label_message, and remove nurse-visa/approved and nurse-visa/queued with unlabel_message;
   - wait about 30 seconds before the next one.
   If a send fails, stop and report it. Do not retry.
6. Never use reply or forward, never create, edit or delete drafts, and never change recipients.
7. Finish with a short report: how many practice emails were sent, and how many drafts were held back."""


def read_profile(path):
    prof = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*-\s*([a-z_]+)\s*:\s*(.*)$", line)
            if m:
                prof[m.group(1)] = m.group(2).strip()
    return prof


def build(prof):
    cap = int(re.sub(r"\D", "", prof.get("daily_email_cap", "") or "") or 15)
    own = (prof.get("my_email") or "").strip()
    practice = prof.get("test_mode", "").strip().lower() in {"yes", "y", "true", "1"}
    time = (prof.get("send_time") or "7:48 AM").strip()
    if practice:
        test_to = (prof.get("test_recipient") or own).strip()
        if "@" not in test_to:
            sys.exit("Practice mode is on but profile.md has no test_recipient or my_email.")
        return {"name": "Nurse Visa PRACTICE send", "frequency": "On weekdays", "time": time,
                "folder": "none (leave it empty so the task runs in the cloud)",
                "practice_mode": True, "instructions": PRACTICE.format(test_to=test_to, cap=cap)}
    if "@" not in own:
        sys.exit("profile.md needs my_email (the Gmail address you send from).")
    return {"name": "Nurse Visa 7:48 AM send", "frequency": "On weekdays", "time": time,
            "folder": "none (leave it empty so the task runs in the cloud)",
            "practice_mode": False, "instructions": REAL.format(own=own, cap=cap)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--folder", default=".", help="The user's job search folder (default: current folder)")
    p.add_argument("--json", action="store_true", help="Print JSON instead of text")
    args = p.parse_args()
    path = os.path.join(os.path.expanduser(args.folder), "profile.md")
    if not os.path.exists(path):
        sys.exit(f"Missing {path}. Run Setup first.")
    task = build(read_profile(path))
    if args.json:
        print(json.dumps(task, indent=2))
        return
    print(f"Name: {task['name']}\nFrequency: {task['frequency']}\nTime: {task['time']}\n"
          f"Folder: {task['folder']}\n\nInstructions:\n\n{task['instructions']}")


if __name__ == "__main__":
    main()
