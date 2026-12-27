"""Python verification checks. Every check is executed; the summary prints exactly how many passed."""
import sys, json, os, numpy as np; sys.path.insert(0, ".")
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.pa_models import build_pa
from simulation.feedback import FeedbackPath, delay_signal
from algorithms.mp_dpd import mp_basis, apply_mp, identity_coeffs, ls_extract
from algorithms.models import MPModel, GMPModel
from algorithms.ila import run_ila, evaluate
from algorithms.alignment import align, estimate_delay
from algorithms import fixedpoint as F
from algorithms.complexity import cost
R = []
def chk(name, cond, info=""): R.append((name, bool(cond), info)); print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))
cfg = load_system(); W = cfg["waveform"]; wf = sg.generate(W, cfg["seeds"]["train"]); wf2 = sg.generate(W, cfg["seeds"]["train"])
# ---- waveform
chk("waveform length <= 2^14", len(wf.x) <= 2 ** 14, len(wf.x)); chk("waveform unit RMS", abs(np.sqrt(np.mean(np.abs(wf.x) ** 2)) - 1) < 1e-6)
chk("waveform reproducible (same seed)", np.array_equal(wf.x, wf2.x)); chk("different seed differs", not np.array_equal(wf.x, sg.generate(W, 1).x))
chk("input ACPR floor < -65 dBc", mt.all_metrics(wf.x, wf, cfg["metrics"])["acpr_worst_dbc"] < -65, f"{mt.all_metrics(wf.x, wf, cfg['metrics'])['acpr_worst_dbc']:.1f}")
chk("perfect-channel EVM ~0", mt.all_metrics(wf.x, wf, cfg["metrics"])["evm_pct"] < 1e-6)
# ---- metrics invariances
y = wf.x * (0.7 * np.exp(1j * 0.9)); m = mt.all_metrics(y, wf, cfg["metrics"]); chk("EVM/NMSE invariant to complex gain", m["evm_pct"] < 1e-6 and m["nmse_db"] < -200 + 140, f"{m['nmse_db']:.0f} dB")
rng = np.random.default_rng(0); yn = wf.x + 0.01 * (rng.standard_normal(len(wf.x)) + 1j * rng.standard_normal(len(wf.x))) / np.sqrt(2); mn = mt.all_metrics(yn, wf, cfg["metrics"])
chk("NMSE matches injected noise (-40 dB +-1)", abs(mn["nmse_db"] + 40) < 1, f"{mn['nmse_db']:.2f}")
# ---- PA models
for nm in ("pa_saleh", "pa_gmp"):
    pa = build_pa(f"config/{nm}.yaml"); y = pa(wf.x); mm = mt.all_metrics(y, wf, cfg["metrics"])
    chk(f"{nm} is nonlinear (ACPR > -45 dBc before DPD)", mm["acpr_worst_dbc"] > -45, f"{mm['acpr_worst_dbc']:.1f}"); chk(f"{nm} deterministic", np.array_equal(y, pa(wf.x)))
pg = build_pa("config/pa_gmp.yaml"); xt = wf.x.copy(); xt[8000:] = 0; chk("GMP PA causal (future samples do not change the past)", np.allclose(pg(wf.x)[:8000], pg(xt)[:8000]))
# ---- MP basis conventions
c = np.random.default_rng(1).standard_normal(20) + 1j * np.random.default_rng(2).standard_normal(20); mdl = MPModel((1, 3, 5, 7), 5)
chk("apply_mp == basis @ c", np.allclose(apply_mp(wf.x, c), mdl.basis(wf.x) @ c)); chk("identity coeffs pass-through", np.allclose(apply_mp(wf.x, identity_coeffs()), wf.x))
chk("MPModel.apply == apply_mp", np.allclose(mdl.apply(wf.x, c), apply_mp(wf.x, c)))
B = mdl.basis(wf.x); n = 100; m_, p_ = 2, 3; chk("basis index = i_p*M+m, term x[n-m]|x[n-m]|^(p-1)", np.isclose(B[n, 1 * 5 + m_], wf.x[n - m_] * abs(wf.x[n - m_]) ** (p_ - 1)))
g = GMPModel(name="GMP-S"); chk("GMP-S has 29 coefficients", g.n_coeffs == 29, g.n_coeffs); chk("GMP identity pass-through", np.allclose(g.apply(wf.x, g.identity()), wf.x))
chk("GMP-L has 55 coefficients", GMPModel(Ka=(1, 3, 5, 7), La=5, Kb=(3, 5, 7), Lb=3, Mb=3, Kc=(3, 5), Lc=2, Mc=2).n_coeffs == 55)
# LS solver recovers a known linear system
A = np.random.default_rng(3).standard_normal((2000, 6)) + 1j * np.random.default_rng(4).standard_normal((2000, 6)); ct = np.arange(6) + 1j; cs, rep = ls_extract(A, A @ ct)
chk("LS recovers exact coefficients", np.allclose(cs, ct, atol=1e-9)); chk("LS condition number reported", rep.cond_scaled > 1)
# ---- ILA
for nm, acpr_lim, evm_lim in (("pa_saleh", -65, 0.05), ("pa_gmp", -65, 0.1)):
    pa = build_pa(f"config/{nm}.yaml"); r = run_ila(pa, wf, cfg); wv = sg.generate(W, cfg["selection"]["validation_seed"]); mv, _, _ = evaluate(pa, wv, cfg, r["coeffs"])
    chk(f"ILA {nm}: ACPR < {acpr_lim} dBc on UNSEEN waveform", mv["acpr_worst_dbc"] < acpr_lim, f"{mv['acpr_worst_dbc']:.1f}"); chk(f"ILA {nm}: EVM < {evm_lim}% on unseen waveform", mv["evm_pct"] < evm_lim, f"{mv['evm_pct']:.3f}")
    chk(f"ILA {nm}: reproducible", np.allclose(r["coeffs"], run_ila(pa, wf, cfg)["coeffs"]))
    chk(f"ILA {nm}: peak ratio < 1 (no expansion beyond input peak)", mv["peak_ratio"] < 1.0, f"{mv['peak_ratio']:.2f}")
# ---- feedback + alignment
pa = build_pa("config/pa_saleh.yaml"); yy = pa(wf.x)
for d, ph in ((7.3, 37), (-3.8, -120), (12.45, 170)):
    fb = FeedbackPath(d, ph, 0.8, 60, seed=5)(yy); mm, est = align(yy, fb); chk(f"alignment d={d}: delay error < 0.01 sample", abs(est["delay"] - d) < 0.01, f"{est['delay']-d:+.4f}"); chk(f"alignment ph={ph}: phase error < 0.5 deg", abs((est["phase_deg"] - ph + 180) % 360 - 180) < 0.5)
chk("delay_signal integer shift exact", np.allclose(delay_signal(wf.x, 5)[5:], wf.x[:-5]))
# ---- fixed point vs float
res = run_ila(pa, wf, cfg); uf, sat = F.dpd_fixed(wf.x, res["coeffs"], (1, 3, 5, 7), 5); mf = mt.all_metrics(pa(uf), wf, cfg["metrics"]); mfl, _, _ = evaluate(pa, wf, cfg, res["coeffs"])
chk("bit-true fixed-point within 1 dB ACPR of float", abs(mf["acpr_worst_dbc"] - mfl["acpr_worst_dbc"]) < 1.0, f"{mf['acpr_worst_dbc']:.1f} vs {mfl['acpr_worst_dbc']:.1f}"); chk("fixed-point trained case: zero saturation events", sum(sat.values()) == 0)
xr, xi = F.to_int_input(wf.x); cr, ci, sh = F.quantize_mp(res["coeffs"], (1, 3, 5, 7), 5); o1 = F.dpd_bittrue(xr, xi, cr, ci, sh, (1, 3, 5, 7), 5); o2 = F.dpd_bittrue(xr, xi, cr, ci, sh, (1, 3, 5, 7), 5)
chk("bit-true model deterministic", np.array_equal(o1[0], o2[0]) and np.array_equal(o1[1], o2[1])); chk("dequantize(quantize(c)) close to c", np.max(np.abs(F.dequantize_mp(cr, ci, sh, (1, 3, 5, 7), 5) - res["coeffs"])) < 2e-3)
# ---- complexity model
chk("cost grows with model size", cost(MPModel((1, 3), 3))["dsp_est"] < cost(MPModel((1, 3, 5, 7), 5))["dsp_est"] < cost(GMPModel(name="GMP-S"))["dsp_est"])
chk("MP(P7,M5) latency estimate == 19", cost(MPModel((1, 3, 5, 7), 5))["latency_cycles"] == 19)
# ---- RTL results file (only what was executed)
if os.path.exists("results/rtl_results.json"):
    j = json.load(open("results/rtl_results.json")); chk("RTL: all executed testbenches PASS", j["all_pass"], f"{len(j['tests'])} runs"); chk("RTL: measured latency == 19", all(t["latency_cycles"] in (None, 19) for t in j["tests"]) and any(t["latency_cycles"] == 19 for t in j["tests"]))
    chk("RTL: Verilator lint has 0 errors", j["verilator_lint"]["errors"] == 0)
n_ok = sum(1 for _, ok, _ in R if ok); print(f"\nSUMMARY: {n_ok}/{len(R)} checks passed"); json.dump([dict(name=a, ok=b, info=c) for a, b, c in R], open("results/test_stage23.json", "w"), indent=1); sys.exit(0 if n_ok == len(R) else 1)
