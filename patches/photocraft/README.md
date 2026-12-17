# PhotoCraft 适配（zh50）

- 上游：`storytold/photocraft` @ `3d66f4ef4448`（v0.24.6 标签），MIT OR Apache-2.0。
- 工具链：上游 `rust-version = "1.95"`（MSRV），与 workflow 现有 1.95.0 pin
  一致；survey 里 1.100 是上游 `rust-toolchain.toml` 的 channel pin（上游 CI
  用），不是 MSRV。build.sh 用 `RUSTUP_TOOLCHAIN=1.95.0` 覆盖它（该工具链
  才装了 Android target），apply_patch.py 对 rust-version 做了断言；若
  craft-libs 依赖实际需要更高版本，CI 会在这里先暴露，需改 workflow pin。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/photocraft-android` crate
  （`android_main.rs`），照浏览器壳构造 `PhotocraftApp`
  （setup_context + with_context、pro 主题、wgpu 画布），Services 走
  Web 形态但落到应用私有目录（preferences.json 持久化、保存/导出写
  `files/`、Open 无选择器答 Cancel）。桌面 host 接线（monitor profiles、
  打印门户、preset store、agents/control、数位板、更新检查）不复用；
  craft-tablet 本就只是桌面 app 依赖，不进本构建；HEIF 保持关（上游
  opt-in，Web 默认亦关）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（约 500 处，即上游
    Web 版验证过的配置：无 dialogs/update/agents/trash、无 control、
    偏好走 load/save_prefs）、craft 桌面依赖 gate、eframe 去 accesskit
    （保留 clipboard）、on_exit glow 签名（安卓 crate 开 eframe glow
    做 GLES 回退，特性统一后 trait 多一个 glow context 参数，上游
    wgpu-only 的两个 impl + 转发调用与入口一并改）、UiScale 新增 P50
    档（上游下限 75%）+ 安卓默认
    中文/200%、unsafe forbid→deny、安装安卓 crate。引擎及以下不扩 cfg，
    走原生路径（文件系统、rayon、插件线程）。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-i18n（上游
    `craft-i18n.rev` = `e56d2624`）与 craft-fonts（上游 release.yml 钉版
    `cc9269cd`）设 `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` + `*_REQUIRED=1`，
    并断言 zh-hans 目录存在 → cargo-ndk 编 arm64 `.so` → 无 Gradle
    打包签名 APK。原版图标经 `scripts/prepare-icon.py photocraft`
    原样放入（`assets/app-icon/hicolor/512x512/apps/ai.storyteller.photocraft.png`，
    512×512，字节不变）。
- 中文：craft-i18n 的 zh-hans 目录（photocraft.tsv 约 2630 行 + common
  约 1286 行，钉版 rev）构建时嵌入 ui-egui，上游 i18n 表标注 zh-hans
  `complete_menus: true`，缺译回退英文；Hans 字体由 crates/text 的
  build.rs 从 craft-fonts 全量内嵌（原生目标同路，APK 偏大），入口强制
  `zh-hans`。
- 界面 200%（2026-12-17 真机反馈，先 100% 后改 200%）：安卓默认上游
  `P200` 档（上游自带 200/250/300 档）；我们新增的 `P50 = "50"` 档
  保留可选。入口一次性迁移（marker `ui-scale-default-200.v2`）只把
  旧版强制的 50%/100% 重置为 200%，之后用户自选持久化。
- 试点限制：无文件选择器（Open/Folder 答 Cancel，后续做 SAF），保存/
  导出只落应用私有 `files/`；无系统剪贴板图片、无数位板、无打印、
  无 agents/更新检查；glow 为我们加的 GLES 回退（上游只有 wgpu），
  回退时画布走 CPU 合成。
- 状态：首轮 CI（run 49675255422）补丁应用成功（扩 cfg 452 处）、
  1.95 工具链与 zh-hans 目录断言通过，依赖与 engine/io/gpu 等
  编到 ui-egui 时因 on_exit glow 签名失败（E0050×2 + E0061），
  已在本地修复待重跑；安卓 crate 本身尚未编到。未真机验证
  （wgpu Vulkan、启动、200%、中文、虚拟键盘、返回确认都待
  CI + 真机）。
