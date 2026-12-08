#!/usr/bin/env python3
"""Summarize H-1B filings for Registered Nurses by employer and metro area.

Reads one or more DOL OFLC LCA disclosure files (.xlsx or .csv), keeps rows for
Registered Nurses (SOC 29-1141), filters them to the requested metro areas or
states, and writes one row per employer and metro to a CSV.

Uses only the Python standard library, so it runs anywhere Python 3.8+ does.

Examples:
  python3 h1b_rn_sponsors.py --metro Minneapolis --metro Chicago \
      --file https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q4.xlsx \
      --cache "~/Nurse Job Search/data" --out "~/Nurse Job Search/data/h1b_rn.csv"

  python3 h1b_rn_sponsors.py --nationwide --file LCA_FY2026_Q4.xlsx --out out.csv

  python3 h1b_rn_sponsors.py --list-metros
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
METROS_FILE = os.path.join(HERE, "metros.json")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
RN_SOC = "29-1141"

STATE_ABBR = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
    "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC",
    "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL",
    "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA",
    "MAINE": "ME", "MARYLAND": "MD", "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN",
    "MISSISSIPPI": "MS", "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY",
    "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR",
    "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD",
    "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
    "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
    "PUERTO RICO": "PR", "GUAM": "GU", "VIRGIN ISLANDS": "VI",
}

ANNUAL_FACTOR = {"YEAR": 1, "MONTH": 12, "BI-WEEKLY": 26, "WEEK": 52, "HOUR": 2080}

OUT_FIELDS = [
    "metro", "employer", "employer_city", "employer_state", "naics_code",
    "rn_filings", "certified", "denied", "withdrawn", "latest_decision",
    "worksite_cities", "sample_job_titles", "median_annual_wage", "source_files",
]


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip()).upper()


def state_code(s):
    s = norm(s)
    return STATE_ABBR.get(s, s)


def col_letters(ref):
    m = re.match(r"[A-Z]+", ref or "")
    return m.group(0) if m else ""


def excel_date(v):
    """DOL dates come either as text (YYYY-MM-DD or M/D/YYYY) or as Excel serials."""
    v = (v or "").strip()
    if not v:
        return ""
    try:
        n = float(v)
        if 20000 < n < 80000:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=int(n))).isoformat()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(v[:19], fmt).date().isoformat()
        except ValueError:
            continue
    return v


def iter_xlsx_rows(path):
    """Yield each row of the first worksheet as a dict keyed by header name."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        strings = []
        if "xl/sharedStrings.xml" in names:
            with z.open("xl/sharedStrings.xml") as f:
                for _, el in ET.iterparse(f):
                    if el.tag == NS + "si":
                        strings.append("".join(t.text or "" for t in el.iter(NS + "t")))
                        el.clear()

        sheet = "xl/worksheets/sheet1.xml"
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            wb = ET.parse(z.open("xl/workbook.xml")).getroot()
            first = wb.find(f"{NS}sheets/{NS}sheet")
            rid = first.get(REL_NS + "id") if first is not None else None
            rels = ET.parse(z.open("xl/_rels/workbook.xml.rels")).getroot()
            for r in rels:
                if r.get("Id") == rid:
                    target = r.get("Target").lstrip("/")
                    sheet = target if target.startswith("xl/") else "xl/" + target
        header = None
        with z.open(sheet) as f:
            for _, el in ET.iterparse(f):
                if el.tag != NS + "row":
                    continue
                cells = {}
                for c in el.findall(NS + "c"):
                    t = c.get("t")
                    if t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(NS + "t"))
                    else:
                        v = c.find(NS + "v")
                        val = v.text if v is not None and v.text is not None else ""
                        if t == "s" and val:
                            val = strings[int(val)]
                    cells[col_letters(c.get("r"))] = val
                el.clear()
                if header is None:
                    header = {k: norm(v) for k, v in cells.items()}
                    continue
                yield {header[k]: v for k, v in cells.items() if k in header}


def iter_csv_rows(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        for row in csv.DictReader(f):
            yield {norm(k): v for k, v in row.items() if k}


def fetch(src, cache):
    if not re.match(r"https?://", src):
        return os.path.expanduser(src)
    os.makedirs(cache, exist_ok=True)
    dest = os.path.join(cache, os.path.basename(src.split("?")[0]))
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"Using cached {dest}", file=sys.stderr)
        return dest
    print(f"Downloading {src} ...", file=sys.stderr)
    part = dest + ".part"
    # Prefer curl when it is installed: dol.gov serves it reliably.
    if shutil.which("curl"):
        done = subprocess.run(["curl", "-sSfL", "-o", part, src]).returncode == 0
    else:
        try:
            with urllib.request.urlopen(src) as r, open(part, "wb") as out:
                shutil.copyfileobj(r, out, 1 << 20)
            done = True
        except OSError as e:
            print(f"  {e}", file=sys.stderr)
            done = False
    if not done or not zipfile.is_zipfile(part) and not src.lower().endswith(".csv"):
        if os.path.exists(part):
            os.remove(part)
        raise RuntimeError(f"Could not download {src}. Download it by hand into {cache} and pass the local path.")
    os.replace(part, dest)
    return dest


def load_metros():
    with open(METROS_FILE, encoding="utf-8") as f:
        return json.load(f)


def build_matchers(args):
    """Return a list of (metro_label, state_code, set_of_cities or None)."""
    metros = load_metros()
    lookup = {norm(k): (k, v) for k, v in metros.items()}
    matchers = []
    for name in args.metro or []:
        key = norm(name)
        if key not in lookup:
            sys.exit(f"Unknown metro '{name}'. Use --list-metros, or pass --city 'City,ST' instead.")
        label, m = lookup[key]
        for st, cities in m.items():
            matchers.append((label, state_code(st), {norm(c) for c in cities}))
    for item in args.city or []:
        if "," not in item:
            sys.exit(f"--city needs 'City,ST' (got '{item}')")
        city, st = item.rsplit(",", 1)
        matchers.append((city.strip().title(), state_code(st), {norm(city)}))
    for st in args.state or []:
        matchers.append((state_code(st), state_code(st), None))
    return matchers


def match(matchers, city, st, nationwide):
    if nationwide:
        return f"{city.title()}, {st}"
    for label, mst, cities in matchers:
        if st == mst and (cities is None or city in cities):
            return label
    return None


def annual(wage, unit):
    try:
        w = float(re.sub(r"[^0-9.]", "", wage or ""))
    except ValueError:
        return None
    f = ANNUAL_FACTOR.get(norm(unit))
    if not w or not f:
        return None
    a = w * f
    return a if 20000 <= a <= 400000 else None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--file", action="append", default=[], help="LCA disclosure .xlsx/.csv path or URL (repeatable)")
    p.add_argument("--metro", action="append", help="Metro name from metros.json (repeatable)")
    p.add_argument("--city", action="append", help="Extra city as 'City,ST' (repeatable)")
    p.add_argument("--state", action="append", help="Whole state, e.g. MN (repeatable)")
    p.add_argument("--nationwide", action="store_true", help="Keep every US worksite")
    p.add_argument("--cache", default="data", help="Folder for downloaded files (default: ./data)")
    p.add_argument("--out", default="-", help="Output CSV path, or - for stdout")
    p.add_argument("--list-metros", action="store_true", help="Print the metros this script knows and exit")
    args = p.parse_args()

    if args.list_metros:
        for k, v in load_metros().items():
            print(f"{k}: " + "; ".join(f"{st} ({len(c)} cities)" for st, c in v.items()))
        return
    if not args.file:
        p.error("give at least one --file")
    matchers = build_matchers(args)
    if not matchers and not args.nationwide:
        p.error("give --metro, --city, --state or --nationwide")

    groups = defaultdict(lambda: {
        "rn_filings": 0, "certified": 0, "denied": 0, "withdrawn": 0, "latest_decision": "",
        "worksite_cities": set(), "titles": defaultdict(int), "wages": [], "files": set(),
        "employer": "", "employer_city": "", "employer_state": "", "naics_code": "",
    })
    seen_cases = set()
    total = kept = 0

    failed = []
    for src in args.file:
        try:
            path = fetch(src, os.path.expanduser(args.cache))
        except RuntimeError as e:
            print(f"Skipping: {e}", file=sys.stderr)
            failed.append(src)
            continue
        rows = iter_csv_rows(path) if path.lower().endswith(".csv") else iter_xlsx_rows(path)
        fname = os.path.basename(path)
        for r in rows:
            total += 1
            if not (r.get("SOC_CODE") or "").strip().startswith(RN_SOC):
                continue
            visa = norm(r.get("VISA_CLASS"))
            if visa and visa != "H-1B":
                continue
            city, st = norm(r.get("WORKSITE_CITY")), state_code(r.get("WORKSITE_STATE"))
            metro = match(matchers, city, st, args.nationwide)
            if not metro:
                continue
            case = r.get("CASE_NUMBER")
            if case:
                if case in seen_cases:
                    continue
                seen_cases.add(case)
            kept += 1
            emp = norm(r.get("EMPLOYER_NAME"))
            g = groups[(metro, emp)]
            g["employer"] = emp
            g["employer_city"] = norm(r.get("EMPLOYER_CITY")).title()
            g["employer_state"] = state_code(r.get("EMPLOYER_STATE"))
            g["naics_code"] = (r.get("NAICS_CODE") or "").strip()
            g["rn_filings"] += 1
            status = norm(r.get("CASE_STATUS"))
            if status.startswith("CERTIFIED"):
                g["certified"] += 1
            elif status.startswith("DENIED"):
                g["denied"] += 1
            elif status.startswith("WITHDRAWN"):
                g["withdrawn"] += 1
            d = excel_date(r.get("DECISION_DATE"))
            if d > g["latest_decision"]:
                g["latest_decision"] = d
            g["worksite_cities"].add(city.title())
            g["titles"][(r.get("JOB_TITLE") or "").strip().title()] += 1
            w = annual(r.get("WAGE_RATE_OF_PAY_FROM"), r.get("WAGE_UNIT_OF_PAY"))
            if w:
                g["wages"].append(w)
            g["files"].add(fname)

    out_rows = []
    for (metro, _), g in groups.items():
        titles = sorted(g["titles"].items(), key=lambda kv: -kv[1])[:3]
        out_rows.append({
            "metro": metro,
            "employer": g["employer"].title(),
            "employer_city": g["employer_city"],
            "employer_state": g["employer_state"],
            "naics_code": g["naics_code"],
            "rn_filings": g["rn_filings"],
            "certified": g["certified"],
            "denied": g["denied"],
            "withdrawn": g["withdrawn"],
            "latest_decision": g["latest_decision"],
            "worksite_cities": "; ".join(sorted(g["worksite_cities"])),
            "sample_job_titles": "; ".join(t for t, _ in titles if t),
            "median_annual_wage": int(statistics.median(g["wages"])) if g["wages"] else "",
            "source_files": "; ".join(sorted(g["files"])),
        })
    out_rows.sort(key=lambda r: (r["metro"], -r["certified"], -r["rn_filings"]))

    fh = sys.stdout if args.out == "-" else open(os.path.expanduser(args.out), "w", newline="", encoding="utf-8")
    w = csv.DictWriter(fh, fieldnames=OUT_FIELDS)
    w.writeheader()
    w.writerows(out_rows)
    if fh is not sys.stdout:
        fh.close()
    print(f"Read {total} filings, kept {kept} RN filings in scope, {len(out_rows)} employers.", file=sys.stderr)
    if failed:
        print(f"WARNING: {len(failed)} file(s) could not be read: " + ", ".join(failed), file=sys.stderr)
        if len(failed) == len(args.file):
            sys.exit(2)


if __name__ == "__main__":
    main()
