# 运行期稳定性：OOM、自动更新、GPU、截图与通知

[root-cause.md](root-cause.md) 解决的是"企业微信能不能启动、会不会栈溢出崩溃"。本文解决**启动之后能不能稳定用**——这部分在内存偏小的机器（例如 8 GB）上往往比启动问题更折磨人，且症状容易被误判为"Wine 不行"。

以下结论来自在 Ubuntu 26.04 + Flatpak Bottles 67.12 + Soda 11（Wine 11）+ i5-7500 / 8 GB 机器上的实测排障。

## 1. 最关键的结论：必须关闭企业微信自动更新

**在 Wine 下，企业微信的应用内自动更新是有害的，应当禁用。**

### 症状

- 运行一段时间后明显变卡，内存持续上涨，最终整个 Bottles 容器被系统杀掉。
- `journalctl --user` 里能看到：

  ```
  systemd-oomd killed 36 process(es) in this unit.
  ... Failed with result 'oom-kill'.
  app-flatpak-com.usebottles.bottles-*.scope: ... 3.6G memory peak, 1.2G memory swap peak
  ```

- 企业微信日志目录 `.../Roaming/Tencent/WXWork/Log/CEF/` 里**同时出现两个版本号**，例如 `5.0.16.6016` 和 `5.0.76.6016`。

### 根因

Wine 环境里，更新器 `WXWorkUpgrader.exe` 无法干净地完成"退出旧进程 → 替换文件 → 启动新进程"：

1. 它把新版本解包到新目录并启动新进程；
2. 旧版本的 CEF 进程树却没有全部退出；
3. 两套版本、两套 CEF 进程树同时存活，内存直接翻倍；
4. 内存耗尽 → `systemd-oomd` 杀掉整个 scope → 重启企业微信 → 又触发更新 → 死循环。

深度论坛的维护者也给出过同样建议：Wine 里跑企业微信不要用应用自更新，更新后可能无法使用，要升级就重新安装（聊天记录不受影响）。

### 处理

用本仓库脚本禁用更新器与崩溃上报程序（重命名，不删除，可回滚）：

```bash
export BOTTLE_DIR="$HOME/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信"

python3 scripts/disable_auto_update.py --dry-run   # 先看会动哪些文件
python3 scripts/disable_auto_update.py             # 实际禁用
python3 scripts/disable_auto_update.py --restore   # 需要恢复时
```

脚本会把这些 exe 改名为 `*.disabled`：

- `WXWorkUpgrader.exe`（根目录与版本目录各一份）
- `crashpad_handler.exe`（主程序及邮箱插件的多份）
- `WeWorkCrashHandler.exe`（会议模块）

> 功能影响：只保留聊天核心 + 邮箱/会议/云盘等主体功能，失去的是"应用内自动更新"和"崩溃自动上报"。这两项在 Wine 下本就是负担。**聊天记录完全不受影响。**

### 那怎么升级企业微信？

禁用自更新不等于永远停在旧版。要升级时走手动路线：

1. 从腾讯官方渠道下载最新 Windows 安装包；
2. 在 Bottles 里对该瓶子用 **Run Executable** 重新运行安装包覆盖安装；
3. 安装后重跑 `scripts/apply_all.sh`（字节补丁针对新版 `libcef.dll` 可能需要重新核对）；
4. 聊天数据在 `drive_c/users/<user>/Documents/WXWork`，覆盖安装不会删除。

## 2. 崩溃转储的写盘恶性循环

企业微信卡顿时，Bugly 会把每次卡顿写成 dump 文件：

```
.../Roaming/Tencent/WXWork/Log/caton_dump3/   # 实测一次积累到 380 MB / 369 个文件，且实时增长
```

每卡一次写几十 MB → 磁盘 I/O 拖慢系统 → 更卡 → 写更多，形成正反馈。清理即可打破循环（聊天数据不在 Log 目录，安全）：

```bash
python3 scripts/clean_crash_dumps.py --bottle-dir "$BOTTLE_DIR"
```

禁用崩溃上报（第 1 节脚本）能从源头阻止它再生。

## 3. 内存与 Swap：8 GB 机器的现实

企业微信（CEF + 邮箱 + Flutter 插件）在 Wine 下稳定后单体约 **3.0–3.7 GB 内存 + 1 GB 左右 Swap**。在 8 GB 机器上，加上桌面、浏览器等，很容易触发 OOM。

建议：

- 把总 Swap 扩到 **8–10 GB**（新增一个 swapfile 即可，不必动原有分区）：

  ```bash
  sudo fallocate -l 6G /swapfile2
  sudo chmod 600 /swapfile2
  sudo mkswap /swapfile2
  sudo swapon /swapfile2
  echo '/swapfile2 none swap sw 0 0' | sudo tee -a /etc/fstab
  ```

- 降低换页倾向，减少磁盘抖动：

  ```bash
  echo 'vm.swappiness=20' | sudo tee /etc/sysctl.d/99-swappiness.conf
  sudo sysctl -p /etc/sysctl.d/99-swappiness.conf
  ```

- 用完**彻底退出**企业微信（托盘图标退出），不要只关窗口。
- 若只看重聊天，可进一步禁用 `WXWorkWeb.exe` / `wemail.exe` / `wxdrive.exe` 等辅助进程（更易 OOM 的机器可考虑），代价是小程序/文档/云盘等功能不可用。

## 4. GPU：不要试图在这个场景里启用硬件加速

一个很自然的想法是"去掉 `--disable-gpu` 让 CEF 用 GPU 加速"。**实测这是坑，别踩：**

- Flatpak 版 Bottles 的沙箱里通常拿不到 `/dev/dri` 设备节点；即使 `flatpak override --device=dri com.usebottles.bottles` 授权了，在沙箱内 `ls /dev/dri` 仍然为空。
- 结果是 CEF 尝试初始化 GPU → 失败 → GPU/renderer 进程反复崩溃重启 → 内存泄漏 → 更快 OOM。日志可见 `Crash reporting enabled for process: gpu-process` 与 `renderer` 反复出现。
- 因此**保留** `configure_launch_args.py` 设置的 `--disable-gpu --disable-gpu-sandbox --no-sandbox`，走稳定的软件渲染。

> 顺带一提：在系统层用 `glxinfo` 可能看到 `llvmpipe`，而在容器/沙箱视角里 `/dev/dri` 不可见——两者不矛盾。判断"企业微信能不能用 GPU"要看**沙箱内**，不是看宿主。

## 5. Wayland 下截图黑屏：用桌面环境自带截图

企业微信内置截图（Ctrl+Alt+A）在 Wayland 下截出来是黑的。原因是它走 Windows GDI 抓屏，而 GDI 读不到 Wayland 合成后的画面——这是架构性限制，**在 Wine 容器里无解**。

正确做法是用桌面环境自带的截图工具（它们走合成器接口，天然能录到 XWayland 窗口）：

- GNOME：`Print` 打开截图 UI（可框选/标注），`Shift+Print` 全屏，`Alt+Print` 当前窗口。快捷键定义在 `org.gnome.shell.keybindings`（`show-screenshot-ui` / `screenshot` / `screenshot-window`），不是老的 `org.gnome.settings-daemon.plugins.media-keys`。
- 截完复制到剪贴板，回企业微信 `Ctrl+V` 粘贴，体验与内置截图基本一致。

## 6. 消息通知

系统 D-Bus 通知通道本身正常时（`dbus-send ... org.freedesktop.Notifications.Notify` 能弹出测试通知），Wine 版企业微信**仍未必弹通知**——它没有通用的系统通知桥接开关，能否弹取决于应用内部实现与 Wine 对 Windows 通知 API 的支持。

能做的只有：在企业微信自身的「设置 → 消息通知」里打开开关。不要在这上面花太多时间折腾 Wine 配置。

## 7. 小结：推荐的稳定配置组合

| 项目 | 建议 |
| --- | --- |
| 自动更新 | **禁用**（`disable_auto_update.py`） |
| 崩溃上报 | **禁用**（同上） |
| 启动参数 | 保留 `--disable-gpu --disable-gpu-sandbox --no-sandbox` |
| Swap | 扩到 8–10 GB，swappiness=20 |
| 截图 | 用 GNOME `Print` 等桌面自带工具 |
| 通知 | 应用内开启即可，不折腾 Wine |
| 升级 | 手动覆盖安装，别用应用内更新 |
