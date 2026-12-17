# VectorCraft 适配（zh50）

- 上游：`storytold/vectorcraft` @ `c390b247d77e`（v0.25.3 标签），MIT OR Apache-2.0。
- 工具链：上游 `rust-version = "1.95"`（无 rust-toolchain 文件，上游 CI 亦用
  1.95），与 workflow 现有 1.95.0 pin 一致，**无需 per-app 工具链调整**
  （survey 里 vector/photo 需 1.100 的说法在 v0.25.3 标签上不成立；
  apply_patch.py 对 rust-version 做了断言，上游若升版会先在这里失败）。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库（ui-egui 无 eframe 依赖），安卓入口是新建的
  `apps/vectorcraft-android` crate（`android_main.rs`），照 Web 壳构造
  （craft embed install、界面字体栈、framework host）+ 桌面壳的 settings
  store（放应用私有目录，工作区/偏好持久化）、Services 默认（无文件选择器、
  无系统剪贴板，复制留在应用内）。引擎 `bundled-fonts` + `heif` 特性同
  上游两个 app。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（230 处，即上游
    Web 版验证过的配置：无 updater/agents/语言包安装/文件夹选择器），
    其中 ui_fonts/i18n 两处改回原生分支（Android 走内嵌 craft 字体 +
    系统字体回退，不引用 wasm 专属的 SERVED_FONTS）；craft
    dialogs/update/agents 依赖 gate、web-time 扩到 android（状态栏 UTC
    时钟）、默认中文 + 65%、75% 缩放下限三处（clamp/滑杆/偏好命令范围）
    扩到 50%、安装安卓 crate。引擎及以下不扩 cfg，走原生路径。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-fonts（上游 release.yml
    钉版 `16bbfc3d`）设 `CRAFT_FONTS_DIR` + `CRAFT_FONTS_REQUIRED=1` →
    cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。原版图标经
    `scripts/prepare-icon.py vectorcraft` 原样放入
    （`assets/app-icon/hicolor/512x512/apps/ai.storyteller.vectorcraft.png`）。
- 中文：上游仓库内 `crates/ui-egui/src/i18n/zh-hans.tsv`（10783 条，为各
  语言目录中最大）已由 ui-egui 的 build.rs 编译进 ui-egui，缺译回退英文；
  Hans 字体 Noto Sans CJK SC 由 text 的 build.rs 从 craft-fonts 构建输入
  内嵌（原生目标全量内嵌，上游正式版同路），入口强制简体中文。
- 界面 65%（2026-12-17 真机反馈）：引擎偏好 `ui_scaling` 安卓默认 0.65；
  入口一次性迁移（marker `ui-scale-default-65.v1`）只把旧版强制的 50%
  重置为 65%，之后用户自选持久化；75% 下限已扩到 50%（滑杆步进 0.05，
  0.65 在范围内）。
- 试点限制：无文件选择器/系统剪贴板/下载（Services 默认空实现），后续做
  SAF；语言包安装、agents、更新检查按 Web 配置关闭；状态栏时钟显示 UTC
  （同 Web 版）。
- 状态：未编译、未真机验证（craft facade 特性在 Android 上的 gating、
  platform-clipboard/font-catalog-system、引擎 getrandom/keyring-core、
  heic-rs、wgpu Vulkan、启动、65%、中文、虚拟键盘、返回确认都待
  CI + 真机）。
