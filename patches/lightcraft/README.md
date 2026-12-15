# LightCraft 适配（zh50）

- 上游：`storytold/lightcraft` @ `4ddea79fae78`（v0.23.0 标签），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库（ui-egui 无 eframe 依赖），安卓入口是新建的
  `apps/lightcraft-android` crate（`android_main.rs`），照桌面/浏览器壳
  构造 `LightcraftApp`：应用私有目录里建资料库（首次播种上游程序化
  demo 照片，同桌面版）、Services 默认（无文件选择器）、ui.json 持久化。
  引擎 `sam`/`denoise` 特性不开（同上游 Web 版），不编 candle/faer ML 栈。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（225 处，即上游
    Web 版验证过的配置：无 updater/agents/桌面系统字体回退，渲染等
    任务内联执行）、craft update/automation 依赖 gate、默认中文、
    XWayland 探针 gate、安装安卓 crate。引擎不扩 cfg，走原生路径。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-fonts（上游钉版
    `b076417b`）设 `CRAFT_FONTS_DIR` + `CRAFT_FONTS_REQUIRED=1` →
    cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。原版图标经
    `scripts/prepare-icon.py lightcraft` 原样放入。
- 中文：上游仓库内 `crates/ui-egui/locales/zh-hans.json`（2534 条）+
  `zh-hans-formats.json`（338 条）已编译进 ui-egui，缺译回退英文；
  Hans 字体 Noto Sans CJK SC 由 engine 的 build.rs 从 craft-fonts
  构建输入内嵌（原生目标全量内嵌，上游正式版同路），入口强制简体中文。
- 界面 50%：上游无界面缩放偏好，入口强制 egui zoom 0.5 并每帧重申
  （上游无逐帧重置点）。
- 试点限制：无文件选择器（Services 默认空实现），后续做 SAF；
  ui-egui 按 Web 配置运行，渲染/导入任务内联、性能待真机评估；
  AI 掩版（SAM）与 AI 降噪不开；ui.json 仅退出时保存。
- 状态：未编译、未真机验证（craft facade、craft-sqlite/fetch/faces
  原生依赖、codecs AVIF/JXL、wgpu Vulkan、启动、50%、中文、
  虚拟键盘、返回确认都待 CI + 真机）。
