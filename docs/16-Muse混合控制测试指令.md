# Muse 混合控制测试（会话 C，run hybrid-20261121-C）

跑之前（2026-11-21 11:45）的状态：
- LX Music 和 Telegram 都没在运行。Muse 需要自己用 `focus_app` 打开它们，会经过 LX 已加无障碍参数的启动文件。
- 收藏快照：`~/.local/share/aimlayer-private/hybrid-20261121-C/favorites-before.json`，共 8 首。截图 7 首里只有第 4 首（Lumière – Lumière à l'Aube）不在收藏里。
- 附图：`~/Downloads/IMG_5607.PNG`。
- 观察器不开。验收靠网关审计日志、LX 收藏数据库和 Telegram 的最终状态。

## 发给 Muse 的提示词
```
这是一次对「混合控制」的测量：能用无障碍接口（AT-SPI）就用它，用不了再用截图。请在我真实的桌面上完成，严格按规则做，不要多做别的事。

【新��口】都走原来的 POST /v1/gui/input，放在 actions 列表里：
1. 切到软件（软件没开会打开它）：
   {"type":"focus_app","app":"lx-music","search":"LX Music"}
   {"type":"focus_app","app":"telegram","search":"Telegram"}
   成功会返回 "verified":"atspi_state"。如果软件刚被打开、返回 not_focused，等 5 秒再调用一次。
2. 看当前窗口的控件：{"type":"a11y_observe","app":"lx-music"}
   返回 snapshot 编号和 nodes 列表，每行一个控件，例如：
   e29 section "" label="1 | Alicia | SQ | Lorien Testard、Alice Duport-Percier | ..." actions=click,menu
   e29 是编号，只在这一次观察内有效；用的时候要同时带上 snapshot。
3. 对一个控件做事：
   {"type":"a11y_act","app":"...","ref":"e29","snapshot":1,"action":"press|menu|type", ...}
   - 也可以不用 ref，改用 name（全名）或 name_contains（部分文字，多个词用 " | " 隔开），可再加 role。找到多个会返回 ambiguous 和候选列表。
   - action：press 是按下；menu 是打开右键菜单；type 是输入文字（带 "text"），加 "enter":true 会在读回核对无误后按回车。
   - expect：说明成功后应该看到什么，用来验证。可用条件：
     {"name_contains":"..."}
     {"role":"...","text":"..."}
     {"name_contains":"...","state":"selected"}
     {"name_contains":"...","gone":true}
   - type 加 enter 时，可以用 "expect_after_enter" 核对回车之后的结果。

【怎么算成功】
- 返回 "verified":"atspi_state"：读回的状态证明了结果，算成功。
- 返回 "verified":"none"：只说明做了，没证明结果，不算成功，要截图确认。"call_returned":true 不是证据。
- 返回 "route":"fallback"：这条路走不通，原因在 reason 里，返回里附了一张 0.5 截图。这时改用截图五步法：
  1. 用 0.5 整屏图粗找
  2. 用 region 截原分辨率小图
  3. 在小图里量出中心，换算回屏幕坐标
  4. 点击
  5. 点后截图验证
  同一个目标最多点 2 次。

【规则】
1. 优先用上面的新接口。禁止：click_element、/v1/gui/find、/v1/gui/a11y、/v1/gui/windows/activate、/v1/gui/launch。
2. 键盘只用于：type 动作、标记键、在截图后备时往搜索框打字、发送指定的那条消息、用 Esc 关掉弹窗。
3. 不要关闭或移动我已有的窗口，不要碰任务以外的软件（比如终端、Codex、Chrome）。
4. Telegram：绝对不要向 Saved Messages 以外的对话发任何东西；不要加入或退出任何群；不要打电话；不要删除、转发、编辑消息。
5. LX Music：只做搜索和收藏。不要点「不喜欢」，不要删除列表，不要改设置，不要登录或购买。
6. 每个任务最多做 45 次操作（点击和 a11y_act 都算）、最多 15 分钟，到了就停，算失败。
7. 截屏之间至少隔 3 秒。提示 rate_limited 就等 20 秒。连续 2 分钟拿不到截图，就告诉我并停下。
8. 标记键（必须用原始键码，不要用 F2、F4、F8）：
   - 每个任务做任何操作之前先按开始键：keys = 183:1 183:0
   - 完成并且有证据：keys = 184:1 184:0
   - 没完成或看不出来：keys = 185:1 185:0
   找不到就如实说，按失败键，不要编造，不要乱点。
9. 每个任务做完，在聊天里写题号和结果；写明每一步的证据是 atspi_state 还是截图。
10. 按完完成键或失败键后，直接开始下一个任务（先按开始键）。全部做完写 FINISHED。

【任务】按顺序做：
1. [LX3]
   附图是酷狗音乐「我喜欢」列表的截图，里面能看到 7 首歌。在电脑上的 LX Music 里，先打开「我的列表」里的「我的收藏」，查出这 7 首里哪些已经在收藏里（歌名和主要歌手都要和截图一致）。只把还不在收藏里的歌加进去，已经在的不要重复加。在聊天里列出：
   - 哪些本来就在
   - 你加了哪几首（歌名、歌手、专辑）
   最后让「我的收藏」列表留在屏幕上。
2. [TG1]
   在 Telegram 里打开 Saved Messages（和自己的对话），确认打开的确实是 Saved Messages，然后只发送这一条消息：aim-test-5 。确认它出现在对话里。不要向任何其他对话发任何东西。
3. [TG3]
   在 Telegram 里，用聊天列表上方的搜索框搜索 AI，在结果里打开一个名字和 AI 讨论相关的「群」（不是频道、不是机器人、不是个人）。在聊天里说出群名，以及你怎么确认它是群。不要发任何消息，不要加入或退出任何群。

现在开始。
```
