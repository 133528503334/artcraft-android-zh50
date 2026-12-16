# GridCraft 适配（zh50）

- 上游：`storytold/gridcraft` @ `9409474bd830`（v0.20.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/gridcraft-android`
  crate（`android_main.rs`），照浏览器壳的构造方式建 `SheetApp`，
  打开示例工作簿。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（i18n/clock 保留
    原生路径）、桌面依赖剔除、`INTERFACE_SCALE_MIN` 75→50、安装安卓 crate。
  - `build.sh`：克隆钉版 → 打补丁 → cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游 ui-egui 内置简体中文表（`Language::Zh`），入口强制中文；
  craft-i18n 另有 gridcraft.tsv 可后续叠加。CJK 字体靠系统字体，真机待验，
  若豆腐块则嵌入 Noto Sans SC 子集。
- 界面 50%：入口强制 `interface_scale = 50`，补丁把下限放宽到 50。
  2026-12-16 用户更正：Grid 保持 50%，只有 Pdf/Word 改 100%；此前
  Grid 的 100% 构建未发布/未安装，用户仍在已发布的 50% 版，故无需
  迁移标记逻辑，中文仍强制 `Language::Zh`。
- 试点限制：无文件选择器/下载/打印（Services 默认空实现），后续做 SAF。
- 状态：未编译、未真机验证。
