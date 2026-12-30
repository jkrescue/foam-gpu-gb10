#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Rebuild on a clean ARM64 GB10 host. No privileged install or driver change.
set -eo pipefail
umask 022
ulimit -c 0
repo=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$repo"
[[ $(uname -m) == aarch64 && -x /usr/local/cuda-13.0/bin/nvcc ]] || { echo 'Requires ARM64 and CUDA 13.0' >&2; exit 2; }
[[ -x /usr/libexec/gcc/aarch64-linux-gnu/13/cc1 && -x /usr/bin/gfortran ]] || exit 2
[[ ! -e payload ]] || { echo 'Use a fresh checkout without payload/' >&2; exit 2; }
[[ -n ${1:-} && -n ${2:-} ]] || { echo 'Pass the upstream source archive and the NVIDIA HPC SDK 26.11 ARM64 deb, in that order.' >&2; exit 2; }
archive=$(realpath "$1")
package=$(realpath "$2")
for pair in "1:$archive" "2:$package"; do
    expected=$(awk -v line="${pair%%:*}" 'NR==line{print $1}' scripts/sources.sha256)
    [[ $(sha256sum "${pair#*:}" | cut -d ' ' -f1) == "$expected" ]] || { echo 'Wrong archive' >&2; exit 2; }
done
jobs=${JOBS:-12}
[[ "$jobs" =~ ^[1-9][0-9]*$ ]] || exit 2
work=$(mktemp -d "${TMPDIR:-/tmp}/foam-gpu-gb10-build.XXXXXXXX")
echo "Private build workspace (remove after verifying): $work"
prefix="$work/gb10-runtime"
export TMPDIR="$work/compilation-temp"
export HOME="$work/home"
mkdir -p "$prefix/toolchain/Linux_aarch64/26.11" "$TMPDIR" "$HOME"
tar --no-same-owner -xzf "$archive" -C "$prefix"
dpkg-deb -x "$package" "$work/sdk"
sdk="$prefix/toolchain/Linux_aarch64/26.11"
for d in REDIST compilers cuda; do mv "$work/sdk/opt/nvidia/hpc_sdk/Linux_aarch64/26.11/$d" "$sdk/"; done
for d in bin include lib64 nvvm; do ln -s "13.4/$d" "$sdk/cuda/$d"; done
(cd "$sdk/compilers/bin"; ./makelocalrc -x "$PWD")
export NVHPC="$prefix/toolchain" NVHPC_CUDA_HOME=/usr/local/cuda-13.0
export PATH="$sdk/compilers/bin:$NVHPC_CUDA_HOME/bin:/usr/local/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$sdk/compilers/lib:$NVHPC_CUDA_HOME/lib64"
export COMPILER_PATH="$repo/scripts/link-tools"
cd "$prefix/OpenFOAM-v2612"
patch --batch --forward wmake/rules/linuxARM64Nvidia-gpu/c++ < "$repo/scripts/gb10.patch"
set +e
source etc/bashrc WM_COMPILER=Nvidia-gpu WM_BUILD_TAG=-gb10 FOAM_MODULE_PREFIX=false
set -e
test "$WM_OPTIONS" = linuxARM64Nvidia-gpuDPInt32Opt-gb10
wmake -show-cxxflags | grep -q -- '-gpu=cc121,'
# Compile the host-only dependency scanner with the system compiler.
tools="$WM_PROJECT_DIR/platforms/tools/linuxARM64Nvidia-gpu"
make -C wmake/src WM_COMPILER=Gcc WMAKE_BIN="$tools" "$tools/wmkdepend"
./Allwmake -j "$jobs" -s
export SCOTCH_INC_DIR=/usr/include/scotch PTSCOTCH_INC_DIR=/usr/include/scotch
export SCOTCH_LIB_DIR=/usr/lib/aarch64-linux-gnu PTSCOTCH_LIB_DIR=/usr/lib/aarch64-linux-gnu
export FOAM_MPI_LIBBIN="$FOAM_LIBBIN/$FOAM_MPI"
wmake -s libso src/parallel/decompose/scotchDecomp
wmake -s -no-openmp libso src/parallel/decompose/ptscotchDecomp
export FFTW_ARCH_PATH=/usr FFTW_INC_DIR=/usr/include FFTW_LIB_DIR=/usr/lib/aarch64-linux-gnu
export BOOST_ARCH_PATH=/usr BOOST_INC_DIR=/usr/include
wmake -j "$jobs" -s libso src/randomProcesses
wmake -j "$jobs" -s applications/solvers/DNS/dnsFoam
wmake -j "$jobs" -s applications/utilities/preProcessing/boxTurb
wmake -j "$jobs" -s applications/utilities/postProcessing/noise
wmake -j "$jobs" -s libso src/renumber/SloanRenumber
cd "$repo"
python3 -B scripts/stage.py "$prefix" "$archive" "$TMPDIR"
