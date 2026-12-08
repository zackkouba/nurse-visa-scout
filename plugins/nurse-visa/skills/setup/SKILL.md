---
name: setup
description: One-time setup for the Nurse Visa Scout job search, or a practice setup that only ever emails the user. Use when the user says "set me up", "set me up for practice", "practice mode", "set up nurse visa scout", "update my profile", "change my email template" or "change my target cities", or when another Nurse Visa skill finds no profile.md in the user's folder. Interviews the user and writes profile.md, template.md, followup-template.md and tracker.csv into their "Nurse Job Search" folder.
---

# Setup

Setup is a short, friendly interview. It saves everything about the user as files in their own folder, so the skills themselves hold nothing personal and every friend gets their own version. Plan on about 15 minutes.

The files Setup writes, all in the user's job search folder:

| File | What it holds |
| --- | --- |
| `profile.md` | Who they are, their visa dates and their search settings |
| `template.md` | Their first-email template, in their own words |
| `followup-template.md` | Their two-line follow-up template |
| `tracker.csv` | One row per hospital; Scout fills it in |
| `data/` | Downloaded public data that Scout caches |

Starting points ship with this plugin in its `examples/` folder (two levels up from this file): `profile-example.md`, `template-example.md`, `followup-template-example.md` and `tracker.csv`. Read them from there; do not retype them from memory.

## Practice setup ("set me up for practice")

A practice folder lets the user try every skill end to end without any email reaching a hospital. Use it whenever they ask to test or practice.

1. Ask them to create and connect a separate folder named **"Nurse Job Search Practice"**. Never turn on practice mode in their real folder: it would mark real hospitals as drafted.
2. Ask only for their name and the email address to receive practice emails (usually their own Gmail). Copy `examples/profile-example.md` to `profile.md`, set `my_name`, `my_email`, `test_mode: yes` and `test_recipient: <that address>`, and keep the example values for everything else.
3. Copy `examples/template-example.md` to `template.md` and `examples/followup-template-example.md` to `followup-template.md` as they are (they can edit them later).
4. Copy `examples/practice/tracker.csv` to `tracker.csv`. It holds three made-up hospitals with `example.com`-style addresses, so Outreach can be tried without running Scout first.
5. Create `data/`, then tell them what to try in order: "draft my emails", "review my drafts", "send my approved emails now". Every draft goes only to their own address with `[TEST]` in the subject.
6. To test the morning send, say "set up my morning send" in the practice folder. It creates a separate "Nurse Visa PRACTICE send" task that only ever sends `[TEST]` drafts to their own address. Leave it on for a few weekdays to check the emails arrive at 7:48, then delete it.

## Step 0: Find the folder

1. Look for a connected folder the user can see on their computer, ideally named "Nurse Job Search". If there is no connected folder, stop and ask them to create a folder called "Nurse Job Search" (Documents is a good place) and connect it to this Cowork task, then say "set me up" again.
2. If `profile.md` already exists there, do not start over. Ask what they want to change (profile, cities, template, follow-up) and edit only that part. Keep a copy of the old file as `profile.backup.md` before rewriting it.

## Step 1: Profile

Ask in small groups of two to four questions, never all at once. Accept "skip" for anything optional. Fields are those in `examples/profile-example.md`:

1. **About you:** full name, the email address they will send from (their Gmail), phone (optional), school, degree (BSN or ADN), graduation month, whether they passed the NCLEX, state RN licenses.
2. **Your job now:** current hospital, unit (for example Medical ICU), city, and the month they started as an RN.
3. **Visa:** current status (usually F-1 OPT), OPT end date (the end date on their EAD card), and country of birth. Explain briefly why each matters: the OPT end date sets the clock, and country of birth decides how long the green card line is, since the visa queue is set by country of birth, not citizenship.
4. **Search:** target cities. Offer the defaults "Minneapolis, Chicago, Indianapolis, Boston, Denver" and let them add, remove, or say "nationwide". Ask how many hospitals per city to look at (default 10), and whether to include nurse staffing agencies that sponsor green cards (default no).
5. **Resume:** a share link to their resume (Google Drive or similar, set to "anyone with the link can view"). A link is easier than an attachment. Optional.

Write `profile.md` using exactly the headings and `- key: value` lines of `examples/profile-example.md`, so the other skills can read it. Keep the "Outreach" section with its default values. Dates in `YYYY-MM-DD` form. Show the user the finished file and ask if anything is wrong.

## Step 2: First-email template

1. Show the example from `examples/template-example.md` and explain that it is a starting point only: recruiters read many of these, so it should sound like them.
2. Ask them to write their own version, or to tell you in plain words who they are, their unit and experience, why they are reaching out, and what they are asking for. Draft it from their words, keeping their phrasing.
3. Help them place placeholders. Only these are allowed:
   - From the tracker (filled per hospital): `{{hospital}}`, `{{recruiter_name}}`, `{{role_title}}`, `{{role_link}}`, `{{city}}`
   - One line Claude writes per hospital from what Scout found: `{{personal_line}}`
   - From the profile: `{{my_name}}`, `{{my_unit}}`, `{{my_hospital}}`, `{{my_city}}`, `{{my_school}}`, `{{start_month}}`, `{{my_phone}}`, `{{resume_link}}`
4. The first line must be `Subject: ...`. Keep a polite opt-out line such as "If this isn't the right contact, just let me know and I won't follow up."
5. Check that every `{{...}}` is on the list above, then save as `template.md`.

Mention once, without pushing: saying they are on OPT and need sponsorship in the first email saves both sides time, but some people prefer to raise it on a call. Their choice.

## Step 3: Follow-up template

Same process with `examples/followup-template-example.md`: two or three lines, sent as a reply in the same thread after 7 days with no answer. Its subject should be `Re:` plus the first email's subject. Save as `followup-template.md`.

## Step 4: Tracker and data folder

- If `tracker.csv` does not exist, copy `examples/tracker.csv` (header row only) into the folder. Never overwrite an existing tracker.
- Create an empty `data/` folder if it is missing.

## Step 5: Wrap up

Tell the user, in a few lines:

- Setup is done and which files were saved.
- They can edit any file by hand; every skill reads them fresh.
- Next step: say **"run Scout"** to find hospitals in their cities.
- After Scout, say **"draft my emails"** to turn hospitals with a contact into Gmail drafts written from their template. That needs the Gmail connector: if it is not connected yet, point them to Customize > Connectors in the Claude app.
- Then "review my drafts" to approve them and "send my approved emails now" to send. Suggest "send me a test email" first, which sends one filled-in email only to their own address.
- Optional, only if they want it: "set up my morning send" makes approved drafts go out automatically at 7:48 AM on weekdays. Mention it once in a line; do not set it up or push it during Setup. Sending by hand ("send my approved emails now") is the default.
- Follow-ups and the daily run come in a later version of this plugin. Nothing is ever emailed without them approving it.

End with: "This is a job search helper, not legal advice. Confirm your own visa case with an immigration attorney or your school's international student office."

## Rules

- Practice mode (`test_mode: yes`) only ever goes in a separate practice folder, never in the real one.

- Never send an email, and never create Gmail drafts in this skill.
- Never put the user's personal details anywhere but their own folder.
- Do not invent answers to questions the user skipped; leave the value blank.
