from cocotb.triggers import Timer
import cocotb

OPCODES = 256
MICROINSTRUCTIONS = 33
SETTLE_PS = 1


@cocotb.test()
async def test_decoder_matches_netlist(dut):
    """Every opcode decodes to the same addressing mode after synthesis."""
    dut.i_init.value = 0
    dut.i_handle_irq.value = 0
    dut.i_microinstruction.value = 0
    mismatches = []
    for opcode in range(OPCODES):
        dut.i_opcode.value = opcode
        await Timer(SETTLE_PS, unit="ps")
        rtl = int(dut.o_rtl_operand_type.value)
        synth = int(dut.o_synth_operand_type.value)
        if rtl != synth:
            mismatches.append((hex(opcode), rtl, synth))
    assert not mismatches, f"opcode, rtl, netlist: {mismatches[:8]} ({len(mismatches)} total)"


@cocotb.test()
async def test_microcode_matches_netlist(dut):
    """Every opcode and microinstruction steps to the same microinstruction after synthesis."""
    mismatches = []
    for mode in range(4):
        dut.i_init.value = mode & 1
        dut.i_handle_irq.value = mode >> 1
        for opcode in range(OPCODES):
            dut.i_opcode.value = opcode
            for micro in range(MICROINSTRUCTIONS):
                dut.i_microinstruction.value = micro
                await Timer(SETTLE_PS, unit="ps")
                rtl = int(dut.o_rtl_next.value)
                synth = int(dut.o_synth_next.value)
                if rtl != synth:
                    mismatches.append((mode, hex(opcode), micro, rtl, synth))
    assert not mismatches, f"mode, opcode, micro, rtl, netlist: {mismatches[:8]} ({len(mismatches)} total)"
