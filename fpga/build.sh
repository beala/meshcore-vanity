#!/bin/bash
# Build the reviewed ECP5 design locally or on a user-selected SSH host.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../build
out=$(mktemp -d ../build/route.XXXXXXXX)
echo "Routing output in $out"
files=(board.sv board.lpf link.sv core.sv field.sv points.py program.py route.sh)
if [[ $# == 0 ]]; then
    cp "${files[@]}" "$out"
    (cd "$out" && bash route.sh 105 11)
elif [[ $# == 2 && $1 == --remote ]]; then
    tar cf - "${files[@]}" | ssh -T -- "$2" 'set -e
        d=$(mktemp -d)
        trap '\''rm -rf -- "$d"'\'' EXIT
        cd "$d"
        tar xf -
        bash route.sh 105 11 >&2
        tar cf - synth.log pnr.log report.json top.svf' | tar xf - -C "$out"
else
    echo 'Usage: fpga/build.sh [--remote USER@HOST]' >&2
    exit 2
fi
python3 ../tests/check_image.py "$out" 105
digest=$(sha256sum "$out/top.svf" | cut -d' ' -f1)
grep -Fq "$digest  top.svf" on-pi.sh || { echo 'Image differs from reviewed build' >&2; exit 1; }
cp "$out/top.svf" ../build/
