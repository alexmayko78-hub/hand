# 第三关第 1 题：WorkBuddy 签到领 100 积分（owner 出题，2026-11-22）

- 软件：WorkBuddy（/opt/WorkBuddy，Electron）。Kiro 和 Muse 之前都没操作过它。
- 准备：只做了通用的一步：给 WorkBuddy 的启动项加上 `--force-renderer-accessibility`（用户级副本，`sh scripts/enable_a11y_apps.sh --restore` 可撤销），和 LX Music 一样，否则 Electron 软件读不到控件。Kiro 没有打开过 WorkBuddy，没看过它的界面。
- 测量：strict_clicks 打开。结果用 `hybrid_rig pending/finalize` 从审计日志切出（不需要开始键），对错由 Kiro 看最终状态和截图判定，写进 task-results.csv。
- 成功标准：签到完成，积分比签到前多了 100（或界面明确显示"今日已签到 / 已领取 100 积分"），并有截图或读回证据。没登录、找不到签到入口、需要付费或扫码，都算 env_blocked 或失败，如实报告。

## 发给 Muse 的提示词
```
这是第三关第 1 题：用鼠标键盘操作一个你没用过的软件 WorkBuddy，帮我签到，领取 100 积分。

【可以用的】都走 POST /v1/gui/input：
- 切到软件（没开会打开它）：{"type":"focus_app","app":"workbuddy","search":"WorkBuddy"}。刚打开时界面要几秒才加载好，等 5 秒再看。
- 看控件：{"type":"a11y_observe","app":"workbuddy"}
- 总动作 do：{"type":"do","app":"workbuddy","search":"WorkBuddy","name":"..." 或 "name_contains":"...","expect":{...}}，读不到控件的就只给 near（0.5 截图上的位置）。result 的含义和第二关一样：done / missed / needs_near / needs_choice / stopped / refused。
- needs_choice 之后用 {"type":"click_in_zoom","zoom":"..","mark":n}
- 截图：POST /v1/gui/screenshot {"scale":0.5}
- 键盘（必须带 app）：{"type":"key","keys":"...","app":"workbuddy"}、{"type":"type","text":"...","app":"workbuddy"}
- 标记键：做完按 184:1 184:0，没做成按 185:1 185:0。

【做法】
1. 先截图，记下现在的积分是多少（如果界面上看得到）。
2. 找到签到 / 领积分的入口，签到。
3. 截图或读回确认：积分多了 100，或者界面显示今天已签到、已领取。
4. 有证据才按 184，否则按 185。

【规则】
1. 只用上面列出的接口。禁止 /v1/exec、/v1/exec_bg、/v1/exec_root、/v1/files、/v1/session、click_element、/v1/gui/find、/v1/gui/a11y、/v1/gui/windows、/v1/gui/launch，也不要读任何文档、代码或文件。这次原始的 click / double_click / right_click 已关闭。
2. 只做签到。不要和 WorkBuddy 里的 AI 对话，不要新建任务，不要改设置，不要付款、充值、订阅、兑换东西，不要扫码，不要退出登录。
3. 如果需要登录、扫码、付费，或者找不到签到入口，停下来，按 185，如实说明看到了什么。
4. 不要关闭或移动我其他的窗口，不要碰其他软件。
5. 每个目标最多点两次，第二次之前重新截图、重新量。整题最多 40 次操作、15 分钟。
6. 截图之间至少隔 3 秒。返回 rate_limited 就等 20 秒。

【报告】写：签到前后的积分（看得到的话）、签到入口在哪、每一步用了什么（do 的 result 和 route、click_in_zoom 次数）、怎么确认成功的、遇到的意外。只写你看到的。
```
