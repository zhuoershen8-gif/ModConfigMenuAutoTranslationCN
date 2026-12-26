# 第三方组件与许可声明

“Xymphony的BepInEx汉化”（CM独立版，面向原版 BepInEx.ConfigurationManager 19.0.0 的 F12 菜单；插件 GUID `com.dsh.xymphony.configmanager.zh`，技术目录名 `XymphonyBepInEx.ConfigZh`）自己的插件代码、内置审校词库、自动翻译/热重载代码、管理器代码与译文以 **MIT License** 发布，全文见 `LICENSE.txt`。

本源码仓库不重复分发发行包中的二进制文件。发行包涉及以下第三方组件：

| 组件 | 版本 | 许可 | 在本包中的用途 |
| --- | --- | --- | --- |
| BepInEx.ConfigurationManager | 19.0.0 | 见其项目许可 | 游戏运行时的设置菜单宿主与编译引用；不放进本仓库或发行包 |
| OPUS-MT `Helsinki-NLP/opus-mt-en-zh`，`Zoowr/opus-mt-en-zh-ct2-int8` 量化副本 | 源模型 revision `408d9bc410a388e1d9aef112a2daba955b945255` | Apache-2.0 | 离线英译中小模型；完整来源和声明在插件的 `models/opus-mt-en-zh-ct2-int8/README.md`、`manifest.json`、`LICENSE` |
| CTranslate2 | 4.8.0 | MIT | 本地 CPU 翻译推理运行时，冻结在 `ConfigZhTranslator.exe` 中 |
| SentencePiece | 0.2.0 | Apache-2.0 | 模型分词运行时，冻结在 `ConfigZhTranslator.exe` 中 |
| NumPy | 2.2.6 | BSD-3-Clause | CTranslate2 的运行时依赖，冻结在 `ConfigZhTranslator.exe` 中 |
| PyInstaller | 6.16.0（翻译器）；6.22.3（管理器） | GPL-2.0-or-later，附允许分发打包应用的 bootloader 例外 | 仅用于生成 Windows 单文件可执行程序，不修改其源码 |
| PySide6-Essentials / shiboken6 | 6.12.1（Qt 6.12.1） | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only（三选一） | 仅用于管理器桌面界面；Qt/Shiboken 运行库以 PySide6 wheel 形式随管理器单文件包分发 |
| CPython 运行时与标准库 | 3.10 | PSF License | 随两个 PyInstaller 单文件 EXE 解包运行 |

说明：

1. 为使程序可独立运行，PyInstaller 单文件包会在运行时解包 Python 解释器、Qt 平台插件及所选的系统运行库。这些第三方组件的版权归各自作者所有；它们不表示对本汉化包或机翻译文作出任何担保。
2. PySide6 的 Qt for Python 采用 LGPLv3/GPLv2/GPLv3 三许可；本发行包选择按 LGPLv3 分发 Qt 运行库。管理器的完整 Python 源码随 `manager/` 提供，允许用户检查、修改、替换界面代码并重新打包；`licenses/` 附 LGPL-3.0 与 PyInstaller COPYING 原文。Qt 官方网站与文档：<https://www.qt.io/>、<https://doc.qt.io/qtforpython-6/>。若需重新链接 Qt，请按 `README.md` 的 PyInstaller 命令重新构建。
3. PyInstaller 的打包不会改变本包自身的 MIT 授权；PyInstaller 程序源码按其 GPLv2+exception 条款分发，见 `licenses/PyInstaller-COPYING.txt`。
4. 本包**不包含** BetterBepInEx、BepInEx、SPT、Escape from Tarkov、Harmony、ConfigurationManager 或目标模组的程序文件。它们只是本机游戏目录里已安装并被本插件引用的依赖；请遵守各项目自己的许可与使用条款。
5. 自动翻译结果是机器生成的参考译文，可能不准确或不自然，应由使用者自行判断。BepInEx、SPT、Escape from Tarkov、ConfigurationManager 及其模组均为各自作者作品，本包不是官方发布。

如需替换或重建，见仓库根目录 `README.md` 的“从源码构建”。
