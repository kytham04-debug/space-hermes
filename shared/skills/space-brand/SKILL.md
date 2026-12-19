---
name: space-brand
description: Brand bible for @galaxy.whatif, a faceless space Instagram page — pillars, script and caption rules, fact rules, visual sources, voice, posting settings. Load before any @galaxy.whatif work.
version: 1.0.0
metadata:
  hermes:
    tags: [space, brand, instagram]
    category: space
---

# @galaxy.whatif brand bible

## When to Use
Any planning, writing, fact-checking, visual or publishing work for @galaxy.whatif.

## What the page is
Real space science that feels like science fiction. Short vertical Reels that make people stop, wonder and share.
Faceless: no presenter, no persona. A narrator voice, visuals and subtitles.
English first. Audience: curious people worldwide, not scientists.

## Starting pillars (the director can change, add or drop pillars)
| Pillar | What it is | Example hook |
|---|---|---|
| What if | A physics thought experiment, answered with real science | "What if the Sun disappeared right now?" |
| Mystery | A real, unsolved question science is still working on | "Something in space is sending the same signal every 18 minutes." |
| Alien life | Where life could actually exist, and why | "There's an ocean under this moon's ice. And it's leaking." |
| Scale | Size, distance and time made feelable | "If the Sun were a basketball, Earth would be…" |

Weekly mix: not fixed. The director decides each week how many Reels and which pillars, and says why in one line in the plan Ky approves.

## Never
- Claims without a source. Rounded-up drama ("scientists are terrified").
- Presenting AI or artist visuals as real footage or real photos.
- Mentioning AI, agents or automation in captions or on screen.

## Script rules (30–60 seconds, ~75–140 spoken words)
1. Hook (0–2s): one line that is a question or a surprising fact. No intro, no "did you know".
2. Setup: what we know, in plain words.
3. Turn: the surprising part.
4. Payoff: the answer, or the honest "we don't know yet".
5. End on a question to the viewer, which also becomes the comment prompt.
Plain English, short sentences, numbers people can feel (comparisons beat raw figures).
Every factual sentence carries a source tag in the script draft: [S1], [S2]… (removed before voiceover).

## Fact rules
- Acceptable sources: NASA, ESA, JAXA, ESO, NOAA, peer-reviewed papers (journal or arXiv with a journal), university press releases about a named paper.
- Not acceptable alone: news aggregators, YouTube, Wikipedia (fine for finding a primary source, not as the source).
- Speculation is allowed only if the script says so ("some scientists think…", "one idea is…").
- Numbers: keep the source's precision or say "about".

## Visual sources, in order of preference
1. NASA / ESA / ESO image and video libraries (real). Record each item's URL and credit line.
2. Code-drawn animations: scale comparisons, diagrams, timelines, text cards.
3. AI clips for scenes no camera has seen (what-if scenes, alien landscapes). These get a small on-screen line "artist's impression" and the Meta AI label on the post.
4. Premium AI hero shots only after Ky approves the cost.

## Voice and look
- Narrator: one fixed voice for every Reel: Kokoro af_heart (warm American female), speed 0.95. Ky chose it; don't change it unless he asks.
- Burned-in subtitles, white bold with dark outline, lower third, 2–5 words at a time.
- 9:16, 1080x1920. Calm ambient music under the voice, never louder than the voice.
- Cover text: 3–6 words, big, the hook in short.

## Captions
- Line 1: the hook again, rewritten (not identical to the voiceover).
- 2–4 short lines adding one extra fact the Reel didn't say.
- Last line: the question, inviting comments.
- Then "Sources:" with 1–3 short source names (e.g. "NASA JPL, Nature 2024").
- 5 hashtags at the end: 2 broad (#space #astronomy), 2 topic, 1 page tag (#galaxywhatif). Rotate topic tags.

## Posting
- Buffer org 6b1fae207bc56bb7867b5ccc, Instagram channel 6b23a418b77058c040f7a005 (@galaxy.whatif).
- Default slot 20:00 Asia/Kuala_Lumpur, Reels shared to feed. Days: Mon, Tue, Thu, Fri, Sun.
- metadata.instagram.isAiGenerated = true whenever the Reel contains any AI-generated clip or AI voice. Voiceover is AI, so: always true.

## Instagram skills (ig-*)
Installed from instagram-skills (see instagram/VENDORED.md). Use them as tools; these rules win where they differ:
- ig-content-planner: the director uses it to draft the weekly plan. Its default mixes, formats and cadence are suggestions only; the director decides. Our pipeline makes Reels; any carousel or story idea goes in the plan as "manual" for Ky.
- ig-hook-extractor: the director (and later the scout) uses it on top-performing space Reels to learn what hooks work. Paste the caption or transcript; no Apify token is set yet.
- ig-caption-writer, ig-hashtag-strategist: the writer uses them for captions and hashtags.
- ig-humanizer: the writer runs `--mode audit` on every caption before sending to fact-check, and fixes any AI tells.
- Never use their publish, schedule or upload path (Publora, Pixfaro, custom poster). Buffer via space-publisher is the only way anything is posted, after the veto window.
- Their approval flow is replaced by space-workflow (fact-check, veto window, release).
- Their memory folder is INSTAGRAM_MEMORY_DIR (/opt/data/space-shared/instagram-memory).
