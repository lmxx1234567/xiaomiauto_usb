# Bench12 台架预览版本

**仅用于独立台架验证，不是车机固件、可烧录系统镜像或已通过实车验收的产品。**
Bench12 不改变树莓派或 CM4 的启动配置、USB 绑定、网络设置，不自启服务。
Bench11.2 物理长测是独立的基线实验；在准备本版本时仍在进行，不能因为
新包出现而中途替换软件或配置，也不能把其尚未完成的结果算作 Bench12 证据。

## 本版变化

| 项目 | Bench12 |
|---|---|
| 接收端持久性 | 修正失败写入或 fsync 后的偏移量、回执恢复检查，减少冗余目录同步；仍须确认持久化后才能回 ACK，最终核对完整 SHA256 后原子发布 |
| SSH 会话 | daemon 的 SSH 模式在相邻健康 partial 轮次复用严格固定主机身份的连接；每轮仍取远端 STATUS、每个请求仍检查策略和额度。空闲、暂停、错误、新快照扫描、回执或退出会关闭连接；重连重新认证及核对偏移量 |
| 传输块 | 默认 256 KiB 不变。独立台架上双方显式开启可协商 1 MiB；旧端/缺少或无效能力字段安全回退 256 KiB。每轮最多 **4 MiB** 有效负载、每帧额度预扣和更小限速均不变 |
| 硬件 | 保留 V2.3 工程外壳 CAD；并无新车载电源、温度、SSD、实际热点或车机认证结论 |

真实固定主机身份 SSH 的隔离云端 A/B 试验及原始数据见
[测量工具和报告](../bench/transfer_ab/README.md)。结果仅说明软件优化方向，
不能作为实际 CM4、Wi-Fi、USB 3.0 持续吞吐或车载数据安全的通过凭证。
物理验收见 [验收规程](acceptance.md)。

## 下载与校验

待 GitHub [Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases)
完成发布后，从对应 **v0.1.0-bench12** 预览版本下载。以下是发布工作流预期
名称，而非当前分支已发布的承诺：

- `xiaomiauto-usb_0.1.0-bench12_all.deb`（内部 Debian 版本 `0.1.0~bench12`）
- `xiaomiauto-usb-cm4-io-v23-v0.1.0-bench12.zip`
- `LICENSE` 与 `SHA256SUMS`

如已下载所有附件，在同一目录校验：

```sh
sha256sum -c SHA256SUMS
dpkg-deb -f xiaomiauto-usb_0.1.0-bench12_all.deb Version
```

只下载 Debian 软件包时，按 [软件包文档](package.md#download-a-published-package)
中对应单文件校验方法。不要使用另一批构建的校验值。优先先解包运行
`selftest`、`demo`，不必安装或动当前测试机。

## 独立 SSH A/B 测试：怎么启用 1 MiB

默认配置（包括原有 systemd 模板）**仍用 256 KiB**。仅在当前基线结束后，
另行准备可丢弃的合成录像、源快照、队列及独立接收端；双方均使用已验证的
Bench12 软件包：

1. 接收端管理员在专用测试账号的固定 forced-command wrapper 中启用
   `--large-chunks`。例如以下命令中的目录必须替换为本轮专用测试存档，
   不得指向生产 NAS 或正在写入的镜像：

   ```sh
   exec /usr/bin/xiaomiauto-usb serve /absolute/disposable/archive --large-chunks
   ```

   保留固定的 SSH 主机密钥验证、独立受限认证密钥、禁止交互及端口转发。
   不由客户端下发或拼接远端执行命令。
2. 在既有、已验证的独立台架发送端 SSH daemon 命令中，追加
   `--large-chunks`；一次性 `transfer` 命令也支持同一个开关。其余
   `--queue`、`--inbox`、`--signals`、`--candidate-profile`、`--ssh`、
   `--known-hosts`、`--identity`、`--quota`、`--reserve` 等参数保持本轮
   专用且已审核的设置，不扩大权限、供电或空间预算。参数列表可通过：

   ```sh
   xiaomiauto-usb daemon --help
   xiaomiauto-usb transfer --help
   xiaomiauto-usb serve --help
   ```

   只有接收端的认证 STATUS 明确返回 1,048,576 字节能力且发送端显式开启时，
   才使用 1 MiB。单个已发出的请求无法在中途收回，因此这项选择依然需要物理
   录制并发和故障恢复验证。
3. A/B 对照采用相同合成事件及独立接收路径，默认的 256 KiB 与双方 opt-in
   的 1 MiB 分别测试，记录成功校验的有效吞吐、队列积压、落盘与 USB 录制的
   影响、温度及完整还原 SHA256。SSH daemon 连接复用已包含在本版，不需要
   另开开关；每轮仍有原来的字节与策略限制。
4. 要回到 Bench12 的默认行为，只需在独立台架停止本轮测试进程后从双方
   测试命令中去掉 `--large-chunks`，重新启动同一受限配置；无需修改磁盘、
   启动配置或原录像文件。不要在运行中的基线切换，也不要因软件台架通过
   就部署到车上。

更完整的安装、快照和包验证说明见 [package.md](package.md)。
