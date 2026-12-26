When the task involves a strategy, hedge, backtest, trade blotter or return attribution, load the `strategy-simulation` skill before writing code. When it involves any chart, hover, legend or published page, load the `figure-conventions` skill. Often both apply.

When the task touches the SPY put-hedging research in any way, a question about its results included, load the `put-hedge-strategy` skill first. It holds the strategy's logic and the findings already tested.

Whether or not a skill has loaded:

- In the put hedge, every strike spends the same premium, so a deeper strike buys more puts and protects more in a crisis. Do not report otherwise without the checks in `put-hedge-strategy`.

- Look for an existing builder or helper first, and extend it with an option that is off by default. Do not write a private copy in one pipeline.
- Book every simulated trade as a fill, and read holdings and returns back from the fills.
- Give every reported strategy a trade blotter that shows what was traded, the numbers that triggered it, and the position left.
- Name in the reply what was reused, what was extended, and what is new.
