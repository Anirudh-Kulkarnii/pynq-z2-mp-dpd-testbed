"""Capture waveforms from the FPGA-in-the-loop run on the PYNQ-Z2 and plot them.
What is real: u (the predistorted samples) is read back from the FPGA via DMA.  What is NOT: the PA is the Python Saleh model on the ARM CPU (no RF hardware).
Outputs (board/results/): hw_waveforms.npz (x, u0, y0, u_last, y_last, fs) and hw_waveforms.png.
Run on the board:  sudo python3 board/capture_waveforms.py      (host-code self-test: --mock)
Same loop as closed_loop_hw.py (kept separate so that tested file is untouched)."""
import sys, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(0, HERE); os.chdir(ROOT)
from dpd_driver import PynqDevice, MockDevice, DpdHw
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.feedback import FeedbackPath
from simulation.pa_models import build_pa
from simulation.closed_loop import ClosedLoop
from algorithms.models import MPModel
from algorithms import fixedpoint as F
ORD, M = (1, 3, 5, 7), 5
class HwLoop(ClosedLoop):
    def __init__(self, hw, *a, **k): super().__init__(*a, **k); self.hw = hw
    def transmit(self, pa, x):
        xr, xi = F.to_int_input(x); o_r, o_i, _ = self.hw.run(xr, xi)
        u = (o_r + 1j * o_i) / 2 ** F.FX["out_frac"] * F.FX["fs_in"]; y = pa(u); return u, y, self.fb(y)
def main():
    dev = MockDevice() if "--mock" in sys.argv else PynqDevice(os.path.join(HERE, "overlay", "dpd.bit")); hw = DpdHw(dev); print("backend:", dev.name, hw.check())
    cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa(os.path.join(ROOT, "config/pa_saleh.yaml")); fs = wf.params["fs"]
    loop = HwLoop(hw, MPModel(ORD, M), cfg, FeedbackPath(7.3, 37, 0.8, 60, seed=3003)); snaps = []
    for k in range(6):
        loop.q = F.quantize_mp(loop.c, ORD, M); hw.load(*loop.q); hw.commit(clear=True, flush=True)
        u, y, yh, meas = loop.capture(pa, wf); hw.stop(); snaps.append((u.copy(), y.copy())); t = mt.all_metrics(y, wf, cfg["metrics"])
        print(f"iter {k}: ACPR {t['acpr_worst_dbc']:.1f} dBc  EVM {t['evm_pct']:.3f} %")
        if not loop.update(u, yh, wf)["accepted"]: break
    (u0, y0), (u1, y1) = snaps[0], snaps[-1]; os.makedirs("board/results", exist_ok=True)
    np.savez("board/results/hw_waveforms.npz", x=wf.x, u0=u0, y0=y0, u_last=u1, y_last=y1, fs=fs)
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(17, 4.6))
    for s, lab in ((wf.x, "input x"), (y0, "PA out, DPD off (iter 0)"), (y1, f"PA out, DPD on (iter {len(snaps)-1})")):
        f, p = mt.psd(s, fs); ref = np.mean(p[np.abs(f) < 8e6]); ax[0].plot(f / 1e6, 10 * np.log10(p / ref + 1e-14), lw=1, label=lab)
    ax[0].set(xlabel="Frequency offset (MHz)", ylabel="PSD (dB rel. in-band)", ylim=(-110, 30), title="Spectrum (FPGA-processed)"); ax[0].grid(alpha=.3); ax[0].legend(fontsize=8)
    n = slice(2000, 2200); t = np.arange(2000, 2200) / fs * 1e6
    ax[1].plot(t, np.real(wf.x[n]), label="input x (I)"); ax[1].plot(t, np.real(u1[n]), label="FPGA output u (I)"); ax[1].set(xlabel="time (us)", ylabel="amplitude", title="Time domain, 200 samples"); ax[1].grid(alpha=.3); ax[1].legend(fontsize=8)
    a = np.abs(wf.x); g = lambda s: np.abs(s) / np.max(np.abs(s)); ax[2].plot(a / a.max(), g(y0), ".", ms=1, label="DPD off"); ax[2].plot(a / a.max(), g(y1), ".", ms=1, label="DPD on")
    ax[2].set(xlabel="|x| (norm.)", ylabel="|PA out| (norm.)", title="AM/AM"); ax[2].grid(alpha=.3); ax[2].legend(fontsize=8)
    fig.suptitle("PYNQ-Z2: predistorter on FPGA, PA = Python Saleh model (not RF hardware)"); fig.tight_layout(); fig.savefig("board/results/hw_waveforms.png", dpi=140)
    print("wrote board/results/hw_waveforms.npz and board/results/hw_waveforms.png")
main()
