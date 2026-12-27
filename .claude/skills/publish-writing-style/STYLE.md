# Daniel's published-page style

Built from Daniel's own writing and corrections. Rules are stated as observed, each with the
evidence it rests on. The `learn-writing-style` skill keeps this file current; newer evidence
overrides older evidence, and a superseded rule is struck through rather than deleted.

Evidence processed through commit: `db906b0` (2026-12-27)

Scope: the published write-ups and hubs, and the repo's front-facing `README.md` (direct
instruction, 2026-12-05).

## The overall voice

- **Formal, measured and professional.** It reads like an investment research note, not a blog
  and not a lab notebook.
- **Sharp and to the point.** Each sentence makes one claim. No preamble, no throat-clearing,
  no restating what the reader has just read.
- **No meta sentences, and less is often more.** A sentence that tells the reader how to read
  the text, or adds detail without adding insight, is cut or reduced to its plain claim. "The
  project has two components, and the distinction between them is the first thing to understand."
  was called "AI slop" and replaced by "The project can largely be split into a research component
  and an execution component." (2026-12-05). The target is concise yet insightful, as most readers
  would judge it.
- **Sharp is not telegraphic.** Always give context and purpose in full sentences. Clipped
  fragment lists read as too direct: "Four structures, one policy, every fill marked on the equity
  path, against a blind-roll control." was rejected as "too direct, no context" (2026-11-12) and
  rewritten as "The stage compares four option structures and one monetisation policy against each
  other and a blind-roll control." Say what a step seeks to do and why, and briefly explain a
  mechanism where a reader needs it ("banking the gain (as opposed to allowing the option to
  decay)").
- **No full capitals in body text.** Never use CAPS for emphasis ("DECIDING", "OPPOSITE", "REAL").
  Direct instruction, 2026-11-12. If something needs weight, carry it with word choice. Standard
  acronyms (GFC, ATM, IBKR, SPY) are fine.
- **Elegant where it is cheap.** A precise, slightly elevated phrase is preferred to a long plain
  clause ("growth under the guardrails of diversification and hedging"), but never at the cost of
  clarity. Not overcomplicated.
- **No superlatives or absolutes about the analysis itself.** Daniel toned down "matters more than
  any other on the page" to "matters to a significant degree", "the whole monetisation question"
  to "the monetisation question", and "correct measurement" to "valid measurement" (2026-11-12).
- **Ground a parameter or term in a plain-language aside.** "63 trading days, corresponding
  approximately to 1 quarter"; "the blind roll (excluding any monetisation trigger)"; "structures
  carrying a put-based hedge (e.g. outright put, spread, or collar)". State why the approach
  matters relative to the alternative: puts can "more reliably offset drawdowns ... compared to
  diversification alone, which can suffer from assets becoming more correlated as conditions
  evolve."
- **Claims are measured, not overstated.** Results are said to "contribute", "evidence" or
  "demonstrate", and a modal is used where the evidence is one window or in-sample ("could
  contribute an additional seven percentage points", not "was worth seven points").

## Voice and person

- **Impersonal subjects in narrative prose.** The analysis, the study or the research is the
  subject: "A preceding analysis in pricing the hedge demonstrated...", "It also served to
  exhibit...", "This research contains three studies...". Evidence: 2026-11-12 hand edit replaced
  both "We previously established..." openers with impersonal ones.
- ~~Open recap paragraphs with "We previously established..."~~ (2026-10-19 preference,
  superseded by the 2026-11-12 edit above).
- ~~**"We" survives in figure lead-ins**: "Below, we compare...", "Below, we show..."~~
  (superseded 2026-11-12 by a direct instruction: "replace we with I").
- **"I", never "we".** Where a sentence needs a person, it is "I": figure lead-ins read "Below, I
  compare...", "I score every configuration on...". Direct instruction, 2026-11-12. Narrative claims
  about results still prefer the analysis as subject.
- ~~Never "I".~~ (superseded 2026-11-12: Daniel's hub card rewrites use "I".)
- **"I" in hub card blurbs, impersonal in write-up bodies.** On the hub pages, the cards narrate
  Daniel's own research journey in the first person singular: "Foundationally, I construct an
  artificial options pricer and examine...", "In particular, I explore...", "Extending this idea
  further, I then optimise...". Inside a write-up's body, keep the impersonal subject above. The
  hub intros themselves stay impersonal ("This research tests...", "It sits within...").
- Never address the reader as "you".

## Vocabulary

Words and phrases Daniel reaches for. Prefer these to plainer or more casual equivalents.

- Linking: "Furthermore,", "For instance,", "In addition,", "Of particular focus ... are ...",
  "A key defining principle supporting this outcome is ...".
- Sequencing a progression of studies: "Foundationally,", "In particular,", "The following stage
  seeks to ...", "Extending this idea further, I then ...". Each study is framed as a stage that
  builds on the last, not as a standalone item.
- Purpose verbs: "seeks to develop", "tailored to work around", "examine", "explore".
- Evidence verbs: "demonstrated", "served to exhibit", "evidenced", "investigates", "establishes".
- Precision phrases: "with respect to", "at one or more points along its path", "relative to SPY",
  "across market environments", "of returns" (states the unit of a gain explicitly).
- Hedged framing of a rationale: "To the extent that ... may be insufficient (as ...), I seek to
  ..."; hedges that "ballast a portfolio when diversification is insufficient" (README, 2026-12-05).
- Portfolio language: "sustained returns", "themes that complement each other", "best placed for
  a particular market environment", "individual and portfolio-level risk", "portfolio tilts", "higher conviction", "risk impact
  across the wider portfolio", "guardrails of diversification and hedging", "drawdown-adjusted".
- Avoid: casual intensifiers ("really", "huge", "super"), hype ("powerful", "game-changing"),
  and coined jargon a reader would have to decode.
- **"Approximately", not "about", before a number:** "only approximately 19 separate years". "About" reads as unprofessional there. "Roughly" is fine now and then ("roughly 14% of notional"), and "circa" ("c. 9%") is possible, yet "approximately" is the default. For a likeness without a number, "score similarly" replaces "score about the same". Direct instruction, 2026-12-27.
- British spelling throughout: optimisation, monetisation, penalised, behaviour, colour.

## Sentence structure and punctuation

- Medium-length sentences, one clause added at most. Subordinate clauses go after the main claim,
  not in front of it.
- **Commas and full stops, not em dashes.** Daniel's own text uses no em dashes; when they rewrote
  a sentence they joined it with "and", "yet" or a comma instead. Avoid "—" in their voice. Use a
  colon only to introduce a list or a figure.
- "yet" for a contrast inside one sentence ("can reach multiples of its initial value ..., yet
  still expire worthless").
- **A sentence that introduces a section names two parts at most,** joined by "and then", with the detail as an example in brackets. A list of three ("why puts are used to hedge SPY, then the rules of the hedge, and finally the reasons for selling...") became "why puts are used to hedge SPY in general, and then the motivation behind the chosen rules and parameters of the hedge (e.g. selling the puts early...)" (2026-12-27).
- A question can be folded into a sentence that lists what a section addresses: "Of particular
  focus in this section are the cost of protection when using puts, which structure should carry
  it, and how far out of the money should the put be struck?"
- Numbers stay exact and carry their unit: "14% of notional a year", "0.90× put",
  "seven percentage points of returns". Words for small counts in prose ("three studies").
- **One paragraph per line in Markdown.** Daniel does not hard-wrap prose. The standalone [markdown-formatting skill](../markdown-formatting/SKILL.md) now owns the source-layout rules for all Markdown, including internal docs, plans, handoffs and READMEs (direct clarification, 2026-12-07). Language and voice remain in this guide.

## Titles and headings, by type

- **Page titles** (the `# ` line): a descriptive gerund or noun phrase naming the subject, sentence
  case. "Optimising put option moneyness for drawdown-adjusted returns", "Hedging an equity
  portfolio with put options", "Option hedge structures compared over the GFC".
- ~~**Section headings** (`## `): **action titles** that state the section's takeaway as a full claim, sentence case, no full stop. "Monetisation on a drawdown reverses the ordering of strikes", "Hedging costs return in calm markets, and deeper strikes cost more", "Additional analysis is needed to validate the strategy's out-of-sample performance and the robustness of its optimal parameters". Never a label ("Results", "Why this exists", "What this establishes, and what it does not"). Evidence: 2026-10-19 preference and the 2026-10-24 retitle request.~~ (superseded 2026-12-26: Daniel found that action titles were used too often and read as unnatural.)
- **Section headings** (`## `): a plain statement or noun phrase is fine, and often better: "Primary results", "Strategy design", "Parameter ranges tested". The sub-headings beneath can then carry the claims. Use a claim at this level only where it reads naturally.
- **A main report follows the order of a research paper, not of a consulting deck:** abstract, "Introduction: strategy design and motivations", "Methodology: ...", "Results", "Conclusion" (a final evaluation, then the limitations), appendices. The abstract links to the results in italics after its first paragraph, so they need not come first. A label and its subject are joined by a colon. Direct instruction, 2026-12-27.
- **A heading that makes a claim is written as Daniel would explain it aloud,** with the reason in it, even if that makes it longer: "Monetising is preferred over rolling, in order to realise profits on puts as opposed to letting them expire". Compressed, aphoristic claims are rejected as "AI slop. Like nobody writes like that": "Selling the put realises a gain that rolling gives back", "Selling the puts lowers what each unit of SPY has cost". Test each one by asking whether a person would say it.
- In headings, prefer the term of art to a paraphrase: "monetising", "rolling", "the underlying", "effective cost basis".
- Methodological sections may use a descriptive heading where there is no single takeaway
  ("Design of the empirical optimisation analysis", "Reproducing this analysis").
- **Sub-headings** (`### `): also claims where possible ("Each strike is allocated the same premium
  budget").
- ~~**Chart and axis titles**: Capitalised (title case). 2026-10-19 preference.~~ (superseded 2026-12-27)
- **Chart titles, panel titles, axis titles, legends and buttons**: sentence case. Only the first word and proper nouns take a capital: "Maximum drawdown", not "Maximum Drawdown". Direct instruction, 2026-12-27. `build_report(sentence_titles=True)` applies it to a whole page.
- **Table column headers and row labels**: Title Case, and plain labels rather than casual
  phrasing ("Research Component", "Question", "State", "Where to start" rather than "the research
  half" or "start here"). Direct instruction, 2026-12-05.

## Element patterns

- **Hub card blurb, project hub** (one card per research piece): opens with a verb-led fragment
  that names what the piece does ("Investigates the effectiveness of using put options to offset
  drawdowns in an underlying equity index."), then the questions it focuses on, then one sentence
  on its scope or structure. Short paragraphs, one idea each.
- **Hub card blurb, research-piece hub** (one card per study): first person, framed as the next
  stage of a progression ("Foundationally, I construct...", "The following stage seeks to...",
  "Extending this idea further, I then optimise..."). Describe what the study does and why, in
  full sentences. Do not tease the findings or pose bare questions; Daniel removed both
  (2026-11-12).
- **`Data:` line** under a card: terse and factual, a phrase rather than a sentence, starting with
  a capital ("Historic index levels and implied vol from IBKR, one window (2007-10 to 2009-03),
  IN-SAMPLE"). ~~Keeps REAL in capitals~~ (superseded 2026-11-12: Daniel replaced "REAL implied
  vol" with "Historic index levels and implied vol"). IN-SAMPLE is the one capitalised tag Daniel
  kept, as a metadata flag outside the body text.
- **Project description**: states the aim, then the defining principle, then what the site
  publishes. Example: the opening of research/site/portfolio_manager_hub.md.
- **Abstract**: ordinary paragraphs under an "Abstract" heading. It may open on the research question
  itself, answered straight away in the first person ("I find that over most one-year periods it
  does, for a small cost in return"), then gives the sample size and share behind the claim, then
  what the strategy does. Never bold labels such as "Question.", "Answer." or "The hedge."
  Direct instruction, 2026-12-22. Where the effect is stronger in the worst cases, the abstract says so with the numbers (2026-12-27).
- **No bold label followed by a full stop.** "**The strategy followed.** I buy three-month puts..." was called "AI slop" and "Who writes like that?" (2026-12-27). Open with an ordinary sentence instead: "I test a strategy that buys three-month puts on SPY at 0.90× its spot price, sells them all once...". Where a label is needed, it ends in a colon.
- **Recap of earlier studies**: impersonal subject, links the earlier page on its descriptive name
  ("A preceding analysis in [pricing the hedge](...) demonstrated that ..."), gives one concrete
  number as an example ("For instance, ...").
- **Results table**: say before it what a row is, and define each column that is a share or a score in a numbered note beneath it, with the number as a superscript in the header. Headers name the quantity in full ("Percentage of Such Windows with a Smaller Drawdown"). Link the definition of any score the first time a table uses it. Direct instruction, 2026-12-25.
- **Figure lead-in**: one sentence of context before every figure, "Below, we compare ..." or
  "In the figure below, ...", saying what is held fixed and what varies.

## Checklist before handing text back

1. Does every heading sound like something a person would say? A plain topic title is fine, and a claim must read naturally.
2. Is the subject of each narrative sentence the analysis? Where a person is needed, is it "I",
   never "we"?
3. Any em dashes in new prose? Replace with a comma, "and", "yet" or a full stop.
4. Any words in full capitals in body text? Rewrite without them.
5. Any clipped fragment list where a reader needs context? Write it as full sentences that say
   what is done and why.
6. Any claim stronger than one in-sample window supports? Soften with "could" or name the scope.
7. Any word that could go without losing meaning? Cut it.
8. British spelling? Numbers exact, with units?
9. Paragraphs on a single line, and Daniel's committed wording left as they wrote it?

## Rebuilding the pages

| Write-up | Command (from the repo root) |
|---|---|
| research/site/portfolio_manager_hub.md | `python -m pipelines.build_site_index` |
| research/put_option_hedging/put_hedging_report.md (the main report) | `python -m pipelines.put_hedging_report` |
| research/put_option_hedging/put_hedging_v2_report.md and put_hedging_v2_appendix.md | `python -m pipelines.put_hedging_v2_report`, then the main report, which quotes it |
| research/put_option_hedging/put_hedging_steps_report.md | `python -m pipelines.put_hedging_steps_report` |
| research/put_option_hedging/option_ladder_prices_probe.md | `python -m pipelines.build_report` |
| research/put_option_hedging/listed_put_prices_report.md | `python -m pipelines.listed_put_prices_report` |
| research/put_option_hedging/option_hedge_structures_probe.md | `python -m research.put_option_hedging.option_hedge_structures_probe --publish` |
| research/put_option_hedging/option_moneyness_optimisation.md | `python -m pipelines.option_grid_sweep --publish-only` |

## Evidence log

| Date | Source | What it showed |
|---|---|---|
| 2026-12-07 | Direct instruction about the console/accounting docs | One source line per paragraph applies to internal Markdown too; no fixed-width hard wrapping, unnecessary paragraph breaks or extra blank lines |
| 2026-10-19 | Corrections in session | Action-title headings; a sentence of context before each figure; "we previously established" openers; capitalised chart and axis titles |
| 2026-10-24 | Retitle request | "What this establishes, and what it does not" replaced by a full action title |
| 2026-11-12 | Hand edit, research/site/portfolio_manager_hub.md (in 8ab7f78) | Formal project description; "guardrails", "conviction", "risk impact across the wider portfolio"; verb-led card blurb; question folded into a sentence |
| 2026-11-12 | Hand edit, research/put_option_hedging/option_moneyness_optimisation.md (316f5a8) | Impersonal subjects replace "we"; "For instance,", "Furthermore,"; "demonstrated", "served to exhibit", "evidenced"; hedged modal "could contribute"; no em dashes; unwrapped paragraphs |
| 2026-11-12 | Hand edit, research/site/put_hedging_hub.md (uncommitted at time of reading), plus direct instruction | Card blurbs in first person narrating a progression ("Foundationally, I construct...", "Extending this idea further, I then..."); terse fragment list rejected as "too direct, no context"; findings teasers and bare questions removed; no full capitals in body text; "REAL" dropped from Data lines |
| 2026-11-12 | Hand edits (uncommitted), research/put_option_hedging/option_moneyness_optimisation.md and research/site/portfolio_manager_hub.md | Superlatives toned down ("matters to a significant degree", "valid measurement"); plain-language asides for parameters ("corresponding approximately to 1 quarter"); "e.g." lists in parentheses; rationale versus diversification alone; "historic levels and implied volatility" again replaces "real" |
| 2026-11-12 | Direct instruction | "Replace we with I" across the write-ups, figure lead-ins included |
| 2026-12-05 | Hand edit, README.md (1c4ed90) | "I seek to find structural hedges (e.g. put options) that can ballast a portfolio"; rationale hedged with "To the extent that ... may be insufficient"; "themes that complement each other"; "individual and portfolio-level risk" |
| 2026-12-05 | Direct instruction, README.md | Meta sentence ("the distinction between them is the first thing to understand") rejected as "AI slop"; concise yet insightful over detail that adds nothing; Title Case table headers and row labels; "Where to start"; style applies to the README |
| 2026-12-22 | Direct instruction, put_hedging_report.md | Labelled "Question / Answer / The hedge" opening rejected as "AI slop"; a normal abstract that asks the question, answers it with "I find that", and states the sample |
| 2026-12-25 | Direct instruction, put_hedging_report.md | "It needs to be clearer exactly what this table is showing": explain the rows, number the columns, define them beneath |
| 2026-12-26 | Direct instruction, put_hedging_report.md headings | Action titles over-used and AI-sounding; statement titles such as "Strategy design" are fine; claims are written out with their reason, using "monetising" and "effective cost basis" |
| 2026-12-27 | Direct instruction, put_hedging_report.md | "Approximately" before a number; sentence-case chart titles; no bold label with a full stop; "no cash is borrowed"; the worst 10% of cases belongs in the abstract |
| 2026-12-27 | Hand edit, put_hedging_report.md (db906b0) | An introductory sentence cut from three parts to two, with "motivation behind" and an "e.g." in brackets |
