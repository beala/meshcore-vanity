"""Exercise CLI estimates without connecting to remote hardware."""
import runpy
import sys
from pathlib import Path
import unittest
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
cli = runpy.run_path('./meshvanity')
eta, duration = cli['eta'], cli['duration']

class Estimates(unittest.TestCase):
    def test_search(self):
        p = 16**-8
        for backend, threads, mean in [('fpga', 0, '48m 3s'), ('avx', 8, '11.6s'), ('remote', 32, '2.3s')]:
            args = SimpleNamespace(fpga=backend=='fpga', remote=backend=='remote', threads=threads)
            self.assertIn('Mean match ETA '+mean, eta(p,cli['initial_rate'](args)))
        self.assertIn('90% within 26.7s', eta(p,371_000_000))
        self.assertIn('years', eta(16**-64,1_490_000))

    def test_bounded(self):
        self.assertEqual(eta(0.5,1,2),'Mean ETA 1.5s to match or limit  limit in 2.0s')
        self.assertIn('10.0s',eta(16**-64,10,100))
        self.assertEqual(eta(0.5,10,100,True),'Benchmark ETA 10.0s')
        self.assertEqual(eta(0.5,10,0),'ETA 0s')

    def test_units(self):
        self.assertEqual([duration(n) for n in (0.1,61,3600,87000)],['<1s','1m 1s','1h 0m','1d 0h'])

if __name__=='__main__':
    unittest.main()
