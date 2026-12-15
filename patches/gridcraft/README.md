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
- 界面默认 100%（2026-12-16 用户反馈原强制 50% 太小）：一次性迁移——
  首次启动（新装或从 50% 版升级）时 internal data 目录无标记文件
  `.gridcraft-interface-scale-100-v1`，入口仅把 `interface_scale` 重置为
  100，应用跑起来后（首个 logic 帧）写入标记；之后不再强制缩放，用户
  后续自选比例保留，其它设置/数据一律不动。中文仍强制 `Language::Zh`。
  补丁仍把下限放宽到 50，用户可手动调小。目录名/版本号/资产名中的
  zh50 未改（发布与 catalog 另行处理）。
- 试点限制：无文件选择器/下载/打印（Services 默认空实现），后续做 SAF。
- 状态：未编译、未真机验证。
