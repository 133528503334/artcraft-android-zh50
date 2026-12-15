# DeckCraft 适配（zh50）

- 上游：`storytold/deckcraft` @ `99f845c691382f9d6e38d224cd19b617ac49096d`
  （v0.20.0 标签），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/deckcraft-android`
  crate（`android_main.rs`），照浏览器壳构造 `SlideApp`
  （framework install_headless + IME hooks + 示例演示文稿），帧
  plumbing 与设置/AutoRecover 用桌面壳同款（应用私有目录），无文件
  选择器（另存为落应用私有 presentations 文件夹、导出落 Downloads，
  后续做 SAF）、无音频设备（媒体静音播放）、无更新器（ArtCraft
  Launcher 更新）、演示者视图在窗口内绘制（同 Web 版）。
  - `apply_patch.py`：更新器与桌面窗口框架 install 的 wasm cfg 外科
    扩到 android（线程/后台打开/文件系统/嵌入汉字字体保留原生路径，
    不整片扩宽）、craft-update 依赖 gate、`/system/fonts` 加入系统
    字体扫描、中文目录注入与字面量路由、界面默认 50%、安装安卓
    crate。桌面 app crate（rfd/arboard/cpal/accesskit/clipboard/
    links/wayland/x11）整体绕开，安卓 crate 不启用 accesskit
    （NativeActivity 不兼容）。
  - `build.sh`：克隆钉版 → 打补丁 → 克隆上游 release 钉版
    craft-fonts（`37827adc`）并设 `CRAFT_FONTS_DIR` +
    `CRAFT_FONTS_REQUIRED=1`（简体中文 manifest 与 LXGW WenKai Lite
    硬校验）→ cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK，
    原上游图标不变（`scripts/prepare-icon.py deckcraft`，取
    `assets/app-icon/hicolor/512x512/apps/ai.storyteller.deckcraft.png`
    字节原样）。
- 中文：上游**完全没有本地化基础设施**（英文写死、无目录、无语言
  切换，见上游 `docs/localization-parity.md`），目录是我们自建的
  `i18n/zh-hans/deckcraft.tsv`（2671 条：ui-egui 显示字面量、engine
  命令名/菜单、名称表、错误/状态字符串、入门模板与示例演示文稿
  文本、model/anim 名称表；174 条复用 AniCraft/EffectCraft 我们已译
  条目并按演示领域校正，其余自译）。`apply_patch.py` 将其装为
  ui-egui 的 const `tr()` 表（强制 zh-hans，唯一语言），ui 显示
  字面量按上下文包裹（比较/模式/JSON 键/存储键/测试模块跳过，存储
  值与 id 保持英文，功能区选项卡 id 同理、绘制时翻译），format
  模板与 engine/model/anim 名称字面量原地改写；每条占位符
  （`{}`/`{name}`/格式说明）与英文源逐一校验一致。字体为上游原生
  构建经 craft-fonts 嵌入的 LXGW WenKai Lite（OFL-1.1），另扫
  `/system/fonts` 作回退。字体名、语言自称、键名、色值、命令 id、
  JSON 键、参数规格字符串不入目录（保持英文，属协议/专名）。
- 界面 50%：上游下限本就是 0.5（sanitized/framework/frame 三处
  clamp 均为 0.5..=3.0），补丁只改 Android 默认值，入口仅在无已存
  ui.json 时种 50%，之后保留用户设置。
- 试点限制：无文件选择器（SAF 后续）、无音频输出、无演示者弹窗；
  模板/主题按中文名查找（英文名经控制通道传入会找不到）；导入的
  PPTX 版式/主题名保持文件原名显示。
- 状态：CI run 49666366928 在打补丁阶段失败——目录已含
  `{} In`/`{} Out`，路由先将其改写为 `{} 进入`/`{} 退出`，其后
  `edit_all` 再锚英文形必然缺失；已删该冗余块改断言译形。修复后
  补丁已在钉版上游 fresh clone 上完整应用通过（静态，未本地编译
  上游代码；目录占位符校验、脚本语法、图标来源亦核）。编译与真机
  验证待 CI + 真机（craft-* 依赖在安卓上、wgpu Vulkan、50%、中文、
  虚拟键盘、返回确认）。
