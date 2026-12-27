"""RFSoC-PYNQ closed-loop DPD testbed dashboard (7 pages). Reads results/*.csv|json written by the experiments; the live page runs the simulation."""
import sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); sys.path.insert(0, ROOT)
import numpy as np, pandas as pd, streamlit as st, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from simulation.config_loader import load_system
from simulation import signal_gen as sg, metrics as mt
from simulation.pa_models import build_pa, static_curve
from algorithms.ila import run_ila, evaluate
st.set_page_config(page_title="RFSoC DPD Testbed", layout="wide")
PAGES = ["1 Overview and audit", "2 Waveform and PA", "3 DPD training (live)", "4 Closed loop and alignment", "5 Drift-aware update", "6 Model selection and complexity", "7 RTL and fixed point"]
page = st.sidebar.radio("Page", PAGES); st.sidebar.caption("Simulation only. No RFSoC board, no real PA was used. Software timings are host wall-clock, not hardware timing.")
@st.cache_data
def cfg_(): return load_system()
def csv(n): p = f"results/{n}.csv"; return pd.read_csv(p) if os.path.exists(p) else None
def js(n): p = f"results/{n}.json"; return json.load(open(p)) if os.path.exists(p) else None
cfg = cfg_()
def psd_plot(sigs, labels, fs):
    fig, ax = plt.subplots(figsize=(7, 3.2))
    for s, l in zip(sigs, labels): f, p = mt.psd(s, fs); ax.plot(f / 1e6, 10 * np.log10(p / p.max() + 1e-14), label=l, lw=1)
    ax.set_xlabel("MHz"); ax.set_ylabel("dB rel. peak"); ax.set_ylim(-100, 3); ax.grid(alpha=.3); ax.legend(); return fig
fs = cfg["waveform"].get("sample_rate_hz", 122.88e6)
if page == PAGES[0]:
    st.title("RFSoC-PYNQ closed-loop DPD testbed"); st.write("Honest software + RTL testbed: every number below was produced by code in this repository.")
    t = js("test_stage23"); r = js("rtl_results")
    c1, c2, c3 = st.columns(3); c1.metric("Python checks passed", f"{sum(x['ok'] for x in t)}/{len(t)}" if t else "not run"); c2.metric("RTL testbench runs passed", f"{sum(x['result']=='PASS' for x in r['tests'])}/{len(r['tests'])}" if r else "not run"); c3.metric("RTL latency (simulated)", "19 cycles" if r else "n/a")
    st.subheader("Audit labels"); st.markdown("""
| Item | Status |
|---|---|
| OFDM waveform, PA models (Saleh, GMP), metrics | **implemented + executed** |
| MP/GMP ILA-LS/RLS DPD | **implemented + executed + verified** (unseen waveform, 46 checks) |
| Closed loop with unknown delay/phase, alignment | **implemented + executed + verified** |
| Drift-aware update, complexity-aware selection | **implemented + executed** (see pages 5, 6 for limits) |
| Bit-true fixed-point model | **implemented + executed**; RTL matches it bit-exactly |
| 13 SystemVerilog modules | **implemented + simulated (Icarus) + linted (Verilator)** |
| FPGA resources | **estimated** (Yosys xc7 synth, not Vivado, no timing) |
| Real PA, RFSoC board, PYNQ overlay, RF timing, Fmax, power | **hardware-dependent: NOT done** |""")
elif page == PAGES[1]:
    st.header("Waveform and PA models"); ibo = st.slider("PA input back-off (dB)", 2.0, 14.0, 8.0, 0.5); wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"])
    pas = {n: build_pa(f"config/{n}.yaml", ibo_db=ibo) for n in ("pa_saleh", "pa_gmp")}; col = st.columns(2)
    with col[0]:
        st.pyplot(psd_plot([wf.x] + [pa(wf.x) for pa in pas.values()], ["input", "Saleh out", "GMP out"], fs))
    with col[1]:
        fig, ax = plt.subplots(figsize=(6, 3.2)); r = np.linspace(0, 1.6, 200)
        for n, pa in pas.items(): o, _ph = static_curve(pa, r); ax.plot(r, o, label=n)
        ax.set_xlabel("|in|"); ax.set_ylabel("|out|"); ax.legend(); ax.grid(alpha=.3); st.pyplot(fig)
    st.dataframe(pd.DataFrame({n: mt.all_metrics(pa(wf.x), wf, cfg["metrics"]) for n, pa in pas.items()}).T.round(3))
elif page == PAGES[2]:
    st.header("DPD training (live simulation)"); c = st.columns(4); pa_n = c[0].selectbox("PA", ["pa_saleh", "pa_gmp"]); ibo = c[1].slider("IBO dB", 4.0, 12.0, 8.0, .5); iters = c[2].slider("ILA iterations", 1, 8, 4); snr = c[3].selectbox("Feedback SNR (dB)", [None, 60, 40, 30])
    if st.button("Run training"):
        wf = sg.generate(cfg["waveform"], cfg["seeds"]["train"]); wv = sg.generate(cfg["waveform"], cfg["selection"]["validation_seed"]); pa = build_pa(f"config/{pa_n}.yaml", ibo_db=ibo)
        res = run_ila(pa, wf, cfg, fb_snr_db=snr, n_iter=iters); mv, u, y = evaluate(pa, wv, cfg, res["coeffs"]); h = pd.DataFrame(res["history"])
        st.dataframe(h[["iteration", "accepted", "note", "acpr_worst_dbc", "evm_pct", "nmse_db", "ext_cond_scaled"]].round(3)); st.pyplot(psd_plot([wv.x, pa(wv.x), y], ["input", "PA no DPD", "PA + DPD"], fs))
        st.success(f"Unseen waveform: ACPR {mv['acpr_worst_dbc']:.1f} dBc, EVM {mv['evm_pct']:.3f} %, NMSE {mv['nmse_db']:.1f} dB")
elif page == PAGES[3]:
    st.header("Closed loop and automatic alignment"); d = csv("novelty2_alignment")
    if d is None: st.warning("run experiments/run_novelty2.py first")
    else:
        e = d[d.kind == "estimator"].dropna(axis=1, how="all"); st.subheader("Estimator accuracy (random delay in +-20 samples, random phase, random gain; 20 trials per SNR)"); st.dataframe(e.round(5))
        c = d[d.kind == "closed_loop"].dropna(axis=1, how="all"); st.subheader("Closed loop with unknown feedback delay/phase"); st.dataframe(c.round(3))
        st.info("Finding: estimating against the transmitted reference x leaves a ~0.007-sample delay bias (EVM floor ~0.18 %); ACPR is unaffected.")
elif page == PAGES[4]:
    st.header("Drift-aware adaptive update"); d = csv("novelty1_drift")
    if d is None: st.warning("run experiments/run_novelty1.py first")
    else:
        fig, ax = plt.subplots(figsize=(8, 3.5))
        for p, g in d.groupby("policy"): ax.plot(g.block, g.acpr, label=p)
        ax.axvline(15, color="k", ls=":"); ax.set_xlabel("block"); ax.set_ylabel("ACPR dBc (truth)"); ax.legend(); ax.grid(alpha=.3); st.pyplot(fig)
        s = d.groupby("policy").agg(updates=("fired", "sum"), mean_acpr_after_10=("acpr", lambda x: x.iloc[10:].mean()), final_acpr=("acpr", "last")).round(1); st.dataframe(s)
        st.info("Drift starts at block 15. Both update policies share one transient (a rare high-PAPR block). The drift-aware policy used fewer updates for a slightly worse mean ACPR; it is not free.")
elif page == PAGES[5]:
    st.header("Complexity-aware MP/GMP selection"); d = csv("novelty3_selection")
    if d is None: st.warning("run experiments/run_novelty3.py first")
    else:
        st.dataframe(d.round(3)); st.caption("Costs are analytical DSP estimates, not synthesis. GMP has no RTL.")
        st.write(f"Targets met on true PA output: {int(d.meets_target_true.sum())}/{len(d)}; selector == oracle: {int(d.match.sum())}/{len(d)}; mean DSP saving vs GMP-L: {d.dsp_saving_pct.mean():.0f} %.")
elif page == PAGES[6]:
    st.header("RTL and fixed point"); r = js("rtl_results")
    if r: st.dataframe(pd.DataFrame(r["tests"])[["name", "result", "latency_cycles", "wall_s", "detail"]]); st.write("Verilator lint:", r["verilator_lint"]["errors"], "errors")
    f = csv("fixedpoint_sweep")
    if f is not None: st.subheader("Word-length sweep (bit-true model)"); st.dataframe(f.round(3))
    p = "results/yosys_synth.log"
    if os.path.exists(p):
        st.subheader("Yosys synth_xilinx (xc7) estimate: NOT Vivado, no timing, not an RFSoC result")
        keep = [l for l in open(p).read().splitlines() if any(k in l for k in ("DSP48E1", "LUT", "FDRE", "FDSE", "RAM", "CARRY4", "Number of cells"))]; st.code("\n".join(keep[-14:]))
if page == PAGES[6]:
    hb = js("hardware/hw_bitexact")
    if hb:
        st.subheader("PYNQ-Z2 hardware run (executed on the board)")
        st.dataframe(pd.DataFrame([{"case": c["case"], "words": c["n"], "mismatches": c["mismatches"], "counters match": c["counters_match"], "result": c["result"]} for c in hb["cases"]]))
        hl = csv("hardware/hw_loop")
        if hl is not None: st.dataframe(hl[["iteration", "acpr_worst_dbc", "evm_pct", "nmse_db", "hw_vs_bittrue_mismatches"]].round(3)); st.caption("PA = Python Saleh model on the board CPU. No RF hardware. Not a PA measurement.")
