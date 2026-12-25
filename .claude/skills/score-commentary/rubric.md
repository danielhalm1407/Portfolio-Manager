# Scoring rubric for commentary calls

Loaded by every `call-scorer` and `question-synthesist` run (PAUL plan 17-05). It is the single definition of what a score means; the Themes page and the ledger assume it.

## What is scored

One **answer** is one commentator's stance on one question (a sub-theme in `config/research_themes.yaml`) in one call. Score only questions the speaker actually addresses. Silence is not a view: no answer, not a zero.

Every row is an **exposure**. A positive score means the speaker's view is favourable to holding it. For the US dollar, positive means dollar strength. For the duration rows, positive means yields falling.

Score **people, not houses**. Two speakers from one firm are two answers. Hosts count only when they argue a view of their own, not when they summarise or ask.

## The scale

Use the anchors so +35 means the same thing next month.

| Score | Meaning |
|---|---|
| 0 | No view, or explicitly balanced |
| ±15 | Mentioned with a lean, no argument |
| ±35 | A clear directional view with a reason |
| ±60 | A strong view with a mechanism and numbers |
| ±80 | An explicit recommendation or trade |
| ±100 | A maximum-conviction call |

Use multiples of 5. Between anchors, place the answer by how much argument and commitment the speaker gives, not by how loudly they speak.

## Horizon and confidence

- **Horizon**: `<=3m`, `3-12m`, `1-3y` or `structural`, from what the speaker says. With no horizon stated, a trade or a tactical call is `3-12m`, and a secular argument is `structural`.
- **Confidence** is extraction confidence: how sure you are that the score reads the speaker correctly. It is not the speaker's conviction.
  - `high`: the stance is explicit.
  - `medium`: it is implied or mixed.
  - `low`: you are inferring from fragments, or the speaker label is uncertain.

## Quotes

Every answer needs one to three quotes copied **exactly** from the passages, with the passage id each comes from. Choose the words that carry the stance, 5 to 40 words. Code checks each quote against the stored transcript and rejects any that is not found, so never paraphrase inside a quote. Mark the strongest one as `best_passage_id`.

## Articles

A document whose id starts `articles/` is a news article, not a conversation. Its passages have two labels: `Reuters Quotation` (Reuters' own words) and `Vault Summary` (a paraphrase written after reading the article).

- **Who holds the view.** Score the person the article reports ("Yannis Stournaras", house "ECB"). If only a firm is named, the firm is both commentator and house. For a poll, use "Reuters poll" with house "Reuters". The journalist gets an answer only where the article itself argues a view.
- **Reported facts are not views.** A price move, a data release or a timetable gets no answer on its own. An article with no view gets no answers, and that is a correct result.
- **Evidence.** Quotes from `Vault Summary` passages are allowed, copied exactly like any other. An answer that rests only on them has confidence `medium` at most.

## Stated numbers and targets

When the speaker gives a number for the question, record it in `outcome` as `{low, mid, high, unit}`, with only the bounds they gave. Write the unit in their terms, with the horizon. For example:
- `"% equity return, 2027"`
- `"KOSPI level (floor), 3-5 years"`
- `"$/bbl, 2027"`

Record a level target as the level, never as a return. Code converts levels to returns from the price on the call date and from today.

## Other commentators' scores (peer context)

Your context pack lists, for each question, the end scores other commentators gave in other calls: name, date, score, confidence and one line. You do not see their transcripts. Use them in this order:

1. **Score the speaker on the scale above from what they said.** This is the score, and most of the time peers change nothing.
2. **Use peers to place relative statements only.** When the speaker positions themselves against the room ("more bullish than consensus", "the market is too pessimistic"), peers tell you where the room is. Place the score accordingly.
3. **Treat peers as a sanity check, not a target.** If your score sits far from every peer, re-read the quotes. A lone view is fine when the words support it. Never move towards the peer median for its own sake.
4. **Say so when peers moved a score.** Fill `peer_note` with one line on how. Otherwise leave it empty.

## The one-line summary

Write the speaker's argument in your own words, 12 to 30 words, with their numbers where they gave them. No quotation marks. The summary is published in a public repository; quotes are not.
