#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inventory remaining platform I/O timing coverage without changing constraints.

The published docs/mister-timing-validation.json no longer lists the files of
the host machine, so the check of the compiled sources covers fewer files.
"""

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def panels(text):
    """TimeQuest emits setup/hold panels; require both inventories to agree."""
    result = {}
    for direction in ('Input', 'Output'):
        title = re.compile(r'^; Unconstrained ' + direction + r' Ports\s*;\s*$', re.M)
        copies = []
        for match in title.finditer(text):
            rows = {}
            started = False
            for line in text[match.end():].splitlines():
                if not line.strip():
                    if started:
                        break
                    continue
                fields = [item.strip() for item in line.split(';')]
                if len(fields) != 4 or fields[1] == direction + ' Port':
                    continue
                require(fields[1] not in rows, 'Duplicate port in a timing panel')
                rows[fields[1]] = fields[2]
                started = True
            require(rows, 'Empty timing panel')
            copies.append(rows)
        require(len(copies) == 2, 'Expected two ' + direction + ' timing panels')
        require(copies[0] == copies[1], 'Timing panels disagree: ' + direction)
        result[direction.lower()] = copies[0]
    return result


def groups():
    return {
        'hdmi_video': {
            'input': [],
            'output': ['HDMI_TX_CLK', 'HDMI_TX_DE', 'HDMI_TX_HS', 'HDMI_TX_VS']
                      + [f'HDMI_TX_D[{bit}]' for bit in range(24)],
            'status': 'external_clock_and_output_delays_pending',
        },
        'hdmi_audio': {
            'input': [], 'output': ['HDMI_MCLK', 'HDMI_SCLK', 'HDMI_LRCLK', 'HDMI_I2S'],
            'status': 'external_audio_clock_and_output_delays_pending',
        },
        'hps_hdmi_control': {
            'input': ['HDMI_I2C_SDA', 'HDMI_TX_INT'],
            'output': ['HDMI_I2C_SCL', 'HDMI_I2C_SDA'],
            'status': 'hps_interface_boundary_review_pending',
        },
        'io_expander': {
            'input': ['IO_SDA'], 'output': ['IO_SCL', 'IO_SDA'],
            'status': 'i2c_external_delay_and_sampling_review_pending',
        },
        'board_leds': {
            'input': [], 'output': ['LED[0]', 'LED[2]', 'LED[6]'],
            'status': 'human_visible_indicators_exception_candidate',
        },
        'card_detect_spdif': {
            'input': ['SDCD_SPDIF'], 'output': ['SDCD_SPDIF'],
            'status': 'mode_dependent_input_or_audio_output_pending',
        },
        'secondary_sd_video': {
            'input': [],
            'output': ['SDIO_CLK', 'SDIO_CMD'] + [f'SDIO_DAT[{bit}]' for bit in range(4)],
            'status': 'secondary_spi_disabled_video_mux_still_present',
        },
        'secondary_sd_select': {
            'input': [], 'output': ['SD_SPI_CS'],
            'status': 'secondary_spi_disabled_shared_control_mux_review_pending',
        },
        'user_audio': {
            'input': [], 'output': ['USER_IO[2]', 'USER_IO[4]', 'USER_IO[5]'],
            'status': 'user_bus_released_optional_i2s_output_pending',
        },
    }


def classify(inventory, rules, pins):
    rows = []
    for direction in ('input', 'output'):
        owners = {}
        for group, rule in rules.items():
            for port in rule[direction]:
                require(port not in owners, 'Duplicate classification: ' + port)
                owners[port] = group
        require(set(owners) == set(inventory[direction]),
                'Unclassified or stale ' + direction + ' ports: '
                + str(sorted(set(owners) ^ set(inventory[direction]))))
        for port, comment in sorted(inventory[direction].items()):
            require(port in pins, 'Missing location assignment: ' + port)
            rows.append({'port': port, 'direction': direction, 'pin': pins[port],
                         'group': owners[port], 'timequest_comment': comment})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, default=ROOT / 'docs/mister-timing-validation.json')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--negative-controls', action='store_true')
    args = parser.parse_args()
    stage = args.stage.resolve()
    receipt = json.loads(args.evidence.read_text(encoding='utf-8'))
    stage_receipt = json.loads((stage / 'snark-stage.json').read_text(encoding='utf-8'))
    require(sha(stage / 'snark-stage.json') == receipt['stage_manifest_sha256'],
            'Stage receipt changed')
    # Reject stale source files even when the old report still looks satisfactory.
    source_hashes = receipt['compilation']['source_hashes']
    for name, expected in source_hashes.items():
        require(sha(Path(name)) == expected, 'Compiled source changed: ' + name)
    report_name = 'output_files/PCS86Snark.sta.rpt'
    report = stage / report_name
    require(sha(report) == receipt['report_sha256'][report_name], 'Timing report changed')
    rbf = stage / 'output_files/PCS86Snark.rbf'
    require(sha(rbf) == receipt['compilation']['experimental_rbf_sha256'], 'Bitstream changed')
    baseline = Path(stage_receipt['stable_stage'])
    for name, expected in stage_receipt['baseline_source_hashes'].items():
        require(sha(baseline / name) == expected, 'Baseline source changed: ' + name)
    baseline_rbf = baseline / 'output_files/PCS86Post.rbf'
    require(sha(baseline_rbf) == stage_receipt['stable_rbf_sha256'], 'Baseline RBF changed')
    baseline_report = baseline / 'output_files/PCS86Post.sta.rpt'
    current = panels(report.read_text(encoding='utf-8'))
    original = panels(baseline_report.read_text(encoding='utf-8'))
    require(current == original, 'I/O coverage differs from the baseline')
    qsf = stage / 'PCS86Snark.qsf'
    pins = dict((port, pin) for pin, port in re.findall(
        r'^set_location_assignment\s+(PIN_\w+)\s+-to\s+(\S+)\s*$',
        qsf.read_text(encoding='utf-8'), re.M))
    baseline_pins = dict((port, pin) for pin, port in re.findall(
        r'^set_location_assignment\s+(PIN_\w+)\s+-to\s+(\S+)\s*$',
        (baseline / 'PCS86Post.qsf').read_text(encoding='utf-8'), re.M))
    rules = groups()
    rows = classify(current, rules, pins)
    for row in rows:
        require(baseline_pins.get(row['port']) == row['pin'],
                'Pin assignment differs from baseline: ' + row['port'])
    for direction in ('input', 'output'):
        require(len(current[direction]) == receipt['platform_unconstrained'][direction + '_ports'],
                'Port count differs from the fitted receipt')
    top = (stage / 'pcs86_post.sv').read_text(encoding='utf-8')
    require(re.search(r"assign\s+\{SD_SCK,SD_MOSI,SD_CS\}\s*=\s*'z\s*;", top),
            'Secondary SPI is no longer disabled; review the classification')
    require(re.search(r"assign\s+USER_OUT\s*=\s*'1\s*;", top),
            'User port is no longer released; review the classification')
    controls = []
    if args.negative_controls:
        corrupt = deepcopy(current)
        corrupt['input']['UNKNOWN_PORT'] = 'No input delay'
        cases = [('unknown_port', lambda: classify(corrupt, rules, pins)),
                 ('missing_pin', lambda: classify(current, rules, {})),
                 ('missing_timing_panels', lambda: panels(''))]
        for label, action in cases:
            try:
                action()
            except ValueError:
                controls.append({'case': label, 'result': 'rejected'})
            else:
                raise ValueError('Negative control accepted: ' + label)
    result = {
        'schema': 'snark-mister-io-audit-v1', 'date': receipt['date'],
        'result': 'inventory_verified_external_timing_pending',
        'basis': 'observed_local_reports_and_hash_identified_sources',
        'timing_evidence_sha256': sha(args.evidence),
        'stage_receipt_sha256': sha(stage / 'snark-stage.json'),
        'audit_tool_sha256': sha(Path(__file__)),
        'report_sha256': sha(report), 'baseline_report_sha256': sha(baseline_report),
        'qsf_sha256': sha(qsf), 'rbf_sha256': sha(rbf),
        'baseline_source_files_verified': len(stage_receipt['baseline_source_hashes']),
        'compiled_source_files_verified': len(source_hashes),
        'identical_to_baseline': True, 'pin_assignments_identical_to_baseline': True,
        'counts': {key: len(value) for key, value in current.items()},
        'groups': rules, 'ports': rows,
        'group_endpoint_counts': dict(sorted(Counter(row['group'] for row in rows).items())),
        'negative_controls': controls,
        'constraints_modified': False, 'new_fitting_run': False, 'board_test': False,
        'scope': 'classification is not a waiver, complete CDC audit, external timing closure or board qualification',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('result', 'counts', 'identical_to_baseline',
                                                'compiled_source_files_verified', 'negative_controls')}))


if __name__ == '__main__':
    main()
