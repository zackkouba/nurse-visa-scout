# Nurse Visa Scout

A Claude plugin for new-grad international nurses on OPT. It finds US hospitals that are likely to sponsor a visa (an H-1B or an EB-3 green card), with open new-grad and ICU roles, recruiter contacts and apply links, and keeps everything in a spreadsheet in your own folder.

It runs in **Cowork in the Claude desktop app** and needs a paid Claude plan (Pro or above).

> This is a job search helper, not legal advice. Confirm your own visa case with an immigration attorney or your school's international student office.

## What's in this version (0.4)

| Skill | What it does | Can it email anyone? |
| --- | --- | --- |
| Setup | A short interview that saves your profile and your own email templates in your folder | No |
| Scout | Finds hospitals in your cities (or nationwide), scores how likely they are to sponsor, and lists openings, contacts and apply links in `tracker.csv` | No, research only |
| Outreach | Writes one email per hospital from your template, with one personal line each, and saves them as Gmail drafts labeled `nurse-visa/queued` | No, drafts only |
| Send | Shows your drafts in one list to approve or edit, then sends only the approved ones, 30 seconds apart, after you confirm. Optionally, a scheduled task can send them at 7:48 AM on weekdays instead | Yes, only drafts you approved |

Outreach and Send need Claude's Gmail connector (Customize > Connectors in the Claude app). Outreach caps drafts at 15 a day by default and never emails the same recruiter twice.

Coming later: 7-day follow-ups, and a daily run that finds what's new. Nothing will ever be emailed without you approving it first.

## What you can say

You don't need exact wording; these are just examples that work.

**Setup**
- "set me up": the first-time interview
- "set me up for practice": a practice folder where every email goes only to you (see [How to test](#how-to-test))
- "update my profile", "change my email template", "change my target cities"

**Scout**
- "run Scout": searches your saved cities
- "run Scout for Seattle and Portland", "run Scout nationwide": any cities, just this once
- "find sponsoring hospitals in Denver", "which hospitals near Boston sponsor nurses?"
- When Scout asks whether two names are the same hospital: "yes, same hospital" or "no, those are different"

**Outreach**
- "draft my emails" (or "run Outreach", "email the hospitals Scout found"): makes Gmail drafts, never sends

**Send**
- "review my drafts": see every draft in one list, approve all, some ("all except 3 and 7") or none, or ask for edits
- "send my approved emails now": sends only what you approved, after one last confirmation
- "send me a test email": one filled-in email to your own address, so you see exactly what recruiters get
- "sync my tracker": updates the tracker with anything you sent or deleted yourself in Gmail

**Optional: scheduling.** Everything above works by asking. If you'd rather not remember to send:
- "set up my morning send": creates a Cowork scheduled task that sends your approved drafts at 7:48 AM on weekdays, even with your laptop closed
- "turn off my morning send": pause or delete it under Scheduled in Cowork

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

When setup is done, say **"run Scout"**. See [What you can say](#what-you-can-say) for everything else, and [How to test](#how-to-test) to try it all safely first.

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

## How to test

Nothing here can reach a real hospital or recruiter.

**1. Practice mode (recommended first).** Try the whole flow with made-up hospitals:

1. Make a second folder called **Nurse Job Search Practice** and connect it to a new Cowork task.
2. Say **"set me up for practice"**. It asks for your name and the address to receive practice emails, turns on practice mode in that folder's `profile.md` (`test_mode: yes`), and loads three fake hospitals with `example.com` addresses.
3. Say **"draft my emails"**. Every draft is addressed to you, has `[TEST]` in the subject, and starts with a line naming who it would have gone to.
4. Say **"review my drafts"**, approve them, then **"send my approved emails now"**. They arrive in your own inbox.
5. Optional: **"run Scout for Denver"** in the practice folder to see real research land in the practice tracker. Those hospitals' drafts still only go to you.
6. Optional: **"set up my morning send"** in the practice folder. It creates a separate "Nurse Visa PRACTICE send" task that only sends `[TEST]` drafts to your own address. Approve a practice draft in the evening and check it arrives at 7:48 the next weekday morning. Delete the practice task when you're done.

In practice mode Outreach puts only your address on drafts, and Send refuses to send anything addressed to someone else, even if it was approved.

**2. A test email from your real folder.** Say **"send me a test email"**. It fills your real template with stand-in details and sends it only to your own address. Your tracker is not touched.

**3. Scout on its own.** Scout never emails anyone, so running it is always safe. Start small: "run Scout for Chicago, 3 hospitals".

**4. Script tests (for whoever edits the code).** No network, Gmail or email involved:

```bash
python3 tests/run_tests.py
```

```bash
claude plugin validate .
```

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
  skills/send/scripts/scheduled_prompt.py   writes the 7:48 AM scheduled task's instructions from your profile
  examples/                                  profile, templates and tracker header
  examples/practice/tracker.csv              three fake hospitals for practice mode
tests/run_tests.py                         offline tests for the scripts
```

## Updating

When a new version is out, update the plugin from **Customize > Browse plugins** in Cowork. Your folder and files are never touched by an update.
