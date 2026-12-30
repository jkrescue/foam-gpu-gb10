#!/bin/bash
# Optional, untimed CUDA verification on the generated v2612 templates.
set -eo pipefail
templates=$(realpath "${1:?Path to the benchmark output}")
dest=$(realpath -m "${2:?New output folder}")
mkdir "$dest"
for name in cavity cavityClipped; do
    cp -r "$templates/$name" "$dest/$name"
    (
        cd "$dest/$name"
        nsys profile --trace=cuda --sample=none --cpuctxsw=none             -o "$dest/$name-trace" foam-gpu icoFoam > "$dest/$name.log" 2>&1
        grep -q '^Time = 0.025$' "$dest/$name.log"
        nsys stats --report cuda_gpu_kern_sum --format csv             "$dest/$name-trace.nsys-rep" > "$dest/$name.csv"
        awk -F, -v c="$name" '/^[0-9]/{n+=$3} END{print c,n;exit !(n>0)}' "$dest/$name.csv"
    )
done
