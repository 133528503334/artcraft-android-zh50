# FilmCraft 适配（zh50）

- 上游：`storytold/filmcraft` @ `b2853f13f27f`（v0.21.1 标签），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/filmcraft-android`
  crate（`android_main.rs`），照桌面/浏览器壳构造 `FilmcraftApp`：
  应用私有目录里 `Session::default()`（FsServices）+ 自动保存/崩溃
  恢复日志（桌面 `start_autosave`）、按偏好打开启动项目（默认 demo
  项目，同桌面/Web）、craft runtime headless（Web 壳的
  `install_headless`）、wgpu 时挂 GPU 合成器。桌面 app crate 是
  rfd/arboard/cpal/sys-locale/open/muda/zbus 与 eframe wayland/x11
  的唯一所在，整体绕开。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（78 处，即上游
    Web 版验证过的配置：无 updater/桌面 framework 窗口服务，帧/
    示波器/波形任务协作式 pump 而非 worker 线程，无 play-ahead 音频
    线程、无媒体文件监视、无系统字体扫描；引擎与编解码 crate 不扩，
    走原生路径）。两处例外恢复 wasm-only：崩溃日志写入（安卓有真实
    文件系统，日志落应用私有目录）与 Export Frame 默认目录。
    桌面依赖 gate（eframe accesskit/clipboard 移到 not-android 表、
    craft-update 的 not-wasm 表扩到 android、rustix unix 表排除
    android）、中文/50% 默认、缩放选项补 50、on_exit glow 签名
    （仅 android）、安装安卓 crate。引擎 `whisper`/`neural-voices`
    特性不开（上游默认关、Web 版亦关），不编 candle/ureq 栈。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-fonts（上游钉版
    `b076417b`，同其他 zh50 构建）设 `CRAFT_FONTS_DIR` +
    `CRAFT_FONTS_REQUIRED=1` 并断言 manifest 含 Noto Sans CJK SC →
    cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。原版图标经
    `scripts/prepare-icon.py filmcraft` 原样放入
    （`assets/app-icon/hicolor/512x512/apps/ai.storyteller.filmcraft.png`，
    512×512，164182 B，字节不变）。
- 中文：上游仓库内 `crates/ui-egui/src/i18n/zh-cn.tsv`（注意代码是
  `zh-cn` 不是 `zh-hans`；3780 行、3754 条已译，为各语言目录中最全，
  缺译回退英文）已编译进 ui-egui；Hans 字体 Noto Sans CJK SC 由
  `crates/text/build.rs` 从 craft-fonts 构建输入内嵌（原生目标全量
  内嵌，上游正式版同路；无此字体 `apply_prefs` 会静默回退英文，
  故 REQUIRED=1）。入口强制简体中文（偏好默认 + 加载后强制）。
- 界面 50%：上游 `UI_SCALES` 选项下限 75%，补丁补入 `("50", "50%")`；
  偏好默认 + 入口强制 `ui_scale = "50"`，经上游
  `apply_ui_scale` 以 `set_zoom_factor(0.5 / native)` 生效。
- 试点限制：无文件选择器（hooks 全空，后续做 SAF）、无音频输出
  （cpal 仅桌面 app，播放静音走墙钟）、无硬件解码
  （`filmcraft-platform` 仅桌面，纯 Rust craft-video/craft-audio
  编解码）、无 Whisper/神经语音、无控制通道与更新检查；帧渲染
  协作式 pump（同 Web 版），性能待真机评估；自动保存文件名用 UTC
  （未接本地时区）。
- 状态：静态验证通过（钉版克隆打补丁、TOML 解析、cfg 排查），
  未编译、未真机验证（craft-* 依赖、编解码 crate、wgpu Vulkan/
  glow GLES、启动、50%、中文、虚拟键盘、返回确认都待 CI + 真机）。
