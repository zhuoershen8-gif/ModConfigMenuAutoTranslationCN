# Xymphony的BepInEx汉化（CM独立版）源码

为 **原版 BepInEx.ConfigurationManager 19.0.0** 的 F12 配置菜单提供简体中文显示层，并附带本地离线桌面管理器。

- 当前版本：`1.0.261225.2`
- 插件 GUID：`com.dsh.xymphony.configmanager.zh`
- 依赖 GUID：`com.bepis.bepinex.configurationmanager`
- 适用环境：Windows x64、Escape from Tarkov / SPT、BepInEx 6 IL2CPP、原版 ConfigurationManager 19.0.0
- 仓库性质：**源码仓库**。可运行的 EXE、离线翻译模型和完整发行版压缩包不放进 Git 历史，请在仓库的 **Releases** 页面下载。

> 本仓库是 **ConfigurationManager 独立版（CM版 / mc版）**，不是 BetterBepInEx 联动版（bb版）。两个版本的汉化插件不要同时安装。本插件不引用 `BetterBepInEx.dll`，也不需要安装 BetterBepInEx。

![模组管理](docs/screenshots/01-modules.png)

## 功能

- **原版 F12 菜单汉化**：翻译 ConfigurationManager 窗口标题、顶部控件、提示、设置分组、设置名称、说明与下拉选项。
- **人工审校词库**：内置 1,215 条已审校译文（分组 / 名称 / 说明 / 选项），使用通用短标签回退；不依赖联网。
- **新文本离线补译**：游戏运行时，插件用随包的本地 CPU 模型补译未收录文本，并自动刷新 F12；无需重启游戏或服务器。
- **桌面管理器**：模组列表、模组级汉化停用/恢复、词库中英对照编辑、搜索与筛选、TSV/Excel 可编辑词表导入导出、自动备份与撤销。
- **手动目录**：设置页可手动选择 EFT 游戏目录与汉化插件目录，自动保存并在下次启动沿用。
- **不改配置值**：只替换内存中的显示文字；快捷键、布尔值、枚举底层值及模组设置仍由 ConfigurationManager 原生逻辑读写。停用汉化只恢复英文显示，不卸载模组。
- **安全界面补丁**：默认只对已验证不会破坏菜单的 `OnGUI`、`DrawTips`、`DrawWindowHeader` 和 `OnGuiPostfix` 应用字面量翻译补丁，其余设置正文通过 `CollectSettings` 后置翻译。

更多界面：

| 词库校对 | 人工纠错 |
| --- | --- |
| ![词库校对](docs/screenshots/02-catalog.png) | ![人工纠错](docs/screenshots/03-edit.png) |

![设置与目录选择](docs/screenshots/04-settings.png)

日常使用与三步上手见 [使用说明-离线预翻译.md](使用说明-离线预翻译.md)。

## 仓库结构

```text
.
├─ plugin/                       ConfigurationManager 独立插件源码与词库
│  ├─ ConfigZhPlugin.cs            插件入口、词库加载、ConfigurationManager 适配
│  ├─ ControlAuto.cs               自动补译调度、文件监听、热重载与通知
│  ├─ UiTranslations.cs            固定界面文字映射
│  ├─ Xymphony.ConfigManagerZh.csproj
│  ├─ NuGet.Offline.Config        可选的空离线 NuGet 源配置
│  ├─ translations.tsv             内嵌的人工审校词库（base64 三列）
│  ├─ translations.user.template.tsv  用户词库空模板
│  └─ mods.disabled.template.tsv   模组级停用开关空模板
├─ manager/                      PySide6 桌面管理器（CM独立版品牌）
│  ├─ run_manager.py
│  ├─ bbex_manager/                主窗口、工作区、主题与词库导入组件
│  ├─ data/catalog.json            预生成的管理器词库 / 模组目录
│  ├─ assets/                      图标与界面资源
│  ├─ tools/                       开发、回归与界面验证脚本（不是构建必需）
│  ├─ requirements.txt
│  └─ version_info.txt             Windows 文件版本资源
├─ translator/                  本地离线翻译器源码
│  ├─ translator.py
│  ├─ ConfigZhTranslator.spec
│  ├─ glossary.tsv
│  └─ requirements.txt
├─ docs/screenshots/            当前版本的真实桌面界面截图
├─ licenses/                    第三方许可文本
├─ LICENSE.txt                  MIT
├─ THIRD-PARTY-NOTICES.md        第三方组件声明
├─ 使用说明-离线预翻译.md
└─ .gitignore
```

虽然插件构建产物的文件名沿用 `BetterBepInEx.ConfigZh.dll`，但它实际是 **CM独立版** 插件：GUID 为 `com.dsh.xymphony.configmanager.zh`，源码只依赖 `ConfigurationManager` 与 BepInEx 核心程序集，不调用 BetterBepInEx 的代码或菜单。

## 从源码构建

以下命令以 **Windows x64 + PowerShell** 为例。运行环境需要：

- .NET SDK 10（项目目标 `net10.0`）。
- Python 3.10 或更高版本（管理器界面使用 PySide6；翻译器使用 CTranslate2）。
- 本机已安装的 EFT/SPT、BepInEx 6 IL2CPP 与 ConfigurationManager 19.0.0，用于编译时引用程序集。

此仓库不包含 `BepInEx`、`ConfigurationManager`、游戏本体、翻译模型权重、离线自动词库缓存或任何发行版 EXE。编译插件只读取本机已安装的引用，不会把它们复制进仓库。

### 1. 构建插件 DLL

`plugin/Xymphony.ConfigManagerZh.csproj` 使用 MSBuild 属性 `EftRoot` 定位引用，默认是 `D:\EFT`。EFT 在其它位置时在命令行覆盖：

```powershell
cd plugin
dotnet build .\Xymphony.ConfigManagerZh.csproj -c Release -p:EftRoot="D:\EFT"
```

自定义目录示例：

```powershell
dotnet build .\Xymphony.ConfigManagerZh.csproj -c Release -p:EftRoot="E:\Games\EFT"
```

`EftRoot` 是包含 `EscapeFromTarkov.exe` 的目录。ConfigurationManager 的引用路径预设为：

```text
$(EftRoot)\BepInEx\plugins\sptushonka\ConfigurationManager\ConfigurationManager.dll
```

如果你的 ConfigurationManager 位于其它目录，请修改 [plugin/Xymphony.ConfigManagerZh.csproj](plugin/Xymphony.ConfigManagerZh.csproj) 中该 `<HintPath>`。

项目不依赖 NuGet 包，引用的是本机程序集；如果本机 NuGet 源不可用，可加：

```powershell
dotnet build .\Xymphony.ConfigManagerZh.csproj -c Release -p:EftRoot="D:\EFT" -p:RestoreConfigFile=NuGet.Offline.Config
```

构建结果位于 `plugin\bin\Release\BetterBepInEx.ConfigZh.dll`。本仓库的 `1.0.261225.2` 源码在 .NET SDK 10.0.405 下重建得到的 SHA-256 为：

```text
6308F60A1F21CFD3522F53661E12E118EBBFDF1800D4BF8798718124377CC8CE
```

要更新现有安装，只把这个 DLL 复制到：

```text
D:\EFT\BepInEx\plugins\XymphonyBepInEx.ConfigZh\
```

完整运行还需要发行包里的离线翻译器、模型、词库与说明文件。建议普通使用者直接下载 Releases 中的 CM独立版完整压缩包，并按包内说明安装。不要把本源码仓库的 `plugin` 文件夹与 bb版（BetterBepInEx 联动版）的 DLL 混装。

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

产物为 `manager\dist\XymphonyBepInExHan.exe`。发行时把它重命名为 `Xymphony的BepInEx汉化-CM独立版.exe` 并放到 EFT 根目录。`requirements.txt` 固定为 PySide6-Essentials 6.12.1 与 PyInstaller 6.22.3。

`manager\data\catalog.json` 已随仓库提供，是管理器的运行数据。`manager\tools\` 中的界面测试、截图和打包冒烟脚本是开发辅助，部分默认使用 `D:\EFT`、作者机的 EFT 测试镜像或 PyInstaller `dist_exe` 路径，需要按本机环境通过参数或环境变量指定；它们不是构建管理器的必需步骤。`tools\build_catalog.py` 需要额外的运行时扫描快照 `--inventory`，没有快照时请直接使用仓库中已经生成的 `catalog.json`。

### 3. 构建离线翻译器（可选）

发行包里的 `ConfigZhTranslator.exe` 由 PyInstaller 冻结。源码在 `translator/`；重新构建：

```powershell
cd translator
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean ConfigZhTranslator.spec
```

生成 `translator\dist\ConfigZhTranslator.exe`。发行布局中它位于插件目录的 `AutoTranslator\ConfigZhTranslator.exe`，并需要 `translator_assets\glossary.tsv` 与完整模型目录 `models\opus-mt-en-zh-ct2-int8\`。模型权重体积较大，不放进源码仓库；这些资产和第三方许可见 Releases 发行包与 `licenses/`、`THIRD-PARTY-NOTICES.md`。

### 4. 重建管理器词库目录（仅维护时）

`manager/data/catalog.json` 由运行时扫描快照与 `plugin/translations.tsv` 生成。拿到该快照后，可在 `manager/` 目录运行：

```powershell
python .\tools\build_catalog.py --inventory "D:\path\to\runtime_inventory.tsv"
```

日常翻译校对不需要重新生成它；人工修改写入游戏插件目录的 `translations.user.tsv` 或通过管理器编辑即可。

## 运行文件与优先级

发行版安装到 `D:\EFT\BepInEx\plugins\XymphonyBepInEx.ConfigZh\` 后，运行状态文件由插件和管理器共享：

| 文件 | 用途 | 是否提交到 Git |
| --- | --- | --- |
| `translations.tsv` | 内置人工审校词库（嵌入 DLL，同时供管理器读取） | 是，属于仓库 |
| `translations.user.tsv` | 用户纠错与补充，最高优先级 | 否，个人数据 |
| `translations.auto.tsv` | 自动翻译缓存，待复核 | 否，可再生成 |
| `translations.request.tsv`、`translations.status.json`、`translations.pending.tsv` | 自动翻译请求与运行状态 | 否，运行中产生 |
| `mods.disabled.tsv` | 被停用显示汉化的模组 GUID | 否，个人设置 |

译文优先级：**用户覆盖 > 人工审校 > 自动翻译 > 英文原文**。`.gitignore` 已排除缓存、构建产物和上述个人状态文件，但保留仓库中用于构建的模板与初始数据。源码仓库不包含发行包中的 428 条自动翻译草稿缓存。

## 发布与安装

1. 在 GitHub 仓库的 **Releases** 页面下载 CM独立版 ZIP（`Xymphony的BepInEx汉化-CM独立版-1.0.261225.2.zip`）；源码仓库本身不包含管理器 EXE、离线翻译器 EXE 与模型权重。
2. 关闭游戏、SPT 服务器和旧管理器，备份 `D:\EFT\BepInEx\plugins\XymphonyBepInEx.ConfigZh\translations.user.tsv` 等个人文件。
3. 先确认已安装原版 ConfigurationManager 19.0.0；把发行包的 `BepInEx` 文件夹与管理器 `Xymphony的BepInEx汉化-CM独立版.exe` 放到 EFT 根目录并合并。
4. 如同时安装了 BetterBepInEx，需要在 BetterBepInEx 的设置中把它自己的 **Use the new menu** 设为 `false`，让 F12 打开原版 ConfigurationManager 窗口。本插件不会自动改这个值。
5. 新安装或首次运行建议先看 [使用说明-离线预翻译.md](使用说明-离线预翻译.md)。插件日志关键字为 `[Xymphony汉化]`。

## 限制

- 只汉化 **ConfigurationManager 的 F12 配置窗口及其控件文字**。不改游戏 HUD、背包、任务、地图、弹出提示，也不代替游戏本体汉化模组。
- UI 字面量补丁只针对已测试的 ConfigurationManager 19.0.0；其它版本兼容性未验证。若窗口显示异常，把 `BepInEx\plugins\XymphonyBepInEx.ConfigZh\` 整个移出即可恢复原版。
- 自动翻译由本地模型生成，专有名词或语境不保证准确；配置项底层值不会因为翻译改变。
- 不是游戏内存中任意文本的全局翻译器：只处理 ConfigurationManager 扫描到的设置字段，以及在 F12 打开时能发现的已知界面字面量。
- 管理器只能离线预翻译已经存在的 `.cfg` 配置；首次安装、尚无 `.cfg` 的新模组要先进游戏，由插件发现文本后后台补译并自动刷新。

## 许可证与声明

- 本仓库中汉化插件代码、内置审校词库、管理器代码与译文采用 **MIT License**，见 [LICENSE.txt](LICENSE.txt)。
- 第三方组件（OPUS-MT 模型、CTranslate2、SentencePiece、NumPy、PyInstaller、PySide6/Qt 等）的许可与用途见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)，原文位于 `licenses/`。
- 本汉化包不是 Battlestate Games、SPT、BepInEx、ConfigurationManager 或 BetterBepInEx 的官方发布；相关名称与作品归各自权利人所有。
