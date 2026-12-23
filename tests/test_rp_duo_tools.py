"""Offline checks for the optional RP Duo tools. No game data is needed."""
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DM = Path(__file__).resolve().parents[1] / 'nxnative' / 'dm'
TOOLS = DM / 'android' / 'tools'
sys.path[:0] = [str(TOOLS), str(DM / 'tools')]
import dmsv
import prewarm_pairs


def module(stage):
    words = [0x07230203, 0x10000, 0, 10, 0, 4 << 16 | 15, stage, 1, 0]
    return struct.pack('<9I', *words)


class DuoTools(unittest.TestCase):
    def test_pair_list(self):
        with tempfile.TemporaryDirectory() as root:
            bundle, pairs, output = [Path(root) / name for name in ('bundle', 'pairs', 'out')]
            dmsv.write(str(bundle), [(10, 0, module(0), b''), (11, 1, module(4), b'')], level=0)
            pairs.write_text('# synthetic input\na b\na b\nb a\na c\n')
            subprocess.run([sys.executable, '-B', str(TOOLS / 'prewarm_pairs.py'),
                            bundle, pairs, output], check=True, capture_output=True)
            self.assertEqual(output.read_bytes(), struct.pack('<4sIQQII', b'PWA1', 1, 10, 11, 0, 0))

    def test_stage_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'execution model'):
            prewarm_pairs.io_signature(module(4), 0, 1, 16)

    def test_default_profile_unchanged(self):
        profile = runpy.run_path(str(DM / 'games' / '01007EF00011E000' / 'patches.py'))
        optional = profile['shadow512_cuts']()
        self.assertEqual(list(optional), ['cd57b23fa4bbad65803d9788c01821ee'])
        for build, changes in optional.items():
            self.assertEqual(len(changes), 2)
            self.assertTrue({row[0] for row in changes}.isdisjoint(row[0] for row in profile['CUTS'][build]))
            for _, before, after, _ in changes:
                self.assertEqual(len(bytes.fromhex(before)), 4)
                self.assertEqual(len(bytes.fromhex(after)), 4)
                self.assertNotEqual(before, after)
