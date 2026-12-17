---
name: cryptyx-holdings
description: The CRYPTYX asset study for the crypto assets a user holds or watches - where each stands on its shorter and longer horizons, the historical outcomes of prior instances of similar readings, and what changed since last time. Use when the user asks for a CRYPTYX read of their crypto holdings or watchlist, e.g. "run a CRYPTYX check on my BTC, ETH and SOL".
---

# CRYPTYX: the asset study on your holdings

Follow the [CRYPTYX router](../cryptyx/SKILL.md).

## Each asset: the study

`get_coin_study` for one asset *(free, daily limit)* returns today's readings only:

- **tactical** (up to 30 days) and **structural** (90 days to a year) lenses. Each has a `state` (tactical: stretched, neutral or washed out; structural: constructive, neutral or weak), the rule that set it (`state_basis`) and `readings`. Every reading has its z-score (σ: z-score on a trailing 365-day window, per asset), a tag that follows from the z-score (Beyond −2σ to Beyond +2σ), its `reads_as` sentence and where it sits against the market (`pctl_market`). Readings marked `positioning` are funding or open-interest readings.
- **long_term**: the 365-day horizon, shown beside the lenses. It never sets a lens state.
- **volatility**: 7-day realised volatility and whether it is expanding or compressing.
- **standing** and **risk**: where today's return ranks among all prior returns on record, volatility and drawdowns.
- **history.label**: how much history the read covers. Quote it verbatim.
- `fit_line`: one line on how the two lenses fit.

The asset study returns no historical outcomes. Forward returns, the base rate and the hit rate of prior instances come only from `get_episode_study` *(free, 3 a day)*, with the preset that matches the question or custom conditions *(Pro)* that state the user's rule ([investigate](../cryptyx-investigate/SKILL.md)).

For several assets, call `get_coin_study` once per asset and keep the comparison to one short table.

How to present it:

1. Open with the `fit_line` and each lens's state, with its `state_basis` verbatim, in one or two sentences.
2. Name the two or three readings furthest from normal, by their `label`, with their z-score, tag and `reads_as` sentence.
3. Give the 7-day realised volatility and whether it is expanding, compressing or stable.
4. When the user asks for historical outcomes or forward returns, run `get_episode_study` and quote its number of prior instances, base rate, hit rate and `history.label`. If the user's rule does not name a reading or horizon, ask which before running it. If the episode study is not available to the account, relay its message and quote no forward returns. History, never a forecast.
5. Offer one next step.

## Recurring checks: lead with what changed

When the user checks the same assets on a schedule run by their own agent, open with what moved since the last check ("Since last week: …"). If nothing changed, say so in one line.

## Register

Concise and quantitative. Name readings by their `label` or `_display`, verbatim; never show a raw metric, signal or preset ID in prose. Describe what the engine shows. The user decides what to do.
