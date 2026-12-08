#!/usr/bin/env python3
"""Merge Scout's new findings into tracker.csv without creating duplicate hospitals.

Scout writes what it found this run to a CSV with the same columns as the
tracker (only the research columns need values). This script then:

  1. Backs up tracker.csv to tracker.backup.csv.
  2. Merges any duplicates already in the tracker (for example the same
     hospital under two spellings).
  3. Matches each new finding to an existing row by state, city and a loose
     comparison of the hospital name, and updates that row in place.
     Unmatched findings are added as new rows.
  4. Never changes the outreach columns or the user's notes.

Names that look alike but are not close enough to merge safely are listed as
"possible duplicates" for the user to decide. Then either merge them with
--merge, or record that they are different with --not-duplicate. Both answers
are saved in name_matches.csv next to the tracker, so the question is never
asked again and a merged name keeps landing on the right row.

Uses only the Python standard library.

Examples:
  python3 tracker_upsert.py --tracker tracker.csv --updates data/scout_results.csv
  python3 tracker_upsert.py --tracker tracker.csv --dedupe-only
  python3 tracker_upsert.py --tracker tracker.csv --merge "Lurie Children's Hospital" \
      --into "Ann & Robert H. Lurie Children's Hospital of Chicago"
  python3 tracker_upsert.py --tracker tracker.csv --not-duplicate \
      "Indiana University Health Methodist Hospital" "Indiana University Health University Hospital"
"""

import argparse
import csv
import datetime as dt
import difflib
import json
import os
import re
import shutil
import sys

COLUMNS = [
    "hospital", "system", "city", "state", "score", "score_evidence", "h1b_rn_filings",
    "cap_exempt_likely", "intl_program", "careers_url", "open_roles", "top_role_title",
    "top_role_link", "top_role_posted", "contact_name", "contact_email", "contact_source",
    "email_verified", "date_found", "last_checked", "status", "first_drafted", "first_sent",
    "followup_drafted", "followup_sent", "replied", "draft_id", "thread_id", "notes",
]
RESEARCH = [
    "system", "score", "score_evidence", "h1b_rn_filings", "cap_exempt_likely", "intl_program",
    "careers_url", "open_roles", "top_role_title", "top_role_link", "top_role_posted",
    "contact_name", "contact_email", "contact_source", "email_verified",
]
OUTREACH = ["first_drafted", "first_sent", "followup_drafted", "followup_sent", "replied",
            "draft_id", "thread_id"]
EARLY_STATUS = {"", "new", "ready"}

SAME = 0.90      # at or above: the same hospital
MAYBE = 0.75     # between MAYBE and SAME: ask the user

# Words that say nothing about which hospital it is.
FILLER = {
    "the", "of", "and", "at", "inc", "llc", "corp", "corporation", "co", "company", "foundation",
    "dba", "a", "an", "nfp", "pc", "ltd",
}
# Spellings that mean the same thing.
SYNONYMS = {
    "saint": "st", "st": "st", "ste": "st", "mt": "mount", "ft": "fort",
    "ctr": "center", "centre": "center", "med": "medical", "hosp": "hospital",
    "univ": "university", "u": "university", "hlth": "health", "sys": "system",
    "healthcare": "health", "hospitals": "hospital", "centers": "center", "systems": "system",
    "childrens": "children", "children's": "children",
}
# Generic words dropped only when comparing what is left ("core" name).
GENERIC = {"hospital", "medical", "center", "health", "system", "clinic", "campus", "medicine"}


def tokens(name):
    s = (name or "").lower().replace("&", " and ").replace("'", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    out = []
    for t in s.split():
        t = SYNONYMS.get(t, t)
        if t not in FILLER:
            out.append(t)
    return out


def core(name):
    t = tokens(name)
    c = [x for x in t if x not in GENERIC]
    return c or t


def norm_place(s):
    t = tokens(s)
    return " ".join(t)


def similarity(a, b):
    """0..1 score for how likely two hospital names are the same place."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    ca, cb = core(a), core(b)
    if ca == cb:
        return 0.95
    sa, sb = set(ca), set(cb)
    jaccard = len(sa & sb) / len(sa | sb)
    ratio = difflib.SequenceMatcher(None, " ".join(ca), " ".join(cb)).ratio()
    score = max(jaccard, ratio * 0.95)
    # One core name fully inside the other ("Lurie Children's" vs "Ann & Robert
    # H. Lurie Children's"). Often the same place, but "Indiana University
    # Health" vs "Indiana University Health Methodist" is not, so ask the user.
    if (sa <= sb or sb <= sa) and len(sa & sb) >= 2:
        score = max(score, 0.8)
    return score


def same_place(a, b):
    return (a.get("state", "").strip().upper() == b.get("state", "").strip().upper()
            and norm_place(a.get("city")) == norm_place(b.get("city")))


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), [dict(row) for row in r]


def progress(row):
    return sum(1 for c in OUTREACH if (row.get(c) or "").strip())


def merge_rows(keep, other):
    """Fold `other` into `keep` (the row with more outreach progress wins)."""
    for c, v in other.items():
        v = (v or "").strip()
        if not v or c == "hospital":
            continue
        if c == "notes":
            if v not in (keep.get("notes") or ""):
                keep["notes"] = "; ".join(x for x in [(keep.get("notes") or "").strip(), v] if x)
        elif c == "date_found":
            if not keep.get(c) or v < keep[c]:
                keep[c] = v
        elif c == "last_checked":
            if v > (keep.get(c) or ""):
                keep[c] = v
        elif not (keep.get(c) or "").strip():
            keep[c] = v


def best_match(rows, item, distinct):
    best, best_score = None, 0.0
    for i, r in enumerate(rows):
        if not same_place(r, item):
            continue
        if pair_key(r.get("hospital"), item.get("hospital")) in distinct:
            continue
        s = similarity(r.get("hospital"), item.get("hospital"))
        if s > best_score:
            best, best_score = i, s
    return best, best_score


def key(name):
    return " ".join(tokens(name))


def pair_key(a, b):
    return tuple(sorted([key(a), key(b)]))


def load_matches(path):
    """Return (distinct pairs, alias -> canonical name) from the user's answers."""
    distinct, alias = set(), {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                a, b = (r.get("name_a") or "").strip(), (r.get("name_b") or "").strip()
                if not a or not b:
                    continue
                if (r.get("same") or "").strip().lower() == "yes":
                    alias[key(a)] = b
                else:
                    distinct.add(pair_key(a, b))
    return distinct, alias


def save_match(path, a, b, same):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["name_a", "name_b", "same"])
        w.writerow([a, b, "yes" if same else "no"])


def find_row(rows, name):
    hits = [i for i, r in enumerate(rows) if r.get("hospital", "").strip().lower() == name.strip().lower()]
    if len(hits) != 1:
        sys.exit(f"Expected exactly one tracker row named '{name}', found {len(hits)}.")
    return hits[0]


def dedupe(rows, report, distinct):
    i = 0
    while i < len(rows):
        j = i + 1
        while j < len(rows):
            a, b = rows[i], rows[j]
            if same_place(a, b):
                s = similarity(a.get("hospital"), b.get("hospital"))
                if s >= SAME:
                    keep, drop = (a, b) if progress(a) >= progress(b) else (b, a)
                    merge_rows(keep, drop)
                    rows[i] = keep
                    del rows[j]
                    report["merged_duplicates"].append(f"{drop['hospital']} -> {keep['hospital']} ({keep.get('city')})")
                    continue
                if s >= MAYBE and pair_key(a["hospital"], b["hospital"]) not in distinct:
                    report["possible_duplicates"].append(
                        f"{a['hospital']} / {b['hospital']} ({a.get('city')}, {a.get('state')})")
            j += 1
        i += 1


def apply_update(row, item, today):
    for c in RESEARCH:
        v = (item.get(c) or "").strip()
        if v:
            row[c] = v
    row["last_checked"] = today
    if (row.get("status") or "").strip().lower() in EARLY_STATUS:
        row["status"] = "ready" if (row.get("contact_email") or "").strip() else "new"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tracker", required=True, help="Path to tracker.csv (created if missing)")
    p.add_argument("--updates", help="CSV of this run's findings, same column names as the tracker")
    p.add_argument("--dedupe-only", action="store_true", help="Only merge duplicates already in the tracker")
    p.add_argument("--merge", metavar="NAME", help="Merge the row with this hospital name ...")
    p.add_argument("--into", metavar="NAME", help="... into the row with this name (its name is kept)")
    p.add_argument("--not-duplicate", nargs=2, metavar=("NAME_A", "NAME_B"),
                   help="Record that two rows are different hospitals, so they are never flagged again")
    p.add_argument("--today", default=dt.date.today().isoformat(), help=argparse.SUPPRESS)
    args = p.parse_args()
    if bool(args.merge) != bool(args.into):
        p.error("--merge and --into go together")
    if not (args.updates or args.dedupe_only or args.merge or args.not_duplicate):
        p.error("give --updates, --dedupe-only, --merge/--into or --not-duplicate")

    tracker = os.path.expanduser(args.tracker)
    header, rows = (read_csv(tracker) if os.path.exists(tracker) else (list(COLUMNS), []))
    header = header + [c for c in COLUMNS if c not in header]
    if os.path.exists(tracker):
        shutil.copyfile(tracker, os.path.join(os.path.dirname(tracker) or ".", "tracker.backup.csv"))

    matches_file = os.path.join(os.path.dirname(tracker) or ".", "name_matches.csv")
    if args.not_duplicate:
        save_match(matches_file, *args.not_duplicate, same=False)

    report = {"added": [], "updated": [], "merged_duplicates": [], "possible_duplicates": [], "skipped": []}
    if args.merge:
        src, dst = find_row(rows, args.merge), find_row(rows, args.into)
        if src == dst:
            sys.exit("--merge and --into name the same row")
        merge_rows(rows[dst], rows[src])
        save_match(matches_file, rows[src]["hospital"], rows[dst]["hospital"], same=True)
        report["merged_duplicates"].append(f"{rows[src]['hospital']} -> {rows[dst]['hospital']} (you asked)")
        del rows[src]
    distinct, alias = load_matches(matches_file)
    dedupe(rows, report, distinct)

    if args.updates:
        _, items = read_csv(os.path.expanduser(args.updates))
        for item in items:
            name = (item.get("hospital") or "").strip()
            if not name or not (item.get("city") or "").strip():
                report["skipped"].append(name or "(row with no hospital name)")
                continue
            if key(name) in alias:
                item = dict(item, hospital=alias[key(name)])
            idx, score = best_match(rows, item, distinct)
            if idx is not None and score >= SAME:
                row = rows[idx]
                if (row.get("status") or "").strip().lower() == "skip":
                    row["last_checked"] = args.today
                    report["skipped"].append(f"{row['hospital']} (you marked it skip)")
                    continue
                apply_update(row, item, args.today)
                report["updated"].append(row["hospital"] if row["hospital"] == name
                                         else f"{row['hospital']} (found as {name})")
                continue
            if idx is not None and score >= MAYBE:
                report["possible_duplicates"].append(
                    f"{rows[idx]['hospital']} / {name} ({item.get('city')}, {item.get('state')})")
            row = {c: "" for c in header}
            for c in ("hospital", "city", "state"):
                row[c] = (item.get(c) or "").strip()
            row["date_found"] = args.today
            apply_update(row, item, args.today)
            rows.append(row)
            report["added"].append(name)

    tmp = tracker + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in header})
    os.replace(tmp, tracker)

    report["total_rows"] = len(rows)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    sys.exit(main())
