# YU7 备份设备机械初稿 · M0 台架

> **新版本：[CM4 IO 工程台架 V2](v2/README_CN.md)**，热熔铜嵌件、圆角通风、减薄加强筋及数值结构筛选。下方 V1 保留作历史版，实际到货版号与实物装配仍需确认。

**非车用定版；不需要现在打印或测车。**

| 模型 | 外形尺寸（mm） | 用途 |
|---|---:|---|
| cm4_io_tray + cm4_io_lid | 176 × 106 × 34 | Radxa CM4 IO V1.10 裸载板台架托盘与透气盖 |
| fit_cm4_io_body | 176 × 106 × 34 | 机身尺寸量规，实体等效约 13.6 g |
| fit_cm4_io_with_cable | 211 × 141 × 34 | 一条长边及一端额外 35 mm 插头/弯线暂估空间，非实测 |
| fit_pi5_side_bay_concept | 120 × 105 × 35 | Pi 5 + SSD 侧置概念尺寸量规，不是安装设计 |
| fit_future_160x80x25 | 160 × 80 × 25 | 自研载板整机目标上限量规，约 10.5 g |
| fit_future_150x75x20 | 150 × 75 × 20 | 紧凑整机目标下限量规，约 8.9 g |

耗材质量按 1.24 g/cm³ 实体体积估算，不是切片实际值。量规为开放框架，内部障碍与三维线缆空间需另测。现成 IO 裸板官方 160×90 mm，宽度已超过目标整机；最终必须采用较小的自研载板。裸载板官方 STEP 236 个实体与托盘、装配盖逐一布尔干涉检查，未发现超过 0.01 mm³ 的相交。八个标称 Ø2.6 mm 孔按 STEP 校准；安装公差、螺钉垫圈等仍未验证。

**后续验证顺序：**先以小型量规确认手套箱可用空间，再测实际 SoM、SSD、散热器、输出接口、受保护供电与储能模块的堆叠/插头尺寸，修订壳体；不强行关闭手套箱。最终不是将现有载板壳直接缩小。ASA/PC 等材料需核验特定材料高温力学/蠕变、阻燃性和热循环；PLA 仅供临时冷态量规。超电容的额定温度、峰值能量、充放电、限流与防反灌待电源实测；普通锂电/充电宝不用于高温停车环境。
 
**文件使用：** 仓库保留参数化源文件及小型验证记录；交付 ZIP 包含全部几何导出和预览，可重跑生成。
- `enclosure.py`：CadQuery 参数化源；`exports/*.step` 为可编辑实体；`exports/*.stl` 与 `*.3mf` 为几何文件，无机器打印配置或 G-code。
- `exports/preview.png` 概念预览；`metrics.json` 和验证日志提供尺寸及几何证据。
- `README.md` 详细官方 STEP/DXF 来源、坐标、安装与风险；`validate_exports.py` 网格检查；`check_vendor_fit.py` 裸载板干涉检查。
- `python3 enclosure.py exports` 生成 STEP/STL；`python3 generate_3mf.py exports` 需安装 OpenSCAD；`python3 validate_exports.py exports` 校验网格。可选官方 STEP 干涉检查见 README。

未验证实际 3D 打印、Bambu Studio 切片、完整 BOM 安装、真实车内手套箱、热性能和车辆安全。
