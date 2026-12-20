# 一键提示词：在 Ubuntu 上安装企业微信（WeCom）完整方案

> 把下面整段内容发给支持执行命令/操作桌面的 AI Agent，它就能从零把企业微信装到你的 Ubuntu 上并调通——**这不是一个补丁脚本，而是一整套"在 Ubuntu 上日常使用企业微信"的安装方案**：装 Bottles 与 Wine runner → 建 Windows 瓶子 → 用腾讯官方安装包装企业微信 → 处理字体与 CEF 兼容问题 → 启动验证并交付回滚方法。
>
> 它应当先读仓库里的 README 与脚本，不要凭空改系统文件；所有修改前必须备份并给出回滚方法。

```text
你是一名精通 Linux 桌面、Flatpak 与 Wine 的部署工程师。请在当前 Ubuntu/Debian Linux 机器上，用 Flatpak Bottles + Soda 11.0 runner 完成"在 Ubuntu 上使用企业微信"的完整部署：从零安装企业微信、让它正常显示登录窗口、稳定收发消息、不再崩溃，并在最后交付一份可回滚的说明。

【第一步：获取修复仓库与上下文】
1. 把 https://github.com/chimingxu126/wecom-on-ubuntu 克隆到当前工作目录（例如 ~/wecom-on-ubuntu），完整阅读 README.md、docs/root-cause.md、docs/runtime-stability.md 以及 scripts/ 下所有脚本后再动手。
2. 该仓库只含脚本和文档，不含企业微信安装包、字体或其他二进制文件。不要从第三方网站下载企业微信；只能使用腾讯官方 Windows 安装包（优先 5.0.16.6016 版本），或让用户提供本地已下载的安装包路径。如果用户没有提供安装包，先向用户确认是否允许从 work.weixin.qq.com 官方页面下载并等待用户确认。

【目标环境（已验证组合）】
- Ubuntu 26.04 x86_64（其他现代 Ubuntu/Debian 桌面可尝试）
- Flatpak com.usebottles.bottles（67.x）
- Bottles runner: soda-11.0-10（Wine 11）
- 企业微信 5.0.16.6016（Windows x64）
- 瓶子名：企业微信；win64；environment=application；Windows 版本保持 win10，不要改成 win81/win7

【约束与安全】
- 修改任何文件前先备份；不要删除用户已有数据；不要动与任务无关的服务（如其他 Bottles 瓶子、个人文件）。
- 不要上传/外传安装包、字体、崩溃转储或注册表；不要向公开网络推送内容。
- 不修改企业微信的账号体系、授权、通信协议或任何服务端逻辑；不提供破解、绕过授权或规避付费功能；只做本地运行环境兼容性配置。
- 不分发、不上传、不代下载任何企业微信二进制、腾讯文件或微软字体；安装包一律由用户从腾讯官方渠道自行获取。
- 脚本对 libcef.dll 的兼容处理要求精确唯一匹配；若脚本报告匹配数异常，立即停止并报告版本信息，不要手改字节。
- 如果企业微信正在运行或 Bottles 正在运行，先提醒用户关闭对应程序再改瓶子文件/注册表。

【执行步骤】
1. 检查环境与现状：
   - 确认 Linux x86_64、已安装 flatpak、Bottles 已安装；检查是否已存在名为“企业微信”的瓶子、是否已有 WXWork 安装目录、是否存在 ~/.var/app/com.usebottles.bottles/data/bottles/runners/soda-11.0-10。若已有残留，先向用户报告并备份，不要直接覆盖。
2. 安装 Flatpak Bottles（如未安装）：
   flatpak install -y --user flathub com.usebottles.bottles
   若 soda-11.0-10 runner 未安装，通过 Bottles GUI 的组件/runner 管理下载安装（或使用当前 Bottles 版本支持的 CLI/官方组件渠道），安装后确认 runners/soda-11.0-10 目录存在。
3. 创建瓶子（Bottles 未打开时）：
   flatpak run --command=bottles-cli com.usebottles.bottles new --bottle-name "企业微信" --environment application --arch win64 --runner soda-11.0-10
   如果 CLI 失败，则回退到 Bottles GUI 手动创建同等配置的瓶子，并告知用户具体点击步骤。
4. 安装企业微信：
   让用户提供 WeCom_5.0.16.6016.exe（或官方下载路径）。在 Bottles GUI 中对“企业微信”瓶子使用 Run Executable… 运行安装包并完成安装（若支持静默安装也可用 CLI，但需先向用户说明命令）。确认安装目录出现 drive_c/Program Files (x86)/WXWork/5.0.16.6016/compatible_web/libcef.dll。
   安装完成后完全关闭 Bottles。
5. 安装脚本依赖：
   sudo apt install -y python3-fonttools fonts-dejavu-core fonts-noto-cjk
   可选：fonts-noto-core（NotoSansSymbols2）。若用户有合法 Windows 字体（tahoma.ttf/tahomabd.ttf/msyh.ttc/simsun.ttc/segoeui*.ttf），请说明这是可选的更优字体来源，但不要要求用户侵权下载。
6. 应用仓库脚本（设置 BOTTLE_DIR 为实际瓶子路径，默认为 ~/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信）：
   - python3 scripts/fix_tahoma_font.py --bottle-dir "$BOTTLE_DIR"
     （若用户提供了合法 Windows tahoma.ttf/tahomabd.ttf，则追加 --tahoma-source 和 --tahoma-bold-source）
   - bash scripts/patch_wecom_cef.sh
   - python3 scripts/register_fonts.py --bottle-dir "$BOTTLE_DIR"
   - python3 scripts/configure_launch_args.py --bottle-dir "$BOTTLE_DIR"
   - python3 scripts/disable_auto_update.py --dry-run --bottle-dir "$BOTTLE_DIR"（先预览）
   - python3 scripts/disable_auto_update.py --bottle-dir "$BOTTLE_DIR"（禁用应用内自动更新与崩溃上报；Wine 下必须禁用，详见 docs/runtime-stability.md）
   每步记录输出；若 fix_tahoma_font.py 缺 fontTools 或字体文件，先修复依赖再继续。
7. 启动与验证：
   - 重新打开 Bottles GUI，请用户手动点击“企业微信”瓶子里的 WXWork 启动（不要绕过用户手动启动的约定；若用户明确授权由你执行，才可用 flatpak/bottles-cli 启动）。
   - 等待 30–60 秒，检查：
     a) 进程里存在 WXWork.exe、WXWorkWeb.exe（MainThread/CrRendererMain/CrGpuMain 等）且持续存活；
     b) $BOTTLE_DIR/drive_c/users/*/AppData/Local/Temp/Tencent/WXWork/Bugly/reports 没有新增 .dmp；
     c) 用户确认出现了可用的登录窗口/二维码界面。
   - 若发生崩溃：运行 python3 scripts/clean_crash_dumps.py --bottle-dir "$BOTTLE_DIR" 清理 ~230MB/个的转储；收集崩溃摘要（异常码、EIP、是否有新转储）向用户汇报；如需调试可在 bottle.yml 的 Environment_Variables 临时加 WINEDEBUG="+dwrite,+seh"（提前告知会产生数百 MB 日志，用完删除）。
8. 运行期稳定性检查（重要）：
   - 检查物理内存与 Swap：free -h。若物理内存 ≤ 8GB 且 Swap < 8GB，向用户说明 OOM 风险并给出扩 Swap 到 8–10GB、设置 vm.swappiness=20 的可选命令（需 sudo，让用户自行执行，不要代输密码）。
   - 明确告知用户三条经验：①不要试图去掉 --disable-gpu（Flatpak 沙箱拿不到 /dev/dri，会导致 GPU 进程崩溃与内存泄漏）；②Wayland 下截图黑屏请用桌面自带截图（GNOME 按 Print），不要用企业微信内置截图；③应用内自动更新已禁用，升级请手动覆盖安装后重跑脚本。
   - 若用户遇到企业微信被系统杀死（systemd-oomd / oom-kill），重点检查是否禁用了自动更新（日志里是否同时出现两个版本号）、崩溃转储目录是否过大，并参考 docs/runtime-stability.md。
9. 交付报告：列出实际安装的版本、修改过的文件与备份位置、验证结果、已知限制（libcef 兼容处理只对匹配版本有效；资源占用约 3.0–3.7GB 内存，8GB 机器建议扩 Swap；应用内自动更新已按设计禁用，升级需手动重装；如需卸载/回滚的方法）。
```

## 备注（给使用提示词的人）

- 这套提示词的目标是"在你的 Ubuntu 上把企业微信装好、能用"，而不只是做兼容处理；AI 会按仓库文档的完整流程推进，并在每步给出验证与回滚。
- 提示词本身不包含任何企业微信文件或微软字体；安装包由你从官方渠道获取，AI 也会先征求你的同意。
- 如果只想快速修复已经装好的瓶子，可直接运行仓库里的 `scripts/apply_all.sh`，不必让 AI 重装。
- 已知限制与回滚方式见仓库 `README.md`；启动期崩溃的技术原因见 `docs/root-cause.md`；运行期（OOM/自动更新/GPU/截图/通知）的经验见 `docs/runtime-stability.md`。
- 禁用自动更新后如需恢复，运行 `python3 scripts/disable_auto_update.py --restore`。
