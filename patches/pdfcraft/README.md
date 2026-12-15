# PdfCraft 适配（zh50）

- 上游：`storytold/pdfcraft` @ `793bab23e7bd`（v0.23.1），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/pdfcraft-android`
  crate（`android_main.rs`），照浏览器壳的构造方式建 `PdfCraftApp`
  （settings store + framework runtime + `with_host`）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（i18n/settings/
    ocr_web/web_print 等浏览器或原生路径文件除外）、sign/ocr/optimize
    同步扩宽以避开 aws-lc-rs/tesseract 子进程/thread-priority、桌面依赖
    gate（craft update/dialogs/agents、arboard、rfd）、eframe 去
    accesskit+links、安装安卓 crate。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-i18n（上游
    `craft-i18n.rev`）与 craft-fonts（上游钉版 `b076417b`）并设
    `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` + `*_REQUIRED=1` → cargo-ndk 编
    arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游 zh-hans 目录（craft-i18n pdfcraft.tsv + common）构建时嵌入；
  Hans 字体为 craft-fonts 的 LXGW WenKai Lite（native 清单，≤16MiB），
  入口强制 `zh-hans`。上游桌面版即如此渲染中文，安卓走同一路径，
  真机待验（craft-fonts 若走 Git LFS 需 CI 另行处理）。
- 界面 100%（2026-12-16 用户真机反馈：旧版强制 50% 太小）：入口不再
  每次启动重压缩放。改为一次性 seed/迁移——app 私有目录无标记文件
  `ui-scale-default-100.v1` 时（全新安装，或从旧版升级、存档里可能留
  着旧的 50%）只把 `ui_scale` 重置为 `Some(1.0)`，其余已存设置原样
  保留；标记在 app 自身 save/退出路径跑完后才写入（保存前被杀则下
  次启动重新迁移，不会退回存档的 50%）。标记存在后以存档缩放为准，
  用户之后自选的缩放跨启动保留。上游缩放下限不变，用户仍可在设置
  里手动调小。
- 试点限制：无文件选择器/下载/打印（host 默认文件服务答 Cancelled），
  后续做 SAF；OCR 走便携路径（无 tesseract 子进程），签名走便携
  RSA 路径（无 aws-lc-rs）。
- 状态：旧版已真机运行（50% 太小即由此反馈）；100% 默认 + 一次性
  迁移待 CI 编译 + 真机验证（升级后首启应为 100%、改缩放后重启应
  保留自选值）。
