#!/usr/bin/env bash
pip install -r requirements.txt --break-system-packages
apt-get update && apt-get install -y iverilog verilator yosys
