# Tests

RTL and software checks for the memory-polynomial DPD. Run every command from the project root.

| File | Purpose |
| --- | --- |
| `gen_rtl_vectors.py` | Writes golden vectors to `test/vectors/` from the Python bit-true model. |
| `rtl_tb/tb_units.sv` | Unit tests: saturation and rounding, complex multiplier, polynomial generator. |
| `rtl_tb/tb_dpd_e2e.sv` | End-to-end testbench: identity, trained and stress cases, continuous and stalled streaming. |
| `run_rtl_tests.py` | Compiles `src/*.sv` with Icarus Verilog, runs the testbenches and writes `results/rtl_results.json`. |
| `run_mutation_tests.py` | Injects seven RTL faults and checks that each one is caught. |
| `test_stage23.py` | 46 Python checks on the models and the fixed-point rules. |

Needs `iverilog` and `vvp`; Verilator is used for linting. `bash scripts/setup_env.sh` installs them.
