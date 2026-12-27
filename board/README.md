# PYNQ-Z2 bring-up (executed on a PYNQ-Z2 on 4 Dec 2026; results in results/hardware/)

1. **Build the overlay (laptop, Vivado Tcl console, from the project root):** `source fpga/build_pynq_z2.tcl` (~15-30 min). Produces `board/overlay/dpd.bit` and `dpd.hwh` (same base name) and reports in `fpga/reports/pynq/`. The last console line `=== PYNQ-Z2 BUILD ... WNS ... ===` is the real full-system timing.
2. **Board:** flash the official PYNQ-Z2 SD image from pynq.io (balenaEtcher), boot, connect USB/Ethernet, open `http://pynq:9090` (password `xilinx`).
3. **Copy to the board** (Jupyter upload or `scp`): the whole project folder (or at least `board/`, `algorithms/`, `simulation/`, `config/`).
4. **Bit-exact test:** `cd board && python3 hw_bitexact_test.py` -> `results/hw_bitexact.json`. Passes only if every output word equals the Python golden and the saturation counters match.
5. **FPGA-in-the-loop:** from the project root `python3 board/closed_loop_hw.py` -> `results/hw_loop.csv`. The PA is the Python Saleh model on the ARM (no RF hardware on this board).
6. **Waveforms:** `python3 board/capture_waveforms.py` -> `board/results/hw_waveforms.npz` and `.png` (input, FPGA output, PA output, spectra, AM/AM; same loop as step 5).

Note: run these as root in the Jupyter terminal **without `sudo`**. Under `sudo` the system Python is used and `import pynq` fails (`No module named 'pynq'`).

`--mock` runs the same scripts against a software emulation of the register map to test the host code; mock output is never hardware evidence (the JSON/CSV record the backend name).
Assumptions to check on first run: the DPD register block appears at 0x40000000 (Vivado address map of the first build; the driver reads it from the HWH first); `axi_dma_0` is the DMA's name in the HWH; PYNQ >= 2.7.
