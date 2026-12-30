# Source from a child Bash only. Edit _gbprefix for your native build.
_gbprefix="$HOME/.local/opt/openfoam-gpu"
_gbsdk="$_gbprefix/toolchain/Linux_aarch64/26.11"
for _gbname in ${!WM_@} ${!FOAM_@} ${!MPI_ARCH@}; do unset "$_gbname"; done
unset LD_PRELOAD LD_LIBRARY_PATH CPATH LIBRARY_PATH CPLUS_INCLUDE_PATH C_INCLUDE_PATH CUDA_PATH CUDA_HOME
export PATH="$_gbsdk/compilers/bin:/usr/local/cuda-13.0/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export LD_LIBRARY_PATH="$_gbsdk/compilers/lib:/usr/local/cuda-13.0/lib64"
export NVHPC_CUDA_HOME=/usr/local/cuda-13.0
# GB10 has shared CPU/GPU memory. Keep host objects valid through static teardown.
export NVCOMPILER_ACC_UNIFIED_ALLOC_MODE=system
export NVHPC="$_gbprefix/toolchain"
source "$_gbprefix/OpenFOAM-v2612/etc/bashrc" WM_COMPILER=Nvidia-gpu WM_BUILD_TAG=-gb10 FOAM_MODULE_PREFIX=false WM_PROJECT_USER_DIR="$_gbprefix/user"
[[ "$WM_OPTIONS" == linuxARM64Nvidia-gpuDPInt32Opt-gb10 && "$WM_PROJECT_DIR" == "$_gbprefix/OpenFOAM-v2612" ]] || return 1
unset _gbname _gbprefix _gbsdk
