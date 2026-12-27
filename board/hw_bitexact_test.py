"""Bit-exact hardware test: streams the golden input vectors (made by the Python bit-true model) through the FPGA and compares EVERY output word
and the saturation counters. Run on the board:  sudo python3 hw_bitexact_test.py     (host-code self-test without hardware: --mock)
Writes results/hw_bitexact.json. Only a run with backend 'pynq-hardware' is hardware evidence."""
import sys, os, json, numpy as np; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dpd_driver import PynqDevice, MockDevice, DpdHw, unpack
V = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vectors")
def hexfile(n): return [int(l, 16) for l in open(os.path.join(V, n)).read().split()]
def main():
    dev = MockDevice() if "--mock" in sys.argv else PynqDevice(os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlay", "dpd.bit")); hw = DpdHw(dev)
    info = hw.check(); print("backend:", dev.name, info); res = dict(backend=dev.name, id=hex(info["id"]), latency_reg=info["latency"], cases=[])
    for case in ("identity", "trained", "stress"):
        x = np.array(hexfile(f"{case}_in.hex"), np.uint32); exp = np.array(hexfile(f"{case}_exp.hex"), np.uint32); coef = hexfile(f"{case}_coef.hex"); meta = hexfile(f"{case}_meta.hex")
        hw.idle(); hw.load_words(coef); hw.commit(clear=True, flush=True)
        xr, xi = unpack(x); o_r, o_i, dt = hw.run(xr, xi); got = ((o_i & 0xFFFF) << 16 | (o_r & 0xFFFF)).astype(np.uint32); c = hw.counters(); hw.stop()
        mism = int(np.sum(got != exp)); cnt_ok = (c["env"], c["basis"], c["out"], c["samples"]) == (meta[1], meta[2], meta[3], meta[0])
        r = dict(case=case, n=len(x), mismatches=mism, counters=c, golden=dict(env=meta[1], basis=meta[2], out=meta[3], samples=meta[0]), counters_match=cnt_ok, wall_s=round(dt, 4), result="PASS" if mism == 0 and cnt_ok else "FAIL")
        res["cases"].append(r); print(f"{case:9s} N={len(x)} mismatches={mism} counters_match={cnt_ok} -> {r['result']}")
        if mism: i = int(np.argmax(got != exp)); print(f"   first mismatch idx {i}: got {got[i]:08x} exp {exp[i]:08x}")
    res["all_pass"] = all(c["result"] == "PASS" for c in res["cases"]); os.makedirs("results", exist_ok=True); json.dump(res, open("results/hw_bitexact.json", "w"), indent=1)
    print("ALL PASS" if res["all_pass"] else "FAILURES", "(backend: %s)" % dev.name)
main()
