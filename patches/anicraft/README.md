# AniCraft 试点适配（zh50）

- 上游：`storytold/AniCraft` @ `3466648aa8061c1be02d08f400b600b4163254fd`（v0.3.0），MIT OR Apache-2.0。
- 路线：钉版上游 + 本目录补丁集（CI 构建时应用），不用任何第三方移植代码。
  - `apply_patch.py`：cdylib 目标、桌面依赖 gate、wasm cfg 扩到 android、
    `android_main`（NativeActivity）、`ui_scale` 默认 0.5。
  - `web_stub.rs`：替代上游 `src/web.rs` 的安卓实现（文件存储的偏好/自动保存；
    文件选择器暂无，试点版打开/保存对话框不可用，后续做 SAF）。
  - `build.sh`：克隆钉版 → 打补丁 → cargo-ndk 编 arm64 `.so` → 无 Gradle 打包签名 APK。
- 中文：上游无 AniCraft 中文目录，试点版界面英文；入口已强制 `zh-hans`，
  翻译 + Noto Sans SC 子集字体是独立后续任务。
- 签名：CI 无稳定密钥 secret 时用一次性试点密钥（artifact 可装，
  但后续更新需同密钥，正式 Release 前必须定稳定密钥）。
- 状态：未真机验证（启动、50%、虚拟键盘、返回确认、声音、渲染路径都待测）。
