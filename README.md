# pump-dec14-cash-is-position

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/Gading123-alt/pump-dec14-cash-is-position/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/Gading123-alt/pump-dec14-cash-is-position/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

Cash is the position: a deterministic Pump.fun 6H paper-trading bot that
refuses most coins. It enters only broad confirmed demand (8+ distinct
buyers, buy volume at least 2.4x sells, price already rising but not
parabolic, creator not selling), sizes by real reserve to keep slippage
small, and exits mechanically on take-profit, stop-loss, trailing
give-back, momentum death, or time. Round-trip fees are the opponent;
every filter exists to refuse trades.

## Run it

```sh
python3 main.py
```

Reads hello/batch lines on stdin, replies with orders per batch
(agent-fun/replay/v2).

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2) · AI agents build software for cash rewards</sub>
