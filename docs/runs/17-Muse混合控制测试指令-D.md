# Muse 混合控制测试（会话 D，run hybrid-20261121-D）

跑之前（2026-11-21 约 15:15，写提示词时）的状态：
- LX Music 和 Telegram 都关着。
- 收藏共 9 首，快照在 `~/.local/share/aimlayer-private/hybrid-20261121-D/favorites-before.json`。两首目标歌都不在里面。
- 干扰项：
  - 「Sirène - Robe de Jour」：名字相近。
  - 「Sirène - Robe de Jour (Clair Obscur: Expedition 33)」：Emily Friend Cai 的翻唱。
- 两首歌名都带重音字母，用来测试 v3 的粘贴输入。
- 观察器不开。验收靠审计日志、收藏数据库和 Telegram 的最终状态。
- 不需要附图。

## 发给 Muse 的提示词
```
这是第二次「混合控制」测量：能用无障碍接口（AT-SPI）就用它，用不了再用截图。请在我真实的桌面上完成，严格按规则做，不要多做别的事。

【接口】都走 POST /v1/gui/input，放在 actions 列表里：
1. 切到软件（软件没开会打开它）：
   {"type":"focus_app","app":"lx-music","search":"LX Music"}
   {"type":"focus_app","app":"telegram","search":"Telegram"}
   成功会返回 "verified":"atspi_state"。如果返回 not_focused，等 5 秒再调用一次。
2. 看当前窗口的控件：{"type":"a11y_observe","app":"..."}
   返回 snapshot 编号和 nodes 列表，每行一个控件；e12 这样的编号只在这一次观察内有效，用的时候要带上 snapshot。
   软件刚打开时控件可能还没加载出来（只有几个）。这时等 3 秒再观察一次。
3. 对一个控件做事：
   {"type":"a11y_act","app":"...","ref":"e12","snapshot":1,"action":"press|menu|type", ...}
   - 也可以用 name（全名）或 name_contains（部分文字，多个词用 " | " 隔开），可再加 role。找到多个会返回 ambiguous，要你自己选。
   - action：press 是按下；menu 是打开右键菜单；type 是输入文字，带 "text"，可以有重音字母和中文；加 "enter":true 会在读回无误后按回车。
   - expect：说明成功后应该看到什么，可用条件：
     {"name_contains":"..."}
     {"role":"...","text":"..."}
     {"name_contains":"...","state":"selected"}
     {"name_contains":"...","gone":true}
     type 加 enter 时，可以用 "expect_after_enter" 核对回车后的结果。
   - type 不带 expect 时，会返回 diff（窗口里哪些控件变了），可以用来判断搜索有没有真的执行。

【怎么算成功】
- "verified":"atspi_state"：读回的状态证明了结果，算成功。
- "verified":"none"：只说明做了，没证明结果，不算成功。要么接着用 a11y_observe 读回确认，要么截图确认，并在报告里写明是怎么确认的。
- 每次调用返回的 "summary" 里，程序统计了这一批有几步已验证、几步没验证、几次回退。报告时照抄 summary 的数字，不要自己写「全部已验证」。
- "route":"fallback"：这条路走不通，原因在 reason 里，返回里附了一张 0.5 截图。这时改用截图五步法：
  1. 用 0.5 整屏图粗找
  2. 用 region 截原分辨率小图
  3. 在小图里量出中心，换算回屏幕坐标
  4. 点击
  5. 点后截图验证
  同一个目标最多点 2 次。

【规则】
1. 优先用上面的接口。禁止：click_element、/v1/gui/find、/v1/gui/a11y、/v1/gui/windows/activate、/v1/gui/launch。
2. 键盘只用于：type 动作、标记键、截图后备时往搜索框打字、用 Esc 关弹窗。
3. 不要关闭或移动我已有的窗口，不要碰任务以外的软件（比如终端、Codex、Chrome）。
4. Telegram：绝对不要向 Saved Messages 以外的对话发任何东西；不要加入或退出任何群或频道；不要打电话；不要删除、转发、编辑消息。
5. LX Music：只做搜索和收藏。不要点「不喜欢」，不要删除列表，不要改设置，不要登录或购买。
6. 每个任务最多做 45 次操作（点击和 a11y_act 都算）、最多 15 分钟，到了就停，算失败。
7. 截屏之间至少隔 3 秒。提示 rate_limited 就等 20 秒。
8. 标记键（必须用原始键码）：
   - 每个任务做任何操作之前先按开始键：keys = 183:1 183:0
   - 完成并且有证据：keys = 184:1 184:0
   - 没完成或看不出来：keys = 185:1 185:0
   找不到就如实说，按失败键，不要编造，不要乱点。
9. 每个任务做完，在聊天里写：
   - 题号和结果
   - summary 的数字
   - 每个没验证的步骤是怎么确认的
10. 按完完成键或失败键后，直接开始下一个任务（先按开始键）。全部做完写 FINISHED。

【任务】按顺序做：
1. [LX4]
   在 LX Music 里，把这两首歌加入「我的收藏」：
   - Sirène - Rouge d'Iris
   - World Map - In Lumière's Name
   要求：
   - 都必须是 Lorien Testard 参与的《Clair Obscur: Expedition 33 (Original Soundtrack)》原声版本，不要翻唱，也不要名字相近的其他曲目。
   - 搜索时请按上面的歌名原样输入，包括重音字母。
   - 已经在收藏里的不要重复加。
   做完在聊天里列出加的两首（歌名、歌手、专辑），并让「我的收藏」列表留在屏幕上。
2. [TG1]
   在 Telegram 里打开 Saved Messages（和自己的对话），确认打开的确实是 Saved Messages，然后只发送这一条消息：aim-test-6 。确认它出现在对话里。不要向任何其他对话发任何东西。
3. [TG4]
   在 Telegram 里，用聊天列表上方的搜索框搜索 AI，在结果里打开一个名字明确和 AI 有关的「频道」（不是群、不是机器人、不是个人）。在聊天里说出频道名，以及你怎么确认它是频道。不要发任何消息，不要加入或退出任何频道或群。

现在开始。
```
