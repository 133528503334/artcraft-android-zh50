# SoundCraft 适配（zh50）

- 上游：`storytold/soundcraft` @ `3e19ffd35aa3`（v0.21.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/soundcraft-android`
  crate（`android_main.rs`），照桌面/浏览器壳的帧 plumbing 建
  `SoundApp`（demo session、Services 默认、无音频 player 启动，
  同上游 `--no-audio`）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（无浏览器 API；
    顺带让 fonts.rs 把上游给 Web 版打包的 Noto Sans SC 子集也嵌进
    安卓）、craft update/automation/control 依赖 gate、插件宿主
    x11rb 表 gate、缩放下限 0.75→0.5、安装安卓 crate。
  - `build.sh`：克隆钉版 → 打补丁 → cargo-ndk 编 arm64 `.so` →
    无 Gradle 打包签名 APK。无额外字体/目录下载。
- 中文：上游 zh-Hans 目录已编译进 ui-egui（约 1383 条），字体用上游
  仓库内 `assets/fonts/NotoSansSC-SoundCraftSubset.ttf`（OFL 子集，
  Web 版同款），入口强制简体中文。三者中中文路径最自包含。
- 界面 50%：UiState/ExtraState 默认 + 入口设 `ui_scale = 0.5`，
  补丁把 clamp/slider 下限放宽到 0.5。
- 试点限制：无文件选择器（Services 默认空实现），后续做 SAF；
  启动无音频输出（cpal 安卓路径未验，app 内 reopen 可能尝试创建
  player）；插件宿主（vst3/clap/au）安卓编译未验。
- 状态：未编译、未真机验证（插件宿主、cpal、启动、50%、中文、
  虚拟键盘、返回确认都待 CI + 真机）。
