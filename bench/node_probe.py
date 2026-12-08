"""Probe an internal AFE node (passive probe on CH4) against J2 (CH1) with a 1 kHz AFG tone on J1.

usage: python bench/node_probe.py <label> [afg_vpp=0.2] [--out data]
Expected at AFG 200 mVpp (type3 board):
    R14 tap   DC 2.5 V   ~101 mVpp (x0.505)
    U5 out    DC 2.5 V   ~238 mVpp
    U6 +IN               ~119 mVpp  (R59-R62-VCOM path intact)
    J2        DC 2.47-2.50 V  ~475 mVpp
"""
import argparse, os, time
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from instruments import Scope, AFG, sine_fit, CH_COLORS

ap = argparse.ArgumentParser(); ap.add_argument("label"); ap.add_argument("vpp", nargs="?", type=float, default=0.2)
ap.add_argument("--out", default="data"); A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
s = Scope(timeout_ms=20000); a = AFG()
s.w("TRIGger:A:MODe AUTO; :CH1:COUPling DC; :CH1:SCAle 1; :CH1:OFFSet 2; :CH1:POSition 0")
shots = []
try:
    a.sine(1000, A.vpp); time.sleep(1.5)
    print(f"AFG: 1 kHz, set {A.vpp} Vpp (readback x2 = {a.amplitude_vpp():.3f}), output {a.q('OUTP1?')}", flush=True)
    s.w("CH4:COUPling DC; :CH4:SCAle 1; :CH4:OFFSet 0; :CH4:POSition -4; :CH4:BANdwidth 20E6"); time.sleep(1)
    s.single(); _, v4, _ = s.read(4); _, v1, _ = s.read(1)
    print(f"[1] {A.label} DC = {v4.mean():.4f} V (min {v4.min():.3f}, max {v4.max():.3f})   J2 DC = {v1.mean():.3f} V", flush=True)
    s.w("CH4:COUPling AC; :CH4:OFFSet 0; :CH4:POSition 0"); time.sleep(2)
    print(f"[2] CH4 AC {s.autoscale_ac((4,))} V/div", flush=True)
    print(f"{'#':>2} {'node mVpp':>10} {'node rms mV':>11} {'J2 mVpp':>9} {'J2/node':>8} {'node/J1set':>10} {'r':>6}", flush=True)
    for k in range(1, 4):
        s.single(); t, v4, _ = s.read(4); _, v1, _ = s.read(1); xi = t[1] - t[0]
        a4, _ = sine_fit(v4, xi, 1000); a1, _ = sine_fit(v1, xi, 1000)
        print(f"{k:>2} {a4*1e3:>10.3f} {v4.std()*1e3:>11.2f} {a1*1e3:>9.1f} {a1/a4:>8.2f} {a4/A.vpp:>10.3f} {np.corrcoef(v4, v1)[0,1]:>6.3f}", flush=True)
        shots.append((t, v1, v4))
finally:
    s.run(); print("AFG left ON:", a.q("OUTP1?"))

t, v1, v4 = shots[0]; st = max(1, len(t) // 40000); tm = t * 1e3
fig, ax = plt.subplots(2, 1, figsize=(12, 6), sharex=True)
ax[0].plot(tm[::st], v1[::st], color=CH_COLORS[1], lw=.7); ax[0].set_ylabel("J2 (CH1) [V]")
ax[1].plot(tm[::st], v4[::st] * 1e3, color=CH_COLORS[4], lw=.7); ax[1].set_ylabel(f"{A.label} (CH4, AC) [mV]"); ax[1].set_xlabel("ms")
for x in ax: x.grid(alpha=.3)
fig.suptitle(f"{A.label} vs J2, J1 = 1 kHz {A.vpp*1e3:g} mVpp"); fig.tight_layout()
p = os.path.join(A.out, f"node_{A.label}.png"); fig.savefig(p, dpi=105); print("plot:", p)
