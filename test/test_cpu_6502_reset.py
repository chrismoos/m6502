from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, FallingEdge
import cocotb

# Reset vector location
RESET_VECTOR_LO = 0xFFFC
RESET_VECTOR_HI = 0xFFFD

# Status register bits
SR_C = 0  # Carry
SR_Z = 1  # Zero
SR_I = 2  # Interrupt disable
SR_D = 3  # Decimal
SR_B = 4  # Break
SR_V = 6  # Overflow
SR_N = 7  # Negative

# Opcodes
LDA_IMM = 0xA9
LDX_IMM = 0xA2
LDY_IMM = 0xA0
TXS = 0x9A
PHA = 0x48
PLP = 0x28
STA_ABS = 0x8D
NOP = 0xEA
JMP_ABS = 0x4C
INX = 0xE8
CLV = 0xB8

def lo(addr):
    return addr & 0xFF

def hi(addr):
    return (addr >> 8) & 0xFF

def get_acc(dut):
    return int(dut.cpu_6502.register_acc.value)

def get_x(dut):
    return int(dut.cpu_6502.register_x.value)

def get_y(dut):
    return int(dut.cpu_6502.register_y.value)

def get_sp(dut):
    return int(dut.cpu_6502.register_sp.value)

def get_pc(dut):
    return int(dut.cpu_6502.program_counter.value)

def get_sr(dut):
    n = int(dut.cpu_6502.status_negative.value)
    v = int(dut.cpu_6502.status_overflow.value)
    d = int(dut.cpu_6502.status_decimal.value)
    i = int(dut.cpu_6502.status_interrupt.value)
    z = int(dut.cpu_6502.status_zero.value)
    c = int(dut.cpu_6502.status_carry.value)
    return (n << 7) | (v << 6) | (1 << 5) | (0 << 4) | (d << 3) | (i << 2) | (z << 1) | c

def assert_acc(dut, expected):
    actual = get_acc(dut)
    assert actual == expected, f"ACC: expected {expected:#04x}, got {actual:#04x}"

def assert_x(dut, expected):
    actual = get_x(dut)
    assert actual == expected, f"X: expected {expected:#04x}, got {actual:#04x}"

def assert_pc(dut, expected):
    actual = get_pc(dut)
    assert actual == expected, f"PC: expected {expected:#06x}, got {actual:#06x}"

def assert_flag(dut, bit, expected, name=""):
    sr = get_sr(dut)
    actual = (sr >> bit) & 1
    assert actual == expected, \
        f"Flag {name}(bit {bit}): expected {expected}, got {actual} (SR={sr:#04x})"


async def setup_reset_test(dut, reset_vector, program, data=None, cycles=50):
    """
    Setup test with reset vector pointing to program location.

    Args:
        dut: Device under test
        reset_vector: 16-bit address to store in reset vector (0xFFFC/0xFFFD)
        program: List of bytes to write at reset_vector address
        data: Optional dict of addr->value for additional memory setup
        cycles: Number of cycles to run after init
    """
    Clock(dut.i_clk, 100, "ns").start()
    dut.i_reset_n.value = 0
    dut.i_rdy.value = 1
    dut.i_nmi_n.value = 1
    dut.i_irq_n.value = 1
    dut.i_so_n.value = 1

    # Hold reset low for 2 cycles
    await ClockCycles(dut.i_clk, 2)

    # Write reset vector
    dut.ram.mem[RESET_VECTOR_LO].value = lo(reset_vector)
    dut.ram.mem[RESET_VECTOR_HI].value = hi(reset_vector)

    # Write program at reset vector address
    for i, b in enumerate(program):
        dut.ram.mem[reset_vector + i].value = b

    # Write additional data if provided
    if data:
        for addr, val in data.items():
            dut.ram.mem[addr].value = val

    # Release reset
    dut.i_reset_n.value = 1

    # Wait for init sequence (6 cycles) + reset vector read (2 cycles)
    await ClockCycles(dut.i_clk, 8)

    # Run program
    await ClockCycles(dut.i_clk, cycles)


@cocotb.test()
async def test_reset_vector_basic(dut):
    """Reset vector: PC loads from 0xFFFC/0xFFFD after reset."""
    reset_addr = 0x8000
    prog = [
        LDA_IMM, 0x42,  # LDA #$42
        NOP,
    ]
    await setup_reset_test(dut, reset_addr, prog, cycles=4)

    # Verify PC is at reset_addr + program length
    assert_pc(dut, reset_addr + len(prog))
    # Verify instruction executed
    assert_acc(dut, 0x42)


@cocotb.test()
async def test_warm_reset_discards_ldx(dut):
    reset_addr = 0x8000
    await setup_reset_test(dut, reset_addr, [LDX_IMM, 0, LDX_IMM, 0], cycles=4)
    assert_x(dut, 0)

    dut.i_reset_n.value = 0
    await ClockCycles(dut.i_clk, 2)
    dut.i_reset_n.value = 1
    await ClockCycles(dut.i_clk, 9)

    assert_pc(dut, reset_addr)
    assert_x(dut, 0)


@cocotb.test()
async def test_reset_vector_low_address(dut):
    """Reset vector: PC loads correctly for low address (0x0200)."""
    reset_addr = 0x0200
    prog = [
        LDA_IMM, 0xAB,  # LDA #$AB
        NOP,
    ]
    await setup_reset_test(dut, reset_addr, prog, cycles=4)

    assert_pc(dut, reset_addr + len(prog))
    assert_acc(dut, 0xAB)


@cocotb.test()
async def test_reset_vector_high_address(dut):
    """Reset vector: PC loads correctly for high address (0xF000)."""
    reset_addr = 0xF000
    prog = [
        LDA_IMM, 0xCD,  # LDA #$CD
        NOP,
    ]
    await setup_reset_test(dut, reset_addr, prog, cycles=4)

    assert_pc(dut, reset_addr + len(prog))
    assert_acc(dut, 0xCD)


@cocotb.test()
async def test_reset_vector_interrupt_flag_set(dut):
    """Reset: Interrupt disable flag (I) is set after reset."""
    reset_addr = 0x8000
    prog = [NOP, NOP]
    await setup_reset_test(dut, reset_addr, prog, cycles=4)

    # I flag should be set after reset
    assert_flag(dut, SR_I, 1, "I")


@cocotb.test()
async def test_reset_vector_execution_continues(dut):
    """Reset vector: Execution continues normally after reset."""
    reset_addr = 0x8000
    prog = [
        LDA_IMM, 0x10,  # LDA #$10
        LDA_IMM, 0x20,  # LDA #$20 (overwrites)
        LDA_IMM, 0x30,  # LDA #$30 (overwrites)
        NOP,
    ]
    await setup_reset_test(dut, reset_addr, prog, cycles=8)

    assert_pc(dut, reset_addr + len(prog))
    assert_acc(dut, 0x30)


@cocotb.test()
async def test_reset_vector_with_store(dut):
    """Reset vector: Store operations work after reset."""
    reset_addr = 0x8000
    store_addr = 0x0300
    prog = [
        LDA_IMM, 0x55,           # LDA #$55
        STA_ABS, lo(store_addr), hi(store_addr),  # STA $0300
        NOP,
    ]
    await setup_reset_test(dut, reset_addr, prog, cycles=8)

    # Verify store worked
    stored = int(dut.ram.mem[store_addr].value)
    assert stored == 0x55, f"Memory at {store_addr:#06x}: expected 0x55, got {stored:#04x}"


@cocotb.test()
async def test_reset_vector_with_jump(dut):
    """Reset vector: JMP works correctly after reset."""
    reset_addr = 0x8000
    jump_target = 0x9000

    # Program at reset vector jumps to another location
    prog = [
        JMP_ABS, lo(jump_target), hi(jump_target),  # JMP $9000
    ]

    # Program at jump target
    target_prog = [
        LDA_IMM, 0x77,  # LDA #$77
        NOP,
    ]

    data = {}
    for i, b in enumerate(target_prog):
        data[jump_target + i] = b

    await setup_reset_test(dut, reset_addr, prog, data=data, cycles=8)

    # Verify we jumped and executed at new location
    assert_pc(dut, jump_target + len(target_prog))
    assert_acc(dut, 0x77)


@cocotb.test()
@cocotb.parametrize(saved_flags=[0, sum(1 << bit for bit in (SR_N, SR_V, SR_D, SR_Z, SR_C))])
async def test_warm_reset_stack_reads_and_registers(dut, saved_flags):
    reset_addr = 0x8000
    stack_page = 0x0100
    flags_mask = sum(1 << bit for bit in (SR_N, SR_V, SR_D, SR_I, SR_Z, SR_C))
    program = [
        LDX_IMM, 1, TXS, LDY_IMM, 0x37,
        LDA_IMM, saved_flags, PHA, PLP, NOP, NOP,
    ]
    await setup_reset_test(dut, reset_addr, program, cycles=19)
    assert (get_acc(dut), get_x(dut), get_y(dut), get_sp(dut)) == (saved_flags, 1, 0x37, 1)
    assert get_sr(dut) & flags_mask == saved_flags

    interrupted_pc = get_pc(dut)
    dut.i_reset_n.value = 0
    await ClockCycles(dut.i_clk, 4)
    dut.i_reset_n.value = 1

    expected_reads = [interrupted_pc] * 3 + [
        stack_page + 1, stack_page, stack_page + 0xFF,
        RESET_VECTOR_LO, RESET_VECTOR_HI, reset_addr,
    ]
    expected_sync = [0, 1, 0, 0, 0, 0, 0, 0, 1]
    for addr, sync in zip(expected_reads, expected_sync, strict=True):
        await RisingEdge(dut.i_clk)
        assert int(dut.bus_rw.value) == 1
        assert int(dut.bus_addr.value) == addr
        assert int(dut.cpu_sync.value) == sync

    assert (get_acc(dut), get_x(dut), get_y(dut), get_sp(dut)) == (saved_flags, 1, 0x37, 0xFE)
    assert get_sr(dut) & flags_mask == saved_flags | (1 << SR_I)


@cocotb.test()
async def test_reset_vector_page_boundary(dut):
    """Reset vector: PC loads correctly when address crosses page boundary."""
    # Reset vector points to 0x10FF - instruction spans pages
    reset_addr = 0x10FF
    prog = [
        LDA_IMM, 0xEE,  # Opcode at 0x10FF, operand at 0x1100
        NOP,
    ]
    await setup_reset_test(dut, reset_addr, prog, cycles=4)

    assert_pc(dut, reset_addr + len(prog))
    assert_acc(dut, 0xEE)


@cocotb.test()
async def test_so_pin_sets_overflow_flag(dut):
    """SO pin: Falling edge on SO sets the V (overflow) flag."""
    reset_addr = 0x8000
    prog = [
        CLV,
        NOP,  # NOP - V flag should be set now
        CLV,  # CLV - clear overflow flag
        NOP,  # NOP - V flag should be clear now
    ]

    await setup_reset_test(dut, reset_addr, prog, cycles=3)
    assert_flag(dut, SR_V, 0, "V (before SO)")

    dut.i_so_n.value = 0
    await ClockCycles(dut.i_clk, 2)
    assert_flag(dut, SR_V, 1, "V after SO")
    await ClockCycles(dut.i_clk, 2)
    assert_flag(dut, SR_V, 0, "V after CLV")
    await ClockCycles(dut.i_clk, 2)
    assert_flag(dut, SR_V, 0, "V with SO held low")

    # Release SO back to high
    dut.i_so_n.value = 1
    await ClockCycles(dut.i_clk, 2)


@cocotb.test()
async def test_so_pin_edge_triggered(dut):
    """SO pin: Only falling edge triggers, not level."""
    reset_addr = 0x8000
    prog = [
        CLV,  # CLV - ensure V is clear
        NOP,  # NOP
        NOP,  # NOP
        NOP,  # NOP
    ]

    # Start with SO already low
    Clock(dut.i_clk, 100, "ns").start()
    dut.i_reset_n.value = 0
    dut.i_rdy.value = 1
    dut.i_nmi_n.value = 1
    dut.i_irq_n.value = 1
    dut.i_so_n.value = 0  # Start LOW (no edge yet)

    await ClockCycles(dut.i_clk, 2)

    # Write reset vector and program
    dut.ram.mem[RESET_VECTOR_LO].value = lo(reset_addr)
    dut.ram.mem[RESET_VECTOR_HI].value = hi(reset_addr)
    for i, b in enumerate(prog):
        dut.ram.mem[reset_addr + i].value = b

    # Release reset (SO still low)
    dut.i_reset_n.value = 1
    await ClockCycles(dut.i_clk, 8)  # Reset sequence

    # Finish the reset vector fetch and execute CLV.
    await ClockCycles(dut.i_clk, 3)

    # V should be clear - SO being low doesn't set it (no edge)
    assert_flag(dut, SR_V, 0, "V (SO held low, no edge)")

    # Execute NOPs - V should stay clear
    await ClockCycles(dut.i_clk, 4)
    assert_flag(dut, SR_V, 0, "V (still low)")

    # Now create a falling edge: high -> low
    dut.i_so_n.value = 1
    await ClockCycles(dut.i_clk, 2)
    dut.i_so_n.value = 0  # Falling edge
    await ClockCycles(dut.i_clk, 2)

    # NOW V should be set (edge detected)
    assert_flag(dut, SR_V, 1, "V (after falling edge)")
