---
name: outreach
description: Writes one personal email per hospital from the user's own template and saves them as Gmail drafts labeled nurse-visa/queued, then marks them in tracker.csv. Never sends. Use when the user says "draft my emails", "write my outreach emails", "run Outreach", or "email the hospitals Scout found".
---

# Outreach

Outreach turns hospitals in the user's `tracker.csv` into Gmail drafts written from the user's own `template.md`. It fills in the details for each hospital and writes one personal line per hospital. It saves each email as a draft in the user's Gmail with the label `nurse-visa/queued`.

**Outreach never sends anything.** It must not call Gmail's `send_message`, `reply` or `forward` tools. Sending happens only in the Send skill, and only for drafts the user approved.

Needs: the user's "Nurse Job Search" folder (with `profile.md`, `template.md`, `tracker.csv` from Setup and Scout) and the Gmail connector. If Gmail is not connected, ask the user to connect it (Customize > Connectors in the Claude app), then stop.

The script `scripts/outreach.py` in this skill's folder does all the file work. Run it from the user's folder.

## Step 1: Pick today's hospitals

```bash
python3 "<this skill's folder>/scripts/outreach.py" pick
```

It picks hospitals that have a verified contact email and no first email yet, best score first. It stops at the `daily_email_cap` in `profile.md` (default 15, counting drafts already made today). It skips:

- rows marked `skip`, already drafted, sent or replied
- emails not verified on the hospital's own site, unless the profile says `allow_guessed_emails: yes`
- hospitals scored Low (add `--include-low` only if the user asks)
- a second hospital with the same contact address, so one recruiter never gets two emails

It writes `data/outreach_candidates.csv` and prints what it picked and skipped. If nothing was picked, say why in one line (for example "no hospitals with a verified contact yet; run Scout") and stop.

## Step 2: Write one personal line per hospital

Fill the empty `personal_line` column in `data/outreach_candidates.csv`, one sentence per hospital, using that row's `score_evidence`, `intl_program`, `top_role_title` and `open_roles`. Good lines are specific and true:

- "I saw that Saint Anthony has sponsored ICU nurses on H-1B visas in each of the last three years."
- "Your international nurse residency program is a big reason I'm reaching out."

Rules for the line:

- One sentence, under 35 words, in the same voice as the user's template.
- Only facts from the tracker. Never invent a program, a person or a number.
- Do not mention scores, "the tracker", or Department of Labor data by name.
- If there is nothing specific to say, write a plain, honest line about the role or the hospital's unit instead.

This is the only text Claude writes. The rest of the email stays exactly as the user wrote it.

## Step 3: Fill the template

```bash
python3 "<this skill's folder>/scripts/outreach.py" render
```

It fills every placeholder and writes `data/outreach_drafts.json`: one entry per email with `to`, `subject`, `body` (plain text), `hospital`, `city`, `state`. Anything it could not fill is listed under `problems` and left out. Fix the cause if you can (for example, a missing `personal_line`) and run `render` again; otherwise tell the user. Defaults it uses: "Nurse Recruitment Team" when there is no contact name, "Registered Nurse" when there is no specific role, and the careers page when there is no job link.

## Step 4: Set up Gmail labels (first run only)

Call `list_labels`. Create any of these that are missing with `create_label` (`displayName`, nested with `/`):

- `nurse-visa/queued`: drafts waiting for the user's review
- `nurse-visa/approved`: approved, will go out at the next send
- `nurse-visa/sent`
- `nurse-visa/followed-up`
- `nurse-visa/replied`

Keep the label IDs from the response; Gmail's label tools take IDs, not names.

## Step 5: Create the drafts

For each entry in `data/outreach_drafts.json`:

1. `create_draft` with `to: [<to>]`, `subject`, `body` (plain text, exactly as rendered; no Markdown) and `includeSignature: false` (the template has its own signature).
2. Apply the `nurse-visa/queued` label with `label_message`, using the draft's `messageId` (call `get_draft` if the response did not include it). Label the message, not the thread, because a follow-up draft shares its thread with an email already sent. If labeling fails, keep going: the tracker still records the draft. Mention it once in the report.
3. Note the draft `id`, `threadId` and `viewUrl`.

Then write `data/outreach_drafted.csv` with the columns `hospital,city,state,draft_id,thread_id`, one row per draft created, and record them:

```bash
python3 "<this skill's folder>/scripts/outreach.py" record
```

This marks those rows `drafted` in `tracker.csv` with today's date and the draft and thread IDs, after saving `tracker.backup.csv`.

If a `create_draft` call fails partway, record the drafts that were created, so the next run does not make them twice.

## Step 6: Report

Keep it short:

1. One line: how many drafts were created, and how many hospitals were skipped and why (group the reasons).
2. A table: hospital, recipient, subject, the personal line, and a link to the draft (`viewUrl`).
3. The next step: say "review my drafts" (the Send skill) to approve and send them, or look them over in Gmail under the `nurse-visa/queued` label first.

## Practice mode

When `profile.md` says `test_mode: yes`, the user is practicing in a separate folder. The `render` step then addresses every draft to `test_recipient` (or `my_email`), adds `[TEST]` to the subject and a first line naming the hospital contact it would have gone to. Its summary shows `practice_mode: true` and `all_drafts_go_to`. Before creating any draft, check that every `to` in `data/outreach_drafts.json` equals that address; if any does not, stop and tell the user. Never change a practice draft's recipient back to a hospital.

## Rules

- Never send, reply or forward. Drafts only.
- One first email per hospital and one email per recruiter address. Respect the daily cap.
- Never change the user's template wording; only placeholders and the one personal line are filled.
- Never add an address that is not in the tracker.
