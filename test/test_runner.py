import os
import shutil
import subprocess
from pathlib import Path
import pytest
from cocotb_tools.runner import get_runner

TESTS = ['test_mcu', 'test_mcu_no_led', 'test_cpu_6502', 'test_cpu_6502_reset', 'test_bram', 'test_clock_control', 'test_timer', 'test_gpio_mux', 'test_uart', 'test_cpu_6502_synthesis', 'test_cpu_6502_netlist', 'test_cpu_6502_reset_netlist']

DECODE_MODULES = ["cpu_6502_ir_decoder", "cpu_6502_microcode"]
CPU_MODULES = ["cpu_6502", "cpu_6502_alu", "cpu_6502_ir_decoder", "cpu_6502_microcode"]
NETLIST_LINT_OFF = ["DECLFILENAME", "UNUSEDSIGNAL", "UNUSEDPARAM", "WIDTHTRUNC", "UNOPTFLAT"]

# Runs a CPU test bench against the Yosys netlist of the CPU instead of its RTL.
# Values are the test bench and the CPU parameters it sets.
NETLIST_TESTS = {
    "test_cpu_6502_netlist": ("test_cpu_6502", {"START_PC": 0x400, "START_PC_ENABLED": 1}),
    "test_cpu_6502_reset_netlist": ("test_cpu_6502_reset", {"START_PC": 0, "START_PC_ENABLED": 0}),
}

def yosys_netlist(rtl_path, netlist, modules, commands, read_options=""):
    """Writes a Yosys netlist of the modules after the given commands, readable by Verilator."""
    yosys = shutil.which("yosys")
    if yosys is None:
        pytest.skip("yosys is not installed")
    netlist.parent.mkdir(parents=True, exist_ok=True)
    reads = " ".join(f"read_verilog -sv {read_options} -I{rtl_path} {rtl_path / m}.sv;" for m in ["m6502_types", *modules])
    subprocess.run([yosys, "-q", "-p", f"{reads} {commands}; write_verilog -noattr {netlist}"], check=True)
    header = "".join(f"/* verilator lint_off {code} */\n" for code in NETLIST_LINT_OFF)
    netlist.write_text(header + netlist.read_text())
    return netlist

def synthesize_decode(rtl_path, build_dir):
    """The decoder and microcode after Yosys, with each module renamed to *_synth."""
    renames = " ".join(f"rename {m} {m}_synth;" for m in DECODE_MODULES)
    return yosys_netlist(rtl_path, build_dir / "cpu_6502_decode_synth.v", DECODE_MODULES,
                         f"proc; opt; techmap; opt; {renames}")

def synthesize_cpu(rtl_path, build_dir, params):
    """The CPU after generic Yosys synthesis, keeping the cpu_6502 name and parameters."""
    chparams = " ".join(f"-chparam {name} {value}" for name, value in params.items())
    netlist = yosys_netlist(rtl_path, build_dir / "cpu_6502_synth.v", CPU_MODULES,
                            f"hierarchy -top cpu_6502 {chparams}; synth -flatten -noabc -top cpu_6502; "
                            "rename -top cpu_6502", read_options="-defer")
    netlist.write_text(declare_parameters(netlist.read_text(), "cpu_6502", params))
    return netlist

def declare_parameters(netlist, module, params):
    """Declares the parameters a netlist was built with, and stops the simulation if an
    instance overrides them with other values."""
    declarations = ", ".join(f"parameter {name} = {value}" for name, value in params.items())
    mismatch = " || ".join(f"{name} != {value}" for name, value in params.items())
    check = f'initial if ({mismatch}) $fatal(1, "netlist built with other parameters");\n'
    netlist = netlist.replace(f"module {module}(", f"module {module} #({declarations}) (", 1)
    head, tail = netlist.rsplit("endmodule", 1)
    return head + check + "endmodule" + tail

@pytest.mark.parametrize("test", TESTS)
def test_runner(test):
    sim = os.getenv("SIM", "verilator")
    waves = os.getenv("WAVES", "0") == "1"

    proj_path = Path(__file__).resolve().parent
    rtl_path = proj_path.parent / "rtl"
    bench, cpu_params = NETLIST_TESTS.get(test, (test, None))
    build_dir = proj_path.parent / "sim_build" / test
    package = rtl_path / "m6502_types.sv"
    sources = [package, proj_path / f"{bench}.sv"]
    rtl_sources = [path for path in sorted(rtl_path.rglob("*.sv")) if path != package]
    if cpu_params is not None:
        rtl_sources = [f for f in rtl_sources if f.stem not in CPU_MODULES]
        sources.append(synthesize_cpu(rtl_path, build_dir, cpu_params))
    sources.extend(rtl_sources)

    if bench in ["test_cpu_6502", "test_cpu_6502_reset", "test_mcu", "test_mcu_no_led"]:
        sources.append(proj_path / "bus_ram.sv")

    if test == "test_cpu_6502_synthesis":
        sources.append(synthesize_decode(rtl_path, build_dir))

    runner = get_runner(sim)

    build_args = []
    if sim == "verilator":
        build_args = ["--timing", "-Wall", "-Werror-PINMISSING", "-Werror-WIDTHTRUNC", "-Werror-WIDTHEXPAND", "-Werror-WIDTHCONCAT"]

    runner.build(
        sources=sources,
        hdl_toplevel=bench,
        includes=[proj_path / "../rtl/"],
        build_dir=build_dir,
        always=True,
        waves=waves,
        build_args=build_args
    )

    testcase = os.getenv("TESTCASE", None)
    print(testcase)
    runner.test(hdl_toplevel=bench, test_module=bench, testcase=testcase)