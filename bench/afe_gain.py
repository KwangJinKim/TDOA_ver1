"""1 kHz gain of one AFE board (AFG -> J1, J2 -> scope CH<ch>) at several AFG amplitudes.

usage: python bench/afe_gain.py <ch> [vpp ...]      e.g.  python bench/afe_gain.py 4 0.02 0.2 1.0
Expected for a good type3 board: gain 2.34-2.39 (J1 referenced), J2 DC 2.43-2.50 V.
The AFG is left at 200 mVpp with output ON.
"""
import sys, time
import numpy as np
from instruments import Scope, AFG, sine_fit

ch = int(sys.argv[1]); vpps = [float(x) for x in sys.argv[2:]] or [0.02, 0.2, 1.0]
s = Scope(); a = AFG()
orig = s.save_ch((ch,))
s.w("TRIGger:A:MODe AUTO; :HORizontal:SCAle 1E-3")
try:
    s.w(f"CH{ch}:COUPling DC; :CH{ch}:SCAle 1; :CH{ch}:OFFSet 2; :CH{ch}:POSition 0"); time.sleep(1)
    s.single(); _, v, _ = s.read(ch); print(f"CH{ch} DC {v.mean():.4f} V", flush=True)
    s.w(f"CH{ch}:COUPling AC; :CH{ch}:OFFSet 0"); time.sleep(2)
    print(f"{'AFG set mVpp':>12} {'out 1kHz mVpp':>13} {'gain/set':>9} {'noise rms mV':>12} {'V/div':>8}", flush=True)
    for vpp in vpps:
        a.sine(1000, vpp); time.sleep(1.5)
        for sc in (0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0):
            s.w(f"CH{ch}:SCAle {sc}"); time.sleep(1.0); s.single()
            if s.read(ch)[2] < 0.01:
                break
        r = []
        for _ in range(3):
            s.single(); t, v, _ = s.read(ch); r.append(sine_fit(v, t[1] - t[0], 1000))
        A = np.median([x[0] for x in r]); N = np.median([x[1] for x in r])
        print(f"{vpp*1e3:>12.0f} {A*1e3:>13.2f} {A/vpp:>9.3f} {N*1e3:>12.2f} {s.q(f'CH{ch}:SCAle?'):>8}", flush=True)
finally:
    a.w("SOUR1:AMPL 0.2")
    s.restore_ch(orig); s.run()
    print("AFG left at 200 mVpp, output", a.q("OUTP1?"), "| channel restored")
