# Pi 5 模拟车机 / CM4 台架验证

状态：软件 replay 和初步 CM4 USB3 实物性能已验证；Pi 5 为可选合成主机。并发性能、真实 YU7 和车规环境仍待验收。

## 分工

| 部件 | 本次角色 | 边界 |
|---|---|---|
| Raspberry Pi 5 16GB | USB-A 3.0 Host，模拟车机写入、读盘、状态日志 | 不做视频实时编码，不还原车机 OS/私有协议 |
| CM4 + IO Board | USB3 Device / UDC、独立 SSD、只读 COW 快照、队列、备份 | 核对是否为预选 Radxa CM4 RK3576/J + Radxa IO V1.10，不可直接套用树莓派 CM4 配置 |
| 可控 AP / 测试接收端 | 模拟 2.4/5GHz、弱网、断网、受限 SSH 接收与恢复 | 与生产网络和真实 NAS 数据隔离；用测试账号/目录 |

[开发 #31](https://github.com/lmxx1234567/xiaomiauto_usb/issues/31) · [硬件装配 #32](https://github.com/lmxx1234567/xiaomiauto_usb/issues/32) · [台架验收 #33](https://github.com/lmxx1234567/xiaomiauto_usb/issues/33) · [总验收 #11](https://github.com/lmxx1234567/xiaomiauto_usb/issues/11)

### Pi 5 能力

台架只读核查：

| 项目 | 确认结果 |
|---|---|
| 处理器 / 可用内存 | 4× Cortex-A76 2.4GHz；16GB 版，约 15GiB |
| USB-A Host | RP1 xHCI 两个 5000M root hubs，已有正常 Host；尚未有下游设备 |
| USB-C | 供电 / 之前验证的 DWC2 device mode，USB2；不作为本次 Host 数据连接，也无需为了 USB-A Host 改启动配置 |
| 网口 / 状态 | 1GbE；52°C 量级，无降频/欠压标志 |
| 系统盘 | microSD；**不把系统盘写入性能当作车机 Host 性能** |
| RAM 生成与 SHA256 短测 | 256MiB Python 实时随机生成 + 哈希约 173 MB/s；预生成 RAM 数据重复哈希 512MiB 约 1,439 MB/s。未测 USB |

结论：Pi 5 的 Host 接口速率和 CPU/RAM 余量对合成录像功能足够。使用离线 1 秒 MP4 模板与 4MiB RAM 随机块，不让实时编码变成瓶颈；独立 USB3 参考 SSD 标定和实物板对板测量前不能断言达标 150 MB/s。

官方 [Raspberry Pi 5 文档](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)、[接口与供电](https://www.raspberrypi.com/documentation/computers/sbcs.html)：推荐 5V/5A 电源；足额供电时 USB 下游总电流 1.6A，5V/3A 电源时为 600mA。DUT 应使用板卡规定的独立额定电源。核对 Device 模式 VBUS 方向、回灌防护和供电方案后才接 Pi 5 蓝色 USB-A 至指定 USB3 OTG Type-C 的 5Gbps 数据线，禁止 A-A 或无依据的双电源接法。具体版号未确认不能凭接口外形推定。

## 车机运行逻辑与模拟范围

- 公开 **SU7** USB 例子有 MiCam/RecentClips、Savedclips、SentryClips 及按时间/视角命名 MP4，见 [现有调查](field-research.md)。[小米问答转述](https://finance.sina.com.cn/roll/2026-04-08/doc-inhtvfcw1411281.shtml)提及四路及循环录像、手动保存空间回收；[SU7/YU7 OTA 摘要](https://xinwen.bjd.com.cn/content/s68ccc050e4b02424b0c0676b.html)提及哨兵循环录像。它们不是 YU7 的已验证目录、段长、码率或写入时序。
- 合成状态机：开始录制 → 多摄像头交错写 → 延迟写 MP4 最后索引（模拟未完成文件） → 每文件 fsync、关闭并记录 SHA256 → 完成事件、写 loc.json → 留存窗口满时仅删除本工具本轮创建的旧完整事件。驾驶/保存/哨兵分类；现有候选 parser 只处理哨兵目录。
- 每事件模式、合成热点可用性、相对时刻、字节数、哈希、回收和 flush 指标输出 JSONL；本地 replay 状态驱动现有 worker hold/resume，验证队列与接收端。**不声称捕获真实车机上报接口，不改现有 Wi-Fi / 路由，不自动控制车辆、电源、UDC**。物理 AP/断电另做验收。
- 真实 YU7 视角、重复命名、闭合确认、写速率 P60、锁车热点时间和断电窗口仍由 #1/#2/#12 实测，配置需要据此调整。

| 预置 | 合成每路 / 总写入 | 名义段长 / 事件数 | 用处 |
|---|---:|---:|---|
| smoke | 1 Mbit/s ×4 = 0.5 MB/s | 1s / 4 | 功能、缺失索引 |
| nominal | 8 Mbit/s ×4 = 4 MB/s | 60s / 6 | 普通示例，不是实测 |
| stress | 50 Mbit/s ×4 = 25 MB/s | 60s / 6 | 高流量示例，不是实测 |

实际文件是离线合成 1 秒小 MP4 加合法 ISO BMFF free box（随机填充，保留末尾 moov），按预设时间与字节率交错写入；不是相机图像质量模拟。CLI 支持 --views（parser 默认四路）、--categories、--events、--segments、--seconds、--rate（总十进制 MB/s）、--close-delay（每路索引写入前延时）、--incomplete-every（每 N 事件缺最后一路索引）、--retention（每目录完整事件数）、--max-total-mib（累计写入上限）。fsync、延时和实际 IO 会令实测写入低于限速。合成滚动字节数并非车辆 P60：实际 P60 包括所有车辆写入和文件系统元数据。

## 软件验证（现在即可进行）

Bench11 包无自启、无启动配置变更，不用实际录像；以下命令使用新目录。

```sh
xiaomiauto-usb vehicle-host --source-probe
work=$(mktemp -d /tmp/yu7-host.XXXXXXXX)
xiaomiauto-usb vehicle-host-replay --out "$work/replay"
mkdir "$work/xiaomiauto-host-fixture"
xiaomiauto-usb vehicle-host --fixture-dir "$work/xiaomiauto-host-fixture" \
  --confirm-disposable --profile smoke --reserve-mib 64 > "$work/recording.jsonl"
xiaomiauto-usb vehicle-host --fixture-dir "$work/xiaomiauto-host-fixture" \
  --confirm-disposable --verify-report "$work/recording.jsonl"
```

仓库对应 python3 -m bench.vehicle_host / python3 -m bench.vehicle_host_replay。
Replay 合成 3 个完整哨兵事件、1 个不完整事件、2 个源轮替，共 15 个独立期望文件；使用真实 parser、queue、两份 fixture 快照、策略信号模拟、接收端及恢复验证 hash。不是实时 USB 快照，延迟仅软件 fixture。JSONL 报告留 Host 系统目录（不写入被测录制盘）。

## 人工交付（仅实物操作）

硬件装配见 [#32](https://github.com/lmxx1234567/xiaomiauto_usb/issues/32)，剩余实物验收见 [#55](https://github.com/lmxx1234567/xiaomiauto_usb/issues/55)：

1. 核实 CM4 品牌、规格、IO Board 版号、SSD、电源标称；照片隐藏序列号。
2. 安装散热、SSD、电源、启动 Linux，先各自上电不接 USB，确保 SSH。确认独立可清空测试介质的型号、容量与用途。保留系统盘和已有数据。
3. 工程师核对板号、确认无回灌后才连接。人工仅负责插拔数据线、按提示开关 DUT 电源与记相对时间。软件与报告由测试工具生成。
4. 不接真实车辆。物理断电先确认 DUT 支持与已知安全恢复状态。

## 实物流程与通过标准（#33 / #11）

运行工具前须先确认板卡、独立测试盘和供电；以下不是自动执行脚本。

- Pi 5: lsusb -t、lsblk -o NAME,SIZE,FSTYPE,LABEL,TRAN,MOUNTPOINTS、vcgencmd get_throttled、vcgencmd measure_temp、fio --version（Linux fio）。
- CM4: 核对 UDC/供电/Device Tree、PCIe/SSD 共存、独立 Btrfs 测试子卷容量。按照 [USB/存储计划](package.md#disposable-usb-and-snapshot-preparation)创建新 disposable.img（≥128GB 且实物容量满足，另预留 Btrfs 空间）。不挂载导出中的镜像。
- 独立参考：有额外已确认可用且快的 USB3 SSD 时，在该专用挂载上建空 xiaomiauto-bench-fixture 子目录运行 host-benchmark --fixture-dir，核实该目录确实属于该 SSD 挂载（findmnt -T），记录前后挂载、5000M、CPU/温度与实际 direct-I/O 数据。未接参考 SSD 时 Host 绝对上限仍待测，不能以系统盘或 RAM 替代。这是参考标定不是 DUT 资格。
- CM4 安全导出并挂载专用 XIAOMBENCH 后物理协商 5000M。host-benchmark --mount ... --confirm-disposable --size-mib ... --runtime ... --flush-count 100：独立写/读 direct-I/O，工作集超过相关 RAM/SSD cache，运行时间覆盖全部写文件（例如 32GiB 在 150 MB/s 至少230s，选≥300s并按 SSD 缓存继续扩大）。文件缓冲提交速度和 3s 短测不是验收。
- 初始烟测：Host vehicle-host --mount BENCH_MOUNT --confirm-disposable --profile smoke，挂载点要求空且精确匹配专用 gadget 身份/label。记录报告在 Host 独立目录。正常卸载后重新挂载，使用同一 journal --verify-report 独立检查全部留存文件长度与 SHA256，不能仅凭页缓存验证。
- 2h 例：在已确认足够的独立测试盘上使用 --profile stress --events 120 --seconds 60 --retention 2 --max-total-mib 200000（约 180GB 合成累计写入、另算文件系统写量）。另做 150 MB/s direct-I/O 上限测试并在传输负载下复测。每轮用新空测试镜像/挂载，工具不自动格式化旧盘或删除未知数据。
- DUT 启动原有隔离快照/queue/加密备份，记录 final close 到 durable queue commit，监控 snapshots、哈希、网络、backlog；AP 无上游、弱网恢复、NAS ENOSPC 由合成信号及可控 AP 测试。物理 USB/断电仅人工按 [T02–T06](acceptance.md)执行。writer 检出挂载替换即停止，不自动重建或改写系统盘。重连后核对已确认闭合的记录，不把中断片段当完整。实际断电和自动恢复是 DUT 门槛而非当前工具能力。

| 验收 | 指标 |
|---|---|
| USB-001/004 | ≥128GB，物理 5000M，10 次冷启动每次 ≤10s 成功读盘 |
| USB-002 | 独立 sustained read，最小完整滚动60s ≥150 MB/s |
| USB-003 | 独立及并发备份下 sustained write，最小完整滚动60s ≥max(150 MB/s,1.5×真实 P60)，P60 未测仅 provisional |
| USB-005 / REL-002 | 2h recording + snapshots + hashing + encrypted backup 零异常 USB 断连、超时或漏片 |
| EVT-001/002，NAS-001/002 | 有有效 source view、供电、空间时 ≤60s 入队；零发布部分事件；独立长度/hash、重复与还原校验 |
| NET-001/002/003/004 | 2.4/5G、可用后≤30s入网/恢复；同路径≥3对参考吞吐中位比≥70%；预算计量与自动重连 |
| REL-001 | 20次受控断电，覆盖写中/flush/快照/上传/回执，恢复并保护已确认 durable 数据 |
| HW-001/002/003 | −25～70℃、供电/回灌/温度安全、SSD 耐久，目前未验证 |

交付：原始计时、host-bench.json、recording.jsonl、NAS/queue/restore 清单、direct I/O 读写数据、温度功耗、数据一致性及验收表；记录失败和环境。virtual/fixture 不等于 physical 或真实 YU7。
