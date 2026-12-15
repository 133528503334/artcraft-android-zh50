# FigCraft 适配（zh50）

- 上游：`storytold/figcraft` @ `1acfa46d4e37`（v0.20.0，2026-12-16
  HEAD，workspace version 0.20.0；survey rev `b95e19bd` 与 tag
  v0.20.0 `7caa0f2a` 均早于此，钉此 rev 使补丁锚点与核查一致），
  MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方
  移植代码。上游已拆 engine/UI 库，安卓入口是新建的
  `apps/figcraft-android` crate（`android_main.rs`），照浏览器壳的
  构造方式建 `FigApp`（framework headless install、guarded
  background tick、close path；Services 默认空实现 + 系统语言钉
  zh-Hans；新文档 session，无 collab-net 实时协作）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（三个
    worker 线程文件保留原生路径；app.rs 浏览器强制 100% 缩放的
    一处还原，安卓走 prefs）、craft update/agent/automation/
    control 依赖 gate、缩放下限 0.75→0.5、text/build.rs 安卓走
    Web 版字体预算目录、fontdb 扫 `/system/fonts`、安装安卓 crate。
    下层 crate（engine/format/render/text/plugin）保留原生路径
    （纯 Rust codec、rayon、wasmi）；rfd/arboard/webbrowser/
    accesskit/x11/wayland 只在桌面 app crate，入口绕开它，
    安卓 crate 不启用 accesskit（NativeActivity 不兼容）。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-fonts（上游钉版
    `24784f15`）并设 `CRAFT_FONTS_DIR` + `CRAFT_FONTS_REQUIRED=1`
    + `FIGCRAFT_EMBED_CJK=1` → cargo-ndk 编 arm64 `.so` →
    无 Gradle 打包签名 APK。原版图标经 `scripts/prepare-icon.py
    figcraft` 原样放入。
- 中文：上游 `crates/ui-egui/locales/zh-Hans.toml`（3271 行，
  2216/2352 = 94.2%，draft 待母语审校）构建时烘进 ui-egui；
  字体嵌 craft-fonts 的 Noto Sans CJK SC（Web 版同款路线，
  约 +16 MB），另扫设备 `/system/fonts`。入口强制 `zh-Hans`。
- 界面 50%：Prefs 默认 + 入口强制 `ui_scale = 0.5`，补丁把
  `UI_SCALE_MIN` 与可选尺寸下限放宽到 0.5。
- 试点限制：无文件选择器/下载/剪贴板服务（Services 默认空实现），
  后续做 SAF；无实时协作/发布（未装 collab-net）；插件 UI 按
  Web 版关闭；prefs/session 不持久化（restore 按 Web 版跳过）；
  运动时间线无声（cpal 仅 Win/Mac）。
- 状态：未编译、未真机验证（craft-ui/host/window 运行时、engine
  原生 codec/font-store/ureq、wasmi、启动、50%、中文、虚拟键盘、
  返回确认都待 CI + 真机）。
