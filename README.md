# Closed-Loop Memory-Polynomial DPD Testbed on the PYNQ-Z2

A bit-exact memory-polynomial digital predistorter (DPD) designed in SystemVerilog, verified against a Python fixed-point model, and run in a closed learning loop on a PYNQ-Z2 (Zynq-7020) board. The power amplifier (PA) and feedback path are simulated in Python.

**Authors:** [Anirudh Kulkarni](https://github.com/Anirudh-Kulkarnii) and [Peta Sai Sri Harshith](https://github.com/harshithpeta11)
**Project Guide:** Shanthi P
**Institution:** RV College of Engineering, Bengaluru

## Project Overview

A power amplifier is most efficient near saturation, but there it distorts the signal and leaks power into adjacent channels. A digital predistorter applies the inverse nonlinearity before the amplifier so that the cascade is closer to linear.

This project builds the predistorter as a synthesizable one-sample-per-clock datapath on the FPGA and trains its coefficients in a closed loop from Python running on the board's ARM processor. The FPGA output is compared word by word with a Python bit-true model.

| Item | Status |
| --- | --- |
| Predistorter RTL, bit-exact test on the PYNQ-Z2 | Executed on hardware (0 mismatches in 9,000 words) |
| FPGA-in-the-loop training run | Executed on hardware, with a simulated PA and feedback path |
| Vivado 2026.2 timing and utilization | Executed (post-route, single runs) |
| PA, feedback path, drift-aware update, delay/phase alignment, MP/GMP selection | Simulated in Python |
| RF measurement with a real PA | Not done |
| Real-time operation at 122.88 MS/s | Not demonstrated (the core runs at 100 MS/s) |

## Working Principle

The predistorter output is a memory polynomial of the input samples:

`u[n] = sum over p in {1,3,5,7}, m in 0..4 of c(p,m) * x[n-m] * |x[n-m]|^(p-1)`

This gives orders 1, 3, 5 and 7 with memory depth 5, so 20 complex coefficients.

Coefficients are trained by indirect learning. A post-distorter is fitted to map the gain-normalized PA output back to the PA input, using complex least squares with column scaling, an SVD condition-number check, automatic ridge regularization and rollback on instability. The target gain is peak-limited (kappa = 0.85). The fitted coefficients are copied to the predistorter and activated by a double-buffered swap between blocks.

## Architecture

The DPD core is `dpd_top` with 12 submodules. The host loads coefficients over AXI4-Lite and streams samples through an AXI DMA.

| Block | Function |
| --- | --- |
| `axi_stream_interface` | One complex Q1.15 sample per clock, with back-pressure. |
| `polynomial_generator` | Envelope and basis terms for p = 1, 3, 5, 7 (8 pipeline stages). |
| `delay_line` | Four delay lines of five taps. |
| `complex_multiplier` | 20 complex multipliers that apply the coefficients. |
| `accumulator` | Five-level adder tree. |
| `saturation_rounding` | Round-half-up and saturation to Q1.15. |
| `coefficient_bank` | Double-buffered coefficients with a swap command. |
| `alignment_unit` | Integer delay alignment. |
| `controller_fsm`, `status_registers`, `axi_lite_interface` | Control, saturation and sample counters, register access. |

Fixed-point formats: Q1.15 input and output, Q2.18 envelope, Q1.17 basis, Q3.15 coefficients. Total latency is 19 cycles.

## Operating Flow

1. Python generates a 64-QAM CP-OFDM block (122.88 MS/s, 18 MHz occupied).
2. The block is streamed through the FPGA predistorter by DMA.
3. The simulated Saleh PA and feedback path (noise, unknown delay and phase) process the output in Python.
4. Delay and phase alignment and least-squares training run on the ARM processor.
5. New coefficients are written over AXI4-Lite and activated by a swap.
6. Steps 2 to 5 repeat for each iteration.

**Overall flow:**

Input Block → FPGA DPD Core → Simulated PA → Feedback and Alignment → Least-Squares Training → Coefficient Swap

## Register Map

| Offset | Register | Access | Function |
| --- | --- | --- | --- |
| `0x00` | ID | Read | `0xD0D00001` |
| `0x04` | CTRL | Read/Write | bit 0 enable, bit 1 swap, bit 2 clear counters, bit 3 flush |
| `0x08` | STATUS | Read | Controller status |
| `0x0C` | LATENCY | Read | 19 |
| `0x10` | SAT_ENV | Read | Envelope-stage saturation count |
| `0x14` | SAT_BASIS | Read | Basis-stage saturation count |
| `0x18` | SAT_OUT | Read | Output-stage saturation count |
| `0x1C` | SAMPLES | Read | Samples processed |
| `0x20` | SWAPS | Read | Coefficient swaps |
| `0x24` | SHIFT | Write | Coefficient shift (shadow bank) |
| `0x28` | ALIGN_DELAY | Read/Write | Integer delay in samples |
| `0x40` onward | Coefficient bank | Write | Shadow coefficients |

## How to Test

Software and RTL simulation (no board needed):

```bash
bash scripts/setup_env.sh                 # pip dependencies, iverilog, verilator, yosys
python test/gen_rtl_vectors.py            # golden vectors from the bit-true Python model
python test/run_rtl_tests.py              # unit tests and 6 end-to-end runs
python test/run_mutation_tests.py         # 7 injected RTL faults
python test/test_stage23.py               # 46 Python checks
```

On the PYNQ-Z2 (see `board/README.md`):

1. Build the overlay in the Vivado Tcl console with `source fpga/build_pynq_z2.tcl`.
2. Copy the project folder to the board.
3. Run `python3 board/hw_bitexact_test.py` for the bit-exact test.
4. Run `python3 board/closed_loop_hw.py` for the FPGA-in-the-loop run.

## Verification

- Unit tests for saturation and rounding, the complex multiplier and the polynomial generator, with vectors from the Python model. The delay line, accumulator, alignment unit, coefficient bank and controller are tested with directed tests.
- End-to-end testbench with three cases (identity, trained coefficients, saturation stress), each with continuous and random-stall streaming. It checks output words, saturation counters, `tlast` and split AW/W AXI-Lite writes. All 7 runs pass.
- Mutation tests: seven injected RTL faults were all caught.
- On the board: 0 mismatches in 9,000 words and matching saturation counters.

## Results

| Metric | Without DPD | With DPD (iteration 5) |
| --- | --- | --- |
| ACPR (dBc) | -28.7 | -68.2 |
| EVM (%) | 8.5 | 0.24 |
| NMSE (dB) | -19.6 | -52.2 |

These come from the FPGA-in-the-loop run with a **simulated** Saleh PA. The ACPR after DPD is near the input waveform's own floor of -68.6 dBc.

| Vivado 2026.2, xc7z020clg400-1 | Setup slack | Hold slack |
| --- | --- | --- |
| Core, first RTL (10 ns) | -3.049 ns | n/a |
| Core, pipelined (10 ns) | +1.001 ns | +0.046 ns |
| Full system (100 MHz) | +1.291 ns | +0.018 ns |

The full system uses 13,093 LUTs (24.6 %), 10,510 flip-flops (9.9 %) and 88 of 220 DSP48E1 blocks (core).

## Repository Structure

```
.
├── src/            SystemVerilog RTL (dpd_top and 12 submodules)
├── test/           RTL testbenches, golden vectors, Python checks, mutation tests
├── algorithms/     MP/GMP models, indirect learning, alignment, drift control, fixed point
├── simulation/     Waveform, PA models, feedback path, metrics, closed loop
├── experiments/    Scripts that produce the simulation results
├── board/          PYNQ-Z2 driver, bit-exact test, closed-loop run, overlay
├── fpga/           Vivado build and synthesis scripts, AXI wrapper
├── config/         YAML configuration
├── dashboard/      Streamlit dashboard
├── results/        Result files, figures and hardware captures
├── scripts/        Environment setup, synthesis and figure scripts
├── docs/           Project report
└── diagrams/       Block diagrams
```

## Tools and Technologies

- SystemVerilog
- Icarus Verilog and Verilator
- Yosys
- Vivado 2026.2
- PYNQ 3.1.1 on the PYNQ-Z2 (Zynq-7020)
- Python (NumPy, SciPy, pandas, Matplotlib, scikit-learn)
- Streamlit

## Acknowledgements

We thank the Department of Electronics and Telecommunication Engineering, RV College of Engineering, Bengaluru, for the resources and facilities, and our guide Shanthi P for her guidance.

Developed at RV College of Engineering, Bengaluru, Karnataka, India.
