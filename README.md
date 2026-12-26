# BetterBepInEx汉化（bb版）源码

为 **BetterBepInEx 2.0.1** 的 F12 配置菜单提供简体中文界面，并附带桌面管理器。

- 当前版本：`1.0.261225.2`
- 适用版本：BetterBepInEx 联动版（bb版）
- 仓库性质：**源码仓库**。可直接使用的 Windows 程序、离线翻译模型和发行版压缩包不放进 Git 历史，请在仓库的 **Releases** 页面下载。

> 另一个版本是面向原版 BepInEx.ConfigurationManager 19.0.0 的 **ConfigurationManager 独立版（mc版）**。两个版本的插件不要同时安装；本仓库只包含 bb版源码。

![模组管理](docs/screenshots/01-modules.png)

## 功能

- **F12 菜单汉化**：适配 BetterBepInEx 2.0.1 的菜单、设置分组、设置名称、说明与下拉选项。
- **人工审校词库**：内置 1,215 条人工审校译文，另有运行时的共享显示文字回退词库。
- **离线预翻译**：关闭游戏和 SPT 服务器后，桌面管理器可以调用本地 CPU 模型预翻译新增文本；游戏内也会在后台补译新发现的文本，完成后自动刷新 F12，不需要重启游戏或服务器。
- **桌面管理器**：模组列表、模组级汉化停用/恢复、词库中英对照编辑、搜索与筛选、TSV/Excel 可编辑词表导入导出、自动备份与撤销。
- **用户词库**：人工修改只写入 `translations.user.tsv`，优先级为“用户覆盖 > 人工审校 > 自动翻译 > 英文原文”，不会修改游戏配置值。
- **手动目录**：设置页可手动选择 EFT 游戏目录与汉化插件目录，自动保存并在下次启动沿用。

更多界面：

| 词库校对 | 人工纠错 |
| --- | --- |
| ![词库校对](docs/screenshots/02-catalog.png) | ![人工纠错](docs/screenshots/03-edit.png) |

![设置](docs/screenshots/04-settings.png)

日常使用与三步上手见 [使用说明-离线预翻译.md](使用说明-离线预翻译.md)。

## 仓库结构

```text
.
├─ plugin/                     BetterBepInEx 联动插件与人工审校词库
│  ├─ ConfigZhPlugin.cs         插件入口、词库与设置项处理
│  ├─ ConfigControl.cs          模组级停用/恢复与运行中文件热重载
│  ├─ AutoTranslate.cs          本地离线补译调度与界面刷新
│  ├─ BetterBepInEx.ConfigZh.csproj
│  ├─ translations.tsv           嵌入插件的已审校词库（base64 三列）
│  ├─ translations.user.tsv      用户词库空模板
│  ├─ translations/              合并前的分组译文草稿
│  ├─ runtime_analysis.json      词库覆盖分析输入
│  ├─ merge_and_bundle.py        重建 translations.tsv / translation_qa.json
│  └─ translation_qa.json        审校覆盖统计与标记
├─ manager/                    PySide6 桌面管理器
│  ├─ run_manager.py
│  ├─ bbex_manager/              主窗口、工作区、主题和词库导入组件
│  ├─ data/catalog.json          管理器使用的预生成词库/模组目录
│  ├─ assets/                    图标与界面资源
│  ├─ tools/                     开发与界面验证脚本（不是构建必需）
│  ├─ requirements.txt
│  └─ version_info.txt           Windows 文件版本资源
├─ translator/                 本地离线翻译器源码
│  ├─ translator.py
│  ├─ ConfigZhTranslator.spec
│  ├─ glossary.tsv
│  └─ requirements.txt
├─ docs/screenshots/           当前版本桌面界面截图
├─ licenses/                   发行包涉及的第三方许可文本
├─ LICENSE.txt                 MIT
├─ THIRD-PARTY-NOTICES.md      第三方组件声明
├─ 使用说明-离线预翻译.md
└─ .gitignore
```

`research/` 是审校用词表研究记录，属于资料留存，不参与构建。

## 从源码构建

以下命令以 **Windows x64 + PowerShell** 为例。运行环境需要：

- .NET SDK 10（`net10.0`）。
- Python 3.10 或更高版本（已用 3.10 验证）。
- 本机已安装的 EFT/SPT、BepInEx、BetterBepInEx 2.0.1，用于编译时引用程序集。

此仓库不包含 `BepInEx`、`BetterBepInEx`、`ConfigurationManager`、游戏本体、翻译模型权重或任何发行版 EXE。编译插件只读取本机已安装的引用，不会把它们复制进仓库。

### 1. 构建插件 DLL

`plugin/BetterBepInEx.ConfigZh.csproj` 使用 MSBuild 属性 `EftRoot` 定位引用，默认是 `D:\EFT`。EFT 在其它位置时在命令行覆盖：

```powershell
cd plugin
dotnet build .\BetterBepInEx.ConfigZh.csproj -c Release -p:EftRoot="D:\EFT"
```

自定义目录示例：

```powershell
dotnet build .\BetterBepInEx.ConfigZh.csproj -c Release -p:EftRoot="E:\Games\EFT"
```

`EftRoot` 是包含 `EscapeFromTarkov.exe` 的目录。这个项目不依赖 NuGet 包，引用的是本机程序集；如果本机 NuGet 源不可用，可加 `-p:RestoreConfigFile=NuGet.Offline.Config`（仓库内附空的离线源配置）。

构建结果位于 `plugin\bin\Release\BetterBepInEx.ConfigZh.dll`。要更新现有安装，只把这个 DLL 复制到：

```text
D:\EFT\BepInEx\plugins\XymphonyBepInEx.ConfigZh\
```

完整的运行还需要发行包里的离线翻译器、模型、词库与说明文件。建议普通使用者直接下载 Releases 中的 bb版完整压缩包，并按包内说明覆盖更新。

### 2. 构建桌面管理器

```powershell
cd manager
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name XymphonyBepInExHan --icon assets\app.ico `
  --version-file version_info.txt `
  --add-data "data\catalog.json;data" --add-data "assets\check.svg;assets" `
  run_manager.py
```

产物为 `manager\dist\XymphonyBepInExHan.exe`。发行时把它重命名为 `BetterBepInEx汉化.exe` 并放到 EFT 根目录。`requirements.txt` 固定为 PySide6-Essentials 6.12.1 与 PyInstaller 6.22.3。

`manager\data\catalog.json` 已随仓库提供，是管理器的运行数据；`manager\tools\` 中的界面测试、截图和打包冒烟脚本是开发辅助，部分默认使用作者的 `D:\EFT` 或测试镜像，不是构建管理器的必需步骤。`tools\build_catalog.py` 另需作者机上的运行时扫描快照；没有该快照时请直接使用仓库里已经生成的 `catalog.json`。

### 3. 重建离线翻译词库

`plugin\translations.tsv` 可以直接使用。修改 `plugin\translations\` 或相关审校数据后，在 `plugin\` 目录运行：

```powershell
python .\merge_and_bundle.py
```

脚本会重建 `translations.tsv` 并更新 `translation_qa.json`。人工覆盖请写到游戏插件目录的 `translations.user.tsv` 或通过管理器编辑，不要直接改人工审校稿。

### 4. 构建离线翻译器（可选）

发行包里的 `ConfigZhTranslator.exe` 由 PyInstaller 冻结。源码在 `translator/`；重新构建：

```powershell
cd translator
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean ConfigZhTranslator.spec
```

生成 `translator\dist\ConfigZhTranslator.exe`。发行布局中它位于插件目录的 `AutoTranslator\ConfigZhTranslator.exe`，并需要 `translator_assets\glossary.tsv` 与完整模型目录 `models\opus-mt-en-zh-ct2-int8\`。模型权重体积较大，不放进源码仓库；这些资产和第三方许可见 Releases 发行包与 `licenses/`、`THIRD-PARTY-NOTICES.md`。

## 运行文件与优先级

发行版安装到 `D:\EFT\BepInEx\plugins\XymphonyBepInEx.ConfigZh\` 后，运行状态文件由插件和管理器共享：

| 文件 | 用途 | 是否建议提交到 Git |
| --- | --- | --- |
| `translations.tsv` | 内置人工审校词库（嵌入 DLL，同时供管理器读取） | 是，属于仓库 |
| `translations.user.tsv` | 用户纠错与补充，最高优先级 | 否，个人数据 |
| `translations.auto.tsv` | 自动翻译缓存，待复核 | 否，可再生成 |
| `translations.request.tsv`、`translations.status.json`、`translations.pending.tsv` | 自动翻译请求与运行状态 | 否，可再生成 |
| `mods.disabled.tsv` | 被停用显示汉化的模组 GUID | 否，个人设置 |

`.gitignore` 已排除缓存、构建产物和上述个人状态文件，但保留仓库中用于构建的模板与初始数据。

## 发布与安装

1. 在 GitHub 仓库的 **Releases** 页面下载 bb版 ZIP（`BetterBepInEx汉化-1.0.261225.2.zip`）；源码仓库本身不包含 36 MB 管理器 EXE、离线翻译器 EXE 与 80 MB 模型。
2. 关闭游戏、SPT 服务器和旧管理器，备份 `D:\EFT\BepInEx\plugins\XymphonyBepInEx.ConfigZh\translations.user.tsv` 等文件。
3. 解压发行包到 `D:\EFT\`（压缩包内有 `BepInEx` 目录），用 bb版完整替换旧插件目录；不要把它与 mc版（ConfigurationManager 独立版）同时安装。管理器 `BetterBepInEx汉化.exe` 放在 EFT 根目录即可。
4. 新安装或首次运行建议先看 [使用说明-离线预翻译.md](使用说明-离线预翻译.md)。插件日志关键字为 `[Xymphony汉化]`。

## 许可证与声明

- 本仓库中汉化插件代码、内置审校词库、管理器代码与译文采用 **MIT License**，见 [LICENSE.txt](LICENSE.txt)。
- 第三方组件（OPUS-MT 模型、CTranslate2、SentencePiece、NumPy、PyInstaller、PySide6/Qt 等）的许可与用途见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)，原文位于 `licenses/`。
- 本汉化包不是 Battlestate Games、SPT、BepInEx 或 BetterBepInEx 的官方发布；相关名称与作品归各自权利人所有。
