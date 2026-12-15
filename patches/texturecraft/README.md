# TextureCraft 适配（zh50）

- 上游：`storytold/texturecraft` @ `8d5f47c70996`（v0.7.4），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/texturecraft-android`
  crate（`android_main.rs`，补丁同时把它加进上游显式的 workspace
  members），照浏览器壳的构造方式建 `TextureCraftApp`
  （framework headless install + closed session，无项目启动）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（814 处中扩
    约 760 处；fonts/i18n/render_mode/histogram_cache/web_files
    保留原生路径或外科处理，spawn_worker/now_ms 回退为原生线程/
    时钟），craft tablet/update/dialogs/automation/control 与
    sys-locale 依赖 gate、screen_pick 的 x11rb/zbus 表与 unix cfg
    gate、Prefs 默认中文 + 50%、安装安卓 crate。安卓 crate 不启用
    accesskit/wayland/x11/links/clipboard。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆 craft-i18n（上游
    `craft-i18n.rev`）与 craft-fonts（上游 release.yml 钉版
    `aced4137`）并设 `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` +
    `*_REQUIRED=1`（另有 zh 目录与 Hans 面存在性硬校验）→
    cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游 zh-Hans 目录（craft-i18n texturecraft.tsv 895 条 +
  common.tsv 1273 条，钉版 `3cb11a36` 实测全部有译文；上游
  localization-parity 文档称 UI 字符串 100%）构建时嵌入；
  ui-egui 的 build.rs 在非 wasm 目标嵌入桌面字体集，含整份
  Noto Sans CJK SC（另有 BIZ UDPGothic、Noto Sans Arabic、Inter，
  APK 体积会明显变大），入口强制 `zh-hans`。上游桌面版即如此
  渲染中文，真机待验。
- 界面 50%：Prefs 默认 + 入口强制 `ui_scale = 0.5`
  （上游应用下限本就是 0.5）。
- 试点限制：无文件选择器（浏览器 picker 路径在安卓上是记日志的
  空操作，后续做 SAF）；保存/导出写入应用私有 `Downloads/`
  目录（用户不可见）；无自动保存/更新检查/agent 控制（同 Web 版
  gate）；GPU brush/composite 设备走 Web 版 CPU 回退路径；
  屏幕取色只在模型上（无 X11/Wayland）。
- 状态：静态验证（钉版克隆打补丁）通过，未编译、未真机验证
  （craft-* 门面 crate、engine/formats/render 原生依赖
  sysinfo/cap-std/dirs 在安卓上、启动、50%、中文、虚拟键盘、
  返回确认都待 CI + 真机）。
