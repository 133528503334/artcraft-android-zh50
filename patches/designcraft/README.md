# DesignCraft 适配（zh50）

- 上游：`storytold/designcraft` @ `5501b6827fc9`（v0.22.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/designcraft-android`
  crate（`android_main.rs`），照浏览器壳的构造方式建 `DesignApp`。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android、桌面依赖 gate、
    安装安卓 crate。
  - `build.sh`：克隆钉版 → 打补丁 → cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游 ui-egui 内置简体中文表（code `zh`），入口强制中文；
  craft-i18n 另有 designcraft.tsv 可后续叠加补全。CJK 字体真机待验。
- 界面 50%：入口设 `ui_scale = 0.5`（上游 clamp 下限本就是 0.5）。
- 试点限制：无文件选择器/下载（Services 默认空实现），后续做 SAF。
- 状态：未编译、未真机验证（craft-* 依赖在安卓上、启动、50%、中文
  字体、虚拟键盘、返回确认都待 CI + 真机）。
