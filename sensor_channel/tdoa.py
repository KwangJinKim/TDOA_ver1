"""Time difference of arrival (TDOA) from one impact record (npz written by impact_capture.py).

0) summary : baseline noise, max/min [g], clipping
1) onset   : first time |a| exceeds each threshold (baseline from t < -5 ms)
2) x-corr  : lag of each channel vs the first-arriving channel over the first-arrival window
3) plots   : <file>_arrival.png (zoom, one panel per channel, ordered by arrival)
             <file>_channels.png (full record, one panel per channel)

usage: python tdoa.py data/wait_150746.npz [--win -300 500] [--ref-thr 0.3] [--no-plot]

Bench findings (2026-12-08):
- Small thresholds (0.2-1 g) give a consistent arrival order. Cross-correlation is only trustworthy
  when the first-arrival waveforms look alike (corr > ~0.9); with ~15 kHz ringing it can lock one
  period (~65 us) off.
- Exclude anything common to all channels (seen once: all channels drifting to -1 g 0.5 ms before
  the hit) - it is not a propagating wave and corrupts low-threshold onsets.
- Only the first arrival is usable: later spikes are independent per channel (sensor/mount rattle).
- CH2 board flattens at about +7 / -6.5 g and shows flat steps (-1.9 g / +1.8 g, 200-400 us) after the
  first pulse: an inner stage saturates before the output rails. Use only its first arrival.
"""
import argparse, os
import numpy as np
from instruments import SENS_V_PER_G as SENS, CH_COLORS as COL

LIM_HI, LIM_LO = 10.5, -10.7  # output limits [g]
CH = (1, 2, 3, 4)

ap = argparse.ArgumentParser()
ap.add_argument("npz"); ap.add_argument("--win", nargs=2, type=float, default=[-300, 500], help="arrival window [us]")
ap.add_argument("--ref-thr", type=float, default=0.3, help="threshold [g] used for ordering"); ap.add_argument("--no-plot", action="store_true")
A = ap.parse_args()

z = np.load(A.npz); t = z["t1"]; dt = t[1] - t[0]
g = {}
print(f"{os.path.basename(A.npz)}: dt {dt*1e9:.0f} ns, record {t[0]*1e3:.1f} .. {t[-1]*1e3:.1f} ms")
def onset(x, thr, tmin=-2e-3):
    m = t > tmin; i = np.flatnonzero(np.abs(x[m]) > thr)
    return t[m][i[0]] if len(i) else np.nan

print(f"  {'ch':>3} {'noise mg':>8} {'max g':>7} {'min g':>7} {'clipped':>8}")
for c in CH:
    v = z[f"v{c}"]; base = v[t < -5e-3]; g[c] = (v - base.mean()) / SENS
    clip = g[c].max() > LIM_HI - 0.2 or g[c].min() < LIM_LO + 0.4
    print(f"  {c:>3} {base.std()/SENS*1e3:>8.1f} {g[c].max():>+7.2f} {g[c].min():>+7.2f} {'YES' if clip else 'no':>8}")

print("\n[1] onset: first |a| > threshold  [us from trigger]")
print(f"{'thr g':>6} " + " ".join(f"{'CH'+str(c):>9}" for c in CH))
for thr in (0.2, 0.3, 0.5, 1.0, 2.0):
    print(f"{thr:>6.1f} " + " ".join(f"{onset(g[c], thr)*1e6:>9.1f}" for c in CH))

on = {c: onset(g[c], A.ref_thr) for c in CH}
order = sorted(CH, key=lambda c: (np.isnan(on[c]), on[c])); ref = order[0]
arrived = [c for c in order if not np.isnan(on[c])]
rel = lambda c: "no arrival" if np.isnan(on[c]) else f"{(on[c]-on[ref])*1e6:+.0f} us"
print(f"\narrival order at {A.ref_thr} g: " + " -> ".join(f"CH{c} ({rel(c)})" for c in order))
if len(arrived) < 2:
    print("  -> fewer than 2 channels saw the event: not an impact on the structure (cable/sensor touched?)")

print(f"\n[2] cross-correlation vs CH{ref} (first-arrival window {A.win[0]:.0f} .. {A.win[1]:.0f} us; + = later)")
w = (t > A.win[0] * 1e-6) & (t < A.win[1] * 1e-6); dec = 10
r0 = g[ref][w][::dec]; r0 = r0 - r0.mean()
for c in arrived[1:]:
    x = g[c][w][::dec]; x = x - x.mean(); xc = np.correlate(x, r0, "full"); k = int(np.argmax(xc))
    d = 0.5 * (xc[k-1] - xc[k+1]) / (xc[k-1] - 2 * xc[k] + xc[k+1]) if 0 < k < len(xc) - 1 else 0.0
    lag = (k + d - (len(r0) - 1)) * dt * dec; r = xc[k] / np.sqrt(np.sum(x**2) * np.sum(r0**2))
    print(f"  CH{c} - CH{ref}: {lag*1e6:8.1f} us   corr {r:.2f}" + ("" if r > 0.9 else "   <- shapes differ, use onset"))

if not A.no_plot:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    stem = os.path.splitext(A.npz)[0]; tu = t[w] * 1e6
    fig, ax = plt.subplots(4, 1, figsize=(11, 8), sharex=True)
    for a, c in zip(ax, order):
        a.plot(tu, g[c][w], color=COL[c], lw=1.3)
        if np.isnan(on[c]):
            label = f"CH{c}   no arrival above {A.ref_thr} g"
        else:
            a.axvline(on[c] * 1e6, color="k", ls="--", lw=1)
            label = f"CH{c}   first |a| > {A.ref_thr} g at {on[c]*1e6:+.0f} us  ({rel(c)} vs CH{ref})"
        a.text(0.01, 0.82, label, transform=a.transAxes, fontsize=10)
        a.set_ylabel("g"); a.grid(alpha=.3); a.set_ylim(-11.5, 11.5)
    ax[-1].set_xlabel("time from trigger [us]")
    fig.suptitle("first arrival per channel (ordered by arrival)"); fig.tight_layout(); fig.savefig(stem + "_arrival.png", dpi=110)

    fig, ax = plt.subplots(4, 1, figsize=(12, 9), sharex=True); tm = t * 1e3
    for a, c in zip(ax, CH):
        a.plot(tm[::20], g[c][::20], color=COL[c], lw=.8)
        a.axhline(LIM_HI, color="r", ls=":", lw=1); a.axhline(LIM_LO, color="r", ls=":", lw=1)
        a.set_ylim(-12, 12); a.set_ylabel("g"); a.grid(alpha=.3)
        a.text(0.01, 0.85, f"CH{c}   max {g[c].max():+.1f} g   min {g[c].min():+.1f} g", transform=a.transAxes, fontsize=10,
               bbox=dict(fc="white", ec="none", alpha=.8))
    ax[-1].set_xlabel("time [ms] (0 = trigger)")
    fig.suptitle(f"{os.path.basename(stem)} - each channel separately (red dotted = output limit)"); fig.tight_layout()
    fig.savefig(stem + "_channels.png", dpi=110)
    print(f"\nplots: {stem}_arrival.png, {stem}_channels.png")
