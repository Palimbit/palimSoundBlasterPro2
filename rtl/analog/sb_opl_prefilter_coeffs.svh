// SPDX-License-Identifier: GPL-3.0-or-later
// Generated OPL loaded-node and mixing pole Q30 coefficients.
function automatic signed [31:0] coefficient(input [2:0] index,input long_period);
    if (CLOCK_HZ==50000000) begin
        if(long_period)begin
            case(index)
                3'd0: coefficient=32'sd988661163;
                3'd1: coefficient=32'sd65784016;
                3'd2: coefficient=-32'sd43863127;
                3'd3: coefficient=32'sd1005162862;
                3'd4: coefficient=-32'sd1435192;
                default: coefficient=0;
            endcase
        end else begin
            case(index)
                3'd0: coefficient=32'sd991137506;
                3'd1: coefficient=32'sd63869318;
                3'd2: coefficient=-32'sd42629756;
                3'd3: coefficient=32'sd1007175199;
                3'd4: coefficient=-32'sd1351542;
                default: coefficient=0;
            endcase
        end
    end
    else if (CLOCK_HZ==28125000) begin
        if(long_period)begin
            case(index)
                3'd0: coefficient=32'sd986739397;
                3'd1: coefficient=32'sd67269918;
                3'd2: coefficient=-32'sd44818433;
                3'd3: coefficient=32'sd1003600491;
                3'd4: coefficient=-32'sd1501899;
                default: coefficient=0;
            endcase
        end else begin
            case(index)
                3'd0: coefficient=32'sd991137506;
                3'd1: coefficient=32'sd63869318;
                3'd2: coefficient=-32'sd42629756;
                3'd3: coefficient=32'sd1007175199;
                3'd4: coefficient=-32'sd1351542;
                default: coefficient=0;
            endcase
        end
    end
    else coefficient=0;
endfunction
function automatic [1:0] source_index(input [2:0] index);
    case(index)
        3'd0: source_index=2'd0;
        3'd1: source_index=2'd2;
        3'd2: source_index=2'd0;
        3'd3: source_index=2'd1;
        3'd4: source_index=2'd2;
        default: source_index=0;
    endcase
endfunction
