// SPDX-License-Identifier: GPL-3.0-or-later
// Digital timing contract: axis_ticks are calibrated system-clock durations.
// The caller supplies RC conversion/tolerances; this is not an analog NE558.
module sb_gameport(
    input wire clk,reset_n,enabled,trigger,
    input wire [3:0] buttons_n,axis_connected,
    input wire [95:0] axis_ticks,
    output wire [7:0] data
);
    reg [23:0] remaining[0:3];
    reg [3:0] open_axis;
    genvar n;
    generate for(n=0;n<4;n=n+1)begin:axis
        assign data[n]=enabled && (open_axis[n] || remaining[n]!=0);
        always @(posedge clk)begin
            if(!reset_n || !enabled)begin remaining[n]<=0;open_axis[n]<=0;end
            else if(trigger)begin
                remaining[n]<=axis_ticks[n*24+:24];open_axis[n]<=!axis_connected[n];
            end else if(remaining[n]!=0)remaining[n]<=remaining[n]-1'b1;
        end
    end endgenerate
    assign data[7:4]=buttons_n;
endmodule
