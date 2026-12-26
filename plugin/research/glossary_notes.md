# BetterBepInEx / SPT 离线英→简中术语表研究说明

## 1. 交付与计数

- 候选表：[glossary_candidates.tsv](glossary_candidates.tsv)，UTF-8 无 BOM、LF、无表头，每行 5 列 TAB：`English canonical term | 简体中文 | 建议 pattern | 适用 kind | 注意事项`。
- **共 180 条**（上限 180）。分类：武器/改装/配装 38、弹药/护甲/医疗 37、投掷物 6、商人/跳蚤市场 18、战局/地图/撤离 23、物资/容器/状态 30、界面设置 23、补充高频 5。
- pattern：`exact` 130 条、`term` 39 条、留空 11 条。留空项只作人工术语/上下文参考，不建议交由自动匹配器直接替换。
- 来源与方法：解码仓库中的 `plugin/translations.tsv`（base64 三列 kind/source/zh，共 1215 条），按 kind 与英文原文全等/词边界交叉检索；所有 `exact`、`term` 行均经脚本确认在对应 kind 的审校英文及中文中同时找到匹配，未出现凭记忆补词。未写入运行时上下文文件，也未改动任何翻译、配置或代码。
- 匹配建议：优先整条 `exact`；其次按 kind 过滤并长词优先的 `term`（大小写不敏感、英文词边界）；空 pattern 词条由人工/模型按上下文处理。`term` 是候选建议而非无条件全库替换清单，下面列出的禁用词必须同步启用。

## 2. 优先保护的高价值短语（约 30 项）

| # | English | 已审校简体中文 | 用法要点 |
|---:|---|---|---|
| 1 | Body | 枪身 | 仅武器部件/预设 option；伤害语境是身体/肉体 |
| 2 | Body Only | 仅肉体伤害 | 伤害作用域 option，不可直译“仅身体/仅枪身” |
| 3 | On Text | 开启并显示文字 | 联合 option 值，必须整条优先于 On/Off |
| 4 | Unload Mag Speed | 弹匣退弹速度 | 强制译法，不是“卸载弹匣速度” |
| 5 | Reload Mag Speed | 弹匣装填速度 | Reload=装填，不是重新加载 |
| 6 | Patron | 膛内弹药 | 枪膛内那一发，不是赞助人/版税 |
| 7 | Use trader barters | 使用商人以物易物 | 整条强制保留 |
| 8 | Barter | 以物易物 | 不是物物交换/易货/交易 |
| 9 | ShowTraderIcon | 显示购自商人的物品图标 | 不是“显示商人图标” |
| 10 | Enable Flea | 启用跳蚤市场 | Flea 在 EFT 为跳蚤市场 |
| 11 | flea price tags | 跳蚤市场价格标签 | 不是“跳蚤价格标签” |
| 12 | trader item lock | 商人物品锁定 | 不是“商人锁定” |
| 13 | mod icons | 配件图标 | 武器改装语境，非模组图标 |
| 14 | mod slots | 配件槽位 | 武器预设语境，非模组槽位 |
| 15 | preset screen | 预设界面 | 枪械预设/改枪界面 |
| 16 | Quick buy also assembles | 快速购买同时组装 | 配枪语境 assemble=组装 |
| 17 | Armor damage | 护甲伤害 | 属性词；对照片名 BodyArmorColor |
| 18 | BodyArmorColor | 防弹衣颜色 | 整条强制，不能套 Armor=护甲 |
| 19 | Penetration Power | 穿透力 | 不写穿透能力/穿甲值 |
| 20 | Misfire chance | 哑火概率 | 不写失火/走火 |
| 21 | Fuse arming | 引信解除保险 | 不是“武装引信” |
| 22 | in-raid | 战局内 | 不是突袭内 |
| 23 | LootableContainerColor | 可搜刮容器颜色 | Lootable=可搜刮，非可掠夺/掉落 |
| 24 | SecureContainersColor | 安全箱颜色 | 不写安全容器/保险箱 |
| 25 | EnergyElementsColor | 能源元件颜色 | Energy 的特殊例外，非“能量元件” |
| 26 | Infinite Hydration | 无限水分 | 不写补水/水分值 |
| 27 | stash | 仓库 | 与 Hideout 藏身处不同 |
| 28 | Recoil | 后坐力 | 不写反冲/后座力 |
| 29 | Show build cost panel | 显示配装成本面板 | 详见受控异译规则 |
| 30 | Customs / GroundZero / Streets | 海关 / 中心区 / 塔科夫街区 | 地图 section 专用译名，不作普通词 |

其他同样建议整条优先保护：`Show attached items (Not buyable)`→显示已安装物品（不可购买）；`WeaponDOF Weapon Blur`→武器景深枪身模糊；`Open receiver`→打开接收器（电子设备语境）；`Soft blunt reduction`→软甲钝伤减免；`Weapon Name`→武器名称；`Infinite Stamina`→无限耐力；`Stamina Never Drains`→耐力永不消耗；`Infinite Energy`→无限能量；`ContainerLootcount`→容器战利品数量；`EnableLooseLoot`→启用散落战利品；`ObservedLootItemColor`→已观察战利品颜色；`Show flea price tags`→显示跳蚤市场价格标签；`ShowTraderIcon`→显示购自商人的物品图标。

## 3. 应禁用的误匹配

| 英文/词族 | 推荐上下文译法 | 禁用/慎用 | 判定规则 |
|---|---|---|---|
| Body | 枪身（武器部件）；身体/肉体（伤害） | 全库一律“枪身”；把生命值译成枪身 | 仅武器部件/预设 option，或 `Weapon Blur` 复合项；伤害部位优先身体/肉体/全身；裸词不设 term |
| Extract / Extraction | （无审校直接词例，候选“撤离/撤离点”，须人工） | 提取、抽取、摘录、采掘、出口 | 审校表检索不到该英文词；不要自动替换，更不可把撤离语境直接绑为“提取” |
| Raid | 战局 | 突袭、袭击、副本、团本 | in-raid/raid timer/raid exit/before raid 优先；裸词不设 term |
| Armor | 护甲（伤害/耐久/等级）；防弹衣（BodyArmor）；插板（plate）；软质护甲（soft armor） | 一律盔甲/装甲/护甲值；把 BodyArmorColor 写成护甲颜色 | BodyArmorColor 整条；其余按属性/装备语境 |
| Stock | 仅 `stock menu`=原版菜单 | 库存、股票、枪托（本审校表无直接词例） | 已审校句语义是“未装模组的原版菜单”；武器枪托/库存等义未审校，必须人工 |
| Barter | 以物易物 | 物物交换、易货、交易（作统称） | Barter items 用“以物易物物品”；Use trader barters 整条 |
| Loot | 名词战利品；动词/流程搜刮 | 一律掉落物、掠夺、哄抢 | Lootable=可搜刮；loose loot=散落战利品；LootItem=战利品 |
| Container | 通用容器；Secure Container=安全箱；Storage Container=储物容器 | 集装箱、货柜、盒子；把安全箱写成安全容器 | 专用复合项先整条；裸词不设 term |
| Mod | 模组（插件/功能集合）；配件（武器/预设语境） | 一律模块；把武器配件写成模组 | mod icons/slots/dropdowns、attached mods、weapon parts、modding 用配件；Enable Mod/Mods list 用模组 |
| Slot | 槽位（背包/配件/布局）；格位（grid 格子） | 插槽、时段、位置 | Slot caption=槽位标题；Slot name=槽位名称；背包枪械槽位；裸词不设 term |
| Mag | 弹匣 | 杂志、期刊、磁铁、弹夹（规范译不用“弹夹”） | Repo 仅以 Reload/Unload/Enable... 整条保护；裸 Mag 不入 term |
| DC | 无法确定，保留原样或人工 | 不预设“直流电/中继/伤害控制” | 审校表作为独立缩写零例，不纳入自动表 |
| BP | 无法确定，保留原样或人工 | 不预设“防弹插板/血压/蓝图” | 同上；不能凭常识写为已审校 |
| PC | 无法确定，保留原样或人工 | 不预设“个人电脑/玩家角色/聚碳酸酯” | 同上 |
| Stamina | 耐力（生理状态条） | 体力、精力、耐力值 | Infinite Stamina / Stamina Never Drains 先整条保护 |
| Energy | 能量（生理状态） | 精力、能源、能量值 | 例外：EnergyElementsColor=能源元件颜色 |
| Hydration | 水分（生理状态） | 水合作用、补水、水分值 | Infinite Hydration=无限水分 |

另禁：`Patron`→赞助人/版税；`On Text`→开启文字/打开文本；`Unload Mag Speed`→卸载弹匣速度/卸下弹匣速度；`Fuse arming`→武装引信；`ShowTraderIcon`→显示商人图标；`trader items`→交易员物品；`raider` 与 `Raid` 不可混；`Barter`→易货；`Armor damage`→盔甲受损。

## 4. 必须启用上下文/整条规则的词

1. **通用选项只准 exact，不得设 term**：`On`=开启、`Off`=关闭、`Toggle`=切换、`Hold`=按住、`Auto`=自动、`Default`=默认、`Manual`=手动。尤其 `On Text`=开启并显示文字 必须先于 `On` 整条匹配；`Auto` 勿误套进其他词；`Custom` 不作为自动 term（会撞 customer/customs）。补充高频 `Recoil` 可作 description/option 的前置 term；`Weapon`、`ergonomics` 只给空白 pattern 的人工规范，不自动替换。
2. **`offer` 一词语境三分**：`cheapest flea offer` 原译“从跳蚤市场最便宜的报价中购买”；`offer price` 的已审校描述译“挂单价格”；`before add offer`→“添加挂单前”。因此本表只收 `offer price`、`add offer` 两条描述短语，未收裸 offer/flea offer，禁止全库把 offer 替换为“挂单”。
3. **trader only view 不可按词拼接**：独立名称 `Default to trader only view`=默认仅显示商人物品；描述中完整语段原译为“在仅显示商人物品的视图中”。整条/整句处理优先，勿把“仅显示商人物品视图”硬拼进原句。
4. **Build cost 受控异译，不要全局统一**：`Build Cost` 在 section 中原文实际为 `3. Build Cost`，原译 `3. 配装费用`，本表用 only-section 的 `term` 允许序号前缀；`Show build cost panel`=显示配装成本面板，而 `Build cost font size`=配装费用字体大小、`Build cost panel offset`=配装费用面板偏移。不要设裸 build cost term（会覆盖“成本/费用”两套已审校字样）。
5. **FiR / non-FiR**：section 的 `FiR & non-FiR stacking...` 原译“战局内获得与非战局内获得物品堆叠……”；描述中 FiR=战局内获得（FiR），non-FiR 常译“战局内未获得的”、也可说“非 FiR”。整句翻译，不自动拆换；不要写“战局中找到/出货”。
6. **`stock` 只有 `stock menu`有审校证据**：原译“原版菜单”（brings back the stock menu=恢复原版菜单）。Stock 的股票/库存/枪托义未审校，保留人工；不要把 stock menu 翻成库存菜单。
7. **地图 section 专用**：Customs=海关、Factory=工厂、FactoryNight=夜间工厂、GroundZero=中心区、Interchange=立交桥、Labs=实验室、Lighthouse=灯塔、Reserve=储备站、Shoreline=海岸线、Streets=塔科夫街区、Woods=森林。只限 section；裸 Factory/Woods 等不作正文泛词 term。
8. **受控用词差异不要擅自归一**：`Gym Radio` 的 section=健身房电台、desc=健身房收音机；`Rest Space Radio` 的 section=休息区电台、desc=休息区收音机；`Repair kit items` 名称条=维修包物品，FiR 描述中有“维修工具包物品”。逐条/按 kind 保护，不要全语料硬替换为单一体。
9. **`Weapon` 万能泛词禁自动 term**：裸词按常见义为“武器”，但 `WeaponDOF Weapon Blur` 已审校 Weapon 为“枪身”，武器深度景深的复合键另有“武器景深”。先保护专用复合项，正文/名称遇泛指才用“武器”。
10. **`ergonomics` 只作人工全称参考**：审校正文实际出现的是简称 `ergo`，原译“人体工学”；完整英文 `ergonomics` 未见直接词例。表中已注明，建议人工确认，不直接自动匹配。
11. **未找到审校词例的优先 EFT 词**：独立 token 检索 `Scav`、`PMC`、`Boss`、`chamber`、`caliber`、`door`、`extraction` 在本次审校主表均零命中；`Extract`、`DC`、`BP`、`PC` 也无独立审校证据。因此未为这些词编造已审校映射。可留原文或使用全称/上下文人工审定（例如撤离语境优先已审校的 `Exfil`=撤离点系列）；若后续在运行时/其他审校稿找到证据，再补表，不应把候选释义写成已审校。

## 5. 验证示例（英文→期望中文术语）

以下 22 条均可由交付 TSV 及审校证据复核（括号标出关键上下文）：

1. `On Text`（option）→ **开启并显示文字**
2. `Body`（武器/预设 option）→ **枪身**
3. `Body Only`（damage option）→ **仅肉体伤害**
4. `Unload Mag Speed` → **弹匣退弹速度**
5. `Reload Mag Speed` → **弹匣装填速度**
6. `Patron` → **膛内弹药**
7. `Use trader barters` → **使用商人以物易物**
8. `Barter` → **以物易物**
9. `ShowTraderIcon` → **显示购自商人的物品图标**
10. `Enable Flea` → **启用跳蚤市场**
11. `flea price tags`（description）→ **跳蚤市场价格标签**
12. `trader item lock`（description）→ **商人物品锁定**
13. `mod icons`（description）→ **配件图标**
14. `mod slots`（description）→ **配件槽位**
15. `preset screen`（description）→ **预设界面**
16. `Quick buy also assembles` → **快速购买同时组装**
17. `Armor damage`（name/description）→ **护甲伤害**
18. `BodyArmorColor` → **防弹衣颜色**
19. `Penetration Power` → **穿透力**
20. `Misfire chance` → **哑火概率**
21. `Fuse arming` → **引信解除保险**
22. `in-raid`（description）→ **战局内**
23. `LootableContainerColor` → **可搜刮容器颜色**
24. `SecureContainersColor` → **安全箱颜色**
25. `EnergyElementsColor` → **能源元件颜色**
26. `Infinite Hydration` → **无限水分**
27. `stash`（description）→ **仓库**
28. `Recoil`（option/description）→ **后坐力**
29. `Show build cost panel` → **显示配装成本面板**
30. `GroundZero`（section）→ **中心区**

注意示例中的 `On Text`、`Body Only`、`ShowTraderIcon`、`Unload Mag Speed` 等应先于任何短词/通用词规则命中；`Mod`、`Slot`、`Armor`、`Raid` 等裸词仅作人工校验基准，不应当被实现成无条件替换。
