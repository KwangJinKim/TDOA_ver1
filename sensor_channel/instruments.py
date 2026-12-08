"""Common bench helpers: Tektronix MSO64 (USBTMC/pyvisa) and GW Instek AFG-2005 (serial).

Notes learned on the bench
- MSO64 single-sequence with AUTO trigger still waits for a real edge -> send TRIGger FORCe after 0.5 s.
- Fine V/div cannot reach large offsets -> measure ripple/tones with AC coupling.
- AFG-2005: `SOUR1:AMPL x` sets x Vpp, but `SOUR1:AMPL?` reads back HALF of it.
  Never restore an amplitude from the readback without multiplying by 2.
- If a transfer is aborted the USBTMC link can hang: call `scope.clear()`; if the VISA
  call itself blocks, unplug/replug the USB cable (direct PC port, no shared hub).
"""
import time
import numpy as np

MSO64 = "USB0::0x0699::0x0528::C012898::INSTR"
AFG_PORT = "COM16"
SENS_V_PER_G = 0.231          # PCB 352C33 100 mV/g x AFE gain 2.31
RAIL_LO, RAIL_HI = 0.15, 4.78  # J2 output close to these -> clipped (real rails ~0 V / 4.82 V)
CH_COLORS = {1: "#d4b106", 2: "#1f9bd1", 3: "#d1349a", 4: "#2ca02c"}


class Scope:
    def __init__(self, resource=MSO64, timeout_ms=30000):
        import pyvisa
        self.t = pyvisa.ResourceManager().open_resource(resource)
        self.t.timeout = timeout_ms
        self.t.write("DATa:ENCdg SRIBinary; :WFMOutpre:BYT_Nr 2; :DATa:STARt 1; :DATa:STOP 100000000")

    def w(self, cmd):
        self.t.write(cmd)

    def q(self, cmd):
        return self.t.query(cmd).strip()

    def clear(self):
        self.t.clear(); time.sleep(0.5); self.t.write("*CLS")
        return self.q("*IDN?")

    def single(self, force_after=0.5, timeout=None):
        """Run one sequence. force_after=None -> wait for a real trigger (NORMAL mode)."""
        self.w("ACQuire:STOPAfter SEQuence"); self.w("ACQuire:STATE ON"); t0 = time.time()
        while self.q("ACQuire:STATE?") != "0":
            if force_after is not None and time.time() - t0 > force_after:
                self.w("TRIGger FORCe")
            if timeout is not None and time.time() - t0 > timeout:
                self.w("ACQuire:STATE OFF")
                return False
            time.sleep(0.05)
        return True

    def run(self):
        self.w("ACQuire:STOPAfter RUNSTOP"); self.w("ACQuire:STATE ON")

    def read(self, ch):
        """Return (t [s] relative to trigger, v [V], clipped-ADC fraction [%])."""
        self.w(f"DATa:SOUrce CH{ch}")
        xinc = float(self.q("WFMOutpre:XINcr?")); xz = float(self.q("WFMOutpre:XZEro?"))
        po = float(self.q("WFMOutpre:PT_Off?"))
        ym = float(self.q("WFMOutpre:YMUlt?")); yo = float(self.q("WFMOutpre:YOFf?")); yz = float(self.q("WFMOutpre:YZEro?"))
        d = np.array(self.t.query_binary_values("CURVe?", datatype="h", is_big_endian=False, container=list), dtype=float)
        t = xz + xinc * (np.arange(len(d)) - po)
        return t, (d - yo) * ym + yz, float(np.mean(np.abs(d) >= 32000) * 100)

    def save_ch(self, chs=(1, 2, 3, 4)):
        return {c: {k: self.q(f"CH{c}:{k}?") for k in ("COUPling", "SCAle", "OFFSet", "POSition")} for c in chs}

    def restore_ch(self, saved):
        for c, kv in saved.items():
            for k, val in kv.items():
                self.w(f"CH{c}:{k} {val}")

    def autoscale_ac(self, chs, scales=(0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0)):
        """Finest V/div per channel with no ADC clipping (AC coupled)."""
        best = {}
        for sc in scales:
            for c in chs:
                if c not in best:
                    self.w(f"CH{c}:SCAle {sc}")
            time.sleep(1.2); self.single()
            for c in chs:
                if c not in best and self.read(c)[2] < 0.01:
                    best[c] = sc
            if len(best) == len(chs):
                break
        return best


class AFG:
    def __init__(self, port=AFG_PORT):
        import serial
        self.s = serial.Serial(port, 9600, timeout=1.0)

    def w(self, cmd):
        self.s.write((cmd + "\n").encode()); time.sleep(0.3)

    def q(self, cmd):
        self.s.reset_input_buffer(); self.s.write((cmd + "\n").encode()); time.sleep(0.25)
        return self.s.readline().decode(errors="replace").strip()

    def sine(self, freq, vpp, on=True):
        self.w("SOUR1:FUNC SIN"); self.w(f"SOUR1:FREQ {freq}"); self.w(f"SOUR1:AMPL {vpp}"); self.w("SOUR1:DCO 0")
        self.w("OUTP1 ON" if on else "OUTP1 OFF")

    def amplitude_vpp(self):
        return 2 * float(self.q("SOUR1:AMPL?"))  # readback is half of the set Vpp

    def off(self):
        self.w("OUTP1 OFF")
        return self.q("OUTP1?")


GDS_PORT = "COM22"
GDS_LATENCY_S = 100.1e-9   # GDS (EXT trig from MSO64 AUX OUT) triggers this long after the MSO64


class GDS:
    """GW Instek GDS-2072A on USB-CDC serial, used as a slave: EXT trigger = MSO64 AUX OUT (A trigger).

    Waveform: volts = raw * (V/div) / 25 (absolute, independent of vertical position).
    Time: memory is centred on the screen; the trigger sits at index (N/2 - 1) - position/dt
    (positive position = more post-trigger). The header 'Trigger Address' is garbage for negative
    positions, so it is computed here instead.
    """
    def __init__(self, port=GDS_PORT):
        import serial
        self.s = serial.Serial(port, 115200, timeout=3.0)

    def w(self, cmd):
        self.s.write((cmd + "\n").encode()); time.sleep(0.2)

    def q(self, cmd):
        self.s.reset_input_buffer(); self.s.write((cmd + "\n").encode()); time.sleep(0.2)
        return self.s.readline().decode(errors="replace").strip()

    def setup_slave(self, ch=1, vdiv=1.0, vpos=-2.5, tdiv=2e-4, hpos=-0.8e-3, coupling="DC"):
        """Default: J2 of an AFE board (0..5 V) DC at 1 V/div; window -1.8 ... +0.2 ms around the trigger."""
        self.w(f":CHANnel{ch}:DISPlay ON"); self.w(f":CHANnel{ch}:COUPling {coupling}")
        self.w(f":CHANnel{ch}:SCALe {vdiv}"); self.w(f":CHANnel{ch}:POSition {vpos}")
        self.w(f":TIMebase:SCALe {tdiv}"); self.w(f":TIMebase:POSition {hpos}")
        self.w(":TRIGger:TYPe EDGE"); self.w(":TRIGger:SOURce EXT"); self.w(":TRIGger:EDGe:SLOP RISE")
        self.w(":TRIGger:MODe NORMal")

    def single(self):
        self.w(":SINGle")

    def read(self, ch=1):
        """Return (t [s] on the MSO64 time axis, v [V], header dict)."""
        import struct
        self.s.reset_input_buffer(); self.s.write(f":ACQuire{ch}:MEMory?\n".encode()); buf = b""
        while b"#" not in buf:
            c = self.s.read(1)
            if not c:
                raise TimeoutError("GDS: no waveform header")
            buf += c
        hdr = buf[:-1].decode(errors="replace"); nd = int(self.s.read(1)); n = int(self.s.read(nd)); raw = b""
        while len(raw) < n:
            raw += self.s.read(n - len(raw))
        self.s.read(1)
        f = dict(kv.split(",", 1) for kv in hdr.split(";") if "," in kv)
        y = np.array(struct.unpack(">%dh" % (n // 2), raw), dtype=float)
        dt = float(f["Sampling Period"]); vdiv = float(f["Vertical Scale"]); hpos = float(f["Horizontal Position"])
        itrig = (len(y) // 2 - 1) - hpos / dt
        t = (np.arange(len(y)) - itrig) * dt + GDS_LATENCY_S
        return t, y * vdiv / 25.0, f

    def restore_view(self):
        self.w(":TIMebase:SCALe 2e-7"); self.w(":TIMebase:POSition -1e-7"); self.w(":TRIGger:MODe AUTO"); self.w(":RUN")


def sine_fit(v, xinc, f0):
    """Least-squares amplitude (Vpp) of f0 and residual rms."""
    n = np.arange(len(v)) * xinc
    M = np.column_stack([np.sin(2 * np.pi * f0 * n), np.cos(2 * np.pi * f0 * n), np.ones(len(v))])
    c, *_ = np.linalg.lstsq(M, v, rcond=None)
    return 2 * np.hypot(c[0], c[1]), float((v - M @ c).std())


def spectral_peaks(v, xinc, n=3, fmin=20):
    ac = v - v.mean(); w = np.hanning(len(ac))
    sp = np.abs(np.fft.rfft(ac * w)) * 2 / w.sum(); fr = np.fft.rfftfreq(len(ac), xinc)
    m = fr > fmin; f, s = fr[m], sp[m]; out = []
    for i in np.argsort(s)[::-1]:
        if all(abs(f[i] - p) > 5 * (fr[1] - fr[0]) for p, _ in out):
            out.append((f[i], 2 * s[i]))
        if len(out) == n:
            break
    return out
