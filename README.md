# FrameBench

**C99 + Python · 推理延迟对比与逐帧输出核对**

两次运行的平均速度相差很大，问题出在每张图上，还是集中在一次初始化？
FrameBench 对齐两份 CSV，按轮次剔除预热样本，检查输出标识，再给出总体和分轮耗时、最慢帧位置及分位数。

## 一分钟复现

使用 Python 3.9 或更新版本，在仓库根目录运行。参考实现只依赖标准库，无需模型、GPU 或额外安装包。

```bash
python framebench.py examples/base.csv examples/early.csv --warmup 30
python -m unittest discover -s tests -v
```

默认以 JSON 输出。示例完整结果见 [result.json](examples/result.json)。退出码 0 表示纳入统计的输出标识一致，1 表示有差异，2 表示输入或加载出错。

## 案例 · 首次加载导致的延迟尖峰

数据来自一次低光行人检测部署实验。固定 TensorRT 引擎、RTX 4060 Laptop、FP16 和 batch 1，每轮按相同顺序处理 230 帧。两版分别运行三轮。每轮前 30 帧剔除后，各剩 600 个观测值。计时包含预处理、推理、NMS 与检测框回传，排除解码和显示。

| 指标 | 首次使用时加载 | 启动时加载 |
|---|---:|---:|
| P50（ms） | 5.93 | 5.85 |
| P95（ms） | 7.21 | 7.25 |
| P99（ms） | 8.01 | 8.33 |
| 最大值（ms） | 2057.59 | 59.47 |
| 第一轮 FPS | 61.69 | 160.20 |
| 第二轮 FPS | 168.98 | 163.58 |
| 第三轮 FPS | 168.25 | 177.03 |

原实验通过分段计时定位到首次加载 torchvision 的开销。提前加载使启动多花约 1.88 秒。两组最大值出现在第 1 轮索引 187，输出标识在全部 600 个有效帧上一致。第二轮的吞吐量反而略低，三轮不足以证明稳态持续提速。仅凭总耗时 CSV 不能单独确定卡顿根因。

## C 核心

[stats.c](src/stats.c) 先验证数值并补偿求和，再用原地堆排序和线性插值计算分位数。时间复杂度 O(n log n)，排序过程额外空间 O(1)。调用方提供可写输入和独立的五元素输出缓冲区。Python 层另需 O(n) 空间进行帧对齐、分组与复制。

安装 CMake 3.16+ 和 C 编译器后执行以下命令。

```bash
cmake -S . -B build
cmake --build build --config Release
python framebench.py examples/base.csv examples/early.csv --warmup 30 --native
```

指定 `--native` 后会明确加载 build 目录中的库。加载失败时返回错误。设置环境变量 `FB_NATIVE=1` 后再运行单元测试即可检查动态库。仓库含 Linux 和 Windows 的 GitHub Actions 配置，推送后可检查实际运行结果。

另有 [OpenCL C 交叉检查](tests/check_opencl.py)，用于在 Windows 的首个 OpenCL 设备上直接编译同一份统计源码。设备需支持双精度，测试只启动单个工作项。它验证数值逻辑，不衡量 GPU 加速，也不覆盖动态库接口。

```bash
python tests/check_opencl.py examples/base.csv examples/early.csv
```

## 日志约定

| 列 | 含义 |
|---|---|
| round, index | 非负整数，组成唯一键。两份文件的键集合必须相同 |
| name | 同一键对应的帧标识，必须一致 |
| total | 毫秒，取值大于 0 且不超过 86,400,000 |
| sha | 上游给出的输出标识，仅比较相等性，不重新计算 |

示例保留实测耗时和轮次，将文件名和输出标识分别替换为跨文件一致的编号，不含图像、权重或原始摘要。每轮按索引升序跳过指定数量的样本。预热行仍校验结构和帧名，不计入输出差异。P95 的位置为排序后从零开始的 0.95 × (n − 1)。FPS 按 1000 除以平均毫秒数计算。
