# AI draft of the hearing brief and story

An optional feature of the live app. An AI model (an Anthropic Claude model, the Ask assistant's) writes a short draft of the hearing brief and a short story for the scenario on screen. The draft sits in a folded card in the right panel, **beside** the fixed-rule brief. It never replaces the fixed-rule brief, the screens or the estimate.

## How it works

1. You press "Write an AI draft". The server runs the scenario on screen through the engine (`POST /run`, the same seed and draws as the screens).
2. From that run it builds the fixed-rule hearing brief's facts: the question, the engine's sentence, the likely ranges, scope, drivers, unknowns, limits and costs. These are the same words and numbers the fixed-rule brief prints.
3. It asks the model once, with one forced reply form (a few brief sections, then three to six story pages). The model is told to copy every number exactly and to work out none.
4. **The number check.** A script reads every number in the draft (digits such as `1,370` or `4.14%`, and number words such as "five" or "double"). It splits each paragraph into sentences. A sentence whose numbers all appear in the facts' own text is kept. A sentence with any other number is removed whole and listed under "Removed by the number check", with the numbers that failed. Nothing is rewritten or rounded.
5. The page shows the checked draft, how many numbers were checked, the removed sentences, the limit of the check, and a link to the fixed-rule brief.

AI proposes the words; the engine computes every number. The estimate has no AI in it.

## What the check does not prove

The check proves that every number left in the draft is text the engine wrote for this run. It does not prove that a sentence puts the number in the right place, for example a baseline figure called "homes added". A sign or a direction word ("rise", "fall") is not checked. Read the draft against the fixed-rule brief, which stays the reference.

## When it is on

- Only in the live app, only with the assistant setting on (`VISIONHOUSING_ASSISTANT`, see [the assistant setting](../modules/assistant_setting.md)), and only when the server has the model key (`ANTHROPIC_API_KEY`).
- Without a key the card is not shown. For tests and demonstrations the server can replay recorded replies from a folder (`VISIONHOUSING_AI_BRIEF_REPLAY`); a replayed draft is labelled "Recorded draft" on the page, and it goes through the same number check.
- One draft counts in the Ask assistant's limits (requests per address, the daily cap, asks at once). Neither the draft nor the facts are logged; only counts are.

## Where it lives

Code in `src/visionhousing/ask/brief/`, words and limits in `assumptions/ask/ai_brief.yaml`, the page in `web/js/ui/ai-brief.js`. All of it is outside every run fingerprint: changing it never changes a result. Tests: `tests/test_ai_brief.py`, `tests/e2e/test_ai_brief_ui.py`.
