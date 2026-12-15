# EffectCraft 适配（zh50）

- 上游：`storytold/effectcraft` @ `40a9e70bf3cf`（v0.26.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/effectcraft-android`
  crate（`android_main.rs`），照桌面壳的 session 接线建 `EffectcraftApp`
  （host session、配置目录、设置、启动脚本、崩溃恢复、demo 项目）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（agents/update/
    系统字体探测一并 gate）、桌面依赖 gate（craft
    update/automation/control、eframe accesskit/clipboard、engine 的
    sam2/candle、host 的 helper 子进程与插件 wasm）、中文补译注入、
    属性名/组名/Popup 选项绘制走 `tr()`、缩放下限 75→50、嵌入 CJK
    字体注册、安装安卓 crate。
  - `build.sh`：克隆钉版 → 打补丁 → 从钉版 storytold/craft-fonts
    暂存 LXGW WenKai Lite 汉字字体 → cargo-ndk 编 arm64 `.so` →
    无 Gradle 打包签名 APK，原上游图标不变
    （`scripts/prepare-icon.py effectcraft`）。
- 中文：上游 zh-hans 已有菜单 635/635、效果名 308/308 + 类别 21、
  面板 1087 条；`i18n/zh-hans-extra.tsv` 是我们补译的 2654 条
  （面板缺失 214、效果参数名 1506、参数组名 131、Popup 选项 803），
  注入面板目录后目录口径 100%。入口强制简体中文，字体为嵌入的
  LXGW WenKai Lite（OFL-1.1，同其他 zh50 构建）。
- 界面 50%：prefs 默认 + 入口强制 `ui_scale = 50`，补丁把
  clamp/设置滑杆下限 75 放宽到 50。
- 试点限制：无文件选择器（后续做 SAF）、无音频输出（cpal 仅桌面）、
  无 SAM2 模型（candle 不编安卓，注册表模型仍可用）、无外部 helper
  与 wasm 插件；每次启动打开 demo 项目（无恢复时）。
- 状态：未编译、未真机验证（craft-* 依赖、编解码、boa、wgpu
  Vulkan、50%、中文、虚拟键盘、返回确认都待 CI + 真机）。
