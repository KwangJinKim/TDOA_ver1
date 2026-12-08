"""Output swing limit of one AFE board: step the AFG amplitude and watch where J2 stops following.

AFG 1 kHz sine -> J1, J2 -> scope CH<ch> (DC, 0.5 V/div, offset 2.5 V, HiRes).
Per step: J2 top/bottom (0.1 / 99.9 percentile), small-signal-gain prediction of the peaks, and how much
each side falls short of it (compression). A good board follows to ~0 V / 4.82 V (+10.5 / -10.7 g).

usage: python afe_limit.py <ch> [--gain 2.39] [--vpp 0.2 0.5 0.8 1.0 1.2 1.4 1.6 1.8 2.0 2.2]
The AFG is left at 200 mVpp, output ON.
"""
import argparse, time
import numpy as np
from instruments import Scope, AFG, sine_fit, SENS_V_PER_G as SENS

ap = argparse.ArgumentParser(); ap.add_argument("ch", type=int); ap.add_argument("--gain", type=float, default=None)
ap.add_argument("--vpp", nargs="+", type=float, default=[0.2, 0.5, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0, 2.2])
A = ap.parse_args(); ch = A.ch
s = Scope(); a = AFG(); orig = s.save_ch((ch,))
s.w("TRIGger:A:MODe AUTO; :HORizontal:SCAle 1E-3; :ACQuire:MODe HIRes")
s.w(f"CH{ch}:COUPling DC; :CH{ch}:SCAle 0.5; :CH{ch}:OFFSet 2.5; :CH{ch}:POSition 0; :CH{ch}:BANdwidth 20E6")

def shot():
    s.single(); t, v, clipadc = s.read(ch); return t, v, clipadc

try:
    a.sine(1000, 0.2); time.sleep(1.5)
    t, v, _ = shot(); dc = np.median(v)
    g = A.gain or sine_fit(v, t[1] - t[0], 1000)[0] / 0.2
    print(f"CH{ch}: J2 DC {dc:.3f} V, small-signal gain {g:.3f} (200 mVpp)", flush=True)
    print(f"{'AFG Vpp':>7} {'J2 top V':>8} {'J2 bot V':>8} {'pred top':>8} {'pred bot':>8} {'top short':>9} {'bot short':>9} {'top g':>6} {'bot g':>6} {'1k Vpp':>7} {'gain':>6}", flush=True)
    for vpp in A.vpp:
        a.w(f"SOUR1:AMPL {vpp}"); time.sleep(1.2)
        t, v, clipadc = shot()
        top, bot = np.percentile(v, 99.9), np.percentile(v, 0.1)
        ptop, pbot = dc + g * vpp / 2, dc - g * vpp / 2
        amp, _ = sine_fit(v, t[1] - t[0], 1000)
        flag = "  <- ADC clip" if clipadc > 0.01 else ""
        print(f"{vpp:>7.2f} {top:>8.3f} {bot:>8.3f} {ptop:>8.3f} {pbot:>8.3f} {(ptop-top)*1e3:>7.0f}mV {(bot-pbot)*1e3:>7.0f}mV "
              f"{(top-dc)/SENS:>+6.1f} {(bot-dc)/SENS:>+6.1f} {amp:>7.3f} {amp/vpp:>6.3f}{flag}", flush=True)
finally:
    a.w("SOUR1:AMPL 0.2"); s.restore_ch(orig); s.run()
    print("AFG back to 200 mVpp, output", a.q("OUTP1?"), "| channel restored")
