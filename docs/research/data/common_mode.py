# Replays a day of yoke A's raw sense readings (yoke-a-raw-2026-12-03.txt.gz) to compare ways of
# estimating the board-wide shift (#155). Each dead way in turn stands for a live way with no load:
# its zero is fixed at the start, the others re-zero hourly with the shift taken out, and the
# estimator predicts its shift from them. Run: uv run --with pandas --with numpy python -I <this> <log>
import gzip, sys
import numpy as np, pandas as pd

DIVIDER = 0.820
ODD_DEAD, EVEN_DEAD = [1, 3, 9], [2, 4, 6, 10, 12]
cols = ["t", "n"] + [f"w{i}" for i in range(1, 13)] + ["vbe", "gnd_odd", "gnd_even"]
df = pd.read_csv(gzip.open(sys.argv[1], "rt"), sep=" ", names=cols)
for w in range(2, 13, 2):
    df[f"w{w}"] /= DIVIDER  # Vout
t = df.t.values - df.t.values[0]
hour = (t // 3600).astype(int)

def replay(target, refs, weight):
    """Error in mA on `target` (zero fixed from the first 10 s) when the shift is taken as the median of
    the reference ways' Vout minus their shift-free zeros, scaled by `weight` per reference arm."""
    zero_t = df[target].values[:1].mean()
    zeros = {r: None for r in refs}
    shift = 0.0
    err = np.empty(len(df))
    for i in range(len(df)):
        if i == 0 or hour[i] != hour[i - 1]:  # hourly re-zero, with the shift held from the last row
            for r in refs:
                zeros[r] = df[r].values[i] - shift / weight[r]
        res = [weight[r] * (df[r].values[i] - zeros[r]) for r in refs]
        shift = float(np.median(res)) if res else 0.0
        out = df[target].values[i] - shift
        sign = 1 if target in [f"w{w}" for w in range(2, 13, 2)] else -1
        err[i] = sign * (out - zero_t) / 0.044
    return err

def stats(e):
    return f"sd {e.std():5.1f} mA, 1-99% {np.percentile(e,99)-np.percentile(e,1):5.1f} mA"

arms = {"odd": [f"w{w}" for w in ODD_DEAD], "even": [f"w{w}" for w in EVEN_DEAD]}
target_list = arms["odd"] + arms["even"] + ["w5"]
for scale_even in [1.0, 1.4, 1.7]:
    print(f"\n-- even arm's residual scaled by {scale_even} when pooled")
    for tgt in target_list:
        arm = "even" if tgt in arms["even"] else "odd"
        none = replay(tgt, [], {})
        same = [r for r in arms[arm] if r != tgt]
        w_same = {r: 1.0 for r in same}
        pooled = [r for r in arms["odd"] + arms["even"] if r != tgt]
        # scale even-arm residuals to odd-arm terms, then back to the target's arm
        to_target = (1 / scale_even) if arm == "even" else 1.0
        w_pool = {r: (scale_even if r in arms["even"] else 1.0) * to_target for r in pooled}
        print(f"{tgt:4s} none: {stats(none)} | own arm: {stats(replay(tgt, same, w_same))} | pooled: {stats(replay(tgt, pooled, w_pool))}")

# Second scheme: each reference keeps the zero it was given when it became a reference (here, the
# first 10 s), and the hourly re-zero doesn't touch it, so the shift's reference never walks.
def replay_fixed(target, refs, weight, mean=False):
    z = {r: df[r].values[0] for r in refs}
    zt = df[target].values[0]
    sign = 1 if target in arms["even"] else -1
    R = np.column_stack([weight[r] * (df[r].values - z[r]) for r in refs]) if refs else np.zeros((len(df), 1))
    shift = R.mean(axis=1) if mean else np.median(R, axis=1)
    return sign * (df[target].values - shift - zt) / 0.044

print("\n== references keep their first zero")
for tgt in target_list:
    arm = "even" if tgt in arms["even"] else "odd"
    same = [r for r in arms[arm] if r != tgt]
    pooled = [r for r in arms["odd"] + arms["even"] if r != tgt]
    row = f"{tgt:4s} none {stats(replay_fixed(tgt, [], {}))} | own arm {stats(replay_fixed(tgt, same, {r:1 for r in same}))}"
    for s in (1.0, 1.5):
        k = (1 / s) if arm == "even" else 1.0
        row += f" | pooled x{s} {stats(replay_fixed(tgt, pooled, {r: (s if r in arms['even'] else 1) * k for r in pooled}))}"
    print(row)
