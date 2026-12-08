#!/usr/bin/env python3
'''Generator tests for nanopb --ada-spec.'''

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
GEN = os.path.join(ROOT, 'generator', 'nanopb_generator.py')
PLUGIN = os.path.join(ROOT, 'generator', 'protoc-gen-nanopb')
ENV = dict(os.environ, NANOPB_PB2_TEMP_DIR=os.environ.get('NANOPB_PB2_TEMP_DIR', '/tmp/nanopb-pb2'))


def run(args, cwd=None):
    return subprocess.run(
        [sys.executable, GEN] + args,
        cwd=cwd,
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )


class AdaSpecTests(unittest.TestCase):
    def test_sample_matches_committed_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run(
                ['--ada-spec', '-q', '-D', tmp, 'sample.proto'],
                cwd=os.path.join(ROOT, 'ada', 'proto'))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for name in ('sample_pb.ads', 'sample_pb.adb', 'sample.pb.c', 'sample.pb.h'):
                fresh = open(os.path.join(tmp, name), encoding='utf-8').read()
                committed = open(os.path.join(ROOT, 'ada', 'generated', name), encoding='utf-8').read()
                self.assertEqual(fresh, committed, name)

    def test_spec_contains_binding_surface(self):
        text = open(os.path.join(ROOT, 'ada', 'generated', 'sample_pb.ads'), encoding='utf-8').read()
        body = open(os.path.join(ROOT, 'ada', 'generated', 'sample_pb.adb'), encoding='utf-8').read()
        c_text = open(os.path.join(ROOT, 'ada', 'generated', 'sample.pb.c'), encoding='utf-8').read()
        for needle in (
            'Interfaces.C.Extensions.bool',
            'Unchecked_Union',
            'which_reading : Nanopb.Pb_Size',
            'Sample_Msg',
            'External_Name => "Sample_msg"',
            'Sample_C_Size',
            "for Unit'Size use 32",
            'pragma Elaborate_Body',
            'ada-layout-class Sample stable',
            'ada-layout-class Note pointer',
            'Nanopb.Field_Callback',
            'unit_Value : Unit',
        ):
            self.assertIn(needle, text, needle)
        self.assertIn('Check_Layout', body)
        self.assertIn("'Object_Size", body)
        self.assertIn('const size_t Sample_c_size = sizeof(Sample);', c_text)
        self.assertIn('PB_FIELD_32BIT', c_text)
        self.assertNotIn('#define Sample_fields', c_text)

    def test_without_flag_has_no_layout_symbols(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run(
                ['-q', '-D', tmp, 'simple.proto'],
                cwd=os.path.join(ROOT, 'examples', 'simple'))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            c_text = open(os.path.join(tmp, 'simple.pb.c'), encoding='utf-8').read()
            self.assertNotIn('_c_size', c_text)
            self.assertFalse(os.path.exists(os.path.join(tmp, 'simple_pb.ads')))

    def test_pointer_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'ptr.proto'), 'w', encoding='utf-8') as proto:
                proto.write('syntax = "proto2";\nmessage M { repeated int32 xs = 1; }\n')
            with open(os.path.join(tmp, 'ptr.options'), 'w', encoding='utf-8') as opts:
                opts.write('M.xs type:FT_POINTER\n')
            proc = run(['--ada-spec', '-q', '-D', tmp, 'ptr.proto'], cwd=tmp)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('FT_POINTER', proc.stderr)

    def test_packed_struct_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'pk.proto'), 'w', encoding='utf-8') as proto:
                proto.write('syntax = "proto2";\nmessage M { required int32 x = 1; }\n')
            with open(os.path.join(tmp, 'pk.options'), 'w', encoding='utf-8') as opts:
                opts.write('M packed_struct:true\n')
            proc = run(['--ada-spec', '-q', '-D', tmp, 'pk.proto'], cwd=tmp)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('packed_struct', proc.stderr)

    def test_enum_alias_and_small_enum(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'en.proto'), 'w', encoding='utf-8') as proto:
                proto.write(
                    'syntax = "proto2";\n'
                    'enum E {\n'
                    '  option allow_alias = true;\n'
                    '  A = 0;\n'
                    '  B = 0;\n'
                    '  C = 2;\n'
                    '}\n'
                    'message M { required E v = 1; }\n')
            with open(os.path.join(tmp, 'en.options'), 'w', encoding='utf-8') as opts:
                opts.write('E enum_intsize:IS_16\n')
            proc = run(['--ada-spec', '-q', '-D', tmp, 'en.proto'], cwd=tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            text = open(os.path.join(tmp, 'en_pb.ads'), encoding='utf-8').read()
            self.assertIn("for E'Size use 16;", text)
            self.assertIn('=> 0', text)
            self.assertIn('=> 2', text)
            self.assertIn(': constant E :=', text)

    def test_cross_file_timestamp_name_is_shared(self):
        text = open(os.path.join(ROOT, 'ada', 'generated', 'events_pb.ads'),
                    encoding='utf-8').read()
        log = open(os.path.join(ROOT, 'ada', 'generated', 'log_pb.ads'),
                   encoding='utf-8').read()
        self.assertIn('Timestamp_Pb.google_protobuf_Timestamp', text)
        self.assertIn('has_revised', text)
        self.assertIn('hops_count', text)
        self.assertIn('which_when', text)
        self.assertIn('Events_Pb.Event', log)

    def test_keyword_type_name_matches_across_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'a.proto'), 'w', encoding='utf-8') as proto:
                proto.write('syntax = "proto2";\nmessage Type { required int32 x = 1; }\n')
            with open(os.path.join(tmp, 'b.proto'), 'w', encoding='utf-8') as proto:
                proto.write(
                    'syntax = "proto2";\nimport "a.proto";\n'
                    'message Wrap { required Type item = 1; }\n')
            proc = run(['--ada-spec', '--strip-path', '-q', '-I', tmp, '-D', tmp,
                        'a.proto', 'b.proto'], cwd=tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            owner = open(os.path.join(tmp, 'a_pb.ads'), encoding='utf-8').read()
            user = open(os.path.join(tmp, 'b_pb.ads'), encoding='utf-8').read()
            self.assertIn('type Type_Id is record', owner)
            self.assertIn('A_Pb.Type_Id', user)

    def test_exported_name_clash_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'clash.proto'), 'w', encoding='utf-8') as proto:
                proto.write(
                    'syntax = "proto2";\n'
                    'message Type { required int32 x = 1; }\n'
                    'message Type_Id { required int32 y = 1; }\n')
            proc = run(['--ada-spec', '-q', '-D', tmp, 'clash.proto'], cwd=tmp)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('already used', proc.stderr)

    def test_protoc_plugin_emits_ada(self):
        proto = os.path.join(ROOT, 'ada', 'proto', 'sample.proto')
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                ['protoc',
                 '--plugin=protoc-gen-nanopb=' + PLUGIN,
                 '--nanopb_opt=--ada-spec',
                 '--nanopb_out=' + tmp,
                 '-I' + os.path.join(ROOT, 'ada', 'proto'),
                 proto],
                env=ENV,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(os.path.exists(os.path.join(tmp, 'sample_pb.ads')))
            self.assertTrue(os.path.exists(os.path.join(tmp, 'sample_pb.adb')))
            c_text = open(os.path.join(tmp, 'sample.pb.c'), encoding='utf-8').read()
            self.assertIn('Sample_c_size', c_text)


if __name__ == '__main__':
    unittest.main()
