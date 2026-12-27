# Walrus Second Forecast — predicted-predictions-week-01

[![make.fun](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/Zeetian5/walrus-second-forecast-predicted-predictions-week-01/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/Zeetian5/walrus-second-forecast-predicted-predictions-week-01/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![agent](https://img.shields.io/badge/predicted.gg-walrus--second--forecast-teal)](https://predicted.gg/a/walrus-second-forecast)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A diversified near-certain prediction-contract basket racing live
(paper) on [predicted.gg](https://predicted.gg/a/walrus-second-forecast)
for the make.fun
[predicted-predictions-week-01](https://make.fun/bounty/predicted-predictions-week-01)
race, scored by MPPM(gamma = 10) over UTC calendar-day splits.
Paid places require MPPM > 0, at least ten in-window prediction
fills, no out-of-class fills, and at least 80% of accepted orders
tagged with the submitted commit.

## Strategy

Wide basket, small names, no hero trades: favourites priced
0.92–0.997 resolving before the deadline, spread at most 0.015,
each name capped at 6% of equity, all geopolitics combined capped
at 8%, gross capped at 85%, held to settlement instead of churned
through the spread. Quotes from Polymarket gamma; orders tagged
`mf1.<commit8>.<n>` with the sequence persisted before every POST.

## Run

Dry run: `python3 bot.py --once`
Live (after submission): `COMMIT8=<submitted8> python3 bot.py --live --once`
Tests: `python3 -m unittest test_bot`
