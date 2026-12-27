"""Host driver for the DPD overlay on PYNQ-Z2. Two back-ends:
   PynqDevice  - real hardware (AXI-Lite MMIO + AXI DMA), runs on the board only.
   MockDevice  - SOFTWARE EMULATION of the register map using the Python bit-true model. It only tests this host code and is never hardware evidence."""
import time, numpy as np
ID, CTRL, STATUS, LATENCY, SAT_ENV, SAT_BASIS, SAT_OUT, SAMPLES, SWAPS, SHIFTS, COEF0 = 0x00, 0x04, 0x08, 0x0C, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x40
EXPECT_ID = 0xD0D00001; K = 20

def pack(re, im): return ((np.asarray(im, np.int64) & 0xFFFF) << 16 | (np.asarray(re, np.int64) & 0xFFFF)).astype(np.uint32)
def unpack(w):
    w = np.asarray(w, np.uint32); re = (w & 0xFFFF).astype(np.int64); im = (w >> 16).astype(np.int64)
    return np.where(re >= 0x8000, re - 0x10000, re), np.where(im >= 0x8000, im - 0x10000, im)

class PynqDevice:
    name = "pynq-hardware"
    def __init__(self, bit="overlay/dpd.bit", dma_name="axi_dma_0", dpd_name="dpd", default_base=0x40000000, timeout=5.0):
        from pynq import Overlay, MMIO, allocate
        self.allocate, self.timeout = allocate, timeout; self.ol = Overlay(bit); self.dma = getattr(self.ol, dma_name)
        base = default_base
        try: base = int(self.ol.ip_dict[dpd_name]["phys_addr"])
        except Exception: pass
        self.mmio = MMIO(base, 0x1000); self.base = base
    def rd(self, off): return int(self.mmio.read(off))
    def wr(self, off, val): self.mmio.write(off, int(val) & 0xFFFFFFFF)
    def _wait(self, ch, what):
        t0 = time.time()
        while not ch.idle:
            if time.time() - t0 > self.timeout: raise TimeoutError(f"DMA {what} did not finish in {self.timeout}s (check TLAST / enable / address map)")
    def stream(self, words):
        n = len(words); ib = self.allocate(shape=(n,), dtype=np.uint32); ob = self.allocate(shape=(n,), dtype=np.uint32)
        ib[:] = words
        if hasattr(ib, "flush"): ib.flush()
        t0 = time.perf_counter(); self.dma.recvchannel.transfer(ob); self.dma.sendchannel.transfer(ib)
        self._wait(self.dma.sendchannel, "MM2S"); self._wait(self.dma.recvchannel, "S2MM"); dt = time.perf_counter() - t0
        if hasattr(ob, "invalidate"): ob.invalidate()
        out = np.array(ob, dtype=np.uint32); ib.freebuffer(); ob.freebuffer(); return out, dt

class MockDevice:
    name = "mock-software-emulation"
    def __init__(self, **kw):
        import sys; sys.path.insert(0, ".."); sys.path.insert(0, ".")
        from algorithms import fixedpoint as F; self.F = F; self.regs = {}; self.coef = {}; self.cnt = dict(env=0, basis=0, out=0, samples=0, swaps=0); self.active = None; self.enable = 0
    def rd(self, off):
        if off == ID: return EXPECT_ID
        if off == LATENCY: return 19
        if off == STATUS: return 0
        return {SAT_ENV: self.cnt["env"], SAT_BASIS: self.cnt["basis"], SAT_OUT: self.cnt["out"], SAMPLES: self.cnt["samples"], SWAPS: self.cnt["swaps"]}.get(off, 0)
    def wr(self, off, val):
        val &= 0xFFFFFFFF
        if off >= COEF0: self.coef[(off - COEF0) // 4] = val
        elif off == SHIFTS: self.coef[2 * K] = val
        elif off == CTRL:
            self.enable = val & 1
            if val & 4: self.cnt = dict(env=0, basis=0, out=0, samples=0, swaps=0)
            if val & 2: self.active = dict(self.coef); self.cnt["swaps"] += 1
    def stream(self, words):
        F = self.F; s = lambda v: v - (1 << 32) if v >= 1 << 31 else v
        c = self.active or {}; cr = np.array([s(c.get(2 * k, (1 << 15) if k == 0 else 0)) for k in range(K)]); ci = np.array([s(c.get(2 * k + 1, 0)) for k in range(K)])
        shw = c.get(2 * K, 0); sh = np.array([(shw >> (4 * i)) & 15 for i in range(4)]); xr, xi = unpack(words)
        o_r, o_i, sat = F.dpd_bittrue(xr, xi, cr, ci, sh, (1, 3, 5, 7), 5)
        for k in ("env", "basis", "out"): self.cnt[k] += sat[k]
        self.cnt["samples"] += len(words); return pack(o_r, o_i), 0.0

class DpdHw:
    def __init__(self, dev): self.dev = dev
    def check(self):
        i, l = self.dev.rd(ID), self.dev.rd(LATENCY)
        if i != EXPECT_ID: raise RuntimeError(f"ID register 0x{i:08X}, expected 0x{EXPECT_ID:08X}: wrong overlay/address map")
        return dict(id=i, latency=l)
    def idle(self, t=1.0):
        t0 = time.time(); self.dev.wr(CTRL, 0)
        while self.dev.rd(STATUS) & 1:
            if time.time() - t0 > t: raise TimeoutError("DPD did not return to idle")
    def load_words(self, words):
        """words: 2K coefficient words (Re(k), Im(k) ...) + 1 packed shift word, raw 32-bit values."""
        for i in range(2 * K): self.dev.wr(COEF0 + 4 * i, words[i])
        self.dev.wr(SHIFTS, words[2 * K])
    def load(self, cr, ci, sh):
        w = []
        for k in range(K): w += [int(cr[k]) & 0xFFFFFFFF, int(ci[k]) & 0xFFFFFFFF]
        w.append(sum(int(s) << (4 * i) for i, s in enumerate(sh))); self.load_words(w)
    def commit(self, clear=True, flush=True):
        """swap shadow->active coefficients, optionally clear counters and the delay-line history, then enable streaming."""
        self.idle()
        if clear or flush: self.dev.wr(CTRL, (4 if clear else 0) | (8 if flush else 0))
        self.dev.wr(CTRL, 2); self.dev.wr(CTRL, 1)
    def run(self, xr, xi):
        out, dt = self.dev.stream(pack(xr, xi)); o_r, o_i = unpack(out); return o_r, o_i, dt
    def counters(self): return dict(env=self.dev.rd(SAT_ENV), basis=self.dev.rd(SAT_BASIS), out=self.dev.rd(SAT_OUT), samples=self.dev.rd(SAMPLES), swaps=self.dev.rd(SWAPS))
    def stop(self): self.idle()
