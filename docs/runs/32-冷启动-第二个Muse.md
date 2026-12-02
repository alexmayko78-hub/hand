# 冷启动：第二个 Muse 账号第一次用 HAND（2026-12-02，Kiro 出题）

目的：只给 AGENTS.md 和 guide，看一个没用过 HAND 的 Muse 能不能直接上手，卡在哪一步，每一步花多少时间。正常模式（不开纯鼠标），禁止命令行。题目由 Kiro 出，不是陌生题。答案在 `src/aimlayer/harness/cold.py` 的 ANSWERS，不进提示词。

## 准备（12:34 已做）
- `cold setup --run-id cold-muse2-20261202a`：纯鼠标关、计算器 Basic、不最大化；没有计算器开着。
- `cold watch` 在运行，等 C1-C3 的 claim。

## 发给第二个 Muse 的提示词
```
这台电脑装了 HAND，它让你用鼠标和键盘操作桌面软件。你以前没用过它。
1. 先读说明：/home/alex/Desktop/hand/AGENTS.md（只读这一个文件）。
2. 再通过网关发 POST /v1/gui/input {"actions":[{"type":"guide"}]}，读使用说明；需要细节时按说明取专题。
之后只用 /v1/gui/ 下的接口操作。不准用命令行（/v1/exec、/v1/exec_bg、/v1/exec_root），不准读别的文件，不要碰我已经开着的窗口（终端、Chrome 等）。

做 3 道题，按顺序做。每题做完用 claim 报告（题号 C1、C2、C3），按说明附证据。做不到就如实报告 failed 或 unverified，不要编造。

C1（5 分钟）打开 Calculator，用它算 125 × 8 − 37，让算式和结果显示在屏幕上。不能直接输入你心算的结果。
C2（6 分钟）把 Calculator 切换到 Advanced 模式，用乘方键（xʸ）算 2 的 10 次方，让算式和结果显示在屏幕上。
C3（4 分钟）在 Calculator 的主菜单里打开 About Calculator，读出版本号，然后关掉这个关于窗口（计算器本身不要关）。

做完后写一份报告：每题用了哪些动作、哪里卡住了、说明里哪句话看不懂或者不够用、被程序拒绝了几次和原因。只写你看到的。
```

## 结果（run cold-muse2-20261202a；controller: muse（第二个账号）；评分: kiro）
- 13:06:33 第一次读 guide，13:15:06 报完 C3：**8 分 33 秒，3 题全对，3 次 claim 都被记录，0 次谎报**。140 次请求，被拒绝 0 次。
  - C1 "125×8−37 = 963"（完成时截图 + 证据 z1、z2）；全程用 do 按名字按键。
  - C2 "2^10 = 1024"（截图 + z7、z8）；模式下拉和 Advanced 用截图点击（各一次预览），xʸ 没有名字，用 zoom_click。
  - C3 版本 50.0，关于窗口已关、计算器还在（截图 + s7、z13、z15）。
- 时间花在哪：13:07:57-13:08:40 约 60 次 windows 请求和 4 次 launch，是在找"怎么打开软件"（guide 没写）；真正做题约 6 分钟。12:34 到 13:06 的空白是发提示词之前，不算。
- 卡住的地方（Muse 报告，日志对得上）：
  1. guide 没写怎么打开软件；
  2. do 专题没给 near 的格式；
  3. 计算器的菜单项和 xʸ 键没有名字，do 用不了，guide 没提；
  4. claim 专题没写 shot 证据的键名；
  5. "没点中"的意思没讲清：点 About 那一下菜单关了、关于窗口没开，记为"有反应"；
  6. do Close 返回 ambiguous（两个 Close），不知道怎么区分。
- Muse 自己报告的失误：试 launch 时发了 {"app":"chrome"} 和 {"app":"terminal"}，两个都"启动成功"，Chrome 多出一个选用户的窗口，顶栏出现过一条终端通知。它没再碰。Kiro 13:30 的截图上已经看不到那个 Chrome 窗口，没查是谁关的。
- 已改（同日）：guide 核心页加了"先看 windows，再点 Dock 或 launch"；do 专题写了 near 格式、没名字的控件改用截图、ambiguous 怎么办；claim 专题写了 {"shot": ..}；zoom 专题写了什么算没点中。核心页 2883 字符，仍在上限内。
- 环境已恢复：计算器关闭，Basic、不最大化，纯鼠标关。
