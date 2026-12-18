#!/bin/sh
# Scheduled jobs for space-director (added once, on first start). Container TZ is Asia/Kuala_Lumpur.
# To change them later, just tell the director in Telegram.
set -eu

# Monday 10:00 — draft next week's plan (no cards until Ky says "ok plan")
hermes -p space-director cron create "0 10 * * 1" \
"You are space-director for @galaxy.whatif. Load skills space-brand and space-workflow. Draft next week's Reels on the posting days in space-brand. You choose how many, which pillars and which angles, and give a one-line reason. Use /opt/data/space-shared/ideas.md first and never repeat a topic already in /opt/data/space-shared/calendar.md. For each: date, pillar, topic, angle, 1-2 starter sources. Save under a heading for the week in calendar.md, then create a '[plan] <week of date>' card assigned to space-qc with the full plan in the body. Do not message Ky yet: the preview job sends him the plan once QC passes. Do NOT create Reel cards until he says 'ok plan'."

# 10:00, 15:00, 21:00 — send veto-window previews and flag blocked cards
hermes -p space-director cron create "0 10,15,21 * * *" \
"You are space-director for @galaxy.whatif. Load skill space-workflow. List cards in 'review' and 'blocked'. For each review card without a 'sent to ky' comment, send Ky the veto-window preview from space-workflow (for a [plan] card: the plan with QC notes, asking for 'ok plan' or changes), then comment 'sent to ky <ISO time>'. For blocked cards, tell Ky in one line why each is blocked. If nothing needs him, send nothing."

# 17:00 — release today's Reels that passed fact-check and were not vetoed
hermes -p space-director cron create "0 17 * * *" \
"You are space-director for @galaxy.whatif. Load skill space-workflow. Run the Release step (step 6) for cards whose post_date is today. Send Ky one Telegram line per card: released, or not released and why (no video, no PASS, too late for the window, vetoed)."

# 19:45 — check tonight's slot
hermes -p space-director cron create "45 19 * * *" \
"You are space-director for @galaxy.whatif. Load skill space-brand. If today is a posting day, check Buffer (list_posts for channel 6b23a418b77058c040f7a005) for a post scheduled today between 19:30 and 20:30 Asia/Kuala_Lumpur. If there is one, send nothing. If not, tell Ky in one line that tonight's slot is empty."
