"""Regenerates every figure in results/figures from the code and results/*.csv (nothing typed in by hand). Run from the project root."""
import sys, os; sys.path.insert(0, "."); import numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.pa_models import build_pa
from algorithms.ila import run_ila
from algorithms import fixedpoint as F
O = "results/figures"; os.makedirs(O, exist_ok=True); ORD, M = (1, 3, 5, 7), 5
cfg = load_system(); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); pa = build_pa("config/pa_saleh.yaml"); fs = wf.params["fs"]
res = run_ila(pa, wf, cfg); c = res["coeffs"]; mdl = res["model"]
y0 = pa(wf.x); y1 = pa(mdl.apply(wf.x, c)); xf, _ = F.dpd_fixed(wf.x, c, ORD, M); y2 = pa(xf)
def save(fig, n): fig.tight_layout(); fig.savefig(f"{O}/{n}.png", dpi=170); plt.close(fig)
# 1 PSD
fig, ax = plt.subplots(figsize=(8, 3.8))
for s, l in ((y0, "PA only (no DPD)"), (y1, "MP-DPD, float"), (y2, "MP-DPD, bit-true fixed point")):
    f, p = mt.psd(s, fs); ref = np.mean(p[np.abs(f) < 8e6])   # each curve normalised to its own in-band level so the out-of-band comparison is fair
    ax.plot(f / 1e6, 10 * np.log10(p / ref + 1e-14), lw=1, label=l)
ax.set_xlabel("Frequency offset (MHz)"); ax.set_ylabel("PSD (dB rel. in-band level)"); ax.set_ylim(-110, 30); ax.grid(alpha=.3); ax.legend(loc="upper center", ncol=3, fontsize=8); ax.set_title("Output spectrum, Saleh PA model (simulation)"); save(fig, "fig1_psd")
# 2 AM/AM, AM/PM
fig, axs = plt.subplots(1, 2, figsize=(9, 3.6)); i = np.arange(0, len(wf.x), 7); g = mt.ls_gain(y1, wf.x)
for y, l in ((y0, "no DPD"), (y1, "with DPD")):
    axs[0].plot(np.abs(wf.x[i]), np.abs(y[i]), ".", ms=1.5, label=l); axs[1].plot(np.abs(wf.x[i]), np.degrees(np.angle(y[i] * np.conj(wf.x[i]))), ".", ms=1.5, label=l)
axs[0].set_xlabel("|x| (input)"); axs[0].set_ylabel("|y| (PA output)"); axs[1].set_xlabel("|x| (input)"); axs[1].set_ylabel("phase(y/x) (deg)")
for a in axs: a.grid(alpha=.3); a.legend(markerscale=6)
axs[0].set_title("AM/AM"); axs[1].set_title("AM/PM"); save(fig, "fig2_amam_ampm")
# 3 ILA convergence
h = pd.DataFrame(res["history"]); fig, axs = plt.subplots(1, 2, figsize=(9, 3.4))
axs[0].plot(h.iteration, h.acpr_worst_dbc, "o-"); axs[0].set_ylabel("worst ACPR (dBc)"); axs[1].semilogy(h.iteration, h.evm_pct, "o-", color="C1"); axs[1].set_ylabel("EVM (%)")
for a in axs: a.set_xlabel("ILA iteration"); a.grid(alpha=.3)
fig.suptitle("ILA convergence (simulation)"); save(fig, "fig3_ila_convergence")
# 4 drift policies (novelty 1)
d = pd.read_csv("results/novelty1_drift.csv"); fig, ax = plt.subplots(figsize=(8, 3.6))
for p, gp in d.groupby("policy"): ax.plot(gp.block, gp.acpr, label=p, lw=1.2)
ax.set_xlabel("block"); ax.set_ylabel("ACPR (dBc)"); ax.grid(alpha=.3); ax.legend(); ax.set_title("Novelty 1: coefficient-update policies under PA drift (simulation)"); save(fig, "fig4_drift_policies")
# 5 fixed-point sweep
s = pd.read_csv("results/fixedpoint_sweep.csv"); fig, axs = plt.subplots(1, 2, figsize=(9, 3.4))
for pa_n, gp in s[s.variant == "fixed"].groupby("pa"):
    g18 = gp[gp.basis_w == "18"].copy(); g18["cw"] = g18.coef_w.astype(int); g18 = g18.sort_values("cw")
    axs[0].plot(g18.cw, g18.acpr, "o-", label=pa_n); axs[1].semilogy(g18.cw, g18.evm, "o-", label=pa_n)
axs[0].set_ylabel("ACPR (dBc)"); axs[1].set_ylabel("EVM (%)")
for a in axs: a.set_xlabel("coefficient width (bits), basis 18 b"); a.grid(alpha=.3); a.legend()
fig.suptitle("Fixed-point word-length sweep (simulation)"); save(fig, "fig5_fixedpoint_sweep")
# 6 model selection (novelty 3)
n = pd.read_csv("results/novelty3_selection.csv"); fig, ax = plt.subplots(figsize=(8, 3.6)); x = np.arange(len(n))
ax.bar(x - .2, n.full_dsp, .4, label="largest model (analytical DSP estimate)"); ax.bar(x + .2, n.sel_dsp, .4, label="selected model")
ax.set_xticks(x); ax.set_xticklabels(n.condition, rotation=40, ha="right"); ax.set_ylabel("DSP (estimate, not synthesis)"); ax.legend(); ax.grid(alpha=.3, axis="y"); ax.set_title("Novelty 3: complexity-aware model selection"); save(fig, "fig6_model_selection")
print("figures:", sorted(os.listdir(O)))
# 7 hardware loop (PYNQ-Z2) vs software bit-true model
if os.path.exists("results/hardware/hw_loop.csv"):
    hw = pd.read_csv("results/hardware/hw_loop.csv"); fig, axs = plt.subplots(1, 2, figsize=(9, 3.4))
    axs[0].plot(hw.iteration, hw.acpr_worst_dbc, "o-"); axs[0].set_ylabel("worst ACPR (dBc)"); axs[1].semilogy(hw.iteration, hw.evm_pct, "o-", color="C1"); axs[1].set_ylabel("EVM (%)")
    for a in axs: a.set_xlabel("ILA iteration"); a.grid(alpha=.3)
    fig.suptitle("FPGA-in-the-loop on PYNQ-Z2 (PA = Python Saleh model, no RF hardware)"); save(fig, "fig7_pynq_hardware_loop")
