"""Arm the MSO64 and wait for an impact; stop on the first event and save all 4 channels.

Setup: 4 ch DC 0.6 V/div offset 2.5 V, BW 20 MHz, HiRes, 10 ms/div, trigger at 20 % (-20 ... +80 ms).
Trigger: EDGE, EITHER slope, level = baseline + 0.2 V (~0.87 g) on <trig_ch>, NORMAL, single sequence.

usage: python bench/impact_capture.py [--trig 1] [--timeout 600] [--tag wait] [--out data]
Writes <out>/<tag>_<HHMMSS>.npz (t1..t4, v1..v4 in s / V), .json (per-channel summary) and .png.
Then run:  python analysis/tdoa.py <file>.npz
"""
import argparse, json, os, sys, time
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from instruments import Scope, SENS_V_PER_G as SENS, RAIL_LO, RAIL_HI, CH_COLORS

ap = argparse.ArgumentParser()
ap.add_argument("--trig", type=int, default=1); ap.add_argument("--timeout", type=float, default=600)
ap.add_argument("--tag", default="wait"); ap.add_argument("--out", default="data")
ap.add_argument("--level-g", type=float, default=0.2 / SENS, help="trigger threshold above baseline [g]")
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
CH = (1, 2, 3, 4)
s = Scope(timeout_ms=60000)

# --- setup
s.w("ACQuire:STATE OFF")
for c in CH:
    s.w(f"CH{c}:COUPling DC; :CH{c}:SCAle 0.6; :CH{c}:OFFSet 2.5; :CH{c}:POSition 0; :CH{c}:BANdwidth 20E6; :DISplay:GLObal:CH{c}:STATE ON")
s.w("ACQuire:MODe HIRes; :HORizontal:SCAle 10E-3; :HORizontal:POSition 20; :TRIGger:A:MODe AUTO")
s.single()                                   # forced shot -> baseline
dc0 = s.read(A.trig)[1].mean(); lvl = dc0 + A.level_g * SENS
s.w(f"TRIGger:A:TYPe EDGE; :TRIGger:A:EDGE:SOUrce CH{A.trig}; :TRIGger:A:EDGE:SLOpe EITHer; :TRIGger:A:EDGE:COUPling DC; "
    f":TRIGger:A:LEVel:CH{A.trig} {lvl:.3f}; :TRIGger:A:HOLDoff:TIMe 0; :TRIGger:A:MODe NORMal")
print(f"baseline CH{A.trig} DC {dc0:.3f} V -> trigger level {lvl:.3f} V (+{A.level_g:.2f} g), "
      f"timebase {s.q('HORizontal:SCAle?')} s/div, srate {s.q('HORizontal:MODE:SAMPLERate?')}, acq {s.q('ACQuire:MODe?')}", flush=True)

# --- arm & wait
s.w("ACQuire:STOPAfter SEQuence; :ACQuire:STATE ON")
print(f"ARMED - waiting up to {A.timeout:.0f} s for impact ...", flush=True)
t0 = time.time(); last = 0
while s.q("ACQuire:STATE?") != "0":
    if time.time() - t0 > A.timeout:
        s.w("ACQuire:STATE OFF"); print("no trigger - timeout, disarmed"); sys.exit(2)
    if time.time() - last > 15:
        print(f"  waiting... {time.time()-t0:4.0f} s", flush=True); last = time.time()
    time.sleep(0.1)
print(f"TRIGGERED after {time.time()-t0:.1f} s", flush=True)

# --- download & summarise
res, W = {}, {}
print(f"{'ch':>3} {'pre DC V':>9} {'peak + g':>9} {'peak - g':>9} {'pk-pk g':>8} {'t_peak ms':>9} {'decay to 10% ms':>15} {'clipped':>8}", flush=True)
for c in CH:
    tt, v, _ = s.read(c); W[c] = (tt, v)
    pre = v[tt < -15e-3].mean(); g = (v - pre) / SENS   # baseline well before trigger (early channels respond pre-trigger)
    ipk = np.argmax(np.abs(g)); tpk = tt[ipk]
    clip = bool(np.any((v < RAIL_LO) | (v > RAIL_HI)))
    after = np.where((tt > tpk) & (np.abs(g) > 0.1 * abs(g[ipk])))[0]
    tdec = (tt[after[-1]] - tpk) * 1e3 if len(after) else 0.0
    res[c] = dict(pre_dc=float(pre), pos_g=float(g.max()), neg_g=float(g.min()), tpk_ms=float(tpk * 1e3), decay_ms=float(tdec), clipped=clip)
    print(f"{c:>3} {pre:>9.3f} {g.max():>9.2f} {g.min():>9.2f} {g.max()-g.min():>8.2f} {tpk*1e3:>9.3f} {tdec:>15.2f} {'YES' if clip else 'no':>8}", flush=True)

base = os.path.join(A.out, f"{A.tag}_{time.strftime('%H%M%S')}")
np.savez_compressed(base + ".npz", **{f"t{c}": W[c][0] for c in CH}, **{f"v{c}": W[c][1] for c in CH})
json.dump(res, open(base + ".json", "w"), indent=1)
fig, ax = plt.subplots(2, 1, figsize=(12, 7))
for c in CH:
    tt, v = W[c]; g = (v - res[c]["pre_dc"]) / SENS; st = max(1, len(v) // 40000)
    ax[0].plot(tt[::st] * 1e3, g[::st], color=CH_COLORS[c], lw=.7, label=f"CH{c}" + (" (CLIPPED)" if res[c]["clipped"] else ""))
    m = (tt > -0.5e-3) & (tt < 3e-3); ax[1].plot(tt[m] * 1e3, g[m], color=CH_COLORS[c], lw=.9)
for x in ax:
    x.grid(alpha=.3); x.set_ylabel("acceleration [g]"); x.axhline(10.5, color="r", ls=":", lw=.8); x.axhline(-10.7, color="r", ls=":", lw=.8)
ax[0].legend(); ax[0].set_xlabel("ms"); ax[0].set_title(f"impact {os.path.basename(base)} - full record (trigger CH{A.trig})")
ax[1].set_xlabel("ms"); ax[1].set_title("zoom -0.5 ... 3 ms (red dotted = output limit)")
fig.tight_layout(); fig.savefig(base + ".png", dpi=105)
print("saved:", base + ".npz / .json / .png")
