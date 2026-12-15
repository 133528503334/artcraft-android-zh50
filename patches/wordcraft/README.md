# WordCraft 适配（zh50）

- 上游：`storytold/wordcraft` @ `5c11a59244bc`（v0.21.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/wordcraft-android`
  crate（`android_main.rs`），照浏览器壳的构造方式建 `WordApp`
  （settings store + framework runtime + host），打开上游示例文档。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（local_time/
    frame 保留原生路径）、craft dialogs/update 依赖 gate、Prefs 默认
    中文 + 100%、安装安卓 crate。ui-egui 本身无 rfd/arboard，
    accesskit 只在 dev-dependencies，安卓 crate 不启用。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-i18n（上游
    `craft-i18n.rev`）与 craft-fonts（上游钉版 `b076417b`）并设
    `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` + `*_REQUIRED=1` → cargo-ndk 编
    arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游 zh-hans 目录（craft-i18n wordcraft.tsv + common）构建时嵌入，
  ui-egui 的 build.rs 把 craft-fonts 的 CJK 面按目录字符子集化后嵌入，
  入口强制 `zh-hans`。上游桌面版即如此渲染中文，真机待验。
- 界面 100%（2026-12-16 用户反馈 50% 太小）：Prefs 默认改为
  `interface_size = 100%`，入口不再每次启动强制缩放。旧版存下的
  50% 靠一次性迁移清掉：首次运行新版时，若 settings 目录里没有
  `.ui-scale-100-migrated` 标记，只把存档里的 `interface_size`
  重置为 100% 并写标记，其余偏好原样保留；之后用户在偏好里改的
  缩放正常持久化（改回 50% 也不会再被重置）。目录/资产名里的
  `zh50` 是套件命名，未改，以免断升级路径。
- 试点限制：无文件选择器/下载（host 默认文件服务答 Cancelled），
  后续做 SAF；打印走 host spool 占位，无真打印机。
- 状态：未编译、未真机验证（craft facade automation/control 特性在
  安卓上、启动、100% + 旧存档迁移、中文、虚拟键盘、返回确认都待
  CI + 真机）。
