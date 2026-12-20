# 在 Ubuntu 上使用企业微信（WeCom）—— Flatpak Bottles + Soda 11 完整方案

> 一份从零开始、在 Ubuntu 桌面**日常可用**企业微信的开源方案。企业微信官方没有 Linux 客户端，本方案用**腾讯官方 Windows 安装包 + Flatpak Bottles（Soda 11 / Wine 11）**运行，并用一组本地兼容性配置解决 Wine 下的字体回退栈溢出与 CEF 运行环境问题。**不依赖虚拟机，不修改任何网络协议或登录逻辑。**

> 非官方、非腾讯/CodeWeavers 项目。本仓库**不包含也不分发**企业微信安装包、`libcef.dll`、任何字体文件、崩溃转储或日志；仅提供脚本与文档，供个人在自有 Linux 设备上做本地运行环境配置。企业微信、Windows 字体等请自行从官方渠道获取并遵守其许可。

## 方案一句话

**下载腾讯官方 Windows 版企业微信安装包 → 在 Flatpak Bottles 里建一个 Soda 11（Wine 11）win64 瓶子并安装 → 运行本仓库的一键脚本补齐字体、处理 CEF 兼容问题、设置启动参数 → 从 Bottles GUI 启动即可正常登录使用。**

完整流程只有四步：

| 步骤 | 做什么 | 对应命令 / 脚本 |
| --- | --- | --- |
| 1 | 安装 Flatpak Bottles 与 Soda 11 runner | `flatpak install ...`（见下文） |
| 2 | 新建瓶子，用官方安装包装企业微信 | `bottles-cli new` + GUI 安装 |
| 3 | 一键应用本地兼容配置（全部先备份） | `scripts/apply_all.sh` |
| 4 | 从 Bottles GUI 启动并验证 | 手动点 `WXWork` |

本仓库的重点不只是那几个兼容性脚本，而是**这套能在 Ubuntu 上稳定跑企业微信的完整、可复现、可回滚的流程**；脚本只是把踩过的坑固化下来，方便别人一键复现。

## 实测环境

已在以下组合实测通过（`WXWorkWeb` 首次渲染不再栈溢出，主窗口与各子进程稳定运行）：

| 项目 | 已验证版本 |
| --- | --- |
| 系统 | Ubuntu 26.04 x86_64，X11/Wayland 桌面 |
| Bottles | Flatpak `com.usebottles.bottles` 67.12 |
| Runner | `soda-11.0-10`（Wine 11） |
| 企业微信 | `5.0.16.6016`（Windows x64 安装包） |
| 瓶子 | win64，`application`，`Windows: win10` |

其他 Ubuntu/Debian 版本、企业微信版本或 Wine runner 可能适用，但需要重新核对 `libcef.dll` 兼容性处理是否匹配与字体注册行为。

## 常见问题（本方案解决什么）

1. 启动后约 20–30 秒（WebContents 创建、首个页面渲染文字时），`WXWorkWeb` 崩溃退出，Bugly 在瓶子里每 7–9 秒生成一个约 230 MB 的 `.dmp`，快速涨满磁盘（详见 [docs/root-cause.md](docs/root-cause.md)）。
2. 崩溃异常码始终为 `0xc00000fd`（`STATUS_STACK_OVERFLOW`）；命中指令会随环境变化（`libcef.dll+0x3d14d` / `ntdll.dll+0x37610` / `ucrtbase.dll+0x8a0cb`），但都是同一个 8 MB 栈被递归耗尽。
3. 另外还有一个 CEF 107 在 Wine 下的 `VirtualProtect` 运行环境差异（`INT3`），会导致页面白屏/循环崩溃，需要单独对 `libcef.dll` 做 6 字节兼容性处理。

## 根因摘要（为什么需要这些兼容处理）

有两个独立问题叠加：

1. **CEF 运行环境差异**：CEF 107 要求 `VirtualProtect` 返回旧保护属性为 `PAGE_READWRITE(4)`，Wine 对映像映射返回 `PAGE_WRITECOPY(2)`，触发断言。把对应条件跳转（6 字节）改为空操作以跳过该断言，保留失败分支即可。
2. **DWrite 回退死循环（栈溢出主因）**：
   - Wine 11 的 DirectWrite 系统字体集合**只读** `HKLM\Software\Microsoft\Windows NT\CurrentVersion\Fonts`（`system.reg`）的条目；其中 `Tahoma (TrueType)` 使用**相对文件名** `tahoma.ttf`，DWrite 会在**瓶子的** `drive_c/windows/Fonts/` 里找它。
   - Bottles 新瓶子默认只装了 Arial / Times / Courier，瓶子 Fonts 目录里没有 `tahoma.ttf` / `tahomabd.ttf`；于是 DWrite 的字体集合里根本没有 Tahoma 族。
   - 页面渲染到某个字符时，Chromium 回退先带 `base=Tahoma`、再带 `base=sans` 调 `IDWriteFontFallback::MapCharacters`；Wine 的回退表又把字符映射回 `Tahoma`，但创建 Tahoma 字体失败返回空字体。Chromium 反复重试，每一层递归吃掉 `0x530` 字节栈，6302 层后耗尽 `WXWorkWeb.exe` 的 8 MB 栈保留，触发 `STATUS_STACK_OVERFLOW`。
   - 我们在 `WINEDEBUG=+dwrite,+seh` 日志里直接看到了 6302 次完全相同的 `MapCharacters(Tahoma) -> MapCharacters(sans)` 循环。

## 完整安装步骤

### 0. 前置：安装 Flatpak Bottles 与 Soda 11 runner

```bash
flatpak install -y --user flathub com.usebottles.bottles
```

首次使用 Bottles 时，需要在 Bottles 界面里确认已安装 `soda-11.0-10` runner（或通过你已有的 Bottles 组件管理方式安装）。确认目录存在：

```bash
ls ~/.var/app/com.usebottles.bottles/data/bottles/runners/
```

### 1. 创建瓶子并安装企业微信

从腾讯官方站点下载 Windows 版企业微信安装包（已验证 `WeCom_5.0.16.6016.exe`，请勿使用第三方来源）。

创建 win64 应用瓶子（也可在 Bottles GUI 中新建，名字设为 `企业微信` 以匹配默认脚本路径）：

```bash
flatpak run --command=bottles-cli com.usebottles.bottles new \
  --bottle-name "企业微信" --environment application --arch win64 \
  --runner soda-11.0-10
```

然后在 Bottles GUI 中进入该瓶子，用 **Run Executable…** 选择下载好的 `WeCom_5.0.16.6016.exe` 完成安装。安装完成后先**完全关闭 Bottles 窗口**再执行后面的脚本。

### 2. 补齐依赖

```bash
sudo apt install -y python3-fonttools fonts-dejavu-core fonts-noto-cjk
# 可选：符号字体（如果源里有）
sudo apt install -y fonts-noto-core || true
```

> 如果 DejaVu 不在 `/usr/share/fonts/truetype/dejavu/`，请改传 `--tahoma-source`；如你合法拥有 Windows 字体，推荐直接复制你本机 Windows 的 `tahoma.ttf` / `tahomabd.ttf`：
> `python3 scripts/fix_tahoma_font.py --tahoma-source /path/to/tahoma.ttf --tahoma-bold-source /path/to/tahomabd.ttf`

### 3. 应用兼容配置（可在克隆仓库目录运行）

```bash
git clone https://github.com/chimingxu126/wecom-on-ubuntu.git
cd wecom-on-ubuntu

# 一键跑完 4 步（字体替换、libcef 兼容处理、字体注册、启动参数）
BOTTLE_DIR="$HOME/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信" \
  scripts/apply_all.sh
```

或分步执行：

```bash
export BOTTLE_DIR="$HOME/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信"

# 3.1 用本地生成的 Tahoma 族替换缺失字体（默认用 DejaVu Sans 改名生成）
python3 scripts/fix_tahoma_font.py --bottle-dir "$BOTTLE_DIR"

# 3.2 对 libcef.dll 做兼容处理（必须恰好匹配一次，否则拒绝修改）
scripts/patch_wecom_cef.sh

# 3.3 复制系统 Noto CJK 字体进瓶子并写入 Wine DWrite 字体注册表
python3 scripts/register_fonts.py --bottle-dir "$BOTTLE_DIR"

# 3.4 给 WXWork.exe 设置启动参数
#     --disable-gpu --disable-gpu-sandbox --no-sandbox
python3 scripts/configure_launch_args.py --bottle-dir "$BOTTLE_DIR"
```

说明：

- `fix_tahoma_font.py` 会同时备份并替换：
  - 瓶子的 `drive_c/windows/Fonts/tahoma.ttf` / `tahomabd.ttf`（**DWrite 实际读取的位置，关键**）；
  - runner 的 `share/wine/fonts/tahoma*.ttf`（可选，加 `--no-runner` 跳过）。
- 想显示更完整的中文字体（微软雅黑/宋体/Segoe UI）：把你**合法拥有**的 Windows 字体文件复制到瓶子的 `drive_c/windows/Fonts/`（例如 `msyh.ttc`、`msyhbd.ttc`、`simsun.ttc`、`segoeui*.ttf`），然后重新运行 `register_fonts.py` 注册即可。仓库不提供这些字体文件。
- 如果 `patch_wecom_cef.sh` 报 “unexpected match count”，说明你的企业微信版本 `libcef.dll` 与已验证版本结构不同，**不要暴力改字节**，请停止并提交 issue 附版本号。

### 4. 启动验证

重新打开 Bottles → 进入 `企业微信` 瓶子 → 点击 `WXWork` 启动。

- 验证：约 20–30 秒后应出现登录窗口；`ps` 中可以看到 `WXWork.exe`、`WXWorkWeb.exe` 的 `MainThread`/`CrRendererMain`/`CrGpuMain` 等进程持续存活；`Bugly/reports/` 没有新增 `.dmp`。
- 资源参考：稳定后整个 Bottles scope 约 **3.0–3.7 GB 内存**（含 Wine、CEF、WeMail、Flutter 插件等）；8 GB 机器建议按 [docs/runtime-stability.md](docs/runtime-stability.md) 扩 Swap 并禁用自动更新，否则可能被 `systemd-oomd` 杀掉。
- 若崩溃循环：先运行 `python3 scripts/clean_crash_dumps.py --bottle-dir "$BOTTLE_DIR"` 清掉大转储，避免占满磁盘。

## 运行期稳定性（强烈建议阅读）

能启动之后，还有一组**运行期**问题在内存偏小的机器上更致命——我们的实测结论是：

1. **必须禁用企业微信自动更新**：Wine 下更新器无法干净退出旧进程，会导致 5.0.16 与 5.0.76 两套 CEF 进程树并存、内存翻倍，最终被 `systemd-oomd` 一次杀掉 36+ 个进程。禁用脚本（可回滚）：
   ```bash
   python3 scripts/disable_auto_update.py --dry-run
   python3 scripts/disable_auto_update.py
   # 恢复：python3 scripts/disable_auto_update.py --restore
   ```
2. **不要启用 GPU 加速**：Flatpak 沙箱拿不到 `/dev/dri`，去掉 `--disable-gpu` 会导致 GPU 进程反复崩溃、内存泄漏。保留默认软件渲染参数。
3. **Wayland 截图黑屏**用桌面自带截图（GNOME `Print`），别用企业微信内置截图。
4. **8 GB 机器**建议把 Swap 扩到 8–10 GB 并设 `swappiness=20`。
5. 崩溃转储目录 `Log/caton_dump3/` 会写盘形成恶性循环，用 `clean_crash_dumps.py` 清理。

完整分析、命令与功能影响见 [docs/runtime-stability.md](docs/runtime-stability.md)。

## 回滚

所有脚本都会先备份到 `~/.wecom-fix/backup/`：

- 字体：`~/.wecom-fix/backup/tahoma/`
- 注册表：`~/.wecom-fix/backup/regs/`
- 瓶子配置：`~/.wecom-fix/backup/bottle/`
- `libcef.dll`：同目录下 `libcef.dll.wecom-cef-backup-<sha前16位>`，直接 `cp` 回去覆盖即可

删除整个瓶子即可完全清除本方案在企业微信侧的影响。

## 排障记录

如果需要复现本次定位，可临时在 `bottle.yml` 的 `Environment_Variables` 加 `WINEDEBUG: "+dwrite,+seh"` 抓日志（注意日志可达数百 MB、数分钟内可写 4.5M 行，记完及时关闭并删除）。详细分析过程见 [docs/root-cause.md](docs/root-cause.md)。

## 想让 AI 帮你装？

把 [AI_PROMPT.md](AI_PROMPT.md) 整篇复制给支持执行命令的 AI Agent 即可（它会先检查环境、按本仓库脚本操作、并给出验证与回滚结果）。

## 许可与声明

- 本仓库脚本与文档采用 [MIT License](LICENSE)。
- **定位**：这是帮助个人在自有 Ubuntu 设备上运行企业微信的**环境搭建与兼容性配置方案**。不修改企业微信的账号体系、授权、通信协议或任何服务端逻辑，不提供任何破解、绕过授权或规避付费的功能。
- 不包含、不分发任何腾讯、微软或其他第三方二进制与字体文件；`fix_tahoma_font.py` 只在你本机用系统自带的 DejaVu 字体生成一个本地兼容字体，或复制你自己合法拥有的字体。
- 仅做本地兼容性配置（CEF 运行环境处理 + 字体注册），**不修改网络协议、不注入凭据、不绕过登录或任何服务端逻辑**。
- 所有商标与著作权归各自权利人所有；本项目与腾讯、CodeWeavers、Wine 等项目无任何隶属、授权或背书关系。企业微信、Windows 字体等请自行从官方渠道获取并遵守其许可。
- 参考与致谢（仅思路/背景，无代码拷贝关系）：[WeComWine](https://github.com/loveyu/WeComWine) 的相关思路、Wine 的 DWrite 实现、Chromium Blink 字体回退代码、DejaVu 字体。
