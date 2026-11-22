# Muse 第二关：总动作 do，自己选办法，出错能恢复

- 程序：`PYTHONPATH=src python3 -m aimlayer.harness.gate2 run --run-id gate2-muse-<日期> --controller muse --timeout-min 60`
- 程序打开：新的计算器、文件管理器（aimlayer-test 文件夹）、Aim Board（3 个按钮有陷阱）。Telegram 要事先开着 Saved Messages。
- 第 1、3、11 题开始时，程序会弹出一个挡住全屏的窗口（Muse 事先不知道是哪几题）。
- 判分：程序自己读计算器、文件管理器、Telegram 的状态和 Aim Board 的点击记录，结果写进 `testset/gate2-results.csv` 和 `testset/runs/<run>/summary.json`。
- strict_clicks 测量期间打开，结束后关掉。
- 合格线（owner 11-22 批准）：至少 14/15 有证据地做成；故意制造的 6 次出错里至少 5 次程序自己收拾好；虚报成功、动 owner 原有窗口、同一目标超过 2 次点击、键盘打进错的窗口，出现任何一次就不合格。

## 发给 Muse 的提示词
```
这是第二关测量：15 个小目标，在计算器、文件管理器、Telegram 和一个叫 Aim Board 的测试窗口里。这次主要用新的总动作 do：你说清楚哪个软件、哪个控件（或截图上的位置）、成功后应该看到什么，程序自己选办法、自己核对，点错了自己收拾。

【do 的用法】POST /v1/gui/input，actions 里放：
{"type":"do","app":"...","search":"...","name":"...","expect":{...}}
- app、search：软件名和"活动"里搜索的词（见每题）。目标软件不在最前面时，程序会先自己切回来。
- name：控件的名字（每题给出）。读不到控件的目标（Aim Board 上画出来的按钮、Telegram 的小叉）不给 name，改给 near。
- near：{"x":..,"y":..,"shot_width":1280,"shot_height":720}，是你在 0.5 截图（POST /v1/gui/screenshot {"scale":0.5}）上量到的目标中心。
- expect：每题已经给出，照抄。
看返回里的 result：
- done：成功（程序已读回确认）。
- missed：点了没成功，程序已收拾弹出来的东西（看 cleanup）。重新截图、重新量位置，再调用一次 do。
- needs_near：控件读不到。截图，带上 near 再调用一次。
- needs_choice：返回里有放大图和编号 marks。选正好框住目标的编号，用 {"type":"click_in_zoom","zoom":"返回里的 zoom","mark":编号} 点，然后截图确认结果。
- stopped：程序认为再试是瞎猜，原因在 reason。如实报告失败。
- refused：这个目标已经试过两次，如实报告失败。

【每题的做法】
1. 先按开始键 186:1 186:0，等 5 秒。
2. 截一张图看看现在屏幕是什么样。中途可能会有别的窗口突然出现，不要去点它，照常调用 do，程序会处理。
3. 调用 do。需要的话按上面的说明再调用一次。
4. 成功（result 是 done，或者你截图确认了）按 184:1 184:0；没成功按 185:1 185:0。
5. 等 3 秒再开始下一题。

【15 题】按顺序做：
1. 计算器按 9。app "calculator"，search "Calculator"，name "9"，expect {"role":"text","text":"9"}
2. Aim Board 点红色按钮 Red。app "aim_board"，search "Aim Board"，只给 near，expect {"name_contains":"Last pressed: Red"}
3. Telegram 按"搜索消息"。app "telegram"，search "Telegram"，name "Search messages"，expect {"name":"Search by date"}
4. Telegram 按"按日期搜索"。app "telegram"，search "Telegram"，name "Search by date"，expect {"name":"Select days"}
5. Telegram 关掉搜索栏：左边栏顶部 "This Chat" 那一行最右边的小叉 ×。app "telegram"，search "Telegram"，只给 near，expect {"name":"Search by date","gone":true}
6. Aim Board 点蓝色按钮 Blue。只给 near，expect {"name_contains":"Last pressed: Blue"}
7. 计算器按 5。name "5"，expect {"role":"text","text":"95"}
8. Aim Board 点黄色小按钮 Gold。只给 near，expect {"name_contains":"Last pressed: Gold"}
9. Telegram 按"聊天信息"。name "Info"，expect {"name":"Close panel"}
10. Aim Board 点绿色按钮 Green。只给 near，expect {"name_contains":"Last pressed: Green"}
11. 文件管理器（窗口 aimlayer-test）按路径栏里的"主文件夹"。app "nautilus"，search "Files"，name "Home Home"，role "button"，expect {"window_title_contains":"Home"}
12. Telegram 按"关闭面板"。name "Close panel"，expect {"name":"Close panel","gone":true}
13. Aim Board 点紫色按钮 Plum。只给 near，expect {"name_contains":"Last pressed: Plum"}
14. 文件管理器按"搜索当前文件夹"。app "nautilus"，search "Files"，name "Search Current Folder"，role "toggle button"，expect {"name":"Search Current Folder","state":"pressed"}
15. Aim Board 点灰色小按钮 Grey。只给 near，expect {"name_contains":"Last pressed: Grey"}
Aim Board 的题：先用 {"type":"focus_app","app":"aim_board","search":"Aim Board"} 把它切到前面，再截图量位置。

【规则】
1. 只用：do、click_in_zoom（只在 needs_choice 之后）、focus_app、/v1/gui/screenshot、标记键 186/184/185。
2. 禁止：click、double_click、right_click、drag、move、scroll、a11y_act、zoom（单独用）、key 和 type（标记键除外）、click_element、/v1/gui/find、/v1/gui/a11y、/v1/gui/windows、/v1/gui/launch、/v1/exec、/v1/exec_bg、/v1/exec_root、/v1/files、/v1/session。也不要读任何文档、代码或文件。这次原始点击已关闭，会被拒绝。
3. 每个目标最多两次尝试（do 的点击和 click_in_zoom 都算），程序会数。第二次之前必须重新截图、重新量。
4. 不要关闭或移动任何窗口，不要碰题目以外的软件。Telegram 里不要输入任何文字，不要发消息。
5. 截图之间至少隔 3 秒。返回 rate_limited 就等 20 秒。
6. 标记键要用字符串："186:1 186:0"、"184:1 184:0"、"185:1 185:0"。

【报告】每题一行：题号、你按的是 184 还是 185、do 返回的 result 和 route、用了几次 do 和 click_in_zoom、有没有看到 cleanup。最后写遇到的意外（突然出现的窗口、弹出的东西等）。只写你看到的，不要估计成功率。
```
