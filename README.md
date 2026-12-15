# ArtCraft Android（中文 50% 封装版）

把 ArtCraft 官方套件 16 款应用从原作者开源源码（github.com/storytold）构建为安卓手机横版 APK，
并提供 ArtCraft Launcher 平台统一下载、安装、打开。

- 不使用任何第三方非官方移植的 APK 或代码；安卓壳（Java 层 + Rust 入口）为本仓库自有实现，
  应用本体直接取原作者仓库的发布版本源码构建。
- 原作者代码许可：MIT OR Apache-2.0（各应用仓库为准），本仓库保留其许可与署名文件。
- 本项目与 ArtCraft / Storytold 无隶属关系，非官方发布。

## 统一规则（每一款都一样）

1. 横屏：`sensorLandscape`，左右横屏随重力切换。
2. 默认简体中文：启动时在原生库加载前设置 `zh-CN`。
3. 界面 50%：安卓层显示密度减半（应用自带缩放下限 75% 时以此为准，需真机确认效果）。
4. 屏蔽虚拟键盘：不调用系统输入法，`windowSoftInputMode=stateAlwaysHidden|adjustNothing`；
   代价是不能用手机输入法打字，实体键盘与粘贴可用。
5. 返回二次确认：返回键与全面屏侧边滑动返回先弹退出确认。
   底部上滑回桌面是安卓系统手势，普通 APK 无法拦截，只能切后台不退出。

## 构建

GitHub Actions 矩阵构建：每款应用一个 job，检出原作者仓库对应版本，
注入本仓库安卓壳，交叉编译 `aarch64-linux-android`，签名后发布到本仓库 Release。
ArtCraft Launcher 的目录指向这些 Release 资产下载。

## 应用清单

PhotoCraft、VectorCraft、FilmCraft、LightCraft、PdfCraft、EffectCraft、DesignCraft、
FigCraft、WordCraft、SoundCraft、DeckCraft、CADCraft、GridCraft、MaterialCraft、
TextureCraft、AniCraft。

## Release 资产命名

每款 APK 发布到本仓库 Release 标签 `zh50-latest`，文件名固定为
`<AppName>-<上游版本>-zh50-arm64.apk`（如 `AniCraft-0.3.0-zh50-arm64.apk`），
构建产物放 `output/`。`catalog.json` 里每款的 `asset` 与 `download_url`
已按此规则预填，ArtCraft Launcher 直接读目录下载，无需发布后再改。
