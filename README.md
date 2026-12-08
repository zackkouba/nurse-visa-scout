# Nurse Visa Scout

A Claude plugin for new-grad international nurses on OPT. It finds US hospitals that are likely to sponsor a visa (an H-1B or an EB-3 green card), with open new-grad and ICU roles, recruiter contacts and apply links, and keeps everything in a spreadsheet in your own folder.

It runs in **Cowork in the Claude desktop app** and needs a paid Claude plan (Pro or above).

> This is a job search helper, not legal advice. Confirm your own visa case with an immigration attorney or your school's international student office.

## What's in this version (0.3)

| Skill | Say this | What it does |
| --- | --- | --- |
| Setup | "set me up" | A short interview that saves your profile and your own email templates in your folder |
| Scout | "run Scout" | Finds hospitals in your cities (or nationwide), scores how likely they are to sponsor, and lists openings, contacts and apply links in `tracker.csv` |
| Outreach | "draft my emails" | Writes one email per hospital from your template, with one personal line each, and saves them as Gmail drafts labeled `nurse-visa/queued`. It never sends |
| Send | "review my drafts", "send my approved emails now", "send me a test email" | Shows your drafts in one list to approve or edit, then sends only the approved ones, 30 seconds apart. Also catches the tracker up with anything you sent or deleted in Gmail yourself |

Outreach needs Claude's Gmail connector (Customize > Connectors in the Claude app). It caps drafts at 15 a day by default and never emails the same recruiter twice.

Try "send me a test email" first: it sends one filled-in email to your own address so you can see exactly what recruiters will get.

Coming later: sending approved drafts automatically at 7:48 AM on weekdays, 7-day follow-ups, and a daily run that finds what's new. Nothing will ever be emailed without you approving it first.

## Install (about 5 minutes)

1. Open the Claude desktop app and switch to **Cowork**.
2. Open **Customize**, then **Browse plugins**.
3. Under **Personal**, click **+** and choose **Add marketplace from GitHub**.
4. Enter `zackkouba/nurse-visa-scout` and install the **nurse-visa** plugin.
5. Make a folder called **Nurse Job Search** (Documents is a good spot) and connect it to a new Cowork task.
6. Say **"set me up"**.

Using Claude Code instead? One line installs it:

```bash
/plugin install nurse-visa --marketplace zackkouba/nurse-visa-scout
```

When setup is done, say **"run Scout"**, or name your own cities: "run Scout for Seattle and Portland" or "run Scout nationwide".

## What ends up in your folder

```
Nurse Job Search/
  profile.md              who you are, visa dates, target cities
  template.md             your first email, in your words
  followup-template.md    your two-line follow-up
  tracker.csv             one row per hospital (open it in Excel or Numbers)
  name_matches.csv        your answers to "are these the same hospital?"
  data/                   public H-1B data Scout downloads once and reuses
```

You can edit any of these by hand. Every skill reads them fresh each time.

## How Scout scores hospitals

- **High:** recent certified H-1B filings for registered nurses at that hospital, or its own site or job posts say it sponsors visas, or it runs an international nurse program.
- **Medium:** likely cap-exempt (a nonprofit tied to a university, so it can file H-1B any time of year), or credible reports of sponsoring nurses.
- **Low:** job posts say it can't sponsor, or it's a VA hospital.
- **Unknown:** nothing found either way.

Every score comes with the evidence and links behind it, so you can judge for yourself. Public data shows H-1B filings well but nurse green-card sponsorship poorly, so treat scores as a starting point.

H-1B numbers come from the US Department of Labor's [public disclosure data](https://www.dol.gov/agencies/eta/foreign-labor/performance), read by a small Python script in `plugins/nurse-visa/skills/scout/scripts/`.

## Repo layout

```
.claude-plugin/marketplace.json      makes this repo a plugin marketplace
plugins/nurse-visa/
  .claude-plugin/plugin.json
  skills/setup/SKILL.md
  skills/scout/SKILL.md
  skills/scout/scripts/h1b_rn_sponsors.py   H-1B filings for RNs by employer and metro
  skills/scout/scripts/metros.json          default cities and their suburbs
  skills/scout/scripts/tracker_upsert.py    saves Scout results without duplicate hospitals
  skills/outreach/SKILL.md
  skills/outreach/scripts/outreach.py       fills your template per hospital and records drafts
  skills/send/SKILL.md
  skills/send/scripts/sync_tracker.py       copies approved, sent and deleted emails from Gmail into the tracker
  examples/                                  profile, templates and tracker header
```

## Updating

When a new version is out, update the plugin from **Customize > Browse plugins** in Cowork. Your folder and files are never touched by an update.
