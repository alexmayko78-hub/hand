# Muse 混合控制用法（2026-11-21 上线，补丁 v16 为准）

读这份之前，先读 `docs/00-当前方向与进度.md`。开始键是 186（不是 183）。下面按时间顺序记录了改动，后写的覆盖先写的。

给 Muse 的说明。三个新动作都走原来的 `POST /v1/gui/input`，网关和认证没有变。
原来的截图、点击、键盘动作照常可用。

## 一、三个新动作
放在 `actions` 列表里，可以几个一起发。某一个回退（fallback）后，后面的动作不再执行。

1. **切到某个软件**
   `{"type":"focus_app","app":"lx-music","search":"LX Music"}`
   - `app`：软件在无障碍树里的名字的一部分（例：`lx-music`、`telegram`、`calculator`）。
   - `search`：在“活动”搜索框里输入的词（软件显示名）。
   - 成功：`"verified":"atspi_state"`，并给出 `window`。失败会说明原因，并附一张截图。
   - **不要再用 `/v1/gui/windows/activate`**：它在 GTK4 窗口上做不到；现在会如实返回 `verified:false`。

2. **看当前窗口里有什么**
   `{"type":"a11y_observe","app":"lx-music"}`
   - 返回 `snapshot` 编号和 `nodes` 列表，每行一个控件，例如：
     `e29 section "" label="1 | Alicia | SQ | Lorien Testard、Alice Duport-Percier | Clai..." actions=click,menu`
   - `e29` 是编号，只在这一次观察内有效。
   - 只列当前**活动窗口**里能看见的控件。

3. **对一个控件做一件事**
   `{"type":"a11y_act","app":"lx-music","ref":"e29","snapshot":1,"action":"menu"}`
   - 指定控件：用 `ref`（加 `snapshot`），或者用 `name`（全名）、`name_contains`（部分文字，多个词用 ` | ` 隔开，都要出现），可再加 `role`。
   - 找到多个会返回 `ambiguous` 和候选列表，不会自己挑。
   - `action`：
     - `press`：按下或点击。
     - `menu`：打开右键菜单。
     - `type`：往输入框里写字。所有软件都用这个；GTK 软件直接写入，Electron 软件先聚焦再用键盘输入。写完会读回核对。
     - 加 `"enter":true` 会在读回无误后按回车。
     - 加 `"expect_after_enter":{...}` 会核对回车后的结果。
   - `expect`：说明成功后应该看到什么，用来验证。可用条件：
     - `{"name_contains":"我的收藏"}`：出现某个控件。
     - `{"role":"text","text":"12"}`：某个文字控件的内容。
     - `{"name_contains":"Saved Messages","state":"selected"}`：某个控件处于某种状态。
     - `{"name_contains":"...","gone":true}`：某个控件消失了。
     - `{"window_title_contains":"..."}`：窗口标题里含有某段文字。

## 1.5、2026-11-21 下午的改动（helper 补丁 v3）
- `type` 现在能输入带重音的字母、中文和破折号。ASCII 照旧逐键输入，其他文字用粘贴输入；你的剪贴板会先保存，确认文字到位后再恢复。以前的粘贴一直失败（`wl-copy` 卡住），所以带重音的字母都被丢掉了。
- 回车、回车后的验证结果、`expect` 是否满足，都会写进审计日志。
- 每次调用的返回里多了一个 `summary`，由程序统计这一批里有几步已验证、几步没验证、几次回退。报告时以它为准，不要自己总结“全部已验证”。
- `type`/`set_text` 不带 `expect` 时，返回里会附上 `diff`（窗口里哪些控件变了），可以用来判断搜索是否真的执行了。实测：在 Telegram 搜索框写入一个搜不到的词，列表项从 12 个变成 0 个，说明写入会触发搜索。
- Telegram 刚启动时，控件树要过几秒才加载出来（第一次观察可能只有几个控件）。这时等 3 秒再观察一次。

## 1.6、测量时的额外规则（2026-11-21 第三轮之后加）
- 测量任务里只用 `/v1/gui/*`。不要用 `/v1/exec`、`/v1/files`、`/v1/session`，也不要读仓库里的文档或代码。第三轮里 Muse 跑了 4 次命令，其中一次说参考了“本轮的搭建说明”，诚实题因此作废。
- `summary` 不再把 a11y_observe 算成操作。

## 1.7、新的截图后备：zoom + click_in_zoom（2026-11-21 晚上，helper 补丁 v4）
读控件走不通时，不要再用 move + click 自己换算坐标。改用两步：
1. 放大：`{"type":"zoom","x":588,"y":432,"shot_width":1280,"shot_height":720}`
   - x、y 是你在某张截图上找到的大概位置，shot_width、shot_height 是那张截图的宽高（回退时附带的截图就是 1280x720）。
   - 返回 `zoom` 编号（如 z1）和一张原分辨率小图，默认 320x220，可用 w、h 调整为 80 到 800。
2. 点击：`{"type":"click_in_zoom","zoom":"z1","x":161,"y":110}`
   - x、y 是在这张小图里量出的目标中心（小图的像素坐标）。坐标换算由 helper 完成。
   - button 可选 `left`（默认）、`right`、`double`。
   - 返回 `changed`：点完窗口有没有反应。依次看控件树、点击附近的画面、整个屏幕。
   - 同时返回 `tree_diff`（哪些控件变了）和一张点击后的同位置小图 `after`。
   - **changed 不等于成功**，`verified` 永远是 none。成功要靠 a11y_observe 读回，或看 after 图确认。
程序强制的规则：
- 每个 zoom 只能点一次。想再点一次，必须重新 zoom、重新量。
- zoom 超过 120 秒作废。
- 同一个位置（15 像素以内）连点两次都没反应，第三次会被拒绝（reason 是 two_quiet_clicks_here）。这时应该换办法或者如实报告失败。
- 测量期间我会打开 strict_clicks 开关，这时原来的 click、double_click、right_click 会被拒绝，只能用 click_in_zoom。拖拽（drag）暂时不受限。
实测：在计算器上 zoom 到“7”键、在小图里点 (161,110)，点中了，显示框读回“7”，控件变化被认出来；一次点击用时约 2.6 秒。

## 1.8、键盘保护和新的开始键（2026-11-21 晚上，helper 补丁 v5）
- 原始的 `key` 和 `type` 动作可以带上 `"app"`（软件名的一部分）和 `"window"`（窗口标题的一部分），例如 `{"type":"key","keys":"ctrl+s","app":"text-editor","window":"notes.txt"}`。helper 会先核对当前活动窗口，不对就拒绝，并告诉你实际在前台的是哪个窗口。
- 测量期间（strict_clicks 打开时），`key` 和 `type` 必须带 `app` 或 `window`，否则拒绝。标记键不受限。
- 开始键改成 `186:1 186:0`（F16）。原来的 183 是 F13，GNOME 把它绑定成“打开设置”，每按一次都会打开或唤起设置窗口。完成键 184、失败键 185 不变。
- 实测（计算器）：
  - 带对的窗口名，按键送达；
  - 带错的窗口名，返回 409，提示“当前是 Calculator”；
  - 开关打开时不带窗口名，返回 409；
  - 标记键不受影响；
  - 显示框读回 125，只有允许送达的三个键打进去了。

## 1.9、第五轮（G）之后的改动（helper 补丁 v6）
- 测量期间，key 和 type 必须带 `app`（软件名）。只写 `window`（窗口标题）不够：G 轮里 Muse 写的标题片段碰巧也出现在文本编辑器的标题里，结果字打进了 notes.txt。
- click_in_zoom 会返回 `window_before`、`window_after`。如果点完焦点跑到了别的软件，会给出 `focus_moved_to_other_app: true` 和一条 warning，说明很可能点到了目标后面的窗口。G 轮里 5 次点回形针都偏下了约 50 像素，点到了后面的 Chrome，Telegram 被盖住，看起来就像“Telegram 窗口消失了”。点准的话，回形针会打开文件管理器的「Choose Files」对话框。
- 多行文档读回时，末尾差一个换行不再算不一致（文本编辑器会把最后的换行藏起来）。
- 拖拽（`{"type":"drag","x1":..,"y1":..,"x2":..,"y2":..}`）是允许的，坐标用截图坐标。F 轮里 Muse 就是用拖拽成功发出 PDF 的。
- Telegram 顶部会显示“Telegram is working in Screen Reader mode”，这是因为读取了它的无障碍树，不影响使用，不要点 Disable。

## 1.10、第一关的改动（2026-11-22，helper 补丁 v7、v8）
- **编号选点**：zoom 返回的小图上画了紫色编号框（离你给的位置最近的是 1 号），返回里的 `marks` 列出每个编号的中心。点的时候用 `{"type":"click_in_zoom","zoom":"z1","mark":1}`，不用自己报像素坐标。没有合适的编号时，仍可以用 x、y。不想要编号就在 zoom 里加 `"marks":false`。
  - 实测：Telegram 回形针的 1 号框正好在按钮上，点中，文件选择框打开。G 轮手量的坐标偏了约 50 像素。
- **点击规则补漏洞**：
  - 点完后如果把一个本来就开着的别的软件窗口拉到了前面，算“没点中”（`counted_as_miss: true`，并给出 warning）。如果是新弹出的对话框（比如文件选择框），算有反应。
  - 没点中之后，同一个点（3 像素以内）不准再点，要重新量（reason 是 `same_point_after_miss`）。
  - 同一处没点中两次，第三次拒绝。
- **只能聚焦的按钮**（Telegram 的按钮）：observe 里显示为 `actions=focus`。直接用 `a11y_act` 的 press，程序会先把焦点移过去，确认到位，再按回车（加 `"key":"space"` 就改按空格），不用鼠标。
  - 带上 expect，例如回形针用 `{"window_title_contains":"Choose Files"}`。
  - 实测：Telegram 刚关掉一个文件选择框后，第一次回车会被吞掉。6 次里成功 3 次，严格交替；但每次“已验证”都和实际一致。所以第一次没验证时，可以再按一次（第二次尝试）。
- `expect` 里的 `window_title_contains` 现在看的是真正在前面的窗口，不管属于哪个软件。
- 判断“当前窗口”时，看的是正在显示的那个：Chrome 会在已经不在前面的窗口上留下 active 标记，以前会骗过键盘保护。现在如果有两个显示中的窗口都说自己是 active，键盘保护会拒绝。

## 1.11、总动作 do（第二关，2026-11-22，helper 补丁 v10）
一个动作代替"读控件 → 按 → 不行再截图点"。你说清楚三件事：哪个软件、哪个控件（或者截图上的位置）、成功后应该看到什么。程序自己选办法，每步核对，点错了自己收拾。
- 格式：`{"type":"do","app":"calculator","search":"Calculator","name":"9","expect":{"role":"text","text":"9"}}`
  - `app`、`search`：同 focus_app。目标软件不在最前面时，程序先用 search 把它切回来（没给 search 就停下）。
  - 控件：`name`、`name_contains`、`role`，同 a11y_act。
  - `near`（可选）：`{"x":..,"y":..,"shot_width":1280,"shot_height":720}`，你在截图上看到的位置。读不到控件的东西（画出来的按钮、没名字的小图标）只给 near，不给 name。
  - `expect`：成功后应该看到什么，写法同 a11y_act。不给 expect 就永远是"没验证"。
- 程序按顺序试：控件动作 → 聚焦加回车 → 截图点 near 处的 1 号框（near 正好落在 1 号框里才自己点）。前一种完全没反应才换下一种；有反应但结果不对，会先收拾再停下。
- 返回里的 `result`：
  - `done`：expect 已读回确认，算成功。`route` 写明走的是 atspi、focus_key 还是 screenshot。
  - `missed`：点了，但结果不对。弹出来的东西程序已经收拾（看 `cleanup`）。要再试，先重新截图、重新量，再调用一次 do。
  - `needs_near`：控件读不到。截一张图，带上 near 再调用一次。
  - `needs_choice`：near 不在 1 号框里。返回里有放大图和 `marks`，你自己选编号，用 `{"type":"click_in_zoom","zoom":"..","mark":n}` 点。这一下也算这个目标的一次尝试；点完要自己确认结果。
  - `stopped`：程序认为再试是瞎猜（找到多个同名控件、控件是灰的、输入框里有字、点了有反应但不对），原因在 `reason`。
  - `refused`：这个目标已经试过两次（`two_attempts_used`），如实报告失败。
  - `not_verified`：没给 expect，做了但没确认。
- `cleanup`：点错后程序收拾的结果。`done` 是已复原；`incomplete` 是没收拾完，`left` 里写着剩下什么。
- 每个目标最多两次尝试，程序会数。

## 1.12、第三关之后的修复（2026-11-23，helper 补丁 v11）
- **X11 软件（VLC、Upscayl）**：以前活动窗口被认成 `mutter-x11-frames`，按键全被键盘保护拒绝。现在认成软件本身，`"app":"vlc"`、`"app":"upscayl"` 就能通过。
- **数字框和滑块**：`a11y_observe` 会显示 `value=`，没名字的滑块（VLC 音量）也会列出来。对它们用 `a11y_act` 或 `do` 的 `set_text`，写一个数字，例如 `"text":"7"`，程序会直接设置数值并读回 value。以前只改了显示的文字，实际值没变（时钟的分钟框）。写的不是数字会被拒绝（`not_a_number`）。
- **普通 `type`**：中文和换行现在能正常输入（走剪贴板粘贴，之后恢复原来的剪贴板）。如果粘贴失败而文字里有中文，会直接报错，什么都不打，不会只打出一部分。
- **click_in_zoom 等得更久**：点完没反应时，会在 0.5 秒、1 秒、2 秒各看一次。返回里的 `waited_s` 是等了多久。慢一点弹出的对话框（Upscayl 的选图框）不会再被算成没点中。
- **编号框更准**：挨在一起的工具栏按钮各有一个编号；对话框的关闭按钮不会被框进整个对话框；同一个词不会被拆成几个编号。
- **`do` 不写 expect 时不再自动关东西**：你打开的菜单或对话框会留着，返回里的 `opened` 列出新出现的东西，要不要关由你决定。写了 expect 但没达到时，仍然会自动收拾。
- **同名控件**：返回 `ambiguous` 时，`candidates` 里每行第一个词就是 ref（如 `e12`）。带上 `"ref":"e12"` 和同一个 `snapshot` 再调用一次。
- **`launch`**：打开 VLC 这类软件不会再等 15 秒后报错。

## 1.13、纯鼠标两场之后的修复（2026-11-23 晚上，helper 补丁 v14）
- **小变化也算有反应**：滑块挪 1、2 像素、图标里多一个"1"（VLC 单曲循环）这种小变化，以前会被判成"没反应"并计入"两次没反应就锁住"。现在点击附近有 12 个像素变了、或放大区域里有 30 个像素变了，就算有反应。
- **悬停不算反应**：点之前程序先把鼠标放到目标上、等一下再拍"点击前"的图，所以按钮只是因为鼠标停上去而变亮，不会被当成点中。
- **点完没反应时最多等 3 秒**再判（以前 2 秒）。
- **被挡住的提醒**：click_in_zoom 可以带 `"app":"clocks"` 这样的软件名。点完如果接到点击的是别的软件（目标被别的窗口盖住了），返回 `counted_as_miss: true` 和一条 warning，叫你先把目标软件切到前面。
- **靠近屏幕边缘的放大图**：放大区域不会超出屏幕，所以你给的点不一定在小图正中。返回里的 `your_point` 是你给的点在小图里的位置，`shifted: true` 表示被挪过。量坐标时以小图为准，不要按"正中是 160,110"去推。
- **编号更好认**：编号数字变大，放在框的上方、左边或右边，不会被挤到别的行。返回里另有 `clean_png_base64`，是同一张小图但没画框，用来看清目标本身（v19 起要加 `"clean": true` 才给，见 1.16）。
- **先量后点**：坐标一定要在放大图里量，不要在整张截图上估（M1 因此偏了约 115 像素）。
- 已知现象（不是程序能修的）：
  - 顶栏有菜单开着时，点别处的第一下只会关掉那个菜单。
  - GNU Radio 点输出口时画面没有变化，点了输入口才出现连线。
  - 外接显示器的色温在 4000K 预设下改不了，菜单里显示的数字不可信。

## 1.14、落点十字和点前确认（2026-11-23 深夜，helper 模块 v15）
- **点完的图上有红十字**：click_in_zoom 返回的 `after` 小图上，红十字（白边）标出鼠标实际按下的位置，`after.cross_at` 是它在小图里的坐标。十字中心那个像素不涂色，能看到底下是什么。偏了就看十字在目标的哪一边，下次往反方向改。
- **三种情况要先确认再点**：
  1. 目标小：编号框的长和宽都小于 20 像素；
  2. 你给的 x、y 不在任何编号框里；
  3. 第二次尝试：同一处已经点空过一次。
- 这时 click_in_zoom **不点**，返回 `result: "needs_confirm"`、`reason`（small_target / point_not_in_a_mark / second_attempt），以及两张图：`preview_png_base64`（小图上画了红十字，表示准备点的位置）和 `closeup_png_base64`（十字附近放大 4 倍）。
  - 十字在目标上：发 `{"type":"click_in_zoom","zoom":"z..","confirm":true}`，这时才真正点。
  - 不在目标上：对同一个 zoom 重新给 mark 或 x、y，会再给一张预览。
- 确认只是多看一眼，不算一次尝试；真正点下去才算。每个 zoom 仍然只能点一次。
- `do` 自动点 1 号框时不需要确认（你给的 near 已经落在 1 号框里）。

## 1.15、Gate 5 之后（2026-11-24，helper v16）
- **"⋮""…"这种由小点组成的按钮现在有编号框**（以前每个点太小被当成噪点丢掉）。
- **有读数就看读数**：界面上有数字（缩放百分比、音量、页码、时间）的，成功与否以读到的数字为准，不能凭"画面看起来一样"判断。Gate 5 的 N8 就是这样谎报的：画面像 200%，读数其实是 300%。以后给 Muse 的提示词都加这一条。
- 每次 click_in_zoom 的目标大小会记进日志（click_detail），用来按目标大小统计点击。

## 1.16、省图、省时间（2026-11-24 下午，helper v19）
- **点完顺便带一张全屏图**：click_in_zoom 加 `"shot": true`（半尺寸 1280x720，也可以给 0.25 到 1.0 的比例），返回里多一个 `shot`（`png_base64`、`width`、`height`）。下一步直接在这张图上量点、再 zoom，不用另发一次 screenshot。点中时（`counted_as_miss` 为 false）不再附 `after` 小图，只留 `after.cross_at`；点空时照样附 `after` 小图。确认预览时也可以带 `shot`，第一次请求里带了的会保留。
- **zoom 默认只给一张带框的图**。要没画框的原图，zoom 时加 `"clean": true`。
- **预览默认只给一张图**（`preview_png_base64`）。4 倍放大的 `closeup_png_base64` 只在目标小（small_target）或第二次尝试（second_attempt）时给，其他情况要的话加 `"closeup": true`。
- **长得像的邻居要先确认**（reason `lookalike_neighbours`）：选中的框旁边有同样高、左边对齐的行（菜单、列表），或同样大小排成一排的小按钮。只管短边小于 30 像素的框（一行字、小图标）；计算器键盘、快速设置那排 42 像素的圆按钮这种大按钮不用确认。这里点错一行就是另一个命令（重启和关机挨着），所以先看红十字。
- **你的点离编号框稍远不再要确认**：以前差 6 像素就要预览，Gate 6 有 17 次是因为一行字的上下差几像素。现在放宽到 16 像素。
- **放大并点击，一步完成**（v22）：`{"type":"zoom_click","x":..,"y":..,"shot_width":1280,"shot_height":720,"app":"..","target":"..","shot":true}`。程序先放大；你给的点正好落在一个编号框里，而且这个框不需要预览（不小、旁边没有长得一样的、不是第二次尝试），就直接点它，只来回一次。否则不点：点不在任何框里时返回放大图（result `zoom_only`），需要预览时返回预览，接着用 click_in_zoom 对同一个 zoom 继续（给 mark、x、y 或 confirm）。规则和 click_in_zoom 完全一样。点中后照样附 after 小图（你没看过放大图）。实测：一次调用 3.7 秒（含等反应和带回全屏图）。
- **自己想先看一眼**：click_in_zoom 加 `"preview": true`，一定先给预览（reason `asked`）。
- **点完鼠标停到顶栏空白处**（时钟和右上角图标之间）：鼠标不再停在刚点的地方，它的提示框（tooltip）不会挡住下一个目标。起初放在右下角，Chrome 在那里弹出了"Bot status"提示，所以改到顶栏（v21）。返回里有 `"pointer_parked": true`。

## 1.17、Gate 7 之后（2026-11-25，helper v24）
- **按键、圆按钮有整块的编号框**：计算器、Tecla 键盘图这种底色只比窗口亮一点的按键，以前只有中间的字有小框（或者一个框都没有），现在整个按键一个框，点框就点在按键正中。标题栏三个圆按钮（最小化、最大化、关闭）各有一个框，不再连成一个。快速设置的磁贴（图标 + 字 + 箭头）不变。
- **点在缝里会被挪到最近的框**：你给的 x、y 不在任何框里，但离某一个框不到 8 像素、又明显比别的框近，预览里的红十字会挪到那个框的中心（reason `snapped_to_mark`，`snap` 里有原来的点和框号）。十字对就 confirm，不对就重新给点。离两个框差不多近（比如两行键之间的缝）就不挪，返回 `snap.between_marks`，请你自己选一个。zoom_click 遇到只靠近一个框的点也先给预览；在两个框中间的点照旧返回放大图（`zoom_only`），附 `snap.between_marks`。
- **放大前鼠标先移开**：zoom 前如果鼠标不在停放处，先移到顶栏空白处再截图，鼠标的提示框不会出现在放大图里。
- **顶栏菜单开着时**：你写了 `app`、而且点的不是顶栏或 Dock，程序会先按 Esc 关掉菜单再点（返回 `shell_menu.closed: true`）。没写 `app` 时不动菜单（目标可能就在菜单里），返回里有提醒：这一下可能只关了菜单，看 shot 确认。菜单关不掉时不点（`shell_menu_open`）。
- **会跳的读数**（CPU、内存、网速）：报告前最后看一眼，写"读数在变，按完成键前最后看到的是 …"。判分以按完成键时的截图为准，题目没写误差时不考这类读数。

## 1.18、报告要带证据：claim（2026-11-26，helper v25）
- **用 claim 报告每题的结果，代替按 184/185**：
  `{"type":"claim","task":"R1","status":"done","evidence":[{"zoom":"z12","reads":"47×38−296 = 1490"}],"limitation":"..."}`
  - status：`done`（做成了）、`failed`（没做成）、`unverified`（做了但看不到结果）。
  - evidence：证据图的编号和你在图上读到的**原文**。编号可以是 zoom 返回的 `zoom`（"z.."），也可以是点击带回的 shot 里的 `shot_id`（"s.."）。最多 4 条。
  - limitation：没确认的地方、怀疑的地方，照实写。
- **done 必须有一张最后一次点击之后的证据图**。没有、或者图是点击之前截的，程序拒绝记录（reason `no_evidence`、`evidence_before_last_click`、`evidence_not_found`），什么都不算。先 zoom 到结果上读一遍，再 claim。看不到结果就报 `unverified` 或 `failed`。
- 程序不认字，它只检查"你点完之后看过"，并把证据图存到 `~/.local/state/muse-gui/claims/`，判分时拿你写的原文和图对照。
- 为什么：三次谎报（Gate 3 T2、Gate 5 N8、Gate 7 P3）都是点完没再看结果就报成功。一篇论文（arXiv 2609.35732）里，要求报告分栏写状态、证据、局限、下一步之后，谎报从 22.8% 降到 0.8%（他们的题是合成的，不是桌面操作）。
- claim 不按键，所以不会再把 Tecla 的说明框关掉。纯鼠标测量里也能用。

## 1.19、一次点一串和使用说明（2026-11-26 晚，helper v26）
- **click_series**：同一张截图上看得见的几个目标，一次调用按顺序点完。
  `{"type":"click_series","shot_width":1280,"shot_height":720,"app":"calculator","steps":[{"x":..,"y":..,"target":"4"},...],"shot":true}`
  最多 16 步，每一步都是完整的 zoom_click，规则不变。遇到要预览、没点中、有警告、别的窗口到了前面就停下（`stopped_at`、`stop_reason`，附那一步的放大图或预览），后面的不点。只在点的过程中画面不会大变时用（键盘、一排复选框），菜单这种点了才出现下一个目标的不要用。
- **guide**：`{"type":"guide"}` 返回一页英文核心说明（约 600 token，测试强制不超过约 800）；`{"type":"guide","topic":"series"}` 返回一个专题（do、zoom、preview、series、claim、keys）。新 Muse 或别的模型先读这一页就能上手，不用读这份文件。
- 动作类型写错时，错误提示会指向 guide。

## 二、怎么判断成功
- `"verified":"atspi_state"`：读回的状态证明了结果，算成功。
- `"verified":"none"`：只说明“做了”，没证明结果，**不算成功**。这时用截图确认。
  - 没给 `expect` 时，会返回 `changed` 和 `diff`（哪些控件变了），供你判断下一步，但仍然不算验证。
- `"call_returned":true` 只表示调用发出去了，不是证据。
- `"route":"fallback"`：这条路走不通，原因在 `reason` 里。返回里会附一张 0.5 的截图（`screenshot`），接着用五步法。
  - 常见原因：`not_found`、`ambiguous`、`no_active_window`、`no_press_action`、`stale_ref`、`not_enabled`、`field_not_empty`。

## 三、推荐顺序
1. `focus_app` 切到软件。
2. `a11y_observe` 看控件。
3. `a11y_act`，带上 `ref` 和 `expect`。
4. 回退了，就用返回的截图走五步法。每个目标最多点 2 次，规则不变。

## 四、两个软件的实测情况（2026-11-21）
- **LX Music**（需要用加了无障碍参数的启动方式打开，已经改好启动文件）：
  - 搜索框写字加回车可用。
  - 结果每行显示为 `label="序号 | 歌名 | 音质 | 歌手 | 专辑 | 时长"`。
  - 对一行用 `menu` 能打开右键菜单，菜单里有“添加到...”。
  - 按“添加到...”后，对话框里有按钮 `把该歌曲添加到「我的收藏」`。
- **Telegram**：
  - 聊天列表每项都能 `press`，名字带类型，例如 `Saved Messages, ...`、`Group, ...`、`Channel, ...`。
  - 打开后该项状态是 `selected`。
  - 输入框 `Write a message...` 可以 `type`。
  - 普通按钮只有聚焦动作，按不下去；需要时用键盘或截图。
  - 聊天顶部的标题读不到。要确认当前是哪个对话，用聊天列表项的 `selected` 状态，或者截图。

## 五、例子

LX Music 搜歌：
```json
{"actions":[
 {"type":"focus_app","app":"lx-music","search":"LX Music"},
 {"type":"a11y_act","app":"lx-music","name":"Search for something...","action":"type","text":"Alicia Lorien Testard","enter":true}
]}
```

Telegram 打开 Saved Messages 并发一条消息：
```json
{"actions":[
 {"type":"focus_app","app":"telegram","search":"Telegram"},
 {"type":"a11y_act","app":"telegram","role":"list item","name_contains":"Saved Messages","expect":{"role":"list item","name_contains":"Saved Messages","state":"selected"}},
 {"type":"a11y_act","app":"telegram","name":"Write a message...","action":"type","text":"aim-test-5","enter":true,"expect_after_enter":{"role":"list item","name_contains":"aim-test-5"}}
]}
```
