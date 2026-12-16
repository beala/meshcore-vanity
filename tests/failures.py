"""Reject invalid requests and corrupted public data without touching hardware."""
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fpga'))
from device import Board
from points import STEP,encode

class Failures(unittest.TestCase):
    def test_bad_requests(self):
        for prefix in ['', 'gg', '00', 'Ff0','a'*65,'01'+'00'*31]:
            result = subprocess.run(['./meshvanity','--prefix',prefix,'--fpga','--benchmark','32'],
                                    capture_output=True,env=dict(os.environ,MESH_HOST='invalid.invalid'))
            self.assertEqual(result.returncode,2)
    def test_frames(self):
        board = Board.__new__(Board)
        board.proc = Mock(stdin=io.BytesIO())
        for frame in ([],[0,2,0,24765]+[0]*28,[1,0,0,99]+[0]*28,[1,1,0,99]+[0]*28,[1,2,0,17]+[0]*28):
            with patch('device.secrets.randbits',return_value=1),patch.object(board,'receive',return_value=frame):
                with self.assertRaises(ValueError):
                    board.job(encode(STEP),'abc',2)
        board.buffer = b'WORD 1 0000000000000000\n'
        with self.assertRaises(ValueError):
            board.receive('DONE',0)
        board.buffer = b''
        with patch('device.select.select',return_value=([],[],[])):
            with self.assertRaises(TimeoutError):
                board.receive('DONE',0)
        with patch('device.select.select',return_value=([1],[],[])),patch('os.read',return_value=b''):
            with self.assertRaises(RuntimeError):
                board.receive('DONE',1)

    def test_bad_checkpoint(self):
        p = subprocess.run(['build/worker','abc','-'],input='1\n1 0 bad bad\n',capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn('checkpoint mismatch',p.stderr)

if __name__=='__main__':
    unittest.main()
