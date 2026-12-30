#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare an isolated PCS86 MiSTer experiment; the donor build stays read-only."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
from qualify_card import ROOT, sha, require
from local_paths import external_root, portable

CORE=None  # host MiSTer core checkout, resolved by local_paths
STABLE='build/mister-video-fifo-20261022-r1'
RBF_SHA='f3efb0777c9b74b2ac7d502eba0bac1f2168f2826583fbe7c8f1937490df25f4'


def once(text,old,new):
    require(text.count(old)==1,'unique integration edit: '+old[:90])
    return text.replace(old,new)


def patch_machine(text):
    ports=''' input wire sb_req_ready,sb_rsp_valid,sb_rsp_error,sb_dma_req,sb_irq,sb_device_ready,
 input wire [7:0] sb_rsp_data,sb_device_rdata,
 output wire sb_req_valid,sb_req_io,sb_req_write,sb_req_inta,
 output wire [19:0] sb_req_addr,output wire [7:0] sb_req_data,
 input wire sb_next_valid,output wire sb_next_ready,sb_next_rsp,sb_next_error,
 output wire [7:0] sb_next_data,
 output wire sb_device_valid,sb_device_write,output wire [7:0] sb_device_data,
'''
    text=once(text,' input wire host_scan_valid,',ports+' input wire host_scan_valid,')
    text=once(text,"wire [3:0] dreq={xta_dreq,fdc_dreq,2'b0};","wire [3:0] dreq={xta_dreq,fdc_dreq,sb_dma_req,1'b0};")
    start=text.index(' pcs86_absent_adlib_byte adlib_absent(')
    end=text.index(' cpu_board_byte board(',start)
    text=text[:start]+''' // External Sound Blaster adapter replaces the absent-AdLib terminator.
 assign sb_req_valid=fv && !blocked && !stopped;
 assign sb_req_io=fi;assign sb_req_write=fw;assign sb_req_inta=finta;
 assign sb_req_addr=fa;assign sb_req_data=fd;
 assign board_ready=sb_req_ready;assign fp=sb_rsp_valid;assign fe=sb_rsp_error;assign frdata=sb_rsp_data;
 assign adlib_next_valid=sb_next_valid;assign sb_next_ready=adlib_next_ready;
 assign sb_next_rsp=adlib_next_rsp;assign sb_next_error=adlib_next_error;assign sb_next_data=adlib_next_data;
 assign adlib_pcm=16'sd0;
 assign sb_device_valid=devv && devch==1;
 assign sb_device_write=devw;assign sb_device_data=devdata;
'''+text[end:]
    text=once(text,".external_irq({lpt_irq,fdc_irq,xta_irq,uart_irq,2'b0,keyboard_irq})",
        ".external_irq({lpt_irq,fdc_irq,xta_irq,uart_irq,sb_irq,1'b0,keyboard_irq})")
    # Preserve the existing device-ready/data ternaries, extending only channel1.
    for name,replacement in (('devready','devch==1?sb_device_ready:'),('devrd','devch==1?sb_device_rdata:')):
        pattern=r'(assign\s+'+name+r'\s*=)'
        text,count=re.subn(pattern,lambda m:m[1]+replacement,text)
        require(count==1,'single DMA mux '+name)
    require('.CE_DIVISOR(5)' in text,'retain 10 MHz CPU enable')
    return text


def patch_top(text):
    text=once(text,' wire [127:0] status;', ''' // Experimental audio menu bits: 11..12 card, 13 ROM, 14..15 card gain,
 // 16 CMS installed, 17 gameport installed; speaker remains on 8..9.
 wire ioctl_download,ioctl_wr,ioctl_wait,firmware_hold,sound_fault;
 wire [15:0] ioctl_index;wire [26:0] ioctl_addr;wire [7:0] ioctl_dout;
 wire [127:0] status;''')
    text=once(text,'  "R[0],Reset PCS 86;",', '''  "-,Sound card - applies on reset;","O[12:11],Card,None,AdLib,Snark Barker;",
  "O[13],DSP firmware,Creative 2.02,Anchor 2.01;",
  "F1,BIN,Load Creative DSP (4 KB);","F2,BIN,Load Anchor DSP (4 KB);",
  "O[15:14],Card volume,100%,50%,25%,Mute;",
  "O[16],CMS installed,Off,On;","O[17],Gameport installed,Off,On;",
  "R[0],Reset PCS 86;",''')
    text=once(text,'.status(status),.buttons(buttons)',
        '.ioctl_download(ioctl_download),.ioctl_wr(ioctl_wr),.ioctl_index(ioctl_index),\n  .ioctl_addr(ioctl_addr),.ioctl_dout(ioctl_dout),.ioctl_wait(ioctl_wait),\n  .status(status),.buttons(buttons)')
    text=once(text,'wire reset_n=mem_ready[2] && !reset_sync[1];',
        'wire reset_n=mem_ready[2] && !reset_sync[1] && !firmware_hold;')
    start=text.index(' wire signed [15:0] adlib_pcm;')
    end=text.index(' wire fdc_bus_up;',start)
    text=text[:start]+''' wire signed [15:0] adlib_pcm,audio_left,audio_right;
 wire speaker_bit;
 wire sb_req_valid,sb_req_io,sb_req_write,sb_req_inta,sb_req_ready,sb_rsp_valid,sb_rsp_error;
 wire [19:0] sb_req_addr;wire [7:0] sb_req_data,sb_rsp_data;
 wire sb_next_valid,sb_next_ready,sb_next_rsp,sb_next_error;
 wire [7:0] sb_next_data;
 wire sb_device_valid,sb_device_write,sb_device_ready,sb_dma_req,sb_irq;
 wire [7:0] sb_device_data,sb_device_rdata;
 sb_mister_pcs86 sound(.service_clk(clk),.sound_clk(CLK_50M),.power_reset_n(mem_ready[2]),.machine_reset_n(reset_n),
  .requested_card(status[12:11]),.requested_bank(status[13]),.requested_cms(status[16]),.requested_gameport(status[17]),
  .card_volume(status[15:14]),.speaker_volume(status[9:8]),.speaker_bit(speaker_bit),
  .ioctl_download(ioctl_download),.ioctl_wr(ioctl_wr),.ioctl_index(ioctl_index),.ioctl_addr(ioctl_addr),.ioctl_dout(ioctl_dout),
  .ioctl_wait(ioctl_wait),.firmware_hold(firmware_hold),.fault(sound_fault),.bank_valid_service(),
  .req_valid(sb_req_valid),.req_io(sb_req_io),.req_write(sb_req_write),.req_inta(sb_req_inta),.req_addr(sb_req_addr),.req_data(sb_req_data),
  .req_ready(sb_req_ready),.rsp_valid(sb_rsp_valid),.rsp_error(sb_rsp_error),.rsp_data(sb_rsp_data),
  .next_valid(sb_next_valid),.next_ready(sb_next_ready),.next_rsp(sb_next_rsp),.next_error(sb_next_error),.next_data(sb_next_data),
  .device_valid(sb_device_valid),.device_write(sb_device_write),.device_data(sb_device_data),.device_ready(sb_device_ready),.device_rdata(sb_device_rdata),
  .dma_req(sb_dma_req),.irq(sb_irq),.audio_left(audio_left),.audio_right(audio_right));
 assign AUDIO_S=1'b1;assign AUDIO_L=audio_left;assign AUDIO_R=audio_right;assign AUDIO_MIX=0;
'''+text[end:]
    text=once(text,'  .adlib_enabled(1\'b0)', '''  .sb_req_valid(sb_req_valid),.sb_req_io(sb_req_io),.sb_req_write(sb_req_write),.sb_req_inta(sb_req_inta),
  .sb_req_addr(sb_req_addr),.sb_req_data(sb_req_data),.sb_req_ready(sb_req_ready),.sb_rsp_valid(sb_rsp_valid),.sb_rsp_error(sb_rsp_error),.sb_rsp_data(sb_rsp_data),
  .sb_next_valid(sb_next_valid),.sb_next_ready(sb_next_ready),.sb_next_rsp(sb_next_rsp),.sb_next_error(sb_next_error),.sb_next_data(sb_next_data),
  .sb_device_valid(sb_device_valid),.sb_device_write(sb_device_write),.sb_device_data(sb_device_data),.sb_device_ready(sb_device_ready),.sb_device_rdata(sb_device_rdata),
  .sb_dma_req(sb_dma_req),.sb_irq(sb_irq),
  .adlib_enabled(1'b0)''')
    text=once(text,' || disk_fault;', ' || disk_fault || sound_fault;')
    return text


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core',type=Path,help='host MiSTer core checkout (default: PALIM_MISTER_CORE or work/local-paths.json)')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--audio',choices=['compact','equivalent','reference'],default='compact')
    a=p.parse_args();out=a.output.resolve();core=external_root('mister_core',a.core);stable=core/STABLE
    require(out.is_relative_to(ROOT/'build'),'stage only inside local build/')
    require(not out.exists(),'fresh stage required')
    require(sha(stable/'output_files/PCS86Post.rbf')==RBF_SHA,'immutable stable RBF')
    receipt=json.loads((core/'docs/mister-video-fifo.json').read_text())
    require(receipt['CPU_MHz']==10 and receipt['cpu_8080_retained'],'preserved CPU configuration')
    manifest=json.loads((stable/'fast-lowram-stage.json').read_text())
    names={entry['path'] for entry in manifest['files']}|{'pcs86_fifo_head_bram.sv'}
    baseline={name:sha(stable/name) for name in sorted(names)}
    out.mkdir(parents=True)
    for name in sorted(names):
        require(not Path(name).is_absolute() and '..' not in Path(name).parts,'safe relative source path')
        if name.startswith('opl2/'):continue  # Existing licensed synthesizer is read in place.
        target=out/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(stable/name,target)
    for name,patcher in (('pcs86_bios_uart_demo.v',patch_machine),('pcs86_post.sv',patch_top)):
        (out/name).write_text(patcher((out/name).read_text()),encoding='utf-8')
    def existing_opl_paths(text):
        return re.sub(r'(?m)^([^\n]*-name SYSTEMVERILOG_FILE\s+)(opl2/[^\s\r]+)\s*$',
            lambda m:m[1]+'{'+(stable/m[2]).as_posix()+'}',text)
    for name in ('files.qip','PCS86Post.qsf'):
        path=out/name;path.write_text(existing_opl_paths(path.read_text()),encoding='utf-8')
    # The whole machine keeps its original source order and constraints.
    qsf=(out/'PCS86Post.qsf').read_text()
    qsf=once(qsf,'-name SAVE_DISK_SPACE OFF','-name SAVE_DISK_SPACE ON')
    qsf=once(qsf,'-name NUM_PARALLEL_PROCESSORS ALL','-name NUM_PARALLEL_PROCESSORS 2')
    (out/'PCS86Snark.qsf').write_text(qsf+'\nsource sb_sources.qip\n',encoding='utf-8')
    (out/'PCS86Snark.qpf').write_text('PROJECT_REVISION = "PCS86Snark"\n',encoding='utf-8')
    deps=ROOT/'build/mcu-deps';jt=json.loads((deps/'manifest.json').read_text())
    require(jt['commit']=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57' and not jt['core_modified'],'pinned JT8051')
    sources=[]
    for name,digest in jt['sources'].items():
        path=ROOT/'reference/jtcores'/name;require(sha(path)==digest,'JT source '+name)
        if path.suffix=='.v' and path.parent.name=='hdl':sources.append(path)
    for name,digest in jt['generated'].items():
        require(sha(deps/name)==digest,'JT generated '+name);shutil.copy2(deps/name,out/name)
    cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS dependency '+name)
    sources+=[ROOT/'reference/saa1099/saa1099.sv']
    sources+=[ROOT/'rtl/card'/name for name in ('sb_card_production.sv','sb_card_mcu.sv','sb_card_bridge.sv','sb_gameport.sv','sb_cms_pair.sv')]
    sources+=[ROOT/'rtl/mcu'/name for name in ('sb_firmware_store.sv','sb_mcu_iram.sv')]
    sources+=[ROOT/'rtl/opl/sb_opl_request_bridge.sv']
    sources+=sorted((ROOT/'rtl/mister').glob('*.sv'))+sorted((ROOT/'rtl/analog').glob('*.sv'))
    if a.audio!='compact':
        # Keep the checked-in integration wrapper and existing stages intact.
        # Only this private compilation variant selects the already-qualified
        # reference branch in the one-MCU production composition.
        original=ROOT/'rtl/mister/sb_mister_pcs86.sv'
        variant=out/f'sb_mister_pcs86_{a.audio}.sv'
        variant.write_text(once(original.read_text(),
            'COMPACT_PCM=1,ECONOMY=1',
            f'COMPACT_PCM=0,ECONOMY={0 if a.audio=="reference" else 1}'),encoding='utf-8')
        sources=[variant if path==original else path for path in sources]
    qip=['# SPDX-License-Identifier: GPL-3.0-or-later',
        'set_global_assignment -name SEARCH_PATH {'+(ROOT/'rtl/analog').as_posix()+'}',
        'set_global_assignment -name SEARCH_PATH {'+out.as_posix()+'}']
    for path in sources:qip.append('set_global_assignment -name '+('VERILOG_FILE' if path.suffix=='.v' else 'SYSTEMVERILOG_FILE')+' {'+path.as_posix()+'}')
    qip.append('set_global_assignment -name SDC_FILE {'+(ROOT/'synth/mister_snark.sdc').as_posix()+'}')
    (out/'sb_sources.qip').write_text('\n'.join(qip)+'\n',encoding='utf-8')
    require(baseline=={name:sha(stable/name) for name in baseline},'stable source bytes preserved')
    require(sha(stable/'output_files/PCS86Post.rbf')==RBF_SHA,'stable RBF preserved')
    external={name:digest for name,digest in baseline.items() if name.startswith('opl2/')}
    head=subprocess.check_output(['git','-c','safe.directory='+core.as_posix(),'-c','core.excludesFile=',
        '-C',str(core),'rev-parse','HEAD'],text=True).strip()
    result=dict(schema='snark-mister-stage-v1',core=portable(core),core_head=head,stable_stage=portable(stable),
        stable_rbf_sha256=RBF_SHA,CPU_MHz=10,cpu_8080_retained=True,baseline_source_hashes=baseline,
        changed_existing=['pcs86_bios_uart_demo.v','pcs86_post.sv','files.qip'],
        OPL_sources_read_only=external,OPL_upstream_pin='e1abf4b83052be781d74b2e3e4c76bc641d7328e',
        jt8051=jt,standalone_sources={path.relative_to(ROOT).as_posix():sha(path) for path in sources if path.is_relative_to(ROOT)},
        source_manifest={path.relative_to(out).as_posix():sha(path) for path in out.rglob('*') if path.is_file()},
        firmware_dsp_embedded=False,private_host_bios_preserved=True,board_programmed=False,
        integration_clock_hz=50000000,service_clock_hz=28125000,irq=3,dma=1)
    result['audio_implementation']=a.audio
    result['constraint_hashes']={'synth/mister_snark.sdc':sha(ROOT/'synth/mister_snark.sdc')}
    (out/'snark-stage.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS isolated MiSTer stage',out,'sources',len(baseline),'OPL read-only',len(external))


if __name__=='__main__':main()
