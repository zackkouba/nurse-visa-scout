---
name: send
description: Reviews, approves and sends the user's Nurse Visa outreach drafts in Gmail, and syncs tracker.csv with what happened in Gmail. Use when the user says "review my drafts", "approve my emails", "send my approved emails now", "sync my tracker", "send me a test email", or "set up my morning send" (the weekday 7:48 AM scheduled send). The only Nurse Visa skill that sends email, and only drafts the user approved.
---

# Send

Send is the only skill that lets an email leave the user's mailbox, and only drafts the user approved. Approving and sending are separate steps, so nothing goes out that the user did not pick.

Gmail labels carry the state of every email:

| Label | Meaning |
| --- | --- |
| `nurse-visa/queued` | Draft from Outreach, waiting for review |
| `nurse-visa/approved` | The user approved it; it goes out at the next send |
| `nurse-visa/sent` | Sent |

Gmail's label tools take label IDs: get them from `list_labels` (create any that are missing with `create_label`). In search queries (`list_drafts` `query`), write the label name with dashes: `label:nurse-visa-queued`.

`scripts/sync_tracker.py` in this skill's folder copies Gmail events into `tracker.csv`. Run it from the user's "Nurse Job Search" folder.

## Sync (start of every review or send, or "sync my tracker")

Brings the tracker up to date, including emails the user sent or deleted by hand in Gmail.

1. `python3 "<this skill's folder>/scripts/sync_tracker.py" pending` lists tracker rows waiting in Gmail, with their `draft_id` and `thread_id`.
2. Call `list_drafts` with `query: "label:nurse-visa-queued OR label:nurse-visa-approved"` (page through `nextPageToken`) and note which draft IDs still exist.
3. For each pending row whose draft is gone, call `get_thread` with its `thread_id`:
   - The thread has a message from the user with the `SENT` label: event `sent`, with that message's date.
   - Otherwise: event `deleted`.
4. For each pending row whose draft carries the approved label but the tracker says `drafted`: event `approved`.
5. Write the events to `data/gmail_events.csv` (columns `thread_id,event,date,kind`; leave `kind` blank) and run `python3 "<this skill's folder>/scripts/sync_tracker.py" apply`. It is safe to run twice.

Skip rows with no `thread_id`; mention how many in one line.

## Review ("review my drafts")

1. Sync.
2. `list_drafts` with `query: "label:nurse-visa-queued"` and `view: DRAFT_VIEW_FULL`.
3. Show one numbered table: number, hospital (from the tracker row with the same `thread_id`), recipient, subject, the personal line (the sentence after the first paragraph), and whether it is a first email or a follow-up. Link each to its `viewUrl`.
4. Ask which to approve: all, some ("all except 3 and 7"), or none. The user can ask for edits first: apply them with `update_draft` (send the full plain-text `body`; leave `to` and `subject` unless asked), then show the changed text.
5. For each approved draft: `label_message` with the draft's `messageId` and the approved label ID, then `unlabel_message` to remove the queued label. Get `messageId` from `get_draft` if the list did not include it.
6. Record the approvals: write `approved` events (by `thread_id`) to `data/gmail_events.csv` and run `sync_tracker.py apply`.
7. Ask whether to send them now. If not, they stay approved until the user says "send my approved emails now", or until the next weekday morning send if they have chosen to set one up. Do not suggest the morning send unless the user asks about scheduling.

Drafts the user does not approve stay queued. Never approve on the user's behalf.

## Send now ("send my approved emails now")

1. Sync.
2. `list_drafts` with `query: "label:nurse-visa-approved"` and `view: DRAFT_VIEW_FULL`.
3. Safety checks. Leave a draft unsent, and say why, if any check fails:
   - It has exactly one recipient and no cc or bcc.
   - That recipient is the `contact_email` of the tracker row with the same `thread_id`, and that row is `approved` or `followup approved`. In practice mode (see below) the recipient must instead be the practice address, and nothing else is sent.
   - No more first emails than `daily_email_cap` from `profile.md` today (default 15), counting those already sent today in the tracker's `first_sent` column.
4. Show the list (hospital and recipient) and ask once: "Send these N emails now?" Continue only on a clear yes.
5. Send one at a time with `send_message` and only the `draftId`. After each one:
   - Label the sent message `nurse-visa/sent` (`label_message` with the returned message `id`), and remove `nurse-visa/approved` and `nurse-visa/queued` from it with `unlabel_message`.
   - Wait about 30 seconds before the next send (`sleep 30`), so a batch does not look like a mass mailing.
   - If a send fails, stop, report it, and do not retry automatically.
6. Write a `sent` event for each sent email (`thread_id`, today's date) to `data/gmail_events.csv` and run `sync_tracker.py apply`.
7. Report: how many were sent, to whom, and anything held back with the reason.

## Morning send, optional ("set up my morning send")

Only when the user asks for it. Sending by hand is the default, and everything else works without a schedule. A Cowork scheduled task sends approved drafts at 7:48 AM on weekdays. It uses only Gmail, not the user's folder, so it runs in the cloud even when their computer is asleep. Because it cannot read `profile.md`, its instructions carry the user's settings.

1. Run `python3 "<this skill's folder>/scripts/scheduled_prompt.py"` from the user's folder. It prints the task name, schedule and full instructions, built from `profile.md` (their own address, `daily_email_cap`, `send_time`, and practice mode). Do not write these instructions yourself; use the script's text as is.
2. Show the user the name, schedule and instructions. If you have a tool that creates scheduled tasks, offer to create it with exactly those details and create it only on their yes. Otherwise walk them through it:
   1. In Cowork, open **Scheduled** in the sidebar, then **New task**, then **Set up manually**.
   2. Name and instructions: paste from the script output.
   3. Frequency: **On weekdays**, at **7:48 AM**. If the time picker does not offer 7:48, choose the nearest time it offers (7:45 is fine) and tell the user.
   4. Folder: **leave it empty**. Picking a folder ties the task to their computer being awake.
   5. Approval mode: **Manual**. Save.
3. Permission to send: the first time the task sends, Cowork asks whether Gmail may send. Tell the user to choose **Allow for all scheduled runs**, or the task will wait or finish without sending (their drafts just stay approved). The easy way: approve a draft in the evening, open the task, click **Run now**, and allow it then. In practice mode that is a safe practice draft.
4. If they later change `my_email`, `daily_email_cap` or practice mode, rerun the script and update the task's instructions.
5. To stop it ("turn off my morning send"), they pause or delete the task under **Scheduled** in Cowork. Approved drafts then wait for "send my approved emails now".

What the task does each weekday: sends drafts labeled `nurse-visa/approved` (at most the daily cap, oldest first, about 30 seconds apart), relabels them `nurse-visa/sent`, and holds back anything with cc or bcc, addressed to the user's own address, or marked `[TEST]`. In practice mode it sends only `[TEST]` drafts to the practice address. The tracker catches up at the next sync.

Each run is saved as its own Cowork session, so the user can see exactly what was sent on any morning.

## Test send ("send me a test email")

A safe way to see the whole flow end to end before emailing any recruiter.

1. Read `profile.md` and `template.md`. Fill the template with the user's own details and these stand-ins: hospital "Test Hospital", recruiter name "Test", role "Registered Nurse", role link `https://example.com`, city "Test City", and a personal line "This is a test of my outreach setup."
2. `create_draft` to the user's own `my_email` from the profile only, with the subject starting `[TEST] `, plain-text `body`, `includeSignature: false`. Label it `nurse-visa/queued`.
3. Walk the user through Review and Send now with just this draft. Do not touch `tracker.csv`; the test draft has no tracker row, so skip the tracker match check for it only.
4. Ask the user to confirm it arrived and looks right, including on their phone.

## Practice mode

When `profile.md` says `test_mode: yes`, the user is practicing in a separate folder. Send then sends only to `test_recipient` (or `my_email` when that is blank). Any approved draft addressed to someone else is held back and reported, even if it is labeled approved. Everything else (review, approve, sync, the tracker updates) works as normal, so the user sees the real flow.

## Rules

- Send only drafts that carry the `nurse-visa/approved` label and pass the safety checks. Never send a draft the user has not approved, and never create and send in one step (except the test, which goes only to the user's own address).
- Never use `reply` or `forward`: they send straight away without a draft.
- Never change who a draft goes to.
- Outside the chat, the only sending is the scheduled morning task, whose instructions come from `scheduled_prompt.py`.
