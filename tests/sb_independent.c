/* SPDX-License-Identifier: GPL-3.0-or-later
 * Original external-latch/host harness for unmodified emu8051.
 * Private ROM is a runtime input. No DSP command parsing in the latch model.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "emu8051.h"

static struct em8051 cpu;
static unsigned char program[65536], external[65536], payload[18];
static unsigned char to_dsp,to_pc,old_p3=255;
static int dav_dsp,dav_pc,drq,irq,recording,case_id=-1,checks,samples,accepted,irq_count;
static unsigned long ticks;
static FILE *trace;
static int exceptions[6];

static unsigned char r(unsigned n) {
    return cpu.mLowerData[((cpu.mSFR[REG_PSW]>>3)&3)*8+n];
}
static void event(const char *kind,int value) {
    fprintf(trace,"%d,%s,%lu,%u,%d,%u,%u\n",case_id,kind,ticks,cpu.mPC,value,r(3),r(2));
}
static void check(int ok,const char *message) {
    if(!ok) {fprintf(stderr,"CHECK %s case=%d ticks=%lu pc=%04x\n",message,case_id,ticks,cpu.mPC);exit(2);}
    checks++;
}
static unsigned char read_p2(struct em8051 *c,unsigned char address) {
    (void)address;
    return c->mSFR[REG_P2] & ((dav_dsp?128:0)|(dav_pc?64:0)|63);
}
static unsigned char read_box(struct em8051 *c,unsigned short address) {
    (void)c;(void)address;
    check(dav_dsp,"MOVX reads a full input latch");dav_dsp=0;
    return to_dsp;
}
static void write_box(struct em8051 *c,unsigned short address,unsigned char value) {
    (void)c;(void)address;
    check(!dav_pc,"MOVX never overwrites host response");to_pc=value;dav_pc=1;
}
static void write_p1(struct em8051 *c,unsigned char address) {
    (void)address;
    if(recording) {event("dac",c->mSFR[REG_P1]);samples++;}
}
static void write_p3(struct em8051 *c,unsigned char address) {
    unsigned char p=c->mSFR[REG_P3];(void)address;
    if(!(old_p3&32) && (p&32)) {drq=1;if(recording)event("drq",1);}
    if(!(old_p3&4) && (p&4)) {irq=1;if(recording)event("irq",1);}
    old_p3=p;
}
static void exception(struct em8051 *c,int code) {
    (void)c;
    if(code>=0 && code<6)exceptions[code]++;
    // Interrupt preservation warnings are debugger policy, not CPU traps.
    check(code!=EXCEPTION_STACK && code!=EXCEPTION_ILLEGAL_OPCODE,"no stack/illegal-op exception");
}
static void step(unsigned count) {
    while(count--) {
        unsigned char prior=r(3);
        tick(&cpu);ticks++;
        check(cpu.mPC<4096,"PC remains in supplied 4 KiB ROM");
        if(recording && r(3)!=prior)event("r3",r(3));
        check(ticks<100000000UL,"global timeout");
    }
}
static int busy(void) {return dav_dsp || (cpu.mSFR[REG_P3]&8);}
static int dma_req(void) {return drq && !(cpu.mSFR[REG_P3]&16);}
static void send(unsigned char value) {
    unsigned limit=200000;
    while(busy() && --limit)step(1);
    check(!busy(),"host write ready");
    to_dsp=value;dav_dsp=1;event("host",value);step(1);
}
static unsigned char receive(void) {
    unsigned limit=200000;unsigned char value;
    while(!dav_pc && --limit)step(1);
    check(dav_pc,"response arrives");value=to_pc;dav_pc=0;event("response",value);return value;
}
static void boot(void) {
    recording=0;dav_dsp=dav_pc=drq=irq=0;old_p3=255;
    reset(&cpu,false);check(receive()==0xaa,"boot AA");
    send(0xd1);send(0x40);send(156);step(100);
}
static void begin_case(int id) {
    case_id=id;boot();samples=accepted=irq_count=0;recording=1;event("start",id);
}
static void service_irq(void) {
    if(irq) {irq_count++;event("irq_accepted",accepted);irq=0;}
}
static void grant(unsigned char value) {
    unsigned limit=200000;
    while(!dma_req() && --limit) {service_irq();step(1);}
    service_irq();check(dma_req(),"DMA request arrives");
    check(!dav_dsp,"DMA input latch empty");accepted++;
    to_dsp=value;dav_dsp=1;drq=0;event("ack",value);step(1);
}
static void end_stream(int expected) {
    unsigned limit=200000;
    while((irq_count<expected || !(cpu.mSFR[REG_P3]&16)) && --limit) {service_irq();step(1);}
    service_irq();check(irq_count==expected,"one IRQ per block");
    check(!dma_req() && (cpu.mSFR[REG_P3]&16),"DMA stops");
    step(200);check(!irq && !dma_req(),"stream remains stopped");event("end",samples);recording=0;
}
static void start_adpcm(unsigned char command,int length) {
    send(command);send((unsigned char)(length-1));send((unsigned char)((length-1)>>8));
}
int main(int argc,char **argv) {
    FILE *f;size_t n;
    check(argc==3,"usage: executable private-program.bin stimulus.bin");
    memset(program,255,sizeof(program));f=fopen(argv[1],"rb");check(f!=NULL,"ROM opens");
    n=fread(program,1,sizeof(program),f);fclose(f);check(n==4096,"ROM has 4096 bytes");
    f=fopen(argv[2],"rb");check(f!=NULL,"stimulus opens");n=fread(payload,1,sizeof(payload),f);
    fclose(f);check(n==18,"stimulus has 18 bytes");
    trace=fopen("trace.csv","w");check(trace!=NULL,"trace opens");
    fprintf(trace,"case,event,tick,pc,value,r3,r2\n");
    cpu.mCodeMem=program;cpu.mCodeMemMaxIdx=65535;
    cpu.mExtData=external;cpu.mExtDataMaxIdx=65535;
    cpu.sfrread[REG_P2]=read_p2;cpu.sfrwrite[REG_P1]=write_p1;cpu.sfrwrite[REG_P3]=write_p3;
    cpu.xread=read_box;cpu.xwrite=write_box;cpu.except=exception;
    for(int mode=0;mode<3;mode++) {
        unsigned char command=mode==0?0x75:mode==1?0x77:0x17;
        begin_case(mode*10);start_adpcm(command,18);
        for(int j=0;j<18;j++)grant(payload[j]);
        end_stream(1);
        begin_case(mode*10+1);start_adpcm(command,9);
        for(int j=0;j<9;j++)grant(payload[j]);
        end_stream(1);
        recording=1;event("continuation",samples);start_adpcm(command&0xfe,9);
        for(int j=9;j<18;j++)grant(payload[j]);
        end_stream(2);
        begin_case(mode*10+2);start_adpcm(command,9);
        for(int j=0;j<18;j++) {
            grant(payload[j]);if(j==2) {event("queue_next",9);start_adpcm(command&0xfe,9);}
        }
        end_stream(2);
        begin_case(mode*10+3);send(0x48);send(8);send(0);send(command|8);
        for(int j=0;j<18;j++) {grant(payload[j]);if(j==10)send(0xda);}
        end_stream(2);
    }
    fclose(trace);
    printf("PASS INDEPENDENT cases=12 checks=%d ticks=%lu\n",checks,ticks);
    printf("DEBUG_POLICY_EXCEPTIONS");for(int i=0;i<6;i++)printf(" %d",exceptions[i]);puts("");
    return 0;
}
