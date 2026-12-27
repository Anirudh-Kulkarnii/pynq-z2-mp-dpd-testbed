"""Runs lint + RTL testbenches and records ONLY what was actually executed (results/rtl_results.json). Run in background for long jobs."""
import subprocess, json, re, os, sys, time
os.makedirs("build", exist_ok=True); os.makedirs("results", exist_ok=True)
RTL = sorted(f"src/{f}" for f in os.listdir("src") if f.endswith(".sv")); res = {"tests": []}
def sh(cmd, timeout=600):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout); return p.returncode, p.stdout + p.stderr
rc, out = sh("iverilog -g2012 -Wall -o build/all.vvp " + " ".join(RTL)); res["iverilog_compile"] = dict(rc=rc, warnings=len([l for l in out.splitlines() if "warning" in l.lower()]))
rc, out = sh("verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -Wno-WIDTH -Wno-PINCONNECTEMPTY --top-module dpd_top " + " ".join(RTL))
res["verilator_lint"] = dict(rc=rc, errors=len([l for l in out.splitlines() if l.startswith("%Error")]), warnings=len([l for l in out.splitlines() if l.startswith("%Warning")]), width_warnings_suppressed=True, tail=out.strip().splitlines()[-3:])
def run_tb(name, tb, params=""):
    t0 = time.time(); rc, out = sh(f"iverilog -g2012 {params} -o build/{name}.vvp {' '.join(RTL)} {tb} && vvp build/{name}.vvp"); line = [l for l in out.splitlines() if l.startswith(("TB_E2E", "TB_UNITS"))]
    lat = re.findall(r"latency .* = (\d+) cycles", out)
    res["tests"].append(dict(name=name, result=("PASS" if line and "RESULT PASS" in line[-1] else "FAIL"), detail=line[-1] if line else out[-300:], latency_cycles=int(lat[0]) if lat else None, wall_s=round(time.time() - t0, 1)))
    print(res["tests"][-1]["name"], res["tests"][-1]["result"], flush=True)
run_tb("units", "test/rtl_tb/tb_units.sv")
for c in ("identity", "trained", "stress"):
    for st in (0, 1): run_tb(f"e2e_{c}_{'stall' if st else 'cont'}", "test/rtl_tb/tb_dpd_e2e.sv", f'-P tb_dpd_e2e.CASE=\\"{c}\\" -P tb_dpd_e2e.STALL={st}')
res["all_pass"] = all(t["result"] == "PASS" for t in res["tests"]); json.dump(res, open("results/rtl_results.json", "w"), indent=1); print("ALL PASS" if res["all_pass"] else "FAILURES")
