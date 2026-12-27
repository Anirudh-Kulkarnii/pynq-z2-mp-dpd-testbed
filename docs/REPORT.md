# RFSoC-PYNQ Closed-Loop DPD Testbed: Report

## 1. Scope and honesty statement
Simulation, RTL simulation, Vivado implementation and a PYNQ-Z2 board run (bit-exact test and FPGA-in-the-loop with a simulated PA). Items that need a real PA or RF converters (real PA, RFSoC board, RF timing, Fmax, power) were **not done**. Software timings are host wall-clock and must not be read as hardware timing. Assumed clocks in `config/system.yaml` (AXI 100 MHz, PL 245.76 MHz) are assumptions.

## 1b. Stage map
| Stage | Content | Where |
|---|---|---|
| 1 | Setup, configs, assumptions | `config/`, `scripts/setup_env.sh` |
| 2 | Waveform, PA models, metrics | `simulation/` |
| 3 | MP-DPD, ILA, LS/ridge/stability | `algorithms/mp_dpd.py`, `ila.py` |
| 4 | GMP, RLS, model ladder | `algorithms/models.py`, `rls.py` |
| 5 | Closed loop, feedback path | `simulation/closed_loop.py`, `feedback.py` |
| 6 | Novelty 2, alignment | `algorithms/alignment.py`, `run_novelty2.py` |
| 7 | Novelty 1, drift-aware update | `algorithms/adaptive_control.py`, `run_novelty1.py` |
| 8 | Novelty 3, selection and complexity | `algorithms/complexity.py`, `run_novelty3.py` |
| 9 | Fixed point, RTL, testbenches, synthesis | `algorithms/fixedpoint.py`, `src/`, `test/` |
| 10 | Dashboard | `dashboard/app.py` |
| 11 | Report, audit, packaging | `docs/REPORT.md`, `README.md` |

(Mapping is my reading of the staged order; adjust if your numbering differs.)

## 2. System
- Waveform: 64-QAM CP-OFDM, 122.88 MS/s, 512-FFT, 300 active subcarriers (18 MHz in a 20 MHz channel), 7 symbols = 15344 samples, raised-cosine windowed, unit RMS. Input ACPR floor -68.6 dBc.
- PA models: Saleh [1] (memoryless) and a causal GMP-style PA with memory (static polynomial fit to a Rapp-type AM-AM [6] plus AM-PM). Both are *models*, not measurements.
- DPD: memory polynomial [2] (orders 1,3,5,7; memory 5; 20 coefficients), GMP [3] (GMP-S 29, GMP-L 55). Training by indirect learning [4] using complex least squares (column scaling, SVD condition number, auto-ridge, stability checks, rollback) or RLS. Target gain is peak-limited (kappa = 0.85); a plain LS-average target was infeasible.
- Metrics: ACPR (Welch, 18 MHz channels at +-20 and +-40 MHz), EVM (one complex gain removed), NMSE.

## 3. Results (all executed in this rebuild)
**DPD on unseen waveform (seed 9001):** Saleh ACPR -68.5 dBc / EVM 0.012 %, from -28.7 dBc / 8.5 % without DPD. GMP PA ACPR -68.0 dBc / EVM 0.044 %, from -32.3 dBc / 6.5 %. LS and RLS gave the same results.

**Novelty 1, drift-aware update** (60 blocks, PA parameters drift from block 15):

| policy | updates | mean ACPR from block 10 | final ACPR |
|---|---|---|---|
| never | 3 | -49.2 | -38.8 |
| every block | 60 | -65.1 | -68.2 |
| periodic (10) | 8 | -58.1 | -51.8 |
| drift-aware | 27 | -63.9 | -65.8 |

The drift-aware policy used 55 % fewer updates than update-every-block for 1.2 dB worse mean ACPR. It is a trade-off, not a free win. A rare high-PAPR block (33) causes one transient (-43 dBc) under every policy because the DPD extrapolates beyond its trained peak. Debugging found two real defects that were fixed: baseline contaminated by start-up blocks, and alignment zero-fill at block edges inflating measured NMSE.

**Novelty 2, alignment:** estimator max delay error 0.0008 sample at 60 dB SNR, 0.007 at 20 dB; max phase error 0.04 deg. Without alignment the closed loop fails (ACPR -18.8 dBc at 2 samples delay, -8.4 dBc at 7.3 samples). Limitation: aligning against the transmitted reference leaves ~0.007-sample bias, an EVM floor of about 0.18 % in closed loop; ACPR is unaffected (-68.3 dBc). Only integer delay is in RTL (`alignment_unit`); fractional delay and phase are software.

**Novelty 3, MP/GMP selection** (11 conditions): the selector escalates cheapest to costliest and stops at the first model meeting ACPR <= -65 dBc and EVM <= 0.1 % on noise-corrected feedback metrics. 10/11 conditions meet the target on the true PA output and the selector equals the exhaustive oracle in 10/11. The remaining case (GMP PA at IBO 6 dB) is unreachable for every candidate (ACPR about -28.6 dBc); the selector correctly falls back to the largest model but cannot fix it. Mean analytical DSP saving versus GMP-L is 70 %. Before the noise correction the selector matched only 4/11, because feedback noise inflated the measured EVM. Costs are analytical estimates.

**Fixed point (bit-true model):** Q1.15 input, Q2.18 envelope, Q1.17 basis, Q3.15 coefficients with per-order shifts. 16-bit coefficients keep EVM within 0.003 points of 18-bit; 12-bit coefficients give EVM 0.24 % (Saleh) and 14-bit 0.04 %.

## 4. RTL
13 modules: dpd_top, delay_line, polynomial_generator, complex_multiplier, coefficient_bank, accumulator, fixed_point_unit, saturation_rounding, alignment_unit, controller_fsm, status_registers, axi_lite_interface, axi_stream_interface. 1 sample/clock, latency 19 cycles (1+8+2+5+1+1+1; pipelined after the first Vivado timing run, see below), double-buffered coefficients, whole-pipeline back-pressure, saturation counters, MP only (no GMP RTL).
- **Executed:** unit testbench (saturation_rounding, complex_multiplier and polynomial_generator against Python vectors; delay_line, accumulator, alignment_unit, coefficient_bank and controller_fsm directed); end-to-end on three cases (identity, trained coefficients, saturation stress), each with continuous and random-stall/back-pressure streaming. 7/7 runs pass, outputs bit-exact against the Python bit-true model, saturation counters equal the golden. Measured latency 19 cycles (was 14 before timing-driven pipelining; all tests re-run after the change).
- Mutation tests (`test/run_mutation_tests.py`, `results/mutation_results.json`): 7/7 injected RTL faults caught (rounding constant, swap, tap order, coefficient shift, saturation, back-pressure, counter gating). One first run survived: the shift mutation was invisible on the trained case because all shifts are 0, so that mutation now runs on the stress case, which uses shifts 0-3.
- Verilator lint: 0 errors with `-Wall` (width warnings suppressed; iverilog -Wall: 0 warnings).
- **Estimated, not measured:** Yosys `synth_xilinx` (xc7, open source, not Vivado): DSP48E1 88, FDRE 5880, FDSE 124, LUT6 2932, LUT2 2716, CARRY4 834. No timing, no place and route, no RFSoC UltraScale+ mapping.

## 5. Final audit
| Item | Status |
|---|---|
| Waveform, Saleh and GMP PA models, metrics | implemented, executed |
| MP/GMP ILA (LS, RLS) | implemented, executed, verified on unseen waveform |
| Closed loop with unknown delay/phase and noise | implemented, executed |
| Novelty 1, 2, 3 | implemented, executed; limits in section 3 |
| Bit-true fixed-point model | implemented, executed, verified against RTL |
| 13 RTL modules | implemented, simulated, linted |
| RTL resource figures | estimated (Yosys), not Vivado |
| Python verification | 46/46 checks executed and passed (`results/test_stage23.json`) |
| Dashboard (7 pages) | implemented; all 7 pages rendered in headless Chromium with 0 exceptions; screenshots in `results/dashboard_screens/`; pages 3 and 5 viewed |
| GMP in RTL | not implemented |
| AXI-Lite on real PYNQ/PS driver, overlay | executed on PYNQ-Z2 (ID, latency, coefficient, counter registers; bit-exact, 3 vectors) |
| Post-route timing (Vivado, 100 MHz) | executed: WNS +1.291 ns, WHS +0.018 ns (single run) |
| Real PA, RF converters, RF timing, Fmax, power | not done, hardware-dependent |

Not re-done after the sandbox reset: the earlier 48-check suite was replaced by the 46 checks above; the earlier Yosys figures (DSP 98) differ from the current ones (DSP 88) because the RTL was rewritten.

## 6. References

[1] A. A. M. Saleh, "Frequency-independent and frequency-dependent nonlinear models of TWT amplifiers," IEEE Trans. Commun., vol. COM-29, no. 11, pp. 1715-1720, Nov. 1981.

[2] L. Ding et al., "A robust digital baseband predistorter constructed using memory polynomials," IEEE Trans. Commun., vol. 52, no. 1, pp. 159-165, Jan. 2004.

[3] D. R. Morgan, Z. Ma, J. Kim, M. G. Zierdt, and J. Pastalan, "A generalized memory polynomial model for digital predistortion of RF power amplifiers," IEEE Trans. Signal Process., vol. 54, no. 10, pp. 3852-3860, Oct. 2006. (Existence confirmed via IEEE Xplore search this session.)

[4] C. Eun and E. J. Powers, "A new Volterra predistorter based on the indirect learning architecture," IEEE Trans. Signal Process., vol. 45, no. 1, pp. 223-227, Jan. 1997.

[5] C. Rapp, "Effects of HPA-nonlinearity on a 4-DPSK/OFDM signal for a digital sound broadcasting system," Proc. 2nd Eur. Conf. Satellite Commun., Liege, Belgium, Oct. 1991, pp. 179-184.

[6] IEEE Std 1800-2017, SystemVerilog. Arm AMBA AXI4-Lite and AXI4-Stream protocol specifications.

[7] C. Wolf and J. Glaser, "Yosys: a free Verilog synthesis suite," Proc. Austrochip, 2013.

Existence, title, venue and year of [1], [2], [3], [4], [7] were confirmed by Firecrawl search this session (pages for [4] confirmed as 223-227; [1] vol 29 issue 11 confirmed). Page numbers of [1] and [2] and all of [5] (Rapp) were NOT confirmed and come from memory; check them before submission.

### Timing-driven RTL revision (after first Vivado run)
First Vivado 2026.2 out-of-context implementation for xc7z020clg400-1 at a 10 ns clock gave worst setup slack -3.049 ns (88 DSP48E1, ~10.4k LUT, ~4.9k FF). The critical path was |x|^2 (DSP) -> round/saturate -> 32-bit saturating counter in one cycle (13.0 ns). Changes: register m2 before round/saturate, split each polynomial order into product-register and round/saturate stages, register between adder tree and final round, register counter increments. Arithmetic is unchanged; latency 14 -> 19. `fixed_point_unit.sv` is no longer instantiated by the polynomial generator (its two stages are now inline) and is kept only as a reference module. Post-change Vivado run (same flow, 10 ns): worst setup slack **+1.001 ns**, hold +0.046 ns, 0 failing endpoints, 88 DSP48E1 (of 220). Caveats: out-of-context run (no clock-skew/IO model), single run, post-route estimate from the Vivado log, design alone without PS/DMA. This is a timing result for the logic only; it is not a hardware functional test.

### PYNQ-Z2 board flow (written; executed on the board, results below)
Full-system Vivado build (PS7 + AXI DMA + interconnect + DPD, xc7z020clg400-1, 100 MHz, executed on the user's laptop): bitstream generated, setup WNS +1.291 ns, hold WHS +0.018 ns, 13,093 LUT (24.6 %), 10,510 FF (9.9 %), DPD registers at 0x40000000, DMA at 0x40400000. Timing is the router's result from one run; it is not a hardware test.

`fpga/dpd_axi_wrapper.v`, `fpga/build_pynq_z2.tcl` (PS7 + AXI DMA + dpd, 100 MHz), `board/` driver, bit-exact test and FPGA-in-the-loop script. Verified here only by simulation (tlast on the last sample, AW/W on different cycles, delayed BREADY: all in the e2e testbench; 7/7 runs pass) and by running the host scripts against a software emulation. These were first verified in simulation; the board results are in the next section.


### PYNQ-Z2 hardware results (executed on the board, 4 Dec 2026)
Board: PYNQ-Z2, PYNQ 3.1.1, overlay built from `fpga/build_pynq_z2.tcl` (100 MHz, setup WNS +1.291 ns, hold +0.018 ns, 13,093 LUT / 10,510 FF in the full design). Raw outputs: `results/hardware/hw_bitexact.json`, `results/hardware/hw_loop.csv`.
- **Bit-exact test (`board/hw_bitexact_test.py`, backend `pynq-hardware`)**: ID register 0xD0D00001, latency register 19. identity (1000 words), trained (4000), stress (4000): **0 mismatches in 9,000 output words** against the Python bit-true golden vectors; saturation counters equal the golden counts, including the stress case (81 basis and 3,688 output saturation events).
- **FPGA-in-the-loop (`board/closed_loop_hw.py`)**: FPGA = predistorter; PA model, feedback path and ILA least squares = Python on the ARM CPU. ACPR -28.7 dBc (no DPD) -> -62.5 (iteration 1) -> -68.3 dBc (iteration 2, then flat to -68.2); EVM 8.5 % -> 0.24 % -> 0.21 %; 0 hardware-vs-model mismatches over 6 x 15,344 words. Repeating the same loop on the software bit-true model reproduces every metric to 1e-13 (floating-point noise).
- **Captured waveforms (`board/capture_waveforms.py`, backend `pynq-hardware`, 4 Dec 2026)**: raw samples in `results/hardware/hw_waveforms.npz`, figure `results/figures/fig8_pynq_hardware_waveforms.png`. The FPGA output samples `u` (iteration 0 and 5) equal the software bit-true model exactly (max difference 0.0, 15,344 samples each); the PA output differs from the model only by 3.5e-16 (floating-point rounding of the Python PA on ARM vs x86). Recomputed from the stored samples: ACPR -28.72 dBc and EVM 8.507 % without DPD, ACPR -68.23 dBc and EVM 0.244 % at iteration 5, matching the values printed on the board. The stored input differs from a regenerated one by 1.1e-15 (rounding). Panels: spectrum with DPD off/on, 200-sample time-domain view of input vs FPGA output, AM/AM. The spectrum with DPD on flattens at about -88 dB relative to in-band, (cause not isolated: fixed-point quantisation, feedback-path noise or model residual); it is a property of the simulated chain, not a measured RF floor. These are samples processed by the FPGA, not RF measurements: the PA and feedback path are Python models.
- **Limits**: the PA is a simulation model and the feedback path is simulated, so these are not RF measurements. Single run, single waveform, one board. The `dma_wall_s` column is Python plus DMA wall-clock on the ARM and is not a hardware throughput figure. Throughput/latency of the PL itself is 1 sample per clock at 100 MHz by design and was not measured separately on the board.
- **Audit update**: RTL functional correctness on FPGA: *executed on PYNQ-Z2 (bit-exact, 3 vectors)*. Closed loop with real PA / RF converters: *hardware-dependent, not done (needs an RFSoC board and a PA)*.
