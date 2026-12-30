#!/bin/bash
set -eo pipefail
cd "${1:?Pass the extracted OpenFOAM-v2612 directory}"
set +e
source etc/bashrc WM_COMPILER=Gcc FOAM_MODULE_PREFIX=false
set -e
test "$WM_OPTIONS" = linuxARM64GccDPInt32Opt
export WM_NCOMPPROCS=${JOBS:-14}
date -u
g++ --version |head -1
wmake -show-cxxflags
wmake/src/Allmake
cd src
wmakeLnInclude -u OpenFOAM
wmakeLnInclude -u OSspecific/POSIX
OpenFOAM/Alltouch -check 2>/dev/null || true
OSspecific/POSIX/Allwmake libo
Pstream/Allwmake libso
for lib in OpenFOAM fileFormats surfMesh meshTools finiteVolume; do
  date -u
  wmake -s -j "$WM_NCOMPPROCS" libso "$lib"
done
cd ..
wmake -s -j "$WM_NCOMPPROCS" applications/solvers/incompressible/icoFoam
"$FOAM_APPBIN/icoFoam" -help
date -u
