# Validation and field testing

[Normative requirements and test IDs](requirements.md) · [Hardware](hardware.md) · [Deployment](deployment.md)

Use one report per model, firmware and board revision. Record only relative times and anonymous aliases. Exclude video, precise location, VIN, plates, network identifiers and secrets.

## Source test

- Model / year / trim / firmware / manual edition and page ______
- Supported media, port, capacity, speed, filesystem, partitions, formatting steps ______
- Back up and retain the original drive. Only format a blank spare. Stop writing and remove it per the manual while parked.
- Capture a baseline directory tree. Compare routine driving footage with three independent vehicle-confirmed events in a permitted setting. Do not provoke impacts. Inspect read-only before manual export. If necessary, repeat after export and compare.

| Sample | Relative time | Automatic or exported | Sanitized path, size, mtime | Views, duration, index, playback |
|---|---|---|---|---|
| Driving | | | | |
| Sentry 1 | | | | |
| Sentry 2 | | | | |
| Sentry 3 | | | | |

## Power and hotspot

Verify that the meter preserves negotiation speed. Log without opening doors or waking the car through its app. An uninterrupted observation only establishes a lower bound. Start with a laptop on the vehicle hotspot and a small synthetic upload. Disable other routes and repeat with the board. Measure upstream throughput to the NAS separately from local Wi-Fi link rate.

| Phase | Observation and USB power interval | Lowest V / peak A | Hotspot association / internet / tunnel | NAS writable seconds / MB per second |
|---|---|---|---|---|
| Unlock and boot | | | | |
| Locked, sentry off | | | | |
| Locked, sentry on | | | | |
| After event | | | | |
| Next unlock | | | | |

Record automatic restart, Wi-Fi band, tethering limits, relay or direct connection, metered bytes, daily new GB, daily transfer capacity and maximum offline days. Distinguish missing observations from observed outages.

## Bench qualification

- [ ] Record host, board, kernel, cable, power supply, SSD, drive capacity, UDC negotiated speed and boot-to-ready time.
- [ ] Measure P1 and P60 as defined in [design](design.md#hardware-and-usb-path). Test sustained reads and writes separately with working sets larger than physical memory and SSD cache. Use direct I/O or controlled flushing. Capture latency as well as rolling rates.

| Condition | Minimum rolling 60 s read / write MB/s | P99 / max latency | Temperature / peak power | Errors / resets |
|---|---|---|---|---|
| Reference drive | | | | |
| Gadget alone | | | | |
| 2 h with snapshots, hashing and upload | | | | |
| Hot, near capacity, reconnecting | | | | |

- [ ] Test 20 random power cuts on expendable media. Verify acknowledged durable writes, partial-event rejection, restart reconciliation and restored hashes.
- [ ] Validate rated components and enclosure in controlled conditions within their safe limits. Test cold start at −25 °C and sustained load after thermal stabilization at 70 °C. Record internal and ambient temperatures. Mark missing evidence explicitly.

## Pilot

Start with recording alone. Enable uploads only after the baseline passes. Check 10 cold starts and at least 10 matched events over 7–14 days, including all views. Compare timestamps and gaps, meter usage and restore hashes. Stop on disconnects, missed recordings, power faults or thermal warnings. Safely restore the original drive. Report pass, fail or untested per condition.


<a id="owner-test-zh"></a>

## 车主验证卡（中文）

**目的：确认哨兵原始录像能否自动写入 U 盘，以及锁车后是否有可用的车载热点。** 两项独立测试；现有 U 盘不更换、不格式化、不写入测试数据。车辆保持正常使用，不人为制造碰撞，不在高温车内留下含电池的测试设备。发现异常便停止。

### 1. 哨兵自动落盘（T01 / Issue #1）

1. 填写车型、车机版本、U 盘格式、容量；保留一段普通行车录像作为对照。
2. 正常使用哨兵模式，收集三次车机确认为哨兵事件的样本。不执行任何手动导出。
3. 停车后按原车手册停止录像并安全移除 U 盘。在电脑上只查看文件或复制到本地私人目录；不要修复、格式化或删除。若不能安全移除，停止该项。
4. 比对车端事件与 U 盘文件。记下相对目录结构、各文件大小（字节）、视频时长、可播放性、视角数量、是否伴随索引文件。若找不到，再执行原车支持的手动导出并对照新文件，标注为“导出后出现”。
5. 归还原 U 盘，确认车端恢复正常录像。不要把真实录像、车牌、VIN 或精确位置发到 GitHub。

| 样本 | 相对时间 | 未导出即可找到？ | 相对目录（匿名）/大小 | 视角/时长/播放/元数据 |
|---|---|---|---|---|
| 行车 | | | | |
| 哨兵 1 | | | | |
| 哨兵 2 | | | | |
| 哨兵 3 | | | | |

结论选择：自动捕获 / 只在导出后出现 / 未能判断。三次都不能对应，不能判定通过。

### 2. 热点与联网（T03 / Issue #2）

1. 备用手机或电脑不作为车辆钥匙，关闭其移动数据及其他 Wi-Fi；连接车辆热点。解锁时分别通过热点验证 IP、普通网页与已有私人 VPN/NAS 的可访问性。NAS 不可达时仍可测试公共互联网，不要临时开公网端口。
2. 哨兵开启、锁车后，将正常钥匙带离近距离感应范围。不要用车端 App 查看或远程唤醒。记录 5/15/30 分钟的 Wi-Fi 是否仍关联、网页是否可访问、VPN/NAS 是否可用。设备必须避免高温和被盗风险。
3. 再做一轮锁车后连续 30 分钟完全不主动访问的对照，在第 30 分钟检查，排除探测流量自身延迟休眠的影响。
4. 如条件允许用哨兵关闭状态作对照。同样记录次日或下一次正常解锁后是否自动恢复连接。
5. 可选：仅当现有私人 NAS 路径已可用，以 1–5 MB 随机测试文件试传并记录大小和耗时。禁止上传真实录像。
6. 本轮不需要新增电表；USB 供电状态填“未测”。后续台架选型后再用保留 SuperSpeed 的仪器测量。

| 场景 | 相对时间 | 热点关联/IP | 公网可用 | 私人 VPN/NAS 可用 | 自动重连/备注 |
|---|---:|---|---|---|---|
| 解锁基准 | 0 min | | | | |
| 锁车，哨兵开 | 5 min | | | | |
| 锁车，哨兵开 | 15 min | | | | |
| 锁车，哨兵开 | 30 min | | | | |
| 30 分钟静默对照 | 30 min | | | | |
| 下一次正常解锁 | — | | | | |

**判定：** 锁车热点消失不必然使项目失败；如果原地离线时记录可保留、下次解锁能自动联网并传完积压，可以支持延迟自动备份。若原车不自动写入哨兵原始数据，则阻塞无人值守方案，暂停车端安装。某次观测持续 30 分钟只代表该轮的可用窗口下限，不代表持续联网。

将回填表或文字结论私下发给项目负责人。未测项标“未测”，不用猜测。


## Synthetic USB host

Use a calibrated USB3-capable reference host (Linux or macOS; Raspberry Pi 5 USB-A host is optional). On Linux use the actual host file benchmark on an independently verified disposable USB gadget. A Pi 5 has USB2-only peripheral mode; the USB-C DWC2 configuration does not replace or qualify the 5 Gbit/s host path. No use of the system disk, live recording volume, actual footage, public listener or user networking. The DUT has independent protected rated power; verify VBUS direction and absence of backfeed before connection.

Use the [disposable USB setup](deployment.md#disposable-usb-and-snapshot-preparation) and a new empty lab volume for each run. Capture the host report on separate system storage, not the tested recording image. For host calibration, use a known reference USB3 SSD and a verified dedicated fixture directory. Measure separate read and write rolling windows beyond RAM and SSD cache; inspect host link rate, temperatures, flush latency, CPU and errors. A source RAM probe or buffered submission rate is not a USB qualification.

The engineering writer creates interleaved test clips, delays final MP4 index, flushes/closes each file, preserves an independent journal, and overwrites only test fixtures it created. Each deployment still requires actual layout and P60 observation. Do not use synthetic affirmative signals on real vehicle capture.

For a 2-hour stress example on a safely provisioned disposable DUT, use the writer options `--profile stress --events 120 --seconds 60 --retention 2 --max-total-mib 200000` (approx. 180 GB nominal cumulative payload, plus actual filesystem writes). Confirm all workspace and reserve bounds in advance, follow T02–T06, and independently check the host journal and restored byte-level hashes. A stopped host, process crash or expired snapshot is not proof of a complete event; record failures and in-window plus drain throughput separately.

### 合成运行逻辑

- 公开 **SU7** USB 例子有 MiCam/RecentClips、Savedclips、SentryClips 及按时间/视角命名 MP4，见 [现有调查](#prior-public-evidence)。[小米问答转述](https://finance.sina.com.cn/roll/2026-04-08/doc-inhtvfcw1411281.shtml)提及四路及循环录像、手动保存空间回收；[SU7/YU7 OTA 摘要](https://xinwen.bjd.com.cn/content/s68ccc050e4b02424b0c0676b.html)提及哨兵循环录像。它们不是 YU7 的已验证目录、段长、码率或写入时序。
- 合成状态机：开始录制 → 多摄像头交错写 → 延迟写 MP4 最后索引（模拟未完成文件） → 每文件 fsync、关闭并记录 SHA256 → 完成事件、写 loc.json → 留存窗口满时仅删除本工具本轮创建的旧完整事件。驾驶/保存/哨兵分类；现有候选 parser 只处理哨兵目录。
- 每事件模式、合成热点可用性、相对时刻、字节数、哈希、回收和 flush 指标输出 JSONL；本地 replay 状态驱动现有 worker hold/resume，验证队列与接收端。**不声称捕获真实车机上报接口，不改现有 Wi-Fi / 路由，不自动控制车辆、电源、UDC**。物理 AP/断电另做验收。
- 真实 YU7 视角、重复命名、闭合确认、写速率 P60、锁车热点时间和断电窗口仍由 #1/#2/#12 实测，配置需要据此调整。

| 预置 | 合成每路 / 总写入 | 名义段长 / 事件数 | 用处 |
|---|---:|---:|---|
| smoke | 1 Mbit/s ×4 = 0.5 MB/s | 1s / 4 | 功能、缺失索引 |
| nominal | 8 Mbit/s ×4 = 4 MB/s | 60s / 6 | 普通示例，不是实测 |
| stress | 50 Mbit/s ×4 = 25 MB/s | 60s / 6 | 高流量示例，不是实测 |

实际文件是离线合成 1 秒小 MP4 加合法 ISO BMFF free box（随机填充，保留末尾 moov），按预设时间与字节率交错写入；不是相机图像质量模拟。CLI 支持 --views（parser 默认四路）、--categories、--events、--segments、--seconds、--rate（总十进制 MB/s）、--close-delay（每路索引写入前延时）、--incomplete-every（每 N 事件缺最后一路索引）、--retention（每目录完整事件数）、--max-total-mib（累计写入上限）。fsync、延时和实际 IO 会令实测写入低于限速。合成滚动字节数并非车辆 P60：实际 P60 包括所有车辆写入和文件系统元数据。

### 软件验证

软件包无自启、无启动配置变更，不用实际录像；以下命令使用新目录。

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

### Host-side file benchmark (T02 tool, not a qualification)

On a Linux reference host, install `fio`, mount only the designated disposable
XIAOMBENCH exFAT gadget, and explicitly consent to a file-only benchmark:

```sh
sudo xiaomiauto-usb host-benchmark --mount /path/to/bench-mount --confirm-disposable \
  --size-mib 32768 --runtime 300 --flush-count 100 --reserve-mib 1024 > host-bench.json
```

The tool checks the exact mount and dedicated USB lab identity/label and reads
negotiated Mbit/s from the USB host sysfs node. It creates one unique regular
test file, never formats or writes raw disks, runs separate direct fio write
and read workloads and 1 MiB buffered write + fsync measurements, then removes
only its own test file. It checks that the write covers the selected working
set before reading; choose a working set beyond relevant RAM/SSD cache while
allowing enough runtime to write it. One-second completion-byte bins are
reconciled with fio's total bytes; the minimum 60-second rolling MB/s uses only
complete windows with one-second steps, and is null if no full window exists.
Flush latency is time spent in fsync after each write, not total write latency.
The test does not qualify recording concurrence, temperature, physical power,
or a cold boot. Avoid testing on the active recorder.

The dedicated hosted runner virtual test uses Linux dummy_hcd, fresh exFAT
regular-file backing storage, actual gadget setup, verified host enumeration
and read/write, safe teardown, and repeat enumeration (setup-to-first-read
timing, not power-on latency). A missing kernel module is explicitly BLOCKED,
never a virtual test pass. Even a simulated 5000 Mbit/s is not physical
SuperSpeed or a performance gate. The shorter file-only CI path exercises
logging/cleanup even when dummy_hcd is unavailable.

References: [Linux gadget configfs](https://docs.kernel.org/usb/gadget_configfs.html),
[Linux dummy_hcd source](https://github.com/torvalds/linux/blob/master/drivers/usb/gadget/udc/dummy_hcd.c),
[fio completion logs](https://fio.readthedocs.io/en/latest/fio_doc.html#log-file-formats).

When the hosted Azure kernel lacks dummy_hcd, the independent QEMU CI job
extracts the Ubuntu generic kernel and required modules from signed distro
packages. If the generic distro kernel also omits dummy_hcd, CI builds only
that driver from the exact matching Ubuntu source and headers for the guest
(not loaded into the runner). It builds a minimal disposable initramfs and boots it with no attached
host disk, host directory or network. It runs the same generated ConfigFS
setup and teardown plans inside the guest. A unique dummy_hcd host disk must
enumerate with the lab USB identity, return a seed probe, accept an independent
write and flush, disappear on teardown, and return the expected SHA-256 on
re-enumeration. Two virtual setup-to-first-read timings are recorded. This
qualifies the software path only if the job actually succeeds; it cannot
establish physical data rates, power-on timing, or vehicle compatibility.

See [storage lifecycle and recovery](storage.md) for headroom and restart handling.

### Replay exact reference recovery and integrity scenarios

Run `xiaomiauto-usb scenario-parity` on a disposable development host. Each
original JSON step is compared against the reference model and two adapters:
the real SQLite queue with a receiver subprocess, and the same queue with an
ephemeral loopback TCP receiver. Synthetic MP4 only; no vehicle, external
network or production NAS. Every step compares result, cumulative acknowledged
payload bytes, queued and verified events. The report separately records
actual receiver resume offsets and conservative application-level accounting.
The full response in the original recovery sequence is explicitly injected;
the separate small-filesystem test exercises real ENOSPC. A deliberately lost
commit receipt closes the local connection or kills only its isolated child,
then the persisted archive is reconciled on retry. All verified events are
restored into fresh directories and checked against the independent source
hashes. These are software-path results, not hardware power cuts or carrier
traffic measurements.

## Prior public evidence

This is research, not T01/T03 qualification. Treat all older SU7 observations as candidate test fixtures rather than a guaranteed YU7 interface.

### USB directory

- A [2024 SU7 owner post](https://www.xchuxing.com/ins/716329) reports recording, sentry and saved footage under `micam`.
- The indexed description of a [2024 SU7 USB inspection video](https://www.douyin.com/video/7357199736677436699) reports `MiCam`, `RecentClips`, `Savedclips`, `SentryClips`, example drive clip `2024-04-11_17-58-16_LeftBack.mp4`, and `loc.json` containing location metadata. The full original video was not available in accessible text. Preserve exact names/case and directory grouping only after inspecting an actual YU7 tree. Do not infer the sentry suffixes, event-completion signal or number of views from this single drive clip.
- Xiaomi's [vehicle privacy policy](https://terms-car-h5.api.xiaomiev.com/systemservice/privacy), sentry section, describes ordinary proximity recordings on USB and high-risk footage on USB or cloud, plus optional recent seven-day high-risk replay. This supports feasibility but does not establish the actual filesystem schema or that every high-risk event is present in the USB.

### Network

The existence of passenger hotspot and background sentry cellular connectivity is not evidence of their simultaneous availability on a sleeping, locked vehicle. A vehicle-specific measurement is still required; compare quiet locked state with next normal unlock/reconnect. Do not force wake. See [owner test card](#owner-test-zh). For initial parser development one existing unexported event's anonymized directory tree and filenames are enough; final CAP-001 still requires three matched independent sentry events and driving exclusion.

### Related self-hosted alternative

[Xiaomi EV Mate](https://github.com/Ponyix/xiaomiev-mate) is an unofficial Docker-deployable dashboard. Its [v1.2.3 changelog](https://www.xiaomievmate.com/changelog) advertises high-risk cloud event sync, local automatic video archiving and multiview/MP4 export. The repository explicitly does not include the full core source. It is not evidence for a public vendor API, local ordinary sentry completeness, original-file equivalence, or access without account credentials. No installation or vehicle/account access performed. It may be useful as an optional comparison, but does not remove the original USB capture requirement.
