"""
RedMule core: synthetic Solana-style fraud data, practice vs hidden exam, RedMule Score.

One attack:  fan-out / fan-in structuring (source -> N mule wallets -> 1 collector).
Honest look-alikes: payroll (fan-out), exchange sweep (fan-in), peer-to-peer noise.

Two training regimes:
  Model A  trained on UNRANDOMISED data. The simulator has a quirk (all mule wallets of a
           scenario appear in the same second, fixed timing, fixed sizes). A learns the quirk.
  Model B  trained on RANDOMISED data (domain randomisation). B learns network shape.

The exam is freshly generated from a shifted, harder, randomised generator with a secret seed.
Private mode (default ON) mirrors Helius Privacy Rings: amounts are hidden from the detector.

Run:  python ringer.py                 (private mode on)
      python ringer.py --public        (amounts visible)
Outputs: printed report + results.json (for the score page) + data/*.csv
"""
import argparse, json, os, secrets
import numpy as np
import pandas as pd
from xgboost import XGBClassifier

FEATURES_PUBLIC = [
    "in_degree", "out_degree", "tx_in_count", "tx_out_count", "age_seconds",
    "median_hop_gap_s", "shared_funder_count", "same_second_cohort",
    "top_dest_share", "pass_through_ratio",
]
PRIVATE_HIDDEN = {"pass_through_ratio"}  # needs amounts


# ---------------------------------------------------------------- generator
class Gen:
    def __init__(self, seed, randomised, hard=False):
        self.r = np.random.default_rng(seed)
        self.randomised = randomised
        self.hard = hard          # exam: shifted ranges + slow drip + more camouflage
        self.tx, self.labels = [], {}
        self.n = 0
        self.t0 = 1_765_000_000

    def wallet(self):
        self.n += 1
        return f"W{self.n:07d}"

    def add(self, ts, a, b, amt):
        self.tx.append((int(ts), a, b, float(amt)))

    def label(self, w, fraud, role, pattern, sid):
        self.labels[w] = (fraud, role, pattern, sid)

    # --- attack: fan-out / fan-in
    def structuring(self, sid):
        r = self.r
        src, col = self.wallet(), self.wallet()
        total = r.uniform(20_000, 200_000)
        if self.randomised:
            n = int(r.integers(5, 400 if self.hard else 250))
            gap_scale = r.uniform(5, 3_000) * (8 if self.hard and r.random() < .5 else 1)
            burst = r.random() < .3  # near-simultaneous fan-in: short hop, all mules forward at once
            if burst:
                gap_scale = r.uniform(5, 60)
        else:
            n, gap_scale, burst = 100, 60, False
        start = self.t0 + r.integers(0, 86_400 * 3)
        self.label(src, 1, "source", "fan_out_fan_in", sid)
        self.label(col, 1, "collector", "fan_out_fan_in", sid)
        for i in range(n):
            m = self.wallet()
            self.label(m, 1, "mule", "fan_out_fan_in", sid)
            amt = total / n * (r.uniform(.6, 1.4) if self.randomised else 1)
            t_in = start + (r.exponential(gap_scale * (.1 if burst else 3)) if self.randomised else 0)
            hop = r.lognormal(np.log(gap_scale), .1 if burst else .8) if self.randomised else gap_scale
            self.add(t_in, src, m, amt)
            k = int(r.integers(1, 4)) if self.randomised else 1
            for j in range(k):  # mule may forward in pieces
                self.add(t_in + hop * (j + 1), m, col, amt * .995 / k)
            if self.randomised and r.random() < .3:  # mule does a little honest-looking noise
                self.add(t_in + r.uniform(0, 5e4), m, self.wallet(), amt * .002)

    # --- attack: peel chain (each hop forwards most of the balance and peels a little to a side wallet)
    def peel_chain(self, sid):
        r = self.r
        src = self.wallet()
        self.label(src, 1, "source", "peel_chain", sid)
        bal = r.uniform(20_000, 200_000)
        t = self.t0 + r.integers(0, 86_400 * 3)
        prev, hops = src, int(r.integers(5, 16))
        for h in range(hops):
            nxt = self.wallet()
            last = h == hops - 1
            self.label(nxt, 1, "collector" if last else "mule", "peel_chain", sid)
            fwd = bal * r.uniform(.90, .97)
            t += r.lognormal(np.log(r.uniform(30, 3_000)), .8)
            self.add(t, prev, nxt, fwd)
            side = self.wallet()
            self.label(side, 1, "mule", "peel_chain", sid)
            self.add(t + r.uniform(1, 600), prev, side, bal - fwd)
            prev, bal = nxt, fwd

    # --- honest look-alike: payroll (fan-out, staff then spend slowly to many places)
    def payroll(self, sid):
        r = self.r
        emp = self.wallet()
        self.label(emp, 0, "honest", "payroll", sid)
        n = int(r.integers(20, 300))
        start = self.t0 + r.integers(0, 86_400 * 3)
        for i in range(n):
            s = self.wallet()
            self.label(s, 0, "honest", "payroll", sid)
            pay = r.uniform(1_500, 5_000)
            t = start + r.uniform(0, 600)
            self.add(t, emp, s, pay)
            for _ in range(int(r.integers(2, 8))):
                self.add(t + r.uniform(3_600, 86_400 * 2), s, self.wallet(), pay * r.uniform(.02, .2))

    # --- honest look-alike: exchange sweep (fan-in from deposit wallets with DIFFERENT funders)
    def sweep(self, sid):
        r = self.r
        hot = self.wallet()
        self.label(hot, 0, "honest", "exchange_sweep", sid)
        n = int(r.integers(20, 300))
        start = self.t0 + r.integers(0, 86_400 * 3)
        for i in range(n):
            user, dep = self.wallet(), self.wallet()
            self.label(dep, 0, "honest", "exchange_sweep", sid)
            amt = r.lognormal(6, 1.2)
            t = start + r.uniform(0, 86_400)
            self.add(t, user, dep, amt)
            self.add(t + r.uniform(60, 7_200), dep, hot, amt * .999)

    # --- honest noise: peer to peer
    def p2p(self, sid, k):
        r = self.r
        people = [self.wallet() for _ in range(k)]
        for w in people:
            self.label(w, 0, "honest", "p2p", sid)
        for _ in range(k * 3):
            a, b = r.choice(people, 2, replace=False)
            self.add(self.t0 + r.uniform(0, 86_400 * 4), a, b, r.lognormal(4, 1))

    def build(self, n_fraud, n_honest):
        sid = 0
        for _ in range(n_fraud):
            sid += 1
            # peel chains only exist in the randomised generator (Model B training and the exam)
            (self.peel_chain if self.randomised and self.r.random() < 1 / 3 else self.structuring)(sid)
        for _ in range(n_honest):
            sid += 1
            (self.payroll if self.r.random() < .5 else self.sweep)(sid)
        sid += 1; self.p2p(sid, 400 if self.hard else 200)
        tx = pd.DataFrame(self.tx, columns=["timestamp", "from_wallet", "to_wallet", "amount"])
        lab = pd.DataFrame(
            [(w, *v) for w, v in self.labels.items()],
            columns=["wallet", "is_fraud", "role", "pattern", "scenario_id"])
        return tx, lab


# ---------------------------------------------------------------- features
def wallet_features(tx, private):
    out = tx.groupby("from_wallet"); inn = tx.groupby("to_wallet")
    f = pd.DataFrame(index=pd.Index(pd.unique(tx[["from_wallet", "to_wallet"]].values.ravel()), name="wallet"))
    f["out_degree"] = out["to_wallet"].nunique(); f["in_degree"] = inn["from_wallet"].nunique()
    f["tx_out_count"] = out.size(); f["tx_in_count"] = inn.size()
    first_in = inn["timestamp"].min(); first_out = out["timestamp"].min()
    allts = pd.concat([tx[["from_wallet", "timestamp"]].rename(columns={"from_wallet": "w"}),
                       tx[["to_wallet", "timestamp"]].rename(columns={"to_wallet": "w"})])
    span = allts.groupby("w")["timestamp"].agg(["min", "max"])
    f["age_seconds"] = span["max"] - span["min"]
    f["median_hop_gap_s"] = (first_out - first_in)
    # funder = first wallet that paid this wallet
    first_tx = tx.sort_values("timestamp").drop_duplicates("to_wallet").set_index("to_wallet")["from_wallet"]
    f["funder"] = first_tx
    f["shared_funder_count"] = f.groupby("funder")["funder"].transform("size")
    f["first_seen"] = span["min"]
    f["same_second_cohort"] = f.groupby("first_seen")["first_seen"].transform("size")  # simulator quirk lives here
    # how concentrated is outgoing traffic on one destination (by count, works without amounts)
    pair = tx.groupby(["from_wallet", "to_wallet"]).size()
    f["top_dest_share"] = pair.groupby(level=0).max() / out.size()
    if private:
        f["pass_through_ratio"] = np.nan
    else:
        f["pass_through_ratio"] = out["amount"].sum() / inn["amount"].sum()
    return f.fillna({"out_degree": 0, "in_degree": 0, "tx_out_count": 0, "tx_in_count": 0})


def dataset(seed, randomised, hard, n_fraud, n_honest, private):
    tx, lab = Gen(seed, randomised, hard).build(n_fraud, n_honest)
    feat = wallet_features(tx, private)
    df = feat.join(lab.set_index("wallet"), how="inner")
    value_in = tx.groupby("to_wallet")["amount"].sum()
    df["value_in"] = value_in.reindex(df.index).fillna(0)
    return tx, df


# ---------------------------------------------------------------- scoring
def ringer_score(df, scores):
    flagged = scores >= 0.5
    fraud = df["is_fraud"] == 1
    fv = df.loc[fraud, "value_in"]
    E = fv[~flagged[fraud]].sum() / max(fv.sum(), 1e-9)          # value-weighted escape
    F = (flagged & ~fraud).sum() / max((~fraud).sum(), 1)        # honest wallets flagged
    return 100 * (1 - E) * (1 - F), E, F, fv[~flagged[fraud]].sum()


def hints(df, scores, private):
    flagged = scores >= 0.5
    out = []
    hon = df["is_fraud"] == 0
    for pat in ["payroll", "exchange_sweep"]:
        m = hon & (df["pattern"] == pat)
        if m.any() and flagged[m].mean() > .05:
            out.append(f"Too sensitive on honest {pat.replace('_', ' ')} traffic "
                       f"({flagged[m].mean():.0%} flagged): add more honest {pat} examples to training.")
    mules = df["role"] == "mule"
    if mules.any() and (~flagged[mules]).mean() > .2:
        out.append("Missing many mule wallets: train on randomised timing and sizes, and use "
                   "shared_funder_count + top_dest_share (they survive hidden amounts).")
    if private:
        out.append("Private mode: amount-based features are blind. Rely on network shape and timing.")
    return out[:3]


def coverage(exams, scores_list):
    """Per fraud pattern, pooled over all exams: share of attacker wallets flagged, share of value escaped."""
    df = pd.concat(exams, ignore_index=True)
    flagged = pd.concat([s >= .5 for s in scores_list], ignore_index=True)
    out = []
    for pat in sorted(df.loc[df["is_fraud"] == 1, "pattern"].unique()):
        m = (df["is_fraud"] == 1) & (df["pattern"] == pat)
        v = df.loc[m, "value_in"]
        out.append(dict(pattern=pat, wallets=int(m.sum()), caught=round(float(flagged[m].mean()), 3),
                        escaped_value_share=round(float(v[~flagged[m]].sum() / max(v.sum(), 1e-9)), 3)))
    return out


def dev_metrics(df, scores, model, feats):
    """Wallet-level classification metrics on the exam set (threshold 0.5)."""
    y = df["is_fraud"].values == 1
    s = scores.values
    pred = s >= 0.5
    tp, fp = int((pred & y).sum()), int((pred & ~y).sum())
    tn, fn = int((~pred & ~y).sum()), int((~pred & y).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    pr = []
    for t in np.linspace(0.025, 0.975, 20):
        pt = s >= t
        tpt = int((pt & y).sum()); fpt = int((pt & ~y).sum())
        pr.append(dict(threshold=round(float(t), 3),
                       precision=round(tpt / (tpt + fpt), 4) if tpt + fpt else 1.0,
                       recall=round(tpt / max(int(y.sum()), 1), 4)))
    bins = np.linspace(0, 1, 21)
    return dict(
        precision=round(prec, 4), recall=round(rec, 4), f1=round(f1, 4),
        accuracy=round((tp + tn) / len(y), 4),
        confusion=dict(tp=tp, fp=fp, tn=tn, fn=fn),
        pr_curve=pr,
        feature_importance=[dict(feature=f, weight=round(float(w), 4)) for f, w in
                            sorted(zip(feats, model.feature_importances_), key=lambda x: -x[1])],
        score_hist=dict(bins=[round(float(b), 2) for b in bins],
                        fraud=np.histogram(s[y], bins)[0].tolist(),
                        honest=np.histogram(s[~y], bins)[0].tolist()))


def train(df, feats):
    m = XGBClassifier(n_estimators=150, max_depth=4, learning_rate=.15,
                      subsample=.9, eval_metric="logloss", verbosity=0)
    m.fit(df[feats], df["is_fraud"])
    return m


def score_devnet(path, feats, private):
    """Train Model B, then score wallets seen in real Solana devnet transfers."""
    _, trainB = dataset(3, randomised=True, hard=False, n_fraud=60, n_honest=60, private=private)
    model = train(trainB, feats)
    tx = pd.read_csv(path)
    f = wallet_features(tx[["timestamp", "from_wallet", "to_wallet", "amount"]], private)
    f["fraud_score"] = model.predict_proba(f[feats])[:, 1]
    f = f.sort_values("fraud_score", ascending=False)
    print(f"Scoring {len(tx)} real devnet transfers, {len(f)} wallets (Model B, private={private})\n")
    for w, row in f.iterrows():
        flag = "FLAGGED" if row.fraud_score >= .5 else "ok     "
        print(f"  {flag}  {row.fraud_score:.2f}  {w}  https://explorer.solana.com/address/{w}?cluster=devnet")
    sigs = tx["tx_id"].unique() if "tx_id" in tx else []
    for s_ in sigs:
        print(f"  tx: https://explorer.solana.com/tx/{s_}?cluster=devnet")
    f[["fraud_score"]].to_csv("devnet_scores.csv")
    print("\nSaved devnet_scores.csv")


# ---------------------------------------------------------------- main
N_EXAMS = 5


def generate(n_scenarios, randomised, private):
    """Write one labelled training set to data/ and print a one-line JSON summary (used by the MCP server)."""
    n_fraud = max(1, n_scenarios // 2)
    _, df = dataset(secrets.randbits(32), randomised=randomised, hard=False,
                    n_fraud=n_fraud, n_honest=max(1, n_scenarios - n_fraud), private=private)
    path = f"data/train_{'randomised' if randomised else 'unrandomised'}.csv"
    df.to_csv(path)
    print(json.dumps(dict(path=os.path.abspath(path), wallets=int(len(df)), scenarios=int(n_scenarios),
                          fraud_share=round(float(df["is_fraud"].mean()), 4),
                          private_mode=private, randomised=randomised)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", action="store_true", help="show amounts (default: private mode)")
    ap.add_argument("--devnet", help="score real devnet transfers from fanout.mjs (devnet_tx.csv)")
    ap.add_argument("--generate", action="store_true", help="only write a training set to data/ and print JSON")
    ap.add_argument("--n-scenarios", type=int, default=120)
    ap.add_argument("--unrandomised", action="store_true", help="with --generate: fixed-timing simulator data")
    ap.add_argument("--demo-seed", type=int, help="reproducible demo: derive the exam seeds from N (default: fresh secret seeds)")
    args = ap.parse_args()
    private = not args.public
    feats = [c for c in FEATURES_PUBLIC if not (private and c in PRIVATE_HIDDEN)]
    os.makedirs("data", exist_ok=True)
    if args.devnet:
        return score_devnet(args.devnet, feats, private)
    if args.generate:
        return generate(args.n_scenarios, not args.unrandomised, private)

    print(f"RedMule  |  private mode {'ON (amounts hidden)' if private else 'OFF'}  |  "
          f"{'exam seeds: fresh + secret' if args.demo_seed is None else f'demo seed {args.demo_seed} (reproducible)'}\n")
    _, trainA = dataset(1, randomised=False, hard=False, n_fraud=40, n_honest=40, private=private)
    _, practice = dataset(2, randomised=False, hard=False, n_fraud=15, n_honest=15, private=private)
    _, trainB = dataset(3, randomised=True, hard=False, n_fraud=60, n_honest=60, private=private)
    trainA.to_csv("data/train_unrandomised.csv"); trainB.to_csv("data/train_randomised.csv")
    # K fresh hidden exams, each from its own secret seed; both models sit the same exams
    exams = []
    # default: fresh secret seeds (product behaviour); --demo-seed N makes a recorded demo reproducible
    seeds = ([secrets.randbits(32) for _ in range(N_EXAMS)] if args.demo_seed is None else
             np.random.SeedSequence(args.demo_seed).generate_state(N_EXAMS).tolist())
    for seed in seeds:
        exam_tx, exam = dataset(seed, randomised=True, hard=True,
                                n_fraud=20, n_honest=25, private=private)
        exams.append(exam)
    exam_tx.to_csv("data/exam_transactions.csv", index=False)
    exam.drop(columns=["is_fraud", "role", "pattern", "scenario_id"]).to_csv("data/exam_features_no_labels.csv")

    results = {"private_mode": private, "n_exams": N_EXAMS, "demo_seed": args.demo_seed, "models": {}}
    for name, tr in [("A: trained on unrandomised data", trainA), ("B: trained on randomised data", trainB)]:
        model = train(tr, feats)
        p_score, *_ = ringer_score(practice, pd.Series(model.predict_proba(practice[feats])[:, 1], practice.index))
        runs, all_scores = [], []
        for ex in exams:
            ex_scores = pd.Series(model.predict_proba(ex[feats])[:, 1], ex.index)
            runs.append(ringer_score(ex, ex_scores)); all_scores.append(ex_scores)
        cov = coverage(exams, all_scores)
        hint_list = [f"Weak on {c['pattern']} ({c['caught']:.0%} caught): generate targeted training data"
                     for c in cov if c["caught"] < .7]
        hint_list = (hint_list + hints(exam_last := exams[-1], ex_scores, private))[:4]
        exam = exams[-1]  # dev metrics and hints come from the last exam run
        scores_all = [r[0] for r in runs]
        e_mean = float(np.mean(scores_all))
        E = float(np.mean([r[1] for r in runs])); F = float(np.mean([r[2] for r in runs]))
        escaped = float(np.mean([r[3] for r in runs]))
        gap = max(0.0, p_score - e_mean)
        top = sorted(zip(feats, model.feature_importances_), key=lambda x: -x[1])[:3]
        print(f"Model {name}")
        print(f"  Practice RedMule Score : {p_score:5.1f}")
        print(f"  EXAM RedMule Score: {e_mean:.1f} (mean of {N_EXAMS} {'fresh' if args.demo_seed is None else 'seeded'} exams, "
              f"range {min(scores_all):.1f}–{max(scores_all):.1f})   (escape {E:.0%}, false alarms {F:.1%})")
        print(f"  Overfit gap            : {gap:5.1f} points")
        print(f"  Fraud value escaped    : ${escaped:,.0f} (mean per exam)")
        print(f"  Top features           : {', '.join(f'{f} ({w:.2f})' for f, w in top)}")
        print(f"  Coverage (pooled over {N_EXAMS} exams):")
        for c in cov:
            print(f"    {c['pattern']:<16} caught {c['caught']:5.0%}   value escaped {c['escaped_value_share']:5.0%}")
        for h in hint_list:
            print(f"  Hint: {h}")
        print()
        results["models"][name[0]] = dict(name=name, practice=round(p_score, 1), exam=round(e_mean, 1),
                                          exam_min=round(min(scores_all), 1), exam_max=round(max(scores_all), 1),
                                          exam_runs=[round(s, 1) for s in scores_all], n_exams=N_EXAMS,
                                          escape_rate=round(E, 3), false_alarm_rate=round(F, 4),
                                          overfit_gap=round(gap, 1), escaped_value=round(escaped, 2),
                                          top_features=[f for f, _ in top],
                                          hints=hint_list, coverage=cov,
                                          **dev_metrics(exam, ex_scores, model, feats))
    with open("results.json", "w") as fh:
        json.dump(results, fh, indent=2)
    print("Saved results.json and data/*.csv  (exam labels never written to disk)")


if __name__ == "__main__":
    main()
