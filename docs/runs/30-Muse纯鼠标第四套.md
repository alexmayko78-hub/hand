# Muse 纯鼠标第四套：Kiro 实机核对（2026-11-24 22:30 到 11-25 00:30，controller: kiro）

原稿见 30-第四套原稿-出题AI.md。每道题 Kiro 用 zoom_click / click_in_zoom 在真实软件上走了一遍（截图在 probe-20261124、probe-20261125），结论如下。

| 题 | 结论 | 调整 |
|---|---|---|
| P1 Resources 应用信息 | 能做 | 无。ⓘ 紧挨 "End App"；试点 End App 会先弹 "End Resources?" 确认框，点了 Cancel |
| P2 Resources 六个 PID | 能做，改过 | owner 同意：开考前启动 6 个无害测试进程（Aim-Amber … Aim-Fjord，python 空等，systemd-run --user），Kiro 在搜索框里先输入 "Aim"，最上面 6 行就是它们。按名称排序时 Resources 不把新进程排进已有列表，所以靠搜索。End Process 也有确认框（试过，点了 Cancel） |
| P3 Tecla | 能做 | 无。第 2 层 + "[" 键弹出 1 bracketleft / 2 braceleft |
| P4 Logs | 原题做不了，要改 | 列表里只有每组第一行有时间（精确到分钟），关机前那屏几十条在同一两秒内，"最早"判不出来；带数字角标的行是一组，点开是展开不是详情。改成：切到 Nov 21 10:33 那次启动，进 Applications，找到消息 "exiting on signal 15" 那一行，打开详情，报告 Sender 和 Time。答案：ssh-agent，Nov 21 23:36:23 |
| P5 Papers 属性 | 能做，改过 | 标题栏直接显示 PDF 的 Title（"Calibration K7"），等于把答案摆出来。改成报告 Subject 和 Author；两个文件都加了 Subject（main: "Lot 4419 humidity drift"，decoy: "Lot 4491 humidity drift"）。属性入口：⋮ 菜单 → Document Properties，不用滚动就能看到 Title、Subject、Author |
| P6 GRC 旋转禁用 | 能做 | 无。右键菜单里 Rotate Counterclockwise、Disable 和 Delete 挨着；做完文件里 stage_11 rotation 90、state disabled，其余 rotation 0 |
| P7 Sysprof 设根 | 做不了 | 现有 capture 是不用密码录的（--no-perf --memprof），Time Profiler 和 Memory Allocations 的调用树都是空的（All Processes 0）。Metadata 页显示录制时的全部环境变量，不适合截图。待 owner 定替代题 |
| P8 Calculator | 能做 | 无。Advanced 里 x! 按钮在；8 x! ÷ 7 ÷ 6 = 显示 "8!÷7÷6 = 960"。Calculator 会记住模式，Kiro 测完已改回 Basic |

核对时看到的：P2 截图时顶部弹出一条 ChatGPT 通知，盖住标题栏中间；Logs 会显示 owner 本机的日志内容（路径、服务名），截图只存本机。
