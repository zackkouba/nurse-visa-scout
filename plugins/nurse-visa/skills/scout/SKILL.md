---
name: scout
description: Finds US hospitals likely to sponsor a visa (H-1B or EB-3 green card) for a new-grad international RN on OPT, with open new-grad and ICU roles, recruiter contacts and apply links, and saves them to tracker.csv in the user's "Nurse Job Search" folder. Use when the user says "run Scout", "find hospitals", "find sponsoring hospitals in <city>", "search nationwide", or asks which hospitals sponsor nurses.
---

# Scout

Scout turns a list of cities into a ranked list of hospitals. For each one it finds a sponsorship score with the evidence behind it, open roles with apply links, and a contact. It saves everything to the user's `tracker.csv` and shows a short ranked report.

Scout only researches. It never sends email and never creates Gmail drafts.

## Background Claude should know

The user is a recent US nursing graduate on F-1 OPT who needs an employer to file a visa before OPT ends. Nursing is not a STEM field, so there is usually no 24-month OPT extension and the clock is about 12 months.

- **EB-3 green card** is the main path for staff RNs. Nursing is on Schedule A, so hospitals skip the labor market test. This also means nurse green-card sponsorship mostly does **not** show up in public PERM data, so job-post wording and program pages are the main evidence.
- **H-1B** is possible for some RN roles, especially ICU or other roles where the employer requires a BSN. Public DOL data shows these filings well, but there are few of them: only about 400 RN H-1B filings nationwide in fiscal year 2026.
- **Cap-exempt employers** (nonprofit hospitals affiliated with a university, and university hospitals themselves) can file H-1B any time of year without the lottery. Flag them.

## Step 0: Read the user's folder

1. Find the connected "Nurse Job Search" folder and read `profile.md`. If it is missing, tell the user to say "set me up" first (the Setup skill) and stop.
2. Read `tracker.csv` if it exists. If not, copy the header-only `tracker.csv` from this plugin's `examples/` folder.
3. Decide the cities: whatever the user named in this request wins, then `target_cities` from the profile, then the defaults Minneapolis, Chicago, Indianapolis, Boston, Denver. "Nationwide" is allowed. Use `max_results_per_city` from the profile (default 10).
4. Tell the user in one line what you are about to search, then go.

## Step 1: H-1B filings for nurses (script)

This skill's folder has `scripts/h1b_rn_sponsors.py`. It uses only the Python standard library. It reads DOL H-1B disclosure files, keeps Registered Nurse filings (SOC 29-1141), and summarizes them by employer and metro area.

Use the three most recent full fiscal years (each Q4 file covers the whole year):

- FY2026: `https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q4.xlsx`
- FY2025: `https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx`
- FY2024: `https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2024_Q4.xlsx`

If a newer file exists on https://www.dol.gov/agencies/eta/foreign-labor/performance (under "LCA Programs"), use it in place of the oldest. Each file is about 80 MB and is cached in the user's `data/` folder, so only the first run downloads it.

Run it from the user's folder, for example:

```bash
python3 "<this skill's folder>/scripts/h1b_rn_sponsors.py" \
  --metro Minneapolis --metro Chicago --metro Indianapolis --metro Boston --metro Denver \
  --file https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q4.xlsx \
  --file https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx \
  --file https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2024_Q4.xlsx \
  --cache data --out data/h1b_rn_filings.csv
```

- `--list-metros` shows the metro areas it knows (the five defaults, with their suburbs). For any other city use `--city "Rochester,MN"` (repeatable), for a whole state `--state TX`, or `--nationwide`.
- It takes about 25 seconds per file. Output columns: metro, employer, rn_filings, certified, denied, withdrawn, latest_decision, worksite_cities, sample_job_titles, median_annual_wage.
- If Python or the download is not available, skip the script and say so in the report. Use web search for "<hospital> H-1B registered nurse" instead, and treat what you find as weaker evidence.

Staffing agencies (names like "Caregigs", "Nurse Staffing", "Healthcare Staffing") show up in this data. Leave them out of the hospital list unless the profile says `include_staffing_agencies: yes`; mention how many there were in one line of the report.

## Step 2: Build the hospital list

For each city, combine:

1. Hospitals and health systems from the script output (match the employer name to the hospital; one system can cover several hospitals).
2. The largest hospitals in the metro area found by web search: academic medical centers, the big health systems, children's hospitals, and VA medical centers (the VA generally requires US citizenship for RN roles, so mark VA hospitals Low and say why).

Aim for `max_results_per_city` hospitals per city, favoring places with sponsorship evidence. Use one row per hospital, not per system, when the hospitals hire separately; otherwise one row for the system with the main city.

## Step 3: Score sponsorship

For each hospital, look for evidence and keep the link for every claim. Search the hospital's own site and job posts first, then the web.

| Score | When |
| --- | --- |
| High | Certified RN H-1B filings in the last 3 years at this employer in this metro, **or** the hospital's own site or a current RN job post says it sponsors visas or green cards, **or** it runs an international nurse program |
| Medium | Likely cap-exempt (nonprofit and university-affiliated) with H-1B filings for other clinical roles, **or** credible reports (news, nurse forums) of sponsoring RNs, **or** partners with an international nurse recruiter |
| Low | Job posts say "unable to sponsor" or "must be authorized to work without sponsorship", or it is a VA or other federal hospital |
| Unknown | Nothing found either way |

Write the evidence in plain words with links, for example: `6 certified RN H-1B filings FY24-26 (DOL); "visa sponsorship available" on ICU RN post 2026-11-30 (link)`. Set `cap_exempt_likely` to yes, no or unknown, and `intl_program` to yes or no with the link.

## Step 4: Find openings

Search each hospital's careers site for roles posted in the last 14 days that fit a new-grad or first-year RN: "new grad RN", "nurse residency", "RN I", "Registered Nurse" in ICU or the user's `specialty_interests`. Many hospitals use Workday or similar job sites whose search pages can be read directly; if a site will not load, fall back to web search results. Indeed and LinkedIn block reading, so use them only through search results.

Record the number of fitting roles in `open_roles`, and the best one in `top_role_title`, `top_role_link` (the hospital's own apply link when there is one) and `top_role_posted`. Note in the evidence if a post mentions sponsorship either way.

## Step 5: Find a contact

1. Best: a named nurse recruiter, or an international nurse recruitment email, published on the hospital's own site or job post.
2. Next: a general talent acquisition or nurse recruitment address on the hospital's site.
3. Record `contact_source` (the page where you found it) and set `email_verified` to yes only when the exact address appears on that page.
4. Never guess an address from a name pattern unless the profile says `allow_guessed_emails: yes`. Even then, set `email_verified` to no.
5. No contact found: leave it blank and say so; do not invent one.

## Step 6: Save to the tracker

- Copy `tracker.csv` to `tracker.backup.csv` first.
- Match rows on hospital name plus city. Update research columns in place (score, evidence, roles, contact, `last_checked`). Set `date_found` only for new rows.
- Never change the outreach columns (`status` once it is past `ready`, `first_drafted`, `first_sent`, `followup_drafted`, `followup_sent`, `replied`) or the user's `notes`.
- `status` for new rows: `ready` if there is a contact email, otherwise `new`. Leave rows the user marked `skip` alone.
- Keep the header exactly as in `examples/tracker.csv`. Dates as `YYYY-MM-DD`. Quote any field that contains a comma.

## Step 7: Report in the chat

Keep it short and skimmable:

1. One line: how many hospitals were checked per city, how many are High, how many have a contact, how many have open roles.
2. Days left until `opt_end_date`.
3. One line on the green card line for their `country_of_birth`: look up the current EB-3 final action date for that country in the latest Visa Bulletin (travel.state.gov) and say roughly how far behind it is. Do not give advice beyond that.
4. A table per city, ranked High first then by H-1B filings: hospital, score, the one-line evidence, best open role with link, contact (or "none found").
5. Anything that failed (a careers site that would not load, the script not running) in one line each.
6. The next step: open `tracker.csv` in Excel or Numbers to see everything. Drafting emails comes in a later version.
7. End with: "This is a job search helper, not legal advice. Confirm your own visa case with an immigration attorney or your school's international student office."

## Rules

- Never send an email and never create Gmail drafts.
- Every score needs evidence with a link. Never invent a filing, a program, a role or an email address.
- Use only public pages. Do not log in to sites or get around blocks.
