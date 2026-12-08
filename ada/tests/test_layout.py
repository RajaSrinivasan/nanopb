#!/usr/bin/env python3
'''Compare host and arm-eabi C layouts, and Ada representation dumps.

Host Ada-vs-C is also enforced by Sample_Pb elaboration inside host_roundtrip.
This script records both ABIs and checks:

* stable messages (no function pointers) have the same sizeof/offsetof
* pointer-class messages differ only by pointer width
* arm-eabi GNAT -gnatR3 offsets match arm-eabi gcc offsetof
'''

import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
GENERATED = os.path.join(ROOT, 'ada', 'generated')
ADS_FILES = [
    os.path.join(GENERATED, name)
    for name in ('timestamp_pb.ads', 'events_pb.ads', 'log_pb.ads', 'sample_pb.ads')
]


def symbols():
    '''Parse `const size_t Name = sizeof/offsetof(...)` and layout classes.'''
    parts = []
    for dirpath, _dirs, files in os.walk(GENERATED):
        for name in sorted(files):
            if name.endswith('.pb.c'):
                parts.append(open(os.path.join(dirpath, name), encoding='utf-8').read())
    text = '\n'.join(parts)
    classes = dict(re.findall(r'ada-layout-class (\S+) (stable|pointer)', text))
    items = re.findall(
        r'const size_t (\w+) = (sizeof|offsetof)\(([^;]+)\);', text)
    return classes, items


def write_probe(path, items):
    lines = [
        '#include <stddef.h>',
        '#include <stdint.h>',
        '#include "sample.pb.h"',
        '#include "events.pb.h"',
        '#include "log.pb.h"',
        'const unsigned probe[] = {',
    ]
    for name, kind, expr in items:
        expr = expr.strip()
        if kind == 'sizeof':
            lines.append('  (unsigned)sizeof(%s), /* %s */' % (expr, name))
        else:
            lines.append('  (unsigned)offsetof(%s), /* %s */' % (expr, name))
    lines.append('};')
    lines.append('const unsigned probe_ptr = (unsigned)sizeof(void *);')
    lines.append('const unsigned probe_n = sizeof(probe) / sizeof(probe[0]);')
    open(path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')


def host_values(items):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'probe.c')
        write_probe(src, items)
        bin_path = os.path.join(tmp, 'probe')
        runner = os.path.join(tmp, 'run.c')
        open(runner, 'w', encoding='utf-8').write(
            '#include <stdio.h>\n'
            'extern const unsigned probe[];\n'
            'extern const unsigned probe_n;\n'
            'extern const unsigned probe_ptr;\n'
            'int main(void) {\n'
            '  unsigned i;\n'
            '  printf("PTR %u\\n", probe_ptr);\n'
            '  for (i = 0; i < probe_n; i++) printf("%u\\n", probe[i]);\n'
            '  return 0;\n'
            '}\n')
        subprocess.check_call([
            'gcc', '-std=c11', '-I' + ROOT, '-I' + GENERATED,
            src, runner, '-o', bin_path,
        ])
        out = subprocess.check_output([bin_path], universal_newlines=True)
    rows = out.strip().splitlines()
    ptr = int(rows[0].split()[1])
    vals = [int(x) for x in rows[1:]]
    return ptr, vals


def arm_values(gcc, items):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'probe.c')
        write_probe(src, items)
        asm = os.path.join(tmp, 'probe.s')
        subprocess.check_call([
            gcc, '-std=c11', '-fno-short-enums', '-mcpu=cortex-m4', '-mthumb',
            '-mfloat-abi=hard', '-mfpu=fpv4-sp-d16',
            '-I' + ROOT, '-I' + GENERATED, '-S', '-O0', src, '-o', asm,
        ])
        text = open(asm, encoding='utf-8', errors='replace').read()
    # The const array is a sequence of .word directives. sizeof(void*) is
    # another .word after the array. Keep the first len(items)+1 words that
    # are pure integers, skipping the .word of a label if any.
    words = [int(m, 0) for m in re.findall(r'\.word\s+(-?\d+|0x[0-9a-fA-F]+)', text)]
    # gcc also emits .word for other constants. The probe array is first.
    if len(words) < len(items) + 1:
        sys.stderr.write(text)
        raise SystemExit('arm assembly did not contain enough .word values')
    vals = words[:len(items)]
    ptr = words[len(items)]
    return ptr, vals


def gnat_r(gcc, extra_args):
    chunks = []
    includes = [
        '-I' + os.path.join(ROOT, 'ada', 'src'),
        '-I' + GENERATED,
    ]
    with tempfile.TemporaryDirectory() as tmp:
        for ads in ADS_FILES:
            cmd = [gcc, '-c', '-gnatc', '-gnat2022', '-gnatR3'] + includes + [
                '-o', os.path.join(tmp, os.path.splitext(os.path.basename(ads))[0] + '.o'), ads]
            cmd[1:1] = extra_args
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   universal_newlines=True)
            chunks.append(proc.stdout)
            if proc.returncode != 0:
                sys.stderr.write(proc.stdout)
                raise SystemExit('gnatR failed: %s' % ' '.join(cmd))
    return '\n'.join(chunks)


def parse_gnatr(text):
    '''Map type name -> {field: byte offset} plus object size in bytes.

    GNAT prints identifiers with a capitalised spelling that does not match
    the source, so callers compare names case-insensitively. 'Size is used
    when 'Object_Size is not printed (it is the same value when there is no
    trailing padding).
    '''
    types = {}
    current = None

    def slot(name):
        return types.setdefault(name, {'size': None, 'fields': {}})

    for line in text.splitlines():
        m = re.search(r"for (\w+)'Alignment use (\d+);", line)
        if m:
            slot(m.group(1))['align'] = int(m.group(2))
            continue
        m = re.search(r"for (\w+)'Object_Size use (\d+);", line)
        if m:
            slot(m.group(1))['size'] = int(m.group(2)) // 8
            current = m.group(1)
            continue
        m = re.search(r"for (\w+)'Size use (\d+);", line)
        if m and 'Component_Size' not in line and 'Value_Size' not in line:
            info = slot(m.group(1))
            if info['size'] is None:
                info['size'] = int(m.group(2)) // 8
            continue
        m = re.search(r"for (\w+) use record", line)
        if m:
            current = m.group(1)
            slot(current)
            continue
        if current and line.strip() == 'end record;':
            current = None
            continue
        if current:
            fm = re.search(r'^\s*(\w+)\s+at\s+(\d+)\s+range', line)
            if fm:
                types[current]['fields'][fm.group(1).lower()] = int(fm.group(2))
    return types


def find_type(parsed, name):
    for key, info in parsed.items():
        if key.lower() == name.lower():
            return info
    return None


def main():
    arm_gcc = os.environ.get('ARM_GCC', '')
    if not arm_gcc:
        print('ARM_GCC is not set; host round-trip covers Ada-vs-C on the host')
        return 0
    classes, items = symbols()
    host_ptr, host_vals = host_values(items)
    arm_ptr, arm_vals = arm_values(arm_gcc, items)
    print('host pointer %d  arm pointer %d' % (host_ptr, arm_ptr))
    mismatches = []
    report = ['name host arm class']
    for (name, _kind, expr), hv, av in zip(items, host_vals, arm_vals):
        # Class is recorded on the C type, which is the sizeof/offsetof type.
        ctype = expr.split(',')[0].strip()
        klass = classes.get(ctype, 'stable')
        report.append('%s %d %d %s' % (name, hv, av, klass))
        if klass == 'stable' and hv != av:
            mismatches.append('%s host=%d arm=%d' % (name, hv, av))
        if klass == 'pointer' and name.endswith('_c_size'):
            if hv != host_ptr * 2 or av != arm_ptr * 2:
                mismatches.append('%s expected 2*pointer host=%d arm=%d' % (name, hv, av))
    print('\n'.join(report))
    toolchain = os.path.dirname(os.path.dirname(os.path.abspath(arm_gcc)))
    rts = os.path.join(toolchain, 'arm-eabi', 'lib', 'gnat', 'light-stm32f4')
    rep = gnat_r(arm_gcc, ['--RTS=' + rts, '-mcpu=cortex-m4', '-mthumb',
                           '-mfloat-abi=hard', '-mfpu=fpv4-sp-d16'])
    parsed = parse_gnatr(rep)
    # Sample.mac at the C offsetof, using the Ada component name.
    ada_checks = {
        'Sample': {
            'mac': 'Sample_c_off_mac',
            'id': 'Sample_c_off_id',
            'which_reading': 'Sample_c_off_which_reading',
            'reading': 'Sample_c_off_reading',
            'gain': 'Sample_c_off_gain',
            'unit_Value': 'Sample_c_off_unit',
        },
        'Sample_payload_t': {'bytes': 'Sample_payload_t_c_off_bytes'},
        'Note': {'text': 'Note_c_off_text'},
        'google_protobuf_Timestamp': {
            'seconds': 'google_protobuf_Timestamp_c_off_seconds',
            'nanos': 'google_protobuf_Timestamp_c_off_nanos',
        },
    }
    by_name = {name: av for (name, _k, _e), av in zip(items, arm_vals)}
    for ada_type, fields in ada_checks.items():
        info = find_type(parsed, ada_type)
        if not info:
            mismatches.append('gnatR missing ' + ada_type)
            continue
        for field, sym in fields.items():
            if info['fields'].get(field.lower()) != by_name[sym]:
                mismatches.append(
                    'ARM Ada %s.%s at %s, C %s=%s' % (
                        ada_type, field, info['fields'].get(field.lower()),
                        sym, by_name[sym]))
        size_sym = ada_type + '_c_size' if ada_type != 'Sample_payload_t' else 'Sample_payload_t_c_size'
        if ada_type == 'Sample':
            size_sym = 'Sample_c_size'
        elif ada_type == 'Note':
            size_sym = 'Note_c_size'
        if info['size'] != by_name[size_sym]:
            mismatches.append('ARM Ada %s size %s C %s' % (ada_type, info['size'], by_name[size_sym]))
    ts = find_type(parsed, 'google_protobuf_Timestamp')
    if (ts is None or ts.get('align') != 8 or ts.get('size') != 16
            or ts['fields'].get('seconds') != 0 or ts['fields'].get('nanos') != 8
            or by_name.get('google_protobuf_Timestamp_c_off_seconds') != 0
            or by_name.get('google_protobuf_Timestamp_c_off_nanos') != 8
            or by_name.get('google_protobuf_Timestamp_c_size') != 16):
        mismatches.append('Timestamp int64 alignment/size %s c_size=%s nanos=%s' % (
            ts, by_name.get('google_protobuf_Timestamp_c_size'),
            by_name.get('google_protobuf_Timestamp_c_off_nanos')))
    out_path = os.environ.get('LAYOUT_REPORT', '')
    if out_path:
        open(out_path, 'w', encoding='utf-8').write('\n'.join(report) + '\n')
    if mismatches:
        print('MISMATCHES:')
        print('\n'.join(mismatches))
        return 1
    print('ARM layout matches Ada representation and host stable offsets')
    return 0


if __name__ == '__main__':
    sys.exit(main())
