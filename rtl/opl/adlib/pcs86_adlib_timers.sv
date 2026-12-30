// SPDX-License-Identifier: GPL-3.0-or-later
// YM3812 timer register interface; no read-count/detection shortcuts.
module pcs86_adlib_timers #(parameter integer CLOCK_HZ=28125000)(
 input wire clk,reset_n,write_valid,
 input wire [7:0] address,data,
 output wire [7:0] status
);
 localparam integer T1_DIV=CLOCK_HZ/12500,T2_DIV=CLOCK_HZ/3125;
 reg [7:0] reload1=0,reload2=0,count1=0,count2=0;
 reg [$clog2(T1_DIV)-1:0] phase1=0;
 reg [$clog2(T2_DIV)-1:0] phase2=0;
 reg run1=0,run2=0,mask1=0,mask2=0,flag1=0,flag2=0;
 assign status={flag1|flag2,flag1,flag2,2'b00,3'b110};
 always @(posedge clk)begin
  if(!reset_n)begin
   reload1<=0;reload2<=0;count1<=0;count2<=0;
   phase1<=0;phase2<=0;run1<=0;run2<=0;mask1<=0;mask2<=0;flag1<=0;flag2<=0;
  end else begin
   if(run1)begin
    if(phase1==T1_DIV-1)begin
     phase1<=0;
     if(count1==255)begin count1<=reload1;if(!mask1)flag1<=1;end
     else count1<=count1+1'b1;
    end else phase1<=phase1+1'b1;
   end
   if(run2)begin
    if(phase2==T2_DIV-1)begin
     phase2<=0;
     if(count2==255)begin count2<=reload2;if(!mask2)flag2<=1;end
     else count2<=count2+1'b1;
    end else phase2<=phase2+1'b1;
   end
   if(write_valid)case(address)
    2:reload1<=data;
    3:reload2<=data;
    4:if(data[7])begin flag1<=0;flag2<=0;end
      else begin
       mask1<=data[6];mask2<=data[5];run1<=data[0];run2<=data[1];
       if(data[6])flag1<=0;if(data[5])flag2<=0;
       if(!run1 || !data[0])begin count1<=reload1;phase1<=0;end
       if(!run2 || !data[1])begin count2<=reload2;phase2<=0;end
      end
   endcase
  end
 end
endmodule
