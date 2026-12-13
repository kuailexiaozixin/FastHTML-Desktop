# Changelog

# Changelog

## 0.2.106 — `window.getState` 富化（深化：fullscreen + 宿主显示器索引）（2026-12-12）

**生态位深化**：窗口组写面已齐（setSize/setPosition/setFullscreen/setMonitor），
但读面 `getState` 仍是最初的五字段——不知道窗口是否全屏、宿在本机第几块屏。
本轮加两键（纯加法）：

- `fullscreen`：窗口当前全屏态（0.2.94 显式设置的可观测对偶）；
- `monitor`：宿主屏索引（进 `getAllMonitors` 列表的下标）；中心判定与
  getMonitor 共用 `_hosting_index`（完全离屏取最近——两面永远一致，判据钉死）；
  屏幕不可用时为 `null`——getState 本身不因取不到屏而失败。

**测试**（`tests/test_window_set_geometry.py` +5 条判据 + labels 精确断言更新，RED→GREEN，变异自证）：
fullscreen 双态反映、双屏索引正确、索引与 getMonitor/getAllMonitors 三方一致、
无屏时 monitor=null 而其余字段照常、离屏取最近索引；
labels 测试的精确字典同步加两键（假单屏下 monitor=0 确定性）。

全量：`1541 passed, 2 skipped`（0.2.105 基线）→ 加 5 条后 `1546 passed, 2 skipped`。

## 0.2.105 — download_dir 根治（深化：更新下载改走 app_data_dir 派生）（2026-12-12）

**根源修复**：0.2.103 续传开发中发现端到端测试把下载写进真实用户的
`~/Downloads`——`Settings.download_dir` 硬派生自 `Path.home()`，
与 XDG 隔离杠杆无关。本轮从框架侧根治（行为变更，面向升级者明示）：

- `download_dir` 改为 `app_data_dir / "downloads"`（XDG 优先、平台根）：
  更新工件改与应用其他数据同居；测试经 XDG_DATA_HOME 免费隔离；
- 既有测试中为绕旧派生而打的 monkeypatch 随之撤下，改由派生本身隔离
  （端到端续传判据在真实派生下全绿即证明）；
- 升级注意：此前下到 `~/Downloads` 的更新残片不会被自动迁移（续传会从
  新位置从零拉取；`~/Downloads` 里的旧 .part 可手动删除）。

**测试**（`tests/test_settings_download_dir.py` 3 条新判据 + 既有下载套件回归，变异自证）：
派生等式 `download_dir == app_data_dir / "downloads"`；XDG 下落在 tmp 内；
不再等于 `Path.home() / "Downloads"`。

全量：`1538 passed, 2 skipped`（0.2.104 基线）→ 加 3 条后 `1541 passed, 2 skipped`。

## 0.2.104 — archive 索引审计与修正（文档：归档索引指向与数字对齐）（2026-12-12）

**文档审计**：`docs/archive/README.md`（归档索引）逐项对文件系统核查，
发现两处硬伤并修正（无代码改动）：

- 索引末行指向 `../README.md`——`docs/README.md` **不存在**（死链）；
  改为仓库根 `../../README.md`，并列出 TAURI-BENCHMARK 与 API-GUIDE
  两份现行入口（目标存在性已逐个 `Test-Path` 复核）；
- REGRESSION-TEST-REPORT 行的「已被 40+ 个提交超越」严重过时
  （如今相隔百余版本），改为不写死版本距离的历史表述。

其余核查通过、无需改动：索引覆盖全部 10 份归档文档（无漏无多）；
活文档对 archive 的引用仅剩仓库根 README 的历史指针一处（正当用途）。

**核验**：修正目标路径逐个存在性验证；变异自证：把修正后的指针改回
错误路径后 grep 判别仍有效，恢复后复核一致。

全量：`1538 passed, 2 skipped`（0.2.103 基线，文档轮无新增测试）。

## 0.2.103 — 更新下载断点续传（深化：Range 恢复，终验不变）（2026-12-12）

**生态位深化**：此前下载中断（崩溃/断网/取消）后从零重来——大安装包在
弱网下可能永远下不完。续传的安全性由既有终验保证：恢复拼接的文件仍须
通过完整 SHA-256 才会被接受，任何拼接错误都只以「完整性校验失败」收场。

- 残留 `.part` 在下次下载时以 `Range: bytes=<已下字节>-` 续传（仅 206 响应
  才追加；服务器忽略 Range 回 200 时截断重下）；
- 取消/超时/联网失败**保留** `.part` 供下次续传（不再删除）；哈希不符才删；
- **完整的 `.part`**（下完未重命名时崩溃）在本地直接验哈希、免请求接受；
- 进度数值（downloaded/total）计数从已下字节起算。

**过程如实记录**：开发中发现本轮新增的端到端测试把下载写进了真实用户的
`~/Downloads`（`download_dir` 硬派生自 `Path.home()`，不受 XDG 隔离）——
已清理全部泄漏工件，并把夹具改为 monkeypatch `download_dir` 到 tmp；
同轮另有两处假 Client 签名因新增 `headers` 参数落后，一并更新。

**测试**（`tests/test_update_progress_events.py` +6 条轮转判据，RED→GREEN，变异自证）：
fresh 无 Range 头；206 据 Range 续传完成且 .part 正确重命名；服务器忽略
Range 时截断重下（垃圾残片不入结果）；续传后哈希不符删残片且无目标文件；
取消保留残片；完整残片本地验证零请求。

全量：`1532 passed, 2 skipped`（0.2.102 基线）→ 加 6 条后 `1538 passed, 2 skipped`。

## 0.2.102 — 活文档时效性审计与修正（文档：四篇活文档逐项对代码）（2026-12-12）

**文档审计**：README 刷新（0.2.101）后，其余四篇活文档自 0.2.41 起未跟进。
逐篇通读并对代码（`__all__`、settings 键、pyproject extras、lifecycle 事件、
注册表计数）核查，修正全部坐实的过时主张（无代码改动）：

- **API-GUIDE**：§1 补 `Plugin`（`__all__` 现含）；`Bridge.emit` 签名补
  `window=None` label 路由；window 组命令表补 0.2.91+ 六条
  （setSize/setPosition/setFullscreen/getMonitor/getAllMonitors/setMonitor，
  共 12 条）；补 `[capabilities]` 声明写法与 per-window 收窄两条契约。
- **ARCHITECTURE-MAPPING**：「updater not carried (MVP)」已不实——改为
  Borrowed + extended（签名/渠道/调度，逐版标注）；installer 行补
  deb/appimage/rpm 可配；新增 Post-mapping evolution 附录
  （门控/多窗口/插件化十二站点/更新器加深/窗口面补齐）。
- **DEPENDENCY-REVIEW**：extras 表补 signing/shortcuts/tray 三条
  （0.2.60–0.2.77 新增）与 all 的现行构成；加版本快照说明
  （tomli 未声明一条经核仍准确，原样保留）。
- **ARCHITECTURE-AND-INTEGRATION**：系早期复盘快照——加历史横幅并指向
  现行活文档（MAPPING + BENCHMARK），原文数字保留为当时记录不改写。

**核验**：修正点逐项 grep 复核（过时字符串清零、新主张在位）；
变异自证：翻转 API-GUIDE 的 setMonitor 词条后 grep 判别有效、恢复复核一致。

全量：`1532 passed, 2 skipped`（0.2.101 基线，文档轮无新增测试）。

## 0.2.101 — README 全面刷新（文档：与 0.2.41 后的六十余个版本对齐）（2026-12-12）

**文档刷新**：README 上次更新于 0.2.41，此后约六十个版本的功能面从未进入
首页文档。本轮全面重写对齐现状（无代码改动）：

- 删除过时主张：`v0.1.0` 发布状态措辞、"两事件"生命周期说法（现为 7 事件）、
  forge build 的 `(exe/dmg/deb)` 旧表述；
- 新增 **Official plugins 目录表**（12 插件：命名空间/能力/可选 extra）与
  **Everything is a plugin 十二站点**清单；
- 新增 **Windows** 小节：multi-window label 寻址、window 组完整几何面
  （setSize/setPosition/setFullscreen/getMonitor(s)/setMonitor）、
  per-label 几何持久化；
- 新增 **Updates** 小节：渠道 `{channel}` 占位、Ed25519 provenance、
  定时检查与退避、checkOnStartup、进度事件字段；
- 安全节补 `forge.toml [capabilities]` 声明式写法与 per-window narrowing；
- 状态行更新为当前数字：`gap_open = 0`、`gap_closed = 28`、测试 1,532 全绿。

**核验**（README 主张逐项对代码 grep）：过时字符串清零（v0.1.0/两事件/exe-dmg-deb
旧表述）；关键主张在位（十二插件命名空间、24 条命令、1,532、gap_open = 0、
`__forge_window_state:<label>`、`linuxFormat`、Ed25519）；变异自证：
测试数字翻转后 grep 判别仍有效、恢复后复核一致。

全量：`1532 passed, 2 skipped`（0.2.100 基线，文档轮无新增测试）。

## 0.2.100 — setSize 按宿主屏边界 clamp（深化：几何写入的正确性边界）（2026-12-12）

**生态位深化**：`setSize` 此前只做参数校验（[120,16384]），把 4000×3000
写到 1920×1080 的屏上窗口大半出屏——恢复时会被 clamp、写时不会，语义
不一致。本轮写时就按宿主屏 clamp，且与恢复共用同一条规则：

- `window_state.clamp_size(w, h, sw, sh)` 抽为框架唯一 clamp 公式
  （`restore()` 改用之，行为逐字不变）；
- `setSize` 先 resize、再按**新中心**判定宿主屏、超限二次 resize 到屏内，
  回报新增 `clamped` 布尔与最终 `width`/`height`（返回形状：
  `{persisted, clamped, width, height}`）；
- 无屏可依时保持请求尺寸（clamped=False，不报错）；
- 落盘的是 clamp 后的尺寸——restore 幂等重认（判据钉死）。

**测试**（`tests/test_window_set_geometry.py` +5 条 clamp 判据并更新 5 处返回形状断言，RED→GREEN，变异自证）：
超限两段 resize 与 clamped 回报、界内不触发、双屏按中心宿主 clamp、
无屏保持原尺寸、clamp 后尺寸落盘可恢复；夹具默认装 16384×16384 假屏
使既有边界判据不受影响。

全量：`1527 passed, 2 skipped`（0.2.99 基线）→ 加 5 条后 `1532 passed, 2 skipped`。

## 0.2.99 — `window.setMonitor`（深化：把窗口居中移到指定显示器）（2026-12-12）

**生态位深化**：能查「在哪块屏」（getMonitor）却不能「去哪块屏」——
Tauri 的 window API 有 setPosition 按显示器定位。本轮补上（注册表 23→24、window 组 11→12）：

- `window.setMonitor {monitor, window?}` → `{"persisted": bool}`：
  索引校验严格 int（bool 不是 int），越界 `INVALID_PARAMS` 点名台数；
- 位置：目标屏中心（窗口保持尺寸；大于屏时对齐原点，永不负偏移）；
- 写后即落盘（write-through，同 setSize/setPosition 纪律，按本窗口 label 的键）；
- 无屏时与 getMonitor 同口径 `MONITOR_UNAVAILABLE`（校验顺序：解析窗口
  → 取屏 → 校验索引）。

**测试**（`tests/test_window_set_geometry.py` +15 条判据，RED→GREEN，变异自证）：
居中数学逐坐标核对（含大窗对齐原点）、set 后 getMonitor 一致性、坏索引类型
参数化 4 拒、越界 3 形态拒、缺字段拒（全部零 move 副作用）、label 只动目标、
落盘分键、persisted 回报、门控随组、window 组 12 条计数钉死。

全量：`1512 passed, 2 skipped`（0.2.98 基线）→ 加 15 条后 `1527 passed, 2 skipped`。

## 0.2.98 — `window.getAllMonitors`（深化：完整屏幕清单，与 getMonitor 同形）（2026-12-12）

**生态位深化**：`getMonitor` 回答「窗口在哪块屏」，但「本机一共几块屏、
各是什么布局」无从查询——多屏工作区分配、跨屏拖拽都要这份清单。
Tauri 的 window API 有 availableMonitors。本轮补上（注册表 22→23、window 组 10→11）：

- `window.getAllMonitors {}` → `[{x, y, width, height, scaleFactor}]`，
  按平台顺序；与 `getMonitor` **共用同一描述逻辑**
  （`_describe_screen`，判据钉死 list 条目与单查结果同形）；
- 共用 `_screens()` 取数：无屏或 pywebview 不可用同为
  `MONITOR_UNAVAILABLE`，与单查一致；
- 门控随 window 组。

**测试**（`tests/test_window_set_geometry.py` +5 条判据，RED→GREEN，变异自证）：
三屏清单顺序+字段逐一核对、清单条目与单查结果同形、无屏 unavailable、
无 pywebview unavailable、门控随组。

全量：`1507 passed, 2 skipped`（0.2.97 基线）→ 加 5 条后 `1512 passed, 2 skipped`。

## 0.2.97 — `window.getMonitor`（深化：窗口宿主显示器查询）（2026-12-12）

**生态位深化**：此前没有任何面能告诉 JS「这个窗口在哪块屏幕上」——
多显示器布局（把窗口固定在副屏、按屏分配工作区）无从表达。Tauri 的
window API 有 currentMonitor，本轮补上（注册表 21→22、window 组 9→10）：

- `window.getMonitor {window?}` → `{x, y, width, height, scaleFactor}`；
- 归属以窗口**中心**判定（跨界窗口算中心所在屏）；完全离屏报**最近屏**
  （中心距离），不猜测；
- 无屏或 pywebview 不可用 → `MONITOR_UNAVAILABLE`（环境事实，与坏
  label 的 `INVALID_PARAMS` 区分）；
- `scaleFactor` 取屏幕的 `scale` 属性，缺失默认 1.0。

**测试**（`tests/test_window_set_geometry.py` +9 条判据，RED→GREEN，变异自证）：
双屏归属、跨界取中心、离屏取最近、scale 透传与默认、label 寻址只动目标、
未知 label 拒、无屏/无 pywebview 双 unavailable、门控随组。
屏幕列表经 `sys.modules["webview"]` stub 注入——方法内 import 的缝正是为此。

全量：`1498 passed, 2 skipped`（0.2.96 基线）→ 加 9 条后 `1507 passed, 2 skipped`。

## 0.2.96 — 启动即检查选项（深化：checkOnStartup 首轮立即执行）（2026-12-12）

**生态位深化**：定时检查的首次轮询要等满一个间隔——间隔设为 3600 秒时，
开机后一小时内永远不知道有新版。Tauri 的 updater 检查在启动时执行。
本轮加显式开关，默认不变：

- `[applicationUpdate] checkOnStartup`（新键，_KNOWN_TABLES 登记，bool 类型校验）；
- 开启且已启用调度时，线程第一轮**不等待**直接轮询（仍在调度线程里，
  Application 构造永不阻塞于网络）；
- 构造参数 `check_on_startup` 覆盖设置（None 时读设置）；
- 首轮失败照常走 0.2.88 退避不影响后续轮询。

**测试**（`tests/test_update_scheduling.py` +8 条判据，RED→GREEN，变异自证）：
settings 解析四态（值/默认关/坏类型拒/_KNOWN_TABLES）；
启动首检在 3600s 间隔下立即 emit（不可能靠等间隔）；无首检时 0.3s 内零轮询；
构造关覆盖设置开；首轮抛错后调度存活并在下轮发出。

全量：`1490 passed, 2 skipped`（0.2.95 基线）→ 加 8 条后 `1498 passed, 2 skipped`。

## 0.2.95 — 更新进度事件端到端验证 + 载荷富化（深化）（2026-12-12）

**验证深化**：下载进度经桥 emit 的链路（0.2.40 节流 + Application 构造接线）
此前只有 updater 单元级判据，「桥调用 download → 进度事件到达 JS」这条
组合路径无人钉住。本轮端到端钉死，并给载荷加原始字节字段：

- 进度载荷新增 `downloaded` / `total`（整数，长度未知时 total=0）与既有
  `sizeShow` / `percentage` 并存（加法字段，消费方零破坏）；
- 终态 100% 与单调不减的既有保证在端到端路径上复验；
- 未知长度时事件仍发（total=0），终态仍 100%。

**测试**（`tests/test_update_progress_events.py` 3 条判据，RED→GREEN，变异自证）：
经桥 `applicationUpdate.download` 的完整下载（stub release + 流式响应）：
事件集含进度事件、百分比单调、终态 100、数值字段终值等于载荷长；
未知长度同理（total=0）；载荷键集恰为四键不多不少。
过程发现：`select_asset` 要求资产名含平台 token（`windows` 等），
测试资产名据此修正（`app-windows.exe` 形态）。

全量：`1487 passed, 2 skipped`（0.2.94 基线）→ 加 3 条后 `1490 passed, 2 skipped`。

## 0.2.94 — `window.setFullscreen`（深化：显式幂等的全屏设置）（2026-12-12）

**生态位深化**：window 组此前只有 `toggleFullscreen`（翻转）——「确保当前
是全屏」「确保当前是窗口」这种确认式调用无从表达（连翻两次含义相反）。
本轮加显式设置（Tauri window API 的 `setFullscreen(bool)`）：

- `window.setFullscreen {fullscreen: bool, window?}` → bool；
- **幂等**：状态已符合目标时是 no-op（不调 toggle）——「set true 两次」
  保持全屏且只切一次（探针断言 toggles==1），这正是 toggle 做不到的；
- 非 bool 拒绝（`yes`/1/0/None 参数化）；缺字段拒绝；label 寻址与门控
  与兄弟命令一致；
- 核心注册表 21 条（window 组 9 条），三处计数判据同步更新。

**测试**（`tests/test_window_set_geometry.py` +9 条判据，RED→GREEN，变异自证）：
真→进全屏；set-true 两次只切一次（幂等）；已是窗口 set-false 零切换；
已全屏 set-false 退出；坏类型 参数化 4 拒且零切换；缺字段拒；
label 寻址只动目标；未知 label 拒；门控随 window 组。

全量：`1475 passed, 2 skipped`（0.2.93 基线）→ 加 9 条后 `1487 passed, 2 skipped`。

## 0.2.93 — `system.getAppInfo` 富化（深化：窗口计数/标签 + 插件清单）（2026-12-12）

**生态位深化**：`getAppInfo` 此前只回身份三件套（name/version/frameworkVersion）——
JS 侧想知道「现在几个窗口、都有哪些插件」只能绕道别的面。本轮加三个键
（纯加法，历史键逐字不变）：

- `windows`：注册表窗口数（无注册表时按主窗口存在与否 1/0）；
- `windowLabels`：label 列表，**主窗口强制前置**（与注册顺序无关）；
- `plugins`：已注册第三方插件命名空间（经新 setter seam 注入，
  provider 抛错时降级为空列表，绝不炸 getAppInfo）。

**测试**（`tests/test_system_get_app_info.py` 8 条判据，RED→GREEN，变异自证）：
历史键逐字不变；独立服务三态（无窗口 0/有窗口 1·[main]/provider 抛错降级/
provider 生效）；Application 接线两态（插件清单 sql、双窗口计数与标签）；
**主窗口后注册时仍前置**（顺序强制判据）。

全量：`1467 passed, 2 skipped`（0.2.92 基线）→ 加 8 条后 `1475 passed, 2 skipped`。

## 0.2.92 — 几何写入即时落盘（深化：write-through 持久化，崩溃不丢几何）（2026-12-12）

**生态位深化**：0.2.91 的 setSize/setPosition 只改窗口、几何要等 closing
才落盘——窗口崩溃在两次 resize 之间，重启就回到旧几何。本轮写入即落盘：

- `WindowStateManager.save_now(window) -> bool`：可回报的保存（save() 委托之，
  行为不变）；None/坏 getter/存储失败皆 False，debug 日志同前；
- `SystemService` 经 `set_geometry_persister(provider)` 注入按-label 管理器提供者
  （Application 在构造时接线为 `window_state_manager`）；
- setSize/setPosition 改回报 `{"persisted": bool}`：窗口先动、再落盘
  （落盘失败不回滚也不报错，resize 照样发生）；无 persister（独立构造
  SystemService）时诚实回 False；
- 按 label 落各自己的键（write-through 同样分键）。

**测试**（`tests/test_window_set_geometry.py` +6 条判据，RED→GREEN，变异自证）：
setSize/setPosition 写后立即可读回；aux label 落 aux 键且主窗口键不动；
写后未经 closing 的几何在新 Application 里可恢复（真崩溃安全）；
无 persister 时 resize 照常但 persisted=False；存储爆炸时 persisted=False
且 resize 不受影响、零抛错。
返回形状变更（True→{persisted}）已同步更新 0.2.91 的两条断言。

全量：`1461 passed, 2 skipped`（0.2.91 基线）→ 加 6 条后 `1467 passed, 2 skipped`。

## 0.2.91 — `window.setSize` / `window.setPosition`（深化：窗口几何写入面）（2026-12-12）

**生态位深化**：window 组此前只能读几何（`window.getState`），不能写——
想做「记住我的尺寸」「吸附到这块显示器」的应用只能直达 pywebview。
Tauri 的 window API 有 setSize/setPosition，本轮补齐（同一 label 解析与校验纪律）：

- `window.setSize {width, height, window?}` → `resize(w, h)`；
  宽高严格 int（bool 不是 int），边界与窗口状态恢复护栏同口径
  [120, 16384]——这里写下的尺寸，明天 `restore` 必认；
- `window.setPosition {x, y, window?}` → `move(x, y)`；
  负坐标合法（多显示器），仅设 |v|≤100000 的 sanity 上限；
- 错误纯净：坏几何在触碰窗口前拒绝（resize/move 零调用判据钉死），
  未知 label 沿用 `_resolve_window` 的 `INVALID_PARAMS`（点名可用 label）；
- 核心注册表 18→20 条，window 组 6→8（既有计数判据同步更新）。

**测试**（`tests/test_window_set_geometry.py` 25 条判据，RED→GREEN，变异自证）：
主窗口 setSize/setPosition 往返（含与 getState 的读写一致性）、边界值接受（120/16384）、
负坐标接受；坏几何 9+5 参数化（越界/类型/缺失/bool/float）全拒且零副作用；
错误点名字段；label 寻址只动目标窗口；未知 label 拒；门控随 window 组。

全量：`1436 passed, 2 skipped`（0.2.90 基线）→ 加 25 条后 `1461 passed, 2 skipped`。

## 0.2.90 — `fs.copy` 显式覆盖（深化：覆盖必须明示，move 永远拒绝覆盖）（2026-12-12）

**生态位深化**：0.2.85 的 copy 对已存在文件是静默覆盖（`copy2` 的默认）、
对目录则拒绝——两种语义不一致且前者危险。本轮统一为**显式覆盖**模型：

- `fs.copy {from, to, overwrite?}`：文件目标已存在时默认**拒绝**
  （`INVALID_PARAMS` 点名 `overwrite=true`，目标原样保留）；
  `overwrite: true` 才替换；目录目标已存在时 `overwrite: true` 合并
  （同名文件替换、其余保留），无则拒绝；目录→已存在文件即使 overwrite
  也拒绝（类型不符）；`overwrite` 非 bool 拒；
- `fs.move` 保持永远拒绝覆盖，且 `overwrite: true` 被**显式拒绝**
  （点名说明，不静默吞掉）——move 覆盖=删除再移动，不在本插件语义内。

**测试**（`tests/test_filesystem_plugin.py` +6 条判据，RED→GREEN，变异自证）：
无 overwrite 拷贝到已存在文件被拒且目标不变；`overwrite: true` 替换成功；
坏 overwrite 类型拒；目录 overwrite 合并三向断言（替换/新增/保留）；
目录拷到已存在文件即使 overwrite 也拒；move+overwrite=true 显式拒绝。

全量：`1430 passed, 2 skipped`（0.2.89 基线）→ 加 6 条后 `1436 passed, 2 skipped`。

## 0.2.89 — 多窗口独立窗口状态（深化：每 label 一份几何，Tauri window-state 对标）（2026-12-12）

**生态位深化**：Tauri 的 window-state 插件按窗口 label 各存一份状态；
此前本框架只有主窗口一份几何，次级窗口重启后全丢。本轮按 label 落盘：
主窗口保持历史键 `__forge_window_state` 逐字节不变（既有应用零迁移），
其余 label 用 `__forge_window_state:<label>`。

**改动**：
- `window_state.py`：`WindowStateManager(storage, label="main")` +
  `create_manager(storage, label=...)`，键由 label 派生（`manager.key`）；
- `application.py`：per-label 管理器缓存 `window_state_manager(label)`
  （主窗口别名不变）；`_restore/_save_window_state` 加 label 参数；
  `open_window` 在注册后给该窗口挂 `closing` 保存钩子（与 runners 主窗口钩子对称）；
- 次级窗口的 restore 契约：调用方在自己 `create_window(**kw)` 前调
  `_restore_window_state(screen, kw, label=...)` 叠加几何（文档注明）。

**测试**（`tests/test_window_state_labels.py` 10 条判据，RED→GREEN，变异自证）：
主窗口键不变、次级键带后缀、空 label 回落主窗口；两 label 独立持久化；
aux 损坏不影响主窗口；管理器缓存同一性；带 label restore 只叠加该 label；
`open_window` 的 closing 钩子落盘到本 label 键（主窗口键不受扰）；
无 events 表面的句柄不崩；aux 几何跨重启恢复且主窗口无感。

全量：`1420 passed, 2 skipped`（0.2.88 基线）→ 加 10 条后 `1430 passed, 2 skipped`。

## 0.2.88 — 调度退避（深化：端点故障时指数退避，封顶 8×）（2026-12-12）

**生态位深化**：定时检查在端点宕机/格式损坏时会每间隔重试一次，
对已故障的更新服务器本身就是惊群。失败时指数退避（2×/次，封顶 8×
基础间隔），任意一次成功应答即重置回基础间隔；`code < 0` 的失败结果
（updater 以数据而非异常上报传输失败）与异常同等计为失败。

**改动**（`plugins/core.py`）：
- 纯函数 `_next_delay(current, failed, base)`（序列可无睡眠单测：10→20→
  40→80→80 封顶、成功回 10）；
- `_schedule_loop` 维护当前延迟：异常或 `code < 0` 记失败并退避，
  应答（含「已是最新」）重置；emit 行为不变。

**测试**（`tests/test_update_scheduling.py` +5 条退避判据，RED→GREEN，变异自证）：
纯函数序列（翻倍/封顶/重置/零起步）；集成时序（三次失败轮询总时长
≥0.25s——远超无退避的 ~0.15s，仅下界断言所以不 flaky）；
`code=-1` 结果同等计失败并退避。

全量：`1415 passed, 2 skipped`（0.2.87 基线）→ 加 5 条后 `1420 passed, 2 skipped`。

## 0.2.87 — 更新器定时检查（深化：后台周期查新版并 emit）（2026-12-12）

**生态位深化**：此前更新检查只能由 UI 主动调 `applicationUpdate.check()`——
应用开机后有没有新版，用户不打开设置页就永远不知道。Tauri 的 updater
支持后台检查。本轮加调度（默认关闭，零行为变化）：

- `[applicationUpdate] checkIntervalSeconds`（新键，0=禁用默认）>0 时，
  `ApplicationUpdatePlugin` 的 daemon 线程周期性跑 `check()`，有新版时
  emit `applicationUpdate.available`（结果 dict 原样透传，含 channel）；
- 首次检查在**一个间隔之后**（启动不惊群）；`closing` 停线程；
- **门控尊重**：组被 gate 掉时根本不调度（最小权限与命令面一致）；
- 检查抛错跳过本轮、调度存活；emit 失败也不杀调度器；
- 构造参数 `check_interval_s` 覆盖设置（测试缝）。

**测试**（`tests/test_update_scheduling.py` 12 条判据，RED→GREEN，变异自证）：
settings 解析四态（值/默认禁用/负数拒/非整数拒）+ _KNOWN_TABLES 同步；
无间隔无线程；有更新时 emit（channel 透传断言）；已最新不发；
**更新器抛错后调度存活并在下轮发出**；closing 停线程且停后零调用（join 后断言）；
门控排除时不调度；设置端到端接线（3600 秒间隔真的起线程）。

全量：`1403 passed, 2 skipped`（0.2.86 基线）→ 加 12 条后 `1415 passed, 2 skipped`。

## 0.2.86 — 窗口状态跨重启端到端验证（深化：几何持久化的完整重启证明）（2026-12-12）

**验证深化**：0.2.42/0.2.45 已为窗口状态持久化做了单元级判据，但「真正重启后
恢复」这条用户路径（新 Application 实例、同一数据目录、磁盘往返）没有被一条
端到端判据钉住。本轮补齐（无框架代码改动，纯验证层）。

**判据**（`tests/test_window_state_restart.py` 19 条，RED→GREEN，变异自证）：
- **全重启往返**：实例 #1 经自己的 manager 保存几何 → 新 Application（全新对象、
  同一数据目录）restore 回完全相同的 width/height/x/y；
- maximized 跨重启（且强制 fullscreen=False 不冲突）；
- 磁盘侧实证：全新 `JsonStorage` 读同一文件能读到保存值（非内存假象）；
- 屏幕缩小：4000×3000 在 1920×1080 屏幕上 clamp 到屏内；
- **显示器拔掉**：离屏位置（99999,99999）被丢弃但尺寸保留（窗口永不不可见）；
- 无效屏幕（0×0）时 kwargs 逐字不变；
- 损坏 payload 八形态（非 dict/零宽/超上限/字符串宽/bool 宽/非整坐标/缺字段）
  read→None 且 restore 不动 kwargs；
- **垃圾存储文件**（非 JSON 字节）：read 静默回退 None（manager 捕获存储异常，
  窗口照常打开）；
- save 对坏窗口（getter 抛错/None）零抛错且不写半截状态。

全量：`1384 passed, 2 skipped`（0.2.85 基线）→ 加 19 条后 `1403 passed, 2 skipped`。

## 0.2.85 — `fs.copy` / `fs.move`（深化：文件操作面补齐，覆盖拒绝）（2026-12-12）

**生态位深化**：fs 插件此前有读写删列表与监听，独缺 copy/move——
应用做备份、导出、导入整理都要手写一层。本轮补上，同一根限定纪律：

- `fs.copy {from, to}`：文件拷贝保留元数据；目录递归拷贝（目标不得存在）；
- `fs.move {from, to}`：文件/目录移动，**目标已存在一律拒绝**（含文件——
  静默覆盖是惊吓不是便利；源与目标相对完整保留）；
- 源==目标拒绝；源缺失 `NOT_FOUND`；两端都过根限定（穿越与根外全拒）；
- 文件拷到目录目标拒绝；门控与既有 fs 命令同一组。

**测试**（`tests/test_filesystem_plugin.py` +12 条 copy/move 判据，RED→GREEN，变异自证）：
文件拷贝往返（含父目录自动创建、二进制精确）、目录树拷贝、目录拷到已存在拒、
文件移动（源消失）、目录移动、**move 覆盖拒绝且两端内容原样保留**、
自拷贝/自移动拒、源缺失 NOT_FOUND 双命令、目标越界与穿越双拒且根外零创建、
文件拷到目录拒。

全量：`1372 passed, 2 skipped`（0.2.84 基线）→ 加 12 条后 `1384 passed, 2 skipped`。

## 0.2.84 — `process.spawn` stdin 喂入（深化：可写标准输入的交互式子进程）（2026-12-12）

**生态位深化**：spawn 的子进程此前没有标准输入通道（DEVNULL），交互式工具
（REPL、过滤器、密码输入类管道）无法驱动。本轮加 opt-in stdin pipe：
`spawn {…, stdin: "pipe"}` 打开可写 stdin，`writeStdin` 喂入、`closeStdin`
关闭（EOF）。默认（不传或 `"devnull"`）与 0.2.79 逐字一致。

**改动**（`plugins/process_plugin.py` 扩展）：
- spawner 签名加 `stdin_mode` 参数（`"pipe"`/`"devnull"`，默认后者）；
  默认 spawner 据此选 PIPE/DEVNULL；
- `writeStdin {id, data}`：data 必须为字符串（UTF-8 编码写出并 flush，
  返回字节数）；未以 pipe 启动 → `INVALID_PARAMS` 点名修法；
  写到已关闭管道 → `PROCESS_FAILED`；
- `closeStdin {id}`：关闭管道送 EOF（无管道时诚实回 `{"closed": false}`）；
- 坏 stdin 模式在**启动任何进程之前**拒绝。

**测试**（`tests/test_process_stdin.py` 8 条判据，RED→GREEN，变异自证）：
pipe 模式全生命周期（spawn 收到 pipe → 写 → 关 → 再写拒）；
无 pipe 时 writeStdin 拒且点名 pipe、closeStdin 诚实 False；
坏 stdin 模式零启动拒绝；坏 data 类型拒；未知 id NOT_FOUND；
死管道写 → PROCESS_FAILED；中文 UTF-8 编码精确；
**真实子进程端到端**（python 子进程读一行、回显经流到达、close 后退出、
poll 尾巴含回显）。

全量：`1364 passed, 2 skipped`（0.2.83 基线）→ 加 8 条后 `1372 passed, 2 skipped`。

## 0.2.83 — `fs.watch` 防抖合并（深化：静默窗口内多次变更合为一次事件）（2026-12-12）

**生态位深化**：轮询监听下，一次保存可能触发多次中间态事件（写一半、
临时文件、rename），事件风暴会淹没 JS 侧。本轮加防抖：变更先进入
pending，对已发射快照的 diff 持续累积，直到树安静满 `debounceMs`
（默认 500ms，上限 5000，0 = 立即）才发一次合并事件。窗口内回退到
快照状态则**什么都不发**（净零变更不是事件）。

**改动**（`plugins/filesystem_plugin.py` 扩展）：
- `fs.watch {path, recursive?, debounceMs?}`（类型/范围在边界校验）；
- `_scan_once` 加防抖状态机（`pending_since` + 可注入时钟 `now` 参数，
  测试确定性缝）；快照只在发射时推进，diff 天然累积；
- emit 失败不推进快照也不清 pending 的保守语义未变。

**测试**（`tests/test_filesystem_watch.py` +9 条防抖判据，RED→GREEN，变异自证）：
默认防抖在 t/t+0.3 不发、t+0.6 发；窗口内两次变更合并为一条含两者的 payload；
回退取消（净零无事件且 pending 清空）；`debounceMs=0` 立即发（既有 scan
判据迁移至此模式，diff 逻辑不变）；坏 debounceMs 四形态拒；上限边界接受。

全量：`1355 passed, 2 skipped`（0.2.82 基线）→ 加 9 条后 `1364 passed, 2 skipped`。

## 0.2.82 — 更新器渠道（深化：stable/beta/nightly 发布流）（2026-12-12）

**生态位深化**：Tauri updater 支持 channels（stable/beta…）。此前只有单一
`releaseUrl`，想发 beta 给测试用户只能另起一套构建+endpoint。本轮加渠道：

- `[applicationUpdate] channel`（新键，_KNOWN_TABLES 登记）；
- URL 含 `{channel}` 占位符时**对任意渠道替换**（含 stable，模板一致性）；
  无占位符 + 空/stable → URL 逐字不变（既有应用字节兼容）；
- **无占位符 + 非 stable 是硬错误**（不可重试、点名占位符名）——以为在 beta
  却静默查 stable 是最差失败模式，绝不回退；
- scheme 白名单在**替换后**校验；
- `check()` 成功结果新增 `channel` 字段（实际生效的渠道名）；
- channel 名在 load 期校验：必须是字符串（防 `str(42)` 洗白）、slug 字符集。

**测试**（`tests/test_update_channels.py` 16 条判据，RED→GREEN，变异自证）：
settings 解析四态（值/默认/坏字符参数化 4/非字符串）；_KNOWN_TABLES 同步；
stable 无占位逐字；stable 带占位替换为 stable；未设渠道带占位替换为 stable；
beta 替换；**非 stable 无占位硬失败且 httpx 零调用、不可重试**；替换后 scheme
校验；check 回报生效渠道两态。

全量：`1339 passed, 2 skipped`（0.2.81 基线）→ 加 16 条后 `1355 passed, 2 skipped`。

## 0.2.81 — `process.spawn` 流式输出（深化：实时 stdout/stderr/exit 事件）（2026-12-12）

**生态位深化**：`spawn` 此前丢弃输出（DEVNULL），JS 拿不到子进程的任何
实时输出。Tauri 的 process 插件流式回报输出。本轮补上：每行输出经桥
emit `process.stdout`/`process.stderr` `{id, line}`，退出 emit
`process.exit` `{id, exitCode}`；每流保留最近 200 行尾巴，`poll` 在子进程
退出时一并返回（无输出的子进程 poll 形状不变）。

**改动**（`plugins/process_plugin.py` 扩展）：
- 默认 spawner 改 PIPE（此前 DEVNULL）；spawn 后为每条流起 daemon 读取线程
  （文本行解码、逐行 emit、同步入 deque 尾巴）+ 退出监视线程；
- emit 永不抛进读取线程（0.2.30 纪律）；坏流不杀子进程；
- **顺带修复真实 bug**：`_validate_cwd` 返回的数据目录在全新安装时不存在，
  `Popen(cwd=不存在)` 在 Windows 报 WinError 267——校验时 `mkdir(parents=True)`
  确保存在（与 fs 写入的建目录先例一致）。这条是被真子进程冒烟测试抓出来的；
- 假句柄（无真实流）不启线程，`poll/kill` 行为与 0.2.79 逐字一致。

**测试**（`tests/test_process_streaming.py` 6 条判据，RED→GREEN，变异自证）：
假流端到端（stdout 三行含无换行末行、stderr 两行、exit 事件、poll 回收带尾巴；
有界等待）；安静子进程 poll 无尾巴字段；坏流不拖死 spawn/poll；运行中子进程
poll 无尾巴；`closing` 杀流式子进程；**真实 `python -c` 子进程冒烟**
（打印行经流到达、exit 事件、poll 尾巴包含该行）。

全量：`1333 passed, 2 skipped`（0.2.80 基线）→ 加 6 条后 `1339 passed, 2 skipped`。

## 0.2.80 — `fs.watch` 文件监听（深化：轮询快照 diff，补齐 fs 插件的监听面）（2026-12-12）

**生态位深化**：`fs.watch` 是 Tauri fs 插件的标准监听面，此前没有。
没有原生 watcher 依赖（watchdog 不入册），故用纯标准库轮询快照：
`os.walk`/`iterdir` 建 `{relpath: (is_dir, mtime_ns, size)}` 快照，
daemon 线程每 0.25s diff 一次，变化经桥 emit `fs.changed`
`{watchId, path, added, removed, modified}`（POSIX 相对路径）。

**改动**（`plugins/filesystem_plugin.py` 扩展，非新插件）：
- `fs.watch {path, recursive?}` → `{watchId}`；`fs.unwatch {watchId}` →
  `{removed}`；`fs.watchers` → 当前监听列表；
- 路径仍走同一根限定（watch 越界与普通命令同拒）；只支持目录
  （文件路径 `INVALID_PARAMS`，缺失 `NOT_FOUND`）；
- **emit 永不抛**进轮询线程（0.2.30 纪律）；扫描失败跳过本轮、线程不死；
- **`closing` 停全部 watcher**（无线程泄漏）；unwatch 幂等；
- `_scan_once` 可单步驱动（测试确定性来源，也是本轮的测试缝设计）。

**测试**（`tests/test_filesystem_watch.py` 14 条判据，RED→GREEN，变异自证）：
watch 生命周期五判据（启停/列表/id 递增/closing 全停/坏 id）；
scan diff 四判据（新增/修改/删除/嵌套可见性，flat vs recursive 对照）；
校验四判据（缺失 NOT_FOUND、文件 INVALID_PARAMS、坏 recursive、越界）；
**真实轮询线程端到端**（写文件后 5s 内收到 `fs.changed`，有界等待不 flake）。

全量：`1319 passed, 2 skipped`（0.2.79 基线）→ 加 14 条后 `1333 passed, 2 skipped`。

## 0.2.79 — 第十二个官方插件 `ProcessPlugin`（生态深化：子进程能力，命令白名单模型）（2026-12-12）

**生态位差异对标**：Tauri 的 `process`/`shell` 让 JS 驱动辅助二进制；
此前本框架 JS 没有任何子进程能力。子进程面是框架能暴露的最危险面，
故按 Tauri 的自家模型落地：**显式命令允许列表**，纯标准库。

**改动**（新增 `src/fasthtml_desktop/plugins/process_plugin.py`）：
- `process.capability` / `run {command, args?, cwd?, env?, timeoutS?}` /
  `spawn` / `poll` / `kill` 五命令；
- **默认拒绝全部**：未声明 `commands=[...]` 时一切 run/spawn 拒绝
  （消息点名修法）；不在名单 → `COMMAND_NOT_ALLOWED`（进程永不创建）；
- 名单条目与请求名都必须是**裸命令名**（路径分隔符在构造期与请求期双拒，
  防 `/bin/sh` 走私）；在 PATH 找不到 → `COMMAND_NOT_FOUND`；
- **不用 shell**：argv 向量执行，元字符只是数据；
- `cwd` 限定应用数据目录内（默认即数据目录）；`run` 有超时上限 30s，
  超时是 `PROCESS_TIMEOUT` 不是挂死的渲染线程；
- spawn 出的子进程在 `closing` 时全杀（无孤儿）；poll 结束即回收；
- runner/spawner 可注入（测试从不真起进程）；
- 门控三态同 0.2.41/0.2.52。

**测试**（`tests/test_process_plugin.py` 32 条判据，RED→GREEN，变异自证）：
run 往返（argv/cwd/env/timeout 逐一断言、非零码是数据非异常、超时折叠、
spawn OSError 折叠）；**无名单全拒且 runner 零调用**；不在名单零调用；
名单含分隔符构造期拒；请求名带分隔符拒；名单在但 PATH 无 → NOT_FOUND；
大小写不敏感匹配；坏 args（4 形态）/坏 timeout（5 形态）/坏 env/cwd 越界
各拒且零调用；spawn→poll→kill 往返、poll 结束回收、未知 id NOT_FOUND、
坏 id INVALID_PARAMS；`closing` 杀子进程；capability；门控三态；五命令注册。

全量：`1287 passed, 2 skipped`（0.2.78 基线）→ 加 32 条后 `1319 passed, 2 skipped`。

## 0.2.78 — 第十一个官方插件 `DialogPlugin`（文件对话框独立成面，与 `system` 划清边界）（2026-12-12）

**生态位差异对标**：Tauri 的 `dialog`（`tauri-plugin-dialog`）是独立能力面；
此前三个文件对话框只在核心 `system` 组里（`system.openFileDialog` 等），
没有办法只授予对话框能力。本轮给对话框它自己的组，实现仍只有一份
（`SystemService` 方法，插件只是委托，不重写）。

**与 `system` 的边界（刻意画清）**：
- `system` 保留 app-info / openPath / 窗口控制**及历史对话框别名**
  （`system.openFileDialog` 等）——既有应用不受影响（0.2.61 字节兼容纪律）；
- `dialog` 是可单独授予的面：`core_api=["dialog"]` 只开对话框、**不开**
  `system` 其余部分（判据钉死）；两个面共用同一实现（判据钉死）。

**改动**（新增 `src/fasthtml_desktop/plugins/dialog_plugin.py`）：
- `dialog.capability`（如实报告有无窗口宿主）/ `openFile` / `saveFile` /
  `selectDirectory` 四命令，直接委托 `SystemService` 的三个方法
  （签名保留，桥的参数绑定校验照旧有效）；
- 未 setup 时 `commands()` 响亮报错（响亮优于静默空注册）。

**测试**（`tests/test_dialog_plugin.py` 13 条判据，RED→GREEN，变异自证）：
三命令透传断言（参数逐一核对）；两面共用同一实现（同 fake 被调两次）；
`system.*` 历史别名仍在；capability 两态（无窗口 false / 有窗口 true）；
**`core_api=["dialog"]` 只开 dialog 不开 system**（边界判据）；门控三态；
四命令注册；包导出。
过程教训：`commands()` 在构造期绑定方法，故测试夹具须在构造**前** patch
类方法（构造后 patch 实例会双双错过）——已在夹具中注明。

全量：`1274 passed, 2 skipped`（0.2.77 基线）→ 加 13 条后 `1287 passed, 2 skipped`。

## 0.2.77 — 第十个官方插件 `TrayPlugin`（生态深化：系统托盘，pystray 可选依赖）（2026-12-12）

**生态位差异对标**：Tauri 的 `tray-icon` 是常驻类应用（同步代理、剪贴板管理器、
媒体遥控）的标配；此前本框架没有任何托盘能力。真正的托盘宿主无法纯标准库
实现，故按 `shortcut`（0.2.60）/`signing`（0.2.70）的可选依赖契约：
`pip install 'fasthtml-desktop[tray]'`（pystray），核心安装体积不变。

**改动**（新增 `src/fasthtml_desktop/plugins/tray_plugin.py`）：
- `tray.capability` / `create {iconPath?, tooltip?, menu?}` / `remove` /
  `exists` / `setTooltip` / `setVisible` 六命令；
- **后端懒探测**：capability 与命令共用一个 probe（0.2.59 纪律）；
  缺失 → `TRAY_BACKEND_MISSING` 点名 `[tray]` extra，绝不在启动期 import 崩；
- 图标在 **daemon 线程**上运行（pystray `run()` 阻塞性）；`closing` 事件与
  `remove` 都停掉它——不留幽灵图标（0.2.53 纪律）；
- 菜单项激活经桥 emit（主窗口）且**不抛**进 pystray 线程（0.2.30 纪律）；
- `iconPath` 默认项目 `logo.png`（无则 64×64 占位），显式路径限定项目根内
  （0.2.71 纪律）；重复 create 拒绝；
- 门控三态同 0.2.41/0.2.52。

**测试**（`tests/test_tray_plugin.py` 20 条判据，RED→GREEN，变异自证）：
capability 两态；**缺失后端点名 extra**（fake probe）；create/exists/remove
往返（真机 pystray，fixture 末尾必 remove 不留幽灵）；无 logo 时占位仍可建；
重复 create 拒；`closing` 移除图标；setTooltip/setVisible 真生效；菜单项
经 `_fire` 发事件且不抛；无 app 时 `_fire` 不抛；无图标时 setTooltip 拒；
坏 tooltip/visible 类型拒；图标路径越界/缺失拒；坏 menu 四形态拒；
门控三态；六命令注册；**`pyproject.toml` 真的声明了 `tray` extra**
（结构判据，防「文档说有、配置里没有」）。

全量：`1254 passed, 2 skipped`（0.2.76 基线）→ 加 20 条后 `1274 passed, 2 skipped`。

## 0.2.76 — 第九个官方插件 `FilesystemPlugin`（生态深化：真实文件能力，根限定）（2026-12-12）

**生态位差异对标**：Tauri 的 `fs`（`tauri-plugin-fs`）让 JS 读写真实文件；
此前本框架 JS 只有核心 `storage` 的 JSON 小 blob，没有真实文件能力。
本轮补上，纯标准库，且**根限定**——与 `storage` 的边界划清：
storage 是数据目录下的 JSON 小 blob，fs 是根限定内的真实文件。

**改动**（新增 `src/fasthtml_desktop/plugins/filesystem_plugin.py`）：
- `fs.list/readText/readFile/writeText/writeFile/exists/mkdir/remove/stat/capability` 十命令；
- **默认根 = app 数据目录**；显式 `FilesystemPlugin(roots=[...])` **替换**默认
  （allowlist 立场，与 Tauri 一致）；
- **限定先于一切 I/O**：每个路径先 resolve 再查根包含（`..` 穿越、根外绝对
  路径在打开任何文件之前拒绝）；相对路径以第一个根为基；
- **16 MiB 大小上限**（读写双向）；
- 非空目录删除需 `recursive=true`；缺路径 `NOT_FOUND`、畸形输入
  `INVALID_PARAMS` 点名字段；
- 门控三态同 0.2.41/0.2.52。

**测试**（`tests/test_filesystem_plugin.py` 26 条判据，RED→GREEN，变异自证）：
文本/二进制往返（含中文与非 UTF-8 字节）、list/exists/stat/mkdir/remove 往返、
默认根是数据目录、根内绝对路径放行、显式 roots **替换**默认（数据目录不可达）、
**三种穿越形态（`../`、`a/../../`、`..\`）全拒且不触文件**、根外绝对路径拒、
根外读取拒、缺路径 NOT_FOUND、坏 path（参数化 4）/坏 base64/非字符串 text 各拒、
list 文件路径拒、**超限读写双拒**、门控三态、十命令注册。
全部在 tmp 内验证——真实用户文件系统绝不触碰。

全量：`1228 passed, 2 skipped`（0.2.75 基线）→ 加 26 条后 `1254 passed, 2 skipped`。

## 0.2.75 — 应用工厂插件化（"任意功能都插件化"的第十二站：最后一处普通函数缝）（2026-12-12）

**顶层规则收尾**：`runtime.create_application` 此前是普通函数（sys.path 插入、
Application 构造、业务模块导入+注册全焊在一起）。需要不同启动方式的项目
（自定义 Application 子类、预注册服务、不同模块加载策略）只能重写 `run_project`。
本轮变为应用工厂插件，`DefaultAppFactory` 逐字复刻旧本体。

**改动**：
- 新增 `app_factory_plugin.py`（`AppFactoryPlugin.create(settings, asgi_app=None)` +
  `DefaultAppFactory` + 注册表，同 0.2.72 纪律：名字、create 可调用、重名拒、
  蹲占 `default` 拒、未知名字点名可用列表）；
- `runtime.create_application` 委托工厂（`[packaging] appFactory` > `default`），
  `run_project` 不变（仍调 `create_application`）；未知工厂名构造期点名失败；
- `settings.py`：`[packaging] appFactory`（类型 load 校验、存在性构造期校验）。

**测试**（`tests/test_app_factory_plugins.py` 15 条判据，RED→GREEN，变异自证）：
内建第一位/形状；**`DefaultAppFactory` 复刻旧本体**（真业务模块被导入注册、
`business.ping` 可调、sys.path 插入、缺模块仍是 `RuntimeError` 点名模块）；
find 默认解析；第三方注册；重名拒；蹲占拒；未实现 create 调用时响亮失败；
未知工厂点名列表；`create_application` 真正委托选中工厂（sentinel 断言）；
无配置默认真工厂；settings 三态解析 + _KNOWN_TABLES 同步。

全量：`1213 passed, 2 skipped`（0.2.74 基线）→ 加 15 条后 `1228 passed, 2 skipped`。

## 0.2.74 — 单实例守卫插件化（"任意功能都插件化"的第十一站：实例锁）（2026-12-12）

**顶层规则延续**：单实例锁此前在 `Application.__init__` 里硬构造
（`InstanceLock(settings.app_data_dir / ".instance.lock")`）。需要不同
单实例策略的项目（命名 mutex、socket 锁、测试/CI 里禁用）只能绕开框架。
本轮变为守卫插件，`FileLockGuard` 逐字复刻旧锁。

**改动**：
- 新增 `instance_guard_plugin.py`（`InstanceGuardPlugin.create_lock(path)` +
  `FileLockGuard` + 注册表，同 0.2.72 纪律：名字、create_lock 可调用、
  重名拒、蹲占 `default` 拒、未知名字点名可用列表）；
- `application.py`：构造锁改为经守卫解析（`[packaging] instanceGuard` >
  `default`），未知守卫名在**构造期**点名可用列表失败（绝不静默换锁方式）；
- `settings.py`：`[packaging] instanceGuard`（类型 load 校验、存在性构造期校验）。

**测试**（`tests/test_instance_guard_plugins.py` 17 条判据，RED→GREEN，变异自证）：
内建第一位/形状；默认守卫产出真 `InstanceLock` 且路径正确、acquire/release
往返且第二把锁被拒（单实例语义端到端）；find 默认解析；第三方注册；
重名拒；蹲占拒；未实现 create_lock 调用时响亮失败；未知守卫点名列表；
`Application` 默认用文件锁、选中守卫时用假守卫的锁（工厂被调用且路径正确）；
**未知守卫名构造期失败且点名可用列表**；settings 三态解析 + _KNOWN_TABLES 同步。

全量：`1196 passed, 2 skipped`（0.2.73 基线）→ 加 17 条后 `1213 passed, 2 skipped`。

## 0.2.73 — dev 启动编排插件化（"任意功能都插件化"的第十站：开发服务器）（2026-12-12）

**顶层规则延续**：dev 启动编排（`commands/dev.py` 里对
`create_application(...).run(dev=True)` 的硬调用）此前焊死在 CLI 命令里。
需要不同 dev 循环的项目（无头服务、自定义窗口工厂、热重载包装）只能改命令。
本轮变为 dev runner 插件。

**改动**：
- 新增 `commands/dev_runner_plugin.py`（`DevRunnerPlugin` + `DefaultDevRunner`
  逐字复刻旧调用 + 注册表，同 0.2.72 纪律：名字、run 可调用、重名拒、
  蹲占 `default` 拒、未知名字点名可用列表）；
- `commands/dev.py::run()` 经 runner 派发：未知 runner 给一行 `[失败]` +
  退出码 1（0.2.25 纪律，与 0.2.72 一致），`SettingsError` /
  `InstanceAlreadyRunning` 仍由 `cli.main` 统一处理——**行为面零漂移**；
- `settings.py`：`[packaging] devRunner`（类型 load 校验、存在性 run 校验）。

**测试**（`tests/test_dev_runner_plugins.py` 16 条判据，RED→GREEN，变异自证）：
内建第一位/形状；`DefaultDevRunner` 复刻旧调用（`create_application(s).run(dev=True)`
+ 返回 0，有判据直接钉）；find 默认解析；第三方注册；重名拒；蹲占拒；
未实现 run 调用时响亮失败；未知 runner 点名列表；
`run()` 真正经选中 runner（root/settings 透传、返回码透传）；
**未知 runner 给一行失败无 traceback**；无配置默认旧行为；
settings 三态解析 + _KNOWN_TABLES 同步。
既有 CLI 错误处理判据（`InstanceAlreadyRunning` 干净失败、意外错误传播）
迁移到新缝（patch `runtime.create_application`，runner 内部懒加载），意图不变。

全量：`1180 passed, 2 skipped`（0.2.72 基线）→ 加 16 条后 `1196 passed, 2 skipped`。

## 0.2.72 — 构建后端插件化（"任意功能都插件化"的第九站：可执行产物构建）（2026-12-12）

**顶层规则延续**：可执行产物构建（`commands/build.py` 里对 PyInstaller 的
subprocess 调用）此前焊死在 CLI 里。本轮变为构建后端插件，PyInstaller 是
默认内建后端（调用形态逐字节不变），Nuitka/cx_Freeze 等可注册替换。

**改动**：
- 新增 `pkg/build_backend_plugin.py`（`BuildBackendPlugin` + `PyInstallerBackend`
  + 注册表）；`PyInstallerBackend.build()` 与旧 run() 的 PyInstaller 调用
  逐字一致（`create_spec` → `python -m PyInstaller --clean --noconfirm
  --distpath/--workpath <spec>`）；
- `commands/build.py::run()` 改为经后端派发：未知后端名或后端不可用 →
  一行 `[失败]` + 退出码 1（0.2.25 纪律），**绝不静默回退 PyInstaller**；
  installer 尾巴（`create_installer` + 验证，0.2.66 的格式插件）保持后端无关；
- `settings.py`：`[packaging] buildBackend`（类型 load 校验、存在性 build 校验）。

**测试**（`tests/test_build_backend_plugins.py` 18 条判据，RED→GREEN，变异自证）：
内建后端存在/顺序/shape/`available()` 真实探针；第三方注册；
`run()` 真正经选中后端构建（console 旗标透传）；后端非零码短路 installer；
**未知后端名给一行失败且点名可用列表、无 traceback**；不可用后端诚实拒绝；
无配置默认 PyInstaller；settings 三态解析。
既有 wiring 判据（console 跳过 installer / 失败短路）迁移到后端路径，意图不变。

全量：`1162 passed, 2 skipped`（0.2.71 基线）→ 加 18 条后 `1180 passed, 2 skipped`。

## 0.2.71 — 第八个官方插件 `IconPlugin`（"任意功能都插件化"的图标面）（2026-12-12）

**顶层规则延续**：图标生成器（`commands/icon.py` 的 `generate_icons`）此前只能从
CLI（`forge icon`）调用——想做「设置页里重新生成图标」的应用要 shell out
或自己穿一层业务方法。本轮同一生成器暴露为桥面插件（生成器本身零改动）。

**改动**（新增 `src/fasthtml_desktop/plugins/icon_plugin.py`）：
- `icon.capability` / `icon.generate {source, output?}` → `{generated: [...]}`；
- **PIL 懒加载探测**：生成器模块顶层 import PIL，故探测即导入；
  缺 Pillow 时 `available: False` 且 `generate` 拒绝点名安装命令——绝不
  在应用启动期 import 崩（0.2.59 的诚实能力纪律复用）；
- **输出限定项目根内**：`output` 默认 settings.asset_dir，显式给出路径
  必须解析在项目根（config 目录）内——越界（`../escape`、根外绝对路径）
  在触碰任何文件之前拒绝，桥面不能变成任意写原语；
- 生成器失败（源缺失/非正方形/<512/不可读）→ `INVALID_PARAMS` 带生成器
  自己的消息（点名尺寸等）；
- 门控三态同 0.2.41/0.2.52。

**测试**（`tests/test_icon_plugin.py` 22 条判据，RED→GREEN，变异自证）：
真生成三文件（logo.png/.ico/.icns）且默认落在 asset_dir；显式输出与相对
输出都落对位置；**越界输出拒绝且不创建任何文件**；路径穿越拒；
非正方形/太小/源缺失/不可读各拒且消息点名原因；坏 source/output 类型参数化拒；
capability 两态；**缺 Pillow 可诊断**（fake 后端：capability false、generate
点名安装）；门控三态；生成器本身未改动（委托断言）。

全量：`1140 passed, 2 skipped`（0.2.70 基线）→ 加 22 条后 `1162 passed, 2 skipped`。

## 0.2.70 — 第七个官方插件 `SigningPlugin`（"任意功能都插件化"的签名面）（2026-12-12）

**顶层规则延续**：签名原语（`update/signing.py`，0.2.54）此前只能从 Python
调用——更新流内部用它，但实现自家签名协议（自定义更新器/文档签署/许可证校验）
的应用要自己穿一层业务 `@api_method`。本轮把同一批原语暴露为桥面插件，
沿用 0.2.54 的可选依赖契约与 0.2.59 的诚实能力纪律。

**改动**（新增 `src/fasthtml_desktop/plugins/signing_plugin.py`）：
- `signing.capability` / `generateKeypair` / `sign` / `verify` /
  `signB64` / `verifyB64` 六命令；
- 文本消息走 UTF-8，二进制走 base64（`signB64`/`verifyB64` 精确字节，两种拼写永不混淆）；
- **缺后端 → `SIGNING_BACKEND_MISSING`** 点名 `[signing]` extra（capability
  与命令共用一个 probe，永不矛盾）；
- 坏密钥/坏 base64 → `INVALID_PARAMS` 点名字段（不经桥吞成内部错误）；
- `verify` 返回 False 是**结果不是 RPC 错误**；
- 门控三态同 0.2.41/0.2.52。

**测试**（`tests/test_signing_plugin.py` 20 条判据，RED→GREEN，变异自证）：
generate→sign→verify 往返（128 hex 签名断言）；篡改消息 verify=False；
全零签名 verify=False 非错误；非 UTF-8 字节经 B64 往返；插件签名与原语
`signing.verify` 交叉验证（证明没有重实现）；capability 两态；
**后端缺失三态**（capability false、generateKeypair/sign 点名 extra）；
坏 privateKey（参数化 4）/坏密钥材料/非文本 message/坏 base64/空 signature
各拒且 `INVALID_PARAMS` 点名字段；门控三态；六命令注册；包导出。

全量：`1120 passed, 2 skipped`（0.2.69 基线）→ 加 20 条后 `1140 passed, 2 skipped`。

## 0.2.69 — 第六个官方插件 `HttpPlugin`（生态深化：出站 HTTP 能力，scope 守卫）（2026-12-12）

**生态位差异对标**：Tauri 的 `http`（`tauri-plugin-http`）让 JS 直接发 HTTP 请求；
此前本框架的 JS **没有任何出站请求能力**，应用要调自家后端只能手写一层
Python 往返。本轮补上，纯标准库（`urllib`），且 **scope 守卫**——这是
Tauri 的自家立场（能力必须按来源显式授予）。

**改动**（新增 `src/fasthtml_desktop/plugins/http_plugin.py`）：
- `http.request {method, url, headers?, body?, timeoutS?}` → `{status, headers, body}`；
  `http.capability` → `{available, transport, scope, scoped}`；
- **默认拒绝**：未配置 scope 时**全部拒绝**（消息点名修法），与 Tauri 的
  opt-in-per-origin 立场一致；
- **scope 前缀匹配边界感知**：`https://api.example.com` 匹配
  `https://api.example.com/v1`，但**不匹配** `https://api.example.com.evil.com`
  （经典前缀-后缀攻击）；scheme/host 大小写不敏感，path 敏感；
- 校验在传输前：method ∈ 标准动词集合、url 为带 host 的绝对 http/https、
  body 为 str/bytes/null、headers 为 str→str、timeoutS 数字且 ∈ (0, 30]；
- **4xx/5xx 是响应不是异常**（返回 status/body）；只有传输失败（DNS/超时/重置）
  才是 `HTTP_FAILED`；
- opener 可注入（测试全程不联网）；
- 门控三态同 0.2.41/0.2.52（`[]` 隐藏 / `["http"]` 只放行 / 窗口收窄挡住）。

**测试**（`tests/test_http_plugin.py` 34 条判据，RED→GREEN，变异自证）：
GET 往返（status/headers/body + 请求 method/url/timeout 断言）、POST body 字节
+ header、自定义 timeout、404 返回响应非异常、DNS 失败折叠为 `HTTP_FAILED`；
**无 scope 拒绝一切且 opener 零调用**、越界拒绝零调用、前缀-后缀攻击拒、
边界变体（裸域/斜杠/查询/锚点/大小写）全放行、子路径 scope 精确匹配；
坏 method（4 参数化）/坏 url（6 参数化）/坏 body/坏 headers（3 形态）/坏 timeout
（5 参数化）各拒且 opener 零调用；method 大小写不敏感；capability 两态；
门控三态；包导出。

全量：`1086 passed, 2 skipped`（0.2.68 基线）→ 加 34 条后 `1120 passed, 2 skipped`。

## 0.2.68 — SDUI 原语集插件化（"任意功能都插件化"的第八站：最后一处并行注册表归一）（2026-12-12）

**顶层规则收尾**：SDUI 的 40 个原语类此前只是 `sdui.py` 里的类定义——没有
注册表、没有发现面、没有扩展点。第三方 widget 可以写成类，但没有任何东西
发现、校验或列出它。本轮把原语集变为插件（按文件自身分区：Layout 9 /
Display 10 / Data 6 / Input 8 / Feedback 3 / Overlay 4 = 40），与此前六站
（RPC 核心 / CLI / 桌面集成 / SDUI 提供者 / MCP 工具 / 打包格式）走同一注册表纪律。

**改动**（新增 `src/fasthtml_desktop/sdui_primitives_plugin.py`）：
- `SduiPrimitivePlugin(Plugin)` 基类（`primitive_types() -> {id: 类}`，id 为
  类名 slug：`stack` / `zstack` / `datagrid` / `jsonview` …；wire 名仍由
  每个类的 `_node_type()` 给出，Stack 的动态 column/row 保持不变）；
- 六个第一方家族插件（类本身在 sdui.py 未动，插件只是组织其注册）；
- `register_sdui_primitive_plugin()`（0.2.32 纪律：插件协议校验、映射须为
  `_PrimitiveBase` 子类、**重名拒绝**、**蹲占内建原语 id 拒绝**）；
- `collect_primitive_types()` 单一收集点（40 内建 + 注册的第三方）。

**测试**（`tests/test_sdui_primitive_plugins.py` 14 条判据，RED→GREEN，变异自证）：
六家族顺序与成员与 sdui.py 分区逐一核对（9/10/6/8/3/4）；收集集合恰好 40 且
全是 `_PrimitiveBase` 子类；每个类都重写了 `_node_type`；静态原语 wire 名有意义；
第三方原语可注册并被收集、总数 41；重名拒；蹲占内建 id 拒；非 `_PrimitiveBase`
类拒；非映射拒；空 id 拒；坏插件名仍拒（插件协议）；自定义原语 `to_node()` 往返。

全量：`1072 passed, 2 skipped`（0.2.67 基线）→ 加 14 条后 `1086 passed, 2 skipped`。

## 0.2.67 — PyInstaller spec 模板插件化（"任意功能都插件化"的第七站：打包 spec）（2026-12-12）

**打包面插件化**：`.spec` 文件此前是 `create_spec` 里的一整段手写 f-string——
需要换 spec 的应用（额外 hook、different layout、不同 exclude）只能改框架源码。
本轮 spec 文本生成变为模板插件，`create_spec` 只留数据收集半边。

**改动**：
- 新增 `pkg/spec_template_plugin.py`：
  - `SpecContext` dataclass（settings/root/entry/datas/hidden/system/icon/console，frozen）；
  - `SpecTemplatePlugin(Plugin)` 基类（`render(ctx) -> str`，基类抛带类名的 `NotImplementedError`）；
  - `DefaultSpecTemplate` 逐字节复刻旧 f-string 的全部三平台分支（运行时三参分别 golden 对比）；
  - 注册表 + `register_spec_template()`（0.2.32 纪律：名字、render 可调用、重名拒、蹲占 `default` 拒）；
  - `find_spec_template()`：未知名字抛错**点名可用模板**，绝不静默回退默认版；
- `create_spec(root, settings, console, template=None)`：数据收集（datas/hidden/icon 校验）不变，
  文本委托模板；解析优先级：显式参数 > `[packaging] specTemplate` > `default`；
- `settings.py`：`PackagingSettings.spec_template` + `[packaging] specTemplate` 登记
  （类型在 load 校验，存在性在 build 校验——模板可以由第三方注册，load 不能拒未知名字）。

**测试**（`tests/test_spec_template_plugins.py` 20 条判据，RED→GREEN，变异自证）：
**golden 字节对比**（三平台参数化，与旧 f-string 逐字相等）；create_spec 与默认模板一致；
第三方模板被真正使用（标记行）；`[packaging] specTemplate` 从配置选用；显式参数优先于配置；
未知模板名失败且点名可用列表（绝不静默回退）；注册验证四态；settings 解析三态
（空/非字符串拒/_KNOWN_TABLES 同步）。

全量：`1052 passed, 2 skipped`（0.2.66 基线）→ 加 20 条后 `1072 passed, 2 skipped`。

## 0.2.66 — 打包格式插件化（"任意功能都插件化"的第六站：打包器支持面）（2026-12-12）

**顶层规则延续**：打包格式（deb / appimage / rpm / windows / macos）此前
在 `installer.py` 里是手写分派链（后缀字典、if/elif、verify 里硬编码的魔数
表）。本轮全部变为插件。

**改动**：
- 新增 `src/fasthtml_desktop/pkg/packaging_plugin.py`（`PackagingFormatPlugin` +
  五个内建格式插件，恰好对应原手写表）；
- `installer.py` 三处改注册表驱动：
  - `installer_path` 的后缀取自插件的 `output_suffix`（历史值逐一核对不变）；
  - `create_installer` 按 `(platform, format)` 查插件派发，五个 builder 与以前
    **同一函数、同一行为**；
  - `verify_installer` 在通用检查（存在/大小/平台头）之外，运行**匹配插件的
    `verify()`**——第三方的格式特有约束在这里生效，而插件 `verify()` 抛错时
    绝不把好构建判失败（try/except 吞掉，0.2.30 纪律）。

**测试**（`tests/test_packaging_format_plugins.py` 15 条判据，RED→GREEN，变异自证）：
五内建 shape 齐且是 `Plugin`、后缀与历史逐字一致（三平台 × 三格式）；
`_linux_format` 对 rpm/appimage 的分派；第三方格式注册成功且可被
`find_format_plugin` 查到；重名拒；**蹲占内建 `(Linux, deb)` 拒**；
空 platform/format/suffix 与非字符串各拒；
插件 `verify()` 的错误必须浮现为验证错误；**坏 verify 不会把好制品判失败**。

全量：`1037 passed, 2 skipped`（0.2.65 基线）→ 加 15 条后 `1052 passed, 2 skipped`。

## 0.2.65 — MCP 工具面插件化（"任意功能都插件化"的第五站：智能体工具面）（2026-12-12）

**智能体工具面插件化**：此前工具集是 `mcp/server.py` 里的手写表
（`_BUILTIN_MODULES` + `_BUILTIN_TOOL_NAMES`），加/删工具要改框架源码。
本轮六个工具模块（filesystem/git/ask_user/deployment/review/testing，
15 个工具）全部变为普通工具插件，工具面与 RPC 面走**同一个组合点**。

**改动**（新增 `src/fasthtml_desktop/mcp/tools_plugin.py`）：
- `McpToolPlugin(Plugin)` 基类（`tools()` 返回 `{名: 可调用}`）；
- 六个第一方工具插件（恰对应原表）；
- `register_mcp_tool_plugin()` 纪律（0.2.32）：非空名、`tools()` 须为
  可调用映射、**重名拒绝**、**蹲占内建模块名拒绝**；
- `collect_mcp_tools(plugins=None)` 唯一收集点：`None` = 内建 + 第三方；
  显式列表 = **完全替换**（想只要一个工具模块就传它）；
- `mcp/server.py` 删掉两张手写表，`_builtin_tools()` 退成委托，
  `build_mcp_server` 新增 `plugins=` 参数。**角色过滤、工具签名、错误语义
  全部不变**。

**测试**（`tests/test_mcp_tool_plugins.py` 16 条判据，RED→GREEN，变异自证）：
六内建出现且工具总数恰好 15、`_builtin_tools()` 与收集一致、每工具可调用；
第三方注册后进收集、重名拒、蹲占内建拒、非映射拒、非可调用拒、空工具名拒；
`build_mcp_server` 端到端（真实 FastMCP `list_tools()`）：deployer 见全部、
显式 plugins 精确替换为 `{run_tests}`、第三方工具上服务器、auditor 仍见只读
不见写工具（**过滤语义零变化**）、业务方法仍合并。

全量：`1021 passed, 2 skipped`（0.2.64 基线）→ 加 16 条后 `1037 passed, 2 skipped`。

## 0.2.64 — SDUI 提供者注册表统一到插件协议（"任何功能都插件化"的第四站）（2026-12-12）

**顶层规则延续**：SDUI 提供者注册表（`register_sdui_provider`）此前是**并行的一条注册
形制**。本轮把它并入 0.2.43 的插件协议，让一个插件对象能**同时**贡献 SDUI 界面
与 RPC 命令（Tauri 的主流插件正是多面一体的）。

**改动**：
- `plugin.py` 新增 `SduiProviderPlugin(Plugin)`：`provide()` 为 async 抽象方法，
  仍可重写 `commands()`/`setup()`；基类 `provide()` 抛带具体类名的
  `NotImplementedError`；
- `sdui.register_sdui_provider(name, provider)` 接受两种形态：
  ① **裸 async callable**（0.2.32 契约逐字不变）；
  ② **`Plugin` 实例**：经 `validate_plugin` 校验；`name` 必须与插件自声明的
  命名空间**一致**（不一致拒绝，不让插件悄悄换名注册）；
  `provide` 必须为 async 且**必须已被重写**（继承而未重写的基类 `provide`
  是注册期 bug，不是渲染期 bug——直接拒）。

**测试**（`tests/test_sdui_provider_plugin.py` 12 条判据，RED→GREEN，
变异自证）：插件注册并解析出 (tree, state)；**同插件同时贡献 RPC 命令**
（`Application(plugins=[Dashboard()])` 后 `dashboard.refresh` 可调）；
名字不一致拒、未重写 `provide` 拒、非 async `provide` 拒、坏 slug 拒、重复拒；
**裸 callable 仍可注册**（向后兼容）；同步函数仍拒；基类 `provide` 报错可诊断；
`SduiProviderPlugin` 是 `Plugin` 子类；全程解析路径可用。
既有 15 条 0.2.32 判据零改动仍全绿。

**过程如实记录**：第一版漏了「未重写的基类 provide」检查——判据
`test_a_plugin_without_provide_is_refused` 当即把它抓出来（继承的基方法
能注册、调用才抛）。改为注册期拒绝：提供者必须真的实现界面。

全量：`1009 passed, 2 skipped`（0.2.63 基线）→ 加 12 条后 `1021 passed, 2 skipped`。

## 0.2.63 — 第五个官方插件 `DesktopEntryPlugin`（"任意功能都插件化"的集成面）（2026-12-12）

**集成面插件化**：「任何功能都插件化，包括已有的功能」。此前 `desktop/entries.py`
的一整组函数（create_entry / create_launcher / remove_entry / entry_exists /
launcher_name / launcher_path）是**裸模块函数**，只能从 Python 调用——桌面
集成面从未走插件协议。改为经插件协议暴露：JS 可直接 `desktop.createEntry`，
全部委托既有实现（**零改动**），只是加了插件边界的输入校验。

**测试**（`tests/test_desktop_entry_plugin.py` 20 条判据，RED→GREEN，变异自证）：真写出 `.desktop` 且字段齐（Name/Comment/Exec）；entryExists 与现实一致；removeEntry 删除并回报 true/false；createLauncher 产出可执行 launcher；坏 name/command/icon/comment/identifier 各拒且 `INVALID_PARAMS` 点名字段；穿越名被底层守卫挡住；门控三态（`[]` 隐藏 / `["desktop"]` 放行 / 窗口收窄挡住）。

全量：`989 passed, 2 skipped`（0.2.62 基线）→ 加 20 条后 `1009 passed, 2 skipped`。

## 0.2.62 — CLI 子命令插件化（"任何功能都插件化"的第三站：开发者工具面）（2026-12-12）

**顶层规则延续**：「任何功能都插件化，包括已有的功能」。0.2.61 把 RPC 核心 API
插件化，0.2.62 把**CLI 子命令**插件化——此前 `make_parser` 是五个子命令的
手写接线，这是框架里最后一大块未走插件协议的功能面。

**改动**：
- 新增 `cli_plugin.py`：`CliCommand` 形状的**官方 CLI 插件**
  （`name` / `help` / `configure(parser)` / `run(args)` 返回退出码）；
  五个内建命令（new / doctor / build / dev / icon）全部变为普通插件；
- `cli.py::make_parser` 改为遍历 `iter_cli_commands()` 注册——**第三方命令
  经 `register_cli_command()` 注册，同样被校验**（0.2.32 的 provider 注册表
 纪律：非空 name、`configure`/`run` 可调用、**重名拒绝**——蹲占内建命令名
  也拒）；
- 帮助文案、参数形状、退出码**逐字节不变**（既有全部判据零改动仍全绿）。

**测试**（`tests/test_cli_plugins.py` 12 条判据，RED→GREEN，变异自证）：
五内建命令齐、每个都是插件形状、解析器暴露五子命令、`new --directory` /
`doctor --json` / `build --console` / `icon source --output` 参数面不变；
第三方命令注册后进解析器、**真的能跑**（`main(["probe"])` 到达 `run`）、
重名拒、空名拒、`configure`/`run` 非可调用拒、**蹲占内建命令名拒**；
**0.2.25 的一行 `[失败]` 失败处理路径不变**（`forge dev` 在非项目目录仍是一行
消息 + 退出码 1）。
既有 `test_wiring_audit2.py` 的两条「icon 接线」判据随注册位置迁移改为断言
**真实行为**（`iter_cli_commands()` 含 icon、`forge icon logo.png` 的 handler
真到达 `icon.run`）——意图不变，断言跟随代码。

全量：`975 passed, 2 skipped`（0.2.61 基线）→ 加 12 条后 `989 passed, 2 skipped`。

## 0.2.61 — Everything is a plugin：核心 API 四个内建组也变为官方插件（2026-12-12）

**架构层对标（新的顶层规则）**：「任何功能都插件化，包括已有的功能」——此前
`Application._register_core_api` 用一份硬编码字典注册四个核心组，并由 0.2.43
的撞名守卫**保护**它们不被第三方覆盖。这意味着核心面是**内建**而不是**可插拔**。
本轮把四组也变成普通的第一方插件，使框架自身的能力与用户扩展走**同一条**注册路径。

**改动**：
- 新增 `plugins/core.py`：`SystemPlugin` / `WindowPlugin` / `StoragePlugin` /
  `ApplicationUpdatePlugin` 四个官方插件（`_CoreApiPlugin` 基类 + `_COMMANDS`），
  全部继承 `Plugin`（setup 持 app、commands 暴露**裸名**、名称即命名空间）；
- `application.py` 新增 `_build_core_plugins()`：
  **仍由 `core_api.build_core_api_registry` 作为唯一事实来源**，按前缀切分给
  各插件，再由 `_register_plugin_api` 统一注册——核心与第三方插件**同一注册
  主体、同一门控、同一校验**（新增只读视图 `app.core_plugins`）；
- **插件名规则放宽**（`plugin.py::_PLUGIN_NAME_RE`）：首字符仍须小写，但后续
  字符允许大写——因为 `applicationUpdate` 自 0.2.41 起就是公开 RPC 面，
  严格的「全小写 slug」会拒绝框架自己的插件；**首字符大写仍拒绝**
  （`Tray`）、点号仍拒绝（有判据钉住）。

**行为不变**：18 条核心命令与 0.2.61 之前逐字节一致（registry 派生方式证明），
门控语义、包封格式全部保持。既有全部 959 判据零改动仍全绿。

**测试**（`tests/test_core_api_plugins.py` 16 条判据，RED→GREEN，变异自证）：
split-by-prefix **精确复刻** registry（含 `handler == registry[name]`——
`==` 不是 `is`，绑定方法每次访问都是新对象）、四插件是 `Plugin` 子类且裸名
无点、**`applicationUpdate` 骆驼名可接受**（首字母大写/点号仍拒）、
核心插件在 `app.core_plugins` 可见且与第三方共存、**第三方 plugin 蹲占核心组
仍被拒**（0.2.43 守卫不弱）、`core_api=["storage"]` 只注册 storage 且另外三组
**完全不在 bridge.methods**、四组之外还剩 18 条命令。

全量：`959 passed, 2 skipped`（0.2.60 基线）→ 加 16 条后 `975 passed, 2 skipped`。

## 0.2.60 — 第四个官方插件 `ShortcutPlugin`（全局快捷键；首个可选依赖的插件）（2026-12-12）

**生态位差异对标**：Tauri 的 `global-shortcut` 让应用注册**系统级**热键
（失焦也生效，如「截图」「召唤窗口」）。这是唯一**无法做到纯标准库**的插件：
跨进程键盘钩子在三端都需要 OS 级监听。本框架按 0.2.54 `signing` 的
**可选依赖契约**处理——`pip install 'fasthtml-desktop[shortcuts]'`
（`pynput`，纯 Python over ctypes），核心安装体积不变。

**改动**（新增 `src/fasthtml_desktop/plugins/shortcut_plugin.py`）：
- `shortcut.capability` / `register {hotkey, event}` / `unregister {hotkey}` /
  `list` 四个命令；触发时经 `bridge.emit(event, {hotkey})` 发往**主窗口**
  （热键是应用级关注点，非窗口级——0.2.49 的默认）；
- **严格解析**：修饰键 + 普通键，未知修饰键**在错误里点名**（静默丢弃修饰键
  是最糟的热键 bug：用户按了和弦、什么都没发生、应用还说不出为什么）；
  接受 pynput 的尖括号拼写与朴素拼写两种写法；规范化名（修饰键排序+普通键
  收尾）让 register/list/unregister 说同一个名字；
- **重复注册拒绝**；注销未知热键是干净的 `false`；
- **后端懒加载**：没装 pynput 的机器照样建应用，`capability` 如实报告
  `false`，`register` 的报错**同时点名包名和 extra 名**（与 0.2.54 同口径）；
- **缺失后端时先停掉活 listener 再拒绝**——钩子 built from 已消失的库，
  留着只会往不可解析的代码里发回调（这条是判据抓出来的真实缺陷）；
- listener 置 `daemon=True`（绝不阻塞退出）；`closing` 停监听（0.2.53 事件集
  第三次被真实插件用上）；emit 路径不抛（0.2.30 教训）。

**测试**（`tests/test_shortcut_plugin.py` 35 条判据，RED→GREEN，
变异自证（同调用内完成）；**真机验证**：pynput 1.8.2 已安装，listener 真的
被构造并启动）：
解析 8 组（含别名/特殊键/4 种拒绝）、注册往返、**真的构造出 GlobalHotKeys
且 daemon 置位**、注销后停监听、重复注册拒、closing 停监听/非 closing 不停、
capability 上报、emit 不抛与转发、**后端缺失三态**（capability false、
register 点名包名+extra、**后端消失时旧 listener 必须被停掉**）、坏 hotkey/
坏 event 各拒、门控三态、四命令注册、**四插件从包导出且命名空间钉死**、
**`pyproject.toml` 里真的声明了 `shortcuts` extra**（结构判据，防「文档说
有、配置里没有」）。

**过程如实记录**：本轮被自己的判据抓出**两处真实实现缺陷**——
① `_TOKEN_RE` 不接受尖括号拼写（`<ctrl>+<alt>+p`）→ 入口统一 strip；
② 后端消失时 `_require_backend()` 先于 `_rebuild()` 抛错，旧 listener 无人停 →
改为「先停再拒」。两处均已修复并复跑全绿。

全量：`924 passed, 2 skipped`（0.2.59 基线）→ 加 35 条后 `959 passed, 2 skipped`。

## 0.2.59 — 第三个官方插件 `NotificationPlugin`（生态深化：原生通知，零新依赖）（2026-12-12）

**生态位差异对标**：Tauri 的 `notification` 是与 sql/clipboard 并列的第三个
高频官方能力；本框架此前**无法从 Python 发起系统通知**。

**改动**（新增 `src/fasthtml_desktop/plugins/notification_plugin.py`）：
- `notify.capability` / `notify.send {title, body?}` 两个命令；
- **按平台派发，且对平台诚实**：
  - Windows → PowerShell `ToastNotification` 真 toast（无额外依赖）；
  - Linux → `notify-send`（libnotify 在位时）；
  - macOS → `osascript -e 'display notification …'`；
  - **工具链缺失 → `NOTIFY_BACKEND_MISSING`，绝不静默 no-op**——「通知发出
    去了却没让用户看到」是最差结果（应用以为自己通知过了）；
  - **capability 探测与 send 派发共用同一个 backend 决策**，两者永不矛盾
    （本插件第一处设计纪律，有判据锁住）；
- **subprocess 失败折叠为 `NOTIFY_FAILED`**，绝不抛进调用方（0.2.30 教训）；
  超时同样折叠；
- 注入防御：macOS/PowerShell 各自转义引号，Linux 走整段 argv 无模板展开面；
- `title` 非空校验（`INVALID_PARAMS` 插件层消息）；门控三态同 0.2.41/0.2.52。

**测试**（`tests/test_notification_plugin.py` 25 条判据，RED→GREEN，
变异自证（同调用内完成））：三平台 capability 上报、三平台 send 的真实 argv
断言（notify-send 参数、osascript 转义、PowerShell `ToastText02` 与引号翻倍）、
无 body 合法、无工具链给可诊断错误（且点名缺的是哪个）、非零退出/超时折叠、
坏 title/坏 body 各拒、`body=None` 等同空、门控三态、两命令注册、
三插件从包导出且命名空间钉死。

全量：`899 passed, 2 skipped`（0.2.58 基线）→ 加 25 条后 `924 passed, 2 skipped`。

## 0.2.58 — 第二个官方插件 `ClipboardPlugin`（生态深化：剪贴板能力，零新依赖）（2026-12-11）

**生态位差异对标**：Tauri 的 `clipboard-manager` 是**最常被用**的官方插件之一；
本框架此前**没有剪贴板能力**，应用需要就得自己写一段 Python↔JS 的剪贴板往返
——正是再次回到 Electron 模式的时刻。作为「纯 Python 生态」的第二个官方插件，
选纯标准库（`tkinter`，pywebview 本来就需要它），**安装框架不会因此长大**。

**改动**（新增 `src/fasthtml_desktop/plugins/clipboard_plugin.py`）：
- `clipboard.read` / `clipboard.write {text}` / `clipboard.clear` 三个命令；
- **headless 安全**：无图形环境（CI/ssh，无 DISPLAY）时 tkinter 报错，插件
  返回**可诊断的 `CLIPBOARD_UNAVAILABLE`** 而不是把异常砸回调用方（0.2.30
  的 GUI 事件回调教训）；
- **校验先行**：`text` 非字符串时给插件层的 `INVALID_PARAMS`（而不是被桥
  吞成无信息量的 `INTERNAL_ERROR`——0.2.57 的教训已复制进此插件）；
- **生命周期**：`closing` 销毁 Tk root（0.2.53 的事件集第二次被真实插件用上），
  销毁失败也绝不抛进关闭路径；非 closing 事件不掉 root；
- **门控**：`core_api=[]` 隐藏、`core_api=["clipboard"]` 只放行它、
  per-window 收窄（0.2.52）也能挡住它。

**测试**（`tests/test_clipboard_plugin.py` 19 条判据，RED→GREEN，变异自证）：
read/write/clear 往返、write 是 clear+append 两次调用、非字符串/空 text 各拒、
无图形环境给可诊断错误、closing 销毁 root 且失败也吞、非 closing 保留、
门控三态、三命令注册。
**测试纪律**：全部用**假剪贴板**（`_FakeClipboard`），**绝不触碰开发者真实
剪贴板**——与 0.2.56 `calc.exe` 探针同一个教训。

全量：`880 passed, 2 skipped`（0.2.57 基线）→ 加 19 条后 `899 passed, 2 skipped`。

## 0.2.57 — 首个官方插件 `SqlitePlugin`（生态位深化：把 0.2.43 的扩展点变成真实能力）（2026-12-11）

**生态位差异对标**：Tauri 有一整套**官方插件**（sql/store/http/fs/dialog/
notification/tray…）；本框架 0.2.43 落地了插件**系统**，但当时**没有随框架发布
任何插件**——扩展点只被测试双精度证，没有真实能力背书。本框架定位里「纯 Python
生态」第一条就该是**零依赖**的官方插件，所以选 stdlib `sqlite3` 打头。

**改动**（新增 `src/fasthtml_desktop/plugins/`）：
- 新 `fasthtml_desktop.plugins` 子包，`SqlitePlugin`（`sql.*` 4 个命令：
  `open`/`execute`/`query`/`close`）；
- **安全性质**（每条都有判据）：
  - **path 守卫**：库名只许解析在**应用数据目录**下，`..`/绝对外路径一律
    `INVALID_PARAMS`（与 0.2.10/0.2.4 同口径）；
  - **只允许参数化查询**：值经 `params` 走 sqlite3 占位符，绝不拼进 SQL
    字符串——`evil` 注入样例实测被当数据存下、表未被删；
  - `sql` 非空校验、plugin 未 setup 时的 actionable 报错；
  - **execute 提交**（read-your-writes），`query` 返回 dict 行（`sqlite3.Row`）；
  - **`closing` 生命周期事件关掉所有连接**（0.2.53 的事件集第一次被真实插件用上）；
  - **抛 `BridgeError` 而不是 `ValueError`**——否则桥会把插件的人话报错压成
    无信息量的 `INTERNAL_ERROR`（这是把插件接进桥时踩到的第一个坑）。
- **门控走同一套机制**：`core_api=[]` 完全隐藏插件、`core_api=["sql"]` 只放行
  它、**per-window 收窄（0.2.52）也能挡住它**——三个判据钉住。

**测试**（`tests/test_sqlite_plugin.py` 21 条判据，RED→GREEN，变异自证）：
建表/插入/查询往返、注入样例被当数据、4 种路径逃逸各拒、数据目录内绝对路径放行、
嵌套目录自动创建、空 SQL 拒、坏库名拒、坏 SQL 响亮失败（不崩）、close 单/全/未知、
`closing` 关闭并遗忘全部连接、**非 closing 事件不掉连接**、门控三态、
`sql.*` 四命令在 `bridge.methods`。

全量：`859 passed, 2 skipped`（0.2.56 基线）→ 加 21 条后 `880 passed, 2 skipped`。

## 0.2.56 — rpm 打包（Linux 打包器支持面收尾：deb/AppImage/rpm 三格式齐全）（2026-12-11）

**生态位差异对标（§5 的打包器支持面收尾）**：Tauri 的 Linux target 可打
deb / rpm / AppImage；本框架 0.2.55 补了 AppImage，但 **Fedora/RHEL 用户
的原生包管理器仍然没有对应的 rpm 产物**——他们只能装 AppImage（不 integration）
或自己写 spec。本轮补上最后一块。

**改动**：
- `settings.py`：`[packaging] linuxFormat` 的合法值由 `{deb, appimage}`
  扩展为 `{deb, appimage, rpm}`（`PackagingSettings` 文档同步）；未知值
  仍构造期拒（0.2.31 纪律不放松）；
- `pkg/installer.py`：
  - `_linux_format()` 返回 `rpm` 时 `installer_path` 后缀为 `.rpm`；
  - `create_installer` 按格式分派到 `_rpm()`；
  - `_rpm()` 复用 `_linux` 的暂存纪律：`build/cache/rpm` 隔离 topdir
    （`--define "_topdir ..."`），payload 先 stage 到 `%_sourcedir`，
    `%install` 用 heredoc 写出合法的 `%files` 清单；缺 `rpmbuild` 时报错
    **点名 dnf 安装命令并给出 deb/appimage 回退**；
  - `verify_installer` 接受 RPM 魔数 `\xed\xab\xee\xdb`（此前只有 deb 的
    `!<arch>` 与 AppImage 的 ELF 两种）；
- **顺带修复测试自身的纪律问题**（0.2.57 记）：两处测试用真实
  `C:\Windows\system32\calc.exe` 当探针路径，`system.openPath` 在门控放行时
  会经 `os.startfile` **真的启动系统计算器**（开发者机器上不停弹窗）。
  改用不存在的 `C:\nonexistent-forge-tests\no-such.exe`，并加注释锁住。

**测试**（`tests/test_rpm_packaging.py` 14 条判据 + `test_appimage_packaging.py`
同步改，RED→GREEN，行为变异自证——把 RPM 魔数接受删掉后 verify 判据转红）：
格式选择三态后缀互不相同；spec 含全部必填 tag 且 `%install`/`%files` 正确；
payload 必须 stage 到 `%_sourcedir`；产物是 RPM 魔数且 verify 通过；
非包文件仍被拒；`create_installer` 分派到 rpm；缺 payload/图标/tool 各给
可行动报错；换行字段拒。AppImage 测试的「非法格式」清单同步去掉 `rpm`。
既有 824 条判据零改动仍全绿（纯增量）。

全量：`824 passed, 2 skipped`（0.2.55 基线）→ 加 14 条后 `859 passed, 2 skipped`。

## 0.2.55 — AppImage 打包（补齐 Tauri 打包器支持面：Linux 便携格式）（2026-12-11）

**生态位差异对标（§5 的打包器支持面）**：Tauri 的 Linux target 可打
deb / rpm / AppImage；本框架只有 deb。**没有 Debian 工具链的用户
（Arch/Fedora、Debian-less CI 镜像）没有任何可分发 Linux 产物**。AppImage
是自挂载的便携格式，不需要 root、不需要 dpkg——正是他们需要的。

**改动**：
- `settings.py`：新增 `PackagingSettings` 与 `[packaging] linuxFormat`
  （`deb` 默认 = **逐字节不变**；`appimage` = 便携格式；未知值构造期拒——
  登记进 `_KNOWN_TABLES`，0.2.31 未知键校验自动覆盖）；
- `pkg/installer.py`：
  - `_linux_format(settings)` 选格式，`installer_path` 的 Linux 后缀随之；
  - `_appimage(root, settings)` 产出符合规范的 **AppDir**：
    `AppRun`（可执行、内嵌 slug、执行 `usr/bin/<slug>`）、`<slug>.desktop`
    （AppDir 根 + `usr/share/applications` 规范副本）、`<slug>.png`、
    `usr/bin/<slug>`；
  - 同一个 `_run` 调用 `appimagetool`（AppImageKit，与 Tauri 同款），
    缺失时报错**点名下载地址并给出 deb 回退**；
  - `verify_installer` 接受 AppImage 的 **ELF 魔数**（不是 `!<arch>`）——
    否则新格式永远过不了校验；
- 沿用 0.2.2 的单行字段纪律（name/description/developer 进逐行解析的文件）。

**测试**（`tests/test_appimage_packaging.py` 19 条判据，RED→GREEN，变异自证）：
格式选择（默认 deb / 显式 appimage / 大小写不敏感 / 未知值拒 / 空串拒 /
登记表同步 / 未知键拒）；AppDir 布局符合规范（AppRun 可执行且内嵌 slug、
desktop 条目字段正确）；产物是 ELF AppImage 且可执行；`verify_installer`
接受 ELF 头、仍拒垃圾文件；`create_installer` 分派到 AppImage、**deb 默认
路径零改动**（回归）；缺 payload / 缺图标 / 缺工具各给可行动报错；换行字段
拒。

全量：`824 passed, 2 skipped`（0.2.54 基线）→ 加 19 条后 `843 passed, 2 skipped`。

## 0.2.54 — 更新制品 Ed25519 签名（收口生态位差异 §5 的信任模型项）（2026-12-11）

**生态位差异对标**：Tauri 的更新器要求每个制品都由**应用内置公钥对应的私钥**
签名，未签名/错签一律拒绝安装。本框架此前只验下载字节的 SHA-256——那能证明
**传输完整性**，却证明不了**发布者身份**：发布渠道被污染时，SHA-256 与制品来自
同一处。这是 §5 里少数可闭环的信任模型差距。

**改动**：
- 新增 `src/fasthtml_desktop/update/signing.py`：`generate_keypair()` /
  `sign(priv, message)` / `verify(pub, message, signature_hex)` / `is_available()`。
  `verify` **一律返回 bool 不抛**（调用方契约是「验不过就拒绝」，不是「告诉
  我为啥畸形」）；密钥长度错误、签名非 hex 都返回 False；
  `cryptography` 缺失时报的错**点名 signing extra**，不是裸 ModuleNotFoundError；
- `settings.py`：`[applicationUpdate] publicKey`（base64 32 字节，默认空）；
  登记进 `_KNOWN_TABLES`（0.2.31 未知键校验自动覆盖）；
- `application_update.py`：`publicKey` 非空时，发布**必须**附带
  `<artifact>.sig` 资源，下载后**安装前**验签——不过则拒绝并删除已下载文件；
  无 `.sig` 且配了公钥 → 直接拒绝下载；`publicKey` 为空时行为与 0.2.54 之前
  **逐字节相同**（不强迫任何应用为继续更新而引入签名）；
- `pyproject.toml`：新增 `signing` optional extra（`cryptography>=42.0`），
  并入 `all`。

**测试**（`tests/test_signed_updates.py` 15 条判据，RED→GREEN，变异自证）：
密钥对往返、坏签名/坏密钥/畸形输入全返 False（不抛）、`is_available` 与真实
import 一致、缺 crypto 时点名 extra；配置默认空/读取并去空白/登记表同步；
`.sig` 必须恰好是 `<artifact>.sig` 同名兄弟（不猜）；无 URL 拒绝；
**端到端**：真签名放行且保留制品、篡改制品拒签、不可解析签名拒。

全量：`805 passed, 2 skipped`（0.2.53 baseline）→ 加 15 条后 `820 passed, 2 skipped`。

## 0.2.53 — 插件生命周期事件集扩充到窗口事件（G03 深化，对标文档深化清单收尾）（2026-12-11）

**深化项**：插件 `on_event` 此前只有 3 个**应用**事件（`startup`/`shown`/
`closing`）。Tauri 的插件还能拿**窗口**生命周期事件——托盘插件、状态持久化
插件正是靠 `minimized`/`maximized`/`restored`/`resized` 才能对完整窗口生命
周期作反应。

**改动**：
- `lifecycle.py`：`LIFECYCLE_EVENTS` 3 → **7** 个（应用 3 + 窗口 4）；新增
  `attach_window_events(window, sink, label)` 把 pywebview 的窗口事件挂到
  sink 上——**后端不暴露的事件跳过**（GTK 没有 `resized` 时不炸），回调转发
  `(event, label)`；
- window handle **本身不携带自己的 label**，所以 label 由调用方显式传入
  （`Application._windows` 是唯一知道这个映射的地方）；
- `application.py` 新增 `_emit_window_lifecycle(event, label)` sink（同一
  no-raise 契约：跑在 pywebview 事件分发里，插件异常绝不冒进 GUI 循环）；
- `runners.create_window` 创建主窗口时挂上（label = `PRIMARY_LABEL`）。

**测试**（`tests/test_lifecycle_window_events.py` 8 条判据，RED→GREEN，
变异自证）：事件集完整（7 个且应用事件在前）；`attach_window_events` **跳过
后端没有的事件**（GTK 无 `resized` 场景）；四个窗口事件逐个转发 `(event, label)`；
`dispatch` 带 label 转发；**坏插件不崩窗口事件**；`_emit_window_lifecycle` /
`attach_window_events` 签名钉住。
0.2.46 的「事件集恰好 3 个」判据同步演进为「应用 3 + 窗口 4 = 7，登记表封闭」——
这是深化而非回归。

全量：`797 passed, 2 skipped`（0.2.52 基线）→ 加 8 条后 `805 passed, 2 skipped`。

## 0.2.52 — per-window 能力门控（Tauri 的 per-window capability 对齐，深化 G02/G04）（2026-12-11）

**深化项**：0.2.41/0.2.44 的能力门控是**全局**的——一套组给整个应用。Tauri 的
capability 文件是**按窗口**授予的：渲染不可信内容的二级窗口理当比主窗口拿得少，
哪怕同一个二进制。多窗口注册表（0.2.49）已在，现在门控也能跟着分窗口。

**改动**：
- 新增 `src/fasthtml_desktop/capabilities.py`：`CapabilityRegistry`
  （线程安全 label→组集合表）——`register`/`unregister`/`labels`/`len`/
  `contains`、`resolve(label)`、`allows(method, label)`；
  **per-window 条目 REPLACE 全局集**（这是唯一能「收窄」授予的语义，取并集
  永远只会放宽）；无条目的 label **继承全局集**（向后兼容）；
- `bridge/__init__.py`：`call(method, params, request_id, window=None)` 增加
  label 门控——窗口未被授予时返回 `METHOD_NOT_FOUND`（0.2.41 契约，被收窄的
  窗口「根本看不到」该能力）；**未安装注册表的 bridge 行为逐字节不变**；
- `application.py`：构造 `_capability_registry`（全局集取自
  `core_api`/`[capabilities]` 的解析结果）并装到 bridge 上；
  **`open_window()` 不会自动收窄**——必须显式 `register(label, groups)`。

**测试**（`tests/test_per_window_capabilities.py` 18 条判据，RED→GREEN，
变异自证）：注册表 12 条（全局 None=不限制、全局集限制一切、
`set_global(None)` 还原、**per-window 取代全局**、只能收窄、空白 label 拒、
未知 label 回落全局、unregister 两态、labels/len/contains、`allows` 按组前缀）；
bridge 3 条（无注册表不变、被收窄窗口 `METHOD_NOT_FOUND`、不限制窗口全通）；
Application 3 条（注册表已装、全局集与 `core_api` 一致、
**「主窗口全开 + 二级窗口收窄到 storage」真实场景**、`open_window` 不自动收窄）。

**过程如实记录**：一条断言先写错——我以为「无 label 的调用也受全局空集
约束」，但正确契约是：**调用时的 per-window 检查只在有 label 时适用**，
全局门控继续留在注册时（这正是让所有既有调用者逐字节不变的原因）。
测试改为断言这个正确的向后兼容契约。

全量：`779 passed, 2 skipped`（0.2.51 基线）→ 加 18 条后 `797 passed, 2 skipped`。

## 0.2.51 — per-window CSP 策略注册表（深化 G07；Tauri per-capability CSP 对齐）（2026-12-11）

**深化项**：0.2.48 给**每个页面**都上了同一份 CSP。Tauri 的 capability 模型
能按**窗口**给不同策略——不可信的二级窗口理应比主窗口更严。本框架 0.2.49
建好了多窗口注册表，现在 CSP 也能跟着分窗口。

**改动**（新增 `src/fasthtml_desktop/per_window_csp.py`）：
- `CspRegistry(default)`：线程安全的 label→policy 表（label 与 0.2.49 的
  `WindowRegistry` 同一套）；
- `register(label, policy)` / `set_default(policy)` / `unregister(label)` /
  `resolve(label)` / `labels()` / `len()`；
- **`resolve` 对未知 label 回落到默认策略**——0.2.48 的姿态是「每个被服务的
  页面都带策略」，未配置的窗口继承默认，**绝不漏头**；
- 存的是**策略字符串**（不是 builder），中间件不必在请求时再 import 指令表，
  测试也能钉死字面量。

**测试**（`tests/test_per_window_csp.py` 16 条判据，RED→GREEN，变异自证）：
空默认拒、默认可读、注册/解析、裸字符串接受、空白 label/空白 policy 各拒、
label 去首尾空白、**未知 label 回落默认（不漏头）**、`DEFAULT_LABEL` 常量钉住、
`set_default` 替换/拒空、unregister 两态、len 计数、重复注册覆盖、
**「主窗口宽松 + 二级窗口锁死 + 第三窗继承默认」的真实场景**。

全量：`763 passed, 2 skipped`（0.2.50 基线）→ 加 16 条后 `779 passed, 2 skipped`。

## 0.2.50 — `window.*` API 支持按 label 寻址多窗口（G04 深化，多窗口能力补全）（2026-12-11）

**缺口**：0.2.49 建好了注册表——第二个窗口**能开、能建、能收事件**，但
`window.*` 六个方法（minimize/maximize/restore/toggleFullscreen/close）加
`getState` **仍然只碰主窗口**：能打开第二个窗口却没法最小化它。多窗口能力
只做了一半。

**改动**（`services/system.py`）：
- 六个窗口方法 + `getState` 增加可选 `window` 参数：
  `window.minimize` → 主窗口（**逐字节不变**）；
  `window.minimize(window="w2")` → 那个窗口；
- 空 label 解析到 primary（历史行为）；**未知 label 抛
  `INVALID_PARAMS` 且列出可用窗口**（不可解析的调用目标是调用方错误，
  静默丢弃比响亮失败更糟——0.2.35 教训）；
- 未装注册表的独立 `SystemService` 只有主窗口，任何非空 label 一律拒绝；
- **三个对话框保持 primary-only**：对话框本质上对打开它的窗口是模态的，
  而 JS 调用方无从命名——签名不新增 `window`。

**测试**（`tests/test_window_api_labels.py` 16 条判据，RED→GREEN，变异自证）：
空 label 命中 primary（兼容）；label 精确命中第二窗且**不碰主窗**；四个
动作 + close + getState 逐个接受 label；**primary 也可按自己的 label 寻址**；
未知 label → `INVALID_PARAMS` 且**错误里列出可用窗口**；无注册表时拒绝
label 但 primary 仍可用；**真实 RPC 路径**（`bridge.call("window.minimize",
{"window": "second"})`）与未知 label 走 `INVALID_PARAMS` 而非 `INTERNAL_ERROR`；
三个对话框签名不许有 `window`（结构判据，防「顺手也给对话框加了」）。

全量：`747 passed, 2 skipped`（0.2.49 基线）→ 加 16 条后 `763 passed, 2 skipped`。

## 0.2.49 — 多窗口注册表（对标 Tauri 多窗口架构，关闭 G04，架构层清零）（2026-12-11）

**架构层对标**：Tauri 是多窗口设计的（`WebviewWindowBuilder` 按 label 寻址）；
本框架此前是**严格单窗口**——`Application.window` 单槽、`SystemService` 经
provider lambda 认「那个窗口」、`Bridge` 单 `_window` 派发事件。这是架构层
最后一个开放差距。

**改动**：
- 新增 `src/fasthtml_desktop/windows.py`：`WindowRegistry`（线程安全的
  label→handle 表）——自动 mint label（`w1`/`w2`…）、拒重复 label、首窗即
  primary、`primary=True` 可改指、**primary 还有别的窗口时拒绝移除**（否则
  所有 `app.window` 读者会悬空）、`resolve(label)` 解析（空=primary）；
- `application.py`：`self.window` 从单槽改为 **property 别名**（读=primary、
  写=`app.window = w` 设 primary，**预 0.2.49 的习语逐字不变**），新增
  `open_window(handle, label=...)` 注册额外窗口；`SystemService` 的 provider
  lambda 改认 `self._windows.primary`；
- `bridge/__init__.py`：`emit(event, data, *, window=None)` 增加 label 路由，
  `None` 仍走 primary（历史行为）；`set_window_registry` 安装路由表，
  **未安装时 bridge 保持单窗口行为**（独立使用/测试场景不变）。

**测试**（`tests/test_multi_window_registry.py` 21 条判据，RED→GREEN，
变异自证）：注册表 11 条（首窗即 primary、空 label 自动 mint、空白 label 拒、
重复 label 拒、显式 label、`resolve` 三态、primary 改指、**删非 primary 行/删
primary 拒/删最后一个 primary 行**）；Application 集成 5 条（`app.window` 别名
读写、设 None 清空、`open_window` 不改 primary、先开窗即成 primary、
`SystemService` 认 primary）；emit 路由 5 条（默认只发 primary、带 label 精确
路由、未知 label 静默丢弃、**独立 bridge 无注册表时保持单窗口**、
`PRIMARY_LABEL` 常量钉住）。

**兼容性**：`app.window = w` 与 `app.window` 读的语义逐字节不变 → 全部既有
726 条判据零改动仍全绿（这是本无量级的设计约束，也是本次「关闭架构层最后
一项」的前提）。

全量：`726 passed, 2 skipped`（0.2.48 基线）→ 加 21 条后 `747 passed, 2 skipped`。

## 0.2.48 — CSP 注入（对标 Tauri 默认安全策略，关闭 G07）（2026-12-11）

**对准内膜**：Tauri 对它加载的每个窗口都带默认 Content-Security-Policy；
本框架的窗口加载本地 ASGI 应用，此前**没有任何 CSP 头**——页面里引入的
第三方 script 标签、内联事件处理器（`on*`）都不受约束。渲染进程就是攻击面。

**改动**：
- 新增 `src/fasthtml_desktop/csp.py`：
  - `build_csp(origin, extra_directives) -> str`：默认策略字符串
    （`default-src 'self'` / `script-src 'self'` / `style-src ... 'unsafe-inline'`
    / `img-src 'self' data:` / `connect-src 'self'` / `frame-ancestors 'self'`
    / `base-uri 'self'` / `form-action 'self'` / `object-src 'none'` /
    `upgrade-insecure-requests`）——**字节稳定**，应用可按 key 覆盖或追加新
    指令（`extra_directives`）；
  - `CSPMiddleware`（Starlette `BaseHTTPMiddleware` 风格端）：经
    `app.add_middleware(...)` 挂载，**保持 app 对象同一性**；
  - `csp_middleware(app, ...)` 函数形态留给纯 ASGI callable。
- `server.py` 的 `build_asgi_app` 默认把 `CSPMiddleware` 挂上（Tauri 的默认
  姿态：开着，除非应用关掉）：只对 **2xx** 响应打头，错误页不受影响。

**测试**（`tests/test_csp_middleware.py` 8 条判据，RED→GREEN，变异自证）：
默认 CSP 逐条断言且字节稳定、`extra_directives` 覆盖/追加、None 同默认；
2xx 恰好一次打头、**500 不打头**；函数形态是新 callable 且带 `__wrapped__`。
服务层既有三条判据（`build_asgi_app` 返回 fasthtml app、传入 app `is` 相同、
`Application.build_asgi` 与 server 层一致）**零改动仍全绿**——证明中间件
没有破坏「同一对象」契约（这是本无量级的设计约束）。

**过程如实记录**：首版用 `return csp_middleware(app)` 包住返回值，直接
**打破**了 0.2 就立下的 `build_asgi_app(asgi_app=x) is x` 契约（12 条既有判据
转红）——那三条服务层判据不是写错了，是我错了。改为「走 app 自己的
middleware 栈」，契约恢复且 CSP 仍生效。

全量：`716 passed, 2 skipped`（0.2.47 基线）→ 加 8 条后 `723 passed, 2 skipped`。

## 0.2.47 — 拆上帝对象：run/serve 装配抽到独立模块（G05 切片 3/3，`application.py` 收敛到纯编排层）（2026-12-11）

**架构层对标**：Tauri 的 crate 分层里「应用生命周期」是独立 crate；
本框架的 `application.py` 还拖着 `run()` 的 ~50 行装配体（Linux env、单实例
acquire/release、屏幕比例→窗口 kwargs、0.2.42 窗口状态覆盖、`create_window`、
`shown`/`closing` 事件挂载、focus-poll 安装、`webview.start`）外加
`serve()` / `_start_server()`。本轮把三者全部切出，是 G05 的最后一刀。

**改动**（**纯搬移，行为零变化**）：
- 新增 `src/fasthtml_desktop/runners.py`：
  - `start_server_background(app)` — 守护线程起 uvicorn；
  - `serve_forever(app)` — 无头 ASGI 模式；
  - `create_window(app, webview, *, dev, chrome, icon)` — 完整窗口装配。
- `application.py` 里 `run` / `serve` / `_start_server` 退成**一行委托**；
  **单实例 acquire/release 仍留在 `run`**（必须跨整个 run 周期，搬走会破契约——
  专门判据锁住）。

**行数变化**：`application.py` 313 → **279**（−34），新增 `runners.py` 94 行
（含文档串，实际逻辑约 60 行）。`application.py` 至此只剩「构造 → 配置 →
委托 run」的编排层。

**测试**（`tests/test_runners_module.py` 7 条判据，RED→GREEN，变异自证）：
`run` 体不再含窗口装配（`_runners.create_window` 必在、`build_window_kwargs`/
`WEBKIT_`/`webview.start`/`install_focus_poll` 必不在）；`serve` /
`_start_server` 是薄委托；**单实例 acquire/release 仍留在 `run`**；
`runners` 三个公开函数可调用；`create_window` 签名锁定（app + webview +
dev/chrome/icon 关键字）；`create_window` 走 `Application` 的 0.2.45/0.2.46
委托（`_restore/_save_window_state` / `_emit_lifecycle`），且**没有把已搬走的
逻辑又内联回去**（结构判据）。
既有全量零改动仍全绿（纯搬移的回归锁）。

全量：`709 passed, 2 skipped`（0.2.46 基线）→ 加 7 条后 `716 passed, 2 skipped`。

## 0.2.46 — 拆上帝对象：核心 API 注册表 + 生命周期分发抽到独立模块（G05 切片 2/3）（2026-12-11）

**架构层对标**：Tauri 的 crate 分层把 **IPC 分发器** 与 **事件总线** 各自独立；
本框架这两块仍内联在 `application.py`（18 条核心 API 的字典 + 0.2.41 的能力门控
循环 + 0.2.30 的「绝不抛进 GUI 循环」事件分发）。本轮把两者也切出去，
是 G05（关注点分离）的第二片。

**改动**（**纯搬移，行为零变化**）：
- 新增 `src/fasthtml_desktop/core_api.py`：`build_core_api_registry(...)`
  返回 18 条全限定名的 `{名称: 处理器}` 字典（核心面的**单一事实来源**）+
  `gate_names(registry, core_api)` 实现 0.2.41 的组门控过滤；
- 新增 `src/fasthtml_desktop/lifecycle.py`：`dispatch(plugins, event, *args)`
  承载 0.2.30 的「永不抛进 GUI 循环」契约 + `LIFECYCLE_EVENTS` 常量；
- `application.py` 删掉内联的 18 条字典与事件循环，`_register_core_api` /
  `_emit_lifecycle` 退成**薄委托**，公共面不变。

**行数变化**：`application.py` 332 → **296**（−36 行），新增
`core_api.py`（60 行）+ `lifecycle.py`（42 行）。

**测试**（`tests/test_core_api_and_lifecycle_modules.py` 12 条判据，RED→GREEN，
变异自证）：注册表 18 条且与 `app.bridge.methods` 完全一致（**单一事实来源**
判据——搬移后不会「复制一份」）；门控三态（None 全通/`[]` 全关/单组）；
分发到所有插件、**坏插件不崩且后续插件仍执行**（0.2.30 教训，无需 Application
即可测）、参数转发；**结构判据**锁住 `Application._register_core_api` 的源码里
不再有内联字典、`_emit_lifecycle` 源码里没有 per-plugin try/except——防止
「逻辑又长回来」；四组各 6/6/3/3 条的计数分布。
既有 11 条 0.2.41 判据中 1 条的精确计数机制随字典迁移改为从 `core_api.py`
派生（判据本身不变，只是读取位置变了——纯搬移锁的同步更新）。

全量：`697 passed, 2 skipped`（0.2.45 基线）→ 加 12 条后 `709 passed, 2 skipped`。

## 0.2.45 — 拆上帝对象：窗口状态持久化抽到独立模块（Tauri crate 分层对齐，G05 进行中）（2026-12-11）

**架构层对标**：Tauri 的架构是**按关注点拆的小 crate**；本框架的
`application.py` 是 393 行上帝对象（生命周期+服务+窗口+几何+核心 API+能力
门控+存储+更新器）。本轮把**窗口状态持久化**（0.2.42 加的那 80 行逻辑）抽成
独立模块，是 G05（关注点分离）的第一片。

**改动**（**纯搬移，行为零变化**）：
- 新增 `src/fasthtml_desktop/window_state.py`：`WindowStateManager(storage)`
  的 `read()` / `restore(screen, kw)` / `save(window)` 三个方法 +
  `WINDOW_STATE_KEY` 常量 + 两个越界常数；
- `application.py` 里删掉内联的 `_read_window_state`（80 行逻辑），
  保留两个**薄委托** `_restore_window_state` / `_save_window_state`，
  公共面不变；`WINDOW_STATE_KEY` 从新模块**再导出**，旧 import 路径稳定。
- `Application.__init__` 里构造 `_window_state_manager`（构造期而非 run 期，
  便于无头/测试场景触达）。

**行数变化**：`application.py` 393 → **332**（−61 行），新增
`window_state.py` **136 行**（含文档串与判据说明，实际逻辑约 90 行）。

**测试**（`tests/test_window_state_module.py` 8 条判据，RED→GREEN，变异自证）：
搬移后 `Application` 不再拥有 `_read_window_state`（判据锁住「逻辑真走了」）、
`WINDOW_STATE_KEY` 在新模块可 import 且值不变、管理器由 Application 构造、
**直接驱动管理器**的 save/read 往返、坏 payload 全回落、出屏坐标丢弃、
save 永抛、`Application` 的两个委托方法**确实只是委托**（monkeypatch 管理器
后断言调用透传，而非逻辑副本）。
既有 23 条窗口状态判据（`test_window_state_persistence.py`）**零改动**仍全绿——
纯搬移的回归锁。

全量：`689 passed, 2 skipped`（0.2.44 基线）→ 加 8 条后 `697 passed, 2 skipped`。

## 0.2.44 — 能力表声明式（`forge.toml [capabilities]`，对标 Tauri capability 文件，关闭 G06）（2026-12-11）

**架构层对标**：0.2.41 的能力门控是**构造参数**（`Application(..., core_api=[...])`），
门控姿态只能写在 Python 代码里。Tauri 的 capability 模型是**声明式**的——capability
文件在项目里、决定哪些命令被放行。本框架的对应物就该是 `forge.toml` 的一张表。

**改动**：
- `settings.py` 新增 `CapabilitySettings(enabled: tuple[str, ...] | None)` 与
  `[capabilities]` 表（`_KNOWN_TABLES` 同步登记，0.2.31 的未知键校验自动覆盖
  表名/键名拼写错误）；
- 读表语义对齐 Tauri：**缺表 = 全开**（向后兼容）；`[capabilities]` 有表但无
  `enabled` 键 = 全开；`enabled = []` = 全关（锁定姿态，只剩业务 `@api_method`）；
  条目必须是非空字符串（组名），拼写错误的组名在 `Application` 构造期报错
  （不静默放行，与 Tauri 启动时报未知 capability 的口径一致）。
- `application.py`：`core_api` 显式传参仍然优先（运行时/单测用），**未显式传参
  时**读 `settings.capabilities.enabled`；校验集合 = 核心组 ∪ 已注册插件命名空间。

**测试**（`tests/test_capabilities_in_config.py` 10 条判据，RED→GREEN，变异自证）：
缺表全开；表限定 `["storage"]`；`enabled=[]` 全关；插件名合法为能力组（未注册
时拒、注册时通）；非字符串条目拒；有表无 `enabled` 键 = 默认；`[capabilities]`
内未知键（`enabledd`）被 0.2.31 拒；构造参数仍可覆盖配置表；
登记表同步判据 ×2（`[capabilities]` 必须在 `_KNOWN_TABLES`；表内键必须真被读取——
防「登记了没人读」的幻影键，与 0.2.31 的 C11/C12 同口径）。

全量：`679 passed, 2 skipped`（0.2.43 基线）→ 加 10 条后 `689 passed, 2 skipped`。

## 0.2.43 — 插件/扩展系统（Tauri 插件体系对齐，架构层首片）（2026-12-11）

**架构层对标**：Tauri 的架构骨架是**插件系统**——核心 crate 不认识 tray/SQL/
updater，每个 `tauri-plugin-*` 贡献「命令 + 权限 + 生命周期钩子 + JS 绑定」。
本框架之前**完全没有扩展点**：`application.py`（315 行）是上帝对象，加一个能力
就得改 `_register_core_api` 的字典字面量；0.2.41 的能力门控只能描述**内建**组；
生命周期工作硬编码在一个 `_on_shown` 回调里。

**改动**：
- 新增 `src/fasthtml_desktop/plugin.py`：`Plugin` 基类（`name` / `commands()` /
  `setup(app)` / `on_event(event, *args)`）+ `validate_plugin` / `collect_commands`
  两个校验器（坏插件在构造期就报错，不给「第一次调用时才炸」的余地，0.2.32 教训）。
- `Application(..., plugins=[...])`：
  - 插件名 = **命名空间 = 能力组**（三重复用：RPC 前缀、能力门控组、事件路由键）；
  - 命令按 `<plugin>.<cmd>` 注册；`collect_commands` 拒点号命令名（防逃进别的
    命名空间 / 绕过门控）；
  - `core_api` 校验的已知组 = 核心组 ∪ 插件名，**同一机制同时门控核心与插件**；
  - 生命周期事件 `startup`（构造末）、`shown` / `closing`（窗口事件）转发给每个
    插件的 `on_event`，异常**绝不**冒进 GUI 事件循环（0.2.30 教训，记日志）。
- 插件名与核心组撞名（`system`/`window`/`storage`/`applicationUpdate`）直接拒；
  同名插件也拒（0.2.32 教训）。
- 公开 API：`fasthtml_desktop.Plugin`。

**测试**（`tests/test_plugin_system.py` 17 条判据，RED→GREEN，变异自证）：
命名空间化、插件即能力组（门控/放行/全关三态）、多插件互不串、`startup` 顺序
（先 `setup` 后事件）、`setup` 拿到 app 实例、坏事件不崩、6 种坏名各拒、重名拒、
撞核心组拒、点号命令拒、非可调用命令拒、commands 必须映射、只读视图
（`plugins` / `plugin_names`）。

**对标文档同步重排**：`docs/TAURI-BENCHMARK.md` 差距表改为**架构层 → 模块层 →
功能点层**三层（G01–G08 架构、G09–G20 模块/功能），本轮收口 **G01**（扩展点），
下一轮计划改为「架构层剩余差距优先」。

全量：`662 passed, 2 skipped`（0.2.42 基线）→ 加 17 条后 `679 passed, 2 skipped`。

## 0.2.42 — 窗口几何持久化（Tauri window-state 对齐，关闭 G17）+ 存储隔离修复（2026-12-11）

**对标缺口（G17）**：几何每轮都从 `settings.window.*_ratio` 推导，用户调整过的
窗口大小/位置**重启即丢**。Tauri 的 `window-state` 插件会存 `{width,height,x,y,
maximized}`，关窗时写、开窗时读，并**钳到当前屏幕**（拔了显示器/降分辨率后不能
开成用户看不见的窗口）。

**改动**（`src/fasthtml_desktop/application.py`）：
- `_save_window_state()` 挂到 `closing` 事件（`closed` 之后后端可能已不报几何）；
- `_restore_window_state()` 覆盖在 ratio 默认值之上：尺寸钳到屏幕、**完全**出屏的
  坐标丢弃（局部出屏保留——标题栏可达即可）、`maximized` 与 `fullscreen` 冲突时
  取 maximized；
- 损坏/越界/形状错误的 payload **回落默认**，绝不打开 0×0 窗口；
- 两条路径都不抛：closing 必须永远成功，`window=None` / 几何读不到 / 存储只读全兜住。

**顺带修复（测试暴露的真实缺陷）**：`Settings.app_data_dir` 在 Windows 上只读
`APPDATA`，无视测试设的 `XDG_DATA_HOME`——所以前一个测试存下的窗口状态会**污染**
后一个测试「无存档」的前提（实测 1024×768 串进 1280×720 断言）。现在所有平台
都先认 `XDG_DATA_HOME`（与 `download_dir` 口径一致），测试隔离恢复。

**测试**（`tests/test_window_state_persistence.py` 23 条判据，RED→GREEN，变异自证）：
存档几何恢复、无存档保持默认、出屏坐标丢弃、局部出屏保留、10 种坏 payload 各回落
默认、maximized 覆盖 fullscreen、save 永抛、round-trip、能力门控不阻内部 Python
存取（只挡 RPC 面，0.2.41 契约不变）。

全量：`639 passed, 2 skipped`（0.2.41 基线）→ 加 23 条后 `662 passed, 2 skipped`。

## 0.2.41 — 核心 API 能力门控（对标 Tauri Capability，关闭 G01）（2026-12-11）

**对标发现**：Tauri 2.0 的每个 IPC 命令都必须在 capability 文件里显式授予；
FastHTML-Desktop 的 18 个核心 API（`system.*`/`window.*`/`storage.*`/
`applicationUpdate.*`）是**无条件注册**的——窗口内任何 JS 都能调 `system.openPath`
（启动任意程序/URL）、写 `storage`、驱动更新器。对渲染远端内容/第三方组件的应用，
这是一个真实暴露面。

**改动**（`src/fasthtml_desktop/application.py`）：
- 新增 `CORE_API_GROUPS = ("system", "window", "storage", "applicationUpdate")`；
- `Application(..., core_api=None)`：默认 `None` = 全量开放（**向后兼容，现有应用逐
  字节不变**）；`core_api=["storage"]` 只注册该组；`core_api=[]` 关掉全部核心 API，
  只剩业务 `@api_method`（锁定姿态）；
- 构造期校验未知组名（fail fast，不让拼写错误静默失效），拒绝把单个字符串当一组迭代；
- 被门挡掉的方法走 `METHOD_NOT_FOUND`，不留半截桩。

**测试**（`tests/test_core_api_capability.py` 11 条判据，RED→GREEN，变异自证）：
默认四组全注册（精确计数由源码派生，不写死）；只注册指定组；`[]` 全关；
被门控方法返回 `METHOD_NOT_FOUND`；放行组功能正常；未知组构造期拒绝；
字符串入参拒绝；**业务 API 不受门控**。

**文档**：本轮起建立 [docs/TAURI-BENCHMARK.md](docs/TAURI-BENCHMARK.md) 作为唯一对标活
文档（差距登记表 + 逐轮记录 + 下一轮计划，收口目标 `gap_open = 0`）；
10 份失效文档（6 份点状报告/审计 + 4 份上游转储）`git mv` 进 `docs/archive/` 并加索引；
README 补 `forge` 命令表、能力门控小节与对标入口；API-GUIDE 补 §2.1。

全量：`628 passed, 2 skipped`（0.2.40 基线）→ 加 11 条后 `639 passed, 2 skipped`。

## 0.2.40 — 下载进度节流（不再每个 chunk 刷一次 GUI IPC）（2026-12-11）

**缺陷**：`update/application_update.py::_download` 对**每个 64KB chunk** 都调一次
`self.progress` → `Bridge.emit` → `window.evaluate_js`。已实测：12 个 chunk 就发
12 次。一个 100MB 安装包就是 **~1600 次 GUI IPC 往返**——把渲染进程刷死、CPU 拉高，
而用户只关心百分比。Electron 的 autoUpdater 每秒只发几次。

**修复**：按 `_PROGRESS_INTERVAL_MS = 250ms` 节流；并且**补发终态 100%**——全部
chunk 在一个节流窗口内到达时（小文件、本机镜像、内存 fixture）旧写法只会发出第一份，
`100%` 永远到不了面板。

**测试**（`tests/test_download_progress_throttle.py` 5 条判据，RED→GREEN，变异自证）：
12 个连续 chunk → **≤3 次** emit（核心判据）；终态必然发出且 `percentage == 100`、
`sizeShow` 两端一致；百分比序列单调；单 chunk 文件恰好 1 次（回归）；
节流间隔为正且 ≤1s（文档化常量）。

**过程如实记录**：首版只做了节流、漏了「补发 100%」——是
`test_final_progress_is_always_emitted` 抓出来的（12/30 chunk 全落在同一窗口内时
终态确实丢了），已补上补发分支。另修了两处测试自身的错：把 list 当 callback 传
（`list(dict)` 只取键、什么都不记录）、以及把 64KiB×30 误算成 30MB。

全量：`623 passed, 2 skipped`（0.2.39 基线）→ 加 5 条后 `628 passed, 2 skipped`。

## 0.2.39 — `_windows`/`_linux` 打包前预检资源（三条打包路径口径统一）（2026-12-11）

**缺陷**：`create_spec()` 自 0.2.0 起就有 `缺少打包图标` 预检，`_macos` 有
`缺少 DMG 资源`，但 **`_windows` 径直生成 ISS 交给 ISCC、`_linux` 只查可执行文件
不查图标**。缺 `logo.ico`/`logo.png` 时安装程序要到工具链阶段才以一句难懂的
`Cannot open file` 收场——同一框架的两层对「何时检查」口径不一致（已实测：
ISS 里 `SetupIconFile` 指向一个不存在的文件）。

**修复**：`_windows` 预检「应用可执行文件 + Windows 图标」，`_linux` 补图标预检，
文案与 `_macos` 的 `缺少 ...` 写法一致。

**测试**（`tests/test_packaging_resource_precheck.py` 5 条判据，RED→GREEN，变异自证）：
Windows 缺图标、缺可执行文件各拒且消息点名；资源齐备时 ISS 照常生成（回归）；
Linux 缺图标拒绝；Linux 资源齐备正常产出 DEBIAN 目录（回归）。

**顺带修正**：`tests/test_packaging_security.py` 的 fixture 原本给的是**相对**
`Path("assets")` —— 真实 `Settings.asset_dir` 由 `resolve()` 后的 project_root 拼出
、永远是绝对路径，fixture 不符合实际。已改为真实形状并更新三个调用点。

全量：`618 passed, 2 skipped`（0.2.38 基线）→ 加 5 条后 `623 passed, 2 skipped`。

## 0.2.38 — `identifier` 入参校验 + `name` 允许非 ASCII（0.2.38 两处真实缺陷）（2026-12-11）

**缺陷 1：`identifier` 未校验 ⇒ Info.plist 畸形**

`create_entry(..., identifier=...)` 把 `identifier` 原样插进 Info.plist 的 XML
文本（`<string>{identifier}.{slug}</string>`），**不经任何转义**。0.2.0 只加了参数、
没校验。带 `&` 或 `<` 的 identifier 会生成**格式错误的 plist**（`&y;` 被当成 XML
实体解析），macOS 随后读不出这个 bundle。另 `../evil` 这类穿越值也没被拒。

**修复**：入口校验 `identifier`——非空、无首尾空白、无控制字符、不含
`& < > " ' / \ |`。

**缺陷 2（本轮自查发现的既有问题）：`name` 白名单是 ASCII-only**

0.2.2 的 `[A-Za-z0-9 _\-.]+` 把**合法中文应用名**也拒了——而
`Settings.project.name` 明确允许非 ASCII（0.2.0 只拒 `< > : " / \ | ? *`
与控制字符）。于是「脚手架建得出中文名的项目，却在 `create_entry` 处失败」——
同一框架两层之间自相矛盾。

**修复**：`_validate_entry_name` 改为与 Settings 同口径的**黑名单**——只拒
空 / `.` / `..` / 控制字符 / `< > : " / \ | ? * & '`（路径分隔符、Windows 保留
字符、XML 特殊字符），其余可打印字符（含中日韩等非 ASCII）放行。因为 `&<>"'`
仍在拒绝集里，plist 插值天然安全。

**测试**（`tests/test_macos_bundle_identifier.py` 14 条判据，RED→GREEN，变异自证）：
9 种坏 identifier（含 `&`/`<`/引号/穿越/空白/控制字符）各拒且**不写 bundle**；
合法 identifier 生成**可解析的 plist**（`ET.fromstring`）且含命名空间化 id；
默认 identifier 不变（回归）；**中文显示名的 plist 可解析且含中文 id**（回归）；
0.2.2 的 name 校验仍先生效（回归）。

全量：`604 passed, 2 skipped`（0.2.37 基线）→ 加 14 条后 `618 passed, 2 skipped`。

## 0.2.37 — MCP 读写工具不再改写行尾（0.2.23 同型缺陷的工具路径）（2026-12-11）

**缺陷**：`mcp_tools/filesystem.py` 的 `write_file`/`edit_file` 用默认
`newline=None` 的 `read_text()`/`write_text()`。Windows 上读时 `\r\n`→`\n`、写时
`\n`→`\r\n`，实测**一次单行替换把 3 个 LF 全变成 CRLF**——为改一行而让整个文件
在 diff 里每行都变；混合行尾文件还会被静默规整成 CRLF，抹掉作者的混合约定。
这是 0.2.23 在 `forge new` 修过的同型缺陷，但这里**agent 每次编辑都踩**。

**修复**：读写都加 `newline=""`——字节精确往返，只有被替换的文本变化。

**测试**（`tests/test_mcp_edit_line_endings.py` 6 条判据，RED→GREEN，变异自证）：
LF 文件改一行仍是 LF（核心判据）；CRLF 文件仍是 CRLF（字节级往返）；
混合行尾**逐行保留**（不被规整）；`write_file` 字节精确；UTF-8 负载往返不变；
「found N total」诊断不变（回归）。

全量：`598 passed, 2 skipped`（0.2.36 基线）→ 加 6 条后 `604 passed, 2 skipped`。

## 0.2.36 — `create_launcher` 不再静默覆盖别的应用的启动脚本（slug 冲突）（2026-12-11）

**缺陷**：`launcher_name` 对显示名做 slug，**`"My App"`、`"My-App"`、`"my app"`
三个不同显示名归并到同一个 `~/.local/bin/my-app-open` 路径**（已实测）。于是第二个
应用换个空格/连字符/大小写变体注册时，会**静默覆盖**第一个应用的 chmod +x 启动脚本；
更糟的是随后的 `remove_entry("My-App")` 会把属于 "My App" 的启动器删掉。

**修复**：`create_launcher` 发现目标已存在且**内容不同**时明确报错（点名冲突与
变体归并的成因），**命令相同的重复创建仍然允许**（幂等刷新）。

**测试**（`tests/test_launcher_name_collision.py` 6 条判据，RED→GREEN，变异自证）：
前置判据钉住「三个显示名同路径」这一事实；空格变体、大小写变体各拒且
**第一个应用的脚本内容原封不动**；相同命令的幂等再创建放行；全新创建正常；
`remove_entry` 只删自己的启动器（回归）。

全量：`592 passed, 2 skipped`（0.2.35 基线）→ 加 6 条后 `598 passed, 2 skipped`。

## 0.2.35 — `git_log` 的 `count` 入参加固（0.2.0 原始 TypeError）（2026-12-11）

**缺陷**：`mcp_tools/git.py::git_log` 只用 `max(1, min(count, 100))` 钳位。MCP 场景下
agent 真实会送的几种输入直接**裸抛 TypeError**（已逐例实测）：
- `count="20"`（JSON 字符串）→ `TypeError: '<' not supported between 'int' and 'str'`
- `count=None` → `TypeError: '<' not supported between 'int' and 'NoneType'`
另有 `count=True` 被静默钳成 1（bool 是 int 子类，但布尔不是计数）。

**修复**：入口先类型处理——`bool` **直接拒**（不是钳位）；非 int 则尝试把
`"20"` / `" 20 "` / `20.0` 这类常见形状**转换**，转换不了返回工具面统一的
`Error: count must be an integer`（而不是 traceback）；仍是 int 的照旧钳到 [1, 100]。

**测试**（`tests/test_git_log_count_validation.py` 19 条判据，RED→GREEN，变异自证）：
7 种非数值（None/"abc"/""/空白/dict/list/object）各拒且**不跑 git**；
bool 两个值各拒；9 组可转换形状（`"20"`/`" 20 "`/`20.0`/0/-5/1/100/5000/`"5000"`）
逐位断言最终 `-N`；默认 `count=20` 逐字节不变（回归）。

> 过程如实记录：首版实现把 bool 也送去「转换」，`False → 0 → 钳成 1` 仍会跑命令——
> 是测试的 `test_bool_count_is_not_an_int` 抓住的，已改成「bool 直接拒」。

全量：`573 passed, 2 skipped`（0.2.34 基线）→ 加 19 条后 `592 passed, 2 skipped`。

## 0.2.34 — `register_api` 对「需要构造参数的类」给出可诊断报错（0.2.0 原始 TypeError）（2026-12-11）

**缺陷**：`bridge/__init__.py::register_api` 对类对象直接 `api()` 实例化。若类的
`__init__` 需要参数，抛的是 **`TypeError: NeedsArgs.__init__() missing 1 required
positional argument: 'config'`**——字面没错但毫无用处：真正的修法是传入**已构造
的实例**，而读这个报错的人根本不知道框架在替他实例化。实测确认该消息不含任何
「实例」提示。

**修复**：捕获构造期 `TypeError`，转成 `ValueError`——点名类名、引用原始报错、
给出可操作提示 `请先构造实例再传入：register_api(Api(config))`。非 `TypeError`
的构造失败（如 RuntimeError 连接失败）**照实抛出**，不被这条提示掩盖。桥在失败时
**不留半注册状态**（有判据）。

**测试**（`tests/test_register_api_diagnostics.py` 6 条判据，RED→GREEN，变异自证）：
需要参数的类 → `ValueError` 含类名/`register_api(Api(config))` 提示/原始 errno，
且 bridge 为空、无半注册；传构造好的实例照常工作；无参类仍由桥实例化（回归）；
**模块**路径照常（回归，同时钉住「裸函数不是受支持的输入」这一契约）；
无 `@api_method` 的类仍报「没有使用 @api_method」（回归）；构造期非 TypeError
照实传播（不被掩盖）。

全量：`567 passed, 2 skipped`（0.2.33 基线）→ 加 6 条后 `573 passed, 2 skipped`。

## 0.2.33 — `JsonStorage.delete` 对缺失键不再写盘（无效 IO / 只读盘假失败）（2026-12-11）

**缺陷**：`storage/json_store.py::delete` 读盘 → pop → **无条件 `_write`**。于是
删除一个**不存在**的键也要付一次 `fsync` + `os.replace` 的全量重写代价（大
storage.json 上尤其离谱），并且让「删除缺失键」在**只读磁盘**上也失败——而
`dict.pop` 对缺失键本就不改语义。

**修复**：键不存在时直接返回 `False`，不写盘（与 `dict.pop` 语义对齐）。
删除真实键仍照常持久化；文件 mtime 不变（有专门判据）。

**测试**（`tests/test_storage_delete_noop.py` 5 条判据，RED→GREEN，变异自证）：
删除缺失键 **0 次写盘**、文件 mtime 不变、全新存储文件不被创建；
删除真实键仍写 1 次且生效（回归）；连续删两次 = True/False（幂等）。

全量：`562 passed, 2 skipped`（0.2.32 基线）→ 加 5 条后 `567 passed, 2 skipped`。

## 0.2.32 — `register_sdui_provider` 入参校验 + 拒绝重复注册（0.2.0 静默覆盖缺陷）（2026-12-11）

**缺陷**：`sdui.py` 的 `register_sdui_provider` 是一行
`_SDUI_PROVIDERS[name] = provider`，三个口子：
1. 非字符串/空 `name` 被接受 ⇒ `get_sdui_provider(None)` 能「碰巧」工作、
   `list_sdui_providers()` 可能含垃圾条目；
2. 非可调用/非 async 的 `provider` 被接受 ⇒ 直到**渲染时**才炸，离注册点很远；
3. **同名重复注册静默覆盖**第一个 provider ⇒ 命名冲突下 provider 无声丢失。

**修复**：入口三查——`name` 必须是非空 str；`provider` 必须可调用且
`iscoroutinefunction`（含 `async def __call__` 的可调用对象）；同名拒绝并报
「已注册」（与 `Bridge.register` 的契约一致）。**校验绝不调用 provider**——
只为校验而执行一次业务代码是更糟的副作用（首版实现犯过这个错：用
`isawaitable(provider())` 探类型，已改回 `iscoroutinefunction` + `__call__` 双查）。

**测试**（`tests/test_sdui_provider_registry.py` 15 条判据，RED→GREEN，变异自证）：
5 种坏 name 各拒、合法 name 注册后可取回；4 种非可调用 provider 各拒、
sync 函数拒、**注册不执行 provider 函数体**（副效应判据）、async `__call__`
对象接受；**重复注册拒绝且第一个 provider 存活**（核心判据）；未知名返回 None。

全量：`547 passed, 2 skipped`（0.2.31 基线）→ 加 15 条后 `562 passed, 2 skipped`。

## 0.2.31 — `forge.toml` 未知配置项不再被静默忽略（拼写错误从「静默失效」变「显式报错」）（2026-12-11）

**缺陷**：`Settings.load` 只挑已知键读、其余一律静默忽略。拼错的表名/键名让配置
**看起来生效、实际没生效**：`[stoarge]`（`[storage]` 的拼写错误）被忽略后，存储
**写回默认 `storage.json`** 而不是用户指定的文件名——数据落到错误位置且毫无提示。
Electron 生态的配置加载器对未知键一律报错/警告。

**修复**（`src/fasthtml_desktop/settings.py`）：
- 新增 `_KNOWN_TABLES` 已知键登记表（**由脚本从全部 `.get("<key>", default)` 调用点
  逐一枚举**，与实现严格一致，不是手抄的清单）；
- `Settings.load` 解析后先跑 `_reject_unknown_keys()`（在任何 `_table()` 之前，才能
  报出「表名本身拼错」这种最致命的情况），一次性列出**所有**冒犯项；
- 邻近匹配用 Levenshtein 给「（是否想写 X？）」提示；顶层非表键（`topLevelJunk = 1`）
  也一并不再静默跳过。

**测试**（`tests/test_settings_unknown_keys.py` 10 条判据，RED→GREEN，变异自证）：
拼错表名拒绝并提示、拼错键名**必须出现在错误里**、邻近键给 did-you-mean、
未知表拒绝、顶层标量拒绝、**所有**冒犯项一次性列出、已知配置完整加载（回归）、
**脚手架产出的真实配置可加载且加未知键后必被拒**（证明真的接进了 load 路径）、
登记表无幻影键（登记了就必须真被读取）、登记表覆盖所有实现读取的键。

> 全量 **537 passed** 先跑过一遍再写测试——证明键登记表与实现完全一致：现存所有
> 有效配置/测试夹具都没有用到清单外的键。

全量：`537 passed, 2 skipped`（0.2.30 基线）→ 加 10 条后 `547 passed, 2 skipped`。

## 0.2.30 — `_on_shown` 存储初始化失败不再杀死窗口（GUI 事件回调未捕获异常）（2026-12-11）

**缺陷**：`application.py::_on_shown` 直接 `self.storage.initialize()`，无任何错误处理。
这个回调运行在 **pywebview 的事件分发里**，而 `initialize()` 会碰文件系统
（mkdir + 原子写）——只读 profile、磁盘满、权限拒绝都会把异常抛进 **GUI 事件循环**，
在部分后端上会**静默终止用户正在看的窗口**。

**修复**：捕获异常、记一条可见日志、让窗口继续运行——`storage.get/set` 会各自
报自己的 per-call 错误，应用不至于整个死掉。

**测试**（`tests/test_on_shown_storage_failure.py` 3 条判据，RED→GREEN，变异自证）：
存储 `initialize()` 抛 `OSError` 时 `_on_shown` **不抛**且记 ERROR 日志（核心判据）；
健康路径照常调用 initialize（回归）；pywebview 传的位置参数被 `*_args` 吞掉（回归）。

全量：`534 passed, 2 skipped`（0.2.29 基线）→ 加 3 条后 `537 passed, 2 skipped`。

## 0.2.29 — 取消下载不再被当成「下载失败」（重试循环语义缺陷）（2026-12-11）

**缺陷**：`_download_release` 的重试循环把**取消**当成一次失败。用户中途按取消时
`_download` 返回 `{"status": False, "msg": "取消更新"}`，循环的
`result["msg"] != "连接超时"` 分支于是返回「**下载程序包失败: 取消更新**」——
用户主动取消却收到「下载失败」，而 `cancel()` 自 0.2.1 起的契约就是「取消即停」。
循环顶部的 `if self._cancelled.is_set()` 只在**发起下一次尝试前**检查，管不到
「刚被取消的那一次」。

**修复**：取消结果是终态——`_download_release` 见到 `msg == "取消更新"` 立即跳出
重试循环并原样返回终态结果。只有 `连接超时` 继续重试（0.2.0 行为不变）。

**测试**（`tests/test_download_cancel_semantics.py` 4 条判据，RED→GREEN，变异自证）：
取消 → 恰好 1 次尝试、返回「取消更新」（核心判据）；超时仍重试满 3 次（回归）；
`download()` 入口清空先前 cancel（0.2.1 语义不被破坏，回归）；两次超时后成功仍成功
（重试路径回归）。

> 过程如实记录：该用例初版断言「cancel 后不再尝试」，但 `download()` 入口本就会
> 清空 `_cancelled`（0.2.1 的防泄漏设计）——是我的判据错了，已改为断言 0.2.1 的
> 实际语义，并保留回归判据。

全量：`530 passed, 2 skipped`（0.2.28 基线）→ 加 4 条后 `534 passed, 2 skipped`。

## 0.2.28 — `build_window_kwargs` 校验合并后的最终 `min_size`（0.2.8 的绕过路径）（2026-12-11）

**缺陷**：0.2.8 把 `validate()` 挂进了 `as_window_kwargs()`，但
`application.build_window_kwargs()` **随后覆盖** `kw["min_size"]`（显式几何参数
优先于 chrome 字段）——真正进 `pywebview.create_window` 的 min_size 是调用方给的
**未校验值**，0.2.8 的防线被绕过了。`(0, 0)` / `(-5, 100)` / `(1.5, 100)` 这类值
会直达原生窗口。

**修复**：合并后再校验一次最终 `min_size`——必须是两个**正整数**（`bool` 虽是
int 子类但作为尺寸是编程错误，显式拒）；形状不是 2 元组也拒。显式 `None` 仍表示
「让 OS 决定」。

**测试**（`tests/test_build_window_kwargs_validation.py` 13 条判据，RED→GREEN，
变异自证）：默认 `(200,100)` 透传；8 种坏 min_size（零/负/浮点/bool/字符串/形状错）
各拒；合法显式值覆盖默认值（回归）；无覆盖时用 chrome 自己的值（回归）；
0.2.8 的 chrome 校验本身仍生效（无回归）。

全量：`517 passed, 2 skipped`（0.2.27 基线）→ 加 13 条后 `530 passed, 2 skipped`。

## 0.2.27 — 更新检查对瞬时网络失败重试一次（对标 Electron autoUpdater）（2026-12-11）

**缺口**：`ApplicationUpdater.check()` 只发**一次**请求。一次瞬时网络失败就让整个
更新检查失败、用户必须手动重试——而 Electron 的 autoUpdater 会对瞬时失败重试
（`_download` 本来就有 3 次重试，检查路径反而是零）。

**修复**（`update/application_update.py`）：`_get_release` 现在区分失败性质——
transport 层异常标记 `retryable=True`，scheme 白名单拒绝与响应畸形标记
`retryable=False`。`check()` 仅对 `retryable` 失败重试一次（间隔
`_CHECK_RETRY_DELAY_S = 1.0s`）；确定性失败不重试（再试也一样，不该拖延报错）。

**测试**（`tests/test_update_check_retry.py` 5 条判据，RED→GREEN，变异自证）：
瞬时失败一次后成功 → 成功且**恰好 1 次重试**；两次都失败 → 干净失败且**恰好 2 次尝试**
（无无限重试）；scheme 不支持 → **0 次请求**（确定性不重试）；响应畸形 → 1 次不重试；
健康检查 → 恰好 1 次请求（无 gratuitous 翻倍）。

全量：`512 passed, 2 skipped`（0.2.26 基线）→ 加 5 条后 `517 passed, 2 skipped`。

## 0.2.26 — `start_background` 直接报告服务线程自身失败（端口占用不再误报）（2026-12-11）

**缺陷**：`server.py::start_background` 轮询 health URL `deadline_ticks` 次后抛
「本地服务未能在 ... 就绪」。**端口已被占用**时 uvicorn 在 daemon 线程里当场
死亡（`OSError` EADDRINUSE），traceback 丢失，用户干等满 15 秒后收到一句
「服务未就绪」——**完全没提示端口被占**。Electron 的同型错误直接报
"address already in use"。

**修复**：捕获服务线程的异常；就绪循环每轮先检查「线程已死且有异常」，命中立即
带 `（{port} 端口可能已被占用）` 提示抛出原异常。慢但存活的服务仍走原
「未能就绪」文案（回归）。

**测试**（`tests/test_server_startup_failure.py` 4 条判据，RED→GREEN，变异自证）：
端口占用 → 立即抛含真实 errno 的错误；**快速失败**（80 tick ≈ 20 s 的预算下
< 5 s 返回，证明不再盲目轮询）；健康启动仍返回线程（回归）；
慢而存活的服务仍得「未能就绪」（回归）。

全量：`508 passed, 2 skipped`（0.2.25 基线）→ 加 4 条后 `512 passed, 2 skipped`。

## 0.2.25 — `forge` 预期失败收敛为一行消息（0.2.0 CLI 诊断缺陷）（2026-12-11）

**缺陷**：CLI 最外层 `main()` 直接 `int(args.handler(args))`。于是两类**用户可理解**
的失败抛原始 traceback（真机实测 `forge dev` 在非项目目录 = **14 行堆栈**）：
- `SettingsError`（找不到 forge.toml / 配置损坏）
- `InstanceAlreadyRunning`（单实例应用二次启动）

而 `forge new` 早就用 `[失败] {exc}` + 退出码 1 的写法（见 `_new`）——同样的口径
没有铺到其他命令。对只想知道「该进哪个目录 / 应用已在运行」的用户，14 行堆栈毫无帮助。

**修复**（`cli.py::main()`）：在最外层只捕获这两类预期错误，输出 `[失败] {exc}` 并
返回 1。**未预期异常继续照实抛出**——那里的 traceback 本身就是诊断信号，不能吞。

**测试**（`tests/test_cli_error_handling.py` 5 条判据，RED→GREEN，变异自证）：
- `forge dev` 在无 forge.toml 的目录 → **恰好一行** `[失败] ... forge.toml`、退出 1、无 traceback
- `InstanceAlreadyRunning` → 一行 `[失败] 应用已经在运行`、退出 1
- `SettingsError`（配置损坏）→ 一行 `[失败] 配置文件损坏`
- 未预期异常（`KeyboardInterrupt`）**仍然抛出**（证明最外层捕获是窄的）
- `forge new` 的失败路径照旧干净（回归）

真机冒烟：`python -m fasthtml_desktop.cli dev` 输出由 14 行堆栈变为
`[失败] 找不到 forge.toml，请在项目目录运行`。

全量：`503 passed, 2 skipped`（0.2.24 基线）→ 加 5 条后 `508 passed, 2 skipped`。

## 0.2.24 — `.desktop` 条目的四个字段统一单行校验（0.2.21 的姊妹口子）（2026-12-11）

**缺陷**：`.desktop` 是逐行 `key=value` 格式。0.2.21 给 Debian control 文件加过同样的
单行校验，但 `_create_linux` 的四个插值里 **`comment`、`categories`、`command`
三个都没校验**：
- `Comment=<comment>` 含 `\n` ⇒ 注入一个**伪造的 key 行**（如 `"\nExec=/bin/evil"`
  变成独立的一行）；
- `Categories=<cats>` 含 `\n` ⇒ 破坏分类解析；
- `Exec=<command>` 含 `\n` ⇒ 往条目里注入额外 key。

**修复**：`_create_linux` 写文件前对 `name`/`command`/`comment`/`categories`
四个字段统一做换行/NUL 单行校验（`name` 虽已在 `create_entry` 入口由
`_validate_entry_name` 校验，这里再查一次换行以兜住直接调内部函数的路径）。

**测试**（`tests/test_desktop_entry_fields.py` 5 条判据，RED→GREEN，变异自证）：
comment/categories/command 含 `\n` 各拒；comment 含 `\0` 拒；合法条目照常写出且
**恰好包含既定的 7 个 key**（无注入 extras）、`%` 按 Desktop Entry 规范转义为 `%%`。

全量：`498 passed, 2 skipped`（0.2.23 基线）→ 加 5 条后 `503 passed, 2 skipped`。

## 0.2.23 — `forge new` 模板渲染不再改写行尾（0.2.0 跨平台可复现性缺陷）（2026-12-11）

**缺陷**：`commands/new.py` 的模板渲染用 `read_text(encoding="utf-8")` /
`write_text(text, encoding="utf-8")`，默认 `newline=None` 在写回时做换行翻译。
在 Windows 上这会把**每个被渲染文件的 LF 全变成 CRLF**（已探针逐字节确认）：
同一份模板在 Windows 与 Linux/macOS 脚手出的项目行尾不同——脚手架不可复现，
且没有 `.gitattributes` 的团队会看到整片无意义 diff。

**修复**：读写都加 `newline=""`——**不做换行翻译**，字节精确往返，改变的只有
`{{APP_NAME}}`/`{{APP_SLUG}}` 占位符本身。LF 模板保持 LF、CRLF 模板保持 CRLF，
非 UTF-8 文件照旧整体跳过。

**测试**（`tests/test_scaffold_line_endings.py` 5 条判据，RED→GREEN，变异自证）：
LF 文件保持 LF（核心判据）；CRLF 文件保持 CRLF；占位符仍被替换（回归）；
二进制文件不被破坏（回归）；两次脚手架产出字节一致（确定性）。

全量：`493 passed, 2 skipped`（0.2.22 基线）→ 加 5 条后 `498 passed, 2 skipped`。

## 0.2.22 — `desktop/entries.py` 全部入口 API 统一校验收紧（0.2.2 的姊妹口子）（2026-12-11）

**缺陷**：0.2.2 加固了 `create_entry` 的 `name`，但**姊妹 API 一个都没加固**
（本轮审计 launcher 时发现）：

- `launcher_path` / `create_launcher` 用 `name` 拼
  `~/.local/bin/<name>-open`，`"../../evil"` 逃逸 bin 目录后
  `create_launcher` 会在**任意路径写一个 chmod +x 可执行文件**；
- `remove_entry` / `remove_launcher` 用 `name` 拼删除路径，
  `"../../victim"` 变成**任意文件 unlink**；
- `entry_exists` 用 `name` 拼探测路径，穿越值可探测条目目录之外的文件。

**修复**：把 0.2.2 的校验提取为模块级 `_validate_entry_name()`，所有接收 `name`
的入口都走它——`create_entry`、`remove_entry`、`entry_exists`、`launcher_name`、
`launcher_path`、`create_launcher`、`remove_launcher`。合法显示名（"My App"）不变。

**测试**（`tests/test_entry_name_guard.py` 16 条判据，RED→GREEN，变异自证）：
- `create_launcher` 对 7 种坏名（穿越/`..`/空/`\0`/`\n`）各拒且不写任何文件
- `remove_entry`/`remove_launcher` 对穿越名各拒，且**沙箱内的受害文件原封不动**
  （这是「任意文件删除」的直接判据）
- `entry_exists`/`launcher_path`/`launcher_name` 对穿越名各拒
- 合法名在全部入口 API 上照常工作（含「remove_entry 同时删除 .desktop 与 launcher」）

全量：`477 passed, 2 skipped`（0.2.21 基线）→ 加 16 条后 `493 passed, 2 skipped`。

## 0.2.21 — `JsonStorage._write` 原子写失败时自清理临时文件（0.2.0 残file 缺陷）（2026-12-11）

**缺陷**：`storage/json_store.py` 的原子写路径是
`temporary.open → json.dump → flush → fsync → os.replace`。旧实现在这个链上
任何一步抛错（flush/fsync 遇磁盘满、dump 序列化失败、进程被 kill）都会留下一个
孤立的 `<name>.storage.json.part` 残file。下一次写会用 `"w"` 截断复用它，
所以同时最多只有一份；但**写入持续失败时它会一直留着**，应用数据目录累积残file。

**修复**：`_write` 包一层 try/except BaseException——失败即 `unlink` 临时文件
再原样抛异常，成功才 `os.replace`。提交态的 `storage.json` 永不被半写损坏，
失败不留残file。

**测试**（`tests/test_storage_write_cleanup.py` 5 条判据，RED→GREEN，变异自证）：
`os.replace` 失败、`json.dump` 半写失败、`os.fsync` 磁盘满三种失败各自断言
**无 `.part` 残file** 且原 `storage.json` 完好；正常写无残file（回归）；
一次失败后存储仍可用、后续写干净（flaky replace 场景）。

> 注：`set()` 的 `_validate_value` 早已在上游拒绝不可序列化值，所以 dump 失败
> 用例直接测 `_write` 自身契约（这正是被测量的单元）。

全量：`472 passed, 2 skipped`（0.2.20 基线）→ 加 5 条后 `477 passed, 2 skipped`。

## 0.2.20 — `install_focus_poll` 的 `on_change` 只在真正变化时触发（2026-12-11）

**缺陷**：`desktop/runtime_bridge.py`（vendored from wesktop）的 handler 判据是
`new_id is not None and new_id != state["build_id"]`。在默认
`initial_build_id=None`（**框架自身 `application.py` 正是这样调用**）时，第一次
成功的 focus 获取只是**记录** build id——`check_and_reload` 因为「没有先前 id 可比」
正确地**不 reload**——但 handler 却为这次首次捕获触发了 `on_change`。调用方收到
「build 变了」而什么都没变；在 `on_change` 上做 reload/通知的调用方会对一个
非事件行事。

**修复**：记录的 id 照常前进（保证下次 focus 的比较基准正确），但 `on_change`
仅在「先前 id 存在且不同」时触发——与 `check_and_reload` 自己的
`last_build_id is not None` 守卫口径一致。

**测试**（`tests/test_focus_poll_on_change.py` 6 条判据，RED→GREEN，变异自证）：
首次捕获**不**触发 on_change 也不 reload（核心判据）；真实变化触发且 reload；
同 id 不触发；取数失败静默且不丢已记录 id；失败之后的真实变化仍触发；
显式 `initial_build_id` 时首次 focus 拿同 id 不触发、拿新 id 触发。

全量：`466 passed, 2 skipped`（0.2.19 基线）→ 加 6 条后 `472 passed, 2 skipped`。

## 0.2.19 — 对话框 `file_types` 字符串归一化（0.2.0 字符爆炸缺陷）（2026-12-11）

**缺陷**：`services/system.py` 的 `open_file_dialog` 与 `save_file_dialog` 都用
`file_types=tuple(file_types or ["All files (*.*)"])`。传**字符串**（最自然的调用
`open_file_dialog(file_types="Images (*.png;*.jpg)")`）时，`tuple()` 把它炸成
**逐字符元组**（那个串 = 21 个单字符项），pywebview 再把它当过滤器列表送给原生
对话框——过滤器列表不可用、对话框行为异常。一个 API 的自然用法直接把参数炸掉，
属于「形状陷阱」。

**修复**：新增模块级 `_normalize_file_types()`，两个对话框方法都走它：
- `str` → 包成 1 元组
- `list`/`tuple` → 原样转元组（顺手丢掉空串/None 项）
- `None`/空 → 默认 `("All files (*.*)",)`
- 其它类型（int/dict/set）→ 抛可诊断的 `BridgeError`，而不是把垃圾元组送给原生对话框

**测试**（`tests/test_dialog_file_types.py` 10 条判据，RED→GREEN，变异自证）：
单元契约 5 条（str 包成 1 元组、list/tuple 原样、None/空默认、空项剔除、坏类型抛错）；
端到端 5 条（字符串过滤器以**单个条目**到达原生对话框——核心回归判据、save 同样、
list 原样到达、默认过滤器不变、坏类型不弹对话框）。

全量：`456 passed, 2 skipped`（0.2.18 基线）→ 加 10 条后 `466 passed, 2 skipped`。

## 0.2.18 — `git_commit` 先校验提交信息再动索引（0.2.0 副效应缺陷）（2026-12-11）

**缺陷**：`mcp_tools/git.py::git_commit` 的顺序是「先 `git add -A`，再
`git commit -m <message>`」。空消息或非字符串消息会让**整个工作区被 stage**，
然后 commit 失败——**非法输入留下了脏索引**这个副效应。非字符串 message 还会
作为 argv 元素进 subprocess，抛 `TypeError` 而不是可诊断的错误串。

**修复**：入口先校验 `message` 必须是非空 str，不合法则直接返回
`Error: commit message must be a non-empty string`，**一条 git 命令都不跑**。
合法消息的「先 stage 后 commit」顺序保留（`git add -A` → `git commit -m`）。
「nothing to commit」分支的友好文案保留。

**测试**（`tests/test_git_commit_validation.py` 5 条判据，RED→GREEN，变异自证）：
空消息 / 空串 / 非字符串（None、42、dict、list）各拒且 **git 命令记录为空**
（即索引未被触碰）；合法消息按「add -A → commit -m」原序执行（回归）；
「nothing to commit」仍映射为友好文案（回归）。

全量：`451 passed, 2 skipped`（0.2.17 基线）→ 加 5 条后 `456 passed, 2 skipped`。

## 0.2.17 — `open_path` 正确解码 `file://` URI（0.2.0 加固引入的回归修复）（2026-12-11）

**这是 0.2.0 自己的加固引入的回归**（本轮自查发现并修复）：

0.2.0 的 shell 元字符白名单把 `file://` scheme 用「裸剥前缀」处理——
`local = path[len("file://"):]`。对**规范**的 Windows 文件 URI
`file:///C:/Temp/x`，剥完得到 `/C:/Temp/x`，`Path()` 在 Windows 上归一化为
`\C:\Temp\x`——一个既非绝对也非相对的**坏路径**，`os.startfile` 一定抛
「系统找不到指定的路径」。三斜线形式恰恰是 Windows 绝对路径的**正确** URI
写法，所以这不是边缘情况而是主路径不可用。

**连带缺陷**：Windows 元字符白名单当时扫的是**原始入参** `path`。一个正确百分号
编码的 URI（`file:///C:/Program%20Files/x`）含 `%` 而 `%` 不在白名单里 ⇒ 合法
路径被误拒。

**修复**（`src/fasthtml_desktop/services/system.py` `open_path`）：
- `file://` URI 改用 `urlsplit().path` → `unquote` → `url2pathname` 还原本机路径
  （Windows 去掉前导 `/` 保留盘符，POSIX 原样）。已探针逐例核实：
  `file:///C:/Temp/x → C:\Temp\x`、`file:///C:/Program%20Files/a b.exe →
  C:\Program Files\a b.exe`。
- 白名单改扫**最终本机路径** `candidate`（真正交给 `os.startfile` 的东西），
  URI 编码的 `%` 不再误伤。
- 0.2.0 的三道防线原样保留：穿越归一化拒绝、Windows 元字符白名单、
  非 http/https/file scheme 拒绝。

**测试**（`tests/test_open_path_file_uri.py` 8 条判据，RED→GREEN，变异自证）：
- `file:///C:/Temp/x` → `C:\Temp\x`（核心回归判据，0.2.17 前必红）
- `%20`/`%20b` 编码空格正确解码且不被白名单误拒
- 纯 `C:\Temp\x` 路径逐字节不变（回归）
- 纯路径含 shell 元字符仍拒（回归）
- 绝对 URI 的 `..` 折叠在盘内（不逃逸、无 `..` 残留）
- `javascript:` 仍拒（回归）
- POSIX 上 `file:///tmp/a` → `/tmp/a`（回归；改用 `Path.as_uri()` 构造规范 URI）

同时修正 0.2.0 测试 `test_open_path_file_url_still_allows`：原用例手拼
`f"file://{windows_path}"` 是**畸形 URI**（反斜杠），只在旧裸剥下碰巧通过；已改用
`Path.as_uri()` 的规范形式。

全量：`443 passed, 2 skipped`（0.2.16 基线）→ 加 8 条后 `451 passed, 2 skipped`。

## 0.2.16 — 更新检查诊断区分本地/服务端坏版本 + 畸形响应不再误报网络失败（2026-12-11）

**缺陷 1：坏版本始终被误报成「服务端格式不正确」**（`check()`）

`ApplicationUpdater.check()` 捕获 `InvalidVersion` 一律返回
「服务端版本号格式不正确」——即使坏版本是**本地** `forge.toml` 的
`project.version`。`select_asset()`/`sha256_from_digest()` 在同文件里都有严格
校验，唯独版本比较路径把本地坏配置的错误指向了服务器，用户会去查服务器而
问题自始至终在自己项目里。

**修复**：`check()` 对本地/服务端各自独立 `Version(...)` 解析，失败时点名是哪一侧：
- 本地坏 → 「本地版本号格式不正确: 'xxx'（forge.toml 的 project.version）」
- 服务端坏 → 「服务端版本号格式不正确: 'xxx'」

**缺陷 2：`_get_release()` 对畸形响应误报「连接更新服务器失败」**

`payload.get("tag_name") or payload["name"]` 在 tag_name 与 name 同时缺失时
抛 `KeyError`，被外层 except 捕成「连接更新服务器失败: 'name'」——把响应
畸形误报成网络故障，用户去查网络而真实原因是 draft/prerelease 缺名字。

**修复**：`.get()` 链兜底，缺版本字段返回明确「响应缺少版本字段
（tag_name/name）」；无版本字段时 check() 不再把它当连接失败。

**测试**（`tests/test_update_check_diagnostics.py` 6 条判据，RED→GREEN，变异自证）：
- 本地坏版本 → 报「本地」，服务端坏 → 报「服务端」，干净检查 → 报有新版/已是最新
- 畸形响应 → 报「版本字段」而非「连接更新服务器失败」

全量：`437 passed, 2 skipped`（0.2.15 基线）→ 加 6 条后 `443 passed, 2 skipped`。

## 0.2.15 — 下载大小不可解析时不再中断更新（`_as_size`）（2026-12-11）

**缺陷**：`update/application_update.py` 两处 `int()` 会在真实服务器上抛错：

1. `_download` 里 `total_size = size or int(response.headers.get("Content-Length", 0))`——
   `Content-Length` **存在但为空/非数字**（代理改写、分块传输的变体）时 `int("")` 抛
   `ValueError`；
2. `_download_release` 里 `int(asset.get("size", 0))`——release JSON 经中转后
   `size` 为 `null`/非数字时抛 `TypeError`。

两处都被外层通用 `except Exception as exc` 捕成一句 `invalid literal for int()...`，
**一个字节都没拿到就中断了整个更新**。中继/流式镜像恰恰是这种情形——而 SHA-256
校验本来还在把关完整性，不该被一个只影响进度显示的元数据搞崩。

**修复**：新增模块级 `_as_size(value)`：把任何 size 形态收敛为非负 int，
`None`/空串/非数字一律记 0（「大小未知」）。`_download` 与 `_download_release`
都改走它。大小未知时降级为 `percentage: 0` 与 `N B / 0 B`，下载照常完成。

**测试**（`tests/test_download_size_coercion.py` 20 条判据，RED→GREEN，变异自证）：
- `_as_size` 13 种输入（int/数字串/None/空/空白/非数字/负数/容器/对象）逐一定性
- `Content-Length` 为 `""`/`"   "`/`"not-a-number"`/缺失时下载仍成功落盘
- 大小未知时进度回调仍触发
- asset `size: null` 时 release 流程不 TypeError（size 收敛为 0）

全量：`417 passed, 2 skipped`（0.2.14 基线）→ 加 20 条后 `437 passed, 2 skipped`。

## 0.2.14 — `Bridge.emit()` 改为「投递失败即丢弃」的触发后不管契约（2026-12-11）

**缺陷**：`bridge/__init__.py` 的 `emit()` 裸调 `json.dumps(data, allow_nan=False)`。
`Bridge.call` 对同一个 `json.dumps` 捕获 `(TypeError, ValueError)` 并回
`INVALID_RESULT`，而 **`emit` 没有任何回复通道**——异常直接抛进调用线程：

- 下载过程中的进度回调（`ApplicationUpdater` 的 `applicationUpdate.progress`）
  会以一句不透明报错中断整个下载；
- 业务处理器在 RPC 中途 emit 时，异常冒泡成 `INTERNAL_ERROR`。

另外 `emit()` 对 `window.evaluate_js` 的调用同样赤裸：pywebview 异步销毁窗口时
它抛异常，会为「无处落脚的事件」崩掉发送方。

**修复**：`emit()` 按其 `None` 返回值的语义落实为「fire-and-forget」——
序列化失败（`TypeError`/`ValueError`）与投递失败（窗口注销）一律
**记 WARNING 日志后丢弃**，绝不抛给调用方。合法负载的投递路径不变。

**测试**（`tests/test_bridge_emit_safety.py` 6 条判据，RED→GREEN，变异自证）：
不可序列化负载（set / object / NaN / Inf）、含 NaN 的 mapping、
`evaluate_js` 抛窗口销毁错、无窗口四种场景均不抛；
合法负载仍正常投递；失败时记 WARNING 日志。

全量：`411 passed, 2 skipped`（0.2.13 基线）→ 加 6 条后 `417 passed, 2 skipped`。

## 0.2.13 — `search_files` 只剥离行首工作树前缀（内容误删修复）（2026-12-11）

**缺陷**：`mcp_tools/filesystem.py` 的 `search_files` 用
`result.stdout.replace(wt_prefix, "")` 把 ripgrep 输出里的工作树绝对路径
批量替换成相对路径。`str.replace` 是**全局**替换——任何一行**内容**中恰好
出现的绝对路径（例如日志行打印了同级文件的绝对路径、堆栈里的完整路径）
也被一并删除，**静默损坏 agent 拿到的搜索结果**。搜索工
具的返回值是 agent 决策依据，内容被改动比不返回更糟。

**修复**：改为逐行处理，只在该行**以** `wt_prefix` 开头时才剥离（ripgrep
的 `<file>:<line>:<match>` 位置列正是这个前缀）；内容中的同名路径一律保留。
200 行截断逻辑随 rewrite 一并保持。

**测试**（`tests/test_search_files_prefix_strip.py` 4 条判据，RED→GREEN，变异自证）：
- 行首前缀被剥离、内容里内嵌的同级文件绝对路径保留
- 中段含工作树路径的匹配行逐字保留（0.2.13 核心判据，旧 `replace` 实现下必红）
- 普通匹配行仍变相对路径（回归）
- 250 行输出仍正确截断到 200 行 +「50 more lines」（回归）

全量：`407 passed, 2 skipped`（0.2.12 基线）→ 加 4 条后 `411 passed, 2 skipped`。

## 0.2.12 — `deployment` 分支名编码为单一路径段（1 处路由静默 404）（2026-12-11）

**缺陷**：`mcp_tools/deployment.py` 的三个工具（`stage_branch` /
`create_prod_pr` / `check_pipeline`）用 `quote(qualified_branch)` 拼 URL 路径。
`urllib.parse.quote` 默认 `safe='/'`，**`/` 不编码**。一个「限定分支名」
（如 `feature/x`、`user/branch`）因此拼出
`/api/branches/feature/x/pipeline/stage`——**多出一段路径**，服务端单段分支
路由匹配不上（静默 404），调用方看不到错误。同样的默认让 `../` 序列原样穿过。

**修复**：新增模块级 `_encode_branch()` 统一走 `quote(str, safe='')`，把 `/`
编码为 `%2F`，让分支名始终是**单个路径段**。三个工具共用这一个函数（DRY，
杜绝某一处漏改）。简单分支名（无 `/`）编码前后逐字节一致（回归）。

**测试**（`tests/test_deployment_path_encoding.py` 5 条判据，RED→GREEN，变异自证）：
- `feature/x` → `/api/branches/feature%2Fx/pipeline/stage`（单段）
- `user/branch` → `...user%2Fbranch...`
- `a/b` → `...a%2Fb...`
- `../evil` 不产生路径穿越段（分支段内无 `/`）
- 简单分支 `main` 编码前后一致（回归）

全量：`402 passed, 2 skipped`（0.2.11 基线）→ 加 5 条后 `407 passed, 2 skipped`。

## 0.2.11 — `run_tests` 入参加固（1 处静默契约违背 + 潜在 `TypeError`）（2026-12-11）

`run_tests`（`mcp_tools/testing.py`）的旧实现 `if suite: payload["suite"] = suite`
让三种输入行为不一致：`None`/空串静默跳过（意图内但无法区分），而**非 str 的
suite/pattern 被原样塞进 JSON payload**——服务端收到 `{"suite": 42}` 而非
`{"suite": "42"}`（静默的契约违背），且 `_http.request` 里的 `json.dumps` 对
set/None 等不可序列化值会抛不透明的 `TypeError`，而非可诊断报错。

**修复**（`src/fasthtml_desktop/mcp_tools/testing.py` `run_tests`）：发请求前本地校验——
`suite`/`pattern` 必须是 `str`（允许空串=「不过滤」，与旧 `if suite` 真值语义一致但
更明确）；其它类型返回可诊断的 `Error: suite must be a string` /
`Error: pattern must be a string`，**绝不发坏请求**。

**测试**（`tests/test_run_tests_validation.py` 3 条判据，RED→GREEN，变异自证）：
- 非 str suite（`42`/`{"s":1}`/`["a"]`/`None`）各拒且不发请求
- 非 str pattern（同上）各拒且不发请求
- 合法字符串 filter 原样发送；空 filter 产生空 payload（不附 `""` 键，回归）

全量：`399 passed, 2 skipped`（0.2.10 基线）→ 加 3 条后 `402 passed, 2 skipped`。

## 0.2.10 — `SystemService` 文件对话框目录穿越守卫 + 潜在 `NameError`（2026-12-11）

**缺陷 1：三个文件对话框方法的 `directory` 参数无穿越校验**
（`services/system.py` `open_file_dialog` / `save_file_dialog` / `select_directory`）

0.2.0 加固了 `open_path` 的 `".."` 穿越，但三个对话框方法把 `directory` 参数
**原样**传给 `webview.create_file_dialog`。在 Windows 上含 `".."` 的 directory
可能让原生对话框跳到工作区外的任意位置；在部分后端不存在的目录被静默替换成
cwd，掩盖 bug。0.2.10 加一道与 `open_path` 同型的守卫：`directory` 含 `".."`
段即 `BridgeError(INVALID_PARAMS)`，不发起对话框。

**缺陷 2：`save_file_dialog` / `select_directory` 潜在 `NameError`**（同文件）

旧代码只在 `open_file_dialog` 顶部 `import webview`，而 `save_file_dialog`
与 `select_directory` 的方法体里直接引用 `webview.SAVE_DIALOG` /
`webview.FOLDER_DIALOG`，但没有自己的 `import webview`。只要这两个方法被
调用且 `directory` 没触发穿越守卫（合法目录），就会抛 `NameError: name
'webview' is not defined`。0.2.10 在两个方法顶部各加一行 `import webview`
修复（与 `open_file_dialog` 同口径，惰性导入，不增启动成本）。

**测试**（`tests/test_system_dialog_traversal.py` 5 条判据，RED→GREEN，变异自证）：
- 三个方法 `directory="../outside"` / `"../../evil"` / `"../sneaky"` 各拒且
  **不发起**对话框（`window.calls` 为空）
- 合法目录（`/tmp`）正常发起对话框（回归）
- 空 `directory`（让 OS 决定）正常放行（回归；旧代码在此场景下 `select_directory`
  会 `NameError`，0.2.10 修复后才绿）

全量：`394 passed, 2 skipped`（0.2.9 基线）→ 加 5 条后 `399 passed, 2 skipped`。

## 0.2.9 — `JsonStorage` 键名安全 + `post_review_comment` 入参加固（2026-12-11）

两处真实缺陷：

**1. `JsonStorage._validate_key` 只查「是字符串」**（`storage/json_store.py`）

旧实现允许空串 / 纯空白 / `.` / `..` / 含 `\n\r\0` 的键名。这些键写进 JSON 后
与 JSON-Path 键解析语义撞车（`$..` 通配、`$.` 根），或在「按路径取键」的
调用方那里是静默 bug。0.2.9 拒绝：空串、纯空白、`{.}`/`{..}`、含 `\n\r\0` 的键。
**只拒「恰好等于」`.`/`..`**，正常点号键名（`a.b.c`、`..x` 前缀等）照常——
与 0.2.0 `open_path` 的目录穿越口径不同（那边是归一化后查 `..` 段，这边是键
名本身）。

**2. `post_review_comment` 入参无本地校验**（`mcp_tools/review.py`）

旧实现把 `file`/`line`/`body` 原样塞进 JSON payload：非 str 的 file/body、
非 int 的 line、`line < 1` 都会进请求再被服务端拒（或静默接受负行号产生乱序）。
0.2.9 在发请求前本地校验：
- `file` 必须是非空 str（`strip()` 后非空）
- `line` 必须是 int（`bool` 虽是 int 子类但行号不是布尔，显式拒）且 `>= 1`
- `body` 必须是 str（允许空串——空评论是合法的「仅标记」场景）
命中即返回可诊断的 `Error: ...`，绝不发坏请求。

**测试**（`tests/test_storage_review_validation.py` 10 条判据，RED→GREEN，变异自证）：
存储键空/纯空白/`.`/`..`/含 `\n\r\0` 各拒；合法点号键（`a.b.c`/`x..y`/`..x`）回归放行；
review 空/纯空白 file、非 int line、line<1、非 str body 各拒且不发请求；
合法输入（含空 body）原样发送。

全量：`384 passed, 2 skipped`（0.2.8 基线）→ 加 10 条后 `394 passed, 2 skipped`。

## 0.2.8 — `WindowChrome` 校验扩展到背景色/坐标 + `as_window_kwargs` 强制校验（2026-12-11）

0.2.7 及之前 `WindowChrome.validate()` 只校验 `min_size`，且 `as_window_kwargs()`
从不调用 `validate()`——也就是说**唯一那道 min_size 防线在不显式调 validate() 的
调用路径上是死的**。同时 `background_color` / `x` / `y` 三项完全无校验，坏值
（如 `"red"` 或负坐标）会原样进 `webview.create_window`，原生后端要么崩、要么
静默错渲染。

**修复**（`src/fasthtml_desktop/desktop/window_chrome.py`）：
- `validate()` 扩展：`background_color` 必须是 `#RRGGBB` 十六进制串（与
  0.2.0 `Settings` 的 `window.backgroundColor` 同口径）；`x`/`y` 必须是 `>= 0`
  的 int 或 `None`（`bool` 虽是 int 子类，但作为坐标是编程错误，显式拒）。
- `as_window_kwargs()` 先跑 `validate()` 再生成参数字典：坏 chrome 在到原生
  窗口前就被拒，而不是后端半建好窗口后才炸。默认 `WindowChrome()`
  （`#FFFFFF` + `(200,100)`）仍合法，`application.build_window_kwargs` 路径无回归。

**测试**（`tests/test_window_chrome_validation.py` 16 条判据，RED→GREEN，变异自证）：
默认 chrome 合法（回归）；6 种坏背景色（`red`/`#FFF`/`GGGGGG`/`#12345`/空/空白）各拒；
4 种合法 hex 放行；负 `x` 拒、非 int `y` 拒、`bool` 作 `x` 拒、`None` 坐标放行；
`as_window_kwargs()` 对坏 chrome 抛错（0.2.8 新防线）+ 好 chrome 返回完整 kwargs。

全量：`368 passed, 2 skipped`（0.2.7 基线）→ 加 16 条后 `384 passed, 2 skipped`。

## 0.2.7 — `installer_path` 文件名安全（1 处路径断裂/穿越）（2026-12-11）

0.2.6 之前 `installer_path` 把 `settings.project.name` / `.version` 直接 f-string
进安装包文件名。含 `/` 的 name 会让目标路径指向一个**不存在的嵌套目录**
（`root/build/a/b-V1_x` 里 `a/` 从未创建），后续 `_windows`/`_linux` 的
`os.replace` 写文件前因父目录缺失而崩，或在 Windows 上静默写到非预期嵌套路径。
`: " < > | ? *` 在 Windows 是保留文件名字符，同样会让 `os.replace` 抛
`OSError: [WinError]`。

**修复**（`src/fasthtml_desktop/pkg/installer.py` `installer_path`）：
返回前校验 `name`/`version` 不含 `/ \ : * ? " < > |` 及 NUL，命中即
`PackagingError`。与 0.2.2 的 `create_entry` 白名单同口径（覆盖 Windows
全保留字符集），但作用于安装包文件派生层。

**测试**（`tests/test_installer_path_safety.py` 5 条判据，RED→GREEN，变异自证）：
- name 含 `/` 拒；name 含 `: " < > | ? * \0` 各拒一条
- version 含 `/` 拒
- 合法 name/version（含 `.`/`_`/`-`/空格）在三平台照常派生（回归）

全量：`363 passed, 2 skipped`（0.2.6 基线）→ 加 5 条后 `368 passed, 2 skipped`。

## 0.2.6 — `ask_user` options 入参加固（1 处静默契约违背）（2026-12-11）

0.2.5 之前 `ask_user` 的 `if options: payload["options"] = options` 让三种输入
行为不一致：`None`/空列表静默跳过（意图内但无法区分），而**非列表值
（str/int/dict）被原样塞进 JSON payload**——服务端收到 `{"options":"A"}` 而非
`["A"]`，是一种静默的契约违背，dashboard 侧只能兜底。

**修复**（`src/fasthtml_desktop/mcp_tools/ask_user.py` `ask_user`）：
- `None` / 空列表 → 不附 `options` 键；
- 非空 list/tuple 且元素全为 str → 归一化为 list 后原样发送（JSON 无 tuple）；
- 其它类型（含混入非 str 元素的列表）→ 返回可诊断的
  `Error: options must be a list of strings (or None)`，绝不发坏 payload。

**测试**（`tests/test_ask_user_options.py` 4 条判据，RED→GREEN，变异自证）：
- 非列表 options（`"A"`/`42`/`{"A":1}`/`["ok",7]`）各拒一条，POST payload 永不带坏 options
- 合法字符串列表原样发送（回归）
- `None`/空列表不附 options 键（回归）
- tuple 归一化为 list（JSON 无 tuple）

全量：`359 passed, 2 skipped`（0.2.5 基线）→ 加 4 条后 `363 passed, 2 skipped`。

## 0.2.5 — `forge doctor` 报告框架自身 + 缺框架时退出码非零（1 处可观测性缺口）（2026-12-11）

0.2.4b 之前 `forge doctor` 只查第三方依赖（fastapi/uvicorn/pywebview/fastmcp/
pyinstaller/fasthtml/packaging），**框架自身（fasthtml_desktop）不可见**。
一个损坏/部分卸载的框架是桌面应用开发者最需要知道的事，旧版 doctor 漏了它。

**修复**（`src/fasthtml_desktop/commands/doctor.py`）：
- `collect()` 新增 `data["framework"]` 与 `data["packages"]["fasthtml_desktop"]`：
  用 `importlib.metadata.version("fasthtml-desktop")` 读框架自身发行版版本，
  读不到（未安装/元数据损坏）记 `None`，放进既有 packages 表让「逐个打印」
  循环一并覆盖。
- `run()` 返回 `0 if data.get("framework") else 1`：框架缺失时退出码非零，
  让 CI 以 doctor 退出码做门时能抓住坏安装；第三方依赖（可选 extra）缺失
  不影响退出码。

**测试**（`tests/test_doctor_framework_check.py` 4 条判据，RED→GREEN，变异自证）：
- `collect()` 必须含 `framework` 键且在场安装时非 None
- `packages` 表含 `fasthtml_desktop`
- 框架缺失时 `run()` 返回 1（CI 门）
- 框架在场时 `run()` 返回 0 且打印 OK

全量：`355 passed, 2 skipped`（0.2.4 基线）→ 加 4 条后 `359 passed, 2 skipped`。

## 0.2.4 — `guard_path` 空路径/None 归一化（1 处未受控崩溃）（2026-12-11）

0.2.3 之前 `guard_path(worktree, None)` 抛 `TypeError: unsupported operand
type(s) for /: 'WindowsPath' and 'NoneType'`——MCP 工具桥接层没有捕获
`TypeError`，会以未受控 `INTERNAL_ERROR` 形式暴露给 agent。同时
`guard_path(wt, "  ")`（纯空白）静默解析到 worktree 根目录但没有明确契约。

**修复**（`src/fasthtml_desktop/mcp_tools/_paths.py` `guard_path`）：
入口把 `None` / 空串 / 纯空白归一化为 `"."`（与 `list_files` /
`search_files` 既有的 `path or "."` 写法一致），消除 `TypeError` 崩溃，
统一为「空路径 = worktree 根」的干净契约。穿越校验逻辑不变。

**测试**（`tests/test_guard_path_empty.py` 6 条判据，RED→GREEN，变异自证）：
- `None` / `""` / `"   "` / `"."` 各自解析到 worktree 根（修复前 None 转红）
- `../` 穿越仍拒（回归）
- 合法相对路径仍正常解析（回归）

全量：`349 passed, 2 skipped`（0.2.3 基线）→ 加 6 条后 `355 passed, 2 skipped`。

## 0.2.3 — `forge new` 项目名校验收紧（4 处真实缺陷）（2026-12-11）

0.2.2 收紧了 `create_entry(name)` 的穿越/控制字符校验，但 CLI 脚手架入口
`commands/new.py` 的 `forge new <name>` 仍有 4 个宽松缺口（会被真实利用：
生成的目录名随后被 `create_entry`/打包/安装复用，坏名称会一路传播）。

**修复**（`src/fasthtml_desktop/commands/new.py` `run()`）：
- **前导/尾随空白**：`" My App"` / `"My App "` 此前通过 `[A-Za-z0-9 _-]` 放行，
  尾随空格进入目录名与后续 `.desktop`/`.lnk` 文件名（Windows 尾随空格是非法
  文件名字符）。现在 `text != text.strip()` 即拒。
- **以 `-` 结尾**：`my-app-` 经 slug 派生后 `strip("-")` 会把它「洗」成 `my-app`，
  但显示名仍带尾随 `-`，与 `create_entry` 白名单（0.2.2 已拒 `-` 结尾）不一致。
  现在显示名直接拒。
- **连续空格**：`My  App`（双空格）会派生出 `my--app` 之类的双连字符 slug，
  且与 `create_entry` 单空格口径不一致。现在 `"  " in text` 即拒。
- **长度上限 64**：此前无上限，超长名可造出 OS 拒绝或 installer/entry 派生
  断裂的目录名。64 远低于 Windows 260 / Linux 255 字节目录名上限，仍宽松。

**测试**（`tests/test_new_name_validation.py` 6 条判据，RED→GREEN，变异自证）：
尾随空格 / 尾随连字符 / 前导空格 / 双空格 / 超长（65 字符）各拒一条，
合法名 `"My App"` 回归生成目录 `my-app` 且模板占位符替换正确。

全量：`343 passed, 2 skipped`（0.2.2 基线）→ 加 6 条后 `349 passed, 2 skipped`。

## 0.2.2 — 打包资源/标识符安全加固（3 处真实缺陷）（2026-12-11）

本轮审计 `pkg/installer.py` 与 `desktop/entries.py` 发现 3 个会被真实利用的缺陷，
全部以 RED→GREEN 判据 + 变异自证收口。

### 缺陷 1：`_windows` Inno Setup 脚本对 `&` 缺少转义（命令注入）

`_windows` 用 f-string 把 `settings.project.name` / `.version` / `.developer` /
`.website` 直接拼进 `.iss` 脚本（`q()` 只转义 `"`）。Inno Setup 预处理器里
`&` 是**转义字符**（`&` 后跟一个字符会被吃掉），未转义的 `&` 会让生成的脚本
行为偏离预期，且 `MyAppName` 含 `&` 时 `{{#MyAppName}}` 展开可能产生未定义符号。
0.2.2 的 `q()` 同时转义 `&`（Inno Setup 预处理器转义规则：先转义 `&`，再转义 `"`，
顺序不可反——先转 `"` 会引入 `&` 误伤，先转 `&` 保证 `"` 转义产物不被二次转义）。

### 缺陷 2：Linux `.desktop` / `control` 文件对元字符无校验

`_linux` 把 `settings.project.name` / `.description` / `.developer` 直接写进
`DEBIAN/control` 与 `*.desktop`。`Name=` 行含换行会**截断后续字段**（control
是逐行解析的），`Description=` 含换行会注入额外 control 字段。0.2.2 在写文件前
做单行校验：`name`/`developer`/`description` 含 `\n`/`\r`/`\0` 即抛
`PackagingError`（与 0.2.0 `settings._single_line` 口径一致，但这里作用于打包
路径而非 Settings.load，因为 settings 允许 description 为多行——打包必须单行）。

### 缺陷 3：macOS/Linux/Windows 桌面项 `name` 无路径穿越校验

`create_entry(name=...)` 把 `name` 直接拼进 `.desktop`/`.app`/`.lnk` 文件名
（`apps_dir / f"{name}.desktop"`）。`name="../../evil"` 会写到
`~/.local/share/applications/../../evil.desktop`（路径穿越），或创建任意位置的
可执行 launcher。0.2.2 在 `create_entry` 入口做 `name` 白名单：只允许字母数字
` _.-`，且不得为 `.`/`..`/空，否则 `ValueError`。

## 测试

`tests/test_packaging_security.py` 12 条判据（RED→GREEN，全部变异自证）：

- `q()` 转义 `&` 与 `"`（Inno Setup 预处理器口径）
- `_windows` 生成的 `.iss` 里 `&` 已转义
- Linux `control`/`.desktop` 拒绝 `Name`/`Description` 含换行（校验先于可执行文件查找）
- `create_entry` 拒绝 `../`、`..`、空、含 `\0`/`\n`/`\t`/`/` 的 name（8 个参数化用例）
- `create_entry` 接受合法 name（回归：不破坏 0.2.0 行为）

全量：`331 passed, 2 skipped`（0.2.1 基线）→ 加 12 条后 `343 passed, 2 skipped`。

## 0.2.1 — 更新流两处真实缺陷修复（ApplicationUpdater）（2026-12-11）

### 缺陷 1：`_cancelled` 标志残留污染下一次下载

`cancel()` 会 `self._cancelled.set()`（实例级 `threading.Event`）。用户中途取消
一次下载后，`download()` 顶部虽有 `self._cancelled.clear()`，但 `cancel()` 与下一次
`download()` 之间若再次被调用（或上一轮 chunk 循环检查时残留），下一轮下载会在
**第一个 chunk 检查点**就抛 `_DownloadCancelled`——表现为「没取任何字节就取消」。
0.2.1 在 `download()` 的 `code ∈ (0, -2)` 返回路径统一复位 `_cancelled`，
彻底隔离取消状态。

### 缺陷 2：`_get_release()` 未校验 release_url scheme

TOML 里的 `applicationUpdate.releaseUrl` 若填成相对路径/`file://`/`ftp://`，
`httpx.get` 要么抛不透明的 `UnsupportedProtocol`、要么直接读本地文件。
0.2.1 在请求前用 `urlsplit` 白名单 `scheme ∈ {http, https}` 闸门，其它一律
返回 `{status:False, msg:"releaseUrl 必须是 http/https 绝对地址"}`，错误可诊断。

### 测试

`tests/test_update_flow.py` 2 条判据（RED→GREEN，变异自证）：
- `download()` 在 cancel 污染后必须能干净重启
- `_get_release()` 拒 `file://`/相对/`ftp://`/空 URL，放行合法 https

全量：`329 passed, 2 skipped`（0.2.0 基线）→ 加 2 条后 `331 passed, 2 skipped`。

## 0.2.0 安全加固（open_path 路径穿越/shell 注入 + macOS bundle id 命名空间）
## 0.2.107 — `window.getState` 补 `maximized`（深化：恢复护栏的读面对偶）（2026-12-12）

**生态位深化**：窗口几何持久化自 0.2.42 起就存 `maximized` 标志、恢复时也
会重建它——但 `getState` 的读面从未暴露它：JS 侧想知道「窗口当前是否最大化」
只能自己调 restore 试探。本轮补上（纯加法）：

- `window.getState` 新增 `maximized` 键（bool）；窗口句柄缺该属性时默认
  False（不报错，与 fullscreen/monitor 的保守语义一致）；
- 读面与恢复护栏从此对称：写（persist）/读（getState）/恢复（restore）
  三面都看得见同一个标志。

**测试**（`tests/test_window_set_geometry.py` +2 条判据 + labels 精确断言更新，
RED→GREEN，变异自证）：maximized 双态反映、缺属性句柄默认 False 不炸、
labels 的整字典断言同步加键。

全量：`1546 passed, 2 skipped`（0.2.106 基线）→ 加 2 条后 `1548 passed, 2 skipped`。

## 0.2.106

## 0.2.109 — 窗口状态恢复的 maximized 语义补齐（深化：restore 不清 caller 的 fullscreen）（2026-12-12）

**生态位深化**：`WindowStateManager.restore` 在 0.2.42 起就把保存的 `maximized`
标志叠加到窗口创建 kwarg 上，但一直**没有判据**钉死它的语义：caller 自己传的
`fullscreen=True` 与保存的 `maximized=True` 撞车时，restore 会清掉 caller 的
fullscreen（这是既有行为，本轮没有改）；保存的 `maximized=False` 时，restore
是否该清 caller 的 fullscreen？本轮**不扩行为**，只把这条语义显式钉死：

- 保存态里 `maximized=True` → 强制 `fullscreen=False`（最大化与全屏互斥，
  既有 0.2.42 行为，判据已补）；
- 保存态里 `maximized=False`（或无保存态）→ restore **不动** caller 的
  `fullscreen` 键（restore 只叠加它持久化过的字段，不清 caller 的其他意图）；
- 判据钉的是「restore 是叠加器不是重置器」这条边界，后续任何想在
  restore 里顺手清 caller 字段的改动都会被这组判据拦下。

**测试**（`tests/test_window_state_restart.py` +3 条判据，RED→GREEN，变异自证）：
maximized=True 叠加时强制清 fullscreen（既有行为首次被钉）；maximized=False
时 caller 的 fullscreen 键原样保留（不扩散）；maximized 标志往返
（save→read→restore 的 kwarg 一致性，True/False 双向）。

全量：`1553 passed, 2 skipped`（0.2.108 基线）→ 加 3 条后 `1556 passed, 2 skipped`。

## 0.2.108 — `window.getState` 补 `focused`（深化：窗口焦点态的读面对偶）（2026-12-12）

**生态位深化**：`getState` 自 0.2.106/0.2.107 起已暴露 fullscreen/maximized，
但焦点态仍缺——JS 侧无法可靠判断「窗口当前是否有键盘焦点」，只能靠
JS 侧 blur 事件（pywebview 的 webview 焦点事件并非全后端一致）。
本轮补上读面对偶（纯加法）：

- `window.getState` 新增 `focused` 键（bool），缺属性句柄默认 False（与
  fullscreen/maximized 的保守语义一致）；
- 焦点语义与后端约定一致：`focused` 指该窗口当前持有键盘焦点
  （非模态焦点）；
- 新增 `tests/test_window_state_keys.py`（5 条判据）——把 getState 的
  **完整键集**钉死为精确集合（无静默增减），后续任何加键都必须在此
  更新，避免漂移。

**测试**（`tests/test_window_state_keys.py` 5 条 + labels 精确断言更新，
RED→GREEN，变异自证）：
focused 双态反映、缺属性句柄默认 False；maximized 双态（0.2.107 的判据
并入此模块统一管理）；**整字典键集精确断言**（防未来漂移）。

全量：`1548 passed, 2 skipped`（0.2.107 基线）→ 加 5 条后 `1553 passed, 2 skipped`。

## 0.2.107

## 0.2.110 — 更新生命周期事件（深化：progress/cancel 统一走事件流）（2026-12-12）

**生态位深化**：进度回调自 0.2.40 起存在，但取消完全无信号——
`applicationUpdate.cancel` 静默置事件标志，JS 侧无从确认取消是否真的发生。
Tauri 的 updater 有更新完整事件流。本轮把生命周期事件统一到一个
`applicationUpdate.*` 事件流：

- `ApplicationUpdater` 新增可选 `on_event(event, payload)` sink；进度
  回调点改走 `_emit_progress`（同时走原回调 + 发 `download.progress` 事件）；
- `cancel()` 发出 `download.cancelled`（`{reason:"user"}`）——取消从静默
  变可观测；`.part` 残片**保留**（0.2.103 续传靠它）：取消是停，不是删；
- `Application` 在构造时把 on_event 接到 `bridge.emit` 的
  `applicationUpdate.*` 命名空间，与既有 progress 事件成一致事件流；
- 纯加法：无 on_event 的既有构造路径（含全部老测试）行为逐字节不变；
- emit 失败绝不炸下载（0.2.30 emit 纪律扩展到事件发射）。

**测试**（`tests/test_update_events.py` 7 条判据，RED→GREEN，变异自证）：
进度事件化（终态 100 + 数值字段透传）；中途取消发出 cancel 事件；
**取消保留 .part 残片**（0.2.103 续传不被破坏）；取消载荷点名 reason；
无 sink 的历史构造静默无事件；sink 抛错下载照常成功。

过程记录：本轮测试假件经历了三轮修正——`_download` 替换路线绕过事件点、
stream 生成器/接收器角色误解、LOGGER 未定义被 except 捕获链暴露；
最终改为"真实 `_download` + 假 httpx.Client + cancel_at_chunk 触发真实
cancel()"的路线，7 条判据全部真事件驱动。

全量：`1556 passed, 2 skipped`（0.2.109 基线）→ 加 7 条后 `1563 passed, 2 skipped`。

## 0.2.109
## 0.2.111 — 更新事件流补 `download.completed` 终态（深化）（2026-12-12）

**生态位深化**：0.2.110 给了 progress/cancelled 两个事件，成功终态缺席——
JS 侧拿到 `download` 返回就知道成功，但纯事件驱动（另起进程/服务化部署）的
监听方凑不齐三态。本轮补最后一个终态：

- `download.completed {downloadPath, name}` 在**完整性与 provenance
  （若启用）双双通过后**发——失败路径不发（判据钉死取消不误发完成）；
- 事件流自此三态齐：`download.progress`…`download.cancelled` /
  `download.completed`，均走 0.2.110 的 on_event sink 与 0.2.30 的
  emit-failure 纪律；
- 循环入口的提前取消路径也补发 cancelled（标志被外部置位时）。

**测试**（`tests/test_update_events.py` +4 条判据，11 条总数，RED→GREEN，变异自证）：
成功发出 completed 载荷含 downloadPath/name；completed 为事件流最后一个
终态且 progress 在其前；completed 只发一次；取消路径绝不误发 completed。

（另修正一处 0.2.110 判据的断言口径：它取 events[-1] 当最后一条进度，
现在末位是 completed，改为取最后一条 progress。）

全量：`1563 passed, 2 skipped`（0.2.110 基线）→ 加 4 条后 `1566 passed, 2 skipped`。

## 0.2.110
## 0.2.112 — 多显示器窗口恢复（深化：副屏窗口重启后回到副屏，Tauri window-state 对标）（2026-12-12）

**缺陷修复（本轮实测抓出）**：`setMonitor` 能把窗口移到副屏（0.2.99），
但重启恢复只看**主屏**（runners 传 `screens[0]`）——副屏上的窗口位置被
「离屏守卫」直接丢弃，回到主屏角落。这是写/读不对称的真实缺口。

**改动**：
- `restore(screen, window_kw, screens=None)` 新增可选屏幕清单；
  * 宿主屏 = 保存几何**中心**所在屏（含屏则取，否则取**最近屏**——
    与 `getMonitor` 的 `_hosting_index` 同一规则；超大窗口中心落在所有
    屏外时按最近屏归属，而非主屏）；
  * clamp 按宿主屏（副屏上的大窗按副屏尺寸夹，不会在主屏开个巨窗）；
  * 位置可达性按「任一连通屏」判定（0.2.42 单屏规则的忠实推广）；
- 不传 `screens` 时行为与旧规则**逐字节一致**（既有判据全部保持绿）；
- `runners` 改为传完整 `webview.screens`；`Application._restore_window_state`
 透传 screens 参数（委托判据同步更新并把转发本身纳入断言）。

**测试**（`test_window_set_geometry.py` +5 条判据，RED→GREEN，变异自证）：
副屏位置恢复（本轮缺陷的正面判据）；无 screens 时旧规则逐字节保持
（副屏位置仍被丢——兼容性钉死）；副屏超大窗口按副屏 clamp；
全都不通时丢弃；setMonitor 跨重启落盘往返完整闭环。

全量：`1566 passed, 2 skipped`（0.2.111 基线）→ 加 5 条后 `1573 passed, 2 skipped`。

## 0.2.111
## 0.2.113 — `dialog.openFile` 取消语义（深化：Tauri open() 的 null 对偶）（2026-12-12）

**生态位深化**：文件对话框取消后返回空数组 `[]`——与「选了零个文件」
无法区分；JS 侧只能猜用户是否取消了。Tauri 的 `open()` 取消返回 `null`。
本轮在**可授权的新面**上补齐这个信号（历史别名逐字节不变）：

- `SystemService.open_file_dialog(..., with_status=False)` 加可选参数；
  `True` 时返回 `{"files": [...], "cancelled": bool}`——原生对话框的
  空结果即「被取消」（原生对话框没有「选了零个」这个状态）；
- `dialog.openFile`（0.2.78 的可授权面）走 `with_status=True`，与
  `system.openFileDialog` 历史别名同一实现、不同形状；
- 别名形状不变：纯 list（既有应用零迁移）。

**测试**（`test_dialog_plugin.py` +6 条、`test_dialog_file_types.py` +5 条，RED→GREEN，变异自证）：
插件面富形状（files+cancelled）；真假窗口两态；取消真实路径（native 空
结果→cancelled=True）；穿越/坏 file_types 对两形状同样校验；
插件带 with_status=True 而别名为 False（同一实现两契约的钉死）。

全量：`1573 passed, 2 skipped`（0.2.112 基线）→ 加 11 条后 `1582 passed, 2 skipped`。

## 0.2.112
## 0.2.114 — `notify.send` 动作按钮（深化：点击可回报，诚实按平台）（2026-12-12）

**生态位深化**：Tauri 的 notification 插件支持动作按钮；我们的 notify 此前是
纯即发即弃——应用无法在通知上放「批准/拒绝」这类操作。补齐，但**严格遵循本
插件「不静默吞」的创始原则**：只有真的能回报点击的后端才接受按钮：

- `notify.send {title, body?, actions?: [{id, title}]}`（1–3 个，id 不得含
  `=`/空白——Linux 的 `id=label` 拼接格式要求，重复 id 拒绝）；
- Linux（notify-send `--wait -A id=label`）：阻塞到点击/关闭，stdout 的
  被选 id 回报为 `action` 字段（关闭无输出 → `action: null`）；
- Windows/macOS 后端机制无点击回路 → **`NOTIFY_ACTIONS_UNSUPPORTED`**
  显式拒绝（在任何子进程运行之前），不静默丢按钮——本插件 0.2.59 起的
  诚实原则在动作面上的直接延伸；
- `notify.capability` 新增 `actions` 布尔（仅 linux-notify-send 为 true）；
- 无 actions 时返回形状不变（新增恒有 `action` 键为 null，属加法）。

**测试**（`tests/test_notification_plugin.py` +15 条判据，RED→GREEN，行为变异自证）：
Linux 点击回报 id（argv 含 `--wait` 与 `-A id=label`）；关闭回报 null；
无 actions 不带 `--wait`；Windows/macOS 拒绝且零子进程；capability 三后端 +
不可用四态 actions 字段；坏 actions 参数化 10 形态全拒且零运行。

全量：`1582 passed, 2 skipped`（0.2.113 基线）→ 加 15 条后 `1597 passed, 2 skipped`。

## 0.2.113
## 0.2.115 — 热键冲突预检（深化：探查先行，失败无幻影）（2026-12-12）

**缺陷修复（本轮审查抓出）**：`_register` 先插入 `_registered` 再 `_rebuild`；
若 OS 层面注册失败（组合已被系统或其他应用占用），条目残留——`list`
报告已注册、钩子却没绑上，幻影注册。且该路径的错误码误用 notify 插件的
`NOTIFY_FAILED`（照搬残留）。

**改动**：
- **注册前探查**：以候选组合单独起一个一次性监听器（noop 回调，起后即停）；
  OS 拒绝抓取 → `SHORTCUT_CONFLICT` 点名组合与底层原因，拒绝在任何状态
  变更**之前**——`list` 保持干净，无幻影；
- 探查通过后插入 + 重建；重建若仍失败 → **回滚该条目**再抛错；
- 映射构造抽为共享的 `_build_mapping`（探查与重建同一校验，含特殊键）；
- 监听启动失败错误码正名 `SHORTCUT_REGISTER_FAILED`
  （原 `NOTIFY_FAILED` 为照搬残留）。

**测试**（`tests/test_shortcut_plugin.py` +4 条判据，RED→GREEN，变异自证）：
冲突后端 → `SHORTCUT_CONFLICT` 且 `list` 为空；记录型假后端下探查
先于真监听（构造顺序 + 探查起停）；探查失败不扰既有注册；重建失败时
错误码为 SHORTCUT_REGISTER_FAILED 且条目回滚。

全量：`1597 passed, 2 skipped`（0.2.114 基线）→ 加 4 条后 `1601 passed, 2 skipped`。

## 0.2.114
## 0.2.116 — `shortcut.list` 条目带事件名（深化：读面能回答「哪个热键触发什么」）（2026-12-12）

**生态位深化**：`shortcut.list` 此前只回规范名字符串列表——JS 侧无法得知
某个组合键触发的是什么事件（事件名只在注册时给过一次，之后无从查询）。
本轮加 `entries`（纯加法，`registered` 列表逐字节不变）：

- `entries: [{hotkey, event}, ...]` 按组合排序，与 `registered` 同序；
- 空注册表时 `entries == []`，与 `registered` 一致;
- 0.2.115 的「无幻影」规则在 entries 面同样成立（被拒注册不出现）。

**测试**（`tests/test_shortcut_plugin.py` +3 条判据并更新往返精确断言，
RED→GREEN，变异自证）：
双热键条目含各自事件名且顺序一致；注销后条目消失；冲突拒绝后的
组合键不出现在 entries 里；既有往返判据改为断言完整双键形状。

全量：`1601 passed, 2 skipped`（0.2.115 基线）→ 加 3 条后 `1604 passed, 2 skipped`。

## 0.2.115
## 0.2.117 — `notify.send` 图标参数（深化：诚实按平台，Linux 实现其余显式拒绝）（2026-12-12）

**生态位深化**：通知图标是 Tauri notification 的常规能力；我们的 notify 此前
无图标面。本轮按 0.2.114 的诚实原则补齐：只有真能渲染图标的后端才接受：

- `notify.send {title, body?, actions?, icon?}`：icon 为主题名或图片路径
  （非空字符串，`None` = 不传，坏类型/空串在后端运行前拒绝）；
- Linux（notify-send `-i`）：argv 单元素传入（无 shell 展开面）；
- Windows（ToastText02 无图面）/macOS（AppleScript 无图面）→
  **`NOTIFY_ICON_UNSUPPORTED`** 显式拒绝，零子进程——与动作按钮同一诚实规则；
- `notify.capability` 新增 `icon` 布尔（仅 linux-notify-send 为 true），
  与 `actions` 同居一份能力报告；
- 图标与动作可同传（`--wait` + `-A` + `-i` 组合渲染，判据钉死）。

**测试**（`tests/test_notification_plugin.py` +11 条判据，RED→GREEN，变异自证）：
Linux argv 含 `-i` 且不传时无该标志；Win/mac 拒绝零运行；坏 icon 参数化 5 拒；
capability icon 字段三后端 + 不可用四态；图标+动作同传组合。

全量：`1604 passed, 2 skipped`（0.2.116 基线）→ 加 11 条后 `1615 passed, 2 skipped`。

## 0.2.116
## 0.2.118 — fs 符号链接纪律（深化：copy 树检 + list/stat 诚实标注 + 快照 lstat）（2026-12-12）

**缺陷修复（审查抓出）**：`fs.copy` 对目录用 `shutil.copytree`——默认跟随
符号链接**内容**：树内若有指向根外的链接，根外内容会被复制进根内
（内容披露逃逸）。`list`/`stat` 则把链接伪装成其指向目标，
watch 快照用 `stat()` 跟随链接（重定向链接不算变化）。

**改动**：
- `fs.copy` 复制目录前走 `_check_tree_links`：树内任一符号链接解析到
  根外 → `INVALID_PARAMS` 点名相对条目，拒绝拷贝；根内链接保持拷贝内容；
- `fs.move` 不做此检查（移动不披露内容、链接在 `_resolve` 下惰性——
  移动后经链接读仍被 confinement 拒绝，判据钉死）；不对称是刻意设计：
  拷贝物化内容须守恒，移动只改名；
- `fs.list` 每条加 `isSymlink`/`linkTarget`（原始目标字符串）；
- `fs.stat` 同加（类型/大小仍描述**目标**，链接本身另有字段）；
- watch 快照改 `lstat`：链接条目记其自身 mtime/size 与原始目标为第 4 字段，
  **重定向链接即变化**（此前指向等尺寸文件时测不出）；
- `_resolve` 拆出未解析候选 `_candidate` 供 stat 识别链接本身。

**测试**（`tests/test_filesystem_symlinks.py` 7 条判据，RED→GREEN，变异自证）：
外链树拷贝拒绝且零落盘；内链拷贝内容；外链树 move 放行但经链接读被拒；
list/stat 标注真值；快照重定向检测；直读外链仍被 confinement 拒绝。
符号链接创建需权限时优雅 skip（Windows 开发者模式等）。

全量：`1615 passed, 2 skipped`（0.2.117 基线）→ 加 7 条后 `1622 passed, 2 skipped`。

## 0.2.117
## 0.2.119 — 对标重定向 gpui + rune（文档：目标切换与新差距登记）（2026-12-12）

**方向变更（用户指令）**：对标目标由 Tauri 切换为
[gpui](https://github.com/zed-industries/gpui)（Zed 的 GPU 加速 Rust UI 框架：
Metal/DirectX 11/wgpu 直绘、flexbox 布局、声明式视图 + 显式状态
`cx.notify()` 无 VDOM、AccessKit、actions/async）与
[anomalyco/rune](https://github.com/anomalyco/rune)（原生 GPU UI 框架：
自有渲染/排版/布局/弹簧动画，跨 macOS/Windows/Linux/iOS/Android/web；
其标志性能力是**无头闭环**——渲染 PNG、转储元素树、脚本驱动输入，
面向 agent 验证）。两仓库 README 已逐字读取后登记（无代码改动）。

**登记（BENCHMARK.md 新增 §0）**：
- Tauri 轮次（0.2.0–0.2.118）登记表与记录**原样保留**为历史基线
  （`gap_open = 0 / gap_closed = 28` 不变、新旧分开记账）；
- 新表 R1–R7 按架构→模块→功能降序：R1 渲染范式（定位差异）、
  **R2 响应式状态→视图（开放；SDUI 数据绑定为候选收口面）**、
  **R3 无头验证（开放；SDUI 树转储可收口，截图面 pywebview 无 API）**、
  R4–R7 记为平台覆盖（WebView 的 CSS flex/transition/语义 a11y/原生排版
  即同级实现，非待办）；
- 相对强项不变：十二站点注册表 + 十二官方插件、能力门控模型、
  更新器全栈（两框架均为库模型，无对应物）。

**文档更名**：`docs/TAURI-BENCHMARK.md` → `docs/BENCHMARK.md`（git mv 保历史），
全仓 6 处引用同步更新（README×2、INTEGRATION、MAPPING、archive 索引、
window_state 注释）；旧路径引用 grep 清零复核。

全量：`1622 passed, 2 skipped`（0.2.118 基线，文档轮无新增测试）。

## 0.2.118
## 0.2.120 — SDUI 无头树转储（深化：R3 首切片，rune 无头验证对偶）（2026-12-12）

**对标深化（R3 落地第一块）**：rune 的验证闭环是「无头渲染 → 转储元素树 →
脚本驱动」。我们的 SDUI 树本就是数据，缺的只是把它规范化吐出来的面。
本轮补上这一块（PNG 面继续登记为无 API 面）：

- `dump_tree(value)`：接受原语/`SDUINode`/dict/列表森林，归一化为
  `{type, props, children}`（+ `if` 条件键）的 JSON 可序列化树——
  等价的树必产**相等**的转储（agent diff 的地基）；
- `dump_provider(name)`：无头渲染已注册 provider 并转储其树；
  未知名字 `ValueError` 点名已注册清单（注册表纪律：永不静默回退）；
- 非 JSON prop 值（Path/set/模型/任意对象）确定性强制转换（set 排序、
  未识别类型 `str()`——转储永不因某个 prop 炸）；
- 深度上限 + 环引用检测：超限/成环是 `ValueError`，绝不静默截断说谎；
- 顶层 `fasthtml_desktop.dump_tree/dump_provider` 懒导出同步。

**测试**（`tests/test_sdui_dump.py` 15 条判据，RED→GREEN，变异自证）：
单原语、嵌套 dict 树、if 条件保留、列表森林合成根、片段拼接、
模型树、等价双树相等、强制转换确定性、深度上限、环引用、未知类型、
provider 无头端到端、未知 provider 点名清单。

全量：`1622 passed, 2 skipped`（0.2.119 基线）→ 加 15 条后 `1637 passed, 2 skipped`。

## 0.2.119

## 0.2.121 — 响应式 SDUI 绑定（深化：R2 首切片，状态→树的声明式面）（2026-12-12）

**对标深化（R2 落地第一块）**：gpui 的循环是「改 struct → cx.notify() →
重绘」，rune 是 `view(state)` 函数对当前状态重执行。本框架此前只有静态
快照的 provider（注册即定格）。本轮补上绑定模型（交付仍归应用代码，框架
不持有渲染循环——见 §0 R2 口径）：

- `ReactiveProvider(view, initial_state, on_change=None)`：
  - `tree()` = `dump_tree(view(状态副本))`——树恒等于 view(当前状态)；
  - `update(patch)` 浅合并 patch → 返回新树；非空 patch 触发 `on_change`，
    失败的 sink 绝不炸 update（emit 纪律）；
  - view 拿到状态副本，无法篡改绑定内部状态；`state` 属性亦为防御副本；
- 注册表三件套（`register/get/list_reactive_providers`）与既有 provider
  注册表同纪律（名字非空、重复拒绝点名）；
- **与经典注册表互通**：响应式绑定同时注册进 `_SDUI_PROVIDERS`，
  既有消费（`await provider()`、`dump_provider`）直接看到**当前**树；
  反向的同名经典注册被共享注册表的重复规则拒绝；
- 顶层懒导出：`ReactiveProvider`、`register_reactive_provider`、
  `get_reactive_provider`、`list_reactive_providers`。

**测试**（`tests/test_sdui_reactive.py` 20 条判据，RED→GREEN，变异自证）：
初态渲染、update 合并重渲、不变式（任意 update 序列后 tree() == view(state)）、
on_change 携带新树且空 patch 不发、sink 抛错不炸 update、view 篡改隔离
（副本语义）、构造副本、state 防御副本、三处校验、
注册往返、重复注册拒绝、dump_provider 互通（渲染当前状态）、
经典注册同名拒绝、view 错误在渲染时暴露而非注册时。

全量：`1637 passed, 2 skipped`（0.2.120 基线）→ 加 20 条后 `1657 passed, 2 skipped`。

## 0.2.120
## 0.2.122 — reactive provider 的框架级接线（深化：R2 续，update 即桥事件）（2026-12-12）

**对标深化（R2 第二块）**：0.2.121 给了绑定模型，但「状态变了→新树上窗」
仍要应用自己接线（存回调、调 emit）。本轮补框架级接线（仍诚实：框架没有
渲染循环，这一环是显式绑定而非隐式魔法）：

- `Application.bind_reactive_provider(name, window=None)`：把已注册的
  reactive provider 的 on_change 接到 `bridge.emit("sdui.<name>", tree)`，
  可按窗口 label 路由；返回 provider 本人；
- 未知名字 `ValueError` 点名已注册清单（从不静默绑空）；
- 重绑替换旧 sink（不会双发）；未绑定的 provider 保持静默（绑定须显式）；
- `ReactiveProvider.set_on_change(fn|None)` 为接线缝（非可调用拒绝、None 撤绑）；
- 空 patch 不发事件（0.2.121 语义在接线面同样成立）。

**测试**（`tests/test_sdui_reactive.py` +7 条判据，RED→GREEN，变异自证）：
绑定后 update 即桥事件（事件名/载荷/window 三查）、未绑静默、
label 路由、重绑只发最新 sink、未知名字点名清单、set_on_change
校验与撤绑、空 patch 不发。

全量：`1657 passed, 2 skipped`（0.2.121 基线）→ 加 7 条后 `1664 passed, 2 skipped`。

## 0.2.121
## 0.2.123 — JS 侧 SDUI 渲染契约（深化：R2 第三块，forge.sdui 消费面）（2026-12-12）

**对标深化（R2）**：0.2.121 给了绑定模型、0.2.122 给了框架级接线，但 JS 侧
仍无标准消费方式——每个应用手拼 `forge.on("sdui.<name>", ...)` 与初取。
本轮补上渲染端契约（仍诚实：渲染器本体仍是应用面，框架提供协议）：

- 桥脚本新增 `forge.sdui(name, render, fetch?)`：
  - **先订阅后初取**：订阅在 fetch await 之前建立，初取期间的更新不丢失；
  - **supersede 守卫**：若某次更新已先于 fetch 结果到达，丢弃该旧初屏
    （`seen` 旗标）——绝不以旧树覆盖新树；
  - fetch 失败仅 console.error，订阅存活（下一次 update 自纠）；
  - 返回 unsubscribe 函数；name/render 参数校验点名；
- `Application.reactive_tree(name)`：同步初屏助手（未知名字点名清单），
  供应用的 `@api_method` 一行暴露为 fetch 的目标；
- `window.forge` 冻结对象纳入 `sdui`（其余成员不变）。

**测试**（`test_fasthtml_ui.py` +1、`test_sdui_reactive.py` +2，RED→GREEN，变异自证）：
服务端页面含 sdui 助手四要件（函数签名/命名空间拼接/supersede 守卫/冻结导出）；
reactive_tree 返回当前渲染且随 update 变化；未知名字点名清单。

全量：`1664 passed, 2 skipped`（0.2.122 基线）→ 加 3 条后 `1667 passed, 2 skipped`。

## 0.2.122
## 0.2.124 — SDUI 脚本驱动（深化：R3 第二块，树查询 + 动作派发）(2026-12-12)

**对标深化（R3）**：rune 的无头闭环第三环是「对元素树脚本驱动输入」：
按寻址找到元素、注入动作、再转储断言。本轮补齐状态层等价面
（ honestly 本框架的层就是状态+树数据；像素级输入驱动无 API 面，
继续登记在 R3 剩余面）：

- `find_nodes(tree, type=, where=)`：深度优先先序查 dumped 树（type 与
  谓词可组合，谓词收节点 dict）；
- `node_at(tree, path)`：子索引路径寻址（`()` 根、越界/非整数步
  `ValueError` 点名完整路径，绝不猜邻居）；
- `ReactiveProvider.add_action(name, fn)` / `dispatch(name, **kw)`：
  fn 收到状态副本、返回 patch（None = 无状态变化：重渲但不发事件，
  与空 patch 同规则）或直接拒绝；未知动作点名已注册清单；
  `actions` 属性按序发现；
- 闭环判据：dump → find → dispatch ×3 → re-dump → node_at 断言
  （无窗口、全内存）。

**测试**（`tests/test_sdui_drive.py` 19 条判据，RED→GREEN，变异自证）：
查询三形态（type/谓词/组合）、先序、空结果；
寻址成功与三类失败（越界/完整路径/布尔步）；
派发改态、None 不发、kwargs、动作篡改隔离、重复注册拒绝、
坏名/坏 fn/坏 patch 返回值拒绝；无头闭环端到端。

全量：`1667 passed, 2 skipped`（0.2.123 基线）→ 加 19 条后 `1686 passed, 2 skipped`。

## 0.2.123
## 0.2.125 — 参考 SDUI 渲染器（深化：R2 的 JS 渲染端由参考实现补齐）（2026-12-12）

**对标深化（R2 续）**：绑定/接线/消费契约已备，最后一环是「树→DOM」的渲染器
本身——此前归应用自写。本轮在桥脚本内附**参考渲染器**（仍诚实：自定义渲染器
依然可用，`forge.sdui(name, render, fetch)` 的 render 回调就是为此而留）：

- `forge.sdui_render(tree, mount)`：按类型映射到 DOM——column/row/grid
  的 flex/grid 布局（gap/align/justify/wrap）、text/heading/badge 的文本、
  button（点击 → `forge.call(command)`）、input、card（标题/副标题/海拔）、
  divider、spacer；未知类型降级为带 `data-sdui-type` 的 div（不崩，仍可检视）；
- 替换语义：挂载点子节点整体替换（响应式更新即重渲，不叠加）；
- mount 非法 → `INVALID_PARAMS`；`window.forge` 冻结面纳入 `sdui_render`；
- 桥脚本抽为模块常量 `BRIDGE_SCRIPT`（create_ui 行为不变），供测试与工
  具直接引用。

**验证不是字符串匹配**：`tests/test_sdui_renderer.py` 在 node 下**真实执行**
桥脚本 + 极小 DOM 桩并断言产出结构——column flex、heading 层级与文本、
button 点击经 forge.call 派发命令、未知类型降级标注、替换不叠加、坏 mount 拒绝。
node 不可用时整文件优雅 skip（字符串面判据仍在 test_fasthtml_ui.py）。

全量：`1686 passed, 2 skipped`（0.2.124 基线）→ 加 2 条后 `1688 passed, 2 skipped`
（本机 node 在场，两条新判据皆真执行）。

## 0.2.124
## 0.2.126 — R3 收尾判定：PNG 面确证无 API（文档）（2026-12-12）

**对标收尾（R3）**：无头验证的可关闭部分已经关完——树转储（0.2.120）与
脚本驱动（0.2.124）落地，唯一剩余项 PNG 渲染面经本机实测确证**不存在**：
pywebview.Window 全成员扫描（shot/capture/png/image 子串零命中）、
框架源码面零截图入口。故 R3 登记为「已关闭（无面）」——平台不存在该
能力面，与 R1 渲染范式同类归类（定位差异），不再挂开放账冒充待办。

**差距变化**：新表 `gap_open` 2 → **1**（仅剩 R2 的渲染器本体可替换面）；
Tauri 历史表仍为 0（分开记账不变）。

全量：`1688 passed, 2 skipped`（0.2.125 基线，文档轮无新增测试）。

## 0.2.125
## 0.2.127 — forge.sdui 默认渲染器（深化：R2 收尾，gap_open 清零）（2026-12-12）

**对标收尾（R2）**：响应式四环（绑定 0.2.121 / 接线 0.2.122 / 消费契约 0.2.123 /
渲染器 0.2.125）齐备后，应用仍需在调用点手写
`forge.sdui(name, (t)=>forge.sdui_render(t, el), fetch)`。本轮把这层样板收掉：

- `forge.sdui(name, render?, fetch?, mount?)`：render 可省略——给定 mount
  时默认用参考渲染器 `sdui_render(tree, mount)`；
- 两者皆无（render 非函数且无 mount）→ `INVALID_PARAMS` 点名；
- 向后兼容：既有三参调用逐字节不变（签名加第四参为纯加法）；
- 自定义渲染器仍是显式参数——可替换性保留（这是架构选择而非缺口）。

**差距变化**：R2 的可关闭部分全部落地，渲染器本体面以「参考实现 + 可替换点」
登记为框架答案；新表 `gap_open` 1 → **0**。Tauri 历史表仍为 0（分开记账）。

**测试**（+1 条 node 判据与签名 pin 更新，RED→GREEN，变异自证）：
默认渲染器路径真实执行（初取渲染 + 事件重渲 +  unsubscribe 返回 +
双缺参拒绝），签名 pin 同步至四参。

全量：`1688 passed, 2 skipped`（0.2.126 基线）→ 加 1 条后 `1689 passed, 2 skipped`。

## 0.2.126
## 0.2.128 — 参考渲染器覆盖面扩展（深化：14 个原语分支）（2026-12-12）

**对标深化（R2 续）**：0.2.125 的参考渲染器只覆盖布局/文本/按钮等
核心类型，其余原语走未知类型降级分支——能看不能用。本轮把显示/输入
原语的主要面补齐（每个分支严格镜像其原语的 prop 契约）：

- `tabs`：tab 按钮组，active 项aria-selected + 粗体标记（原语无 command
  契约，点击不发任何东西——选中态由服务端下一次树表达）；
- `select`：label + `<select>`，placeholder 为禁用首选项，options 两形态
  （{label,value} 或裸字符串）均收；
- `checkbox`/`switch`/`radio`/`slider`：原生控件 + checked/value/min/max
  反映，switch 带 role=switch；
- `progress-bar`：`<progress max=100>` + label；
- `status`（variant 入 dataset）、`alert`（severity 边色与 role=alert）、
  `empty`（居中提示）、`code-block`（pre/code + language 类）；
- `key-value`：条目双列行；
- `table`：只渲染 thead 列头——rows 数据由 rows_key 从状态绑定来、
  不在树内，参考渲染器如实画 schema 不虚构行数据；
- `breadcrumb`：链接 + 分隔符。

**测试**（`tests/test_sdui_renderer.py` +1 条判据，node 真实执行）：
12 类新原语一次渲染全断言——tabs 活跃标记、select 选项两形态、
checkbox/switch 状态、progress 值、code 文本、kv 键、表头、alert 双行、
status variant、empty 文案、breadcrumb 分隔计数。

全量：`1689 passed, 2 skipped`（0.2.127 基线）→ 加 1 条后 `1690 passed, 2 skipped`。

## 0.2.127
## 0.2.129 — 参考渲染器补齐展示面与 overlay 面（深化：剩余原语全覆盖）（2026-12-12）

**对标深化（R2 续）**：40 原语中此前未被参考渲染器覆盖的展示面与
overlay 面本轮补齐（每分支仍镜像原语契约，诚实性优先于覆盖率）：

- 展示面：`timeline`（点/标签/时间/详情）、`diff`（新旧双栏背景区分）、
  `markdown`（**仅文本渲染**——textContent，绝不注入 HTML，自定义渲染器可解析）、
  `spinner`、`toast`；
- 事件驱动面：`logs` 订阅 `source_event` 追加行（载荷兼容
  `{line}|{text}|裸字符串`，`max_lines` 裁剪最旧，`auto_scroll` 守卫式滚动）；
  `modal` 由 open/close_event 显隐（默认隐藏，子节点入 box）；
- `confirm`：Cancel 隐藏自身、Confirm 经 forge.call 派发 action；
- `drawer`（position/width 侧栏）、`popover`（trigger 文本 + placement）；
- 数据面：`data-grid` 全量渲染（columns+data 内联，行真实画出）；
  `list`/`json-view`/`tree` 的数据在状态键里不在树里——与 table 行同理，
  渲染带键名的 schema 占位，**不虚构数据**。

**测试**（`tests/test_sdui_renderer.py` +1 条判据，node 真实执行）：
11 类新原语断言——timeline 项、diff 双栏、markdown 纯文本不注 HTML、
logs 三事件追加 + max_lines 裁剪、modal 开/关事件、confirm 点击派发命令、
data-grid 行、list 占位点名状态键、drawer 侧位宽、spinner 尺寸、toast 文案。

全量：`1690 passed, 2 skipped`（0.2.128 基线）→ 加 1 条后 `1691 passed, 2 skipped`。

## 0.2.128
## 0.2.130 — 更新安装就绪事件 download.installed（深化：生命周期第四终态）（2026-12-12）

**生态位深化**：Tauri 的 updater 语义里「下载完成」之后还有一步——
工件已验证、可交给安装器/重启替换。我们的事件流此前三终态
（progress/cancelled/completed）止步于「字节落盘」，JS 侧拿到
completed 后仍需自己持有 manifest 才能弹「重启安装？」。本轮补
第四终态（成功路径尾部、completed 之后）：

- `download.installed`（桥事件 `applicationUpdate.download.installed`）：
  仅在 SHA-256（及配置了 publicKey 时的 Ed25519）全过后发，载荷
  `{downloadPath, name, manifest}`——manifest 为 check() 的完整字典，
  监听方无需重跑 check 即可拼「更新到 X 就绪」提示；
- 失败/取消路径不发（取消、超时、签名拒绝、完整性不符全无）——
  installed 只属于成功终态尾部，与 completed 恒成对、顺序恒定；
- 既有事件与返回形状逐字节不变（纯加法）。

**测试**（`tests/test_update_events.py` +2 条并更新 1 条终态序判据，
RED→GREEN，变异自证）：
installed 携带完整清单（code/assets/name/path 对齐返回）；
序为 progress < completed < installed 且各自恰一；
取消后无 installed。既有「completed 是最后一个终态」判据更新为
「installed 是最后一个终态」。

全量：`1691 passed, 2 skipped`（0.2.129 基线）→ 加 2 条后 `1693 passed, 2 skipped`。

## 0.2.129
## 0.2.131 — staged relaunch 标记：已验证更新跨进程落盘（深化：installed 的另一半）（2026-12-12）

**生态位深化**：0.2.130 的 `download.installed` 只告诉**运行中**的进程。
Tauri 故事的另一半是「重启安装」——事实必须跨进程边界存活：重启后的
应用不该重跑 check 才知道有个已验证更新在等。本轮补持久化那一半：

- 新模块 `update/relaunch.py`：`stage_relaunch(dir, payload)` 原子落盘
  `<download_dir>/.forge-relaunch.json`（tmp+replace，带 `stagedAt`）；
  `read_staged` 缺失返 None、损坏点名抛 ValueError；`clear_staged` 报告是否清除；
- 下载成功路径（installed 之后）自动 stage——**裸 updater（无事件 sink）
  同样落盘**（文件状态独立于回调通路）；落盘失败仅记日志，永不把已成功的
  下载翻成功为失败；
- `Application` 构造时读回标记 → `app.staged_relaunch`（损坏标记仅记日志、
  按无待安装处理，绝不砖启动）；
- `app.consume_staged_relaunch()`：取走且仅取一次——内存副本与盘上文件
  同时清，二次消费返 None（已提示过的更新不再二次打扰）；
- 「install」本身的语义（拉起安装器/替换二进制/仅告知）留给应用配置的
  打包形态——框架只拥有耐久事实，与其余各面同纪律。

**测试**（`tests/test_update_relaunch.py` 12 条判据，RED→GREEN，变异自证）：
stage/read 往返与 stagedAt、二次 stage 整替不残留 tmp、缺失 None、
clear 报告、损坏/非对象点名拒绝、下载成功落盘（含 manifest 对齐）、
裸 updater 照样落盘、应用启动读回、consume 恰一次（内存+文件双清）、
无标记 None、损坏标记不砖启动。

全量：`1693 passed, 2 skipped`（0.2.130 基线）→ 加 12 条后 `1705 passed, 2 skipped`。

## 0.2.130
## 0.2.132 — FastHTML 提为核心依赖：名实归一（用户指正）（2026-12-12）

**用户指正**：「项目叫 FastHTML-Desktop，fasthtml 怎么是可选项？这个项目
应该以 FastHTML 为核心。」核实成立：运行时契约早已钉死默认 ASGI app
即 FastHTML app（`test_fasthtml_core.py`），但声明层把它放在 `ui` extra——
全新 `pip install fasthtml-desktop` 不带 fasthtml 时默认路径静默回退纯
FastAPI 面，与命名、自述（PyWebView + FastHTML/FastAPI）双重矛盾。

**本轮改动**：
- `python-fasthtml>=0.12` 提入核心 `dependencies`（import 名仍为 `fasthtml`）；
- `ui` extra 保留为空兼容别名——旧 `pip install …[ui]` 命令继续有效；
  `all` extra 去掉重复条目；
- 删除 `server.build_asgi_app` 的 ImportError 回退分支（核心依赖缺失应
  fail-fast 显式失败，而非静默降级；`_api_app` 作为 /api 子应用构造器保留）；
- 文档同步：DEPENDENCY-REVIEW 核心表加 fasthtml 行、extras 表 ui 改兼容注记；
  README 安装行更新（core 即含 FastHTML）。

**测试**（`test_fasthtml_dependency_fix.py` 改写声明判据 + 新增别名判据，
RED→GREEN，变异自证）：核心依赖含 python-fasthtml 的声明钉死、ui 空别名兼容、
doctor 按发行名报告、import 名不变；fasthtml_core 三判据与 import-cheapness
判据保持绿（fasthtml 仍懒导入，`import fasthtml_desktop` 不变快）。

全量：`1705 passed, 2 skipped`（0.2.131 基线）→ 净 +1 条后 `1706 passed, 2 skipped`。

## 0.2.131
## 0.2.133 — FastHTML 面一等化：框架默认身份页 + app.ui() 注册入口（深化：绝对中心落地）（2026-12-12）

**用户追问**：「除了声明，项目是否实质以 FastHTML 为核心？请务必确保
FastHTML 的突出地位。」本轮先做实质审计、再补两处真实差距：

**审计结论（运行面已实质以 FastHTML 为核心，证据钉死）**：
默认 ASGI app 即 FastHTML app（test_fasthtml_core 钉死）；窗口加载的
127.0.0.1 页面即 FastHTML 渲染面；官方脚手架 app.py 用 FastHTML 组件；
bridge 脚本经 fast_app 头部注入。但「绝对中心」此前仍是隐性状态：
路由面要伸手进 create_ui() 内部拿、框架自身无公开页面注册入口、
裸构建的根路径无 FastHTML 身份面。

**改动（把中心地位做成一等契约）**：
- `Application.build_asgi()`：框架自建 FastHTML app 时**捕获其 router**
  （单一所有权——不再创建会被丢弃的第二个 app）；
- `Application.ui(name, path)`：框架级页面注册入口（重复路径点名拒绝，
  参数校验同全站纪律）；`app.ui_router` 直接给到所服务 app 的 router；
  `app.ui_pages` 登记在册；
- **框架默认 FastHTML 身份页**：未自挂 `/` 的应用，`/` 渲染项目名 +
  「Powered by FastHTML-Desktop」+ 桥脚本说明（FastHTML 组件渲染、
  fast_app 头注入）；`_default_page_done` 防重入；
- **用户内容永不遮蔽**：模板的 `@rt("/")`、自定义 `asgi_app` 的根路径
  都优先于默认页（双重检测：本注册表 + 所服务 app 实时路由表）；
- 调用方传入非 FastHTML asgi_app 时：身份契约不变（原对象返回 + 探针面
  挂载），`ui_router`/`ui()` 诚实拒绝并说明原因。

**测试**（`tests/test_fasthtml_surface.py` 16 条，RED→GREEN，变异自证）：
默认根路径身份页（200/项目名/桥脚本/注册表）；重入仅装一次；
探针面不受影响；ui() 注册送达；用户根页胜出；重复路径点名；
坏路径拒；ui_pages 防御副本；模板形态不被遮蔽；非 FastHTML app
诚实拒绝；router 注册送达。另 `test_server_layer.py` 路由等价判据
更新为「等价 + 恰差 `/`」并钉死差集内容（0.2.133 的有意增量）。

全量：`1706 passed, 2 skipped`（0.2.132 基线）→ `1719 passed, 2 skipped`。

## 0.2.132
## 0.2.134 — CSP-safe bridge + 默认 spec 禁用 UPX（pyinstaller/webview 技能审计）（2026-12-12）

**浏览器验证抓出（修改前）**：框架默认 CSP 是 `script-src 'self'`，但
FastHTML 的 bridge 以**内联 `<script>`** 注入，真实浏览器控制台报
inline script violates CSP、`window.forge` 从未存在（事件/RPC/SDUI 全瘫）。
**修改后**：桥脚本改为**自源外链资源** `/__forge/bridge`，页面头部只留
`<script src="/__forge/bridge">`；浏览器网络面板确认该资源 200
`text/javascript`，控制台 inline-block 报错消失（仅剩 CDN 脚本被 CSP 拦下
与一个 favicon 404，均与本修复无关且符合 self-only CSP 预期）。

**另一处 pyinstaller 铁律冲突**：默认 PyInstaller spec 模板在 macOS/Windows
用了 `upx=True`（UPX 压缩易触发杀毒误报）。改为 `upx=False`（`--noupx`
等价）；三个平台生成的 `.spec` 不再含任何 UPX 启用开关。

**改动**：
- `ui/__init__.py`：`BRIDGE_SCRIPT_PATH = "/__forge/bridge"`；`create_ui()`
  注册该路由返回 `Response(BRIDGE_SCRIPT, media_type="text/javascript")`,
  headers 改用 `Script(src=BRIDGE_SCRIPT_PATH)`（无 `.js` 扩展名——
  FastHTML 内建 `/{fname}.{ext:static}` 会抢先匹配带扩展名路径）；
- `pkg/spec_template_plugin.py`：`upx=False`（vendor 源同步）；
- 现有 JS/DOM 判据改为读自源 bridge 资源；新增 CSP-safe 判据。

**测试**：
- `tests/test_fasthtml_ui.py +1`（外链引用 + 资源文本/媒体类型）；
- `tests/test_packaging_skill_rules.py +1`（spec 禁 UPX）；
- 更新 `test_bridge_js.py`/`test_ui.py`/`test_fasthtml_surface.py`/
  `test_untested_paths.py` 读资源而非内联；
- RED→GREEN + 变异自证两份：bridge 路由摘除→3 条 CSP 判据红；
  spec 启用 UPX→1 条判据红；恢复后全量绿。

全量：`1719 passed, 2 skipped`（改动前）→ `1721 passed, 2 skipped`（改动后）。

## 0.2.133
## 0.2.135 — CSP 窄许可：FastHTML CDN 显式 opt-in（0.2.134 遗留风险的收口）（2026-12-12）

**浏览器前后验证（0.2.134 顺带发现）**：0.2.134 修好 bridge 之后，FastHTML
默认注入的 4 个 CDN 脚本与 pico CSS 仍被 self-only CSP 拦下——若应用依赖
HTMX/Surreal 行为，此前要么手改 CSP、要么静默丢失客户端行为。本轮把它变成
**显式、窄、默认关**的配置项，而不是悄悄放宽安全策略。

**改动**：
- `settings.py`：新增 `[csp] allowFastHtmlCdn`（`CspSettings`，缺省 false，
  bool 类型校验，未知键仍被 0.2.31 拒绝）；
- `csp.py`：`FASTHTML_CDN_DIRECTIVES`——只加 `https://cdn.jsdelivr.net`
  到 default/script/style/img/font/connect，绝不放宽到任意 https/通配；
- `server.py`：`build_asgi_app` 挂载 CSP 时读该开关并透传 extra；
- 文档：README 新增 CSP 小节、API-GUIDE 补一行。

**浏览器对照（同一页面实例）**：
| 项 | 缺省 false | `allowFastHtmlCdn = true` |
|---|---|---|
| CSP 头 | 无 jsdelivr | 仅相关指令追加 `https://cdn.jsdelivr.net`，无 `*` |
| htmx/fasthtml/surreal/css-scope | status 0 + 5 条 CSP violation | 全部 200 |
| pico.min.css | status 0 | 200 |
| `/__forge/bridge` | 200 | 200（0.2.134 面不动） |
| console | 5 条 CSP 错误 | 0 条 |

**测试**（`tests/test_csp_fasthtml_cdn.py` 8 条判据，RED→GREEN，变异自证）：
缺省严格、true 加载、bool 校验、未知键拒绝、指令只含 jsdelivr 且无通配；
build_asgi 应用窄许可/默认不应用。变异自证：把 `extra_directives=extra`
改回 `None` → 1 条中间件判据红；恢复后全量绿、无残留。

全量：`1721 passed, 2 skipped`（0.2.134 后）→ `1729 passed, 2 skipped`。

## 0.2.134
## 0.2.136 — 冻结应用 Windows toast 诚实化：先验 WinRT + 修正 AUMID（2026-12-13）

**缺陷修复（pywebview/pyinstaller 打包栈审查）**：notify 的 Windows 路线在打包
应用里可能拿到 PowerShell 但注册不出 toast——WinRT 需要 appUserModelID/开始
菜单快捷方式；旧实现把通知**标题**当作 `CreateToastNotifier` 的 AUMID（那
不是应用身份），且只看 `_run_command` 是否抛错，成功退出也不代表用户真的
看到。这与全项目「绝不静默吞」的纪律相悖。

**改动**（`src/fasthtml_desktop/plugins/notification_plugin.py`）：
- 新增 `_is_frozen()`（`sys.frozen`/`_MEIPASS`）与 `_probe_windows_toast()`
  （只检查 WinRT toast 运行时可达性，不弹 toast；超时/缺失/非零 = false）；
- 冻结 Windows 路径：先验失败 → `NOTIFY_WINDOWS_FROZEN_UNVERIFIED`
  （含 appUserModelID 说明，且不启动 PowerShell）；发送失败 →
  `NOTIFY_FAILED` 附「检查 appUserModelID/开始菜单快捷方式」诊断；
  **只有真正发送成功才返回 `sent: true`**；
- `_render_command(..., aumid=...)`：Windows 用 `settings.app_id`（退回应用
  名/框架稳定 ID）作为 AUMID，不再用标题；
- 非冻结开发路径逐字节保持历史契约。

**测试**（`tests/test_notify_windows_frozen.py` 8 条 + `test_notification_plugin.py`
全绿，RED→GREEN，变异自证）：冻结失败不假报、失败码点名 appUserModelID、
未验证零子进程、probe 超时 false、AUMID 不用标题与身份优先级；
变异自证：把 frozen 失败的诊断包装去掉 → 2 条判据转红；恢复后零残留。

**浏览器前后验证**：本轮改服务端通知路径，用同一应用实例在改动前/后各跑一次
浏览器流程——页面 DOM 快照逐节点一致，控制台输出一致（仅剩默认 self-only CSP
拦 FastHTML CDN 的既有提示，见 0.2.135）；通知假报面由单元/变异自证覆盖，不
依赖浏览器观察。

全量：`1729 → 1737 passed, 2 skipped`。

## 0.2.135
## 0.2.137 — `process.exit`/`poll` 等待管道排空（修复尾部输出乱序/丢失）（2026-12-13）

**缺陷修复（process 插件并发审查）**：`handle.wait()` 返回只代表子进程消失，
不代表管道已排空——内核管道缓冲区可能仍有输出，reader 线程可能正读到一半。
旧代码此刻就发 `process.exit` 并允许 `poll` 回收，后果：最后一行可能在终态
事件**之后**才到，或 poll 返回的尾部缺最后一拍。这与各插件「绝不静默吞」
的纪律相悖（丢的是用户要看的输出）。

**改动**（`src/fasthtml_desktop/plugins/process_plugin.py`）：
- 每个 spawn entry 增加 `open_streams` 计数与 `pump_done` 事件（两个流
  EOF 后置位，无流/坏流也立即置位）；
- `_watch_exit`：进程退出后**有界等待** stream drain 再发 `process.exit`
  （孙进程继承管道拖延 EOF 时最多等 5s，仍发 exit，不挂死）；
- `_poll`：退出但未排空时不回收，返回 `{"running": true, "draining": true,
  "exitCode": N}`；排空后才回收并返回含尾部的终态；
- 运行中子进程、安静子进程、坏流、closing 全杀路径逐字节不变。

**测试**（`tests/test_process_stream_ordering.py` 2 条 + 流式/进程套件全绿，
RED→GREEN，变异自证）：慢排空 stdout 时 `process.exit` 必在 stdout 事件后；
poll 不提前回收（返回 draining 或含 `late-line` 的尾部）。变异自证：把
poll 的 drain 等待去掉 → 尾部丢失判据转红；恢复后零残留。

**浏览器前后验证**：本轮改服务端子进程事件时序，UI 面不涉及；用同一应用实例
前后各跑一次浏览器流程，DOM 与控制台一致（仅默认 self-only CSP 拦 FastHTML
CDN 的既有提示）。

全量：`1737 → 1739 passed, 2 skipped`。

## 0.2.136
## 0.2.138 — `process` 进程组/进程树杀死（修复孙进程孤儿）（2026-12-13）

**缺陷修复（process 插件生命周期审查）**：旧代码 `closing`/`process.kill` 只杀
直接子进程；如果子进程自己拉起子进程，应用退出后这些**孙进程**仍会存活——继续
占用管道、文件、CPU。文档里「no orphans」只覆盖了一层，与现实不符。

**改动**（`src/fasthtml_desktop/plugins/process_plugin.py`）：
- `_default_spawner` 让子进程进入**自己的进程组**：POSIX `start_new_session=True`；
  Windows `creationflags=CREATE_NEW_PROCESS_GROUP`（不是 shell，也不是放宽名单）；
- 新增 `_kill_process_group(pid)` 与 `_kill_handle(handle)`：先杀直接子进程，
  再 best-effort 杀整组/整树——POSIX `killpg`（新会话保证 pgid=pid）；
  Windows `taskkill /T /F /PID`（带超时）；**仅对真实 `subprocess.Popen`
  句柄生效**，测试替基/自定义 spawner 的非 Popen 对象绝不触发 taskkill/killpg；
- 组杀失败仍回落到直接 kill（不会比旧行为更差）；
- 直接子进程被杀、`_children` 清空、killed 返回值的既有契约不变。

**测试**（`tests/test_process_process_group.py` 5 条 + 进程三套件全绿，
RED→GREEN，变异自证）：spawner 进程组标志按平台断言；真实 Popen 句柄的
closing/kill 触发进程组杀死且直接子进程仍被杀；非 Popen 不触组；
组杀失败回落。变异自证：摘掉组杀调用 → 2 条组杀判据红；恢复后零残留。

**浏览器前后验证**：本轮改服务端子进程生命周期，UI 面不涉及；用同一应用实例
前后各跑一次浏览器流程，DOM 与控制台一致（仅默认 self-only CSP 拦 FastHTML
CDN 的既有提示）。

全量：`1739 → 1744 passed, 2 skipped`。

## 0.2.137
## 0.2.139 — 打包前「隐藏导入体检」`pkg/preflight`（pyinstaller 铁律 #5）（2026-12-13）

**生态位深化（按 pyinstaller 技能铁律）**：PyInstaller 只能看到静态 import；
插件里的函数内懒加载（pynput/pystray/cryptography/fastmcp）在静态分析里不可见，
却会在冻结后运行时才爆 `ModuleNotFoundError`（朴素入口冒烟还能假绿）。本轮
新增一个**不导入被测模块**的打包预体检，把这些模块显式列进 hidden-import 清单。

**改动**（`src/fasthtml_desktop/pkg/preflight.py`）：
- `collect_hidden_imports(root, settings, extra_files=None)`：
  - 内置运行时根（`fasthtml/fastapi/uvicorn/pywebview/pydantic/packaging`）；
  - 业务模块原样列入（`api.api` 这样的 `a.b` 名，不误拆根）；
  - AST 静态扫描 `import`/`from ... import`（不导入模块；坏文件只跳过）；
  - 扫描框架自身源码树，捕获 pynput/pystray/cryptography/fastmcp 等懒导入；
  - 结果去重 + 排序，保证字节级稳定；
- `format_hidden_imports()` 给 spec 用；`summarize_missing_optional()` 给构建期警告用。

**测试**（`tests/test_packaging_preflight.py` 5 条，RED→GREEN，变异自证）：
运行时根与业务模块在位、extras 扫描命中、去重排序、结果稳定、
**框架懒导入 extras 必入清单**。变异自证：禁用框架源码扫描 →
`pynput/pystray/cryptography` 缺失判据转红；恢复后零残留。

**浏览器前后验证**：本轮改打包预体检，UI 面不涉及；用同一应用实例前后各跑一次
浏览器流程，DOM 与控制台一致（仅默认 self-only CSP 拦 FastHTML CDN 的既有提示）。

全量：`1744 → 1749 passed, 2 skipped`。

## 0.2.138
## 0.2.140 — `create_spec` 接入 hidden-import 预体检（pynput/cryptography 等不再漏）（2026-12-13）

**缺陷修复（0.2.139 的接线下一步）**：`pkg/preflight.py` 只是诊断模块，并未真正
影响 spec——生成的 `hiddenimports` 仍然只有业务模块。函数内懒加载的可选依赖
（`pynput`/`pystray`/`cryptography`/`fastmcp` 等）在冻结应用运行时才会
`ModuleNotFoundError`（且 pywebview 明确不得手加，因它自带 hook）。本轮把
预体检结果接进 `SpecContext(hidden=...)`。

**改动**：
- `spec.create_spec()` 现在用 `packaging_hidden_imports()` 计算 hidden，
  不再只取 `settings.python.modules`；
- `preflight.packaging_hidden_imports()` 增加 PyInstaller 过滤规则：
  - 丢弃 stdlib roots（PyInstaller 不需要显式声明）；
  - **排除 `webview`/`pywebview`**（pywebview 自带 PyInstaller hook）；
  - **排除 `fasthtml`**（默认 spec 已 `collect_submodules('fasthtml')`）；
  - 业务名保留完整点号（`api.api` 不拆成 `api`）；
  - 扫描框架自身源码与项目 `root/*.py` + `src/*.py`（不扫 tests）。

**测试**（`test_packaging_skill_rules.py` +1，`test_spec_template_plugins.py`
golden/上下文同步，RED→GREEN，变异自证）：spec hidden 含 `pynput`、
`cryptography`、`api.api`，且**不含 `pywebview`/`webview`**。变异自证：
把 `create_spec` 旁路回业务模块 → hidden 缺 extras 判据红；恢复后零残留。

**浏览器前后验证**：本轮改打包 spec 生成，UI 面不涉及；用同一应用实例前后各跑一次
浏览器流程，DOM 与控制台一致（仅默认 self-only CSP 拦 FastHTML CDN 的既有提示）。

全量：`1749 → 1750 passed, 2 skipped`。

## 0.2.139
## 0.2.141 — JS 侧获得 Python 桥就绪信号 `bridge.ready`（2026-12-13）

**生态位深化（pywebview/fasthtml 联调）**：`forge.ready()` 只等 `pywebviewready`
DOM 事件——那只说明 `window.pywebview.api` 已存在，**不说明 Python 侧桥已装配
（插件 setup / storage 初始化 / 方法注册完成）**。页面可能早调或盲等。本轮补
Python → JS 的前向就绪信号。

**改动**：
- `Bridge.readiness()` 返回 `{"ready": true, "methods": N}`（方法集规模）；
- `JavascriptAPI.ready()` 暴露给页面（`window.pywebview.api.ready()`）；
- `runners.create_window` 在窗口 `shown` 后发 `bridge.ready`
  （js_api 已挂、bridge 已有 window；**shown 前零发送**）；
- `Application._emit_bridge_ready()` 走 `bridge.emit` 的既有安全语义：
  窗口拆除中抛错也不进事件循环（0.2.30/0.2.31 纪律）；
- 页面可用 `forge.on('bridge.ready', cb)` 消费；旧页面不监听也不受影响。

**测试**（`tests/test_bridge_ready_signal.py` 4 条，RED→GREEN，变异自证）：
readiness 方法数、JavascriptAPI 暴露、runner shown 后恰好发一次且 shown 前
零发送、坏窗口 evaluate_js 抛错不炸启动。变异自证：摘除 runner 信号 →
shown 判据红；恢复后零残留。

**浏览器前后验证**：本轮改运行时桥接线，UI 面不涉及；用同一应用实例前后各跑一次
浏览器流程，DOM 与控制台一致（仅默认 self-only CSP 拦 FastHTML CDN 的既有提示）。

全量：`1750 → 1754 passed, 2 skipped`。

## 0.2.140
## 0.2.142 — `forge.ready()` 接受 Python `bridge.ready`（浏览器实测：timeout → bridge-ready）（2026-12-13）

**0.2.141 的 JS 侧闭环**：上一轮加了 Python→JS `bridge.ready` 信号，但 JS
`forge.ready()` 仍只等 DOM `pywebviewready`。本轮把该信号接进 ready：早到即
缓存（`__forgeBridgeReady`），等待中到达即 resolve 并退订，DOM 事件仍是兜底。

**改动**（`src/fasthtml_desktop/ui/__init__.py`）：
- `ready()` 起始检查 `__forgeBridgeReady`；等待时同时监听 DOM `pywebviewready`
  与 `bridge.ready`，先到先 resolve、finally 里退订；
- `__forgeDispatch` 收到 `bridge.ready` 时置缓存（即使无监听者）；
- 行为保持不变：已存在 `window.pywebview.api.call` 时仍立即返回；超时/错误
  语义不变。

**测试**（`test_fasthtml_ui.py` 加强 1 处断言 + 全量绿，RED→GREEN，变异自证）：
钉死 ready 监听的是 `bridge.ready`（`offBridge = on('bridge.ready'`），不是
别的事件名。变异自证：把监听改成 `bridge.disabled-mutated` → 该断言红；
恢复后零残留。

**浏览器前后实测（同一 stub 页面实例，非字符串断言）**：
- 改动前（HEAD 4f723dd）：`#out = timeout:TIMEOUT`——`pywebviewready` 从未
  到达，`bridge.ready` 无人消费，等满 1s 超时；
- 改动后：`#out = bridge-ready`——`bridge.ready` 一到立即 resolve；
- 两侧 console 均 0 错误。

全量：`1754 → 1754 passed, 2 skipped`（行为不变净深化）。

## 0.2.141
## 0.2.143 — `[mcp] role` 声明面：MCP 角色可入 forge.toml（fastmcp 技能）（2026-12-13）

**生态位深化（fastmcp 技能）**：MCP 角色此前只能运行时传参
（`app.mcp_server(role=...)`），应用想固定角色就得在每个调用点穿线，
且拼错的角色名要到建服务器时才被发现。本轮补声明面（照 0.2.31 纪律：
未知键按名拒绝并列出可用项）：

- `settings.py` 新增 `McpSettings` 与 `[mcp] role`（缺省 None = 历史
  运行时-only 路径，逐字节不变）；
- 载入期对照 `mcp/roles.py` 校验：未知角色 `SettingsError` 点名拼写
  者并列出全部可用角色（implementor/auditor/reviewer/deployer）；
- `Application.mcp_server()` 无运行时 role 时回落到声明的角色；
- `_KNOWN_TABLES` 登记 `mcp`（未知键校验自动覆盖）。

**测试**（`tests/test_mcp_role_settings.py` 8 条，RED→GREEN，变异自证）：
声明加载、缺表回 None、未知角色点名+列可用、坏形状/未知键拒绝、
Application 默认回落。变异自证：`if mcp_role not in ROLES` → `if False`
后未知角色判据红；恢复后零残留。

**浏览器前后验证**：本轮改配置解析层，UI 面不涉及；用同一应用实例前后各跑
一次浏览器流程，DOM 与控制台一致（仅默认 self-only CSP 拦 FastHTML CDN 的
既有提示）。

全量：`1754 → 1762 passed, 2 skipped`。

## 0.2.142
## 0.2.144 — fs 写入原子化（修复崩溃截断；storage 纪律对齐）（2026-12-13）

**缺陷修复（fs 插件数据安全审查）**：`fs.writeText`/`fs.writeFile` 直写目标
路径——崩溃中途（进程 kill、磁盘满）会留下**截断文件**，旧内容已丢。
核心 `json_store` 早在 0.2.21 就立了 tmp+fsync+os.replace 纪律，fs 面一直缺失。

**改动**（`plugins/filesystem_plugin.py::_write_bytes`）：
- tmp 兄弟文件（`<name>.part`）→ 写入 → flush+fsync → `os.replace` 原子替换；
- 任一步失败即 unlink 临时文件再抛（成功才替换）——失败不截断、不留残file；
- 覆盖 `fs.writeText` 与 `fs.writeFile` 两个写入面（同一实现）；
- 大小上限、confinement、返回值语义不变。

**测试**（`tests/test_fs_atomic_writes.py` 4 条，RED→GREEN，变异自证）：
文本/字节写入无 `.part` 残file；replace 失败（monkeypatch `os.replace` 抛错）
时旧内容保留且临时文件清理。变异自证：`_write_bytes` 回退直写 → 2 条崩溃
判据红（ok=True、旧内容被覆盖——正是数据丢失形状）；恢复后零残留。

**浏览器前后验证**：本轮改服务端文件写入，UI 面不涉及；HTTP 级前后对照
（同一应用实例）两侧 200 且版本载荷一致。

全量：`1762 → 1766 passed, 2 skipped`。

## 0.2.143
## 0.2.145 — MCP 工具面写入原子化（agent 写文件不再截断）（2026-12-13）

**缺陷修复（0.2.144 的同型缺口扩散）**：0.2.144 修了 fs 插件，但 MCP 工具面
（agent 写文件的路径）`write_file`/`edit_file` 仍是裸 `write_text`——崩溃中途
同样留下截断文件、旧内容已丢。这轮把同一纪律（tmp+fsync+replace）覆盖到
agent 面：

**改动**（`mcp_tools/filesystem.py`）：
- 新增 `_atomic_write_text`：tmp 兄弟（`.part`）→ 写入 → flush+fsync →
  `os.replace`；失败即 unlink 临时文件再抛；
- `write_file` 与 `edit_file` 都走它（`newline=""` 字节精确语义保持）；
- 写失败折叠为 `"Error: write failed: …"` 字符串（MCP 工具面契约：
  错误是返回值而非异常）。

**测试**（`tests/test_mcp_atomic_writes.py` 4 条，RED→GREEN，变异自证）：
write/edit 无 `.part` 残file；replace 失败（monkeypatch `os.replace` 抛错）时
旧内容保留且临时文件清理。变异自证：`write_file` 回退直写 → 2 条崩溃判据红
（返回值仍是成功、旧内容被覆盖——正是数据丢失形状）；恢复后零残留。

全量：`1766 → 1770 passed, 2 skipped`。

## 0.2.144
## 0.2.146 — fs.copy 单文件拷贝原子化（修复截断目标）（2026-12-13）

**缺陷修复（0.2.144/145 的同型缺口第三次扩散）**：fs.copy 单文件用
`shutil.copy2(src, dst)` 直写目标——崩溃中途留下截断目标、旧内容已丢。
这轮把 tmp+fsync+replace 纪律覆盖到拷贝面（copy2 到临时兄弟保元数据，
再原子替换）。

**改动**（`plugins/filesystem_plugin.py::_copy` 单文件分支）：
- `copy2(src, temporary)` → `os.replace(temporary, dst)`；失败即 unlink
  临时文件再抛（成功才替换）——失败不截断、不留残file；
- 目录树拷贝（copytree）不变（整树替换语义不同，且 0.2.118 已做外链守卫）；
- overwrite 显式契约、confinement、返回值语义不变。

**测试**（`tests/test_fs_copy_atomic.py` 3 条，RED→GREEN，变异自证）：
拷贝无 `.part` 残file；replace 失败（monkeypatch `os.replace` 抛错）时旧目标
保留且临时文件清理；源字节精确。变异自证：`_copy` 回退直写 → 1 条崩溃
判据红（ok=True、旧目标被覆盖——数据丢失形状）；恢复后零残留。

全量：`1770 → 1773 passed, 2 skipped`。

## 0.2.145
## 0.2.147 — `process.run` 输出上限（修复无界 JSON-RPC 响应）（2026-12-13）

**缺陷修复（process 插件资源审查）**：spawn 面有 200 行尾巴上限，但 run 面
把 stdout/stderr **原样**塞进单个 JSON-RPC 响应——一条输出巨大的命令（如
大仓库的 `git log`）会让宿主拼出多 MB 字符串。受限渲染器不该能让宿主在
单次调用里造出无界响应。

**改动**（`plugins/process_plugin.py::_run`）：
- 每条流上限 64 KiB：超限截断并追加诚实标记
  `...[输出已截断：超过 65536 字节上限，仅保留首段]`；
- 小输出逐字节不变（既有判据全绿）；code/超时/失败语义不变。

**测试**（`tests/test_process_run_output_cap.py` 4 条，RED→GREEN，变异自证）：
小输出字节不变；1 MiB stdout/stderr 均被截断且带标记；code 仍为 0。
变异自证：`_run` 取消上限 → 2 条上限判据红（1 MiB 原样返回）；恢复后零残留。

全量：`1773 → 1777 passed, 2 skipped`。

## 0.2.146
## 0.2.148 — MCP 工具名碰撞拒绝（修复静默顶掉内建工具）（2026-12-13）

**缺陷修复（fastmcp 工具面审查）**：`collect_mcp_tools` 以前对工具名碰撞
**静默后覆盖**（文档明说 later wins）——第三方插件可以暴露一个名为
`read_file` 的工具，悄悄顶掉内建文件读取；两个插件争同一个工具名也无人
应声。与全站「重复注册按名拒绝」纪律（0.2.32 起）直接冲突。

**改动**（`mcp/tools_plugin.py::collect_mcp_tools`）：
- 收集时记录每个工具名的归属插件；第二个插件再提供同名工具 → `ValueError`
  点名工具与双方命名空间；
- 整模块替换仍合法（显式 `plugins=[...]` 只传一个模块时不碰撞）；
- 默认内建六模块经核实无碰撞，合并行为不变。

**测试**（`tests/test_mcp_tool_collisions.py` 4 条，RED→GREEN，变异自证）：
两插件同名碰撞红、第三方顶掉内建红、干净合并仍可用、默认内建无碰撞。
变异自证：碰撞检查摘除 → 2 条判据红（DID NOT RAISE）；恢复后零残留。

全量：`1777 → 1781 passed, 2 skipped`。

## 0.2.147
## 0.2.149 — MCP 净化名碰撞拒绝（修复静默顶替）（2026-12-13）

**缺陷修复（fastmcp 工具面审查）**：RPC 名经 `_tool_name` 净化后可能撞名——
`user.greet` 与 `user_greet` 都变为 `user_greet`；业务方法 `git.status` 净化为
内建的 `git_status`。此前没有任何检查：FastMCP 只发一条 WARNING
（`Component already exists: tool:git_status@`）并静默保留一个工具，
另一个无声消失。

**改动**（`mcp/server.py::build_mcp_server`）：
- 注册循环记录每个净化名的归属原名；第二个同名净化结果 →
  `ValueError` 点名双方原名与净化名；
- 检查在角色过滤之后（被过滤掉的工具不参与注册，自然不冲突）。

**测试**（`tests/test_mcp_sanitized_collisions.py` 3 条，RED→GREEN，变异自证）：
业务间净化碰撞红、业务顶内建红、干净构建仍可用。变异自证：摘除碰撞检查 →
2 条判据红（FastMCP warning 原样复现）；恢复后零残留。

全量：`1781 → 1784 passed, 2 skipped`。

## 0.2.148
## 0.2.150 — storage 值大小上限（修复无界宿主分配）（2026-12-13）

**缺陷修复（资源边界审查）**：fs 插件有 16 MiB 上限、process.run 刚加了 64 KiB
流上限，唯独 `storage.set` 完全无界——受限渲染器可以在单次 RPC 里让宿主
序列化（并 fsync）几百 MB 的 JSON 大 blob。storage 本就是应用配置小 blob，
1 MiB 是宽松上限。

**改动**（`storage/json_store.py`）：
- 新增 `MAX_VALUE_BYTES = 1 MiB`；
- `_validate_value` 在现有 JSON 序列化之后，按**序列化字节数**拒绝超限值
  （`BridgeError INVALID_PARAMS`）——任何写入都不发生。

**测试**（`tests/test_storage_value_cap.py` 4 条，RED→GREEN，变异自证）：
贴限值落盘、超限拒绝且不写入、按序列化字节（非 Python 对象大小）判定、
既有小值不受影响。变异自证：摘除上限检查 → 2 条上限判据红
（DID NOT RAISE）；恢复后零残留。

全量：`1784 → 1788 passed, 2 skipped`。

## 0.2.149
## 0.2.151 — HTTP 响应体上限（修复无界 JSON-RPC 响应）（2026-12-13）

**缺陷修复（pywebview/fastapi 资源边界审查）**：transport 面在发请求前校验
了 scope/method/timeout，但 `response.read()` 无上限——一个 scoped API 返回大
payload 时，无界响应体直塞单个 JSON-RPC 响应（同 process.run 在 0.2.147
之前的形状、fs 读取早已封顶的形状）。响应面此前没有任何边界。

**改动**（`plugins/http_plugin.py::_request`）：
- 新增 `MAX_RESPONSE_BYTES = 1 MiB` 与 `_cap_body`；
- 成功路径与 HTTPError 路径（4xx/5xx 也是响应）都走截断+诚实标记
  `...[响应已截断：超过 1048576 字节上限，仅保留首段]`；
- 小响应逐字节不变（既有判据全绿）；status/headers 不变。

**测试**（`tests/test_http_response_cap.py` 3 条，RED→GREEN，变异自证）：
小响应字节不变；1 MiB+ 响应被截断且带标记；status/headers 照常携带。
变异自证：body 回退直解 → 1 条上限判据红（原样返回）；恢复后零残留。

全量：`1788 → 1791 passed, 2 skipped`。

## 0.2.150