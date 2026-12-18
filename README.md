# @galaxy.whatif agent team on Hermes (Hostinger VPS) — Phase 1

Four agents and one Telegram bot ("Space Studio"), running on your Hostinger KVM 2 server. You talk only to **space-director** on Telegram.

```
You (Telegram) <-> space-director --card--> space-writer --script--> space-factcheck
                         ^                                                |  FAIL -> back to writer
                         |  preview, veto window                          v  PASS
                         +---------------------------------------- review
                 17:00 release (if not vetoed) --> space-publisher --> Buffer --> @galaxy.whatif (20:00)
```

Phase 2 adds space-creative (NASA/ESA footage, animations, AI clips via the video router) and space-editor (Kokoro voiceover, FFmpeg/HyperFrames edit, subtitles), which fill each card's video_url. Until then, reply `video <id> <url>` in Telegram. Phase 3 adds space-scout and space-analyst.

## What's in the repo
| Path | What it is |
|---|---|
| profiles/space-director | Plans, talks to you, runs the veto window, releases cards |
| profiles/space-writer | Hook, sourced script, caption, hashtags |
| profiles/space-factcheck | Checks every claim against NASA/ESA/journals |
| profiles/space-publisher | Schedules released Reels in Buffer, AI label on |
| shared/skills/space-brand | Brand bible every agent loads |
| shared/skills/space-workflow | Cards, fact-check loop, veto window, release |
| deploy/ | Dockerfile, docker-compose.yml, start.sh, scheduled jobs, .env.example |

## Secrets (hPanel only — never in GitHub or chat)
Fill these in hPanel > VPS > Docker Manager > space-hermes > Environment, then Redeploy:
| Name | Where to get it |
|---|---|
| CLAUDE_CODE_OAUTH_TOKEN | On your own computer: install Claude Code, run `claude setup-token`, sign in with your Claude Pro account |
| TELEGRAM_BOT_TOKEN | @BotFather > /newbot, neutral name e.g. "Space Studio" |
| TELEGRAM_ALLOWED_USERS | Your numeric Telegram id (from @userinfobot). Only this id can control the bot. |
| BUFFER_API_KEY | Buffer > Settings > API |
| TAVILY_API_KEY | Optional. Web search works keyless; a free key raises the limit. |

Models: every agent runs on your Claude Pro plan through the official Claude Code CLI and the Hermes
`claude-subscription-directsdk` plugin. It is set to stop (never bill extra usage) when the plan limit is reached.

## How it runs
Hostinger Docker Manager runs `deploy/docker-compose.yml`: the official `nousresearch/hermes-agent` image downloads
this repo on every start (`deploy/bootstrap.sh`), so pushing to `main` and pressing Redeploy updates the team.
Data (memories, Kanban board, schedules, Claude CLI) lives in the project's `data/` folder on the server.

## First test
1. In Telegram, open your bot, send `/start`, then `status`.
2. Send `plan next week`. Check the plan, reply `ok plan`.
3. Watch previews arrive. Try `changes <id>: ...` once, and `veto <id>` once.

## Telegram commands
| Say | What happens |
|---|---|
| plan next week / ok plan | Draft the week / create the cards |
| idea: <text> | Adds to the idea backlog |
| status / what needs me / show <id> | Board overview / just your to-dos / one card |
| veto <id> | Card is dropped, nothing posts |
| changes <id>: <notes> | Back to the writer with your notes |
| approve <id> | Release now without waiting for 17:00 |
| video <id> <url> | Attach the finished Reel (Phase 1) |
| skip / move <id> to <date> | Reschedule |
| pause publishing / resume publishing | Stop or restart releases |

## Rules built in
- Nothing is released without fact-check PASS, and every caption lists its sources.
- Veto window: previews come at least 6 hours before the 17:00 release; silence means it posts at 20:00.
- Only your own Telegram messages count as veto, changes or approve.
- Meta AI label on every post (the voiceover is AI). Nothing on the page mentions AI.
