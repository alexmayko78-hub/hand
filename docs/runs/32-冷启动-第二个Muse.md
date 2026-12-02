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
