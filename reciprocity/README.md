# PANDA 光纤反向光学互易法复现

在本目录打开终端。完整复现需要本机安装 COMSOL Multiphysics 6.4 并具备模型所需的许可证。Python 环境安装依赖后按顺序执行以下命令。

```powershell
python -m pip install mph JPype1 numpy scipy
python reverse.py
python opt_rev.py validate
python opt_rev.py existing
python opt_rev.py limit
```

## 反向求解与导出

将已清除网格和解、已配置反向源的模型放在 `models/PANDA_reverse.mph`。脚本使用 8 核运行研究 `std1`，由研究重建网格并求解。无需重复添加反向源。脚本不保存 MPH，求解进度写入 `results/reverse_progress.log`。

脚本从 `dset1` 提取复场，保存为 `results/rev.npz`。坐标单位为 µm，数组 `x` 表示距离，实际采样位置为 `first_hit_x - x`。距离从 3 到 20，步长 0.1。在 y ∈ [0, 12]、z ∈ [−12, 12] 的半截面上以 0.2 的步长采样单元中心。`r` 的维度依次为场分量（Ey、Ez、Hy、Hz）、x、y、z。

## 离线验证和优化

导出一次后，后三条命令只需 NumPy 和 SciPy。程序利用 y 对称性折叠入射光束，以反向场 Ez、Hy 做互易重叠积分，取复振幅模平方得到标称 1 W 归一化的 HE11 耦合效率。

- `validate` 固定 y、z 偏移为零，按 8、10、12、14、16 µm 对照 `reference.csv` 的正向 `eta_HE11_1W`。查看 `results/validation.csv`，其中 delta 为反向减正向，乘 100 得百分点差。脚本报告差值，不设通过阈值。
- `existing` 使用现有光束腰半径 1、2.5 µm，对应正向算例 `models/current.mph`。
- `limit` 使用波长 1.45 µm 和发散半角 20°、6° 推算的衍射极限腰半径，对应正向算例 `models/ideal.mph`。

优化在上述距离范围及 y、z 各 ±5 µm 内先搜索网格，再用 L-BFGS-B 局部细化。距离方向对功率做三次插值。查看 `results/existing.json` 和 `results/limit.json` 中的最佳点 `xyz_um`（距离、y 偏移、z 偏移）及效率 `eta_1W`。同名 NPZ 保存效率网格和三个切面。

两个正向算例均已配置各自的最佳点，可分别在 COMSOL 中直接计算，按相同的 1 W 归一化口径与反向预测比较。Python 脚本不会自动运行正向算例。

所有脚本输出均写入本地忽略的 `results/`，重复运行会覆盖同名输出。请勿上传求解后的模型或计算结果。
