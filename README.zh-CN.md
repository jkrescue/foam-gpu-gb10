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

## DGX Spark 上的 CPU 与单 GPU 性能对比

**100 万格方腔中，GPU 版用时 42.70 秒，单核 CPU 用时 85.08 秒，四核 CPU 用时 25.15 秒。** 分区已准备好时，三档网格都是四核 CPU 最快。

**单 GPU（1 GPU，俗称单卡）** 指使用 GB10 的一个集成 GPU 设备。求解器的主机进程绑定在 1 个 Cortex-X925 CPU 核上。CPU 对照组分别用 1 核串行和 4 核并行，每个并行核运行 1 个 MPI 进程。全机共有 20 个 CPU 核，尚未测试整机最佳 CPU 配置和多 GPU 扩展效率。

### 同一方腔，四步短任务

| 网格单元 | 1 核 CPU | 4 核 CPU | 1 GPU + 1 个主机 CPU 核 | 相对 1 核加速比 | 相对 4 核加速比 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 102,400 | 1.312 秒 | 0.985 秒 | 2.424 秒 | 0.541× | 0.406× |
| 495,616 | 13.646 秒 | 8.236 秒 | 9.496 秒 | 1.437× | 0.867× |
| 1,000,000 | 85.079 秒 | 25.149 秒 | 42.700 秒 | 1.992× | 0.589× |

加速比为对应 CPU 时间中位数除以 GPU 时间中位数，大于 1 表示 GPU 版更快。每组预热一次，再轮换顺序测三轮。计时从启动到退出，包含 MPI 启动和文件写出，不含建网和分区，分区耗时另列。5,017,600 格的单核预热未通过压力残差检查，不报告加速比。

[比较原则、波动范围、首次分区成本与失败记录](benchmark/SCALING.zh-CN.md) · [36 次运行数据](benchmark/scale.csv) · [残差明细](benchmark/scale_residuals.csv) · [复算脚本](benchmark/scale_summary.py)

### 小算例，100 步独立测试

本组的步长、压力算法、容差和输出格式与四步测试不同。请在各自表格内比较。

**这两个小算例都用 CPU 更快。** 两边各使用同一个 Cortex-X925 高性能核，GPU 版还调用了 GB10 集成 GPU。两边都直接运行 v2612 原生版 `icoFoam`，使用同一份网格、初值和求解精度，各算 100 步。先预热一次，随后交替运行六轮。下表取程序从启动到退出的耗时中位数。

| 算例 | 网格单元 | 1 核 CPU | 1 GPU + 1 个主机 CPU 核 | GPU 加速比 |
| --- | ---: | ---: | ---: | ---: |
| 方腔 | 4,096 | 1.051 s | 3.821 s | 0.275× |
| 带缺口方腔 | 12,096 | 6.027 s | 10.167 s | 0.593× |

加速比等于 CPU 耗时除以 GPU 耗时，小于 1 表示 GPU 版更慢。允许两边在全部十个高性能核上调度后，结论相同。本组仅测试单进程。

首次试跑时，带缺口方腔的压力差异超标。两边采用相同的更严格求解设置，两个算例都从头重跑。正式结果中，最终速度场和压力场的相对差异均低于 10⁻⁵。[完整方法与误差](benchmark/README.md) · [逐轮数据](benchmark/results.csv) · [放宽绑核后的数据](benchmark/affinity.csv)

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
- 在同一套原生编译程序上，用 Nsight Systems 观察到了 GPU 计算。部分步骤仍由 CPU 处理。自检只核对设备可见、网格检查和算例运行结果。上方速度对比单独计时。工程精度仍需验证。
- 四核 MPI 的计时来自原生 CPU 构建。其他求解器、旧版算例、多 GPU、大型工程网格和自定义模型需要单独验证。镜像不含编译器，依赖运行时编译的边界条件和 `#codeStream` 不能直接使用。

## 常见问题

- 看不到 GPU 时，先在主机运行 `nvidia-smi`，再运行 `docker run --rm --gpus all --entrypoint nvidia-smi "$image"`。请检查驱动对 CUDA 13.0 的支持和容器工具配置。
- 自检通过但算例报错时，检查目录权限、求解器选择和 v2612 参数格式。反馈时请附镜像版本、驱动版本、命令和去掉敏感信息的报错片段。
- 需要从源码编译时，请查阅[构建说明](BUILD.md)。镜像内的 `/opt/foam/src` 包含上游源码压缩包、构建脚本和补丁。OpenFOAM 软件和项目脚本采用 GPL-3.0-or-later，其他组件遵循各自许可。本项目由社区独立维护，未经 OpenCFD 或 NVIDIA 官方背书。商标及许可详情见[声明](NOTICE.md)。
