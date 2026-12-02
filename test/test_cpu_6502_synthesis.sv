`timescale 1ps/1ps

// Compares the decoder and microcode with their Yosys netlists, so a synthesis
// difference shows up in simulation.
module test_cpu_6502_synthesis (
    input [7:0] i_opcode,
    input i_init,
    input i_handle_irq,
    input [5:0] i_microinstruction,
    output [3:0] o_rtl_operand_type,
    output [3:0] o_synth_operand_type,
    output [5:0] o_rtl_next,
    output [5:0] o_synth_next
);

m6502_types::operand_type_t rtl_operand_type;
m6502_types::microinstruction_t rtl_next;

assign o_rtl_operand_type = rtl_operand_type;
assign o_rtl_next = rtl_next;

cpu_6502_ir_decoder rtl_decoder (
    .i_opcode(i_opcode),
    .o_operand_type(rtl_operand_type)
);

cpu_6502_ir_decoder_synth synth_decoder (
    .i_opcode(i_opcode),
    .o_operand_type(o_synth_operand_type)
);

cpu_6502_microcode rtl_microcode (
    .i_current_instruction(i_opcode),
    .i_init(i_init),
    .i_handle_irq(i_handle_irq),
    .i_current_microinstruction(m6502_types::microinstruction_t'(i_microinstruction)),
    .o_next_microinstruction(rtl_next)
);

cpu_6502_microcode_synth synth_microcode (
    .i_current_instruction(i_opcode),
    .i_init(i_init),
    .i_handle_irq(i_handle_irq),
    .i_current_microinstruction(i_microinstruction),
    .o_next_microinstruction(o_synth_next)
);

endmodule
