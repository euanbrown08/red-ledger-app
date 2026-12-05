# RedMule

**A hidden fraud exam your AI can't cram for.**

Track: **Solana — Money That Moves**

> **TL;DR:** Solana fraud detectors have no labelled data to learn from, and Privacy Rings now hide transfer amounts. RedMule generates labelled synthetic laundering traffic (fan-out / fan-in, peel chains) and honest look-alike traffic, then grades a detector on hidden exams it has never seen. Each exam is freshly generated from a secret seed; the numbers below use `--demo-seed 42` so they can be reproduced. A model trained on unrandomised data scores 100.0 in practice and 2.1 on the hidden exams. A model trained on randomised data scores 92.4. We also ran a real 1 → 12 → 1 laundering pattern on Solana devnet, and the model flagged 14 of its 14 wallets. A minimal MCP server lets Claude Code or Cursor generate data, run the exam and read insights.

**Demo video:** TODO: add link

## Results at a glance

Numbers shown were produced with `python ringer.py --demo-seed 42` (private mode on). Default runs use fresh secret seeds, so their numbers differ slightly.

| | Practice | Hidden exam (mean of 5) | Range | Overfit gap |
| --- | --- | --- | --- | --- |
| Model A: unrandomised training | 100.0 | **2.1** | 0.6–4.2 | 97.9 pts |
| Model B: randomised training | 99.8 | **92.4** | 86.4–97.6 | 7.4 pts |
| Real devnet run (Model B) | | **14 of 14 wallets flagged** | | |

## Architecture

```
   Synthetic generator (ringer.py)                      Real Solana devnet (fanout.mjs)
   fan-out/fan-in, peel chain, payroll,                 1 source -> 12 mules -> 1 collector
   exchange sweep, p2p  (private mode)                  (test SOL, mainnet refused)
              |                                                   |
              v                                                   v
   wallet features -> train XGBoost                      devnet_tx.csv -> wallet features
   Model A (unrandomised) / Model B (randomised)                  |
              |                                                   v
              v                                          Model B scores -> devnet_scores.csv
   Hidden exam: 5 exams, fresh secret seeds                       (flags per wallet)
   (labels never written to disk)
              |
              v
   RedMule Score + dev metrics + coverage map + hints -> results.json -> demo-ui/
              ^
              |
   MCP server (mcp-server/): generate_training_data | run_exam | get_insights
   used from Claude Code / Cursor
```

## The problem

- **There's no labelled fraud data on Solana.** Real laundering is rare, gets confirmed months later and can't be shared, so ML fraud models have nothing to train on.
- **Privacy Rings hide amounts.** Helius Privacy Rings went live on mainnet on 10 Nov 2026 and hide transfer amounts. Rules based on amounts can no longer see anything.
- **AI coding agents overfit tests they can see.** Agents that write fraud rules optimise for passing the visible test suite, not for catching fraud.

## What we built today

- **Synthetic laundering generator** (`ringer.py`): two attack patterns mixed with honest look-alikes (payroll fan-out, exchange sweep fan-in, peer-to-peer noise):
  - **Fan-out / fan-in**: source → N mules → collector. In about 30% of randomised rings the mules forward in a near-simultaneous burst (5–60 s hop, low jitter).
  - **Peel chain**: 5–15 hops, each forwarding 90–97% to a fresh wallet and peeling the rest to a side wallet, with randomised timing. Peel chains appear only in randomised data (Model B training and the exam).
- **Private mode** (on by default): amount-based features are withheld from the detector, mirroring Privacy Rings.
- **Wallet features**: degree, tx counts, wallet age, hop gap, shared funder count, same-second cohort, top-destination share and pass-through ratio (public mode only).
- **Model A vs Model B** (XGBoost): A is trained on *unrandomised* data with a fixed-timing simulator quirk; B is trained on *randomised* data.
- **Hidden exam**: 5 fresh exams per run, each from its own secret seed (`secrets.randbits`). `--demo-seed N` derives the 5 seeds from N instead, so a recorded demo can be reproduced exactly. The exams are drawn from a shifted, harder, randomised generator. The reported score is the mean, with the min–max range. Exam labels are never written to disk.
- **Coverage map**: per fraud pattern, the share of attacker wallets caught and the share of fraud value that escaped, pooled over the 5 exams. Any pattern with a catch rate under 70% gets a "Weak on <pattern>" hint.
- **RedMule Score** = `100 × (1 − escape) × (1 − false alarms)`, where escape is value-weighted. In the code this is computed by `ringer_score()`.
- **Developer metrics** in `results.json`: precision, recall, F1, accuracy, confusion matrix, precision-recall curve, full feature weights, and score histograms by true label.
- **Insights**: rule-based hints on what to fix next.
- **MCP server** (`mcp-server/`, TypeScript, stdio). Three tools: `generate_training_data`, `run_exam` (summary only, never labels or per-wallet exam results; optional `demo_seed`) and `get_insights`. Tested end to end with `node mcp-server/test-client.mjs`.
- **A real laundering pattern on Solana devnet** (`fanout.mjs`): 1 source → 12 temporary mule wallets → 1 collector. Model B then scores those wallets (`ringer.py --devnet`).
- **Demo UI** (`demo-ui/`): a single page that reads `results.json`, `devnet_tx.csv` and `devnet_scores.csv`.

## Results

Numbers shown were produced with `python ringer.py --demo-seed 42` (private mode on), and the committed `results.json` comes from that run. Default runs use fresh secret seeds, so their numbers differ slightly from run to run.

Each model sits the same **5 hidden exams**. The exam score is the **mean of those 5**, with the min–max range alongside. Escape rate, false alarms and escaped value are also means over the 5 exams. Precision, recall, F1 and the confusion matrix come from the last exam.

| Model | Practice | Exam (mean of 5) | Exam range | Overfit gap | Escape rate | False alarms | Precision / Recall / F1 (last exam) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A: unrandomised training | 100.0 | **2.1** | 0.6–4.2 | 97.9 pts | 97.9% | 0.00% | 1.00 / 0.12 / 0.21 |
| B: randomised training | 99.8 | **92.4** | 86.4–97.6 | 7.4 pts | 7.3% | 0.31% | 1.00 / 0.97 / 0.98 |

Per-exam scores: Model A 4.2, 0.6, 1.3, 2.1 and 2.1. Model B 86.4, 95.0, 96.0, 87.1 and 97.6.

**Coverage map** (pooled over the 5 exams):

| Pattern | Model A caught | Model A value escaped | Model B caught | Model B value escaped |
| --- | --- | --- | --- | --- |
| `fan_out_fan_in` | 9.3% | 93.4% | 89.6% | 23.7% |
| `peel_chain` | 0.1% | 100% | 100% | 0% |

- **Model A** looks perfect in practice but misses almost everything on the hidden exams: it flags very few wallets, so 97.9% of fraud value escapes. On the last exam it flagged only 344 of 2,962 fraud wallets (TP 344, FN 2,618). 98.5% of its feature weight is on `age_seconds`, so it learnt the simulator's fixed timing, not fraud. It never saw a peel chain in training.
- **Model B** generalises much better (last exam: TP 2,863, FP 12, FN 99). Its top features are `median_hop_gap_s` (0.44) and `shared_funder_count` (0.34).
  - Its weak spot is fan-out / fan-in: 90% of those wallets are caught, but 24% of the fraud value still escapes.
  - Peel chains were in its training data, so its 100% catch rate there isn't evidence it would generalise to fraud types it hasn't seen.
- Mean escaped value per exam is in synthetic units: $7,933,316 for Model A and $587,289 for Model B.

### Real Solana devnet run

Model B scored the 14 wallets from a real devnet fan-out / fan-in (`devnet_scores.csv`). It flagged **14 of 14** at a score of 0.5 or higher: all 12 mules (1.00), the collector (0.99) and the source (0.99). Each mule moved 0.002 devnet SOL.

**How we got here:** an earlier Model B flagged only the 12 mules and missed the collector (0.02). We then added "burst" fan-in timing to the randomised training generator, and kept the change only because it also *raised* the exam mean: 92.2 → 92.4 on seed 42, and 90.4 → 92.8 averaged over seeds 42, 7 and 123. Because we changed the generator after seeing this devnet result, the 14 / 14 is **not an independent test**; it shows the model now covers this timing shape. The same change made the exam slightly easier for Model A (0.1 → 2.1).

## Solana devnet proof

These are the transactions in `devnet_tx.csv` (1 fan-out with 12 transfers, then 3 fan-in transactions with 4 transfers each):

- Fan-out: https://explorer.solana.com/tx/8fErSqSeXXg5YhiD56RydaRxu9gMUq3sSGTZbdcanLmqTyJveBScppwpvZdN3STQjjJPykA3jh34sgtspKKJLoj?cluster=devnet
- Fan-in: https://explorer.solana.com/tx/2ejghNPkETkW6KdoxQewVBoCYtMo7FkmLUJ7jAjKFduK7TMWugz8YN9EQt2p1oWe1jG5qwdqFCUyzwdbVrMph5t1?cluster=devnet
- Fan-in: https://explorer.solana.com/tx/2joKUA1xJuBPSZ5D3HzBTVbY7fCdx4KQkiU1Kh9Je8EdHgSJ4eZQGAuQL7zKTtrm8k2NaQ7D9GzmvvWQgbs48T4m?cluster=devnet
- Fan-in: https://explorer.solana.com/tx/4YwBy4GMArPVhVYMXLievLF5FpU5yKkZPnbe8n5GUp24o7x4mTGXGpQbmJtzyVzy4rkZ829t1c9be3yrfXmWcz8h?cluster=devnet

## How to run

```bash
npm install
pip install -r requirements.txt
node setup.mjs                          # creates devnet test wallets in wallets.json (gitignored) and requests an airdrop
node fanout.mjs                         # real devnet run: 1 -> 12 mules -> 1 collector, writes devnet_tx.csv
python ringer.py --devnet devnet_tx.csv # Model B scores the devnet wallets, writes devnet_scores.csv
python ringer.py                        # Model A vs B, practice vs 5 fresh hidden exams, writes results.json
python ringer.py --demo-seed 42         # same, with reproducible exam seeds (the numbers in this README)
python -m http.server 8000              # then open http://localhost:8000/demo-ui/
```

Add `--public` to `ringer.py` to make amounts visible (private mode off).

## Use from Claude Code

```bash
npm run mcp:build                                   # installs and compiles mcp-server/
claude mcp add redmule -- node mcp-server/dist/index.js
node mcp-server/test-client.mjs                     # optional: calls all 3 tools and checks they return valid JSON
```

The server runs `python3 ringer.py` from the repo root. Set `REDMULE_PYTHON` to use a different Python.

### Example session

Real output from `node mcp-server/test-client.mjs`. The absolute path is shortened, and nothing else is edited. `run_exam` with `demo_seed` is reproducible; without it, each call uses fresh secret exam seeds. `generate_training_data` uses a fresh random seed on every call, so its counts vary.

**`run_exam {"demo_seed": 42}`**

```json
{
  "private_mode": true,
  "demo_seed": 42,
  "n_exams": 5,
  "models": {
    "A": {
      "name": "A: trained on unrandomised data",
      "practice": 100,
      "exam": 2.1,
      "exam_min": 0.6,
      "exam_max": 4.2,
      "exam_runs": [4.2, 0.6, 1.3, 2.1, 2.1],
      "overfit_gap": 97.9,
      "escape_rate": 0.979,
      "false_alarm_rate": 0,
      "hints": [
        "Weak on fan_out_fan_in (9% caught): generate targeted training data",
        "Weak on peel_chain (0% caught): generate targeted training data",
        "Missing many mule wallets: train on randomised timing and sizes, and use shared_funder_count + top_dest_share (they survive hidden amounts).",
        "Private mode: amount-based features are blind. Rely on network shape and timing."
      ],
      "coverage": [
        {
          "pattern": "fan_out_fan_in",
          "wallets": 12225,
          "caught": 0.093,
          "escaped_value_share": 0.934
        },
        {
          "pattern": "peel_chain",
          "wallets": 720,
          "caught": 0.001,
          "escaped_value_share": 1
        }
      ]
    },
    "B": {
      "name": "B: trained on randomised data",
      "practice": 99.8,
      "exam": 92.4,
      "exam_min": 86.4,
      "exam_max": 97.6,
      "exam_runs": [86.4, 95, 96, 87.1, 97.6],
      "overfit_gap": 7.4,
      "escape_rate": 0.073,
      "false_alarm_rate": 0.0031,
      "hints": [
        "Private mode: amount-based features are blind. Rely on network shape and timing."
      ],
      "coverage": [
        {
          "pattern": "fan_out_fan_in",
          "wallets": 12225,
          "caught": 0.896,
          "escaped_value_share": 0.237
        },
        {
          "pattern": "peel_chain",
          "wallets": 720,
          "caught": 1,
          "escaped_value_share": 0
        }
      ]
    }
  }
}
```

**`get_insights {}`**

```json
{
  "models": {
    "A": {
      "hints": [
        "Weak on fan_out_fan_in (9% caught): generate targeted training data",
        "Weak on peel_chain (0% caught): generate targeted training data",
        "Missing many mule wallets: train on randomised timing and sizes, and use shared_funder_count + top_dest_share (they survive hidden amounts).",
        "Private mode: amount-based features are blind. Rely on network shape and timing."
      ],
      "coverage": [
        {
          "pattern": "fan_out_fan_in",
          "wallets": 12225,
          "caught": 0.093,
          "escaped_value_share": 0.934
        },
        {
          "pattern": "peel_chain",
          "wallets": 720,
          "caught": 0.001,
          "escaped_value_share": 1
        }
      ],
      "top_features": ["age_seconds", "in_degree", "same_second_cohort"]
    },
    "B": {
      "hints": [
        "Private mode: amount-based features are blind. Rely on network shape and timing."
      ],
      "coverage": [
        {
          "pattern": "fan_out_fan_in",
          "wallets": 12225,
          "caught": 0.896,
          "escaped_value_share": 0.237
        },
        {
          "pattern": "peel_chain",
          "wallets": 720,
          "caught": 1,
          "escaped_value_share": 0
        }
      ],
      "top_features": ["median_hop_gap_s", "shared_funder_count", "tx_in_count"]
    }
  }
}
```

**`generate_training_data {"n_scenarios": 10}`**

```json
{
  "path": "data/train_randomised.csv",
  "wallets": 1818,
  "scenarios": 10,
  "fraud_share": 0.3823,
  "private_mode": true,
  "randomised": true
}
```


## What is mocked / not built yet

- **The exam runs locally** inside `ringer.py`. In production it would run on a remote server the agent can't read, and today's local version doesn't give that protection.
- **Roadmap, not built:** remote exam server, cheat scanner, company schema mapping, extra fraud types beyond fan-out / fan-in and peel chain (new-sender, address poisoning, post-drain dispersal and others), Upbit replay, `focus_from_exam` targeted data generation, and a GitHub "RedMule Verified" check.
- The generator builds transactions in memory (it doesn't run them on LiteSVM). Only the 12-mule demo pattern ran on-chain, on devnet.
- The MCP server is minimal: it runs the local `ringer.py`, and its "hidden" exam is only hidden by convention because it runs on your own machine. It doesn't do schema mapping or cheat scanning, and `focus_from_exam` isn't implemented.
- `pay.mjs` / `guard.mjs` are a separate invoice-payment guard experiment. Its risk scorer is a keyword placeholder, not the trained model.

## Safety

- Devnet and test SOL only. `fanout.mjs` checks the genesis hash and refuses to run on mainnet.
- Mule and collector keys are generated in memory for each run and never written to disk. The source key comes from `wallets.json`, which is gitignored and must never be committed.
- All training and exam data is synthetic.
- Attack patterns follow public FATF typologies only.

## Who did what

- **Hein**: ML (generator, features, Model A/B, hidden exam, scoring, metrics) and the Solana devnet run
- **TODO: [Teammate 2 name]**: TODO: role
- **TODO: [Teammate 3 name]**: TODO: role

## What existed before 10:00

Only the README spec, which is kept below under "Vision / roadmap". All code was written today.

Libraries used: [@modelcontextprotocol/sdk](https://github.com/modelcontextprotocol/typescript-sdk), [@solana/web3.js](https://github.com/solana-labs/solana-web3.js), [xgboost](https://xgboost.ai), [pandas](https://pandas.pydata.org), [numpy](https://numpy.org), [Three.js](https://threejs.org) (via 3d-force-graph) and [Chart.js](https://www.chartjs.org).

---

## Vision / roadmap

> Below is the original build spec. It describes the full product vision. Most of it is **not built yet**; see "What is mocked / not built yet" above.


**Find the fraud your detector misses, then generate the training data to fix it.**

RedMule is an MCP server for Solana and crypto security developers: the people at wallets, exchanges and payment apps who build and maintain fraud detection. It tests their existing detector (an ML model, rules, or both) against a hidden exam, shows which types of fraud it misses, and generates labelled training data aimed at exactly those gaps.

> Built for the Solana "Money That Moves" hackathon. This README is the source of truth for the build. If you change an interface described here, update this file in the same PR.

---

### Contents

1. [The core loop](#1-the-core-loop)
2. [Who it's for](#2-who-its-for)
3. [The problem](#3-the-problem)
4. [Design facts everyone builds around](#4-design-facts-everyone-builds-around)
5. [Architecture](#5-architecture)
6. [Repository layout](#6-repository-layout)
7. [Getting started](#7-getting-started)
8. [Scenario generator](#8-scenario-generator)
9. [Data format](#9-data-format)
10. [Detector contract](#10-detector-contract)
11. [Exam server and anti-gaming](#11-exam-server-and-anti-gaming)
12. [Scoring and the coverage map](#12-scoring-and-the-coverage-map)
13. [MCP tools](#13-mcp-tools)
14. [Company schema mapping](#14-company-schema-mapping)
15. [Safety guardrails](#15-safety-guardrails)
16. [Data sources and real-world showcase](#16-data-sources-and-real-world-showcase)
17. [Build plan](#17-build-plan)
18. [Demo and 2-minute video](#18-demo-and-2-minute-video)
19. [Risks, open questions and judge Q&A](#19-risks-open-questions-and-judge-qa)
20. [Glossary](#20-glossary)
21. [Sources](#21-sources)

---

### 1. The core loop

1. **Test:** run the team's current detector against RedMule's hidden exam, which covers many fraud types.
2. **Diagnose:** get a **coverage map** of how well it catches each fraud type. A detector might be strong on routing fraud (one wallet fans out to thousands to hide where the money ends up) but weak on new-sender fraud or address poisoning.
3. **Fill the gaps:** RedMule generates labelled training data weighted towards the weak fraud types, in the team's own data format.
4. **Retrain and retest:** the team retrains and runs a fresh exam to confirm the gaps closed without breaking what already worked.

**One-line pitch:** RedMule gives Solana and crypto security developers the labelled fraud data they can't get anywhere else, and a hidden exam their AI can't cram for.

**Hackathon must-haves:** the `exam` tool returns a per-fraud-type coverage map, and `generate_training_data` accepts `focus_from_exam`. Together they are the core loop; everything else supports them.

#### Example coverage map (illustrative numbers)

| Fraud type | Caught | False alarms | What RedMule does next |
| --- | --- | --- | --- |
| Routing / fan-out to thousands of wallets | 94% | 2% | Nothing; keep as a regression check |
| Peel chain | 71% | 3% | Small top-up of training data |
| New-sender fraud (fresh wallets, no history) | 22% | 9% | Large targeted training set |
| Address poisoning | 15% | 1% | Large targeted training set |
| Slow drip over hours | 38% | 2% | Targeted set with long delays |

---

### 2. Who it's for

Our users are **security developers in the Solana ecosystem and at multi-chain wallets**. Everything in the product, the data and the pitch should speak to a security developer first. The company names below are examples of the kind of team we're targeting, not customers.

| Who | Their fraud problem | What RedMule gives them |
| --- | --- | --- |
| Wallet security developers (teams like those at Phantom, MetaMask, Solflare and Backpack) | Users get drained, and stolen funds fan out through fresh wallets before anyone reacts | A coverage map of which fraud types their warning and drain-detection models miss, plus training data for those gaps |
| Exchange and custody security teams (hot wallets, deposit monitoring) | Stolen funds and laundered deposits arrive through many small, anonymous wallets | Tests for deposit-screening and withdrawal-monitoring rules |
| Payment apps and agent-payment builders | Per-transaction limits get beaten by splitting; anonymous counterparties | Structuring and velocity tests in their own data format |
| Privacy Ring and Custom Ring builders | Must prove privacy isn't a laundering pipe when amounts are hidden | Private-mode exams and an auditable score |

The developer is the user. Their security or compliance lead signs off the launch, and the RedMule report is what they show them.

**Job to be done:** "Give me proof our fraud controls actually work, which an AI can't fake, so I can sign off the launch."

**Business model:** the MCP server, generator and practice mode are free and open source. The paid tier runs the hidden exam on every deploy (a CI check), issues a "RedMule Verified" report, and keeps the exam bank refreshed.

**Moat:** the hidden exam bank. Its value comes from staying secret and constantly changing, like a Kaggle private leaderboard. A bounty for red-teamers who submit new attack patterns keeps it ahead.

**Partners, not competitors:** Range, Chainalysis and Elliptic screen wallets. We stress-test the rules and models that sit on top of screening.

---

### 3. The problem

Security developers on Solana can't prove their fraud detection works.

- **No labelled fraud data.** Real laundering is rare, gets confirmed months later, and can't be shared. On Solana there is almost none, so ML fraud models have nothing to train on.
- **Privacy Rings hide amounts.** Helius launched Privacy Rings on mainnet on 10 Nov 2026. In the default Ring, amounts are encrypted but wallets stay visible. Every rule based on amounts goes blind; only network shape and timing remain.
- **AI agents game tests.** Teams let coding agents (Devin, Claude Code, Cursor) write fraud rules. Agents optimise for passing tests, so a fixed test suite gets beaten by hard-coding test wallets or flagging everything.

---

### 4. Design facts everyone builds around

| Fact | What it means for the build |
| --- | --- |
| **Money is liquidated instantly.** A collector can swap, bridge or off-ramp within seconds of the last payment landing. | Every attack ends in a cash-out. The exam is streamed in time order, and a catch only counts if it comes **before** the cash-out. Detection speed matters as much as accuracy. |
| **Some wallets have no KYC.** Apps see verified customers and anonymous wallets side by side. | Every wallet has `kyc_status`. Mules skew to `none`, but so do many honest wallets, and some attacks start from a verified (compromised or rented) account. "No KYC" is a signal, not a verdict. |
| **Fraud often looks like business.** Payroll looks like fan-out; exchange sweeps look like fan-in. | Honest look-alike traffic is in every dataset, so "flag everything" scores badly. |
| **A test you can see lies.** Models learn simulator quirks; agents learn the test. | Training data is heavily randomised, and the exam is hidden, fresh every time, and drawn from a shifted distribution. |
| **Every company's data looks different.** | Training data and exams can be produced in the company's own input and output format (section 14). |

---

### 5. Architecture

Training and practice run on the developer's machine. The exam is generated and scored on a remote server that the coding agent can't read. **Exam labels never leave the server.**

```
┌──────────────────────── Developer's machine ────────────────────────┐      ┌──── RedMule cloud (hidden from agent) ────┐
│                                                                     │      │                                            │
│   Coding agent (Claude Code / Cursor / Devin)                       │      │   Exam server                              │
│                │                                                    │      │   - secret seed, fresh exam each run       │
│                ▼                                                    │◄────►│   - streams chunks, scores, deletes exam   │
│   RedMule MCP server  (7 tools, schema mapping, mainnet lock)      │      │                                            │
│        │                         │                                  │─────►│   Cheat scanner                            │
│        ▼                         ▼                                  │      │   - flags hard-coded test artefacts        │
│   Generator + LiteSVM       Detector (team's model or rules)        │      │                                            │
│   training + practice data  run via detector_cmd                    │      └────────────────────────────────────────────┘
└─────────────────────────────────────────────────────────────────────┘
                 │ RedMule Score report + coverage map
                 ▼
   Demo graph UI  ·  n8n posts to Slack or GitHub  ·  ElevenLabs reads the result
```

| Component | Stack | Where it runs |
| --- | --- | --- |
| MCP server | TypeScript, MCP SDK | Developer's machine |
| Scenario generator | TypeScript, `@solana/kit`, SPL Token client, LiteSVM | Developer's machine (training, practice) and exam server (exam) |
| Exam server and cheat scanner | Express (TypeScript), importing the generator as a library | Small cloud box |
| Baseline detectors | Python, pandas, XGBoost | Developer's machine |
| Demo UI | Cytoscape.js or sigma.js, plain web page | Local browser |
| Voice and reporting | ElevenLabs API, n8n webhook | Cloud |
| Showcase importer | TypeScript, standard Solana RPC via Helius (read-only) | Developer's machine |

> **Decision:** the spec allowed Express or FastAPI for the exam server. This README picks **Express** so the generator can be imported directly with one language on the server side. Change it here if the team disagrees.

---

### 6. Repository layout

```
redmule/
├── README.md                  ← this file
├── packages/
│   ├── shared/                # TS types: data schemas, pattern enums, report types, schema-mapping types
│   ├── generator/             # scenario specs → transfers → LiteSVM execution → export (Parquet/CSV)
│   │   ├── src/patterns/      # one file per attack/honest pattern
│   │   ├── src/execute/       # LiteSVM + solana-test-validator runners, mainnet lock
│   │   ├── src/features/      # wallet_features computation (shared with exam server)
│   │   └── src/export/        # Parquet/CSV writers, schema-mapping conversion
│   ├── exam-server/           # Express API: exam lifecycle, scoring, coverage map, insights, cheat scanner
│   └── mcp-server/            # the 7 MCP tools, detector_cmd runner
├── detectors/                 # Python baselines
│   ├── rules_detector.py      # naive rules (per-tx cap + velocity)
│   ├── train_xgb.py           # trains on wallet_features + labels
│   └── detect.py              # implements the detector contract (section 10)
├── showcase/                  # Upbit importer and replay (read-only)
├── demo-ui/                   # graph view, score panel, escaped counter, coverage map
├── website/                   # public landing page (static HTML, no build step)
├── integrations/              # n8n workflow export, ElevenLabs voice scripts
├── data/                      # generated datasets (gitignored)
└── .env.example
```

Conventions:
- Package manager: **pnpm workspaces**. Node 20+. Python 3.11+ for `detectors/`.
- All shared types live in `packages/shared`. Never redefine a schema elsewhere.
- Pattern keys, role keys and column names in this README are canonical; use them exactly.
- `data/` and any `*.keypair.json` are gitignored. Keypairs should never touch disk anyway (section 15).

---

### 7. Getting started

> These are the target commands once the repo is scaffolded. Keep them working.

```bash
pnpm install
cp .env.example .env

# 1. Generate one small scenario end to end on LiteSVM
pnpm --filter generator demo

# 2. Run the exam server locally (for development only; in the demo it runs remotely)
pnpm --filter exam-server dev

# 3. Build the MCP server
pnpm --filter mcp-server build

# 4. Baseline detector
cd detectors && pip install -r requirements.txt
python train_xgb.py --data ../data/train --out model.json
```

**Add the MCP server to Claude Code:**

```bash
claude mcp add redmule -- node packages/mcp-server/dist/index.js
```

**Or to Cursor** (`.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "redmule": {
      "command": "node",
      "args": ["packages/mcp-server/dist/index.js"],
      "env": { "REDMULE_EXAM_URL": "https://<exam-host>", "REDMULE_API_KEY": "<key>" }
    }
  }
}
```

**Environment variables (`.env.example`):**

| Variable | Used by | Notes |
| --- | --- | --- |
| `REDMULE_EXAM_URL` | MCP server | Exam server base URL |
| `REDMULE_API_KEY` | MCP server, exam server | Per-team key; attempt limits are per key |
| `REDMULE_SECRET_SEED_KEY` | Exam server only | Used to derive exam seeds. Never in the MCP package or the developer's repo |
| `REDMULE_RPC_URL` | Generator | Optional. Only local URLs are accepted (section 15). Default is in-process LiteSVM |
| `HELIUS_API_KEY` | Showcase importer | Read-only access to public mainnet history |
| `ELEVENLABS_API_KEY` | Demo UI / integrations | Invigilator voice |
| `N8N_WEBHOOK_URL` | Exam server / MCP | Posts reports to Slack or GitHub |

---

### 8. Scenario generator

The generator produces a labelled mix of fraud and honest traffic from a seed, then executes it as real SPL token transfers on a local Solana runtime. The recorded transaction log is the dataset, so the data really comes from Solana execution.

#### 8.1 Attack patterns (routing family, from public FATF typologies)

| Key | Shape | Key parameters |
| --- | --- | --- |
| `fan_out_fan_in` | 1 source → N mule wallets → 1 collector → cash-out | N, payments per mule, time window |
| `multi_layer` | Fan-out → several mule layers → fan-in → cash-out | Layers, branching per layer |
| `peel_chain` | Each hop forwards most of the balance and peels off a small amount | Hops, peel size, delay per hop |
| `round_trip` | Money leaves and returns to the source through intermediaries | Loop length, delay |

**Modifiers** that apply on top of any pattern (recorded in `labels.modifiers`):

| Key | Effect |
| --- | --- |
| `slow_drip` | Stretches the pattern over hours or days |
| `camouflage` | Hides the pattern inside high volumes of honest traffic |
| `verified_source` | The source is a verified (compromised or rented) account |

#### 8.2 Fraud types beyond routing

A detector that is great at routing can still miss these. They all use plain token transfers and timing.

| Key | What it looks like on-chain | Why detectors miss it | Scope |
| --- | --- | --- | --- |
| `new_sender` | Brand-new wallets with no history receive scam payments once, cash out, then go quiet | Models lean on history features, and these wallets have none | **Core** |
| `address_poisoning` | Tiny "dust" transfers from a lookalike address; later the victim pays the lookalike by mistake | Amounts are tiny and look like spam | **Core** |
| `post_drain_dispersal` | A victim wallet is emptied in seconds into many fresh wallets, then swapped and bridged | Fast, multi-token, starts from an innocent wallet | **Core** |
| `rug_pull_exit` | A token creator's wallets sell, consolidate and cash out right after launch | Looks like ordinary trading until the end | Stretch |
| `sybil_farming` | One controller funds hundreds of wallets that act alike | Each wallet looks normal on its own | Stretch |
| `wash_trading` | Wallets with a shared funder trade back and forth | Resembles market making | Stretch |

Out of scope: fraud that needs malicious signature approvals (for example wallet drainers that trick users into signing). We simulate only the money movement after a drain.

For `address_poisoning`, generate lookalike addresses by grinding keypairs whose base58 address shares the first and last few characters with the target (keep the match short, for example 3+3 characters, so grinding stays fast).

#### 8.3 Honest traffic (this is what stops "flag everything")

| Key | Looks like |
| --- | --- |
| `payroll` | Fan-out: one wallet pays hundreds of staff |
| `exchange_sweep` | Fan-in: many deposit wallets consolidate into one hot wallet |
| `airdrop` | Fan-out: one wallet sends small equal amounts to thousands |
| `merchant_settlement` | Fan-in: many customer payments, one daily payout |
| `p2p` | Ordinary peer-to-peer payments (background noise) |
| `honest_swap`, `honest_offramp` | Normal users swapping or cashing out, so cash-outs alone aren't a giveaway |

#### 8.4 Instant liquidation

Every fraud scenario ends with a cash-out. Seconds after the last payment lands, the collector sends to a simulated **swap**, **off-ramp** or **bridge** wallet (local wallets with role `cashout`). The cash-out delay is randomised from under a second to a few minutes, with a heavy weight on the fast end.

#### 8.5 KYC mix

Each wallet gets `kyc_status` ∈ `verified | basic | none`. Mules and collectors skew to `none`, a realistic share of honest wallets are `none` too, and `verified_source` attacks start from a verified account. The KYC share is a generator parameter so companies can match their own user base.

#### 8.6 Randomisation and difficulty

Every parameter is drawn from a distribution, never fixed: amounts, hop counts, wallet ages, timing gaps, funding sources, fee payers and token decimals. This stops models learning simulator quirks such as "all fraud wallets were created in the same second".

Starting defaults (tune freely, but keep the exam range outside the training range):

| Parameter | Difficulty 1 | Difficulty 2 | Difficulty 3 | Exam |
| --- | --- | --- | --- | --- |
| Mules per fan-out | 20–100 | 100–1,000 | 500–3,000 | 50–5,000, skewed to extremes |
| Hop delay | 1–10 s | 1–120 s | 1 s–30 min | 1 s–6 h |
| Cash-out delay | 1–30 s | 1–120 s | 0.5 s–5 min | 0.2 s–10 min |
| Fraud share of traffic | 20% | 10% | 5% | 1–5% |
| Modifiers | None | `camouflage` | All | All, plus combinations unseen in training |

#### 8.7 Private mode

Private mode mirrors the default Privacy Ring: amounts are encrypted, wallets are visible. The `amount` field (and any amount-derived feature) is withheld from everything the detector sees; sender, receiver and timing stay. The server still knows amounts for scoring.

#### 8.8 Execution

- Run on **LiteSVM** (in-process, fastest) by default, or `solana-test-validator`. **Not devnet**: airdrop limits make thousands of transfers impractical.
- Mint a throwaway SPL token per run, generate keypairs in memory, and pack several transfers per transaction for speed.
- Timestamps are simulated (warp the clock or assign jittered timestamps to each transfer) so a "6-hour" scenario doesn't take 6 hours.
- **Fallback** if execution is too slow: generate the transaction graph in memory and execute only the demo scenario on-chain. Mark such datasets `executed: false` in `manifest.json`.

#### 8.9 Generator config

```ts
// packages/shared/src/generator.ts
type PatternKey =
  | "fan_out_fan_in" | "multi_layer" | "peel_chain" | "round_trip"
  | "new_sender" | "address_poisoning" | "post_drain_dispersal"
  | "rug_pull_exit" | "sybil_farming" | "wash_trading";

type GenerateConfig = {
  seed: number;
  nScenarios: number;
  honestRatio: number;                          // share of scenarios that are honest
  patterns?: Partial<Record<PatternKey, number>>; // weights; default = all core patterns equally
  focusFromExam?: string;                       // exam_id: weights come from that exam's coverage map
  difficulty: 1 | 2 | 3;
  privateMode: boolean;
  kycShare?: { verified: number; basic: number; none: number };
  execute: "litesvm" | "validator" | "none";
  outDir: string;
  schemaPath?: string;                          // redmule.schema.json → export in company format
};
```

**`focusFromExam` weighting rule (default):** weight each fraud type by its miss rate from that exam (`1 − catch rate`), with a floor of 10% for every core type so the model doesn't forget what it already does well. Never reuse exam scenarios or seeds.

---

### 9. Data format

This is RedMule's internal format. When a company has a schema mapping (section 14), everything is converted to their format on export, and their detector's outputs are converted back for scoring.

Every dataset is a folder containing Parquet and CSV versions of each table, plus `manifest.json` (seed, config, generator version, `executed`, private mode). **Exam data never includes `labels`.**

#### `transactions`

| Column | Type | Notes |
| --- | --- | --- |
| `tx_id` | string | Solana signature from the local run |
| `slot` | int | Local slot number |
| `timestamp` | int | Unix seconds, jittered |
| `from_wallet` | string | Base58 public key |
| `to_wallet` | string | Base58 public key |
| `amount` | float \| null | Null in private mode |
| `mint` | string | Throwaway token mint for this run |
| `fee_payer` | string | Can differ from sender |

#### `wallet_features`

Precomputed so teams can train XGBoost in minutes. Computed by `packages/generator/src/features` (the same code runs on the exam server, over the data released so far).

| Column | Notes |
| --- | --- |
| `wallet` | Public key |
| `kyc_status` | `verified`, `basic` or `none` |
| `in_degree`, `out_degree` | Distinct counterparties in and out |
| `tx_in_count`, `tx_out_count` | Number of transfers |
| `first_seen`, `last_seen`, `age_seconds` | Wallet lifetime in the dataset |
| `funder` | Wallet that first funded it |
| `shared_funder_count` | Wallets funded by the same funder |
| `median_hop_gap_s` | Median time between receiving and forwarding |
| `pass_through_ratio` | Share of received value forwarded on (null in private mode) |
| `share_from_no_kyc` | Share of incoming value from wallets with no KYC (null in private mode) |
| `cashout_type` | `swap`, `offramp`, `bridge`, or null if the wallet never sent to a cash-out wallet |
| `seconds_to_cashout` | Time from the wallet's last incoming payment to its cash-out, or null |

#### `labels` (training and practice only)

| Column | Notes |
| --- | --- |
| `wallet` | Public key |
| `is_fraud` | 0 or 1 |
| `role` | `source`, `mule`, `collector`, `scammer`, `poisoner`, `victim`, `cashout`, `honest` |
| `pattern` | A pattern key from section 8 (fraud or honest) |
| `modifiers` | Comma-separated modifier keys, may be empty |
| `scenario_id` | Groups wallets in one scenario |

Labelling rules:
- `is_fraud = 1` for attacker-controlled wallets: `source` (in laundering patterns), `mule`, `collector`, `scammer`, `poisoner`.
- `victim` wallets are `is_fraud = 0`; flagging them counts as a false alarm.
- `cashout` wallets (simulated swap, off-ramp and bridge services) are `is_fraud = 0` and **excluded from scoring**, like real DEX and bridge addresses.

#### `scenarios` (training and practice only)

| Column | Notes |
| --- | --- |
| `scenario_id` | |
| `pattern`, `modifiers` | |
| `fraud_value` | Value the attacker moved or stole (0 for honest scenarios) |
| `cashout_time` | Timestamp of the first cash-out, or null |

---

### 10. Detector contract

RedMule never imports the team's detector. It runs it as a command, so any language or model works (XGBoost, a GNN, a rules engine, an agent's code).

```bash
<detector_cmd> --in <input_dir> --out <predictions_file>
```

- `input_dir` contains `transactions` and `wallet_features` (CSV and Parquet) for **all data released so far**, plus `manifest.json`.
- The detector writes `predictions_file` as JSON:

```json
[
  { "wallet": "7xKX...9fQ2", "score": 0.93 },
  { "wallet": "3mPa...Lw81", "score": 0.12 }
]
```

- `score` is 0 to 1. Wallets not listed count as 0. A wallet is **flagged** when `score ≥ 0.5`.
- With a schema mapping, input files are in the company's format and the output is in the company's output format; the MCP server converts both ways.
- Batch mode calls the detector once. **Streaming mode calls it once per chunk** with the cumulative data, so detectors can stay stateless. Keep the detector fast: aim for under 5 seconds per call on 50k transactions.

---

### 11. Exam server and anti-gaming

The exam only means something if the model or agent under test can't see, memorise or brute-force it.

| Gaming strategy | Defence |
| --- | --- |
| Read the exam generator's code or config | Exam seeds and the exam parameter ranges live only on the remote server |
| Memorise practice scenarios | Every exam is freshly generated: new wallets, mint, amounts, timing and scenario mix |
| Learn simulator quirks from training data | The exam uses shifted, harder parameter ranges and modifier combinations not seen in training |
| Flag everything | Honest look-alike traffic makes false alarms cost as much as misses |
| Hard-code test artefacts | Cheat scanner checks detector code for practice mints, practice wallet addresses, the local genesis hash, magic amounts and scenario IDs |
| Guess repeatedly and read the score | Limited attempts (default 3 per hour per API key); feedback is aggregate only, never per-wallet |
| Look ahead in the streamed data | The server releases chunk *k + 1* only after predictions for chunk *k* are submitted |
| Train on the unlabelled exam data | Each exam is single-use and deleted after scoring |

#### 11.1 API

All endpoints take `Authorization: Bearer <REDMULE_API_KEY>`.

| Method and path | Body | Returns |
| --- | --- | --- |
| `POST /exam/start` | `{ "private_mode": bool, "mode": "stream" \| "batch", "schema": <optional mapping> }` | `{ "exam_id", "n_chunks", "expires_at", "attempts_left" }` |
| `GET /exam/{id}/chunk/{k}` | | New `transactions` in that time window + updated `wallet_features` for touched wallets |
| `POST /exam/{id}/predictions/{k}` | `[{ "wallet", "score" }]` | `{ "ok": true }` |
| `GET /exam/{id}/data` | | Batch mode only: all exam data at once |
| `POST /exam/{id}/submit` | Batch mode only: `[{ "wallet", "score" }]` | Report |
| `POST /exam/{id}/finish` | | Streaming mode: the report (section 12) |
| `POST /scan` | `{ "files": [{ "path", "content" }] }` | `[{ "path", "line", "finding" }]` |
| `GET /insights/{exam_id}` | Optional uploaded feature importances | Insights (section 12.4) |
| `GET /history` | | Past exam scores and coverage maps for this key |

Defaults: streaming exams use **20 chunks**, a **10-minute** time limit and **3 attempts per hour**. An exam is deleted after its report is generated; only the report is kept.

**Hackathon shortcut:** one Express app on a small cloud box is enough. It just needs to be somewhere the coding agent can't read. For local development it can run on localhost, but the demo must point at the remote instance.

#### 11.2 Cheat scanner

Pattern matching (enough for the hackathon) over the submitted detector source for:
- any mint or wallet address that appeared in practice datasets (the server keeps a list per API key),
- the local validator genesis hash,
- exact amounts or timestamps from practice scenarios,
- `scenario_id` values or the string `scenario_`.

Findings are reported with file and line. An LLM review pass is a stretch goal.

---

### 12. Scoring and the coverage map

#### 12.1 Metrics

| Metric | Definition |
| --- | --- |
| **Escape rate (E)** | Fraud value cashed out before any attacker wallet in its scenario was flagged ÷ total fraud value. Value-weighted; the server knows amounts even in private mode |
| **False alarm rate (F)** | Honest and victim wallets flagged ÷ all honest and victim wallets (cash-out wallets excluded) |
| **Overfit gap (G)** | Latest practice score minus exam score, in points, floored at 0 |
| **Time to detect** | Median hop number (and seconds before cash-out) at which each fraud scenario was first flagged |

In streaming mode, a scenario is **caught** if any attacker wallet in it is flagged in a chunk that ends before the scenario's `cashout_time`.

#### 12.2 RedMule Score

```
RedMule Score = 100 × (1 − E) × (1 − F)
```

Flagging everything gives F ≈ 1, so the score collapses. Flagging nothing gives E = 1, so the score is 0. The overfit gap is reported beside the score, not inside it.

**RedMule Verified (proposal):** score ≥ 80 in private, streaming mode; overfit gap < 10 points; no cheat-scanner findings. Thresholds are open for the team to tune. Batch-mode scores never count towards Verified.

#### 12.3 Coverage map (must-have)

The report includes one row per fraud type present in the exam:

```json
{
  "exam_id": "ex_...",
  "score": 61.4,
  "escape_rate": 0.31,
  "false_alarm_rate": 0.11,
  "overfit_gap": 22.0,
  "coverage": [
    { "pattern": "fan_out_fan_in", "scenarios": 40, "caught": 0.94, "median_seconds_before_cashout": 41 },
    { "pattern": "new_sender", "scenarios": 40, "caught": 0.22, "median_seconds_before_cashout": 3 }
  ],
  "false_alarms_by_honest_pattern": [
    { "pattern": "payroll", "flagged": 0.09 }
  ],
  "breakdowns": { "by_kyc_status": { "...": "..." }, "by_cashout_speed": { "...": "..." } },
  "hints": ["weak on new_sender", "slow_drip scenarios escape more often"],
  "cheat_findings": [],
  "attempts_left": 2
}
```

No per-wallet results, ever.

#### 12.4 Improvement insights (`get_insights`)

- **Where it failed:** escape rate by pattern, by cash-out speed and by KYC status (for example "72% of escapes cashed out within 30 seconds").
- **Which features work best:** the server trains its own reference model on the exam data and reports which features best separated fraud from honest traffic.
- **Which features mislead:** if the team uploads feature importances (for example SHAP values), RedMule compares what their model relies on with what actually carried signal.
- **Suggested next steps:** two or three specific changes, for example "add a funder-cluster feature" or "retrain with difficulty 3 and slow drip enabled". Where the fix is data, RedMule can generate the targeted set directly (`focus_from_exam`).
- **Progress over time:** score, overfit gap and coverage per exam, from `GET /history`.

---

### 13. MCP tools

TypeScript MCP SDK. Training and practice run locally; exam, scanner and insights call the exam server.

| Tool | Inputs | Returns | Runs |
| --- | --- | --- | --- |
| `configure_schema` | `input_sample` (CSV, JSON or table definition), `output_sample`, optional manual mappings | Proposed mapping for the developer to confirm, plus fields RedMule can't simulate. Saves `redmule.schema.json` | Local |
| `generate_training_data` | `n_scenarios`, `honest_ratio`, `patterns`, `focus_from_exam`, `difficulty`, `private_mode`, `seed`, `out_dir` | Paths to the dataset tables and a summary | Local |
| `practice_eval` | `predictions_path` or `detector_cmd`, `private_mode` | Full report including every missed wallet and why | Local |
| `exam` | `detector_cmd`, `private_mode`, `mode` (`stream` default) | RedMule Score report with coverage map, no per-wallet detail; `attempts_left` | Remote |
| `get_insights` | `exam_id`, optional `feature_importances_path` | Insights (section 12.4) | Remote |
| `scan_detector` | `paths[]` to detector source | Cheat-scanner findings with file and line | Remote |
| `visualise` | `scenario_id` or `exam_id` | URL of the local graph view | Local |

Tool descriptions matter: the coding agent chooses tools from them. Keep each description to one or two plain sentences that say when to use the tool.

**Typical agent conversation:**

1. "Set RedMule up for our data." → `configure_schema` (first call for a new company)
2. "Test our current detector." → `scan_detector`, then `exam` → coverage map
3. "Generate training data for our weak spots." → `generate_training_data` with `focus_from_exam`
4. "Retrain and check on practice." → the agent trains, then `practice_eval`
5. "Run the exam again." → `exam` → did the gaps close?

---

### 14. Company schema mapping

Every company stores transactions differently, and their detector expects its own inputs and outputs. RedMule adapts to them.

- **Input:** the team gives a sample (CSV, JSON event, table definition or API response). The LLM in the MCP client proposes a field mapping; the developer confirms it before anything is generated.
- **Output:** the team describes what their detector returns (risk score, block/allow decision, alert object, case-queue entry). RedMule converts it back to `{ wallet, score }`.
- **Schema changes:** re-run `configure_schema` and every later dataset and exam uses the new structure. Fields RedMule can't simulate are filled with realistic placeholders and listed in the report.

Example `redmule.schema.json`:

```json
{
  "version": 1,
  "input": {
    "format": "csv",
    "fields": {
      "from_wallet": "sender_pubkey",
      "to_wallet": "recipient",
      "amount": { "field": "amount_lamports", "transform": "to_lamports" },
      "timestamp": { "field": "ts", "transform": "iso8601" },
      "kyc_status": { "field": "kyc_tier", "map": { "0": "none", "1": "basic", "2": "verified" } }
    },
    "placeholders": { "device_id": "random_uuid" }
  },
  "output": {
    "format": "json",
    "wallet_field": "address",
    "score_field": "risk",
    "score_range": [0, 100]
  }
}
```

---

### 15. Safety guardrails

RedMule must not work as a real laundering tool. These are **build requirements**, and they go on a pitch slide because judges will ask.

| Guardrail | Implementation |
| --- | --- |
| **Mainnet lock** | Before any transaction, refuse unless the runtime is in-process LiteSVM or the RPC host is `localhost`/`127.0.0.1` **and** its `getGenesisHash` doesn't match mainnet-beta, devnet or testnet. Hard-code those three hashes (fetch each once from the public RPCs). Sending on mainnet or devnet is blocked outright. |
| **Read-only exception** | Only the showcase importer may read public mainnet history. It has no signing code and never sends a transaction. |
| **Throwaway token only** | Each run mints its own token. The code never references real USDC or any existing mint. |
| **Temporary keys** | Keypairs live in memory and are discarded after each run. Never written to disk or exported. |
| **No real Privacy Ring routing** | Private mode is simulated by withholding amounts. No funds go through the live Ring. |
| **Report, not recipe** | Outputs are datasets and scores for defenders. No "route my real payment" function and no tool that takes a real wallet as input. |
| **Public patterns only** | Attack patterns follow public FATF typologies; nothing novel about evading real-world screening. |

Write a unit test that the mainnet lock refuses a mainnet RPC URL; it's also a demo slide.

---

### 16. Data sources and real-world showcase

Our generator is the main data source. Public datasets are for warm-up and benchmarking only. **None is Solana-native**, and we found no public labelled Solana laundering dataset (do a final check before saying so on stage).

| Dataset | What it is | How we use it |
| --- | --- | --- |
| [IBM AMLworld](https://github.com/IBM/AML-Data) ([paper](https://arxiv.org/abs/2306.16424)) | Synthetic bank transactions from an agent-based simulator; public datasets on Kaggle with a laundering tag on every transaction | Sanity-check baseline models and borrow pattern ideas |
| [SAML-D](https://eprints.bournemouth.ac.uk/40982/1/Full_IEEE_Dataset_Conference_Paper%20%284%29.pdf) | Synthetic transaction-monitoring dataset with 12 features and 28 typologies | A checklist of typologies for the generator |
| [Elliptic2](https://arxiv.org/abs/2404.19109) ([repo](https://github.com/MITIBMxGraph/Elliptic2)) | Real Bitcoin data: 122K labelled subgraphs in a 49M-node background graph | Evidence that laundering has recognisable graph shapes; reference for a GNN stretch goal |

Pitch line: well-labelled data exists for banks and Bitcoin, but not for Solana.

#### Real showcase: the Upbit hot-wallet hack (27 Nov 2025)

- About $36M of Solana-based assets were drained from Upbit's Solana hot wallet across many tokens. A tracing firm reported following funds through over 100 exploiter addresses on Solana.
- On-chain analysis reported the funds were swapped to USDC and bridged to Ethereum. Secondary reports say funds moved between fresh wallets fast enough to get past a mixer's banned-wallet check (verify before using).
- It shows our two core facts in a real Solana case: money split across many fresh anonymous wallets, then liquidated faster than blocklists could update.

**Showcase pipeline (`showcase/`):**

1. Read the public history of the exploiter wallets through a Helius RPC endpoint using standard RPC methods (`getSignaturesForAddress`, `getTransaction`). Start from addresses published by tracing firms and verify each one on-chain.
2. Convert the flow into RedMule's format and shorten addresses on screen.
3. Replay it in time order through a detector trained **only** on RedMule synthetic data. Nobody tunes anything on this case.
4. Show when the detector would have flagged the flow compared with when funds hit the swap and the bridge.

**Only claim what the replay actually shows.** If it only partly catches the flow, say that. If pulling the history takes too long, build an "Upbit-shaped" scenario on localnet (wallet count, hop timings, swap then bridge) and call it a reconstruction, not a replay.

---

### 17. Build plan

Five workstreams run in parallel once sections 8–10 are agreed. Each can also be handed to its own Devin session; paste the relevant sections of this README into the session prompt.

| # | Workstream | Delivers | Depends on | Owner |
| --- | --- | --- | --- | --- |
| 1 | Generator | Patterns (core first), randomisation, KYC mix, cash-out, private mode, LiteSVM execution, features, export, schema conversion | Data format | |
| 2 | Exam server | API (section 11.1), secret seeds, shifted ranges, streaming chunks, attempt limits, scoring, **coverage map**, insights, cheat scanner | Generator as a library | |
| 3 | MCP server | 7 tools, `detector_cmd` runner, schema mapping, **`focus_from_exam`**, mainnet lock | Generator, exam API | |
| 4 | Detectors and showcase | Naive rules detector; XGBoost trained on unrandomised data (overfits); XGBoost on randomised data; gap-targeted retrain; Upbit importer | Generator output | |
| 5 | Demo UI and video | Graph view, score panel, coverage map view, escaped counter, ElevenLabs voice, n8n report, recorded footage | Everything above | |

#### Order of work

1. **Hour 1, whole team:** agree pattern keys, data format and detector contract (sections 8–10). Freeze `packages/shared`.
2. **Thin slice:** generator end to end for `fan_out_fan_in` + `payroll` → features → export → XGBoost → `practice_eval`. Everything else builds on this.
3. **In parallel:** exam server (batch first, then streaming), MCP server, baseline detectors.
4. Add `new_sender`, `address_poisoning`, `post_drain_dispersal`, private mode, KYC mix and cash-out timing.
5. Coverage map + `focus_from_exam`: prove the loop closes a gap (for example `new_sender` rises clearly while routing holds).
6. Showcase importer (or reconstruction), UI, then record the runs.
7. Record the video, then stretch goals.

#### Definition of done for the demo

- [ ] One command in Claude Code generates training data on a local runtime
- [ ] `exam` returns a RedMule Score **and a per-fraud-type coverage map**
- [ ] `generate_training_data` with `focus_from_exam` produces a targeted set, and a retrained model clearly improves a weak fraud type without losing the strong ones
- [ ] The unrandomised model shows a large overfit gap on the exam
- [ ] Streaming mode only counts catches made before cash-out
- [ ] Private mode works and the graph shows it
- [ ] The Upbit replay or reconstruction runs end to end
- [ ] The mainnet lock refuses a mainnet RPC (test plus slide)
- [ ] The 2-minute video is recorded with a backup run

#### Stretch goals

- Stretch fraud types (`rug_pull_exit`, `sybil_farming`, `wash_trading`)
- GNN baseline
- LLM-based cheat scanner
- GitHub Action wrapper for CI
- Testing against a real Privacy Ring on devnet, if Helius offers one
- Real public mainnet transactions as honest background traffic (read-only)
- Public leaderboard

---

### 18. Demo and 2-minute video

**Message:** a test you can see lies. RedMule's hidden exam shows exactly where your detector is blind, then generates the data to fix it.

**Demo app (one web page):** a live graph (one wallet fans out to about 1,000 and back into one; edges go grey and dashed in private mode), a score panel (practice vs exam), a coverage map, a ticking counter of fraud dollars escaped, an ElevenLabs "invigilator" voice ("Pens down", "Results are in"), and n8n posting the report to Slack or a GitHub check.

**Script** (numbers are targets; use whatever the real runs produce):

| Time | On screen | Audio |
| --- | --- | --- |
| 0:00–0:10 | Black screen: "We trained an AI to catch fraud." A big green 99% | "It scored 99 percent." Beat. "It caught almost nothing." |
| 0:10–0:25 | Privacy Rings headline, then the fan-out graph | "Solana now hides payment amounts. Fraud rules that rely on amounts are blind, and there's no labelled data to train anything better." |
| 0:25–0:45 | Claude Code: "Generate 20k training scenarios." Data streams in; XGBoost trains; practice shows 99% | "RedMule generates labelled fraud and honest payments on Solana, as much as you want." |
| 0:45–1:10 | "Run the RedMule exam." Invigilator: "Pens down." Practice 99% vs Exam 31%. Escaped counter ticks to $8,200, each scenario cashed out within seconds. Payroll wallets flagged as fraud | "The exam is new every time and hidden from the model. It learnt our simulator, not fraud." |
| 1:10–1:20 | Upbit flow replayed in time order; a marker shows when it would have flagged vs when funds hit the swap and bridge | "This is real: Upbit, November 2025, about $36 million of Solana assets." (Say only what the replay shows.) |
| 1:20–1:45 | Coverage map: routing 94%, new-sender 22%. One command generates 10k targeted new-sender scenarios. Retrain, rerun: new-sender 81%, routing still 94% | "RedMule shows exactly where your detector is blind, then generates the training data to fix it." |
| 1:45–2:00 | GitHub check turns green: "RedMule Verified". Logo and tagline | "RedMule. The fraud test your AI can't cram for." |

**Production tips:** pre-record and speed up all training and agent footage; hold the 99% → 31% flip full screen for a second with a sound; keep a pre-computed backup run.

---

### 19. Risks, open questions and judge Q&A

#### Risks

| Risk | Mitigation |
| --- | --- |
| Executing thousands of transfers is too slow | LiteSVM, batch transfers per transaction, simulated timestamps; execute only the demo scenario on-chain if needed |
| The targeted retrain doesn't clearly close a gap | Make the weak type's signal learnable (for example funder clusters for `new_sender`) and give the targeted set enough volume |
| The randomised model doesn't clearly beat the overfit one | Make the overfit model's quirk obvious (for example fixed wallet creation times) and keep the exam shift strong |
| Synthetic data looks unrealistic | Upbit replay; real mainnet honest traffic as a stretch goal |
| Judges see it as a laundering tool | Guardrails slide, mainnet lock shown live |

#### Open questions

- Is RedMule the final name?
- Does Helius offer a devnet Privacy Ring or SDK we could test against?
- Where will the exam server be hosted?
- How do we deliver RedMule Verified: a GitHub check, a signed report, or both?

#### Judge Q&A

- **"Isn't this a guide to laundering?"** The patterns are public FATF guidance. RedMule is locked to a local runtime with a throwaway token, and its output tells defenders what they missed.
- **"Why not just use Chainalysis?"** They screen wallets for known bad actors. We test whether your own rules and models work, before launch, on data that doesn't exist anywhere else. They could plug into us.
- **"Why Solana?"** Fees are so low that splitting money a thousand ways costs almost nothing, and Privacy Rings just hid the amounts.
- **"Couldn't a model still overfit your exam?"** Every exam is freshly generated, single-use and rate-limited, and the exam bank keeps changing.
- **"Who pays?"** Security teams at wallets, exchanges and payment apps. Their leads need proof that detection works before launch.

---

### 20. Glossary

| Term | Meaning |
| --- | --- |
| **Mule** | A wallet used to pass laundered money along |
| **Collector** | The wallet where split funds are recombined |
| **Cash-out** | Swap, off-ramp or bridge that takes money out of reach |
| **Coverage map** | Per-fraud-type catch rates from an exam |
| **Practice** | Visible validation set with full feedback |
| **Exam** | Hidden, fresh, single-use test generated and scored on the server |
| **Overfit gap** | Practice score minus exam score |
| **Private mode** | Amounts hidden from the detector, as in a Privacy Ring |
| **Streaming exam** | Data released chunk by chunk in time order; catches only count before cash-out |
| **`detector_cmd`** | The command RedMule runs to get predictions from the team's detector |

---

### 21. Sources

- Helius, Solana Privacy Rings announcement: https://www.helius.dev/blog/solana-privacy-rings
- IBM AMLworld data: https://github.com/IBM/AML-Data · paper: https://arxiv.org/abs/2306.16424
- SAML-D paper: https://eprints.bournemouth.ac.uk/40982/1/Full_IEEE_Dataset_Conference_Paper%20%284%29.pdf
- Elliptic2 paper: https://arxiv.org/abs/2404.19109 · repo: https://github.com/MITIBMxGraph/Elliptic2
- Upbit hack: https://decrypt.co/350196 · https://decrypt.co/350303 · https://www.theblock.co/post/380743/lazarus-group-suspected-upbit-hack · https://crypto.news/south-korea-links-30m-upbit-hack-to-north-koreas-lazarus-group/ · https://www.mexc.com/news/203208 (secondary; verify)
- Full build spec (team doc): https://claude.ai/artifact/2Z24dDrrQFyA3XHSmGLFdV
