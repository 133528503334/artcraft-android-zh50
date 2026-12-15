# WordCraft 适配（zh50）

- 上游：`storytold/wordcraft` @ `5c11a59244bc`（v0.21.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/wordcraft-android`
  crate（`android_main.rs`），照浏览器壳的构造方式建 `WordApp`
  （settings store + framework runtime + host），打开上游示例文档。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（local_time/
    frame 保留原生路径）、craft dialogs/update 依赖 gate、Prefs 默认
    中文 + 50%、安装安卓 crate。ui-egui 本身无 rfd/arboard，
    accesskit 只在 dev-dependencies，安卓 crate 不启用。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-i18n（上游
    `craft-i18n.rev`）与 craft-fonts（上游钉版 `b076417b`）并设
    `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` + `*_REQUIRED=1` → cargo-ndk 编
    arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游 zh-hans 目录（craft-i18n wordcraft.tsv + common）构建时嵌入，
  ui-egui 的 build.rs 把 craft-fonts 的 CJK 面按目录字符子集化后嵌入，
  入口强制 `zh-hans`。上游桌面版即如此渲染中文，真机待验。
- 界面 50%：Prefs 默认 + 入口强制 `interface_size = 50%`
  （上游下限本就是 50%）。
- 试点限制：无文件选择器/下载（host 默认文件服务答 Cancelled），
  后续做 SAF；打印走 host spool 占位，无真打印机。
- 状态：未编译、未真机验证（craft facade automation/control 特性在
  安卓上、启动、50%、中文、虚拟键盘、返回确认都待 CI + 真机）。
