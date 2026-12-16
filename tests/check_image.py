"""Check a candidate build against the reviewed SRAM-only instruction sequence."""
import hashlib
from pathlib import Path
import re,sys

folder=Path(sys.argv[1])
mhz=int(sys.argv[2])
svf=(folder/'top.svf').read_bytes()
ir=re.findall(rb'^SIR\s+8\s+TDI\s+\((..)\)',svf,re.M)
assert b' '.join(ir)==b'E0 1C C6 0E 3C 46 7A FF C0 26 FF 3C'
assert svf.count(b'SIR')==len(ir) and b'TDO  (41111043)' in svf
assert re.search(rb'SIR\s+8\s+TDI\s+\(0E\);\s*SDR\s+8\s+TDI\s+\(01\);',svf)
pnr=(folder/'pnr.log').read_text()
assert f'Derived frequency constraint of {mhz}.0 MHz for net clock_gen.clkout0' in pnr
assert 'ERROR:' not in pnr
for name in ('clock_gen.clkout0','tck','clk$TRELLIS_IO_IN'):
    test=[line for line in pnr.splitlines() if 'Max frequency' in line and name in line][-1]
    assert 'PASS' in test
    print(test)
print(hashlib.sha256(svf).hexdigest())
