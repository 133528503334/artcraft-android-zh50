# MaterialCraft 适配（zh50）

- 上游：`storytold/materialcraft` @ `a9662f5c829c`（v0.5.1），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  上游已拆 engine/UI 库，安卓入口是新建的 `apps/materialcraft-android`
  crate（`android_main.rs`，补丁同时把它加进上游显式的 workspace
  members），照浏览器壳的构造方式建 `MaterialCraftApp`
  （`new_session()` + `StartOptions`，设置存应用私有目录而非
  localStorage；SBS 库资源由原生 formats 构建嵌入，不像浏览器要下载）。
  - `apply_patch.py`：ui-egui 的 wasm cfg 扩到 android（352 处中扩
    350 处，theme.rs 保留原生字体；agents/自动保存/更新/原生对话框/
    智能体控制一并 gate，文件流程走 web 版 host 路径），外科回退
    `configure_material_device`、`user_dir` 为原生路径；3D/2D 视图
    的 GPU attach 不回退——扩 cfg 同时 gate 掉了 attach_gpu 定义、
    gpu 状态字段与 gpu_view/device_display 模块，只回退调用点编
    不过（CI 49666379564 实证），试点走 Web 版 CPU 视图渲染，
    恢复原生 GPU 视图子系统是另一项大回退；host 文件服务安卓上
    既非桌面面板也非
    浏览器 picker，试点由 host 默认服务应答（SAF 后续）；桌面依赖
    gate（craft update/dialogs/automation/control、
    materialcraft-automation；craft-atomic/png/sha2 与 default_fonts
    保留），中文目录安装、zh-hans 语言开放、嵌入 Hans 字体注册、
    缩放下限 75→50、Prefs 默认中文 + 50%。安卓 crate 不启用
    accesskit/wayland/x11/links/clipboard/glow（wgpu/Vulkan only）。
  - `build.sh`：克隆钉版 → 打补丁 → 跑 `check_i18n.py` → 克隆
    craft-i18n（钉版 `4a57ceb4`，上游无 rev 文件，取兄弟 zh50 钉版；
    断言其无 materialcraft.tsv）与 craft-fonts（上游 release.yml
    钉版 `c1db6d1a`）并设 `CRAFT_I18N_DIR/CRAFT_FONTS_DIR` +
    `*_REQUIRED=1`，暂存 LXGW WenKai Lite 为
    `assets/fonts/zh50-hans.ttf` → cargo-ndk 编 arm64 `.so` →
    无 Gradle 打包签名 APK，原上游图标不变
    （`scripts/prepare-icon.py materialcraft`，512px hicolor 图标
    字节一致已验）。
- 中文：上游无简体中文（craft-i18n 无 materialcraft.tsv，仓内 locales
  只有阿拉伯语）。`i18n/zh-hans/materialcraft.tsv` 是我们自译的
  1201 条（提取口径：仓内 ar 目录源字符串 711 + ui-egui 的
  tr/trf 字面量 494 + 节点 builder 参数/端口/节点标签与选项、描述 +
  `label()` 表 + `label:` 字段 + 命令/表格标签，去重 1201；
  其中 212 条与上游 common/兄弟自译目录 exact-match 复用）。
  覆盖 1201/1201，`check_i18n.py` 校验占位符（`{}`/`{name}`/`%s`
  多重集与源一致）通过。构建时目录装入仓内 locales 并与
  craft-i18n zh-hans `common.tsv`（1272 条）合并；入口强制
  `zh-hans`，字体为嵌入的 LXGW WenKai Lite（OFL-1.1，同其他
  zh50 构建）。SBS 库包内的节点名/参数名来自包数据、不走 tr()
  （与上游 ar 一致），保持英文。
- 界面 50%：Prefs 默认 + 入口强制 `ui_scale = 0.5`，补丁把设置
  滑杆下限 0.75 放宽到 0.5（craft-ui `Scale::new` 内部是否另有
  clamp 未验，真机确认）。
- 试点限制：无文件选择器（host 默认文件服务应答，后续做 SAF）；
  无自动保存/更新检查/agent 控制（同 Web 版 gate）；cook 与缩略图
  走 Web 版协作式路径（UI 线程分片，慢于桌面多线程）；2D/3D 视图
  走 Web 版 CPU 渲染（无 GPU attach/blur factory，慢于桌面 GPU
  路径）；无 display-loss 恢复；UI 渲染 wgpu/Vulkan only（无 GLES
  回退，设备不支持 Vulkan 时起不来）；缩略图持久化关闭（同 Web）。
- 状态：CI 49666379564（约 15 分钟）依赖与 engine/render 等 crate
  全部编过，`materialcraft-ui-egui` 仅 3 个补丁自造错误：GPU
  attach 调用点回退而定义被 gate（已改为不回退、走 CPU 路径）、
  Hans 字体以 `Arc<FontData>` 传给要 `FontData` 的
  `Stack::insert`（已改直传）。修复后静态验证通过（py_compile、
  bash -n、check_i18n），待 CI 复编；安卓入口 crate 本身与链接/
  打包尚未被 CI 编到（上次在 ui-egui 处停下），真机未验（50%、
  中文、虚拟键盘、返回确认、CPU 视图渲染性能）。
