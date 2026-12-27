"""Golden vectors for the RTL testbenches, produced by the Python bit-true model (algorithms/fixedpoint.py)."""
import sys, os, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg
from simulation.pa_models import build_pa
from algorithms.ila import run_ila
from algorithms import fixedpoint as F
OUT = "test/vectors"; os.makedirs(OUT, exist_ok=True)
ORD, M = (1, 3, 5, 7), 5; K = len(ORD) * M; WC = 18
def hexw(v, w): return f"{int(v) & ((1 << w) - 1):0{(w + 3) // 4}x}"
def pack(*fields):
    """fields = (value, width), MSB first -> one hex word of the exact total width"""
    v = 0; tw = 0
    for val, w in fields: v = (v << w) | (int(val) & ((1 << w) - 1)); tw += w
    return f"{v:0{(tw + 3) // 4}x}"
def wr(name, lines): open(f"{OUT}/{name}", "w").write("\n".join(lines) + "\n")

def make_case(name, xr, xi, cr, ci, sh, do_swap=True):
    o_r, o_i, sat = F.dpd_bittrue(xr, xi, cr, ci, sh, ORD, M)
    wr(f"{name}_in.hex", [hexw(i, 16) + hexw(r, 16) for r, i in zip(xr, xi)])
    wr(f"{name}_exp.hex", [hexw(i, 16) + hexw(r, 16) for r, i in zip(o_r, o_i)])
    words = []
    for k in range(K): words += [hexw(cr[k], 32), hexw(ci[k], 32)]
    shw = sum(int(s) << (4 * i) for i, s in enumerate(sh)); words.append(hexw(shw, 32))
    wr(f"{name}_coef.hex", words)
    wr(f"{name}_meta.hex", [hexw(len(xr), 32), hexw(sat["env"], 32), hexw(sat["basis"], 32), hexw(sat["out"], 32), hexw(int(do_swap), 32)])
    print(f"{name}: N={len(xr)} golden sat env/basis/out = {sat['env']}/{sat['basis']}/{sat['out']}  shifts={list(sh)}")
    return o_r, o_i

cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa("config/pa_saleh.yaml")
res = run_ila(pa, wf, cfg); xr, xi = F.to_int_input(wf.x); cr, ci, sh = F.quantize_mp(res["coeffs"], ORD, M)
N = 4000
make_case("trained", xr[:N], xi[:N], cr, ci, sh)
# stress: overdriven input and large random coefficients to exercise saturation counters
rng = np.random.default_rng(7); xs_r, xs_i = F.to_int_input(wf.x * 1.8)
crs = rng.integers(-60000, 60000, K); cis = rng.integers(-60000, 60000, K); shs = np.array([0, 1, 2, 3])
make_case("stress", xs_r[:N], xs_i[:N], crs.clip(-(1<<17), (1<<17)-1), cis.clip(-(1<<17), (1<<17)-1), shs)
# identity (no coefficient writes needed: bank reset state)
idr = np.zeros(K, np.int64); idr[0] = 1 << 15; make_case("identity", xr[:1000], xi[:1000], idr, np.zeros(K, np.int64), np.zeros(4, int), do_swap=False)
# poly vectors
o = F.dpd_bittrue(xr[:2000], xi[:2000], cr, ci, sh, ORD, M, return_phi=True); terms = o[3]
wr("poly_in.hex", [hexw(i, 16) + hexw(r, 16) for r, i in zip(xr[:2000], xi[:2000])])
for p in ORD: wr(f"poly_t{p}.hex", [pack((ti, 18), (tr, 18)) for tr, ti in zip(*terms[p])])
# sat/round vectors: din(39b) shift 18 -> 18b
d = rng.integers(-(1 << 38), (1 << 38) - 1, 4000); d[:6] = [0, 1, -1, (1 << 17), -(1 << 17), (1 << 38) - 1]
exp = [int(np.clip((int(v) + (1 << 17)) >> 18, -(1 << 17), (1 << 17) - 1)) for v in d]; sat = [int(((int(v) + (1 << 17)) >> 18) != e) for v, e in zip(d, exp)]
wr("sat_in.hex", [hexw(v, 39) for v in d]); wr("sat_exp.hex", [pack((e, 18), (s, 1)) for e, s in zip(exp, sat)])
# complex multiplier vectors
n = 3000; ar, ai, br, bi = (rng.integers(-(1 << 17), 1 << 17, n) for _ in range(4)); s = rng.integers(0, 9, n)
pr = [((int(a) * int(b) - int(c) * int(d_)) << int(sh_)) for a, b, c, d_, sh_ in zip(ar, br, ai, bi, s)]
pi_ = [((int(a) * int(d_) + int(c) * int(b)) << int(sh_)) for a, b, c, d_, sh_ in zip(ar, br, ai, bi, s)]
wr("cm_in.hex", [pack((a, 18), (c, 18), (b, 18), (d_, 18), (sh_, 4)) for a, c, b, d_, sh_ in zip(ar, ai, br, bi, s)])
wr("cm_exp.hex", [pack((r, 45), (i, 45)) for r, i in zip(pr, pi_)])
print("vectors written to", OUT)
