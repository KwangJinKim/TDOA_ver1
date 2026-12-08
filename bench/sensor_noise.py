"""Quiet-condition check of all 4 sensor channels (sensors connected, no excitation).

DC (3 shots) -> AC with per-channel autoscale -> rms / pk-pk / top spectral lines (3 shots)
-> channel correlation matrix -> plot.  Channel settings are restored at the end.

usage: python bench/sensor_noise.py [--out data]
Reference (2026-12-08): good channels 2.2-4 mV rms; boost-module tones at ~9.7-10.4 kHz and ~1.03/1.11 MHz.
"""
import argparse, os, time
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from instruments import Scope, spectral_peaks, CH_COLORS

ap = argparse.ArgumentParser(); ap.add_argument("--out", default="data"); A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
CH = (1, 2, 3, 4)
s = Scope(); s.w("TRIGger:A:MODe AUTO"); orig = s.save_ch(CH)
print("timebase", s.q("HORizontal:SCAle?"), "s/div, srate", s.q("HORizontal:MODE:SAMPLERate?"))

def grab():
    s.single(); return {c: s.read(c) for c in CH}

try:
    for c in CH:
        s.w(f"CH{c}:COUPling DC; :CH{c}:SCAle 1; :CH{c}:OFFSet 2; :CH{c}:POSition 0; :CH{c}:BANdwidth 20E6; :DISplay:GLObal:CH{c}:STATE ON")
    time.sleep(1.5)
    print("[1] DC (3 shots)\n" + f"{'#':>2} " + " ".join(f"{'CH'+str(c)+' V':>9}" for c in CH), flush=True)
    for k in range(3):
        w = grab(); print(f"{k+1:>2} " + " ".join(f"{w[c][1].mean():>9.4f}" for c in CH), flush=True); time.sleep(1)
    for c in CH:
        s.w(f"CH{c}:COUPling AC; :CH{c}:OFFSet 0; :CH{c}:POSition 0")
    time.sleep(2); best = s.autoscale_ac(CH)
    print("\n[2] AC, scales " + ", ".join(f"CH{c} {best.get(c)} V/div" for c in CH), flush=True)
    print(f"{'#':>2} {'ch':>3} {'rms mV':>8} {'pk-pk mV':>9}  top spectral peaks (freq: mVpp)", flush=True)
    shots = []
    for k in range(3):
        w = grab(); shots.append(w)
        for c in CH:
            t, v, _ = w[c]
            pk = ", ".join(f"{f/1e3:.3f} kHz: {a*1e3:.2f}" for f, a in spectral_peaks(v, t[1] - t[0]))
            print(f"{k+1:>2} {c:>3} {v.std()*1e3:>8.2f} {np.ptp(v)*1e3:>9.1f}  {pk}", flush=True)
    w = shots[0]
    print("\n[3] correlation matrix (shot 1)\n     " + " ".join(f"{'CH'+str(c):>6}" for c in CH))
    for i in CH:
        print(f"CH{i}  " + " ".join(f"{np.corrcoef(w[i][1], w[j][1])[0,1]:>6.3f}" for j in CH))
finally:
    s.restore_ch(orig); s.run(); print("channel settings restored")

fig, ax = plt.subplots(4, 1, figsize=(11, 8), sharex=True)
for c, x in zip(CH, ax):
    t, v, _ = w[c]; st = max(1, len(v) // 40000)
    x.plot(t[::st] * 1e3, v[::st] * 1e3, color=CH_COLORS[c], lw=.7); x.set_ylabel(f"CH{c} mV (AC)"); x.grid(alpha=.3)
ax[-1].set_xlabel("ms"); fig.suptitle("4 sensor channels, AC coupled, per-channel scale"); fig.tight_layout()
p = os.path.join(A.out, "sensor_noise.png"); fig.savefig(p, dpi=105); print("plot:", p)
