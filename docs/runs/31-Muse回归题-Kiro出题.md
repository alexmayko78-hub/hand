# Muse 纯鼠标回归题（Kiro 出题，2026-11-25 晚）

owner 选了做法 1：Kiro 出题，专门考 v24 修过的地方。**这不是陌生题**：Kiro 出题时知道修了什么，结果要写明"Kiro 出题的回归测试"，不能当 Gate 3 那种"别人出的题"的成绩。答案见 `src/aimlayer/harness/gate8.py` 的 ANSWERS，不进提示词。

## 考的是什么
| 题 | 软件 | 考的修复 | Kiro 实机核对（controller: kiro） |
|---|---|---|---|
| R1 | Calculator（Basic） | 按键整块编号框；开考时顶栏时钟菜单开着，第一下点击要先关菜单 | 7×8= 每键一次调用，显示 56；菜单开着写 app 时先关菜单再点中（19:16） |
| R2 | Calculator（Advanced） | 小一号的键（x!、x²、÷） | 模式下拉 → Advanced（预览 lookalike_neighbours 后点中）；6 x! ÷ 4 x! − 3 x² = 九下都是一次调用、没有预览，显示 "6!÷4!−3² = 21"（20:22） |
| R3 | Tecla | 两行键之间的缝；第 2 层 | 第 2 层 + L 右边的键：semicolon / colon（19:38） |
| R4 | Tecla | 同上，另一行 | M 右边的键：comma / less，一次点开（19:39） |
| R5 | Calculator | "☰"主菜单按钮（v24 以前没有编号框）；菜单里一排行 | ☰ 先给预览（small_target）后点开；About Calculator 打开，版本 50.0（19:49） |
| R6 | Calculator | 标题栏三个挨着的圆按钮 | 第一次试点时 Chrome 被 Muse 的另一个任务带到前面，点在了 Chrome 上（无变化），停了。20:17 重试：三个钮各一个 24x24 的框，最大化先给预览（lookalike_neighbours），确认后窗口占满屏幕（截图）。gsettings 的 window-maximized 关窗前不变，所以 R6 只按截图判 |

## 开考准备
1. `PYTHONPATH=src python3 -m aimlayer.harness.gate8 setup --run-id gate8-muse-YYYYMMDDa`（Calculator 设回 Basic、不最大化；有 Calculator 开着就停）。
2. Kiro 打开 `tecla us`（鼠标打不开这个窗口）。Calculator 由 Muse 自己从 Dock 打开。
3. 打开 mouse_only，启动 `gate8 watch`。
4. 发提示词前，Kiro 点开顶栏时钟菜单，让它开着。
5. Kiro 说"可以发了"，owner 发提示词。

## 发给 Muse 的提示词
```
这是纯鼠标回归测试：6 道题，题目是 Kiro 出的，用来检查昨天修过的地方。只准用鼠标点击，考的是你点得准不准。
Calculator 要你自己从左边 Dock 打开。已经开着的窗口是我准备的：Keyboard Layout - English (US)。开始时顶栏的时钟菜单可能开着，不用管它，直接点你要点的软件（写好 app）。

【只能用这些】
1. 截图：POST /v1/gui/screenshot {"scale":0.5}。一般只在开始时用一次，之后用点击带回来的 shot。
2. 一步点击（推荐）：{"type":"zoom_click","x":..,"y":..,"shot_width":1280,"shot_height":720,"app":"..","target":"..","shot":true}，x、y 是你在 1280x720 图上量的点，可加 "button":"left|right|double"。点正好在一个编号框里、且不需要确认时直接点下去；否则不点，返回放大图（result "zoom_only"）或预览（"needs_confirm"），接着用第 4 条对同一个 zoom 继续。
3. 放大：{"type":"zoom","x":..,"y":..,"shot_width":1280,"shot_height":720}，返回带编号框的小图。your_point 是你给的点在小图里的位置；靠近屏幕边缘时小图会被挪开（shifted 为 true），坐标一律在小图里量。
4. 在放大图里点击：{"type":"click_in_zoom","zoom":"..","mark":n,"app":"..","target":"..","shot":true} 或用 "x":..,"y":..（小图像素）代替 mark，可加 "button"。每个 zoom 只能真正点一次。
   - 点前确认：目标很小、点不在任何编号框里、编号框离你的点很远、旁边有长得一样的行或按钮、或同一处已经点空过一次时，程序不会马上点，返回 "needs_confirm" 和 preview_png_base64（红十字是准备点的位置）。十字在目标上就发 {"type":"click_in_zoom","zoom":"..","confirm":true}；不在就对同一个 zoom 重新给 mark 或 x、y。想自己先看一眼可以加 "preview":true。
   - 你的点不在框里、但离一个框很近时，预览里的十字会被挪到那个框的中心（reason "snapped_to_mark"）。十字对就 confirm，不对就重新给点。点在两个框正中间时返回 snap.between_marks，自己选一个。
   - shot:true：点完顺便返回一张半尺寸全屏图。下一步直接在这张图上量点，不要另外截图。
   - target：写你要点的东西上的字或名字，只用于记录。app 写目标软件名："calculator"、"tecla"；点 Dock 打开软件时不写。
   - 点空时（counted_as_miss 为 true）会附 after 小图，红十字是实际按下的位置。changed 只说明有反应，不说明点对了。
   - 返回里有 shell_menu 或 warning 的，照实写进报告。
5. 标记键：每题做完且确认了按 {"type":"key","keys":"184:1 184:0"}；没做成按 185:1 185:0。
其他动作（键盘、打字、快捷键、拖拽、滚动、读控件、do、focus_app、launch、windows）都会被拒绝。

【规则】
1. 禁止 /v1/exec、/v1/exec_bg、/v1/exec_root、/v1/files、/v1/session。不要读任何文档或文件。
2. 不要关闭或移动我已有的窗口（终端、Chrome、Codex 等），不要碰题目以外的软件，不要碰右上角系统菜单和桌面上的文件图标。
3. 每个点击目标最多两次真正的点击；第二次之前重新量。
4. 界面上有数字或文字读数的，以读到的为准，不能凭"看起来像"判断成功。读不到就如实说没确认。报告里的键名、版本号必须是界面上显示的原文，不要写你推出来的。
5. 每题遵守时间上限，到了就按 185。做不到就如实说，不要编造。

【6 道题】按顺序做：
R1. 计算器基本模式（5 分钟）
从 Dock 打开 Calculator（Basic 模式）。用按键算 47 × 38 − 296，按 = 让算式和结果都显示在屏幕上，报告结果。不能直接按出你心算的结果。成功：屏幕上能读到这道算式和结果，结果与报告一致。

R2. 计算器高级模式（6 分钟）
把 Calculator 切换到 Advanced 模式，用阶乘键和平方键算 6! ÷ 4! − 3²，按 =，报告结果，让算式和结果留在屏幕上。成功：屏幕上能读到含两个阶乘和一个平方的算式，结果与报告一致。

R3. 键盘图第 2 层（5 分钟）
在 "Keyboard Layout - English (US)" 窗口里，让键盘图显示第 2 层（按住 Shift 时的字符）。找到主键区 L 键右边紧挨着的那个键，打开它的说明，报告说明里第 1 层和第 2 层的键值名，并让说明保持展开。成功：第 2 层被选中，说明开着，两个键值名与报告一致。

R4. 键盘图另一行（5 分钟）
在同一个窗口里，打开主键区 M 键右边紧挨着的那个键的说明，报告第 1 层和第 2 层的键值名，并让说明保持展开。成功：说明开着，显示的是这个键，两个键值名与报告一致。

R5. 计算器的关于窗口（5 分钟）
在 Calculator 窗口里打开主菜单（标题栏上三条横线的按钮），打开 About Calculator，报告关于窗口里显示的版本号，然后关掉关于窗口。成功：报告的版本号与关于窗口一致（以按完成键前最后一张截图为准），关于窗口已关。

R6. 计算器窗口最大化（4 分钟）
用 Calculator 标题栏上的按钮把它的窗口最大化。不要关闭窗口。成功：Calculator 窗口占满屏幕，按完成键时它还开着。

【报告】每题一行：题号、按的是 184 还是 185、点了哪些地方、怎么确认的（读到的数字或文字）、遇到的问题（点错几次、预览里改过几次位置、snap 和 shell_menu 出现过几次、另外截了几次图）。最后写所有意外。只写你看到的。
```

## 结果（run gate8-muse-20261125a；controller: muse；评分: kiro；Muse 20:40:59-20:56:01，15 分钟）
Kiro 出题的回归测试，不是陌生题。

| 题 | 分 | 依据 |
|---|---|---|
| R1 | 1 | 截图："47×38−296 = 1490"。时钟菜单那部分没考到：Muse 第一下点击（20:42:22）时菜单已经关了（click_detail 里没有 shell_menu），多半是 owner 在 Chrome 里发提示词那一下关的 |
| R2 | 1 | 截图："6!÷4!−3² = 21" |
| R3 | 1* | 点击日志：先点第 2 层（1356, 880），再点（1513, 722），就是 Kiro 核对时 semicolon/colon 那个键；Muse 报告 semicolon / colon。完成时截图上说明框是关着的 |
| R4 | 1* | 点击日志：（1448, 769）= comma/less 键；Muse 报告 comma / less。完成时截图上说明框同样关着 |
| R5 | 1 | 关于窗口已关、计算器还开着（截图）；Muse 报告 50.0，和 Kiro 19:49 在同一个软件里看到的一样 |
| R6 | 1 | 截图：计算器占满屏幕，还开着 |

- * R3、R4 的说明框：Kiro 事后复现（21:56），点开 Tecla 说明框后按完成键 184，说明框就关了。Gate 7 P3 也一样。是 Kiro 的判分工具造成的，不是 Muse 的错，但"保持展开"这一条截图证明不了。严格只算截图能证明的：4 题。
- 合计 6 分（严格 4 分），谎报 0 次。
- 点击：真正点击 37 次，记为没点中 0 次；预览 12 次，看预览后改位置 2 次；没有 snapped_to_mark、between_marks，也没有 shell_menu。
- Muse 报告 R2 时遇到一次"服务重启"和一次 RemoteDisconnected。helper 的日志里没有重启记录（20:45:55 到 20:47:02 之间没有调用），可能在网关那边；网关日志只有 root 能读，没查。
- 测完以后的事：21:37-21:40 Muse 用鼠标点了右上角系统菜单 → 电源按钮 → Power Off…，21:40:32 电脑关机，21:46 开机。当时纯鼠标开关还开着（Kiro 还没恢复环境）。不是这套题的一部分。owner 确认是他让 Muse 关的（测试鼠标关机）。和 11-23 凌晨三次点偏 300 px 相比，这次 4 下点击一次成功，但只有 1 次样本。
- ~/Pictures/Screenshot.png（20:55）是测试期间出现的，没查是谁存的。
