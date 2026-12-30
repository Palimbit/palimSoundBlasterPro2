#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize verified local MiSTer evidence, including failed timing closure."""
import argparse
import json
from pathlib import Path
from qualify_card import ROOT, sha, require


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('stage','native','reference','dma','regression'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    stage=a.stage.resolve();metadata=json.loads((stage/'snark-stage.json').read_text())
    build=json.loads((stage/'snark-build-result.json').read_text())
    receipts={}
    for name in ('native','reference','dma','regression'):
        path=getattr(a,name).resolve()/'result.json';data=json.loads(path.read_text())
        require(data['result']=='pass',name+' pass')
        for file,digest in data.get('source_hashes',data.get('sources',{})).items():
            require(sha(ROOT/file)==digest,name+' current source '+file)
        for file,digest in data.get('external_sources',{}).items():
            require(sha(Path(file))==digest,name+' external source '+file)
        receipts[name]=dict(path=path.relative_to(ROOT).as_posix(),sha256=sha(path),evidence=data)
    require(len(receipts['native']['evidence']['negative_controls'])==2,'two native controls')
    require(all(x['result']=='rejected' for x in receipts['native']['evidence']['negative_controls']),'controls rejected')
    require(receipts['dma']['evidence']['native_receipt_sha256']==receipts['native']['sha256'],'DMA native identity')
    for file,digest in build['source_hashes'].items():require(sha(Path(file))==digest,'compiled source '+file)
    stable=Path(metadata['stable_stage'])
    for file,digest in metadata['baseline_source_hashes'].items():require(sha(stable/file)==digest,'immutable donor '+file)
    require(sha(stable/'output_files/PCS86Post.rbf')==metadata['stable_rbf_sha256'],'stable bitstream')
    rbf=stage/'output_files/PCS86Snark.rbf'
    require(sha(rbf)==build['experimental_rbf_sha256'],'experimental bitstream')
    # This receipt describes the diagnosed first fit. Refuse to attach its
    # diagnosis or fixed resource counts to a different bitstream.
    require(build['experimental_rbf_sha256']=='3265971c87ca81ae9faa8e5f8836770b24f46084b78bbcdb3adda8f2515c93cc',
            'identified first-fit diagnosis; update analysis for another build')
    require(not build['timing_closed'] and build['worst_slack_ns']==-7.468,'identified open timing')
    reports={}
    for file in ('output_files/PCS86Snark.map.rpt','output_files/PCS86Snark.fit.rpt',
                 'output_files/PCS86Snark.fit.summary','output_files/PCS86Snark.asm.rpt',
                 'output_files/PCS86Snark.sta.rpt','output_files/PCS86Snark.sta.summary',
                 'snark-setup-paths.rpt','snark-recovery-paths.rpt'):
        reports[file]=sha(stage/file)
    authored={str(path.relative_to(ROOT)).replace('\\','/'):sha(path)
        for folder,pattern in (('rtl/mister','*.sv'),('tools','*mister*'),('tests','sb_mister*'),('synth','mister_snark.sdc'))
        for path in (ROOT/folder).glob(pattern) if path.is_file()}
    authored['config/mister-integration.json']=sha(ROOT/'config/mister-integration.json')
    result=dict(schema='snark-mister-integration-v1',date='2026-10-24',
        result='functional-tests-pass-fit-pass-timing-open',board_test=False,
        full_machine_dos_simulation=False,firmware_distributed=False,
        cleanup=dict(generated_directories=1120,logical_bytes_removed=2327783502,
                     scope='own completed simulation and Quartus scratch; reports, inputs and stable donor retained'),
        integration=dict(base=metadata['core_head'],stable_stage=metadata['stable_stage'],
            stable_rbf_sha256=metadata['stable_rbf_sha256'],baseline_source_hashes=metadata['baseline_source_hashes'],
            changed_private_copies=metadata['changed_existing'],cpu_mhz=10,cpu_8080_retained=True,
            irq=3,dma=1,service_clock_hz=28125000,sound_clock_hz=50000000,
            single_engines=build['elaboration_counts'],audio='equivalent; reference also simulated, not fitted'),
        compilation=dict(result=build,report_sha256=reports,rbf_local_path=rbf.relative_to(ROOT).as_posix(),
            rbf_bytes=rbf.stat().st_size,rbf_distribution='private host BIOS from baseline; local only; no DSP firmware',
            resources=dict(alm=32556,alm_capacity=41910,registers=37451,ram_blocks=496,
                ram_capacity=553,dsp=82,dsp_capacity=112,logical_ram_bits=3844536),
            timing=dict(closed=False,worst_setup_ns=-7.468,worst_hold_ns=0.250,worst_recovery_ns=-1.509,
                setup_path='DSP fine event filter: slot[0] -> next_state[0][3]; data delay 26.801 ns, 20 ns cycle',
                recovery_path='loader machine_hold -> host reset release synchronizers',
                unconstrained_input_ports=4,unconstrained_output_ports=50,
                remaining='pipeline audio arithmetic without changing samples; review targeted async reset constraints; repeat qualification and full fit',
                exceptions_added_to_hide_violations=False)),
        simulations=receipts,authored_source_hashes=authored,
        limitations=['No board programming or physical SD/audio test',
            'No complete x86/PIC/DOS execution in these new tests',
            'ADC input constant 80h, gameport axes disconnected, MIDI transport unconnected',
            'CMS dependency envelope limitations retained',
            'No EP4CE55/DeMiSTify fit or adapter'],
        diagnostic_history=['Initial fit stopped on unsupported SDC datapath_only option; corrected before successful fit',
            'STA helper flags corrected; actual timing violations retained and reported'])
    (ROOT/'docs/mister-integration-validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['result'])


if __name__=='__main__':main()
