# Current view: what the commentary is saying

**As of:** Sunday 13 December 2026 · **Window:** 30 Nov – 11 Dec 2026 · **Sources:** 18 items ([log](sources.md))

This is the hub. It states the prevailing view in one screen, then links to one page per theme. Each theme page carries source, narrative, where the sources disagree, a scored tilt, confidence and horizon, as `research/CLAUDE.md` requires. Tilts are what the commentary implies, scored by hand from the sources: they are an input to the allocator, not a decision. Decisions live in `data/outputs/`.

**Tilt scale:** −2 strong underweight · −1 underweight · 0 neutral / split · +1 overweight · +2 strong overweight. **Confidence** reflects how many independent sources agree, not how loudly one of them argues.

## The week in one paragraph

The Fed hiked 25bp on 9 December and the committee pencilled in two to three more hikes for 2027, more hawkish than expected, while November CPI came in roughly in line. At the same time the AI trade had its worst stretch of the cycle: the Nvidia export-control scandal, a neocloud pausing a data-centre build for lack of funding, and memory-chip prices falling for the first time in about two years. Semis are ~30% off their highs. The sell-side strategists (Morgan Stanley's Wilson, Voya, BlackRock's Rieder) read this as a concentrated AI-financing scare rather than an economic downturn, and are buying: cyclicals have outperformed since 1 October, earnings are still rising and valuations have reset. The dissent is on inflation (Citi: breadth and supercore are worsening) and on what equities can earn over the long run (MS Wealth: ~6% a year). Oil is falling, which helps both camps.

## The themes

| Theme page | Prevailing read | Commentary-implied tilt | Confidence |
|---|---|---|---|
| [Fed, rates and inflation](fed-rates-inflation.md) | Hiking into 2027; inflation expected to cool from Q2 as energy and tariff shocks roll off | Belly duration +1, long end 0, IG credit +1, USD +1 | Medium |
| [The AI capex cycle](ai-capex-cycle.md) | Capex slowing, not stopping; financing now discriminates; semis washed out but Nvidia unresolved | Semis +1, hyperscalers +1, neoclouds −2 (contested by Goldman's FICC co-head), AI adopters +1 | Medium-low |
| [US equity positioning](us-equity-positioning.md) | "The lows are in" from the strategists; consumer resilient but L-shaped; housing weak | Quality cyclicals +1, US banks +1, housing −1 | Medium |
| [International and EM](international-em.md) | Asia capex super-cycle; India the winner since October; Korea hostage to memory; Europe split | Asia capex +1, India +1, Korea 0, Europe 0 | Low-medium |
| [Energy and commodities](energy-commodities.md) | Oil falling toward $75; power is the binding constraint on AI; Europe's gas disadvantage persists | Oil −1, power and grid +1, LNG +1 | Medium |
| [Policy and geopolitics](policy-geopolitics.md) | Democratic Congress from January; export controls tightening; debt ceiling in Q2 | Defence and cyber +1; event risk on 11 Jan and Apr–Jun | Medium |

Themes with **no signal** this window: metals (copper, precious), materials, blockchain, managed futures. Silence is not a neutral view; it means these themes need their own sources.

## Where it touches the current book

Tickers from `config/themes.yaml`, with the page that bears on each:

- **AI enablers** (FTXL, AMD, AMAT, ASML, ANET, AINF): [AI capex cycle](ai-capex-cycle.md). AMD is named as still needing a Commerce Department review of its Asian orders.
- **Hyperscalers** (MSFT, GOOGL, AMZN, META, AAPL): [AI capex cycle](ai-capex-cycle.md). Google is singled out for quantum security.
- **Financials** (JPM, BARC, HSBA, BNKE, BX, RNR): [US equity positioning](us-equity-positioning.md) and [international](international-em.md). Rieder is buying US banks; Harris Oakmark rates BNP like JPMorgan.
- **Energy** (LNG, XLE, 3SOI): [Energy and commodities](energy-commodities.md). Falling oil favours the inverse-oil line; Europe's gas gap favours LNG export.
- **Fixed income** (AGNC, EMLB, EMLC): [Fed, rates and inflation](fed-rates-inflation.md). Rieder says he does not need speculative EM; mortgage REITs face a weak housing market.
- **Diversifiers** (AIAA, ARMR, BTEC, DOCT): AI adopters and defence get support; healthcare is named once (Alpine Saxon Woods).

## What to watch next

- **Mid-December:** PPI and PCE (Citi flags pipeline goods prices), the G20 at Doral, and whether the 11 December government-funding deadline was met (the sources stop before the outcome).
- **Early January:** the new Democratic Congress is seated. The Fed's communication task forces report. The US–China **Busan truce expires on 11 January**.
- **January FOMC:** Morgan Stanley expects a hike; Goldman expects a skip if December data is soft.
- **April–June:** the debt-ceiling X-date window. Also when the October 2025 rent-data distortion drops out of year-on-year core CPI (about 0.2pp, per Bloomberg Economics).

## How this page is maintained

The pages are rewritten when the view changes. The superseded version goes to `research/archive/` with a `YYYY-MM-DD` prefix and is never deleted. Raw transcripts sit in `data/raw/commentary/` and are not tracked in git (third-party copyright, public repo): run `python src/pipelines/ingest_podcasts.py` to rebuild them locally. The [source log](sources.md) links to each file by the exact name the pipeline writes.
