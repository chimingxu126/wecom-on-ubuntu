# 根因分析：Wine 11 / CEF 107 下企业微信渲染进程栈溢出

本文记录 2026-12-19 在 Ubuntu 26.04 + Flatpak Bottles 67.12 + Soda 11.0-10（Wine 11）上，企业微信 5.0.16.6016 启动后 WebContents 首次渲染文字即 `0xc00000fd` 崩溃的定位过程。文中不包含任何腾讯二进制或字体文件。

## 1. 现象与崩溃特征

- 启动约 22 秒后执行 `CreateWebContents`，渲染进程启动约 7–9 秒后崩溃；Bugly 每次写出约 227–230 MB 的 `WXWorkWeb_*.dmp`，随后进程被重启/重复启动，很快把磁盘写满。
- 异常统一为 `0xc00000fd`（`STATUS_STACK_OVERFLOW`），崩溃线程在不同次运行中 tid 不同，但总是栈底同一区域（`ESP≈0x9b1e3c` / `0x9b1d6c` / `0x9b1f04`）。
- 命中指令随环境变化：
  - 原始：`libcef.dll+0x3d14d`
  - `Windows: win81`：`ntdll.dll+0x37610`
  - 带 `WINEDEBUG` 运行：`ucrtbase.dll+0x8a0cb`
- 反汇编 `libcef.dll+0x3d110` 函数：

```asm
push ebp
mov  ebp, esp
push ebx
push edi
push esi
sub  esp, 0x384
...
mov  ecx, dword ptr [ebp-0x10]
xor  ecx, ebp
call __security_check_cookie   ; 0x3d14d，崩溃点
```

该函数栈帧 0x384 字节，关键在 epilogue 的 `call __security_check_cookie` 向 `ESP-4` 压栈时正好落在保护页上——说明进入该函数时线程栈已经接近耗尽；不是这个函数本身超栈。

## 2. 用 `WINEDEBUG=+dwrite,+seh` 抓到死循环

在 `bottle.yml` 的 `Environment_Variables` 临时加 `WINEDEBUG: "+dwrite,+seh"`，一次崩溃产生：

- 约 451 万行日志（285 MB）
- 崩溃线程 0280（tid=640）的 `dwrite` 调用统计：
  - `localizedstrings_GetString` 2,464,291 次
  - `localizedstrings_GetCount` 1,856,721 次
  - `dwritefontcollection_FindFamilyName` 37,814 次（Tahoma 25210 次，`sans` 12604 次）
  - `fontfallback_MapCharacters` **12,604 次**
  - `dwritefactory_CreateNumberSubstitution` 12,604 次（locale `zh-CN`）

按时间顺序，崩溃线程反复执行同一组调用 6302 次：

```text
FindFamilyName(Tahoma) → FindFamilyName("sans") → CreateNumberSubstitution("zh-CN")
→ MapCharacters(pos=0, len=1, base="sans", weight=400, style=0, stretch=5)
→ FindFamilyName("sans") → FindFamilyName("Tahoma") → Release
→ MapCharacters(pos=0, len=1, base="Tahoma", ...) → ...
```

日志中 `MapCharacters` 的栈地址地址每轮下降 `0x530` 字节：

```text
... 009B5E18 → 009B58E8 → 009B53B8 → 009B4E88 → 009B4958 → ...
```

`6302 × 0x530 ≈ 8.36 MB`，与 `WXWorkWeb.exe` PE 头中 `SizeOfStackReserve = 0x800000`（8 MB）正好吻合。也就是说：**Chromium 的字体回退/整形递归对同一个单字符无限重试，直到把 8 MB 栈耗尽**。

调用栈底部（Bugly 只保存了少量栈片段）能看到 `ac7564 → ac7c26/39 → ac7d75 → libcef+0x3d110` 的循环帧，栈上缓冲区里是 ASCII `"Tahoma"`。

## 3. 为什么 Tahoma 会一直失败

Wine 11 的 `dwrite`（`dlls/dwrite/font.c`、`analyzer.c`）行为：

1. 系统字体集合 `create_system_path_list` **只读取注册表** `HKLM\Software\Microsoft\Windows NT\CurrentVersion\Fonts`（在 `system.reg` 中为 `[Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts]`），不会扫描 `Fonts/` 目录。
2. 该键里的条目是相对文件名：

```ini
"Tahoma (TrueType)"="tahoma.ttf"
"Tahoma Bold (TrueType)"="tahomabd.ttf"
...
```

Wine 会把它们解析到瓶子的 `C:\windows\Fonts`，即 `drive_c/windows/Fonts/`。
3. 但 Bottles 新瓶子只安装了 `arial32`/`times32`/`courie32`，`drive_c/windows/Fonts/` 里**没有 `tahoma.ttf` / `tahomabd.ttf`**（Wine 自带的 `tahoma.ttf` 只在 runner 的 `share/wine/fonts/` 中，DWrite 看不到）。
4. 结果：`FindFamilyName("Tahoma")` 找不到；而 Wine 内置回退表（`system_fallback_config`）把 Latin/组合符/西里尔等区间的族只映射到 `Tahoma`：

```c
{ "0000-007F, 0080-00FF, 0100-017F, 0180-024F, "
  "0250-02AF, 02B0-02FF, 0300-036F", L"Tahoma" },
{ "0400-052F", L"Tahoma" },
```

`fallback_map_characters` 创建 Tahoma 失败 → 返回 `*ret_font = NULL` 且 `mapped_length=1`。Chromium 的回退流程拿到空字体后继续用 `base="sans"` 重试并递归，形成死循环。

## 4. 修复与验证

- **关键一步**：把可用的 `tahoma.ttf` / `tahomabd.ttf` 写进瓶子 `drive_c/windows/Fonts/`，让 DWrite 字体集合能加载 Tahoma 族；同时可选替换 runner 的 `share/wine/fonts/tahoma*.ttf` 让 GDI 侧也一致。
- 我们用系统自带 DejaVu Sans / DejaVu Sans Bold（`fonts-dejavu-core`）本地改内部 name 表族名为 `Tahoma` 生成这两个文件（脚本 `fix_tahoma_font.py`，不随仓库分发字体文件）；也支持传入你合法拥有的 Windows 原生 `tahoma.ttf`/`tahomabd.ttf`。
- 配合把 Noto CJK 等字体复制进瓶子 Fonts 并通过 `register_fonts.py` 注册到 `system.reg`，再给 `WXWork.exe` 加 `--disable-gpu --disable-gpu-sandbox --no-sandbox`、对 `libcef.dll` 打 6 字节 NOP 补丁（绕过 CEF 的 `VirtualProtect` 断言）。
- 结果：修复后同一台机器从 Bottles GUI 启动，`WXWork.exe`、`WXWorkWeb.exe`（MainThread / CrRendererMain / CrGpuMain / Utility）、`WeMail.exe`、`WXDrive.exe` 等全部稳定存活 10 分钟以上，无新 `.dmp` 生成，登录界面正常。

## 5. 已排除/无效的尝试

- 调整 `Windows` 版本为 `win81`：崩溃点变为 `ntdll.dll+0x37610`，但仍是同一递归栈耗尽，无效。
- 仅替换 runner 的 `share/wine/fonts/tahoma.ttf`（瓶子 Fonts 目录仍无文件）：无效——DWrite 按相对路径解析到瓶子 Fonts 目录，看不到 runner 字体。
- 仅装 Segoe UI / 微软雅黑并删 `HKCU\Software\Wine\Fonts\Replacements` 映射：无效——那些文件没有注册进 `NT\CurrentVersion\Fonts`，DWrite 根本看不到。
- 提高虚拟机内存/交换空间：无效——这是线程栈耗尽，与物理内存无关。

## 6. 适用边界

- `libcef.dll` NOP 补丁按字节模式唯一匹配，**仅对已验证的 5.0.16.6016 版本有保证**；企业微信升级后需重新核对。
- 本修复依赖 Wine 11 DWrite 从注册表构建字体集合的实现；其他 Wine 版本/runners 行为可能不同。
- DejaVu 改名的 Tahoma 覆盖绝大多数 Latin/西里尔/组合字符；若界面出现 DejaVu 也缺失的字形，理论上仍可能触发其它回退问题，此时用真正的 Windows 字体或补全 Noto 字体会更稳。
