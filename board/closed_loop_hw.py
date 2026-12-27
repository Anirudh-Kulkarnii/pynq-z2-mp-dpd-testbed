"""FPGA-in-the-loop closed-loop DPD on the PYNQ-Z2.  Predistorter = the FPGA (bit-true); PA model + feedback path + ILA least-squares = Python on the ARM CPU.
There is NO RF hardware: the PA is the same Python Saleh model used in simulation, so these numbers show the FPGA datapath works inside the loop, not a measured PA.
Run from the repo copy on the board (needs numpy/scipy/PyYAML):  sudo python3 board/closed_loop_hw.py   (host-code self-test: --mock)"""
import sys, os, csv, numpy as np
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
    """Same loop as the software one, but u = FPGA output instead of the float model."""
    def __init__(self, hw, *a, **k): super().__init__(*a, **k); self.hw = hw; self.xr = self.xi = None; self.dt = 0.0; self.mism = 0
    def transmit(self, pa, x):
        xr, xi = F.to_int_input(x); o_r, o_i, self.dt = self.hw.run(xr, xi)
        cr, ci, sh = self.q; ref_r, ref_i, _ = F.dpd_bittrue(xr, xi, cr, ci, sh, ORD, M); self.mism += int(np.sum((o_r != ref_r) | (o_i != ref_i)))
        u = (o_r + 1j * o_i) / 2 ** F.FX["out_frac"] * F.FX["fs_in"]; y = pa(u); return u, y, self.fb(y)
def main():
    dev = MockDevice() if "--mock" in sys.argv else PynqDevice(os.path.join(HERE, "overlay", "dpd.bit")); hw = DpdHw(dev); print("backend:", dev.name, hw.check())
    cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa(os.path.join(ROOT, "config/pa_saleh.yaml"))
    loop = HwLoop(hw, MPModel(ORD, M), cfg, FeedbackPath(7.3, 37, 0.8, 60, seed=3003)); rows = []
    for k in range(6):
        loop.q = F.quantize_mp(loop.c, ORD, M); hw.load(*loop.q); hw.commit(clear=True, flush=True)
        u, y, yh, meas = loop.capture(pa, wf); hw.stop(); t = mt.all_metrics(y, wf, cfg["metrics"]); c = hw.counters()
        rows.append(dict(iteration=k, backend=dev.name, acpr_worst_dbc=t["acpr_worst_dbc"], evm_pct=t["evm_pct"], nmse_db=t["nmse_db"], sat_env=c["env"], sat_basis=c["basis"], sat_out=c["out"],
                         hw_vs_bittrue_mismatches=loop.mism, dma_wall_s=loop.dt))
        print(f"iter {k}: ACPR {t['acpr_worst_dbc']:.1f} dBc  EVM {t['evm_pct']:.3f} %  NMSE {t['nmse_db']:.1f} dB  sat out {c['out']}  hw!=bittrue words so far: {loop.mism}")
        r = loop.update(u, yh, wf)
        if not r["accepted"]: print("update rejected:", r["reasons"]); break
    os.makedirs("results", exist_ok=True)
    with open("results/hw_loop.csv", "w", newline="") as f: w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("wrote results/hw_loop.csv  (dma_wall_s is Python+DMA wall-clock on the ARM, NOT hardware throughput)")
main()
