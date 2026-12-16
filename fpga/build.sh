#!/bin/bash
# Build the ECP5 design locally or on an SSH host or configured alias.
# Only the reviewed 105 MHz seed 11 image is copied to build/top.svf.
# Other frequencies and seeds are kept in their output directory for sweeps.
set -euo pipefail
cd "$(dirname "$0")"
usage() { echo 'Usage: fpga/build.sh [--remote ALIAS|USER@HOST] [FREQ_MHZ SEED]' >&2; exit 2; }
target=
if [[ ${1-} == --remote ]]; then
    [[ $# -ge 2 ]] || usage
    target=$2
    shift 2
fi
[[ $# == 0 || $# == 2 ]] || usage
freq=${1:-105}
seed=${2:-11}
[[ $freq =~ ^[0-9]+$ && $seed =~ ^[0-9]+$ ]] || usage
mkdir -p ../build
out=$(mktemp -d "../build/route-$freq-$seed.XXXXXXXX")
echo "Routing output in $out"
files=(board.sv board.lpf link.sv core.sv field.sv points.py program.py route.sh)
if [[ -z $target ]]; then
    cp "${files[@]}" "$out"
    (cd "$out" && bash route.sh "$freq" "$seed")
else
    tar cf - "${files[@]}" | python3 ../remote.py run "$target" "set -e
        d=\$(mktemp -d)
        trap 'rm -rf -- \"\$d\"' EXIT
        cd \"\$d\"
        tar xf -
        bash route.sh $freq $seed >&2
        tar cf - synth.log pnr.log report.json top.svf" | tar xf - -C "$out"
fi
python3 ../tests/check_image.py "$out" "$freq"
if [[ $freq == 105 && $seed == 11 ]]; then
    digest=$(sha256sum "$out/top.svf" | cut -d' ' -f1)
    grep -Fq "$digest  top.svf" on-pi.sh || { echo "Image differs from reviewed build, kept in $out" >&2; exit 1; }
    cp "$out/top.svf" ../build/
fi
