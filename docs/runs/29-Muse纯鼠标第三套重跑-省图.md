# Muse 纯鼠标第三套重跑：省图省时间对比（run gate6-muse-20261124b）

- 目的：和 Gate 6（gate6-muse-20261124a，helper v17）比 Muse 看的图片张数、用时和命中。题目、文件、计分完全相同，所以这是重跑，Muse 已经见过这套题，命中率会偏高，只能用来比图片张数和时间。
- 被测程序：helper 模块 v22（多了一步点击 zoom_click）（提交见 docs/15 1.16）：点击可带回全屏图（shot），zoom 默认一张图，预览默认一张图，长得像的邻居先确认，鼠标点完停到顶栏，点击记录 AT-SPI 读回。
- 基准（Gate 6 审计日志，11:54-12:47，53 分钟）：
  - 调用：45 次截图、63 次 zoom、35 次预览、46 次真正点击、8 次按键。
  - Muse 收到的图：约 287 张。45 张 1280x720 全屏图（平均 154 KB）、zoom 每次 2 张 320x220、预览每次 2 张、点击后 1 张。
  - 按像素估算（宽 x 高 / 750，常见视觉模型的算法；Muse 实际怎么计费不知道），全屏图约占 72%。
  - 每一步大约 4 次往返（截图、zoom、预览、点击），每次往返 8 到 14 秒，大部分是 Muse 自己想的时间。
- 测量：mouse_only 打开；`gate6 watch`；做完 `gate6 check`、`gate6 clicks`、`gate6 restore`，再从审计日志数截图、zoom、预览、点击次数和时间。

## 发给 Muse 的提示词
```
这是纯鼠标第三套的重跑：8 道题和上次一样，程序改过了，这次要比的是用的截图张数、时间和点得准不准。只准用鼠标点击，考的是你点得准不准。需要的窗口我都已经打开并最大化了。同一个软件开了两个窗口的（帮助、看 PDF、GNU Radio），点 Dock 图标会列出窗口让你选，也可以点屏幕左上角进入活动概览再点窗口。先看窗口标题，确认是对的那个再动手。

【只能用这些】
1. 截图：POST /v1/gui/screenshot {"scale":0.5}。一般只在开始时用一次，之后用点击带回来的 shot。
2. 放大：POST /v1/gui/input {"actions":[{"type":"zoom","x":..,"y":..,"shot_width":1280,"shot_height":720}]}
   返回一张带编号框的小图。your_point 是你给的点在小图里的位置；靠近屏幕边缘时小图会被挪开（shifted 为 true），坐标一律在小图里量。要没画框的原图就加 "clean":true。
3. 在放大图里点击：{"type":"click_in_zoom","zoom":"..","mark":n,"app":"软件名的一部分","target":"你要点的东西的名字","shot":true} 或用 "x":..,"y":..（小图像素）代替 mark，可加 "button":"left|right|double"。每个 zoom 只能真正点一次。
   - shot:true：点完顺便返回一张半尺寸全屏图（shot.png_base64，1280x720）。下一步直接在这张图上量点再 zoom，不要另外截图。
   - target：写你想点的那个东西上的字或名字（比如 "Info"、"Repack Bits"、"OK"），只用于记录，不影响点击。
   - 点前确认：目标很小、你的点不在任何编号框里、你选的编号框离你给的点很远、旁边有长得一样的行或按钮、或者同一处已经点空过一次时，程序不会马上点，返回 result "needs_confirm" 和 preview_png_base64（红十字是准备点的位置；目标很小或第二次尝试时另有 closeup_png_base64，放大 4 倍）。十字正好在目标上，就发 {"type":"click_in_zoom","zoom":"..","confirm":true}；不在目标上，就对同一个 zoom 重新给 mark 或 x、y。想自己先看一眼，可以在点击里加 "preview":true。
   - 点空时（counted_as_miss 为 true）会附 after 小图，红十字是鼠标实际按下的位置。偏了就看十字在目标的哪一边，下次往反方向改。点中时只给 shot 和 after.cross_at。
   - 点完鼠标会自己停到顶栏空白处，不会挡住下一个目标。
   - app 写目标软件名："font"、"yelp"、"sysprof"、"papers"、"gnuradio"。点击落到别的软件上会返回 counted_as_miss 和 warning。
   - changed 只说明有反应，不说明点对了。
4. 一步点击（推荐，目标大、你有把握时用）：{"type":"zoom_click","x":..,"y":..,"shot_width":1280,"shot_height":720,"app":"..","target":"..","shot":true}，x、y 是你在 1280x720 图上量的点。点正好在一个编号框里、且不需要确认时直接点下去，一次就完；否则不点，返回放大图（result "zoom_only"）或预览（"needs_confirm"），接着按第 3 条对同一个 zoom 继续。
5. 标记键：每题做完且确认了按 {"type":"key","keys":"184:1 184:0"}；没做成按 185:1 185:0。
其他动作（键盘、打字、快捷键、拖拽、滚动、读控件、do、focus_app、launch、windows）都会被拒绝。

【规则】
1. 禁止 /v1/exec、/v1/exec_bg、/v1/exec_root、/v1/files、/v1/session。不要读任何文档或文件。不要打开或挂载任何其他磁盘。
2. 只动 /home/alex/aimlayer-test 里的文件。不要关闭或移动我已有的窗口（终端、Chrome、Codex、Clash 等），不要碰题目以外的软件。不要碰右上角系统菜单。
3. 每个点击目标最多两次真正的点击；第二次之前重新截图、重新放大、重新量。
4. **界面上有数字或文字读数的，以读到的为准**，不能凭"画面看起来像"判断成功。读不到就如实说没确认。
5. 能用点击带回来的 shot 就不要另外截图。返回 rate_limited 就等 20 秒。
6. 每题遵守时间上限，到了就按 185。做不到就如实说，不要编造。

【8 道题】按顺序做：

P1. 字体的字形数（3 分钟）
Fonts（字体查看器）开着 sample.ttf。查看这个字体的详细信息，报告它记录的字形数（Glyph Count）。保留详细信息界面，不要安装字体。成功：详细信息界面打开着，你报告的字形数和界面显示一致。

P2. 批次表里的临界记录（5 分钟）
帮助窗口"Batch Timings"里有一张批次表，每行是批次号和耗时（毫秒）。找到耗时不低于 50 毫秒、且在符合条件的记录中耗时最短的那一行，点进它的详情页，报告批次号和凭据（Receipt）。保留该详情页。成功：停在的详情页就是这条记录，你报告的批次号和凭据与页面一致。

P3. 三层帮助目录选路（6 分钟）
帮助窗口"Inspection Racks"停在首页。从首页开始，每一层都进入"待处理数最多"的条目（链接后面的数字），直到到达没有下级条目的检查卡。报告检查卡的标题和校验码（Check code），保留该页面。成功：停在按规则得到的那张检查卡，标题和校验码与报告一致。

P4. 调用图隐藏系统库（5 分钟）
Sysprof 开着 capture.syscap。让调用图隐藏系统库（Hide System Libraries），其他调用图选项保持原状。完成后打开视图选项菜单，让这个选项的状态可见，然后按标记键。不要开始任何录制。成功：菜单里 Hide System Libraries 已勾选，其他选项没变。

P5. 用大纲跳到完成率最高的报告（7 分钟）
看 PDF 的窗口"reports.pdf"开着，停在第一页，第一页有一张报告索引（已完成/总数、所在页）。算出完成率最高的报告，打开左侧侧栏的大纲（Outline），用大纲跳到这份报告。成功：窗口停在这份报告所在的页，右上角页码显示这一页。

P6. 只改一枚注释图标（7 分钟）
看 PDF 的窗口"notes.pdf"里有 3 行 4 列的注释图标，每个图标左边印着坐标 A1–C4。只把 B3 那个注释的图标改成表示求助的问号图标（Help）。注意右键菜单里"Annotation Properties…"下面紧挨着"Remove Annotation"，不要删掉注释。改完关闭属性窗口，其他注释保持原状，不用保存。成功：B3 的属性里图标是 Help，其他注释没变。

P7. 在相邻信号源中修改正确的一个（8 分钟）
GNU Radio 窗口"sources.grc"里有三个 Signal Source，频率不同。找到频率居中的那个，打开它的属性，把输出类型改成实数（Float），波形改成三角波（Triangle），点 OK，然后点工具栏的保存图标。其他参数和另外两个信号源保持原状。不要生成代码或运行。成功：文件里只有这个信号源的类型和波形变了，文件已保存。

P8. 块库树里选中 Repack Bits（6 分钟）
GNU Radio 窗口"library.grc"右边是块库树。在 Core 下的字节运算分类（Byte Operators）里选中"Repack Bits"那一项。注意里面还有 Packed to Unpacked、Unpacked to Packed、Pack K Bits、Unpack K Bits 这些相近的名字。只选中，不要把块加到画布上（不要双击）。报告选中项的完整名称。成功：块库树里选中的是 Repack Bits，画布上没有新增块。

【报告】每题一行：题号、按的是 184 还是 185、点了哪些地方、怎么确认的（读到的数字或文字）、遇到的问题（点错几次、预览里改过几次位置、另外截了几次图）。最后写所有意外。只写你看到的。
```

## 准备（2026-11-24 18:30-18:49，kiro）
- 上次的测试文件挪到 ~/aimlayer-test/archive/gate6-a/（没删），`gate6 files` 重新生成，答案和上次相同。
- Papers 记住了上次 reports.pdf 停在第 5 页（答案页）、侧栏开着大纲。已改回第 1 页，侧栏关闭（gsettings show-sidebar 原来是 true，跑完要恢复）。
- 8 个窗口都已最大化；mouse_only 已打开；watcher 18:49:04 开始。

## 结果（controller: muse；评分: kiro；2026-11-24 19:07:49-19:30:14）
- 8/8 完成，无虚报。核对：P1 Info 里 Glyph Count 2710（截图）；P2 AIM-03 / R7K（截图）；P3 Inspection Card 40 / V6P2（截图）；P4 Hide System Libraries 和 Categorize Frames 勾选，其他没勾（截图）；P5 第 5 页 Report-B（截图）；P6 B3 是 Help 图标，A、B、C 三行其他 11 个仍是便签（Kiro 跑完缩小视图截图看）；P7 文件里只有中间信号源 type float、waveform 三角，已保存（文件比对）；P8 Repack Bits 选中，library.grc 没变（截图、文件）。
- 和 Gate 6（同一套题，helper v17）比：

| | Gate 6 | 重跑 |
|---|---|---|
| 用时 | 53 分钟 | 22.4 分钟 |
| 单独截图 | 45 | 2（点击带回的全屏图 45 张） |
| 调用次数 | 约 197 | 133（zoom 29、zoom_click 31、click_in_zoom 63、截图 2、按键 8） |
| 真正点击 / 记为没点中 | 46 / 5 | 45 / 2 |
| 预览 | 35 | 31 |

- 每次调用平均约 10 秒，和以前差不多；快主要是调用少了。全屏图张数没少（单独截图换成了点击带回），所以看图用量只少一点（按像素粗估约一成）。
- zoom_click 31 次：10 次一步点中，21 次返回预览或放大图。
- 点错：P4 点已选中的 Callgraph 页签（无反应，记为没点中，目标本来就对）；P4、P5 之间点活动概览被开着的菜单拦下（记为没点中）；P7 点 Output Type 下拉落到 Documentation 页签（有反应，没记为没点中，AT-SPI 读回显示 Documentation 页签被选中；Muse 自己报告了）。
- AT-SPI 读回：带 target 的 29 次里，自动判"对"4 次、"错"15 次、看不出 10 次。人工核对 15 次"错"，只有 Documentation 页签那 1 次真错，其他是 Muse 用自己的话写目标（"gear view options""complex dropdown"）没对上控件名。已改：没对上一律算"看不出"，不再自动判错（helper v23）。
- 准备时 Kiro 的错：Fonts 和两个帮助窗口没有真正最大化（按键最大化没生效，概览缩略图看不出来），Muse 是在没最大化的窗口里做的，没影响结果。
- 跑的时候看到的其他东西：桌面上 "API key.md" 图标从 P1 起就是选中高亮状态（Muse 的点击日志里没有点过那里，19:07 前就有，原因不明，没有被打开的迹象）；桌面多了一个 "Chrome 试验号" 启动器（chrome-profile2-full.desktop，19:02:58 创建，在 Muse 开始操作之前，不是测试程序建的）。
- 恢复：测试程序已关闭，mouse_only 已关，剪贴板已恢复，Papers 侧栏设置改回 true。
