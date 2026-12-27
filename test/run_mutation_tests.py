"""Mutation tests: each RTL mutation MUST be caught (FAIL) by the end-to-end testbench. Results -> results/mutation_results.json."""
import subprocess, shutil, os, re, json
MUT = {
 "no_rounding_constant": ("saturation_rounding.sv", "(1 << (SHIFT-1))", "0"),
 "swap_ignored": ("coefficient_bank.sv", "if (swap) begin", "if (1'b0) begin"),
 "wrong_tap_order": ("delay_line.sv", "assign taps = {sr, din};", "assign taps = {sr[W*(M-2)-1:0], sr[W*(M-1)-1:W*(M-2)], din};"),
 "shift_ignored": ("complex_multiplier.sv", "pr <= ere <<< sh_q; pi <= eim <<< sh_q;", "pr <= ere; pi <= eim;"),
 "no_saturation": ("saturation_rounding.sv", "assign dout = hi ? MAXV[WOUT-1:0] : (lo ? MINV[WOUT-1:0] : shd[WOUT-1:0]);", "assign dout = shd[WOUT-1:0];"),
 "backpressure_ignored": ("axi_stream_interface.sv", "assign adv = ~ov | m_tready;", "assign adv = 1'b1;"),
 "valid_not_gated_counter": ("dpd_top.sv", "wire [1:0] out_n = (adv & tree_valid)", "wire [1:0] out_n = (adv)"),
}
res = {}
for name, (f, old, new) in MUT.items():
    d = f"build/mut_{name}"; shutil.rmtree(d, ignore_errors=True); shutil.copytree("src", d); p = f"{d}/{f}"; s = open(p).read()
    if old not in s: res[name] = "MUTATION NOT APPLIED"; print(name, res[name]); continue
    open(p, "w").write(s.replace(old, new)); case, st = ("stress", 1) if name in ("shift_ignored", "no_saturation", "valid_not_gated_counter", "backpressure_ignored") else ("trained", 1)
    cmd = f'iverilog -g2012 -P tb_dpd_e2e.CASE=\\"{case}\\" -P tb_dpd_e2e.STALL={st} -o {d}/m.vvp {d}/*.sv test/rtl_tb/tb_dpd_e2e.sv && timeout 200 vvp {d}/m.vvp'
    out = subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout; r = "CAUGHT" if "RESULT FAIL" in out else ("SURVIVED" if "RESULT PASS" in out else "NO RESULT")
    res[name] = r; print(f"{name:26s} {r}", flush=True); shutil.rmtree(d, ignore_errors=True)
json.dump(res, open("results/mutation_results.json", "w"), indent=1); print(f"{sum(v=='CAUGHT' for v in res.values())}/{len(res)} mutations caught")
