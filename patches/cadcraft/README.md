# CADCraft 适配（zh50）

- 上游：`storytold/cadcraft` @ `8a193eabb444`（v0.22.1），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/cadcraft-android`
  crate（`android_main.rs`），照浏览器壳构造 `CadApp`
  （framework install_headless + profile/prefs 恢复 + GPU 画布），
  帧 plumbing 用桌面壳的 guarded logic/ui + close path，引擎 I/O
  hooks 两壳同款（无系统打印机、无 DWG 子进程 worker，DWG 桥
  in-process）。
  - `apply_patch.py`：ui-egui + io 的 wasm cfg 扩到 android（无浏览器
    API；顺带 gate 掉 update/agents、craft-print 打印机 spooler）、
    craft update/automation/control 与 craft-print 依赖 gate、
    UiState/UiOptions 默认中文 + 50%、安装安卓 crate。ui-egui/io
    本身无 rfd/arboard，accesskit/wayland/x11/links/clipboard 只在
    桌面 app crate，安卓 crate 不启用。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-i18n（上游
    `craft-i18n.rev`）与 craft-fonts（上游 release workflow 钉版
    `b076417b`）并设 `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` +
    `*_REQUIRED=1` → cargo-ndk 编 arm64 `.so` → 无 Gradle 打包
    签名 APK，图标用上游原图（`scripts/prepare-icon.py cadcraft`）。
- 中文：目录在上游仓库内（`crates/ui-egui/src/i18n/zh.tsv`，约
  1500 行 + zh_shared 共享行，`include_str!` 编入），craft-i18n
  只做共享行校验。真机反馈「打开是英文」根因不在目录/语言偏好
  （入口本就强制 `Preference::Chinese`），在字形门：上游
  crates/fonts/build.rs 只读 craft-fonts 的 `fonts/manifest.txt`
  且把其中唯一的 Hans/Hant 面 Noto Sans CJK SC/TC 列入禁用名单
  跳过，补丁又把系统字体扫描（`theme::cjk_font`）在安卓上
  gate 掉，于是 `theme::can_show("zh")` 为假、`CadApp::language()`
  回退英文。修复（apply_patch.py 3b）：build.rs 另读 craft-fonts
  的 opt-in 原生简体 manifest
  `fonts/simplified-chinese-manifest.txt`，嵌入 LXGW WenKai Lite
  Regular（Hans，OFL-1.1；deck/pdf 上游同款路线，wasm 不嵌）；
  `CRAFT_FONTS_REQUIRED=1` 时缺 manifest/Hans 面直接构建失败，
  build.sh 另 grep 断言目录与该面存在。语言默认：UiState 默认
  中文 + 入口一次性迁移（存储标记
  `cadcraft.zh50.language-default-zh.v1`）——新装与旧版升级
  （已存 prefs 可能钉住英文）首次打开改中文并落标记，之后尊重
  用户自己改的语言，不再每次强制。包体积因嵌入 LXGW 增大，
  待 CI 看。
- 界面 50%：UiOptions 默认 + 入口强制 `interface_scale = 0.5`
  （上游 `INTERFACE_SCALES` 下限本就是 0.5）。
- 试点限制：无文件选择器（Save As 写应用私有 drawings 目录，
  Open 待 SAF）；无系统打印机（plot 只出 PDF/文件）；DWG 走
  in-process 桥（桌面版是子进程 worker，崩溃隔离没了）；
  canvas 后台重建走 wasm 同步路径，大图性能待真机看。
- 状态：zh50.2（versionCode 22012）为中文修复版，未编译、未
  真机验证（craft-* git 依赖、craft-dwg 桥、wgpu 无 stencil
  画布、启动、50%、中文新装/升级迁移、虚拟键盘、返回确认都待
  CI + 真机）。
