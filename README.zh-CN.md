# 在 DGX Spark 上运行 GPU 版 OpenFOAM®

适用于搭载 NVIDIA GB10 的 Linux ARM64 主机。这个社区版本基于 OpenCFD v2612，使用双精度和 32 位网格编号。镜像已经包含 271 个编译好的程序和工具，普通算例无需重新编译。

[English](README.md) · [Docker Hub 下载页](https://hub.docker.com/r/jkres/foam-gpu-gb10) · [版本记录](https://github.com/jkrescue/foam-gpu-gb10/releases) · [反馈问题](https://github.com/jkrescue/foam-gpu-gb10/issues)

## 先验证安装

需要 Docker、可用的 NVIDIA 驱动和已配置好的 NVIDIA Container Toolkit。测试环境为 Ubuntu 24.04 ARM64、驱动 580.126.09、CUDA 13.0、计算能力 12.1。请先阅读[组件许可说明](NOTICE.md)。向他人分享时请发送原始链接，勿转存或重新分发含 NVIDIA 运行库的镜像。

在 GB10 主机的任意目录运行下面这条命令。

```sh
docker run --rm --gpus all jkres/foam-gpu-gb10:v2612-r1 --check
```

首次运行会下载镜像。看到 `PASS: simpleFoam and icoFoam` 即表示两个自带算例都已跑通。测试在容器内的临时目录中进行，退出后自动清理。镜像下载完成后可以离线运行。

## 用自己的算例

先把可信的算例复制到独立目录，避免覆盖已有结果或影响正在运行的任务。进入副本目录，确认包含 `0/`、`constant/`、`system/` 等需要的文件，且当前用户可以写入。以下命令适用于 Linux 终端，函数只在当前终端生效。

```sh
image=jkres/foam-gpu-gb10:v2612-r1
foamgb() {
    docker run --rm --gpus all --user "$(id -u):$(id -g)" \
        -v "$PWD:/work" "$image" "$@"
}
```

如果已有网格，且算例使用 `simpleFoam`，执行下面两步。第一步检查网格，通过后再求解。

```sh
foamgb checkMesh
foamgb simpleFoam
```

如果需要从 `system/blockMeshDict` 生成网格，先运行 `foamgb blockMesh`。其他算例请换成对应求解器。结果写回当前目录，文件归启动容器的用户所有。可用 `foamgb --list` 查看程序，或用 `foamgb simpleFoam -help` 查看参数。

## 没有算例时，生成一份可检查的结果

在同一个终端执行以下命令。它从镜像复制方腔流示例到一个新目录，生成 4,096 个网格单元并运行四步。完成后可以在打印出的目录中查看速度 U 和压力 p。

```sh
(
    set -e
    case_dir=$(mktemp -d "$PWD/cavity.XXXXXXXX")
    cid=$(docker create "$image")
    trap 'docker rm "$cid" >/dev/null' EXIT
    docker cp "$cid:/opt/foam/OpenFOAM-v2612/tutorials/incompressible/icoFoam/cavity/cavity/." "$case_dir/"
    cd "$case_dir"
    sed -i 's/(20 20 1)/(64 64 1)/' system/blockMeshDict
    sed -i -E 's/^endTime .*/endTime 0.004;/;s/^deltaT .*/deltaT 0.001;/;s/^writeInterval .*/writeInterval 4;/' system/controlDict
    foamgb blockMesh
    foamgb checkMesh
    foamgb icoFoam
    ls -l "$case_dir/0.004/U" "$case_dir/0.004/p"
)
```

## 验证范围

- 自检中的后台阶流 pitzDaily 有 12,225 个网格单元。关闭流线后处理并将压力平滑器设为 `twoStageGaussSeidel` 后，本机 `simpleFoam` 在第 278 步报告收敛。早期出现过湍流量限幅提示。其他机器的步数可能不同。
- 方腔流由 `icoFoam` 算到 0.004 秒，并检查结果文件。具体配置见[测试脚本](docker/validate)。
- 在同一套原生编译程序上，用 Nsight Systems 观察到了 GPU 计算。部分步骤仍由 CPU 处理。自检只核对设备可见、网格检查和算例运行结果。尚未测量相对 CPU 的加速比，也未验证工程精度。
- 目前只验证了单 GPU 上的这两个示例。其他求解器、旧版算例、多进程、大网格和自定义模型需要单独验证。镜像不含编译器，依赖运行时编译的边界条件和 `#codeStream` 不能直接使用。

## 常见问题

- 看不到 GPU 时，先在主机运行 `nvidia-smi`，再运行 `docker run --rm --gpus all --entrypoint nvidia-smi "$image"`。请检查驱动对 CUDA 13.0 的支持和容器工具配置。
- 自检通过但算例报错时，检查目录权限、求解器选择和 v2612 参数格式。反馈时请附镜像版本、驱动版本、命令和去掉敏感信息的报错片段。
- 需要从源码编译时，请查阅[构建说明](BUILD.md)。镜像内的 `/opt/foam/src` 包含上游源码压缩包、构建脚本和补丁。OpenFOAM 软件和项目脚本采用 GPL-3.0-or-later，其他组件遵循各自许可。本项目由社区独立维护，未经 OpenCFD 或 NVIDIA 官方背书。商标及许可详情见[声明](NOTICE.md)。
