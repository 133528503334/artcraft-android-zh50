# ArtCraft Android（中文 50% 封装版）

把 ArtCraft 官方套件 16 款应用从原作者开源源码（github.com/storytold）构建为安卓手机横版 APK，
并提供 ArtCraft Launcher 平台统一下载、安装、打开。

- 不使用任何第三方非官方移植的 APK 或代码；安卓壳（Java 层 + Rust 入口）为本仓库自有实现，
  应用本体直接取原作者仓库的发布版本源码构建。
- 原作者代码许可：MIT OR Apache-2.0（各应用仓库为准），本仓库保留其许可与署名文件。
- 本项目与 ArtCraft / Storytold 无隶属关系，非官方发布。

## 统一规则（每一款都一样）

1. 方向：手机小屏锁定横屏（`sensorLandscape`）；大屏（折叠屏内屏/平板，
   `smallestScreenWidthDp >= 600`）自由旋转，竖屏可用。折叠/展开不重启应用。
2. 默认简体中文：壳层设置 `zh-CN`，Rust 入口强制 `zh-hans`。
   注意：AniCraft 上游尚无中文目录，试点版界面仍是英文，翻译 + 中文字体是后续工作，不冒充已完成。
3. 界面默认 50%（补丁改 `ui_scale` 默认值并放宽缩放下限）；例外：PdfCraft、
   WordCraft 默认 100%、PhotoCraft 默认 200%、VectorCraft 默认 65%
   （真机反馈），一次性迁移只重置
   缩放，之后用户自选持久化。目录 `interfaceScale` 逐款记录。
4. 屏蔽虚拟键盘：不调用系统输入法，`windowSoftInputMode=stateAlwaysHidden|adjustNothing`；
   代价是不能用手机输入法打字，实体键盘与粘贴可用。
5. 返回二次确认：返回键与全面屏侧边滑动返回先弹退出确认。
   底部上滑回桌面是安卓系统手势，普通 APK 无法拦截，只能切后台不退出。

## 构建

GitHub Actions 手动触发构建（`workflow_dispatch`，选应用）：检出原作者仓库钉版源码，
应用本仓库 `patches/<app>/` 补丁集 + 安卓壳，`cargo-ndk` 交叉编译
`aarch64-linux-android`，无 Gradle 打包 APK，先传 workflow artifact 真机验证，
确认后再勾选 publish 发布到 Release。ArtCraft Launcher 的目录指向这些 Release 资产下载。
目前只有 AniCraft 有试点适配（`patches/anicraft/`），其余 15 款待逐款适配。

## 应用清单

PhotoCraft、VectorCraft、FilmCraft、LightCraft、PdfCraft、EffectCraft、DesignCraft、
FigCraft、WordCraft、SoundCraft、DeckCraft、CADCraft、GridCraft、MaterialCraft、
TextureCraft、AniCraft。

## Release 资产命名

每款 APK 发布到本仓库 Release 标签 `zh50-latest`，文件名固定为
`<AppName>-<上游版本>-zh50-arm64.apk`（如 `AniCraft-0.3.0-zh50-arm64.apk`），
构建产物放 `output/`。`catalog.json` 里每款的 `asset` 与 `download_url`
已按此规则预填，ArtCraft Launcher 直接读目录下载，无需发布后再改。

## 自动更新（launcher 不用重装）

ArtCraft Launcher 0.3.0 起启动时（或点「刷新目录」）从
`https://raw.githubusercontent.com/133528503334/artcraft-android-zh50/main/catalog.json`
拉取远程目录，离线时用缓存/内置目录。每款条目含 versionCode，launcher 与已装版本
比较：未装显示「下载」，已装旧版显示「更新」，最新显示「打开」；launcher 自身有
新版时顶部出现更新横幅。

以后更新某款软件只需：改 `patches/<app>/build.sh` 的 VERSION_NAME/VERSION_CODE →
构建并 publish 到 `zh50-latest` Release。发布工作流会自动跑
`scripts/update-catalog.py` 把新 versionCode/大小/链接写回 `catalog.json` 并提交，
已装 launcher 下次打开即自动看到更新，无需重装 launcher。
