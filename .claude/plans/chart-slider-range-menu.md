# Chart slider: default from 2015, with a range menu

User request, 2026-12-19: the date slider under the console chart spans the whole price store (1962 onwards), which is too long to use. By default it should start in 2015, and a button with three stacked lines ("Toggle slider date range") should open a small menu to choose the slider's span, e.g. 1962 to 2026.

## Design

- **Store** `slider-extent` (local storage): `{"from": 2015, "to": null}`; `to: null` means the data end.
- **Button** ☰ left of the slider, tooltip "Toggle slider date range"; it opens a popover with From and To year drop-downs (every year the prices cover) and Apply / Reset.
- **One callback** owns the slider's `min`, `max` and `marks` (it replaces `_slider_scale`): span = the chosen years, widened to include the current window, so a range button such as "All" that starts before 2015 widens the slider instead of pinning both handles.
- Slider positions stay global trading-day indices, so `_sync_chart_dates` is unchanged.

## Files

- `app/pages/portfolio.py`: layout (button, popover, store), the span callback, the popover toggle.
- `app/assets/style.css`: button and popover styles.

## Progress Log

| Date | Step | Status | Notes |
|---|---|---|---|
| 2026-12-19 | Plan written | Done | Built in the same session at the user's request |
| 2026-12-19 | Built and checked in the browser | Done | Default span 2015-2026; ☰ menu opens; handles may now cross, which fixed "slider does not slide" (overlapping handles at 3M) |

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-19 | Widen the span to include the current window | A preset beyond the span would otherwise clamp both handles to one end |
| 2026-12-19 | allowCross=True, positions sorted in the sync callback | With a short window the end handle sat on top of the start one and could not move left, so the slider did nothing |
