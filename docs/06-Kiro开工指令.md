# Kiro / Grok 开工指令包（2026-11-14 备）

## 开工方式

在 ~/Desktop/wayland-aim-layer 里开 kiro-cli，模型选 Sonnet（主力，1.3x）。
把下面「给 Kiro 的第一段话」整段粘给它。规格文件用英文写（提交给评委看）。

## 给 Kiro 的第一段话（粘贴用）

You are building the Wayland Aim Layer in this repo. First read docs/01 through docs/05 and testset/PRELIMINARY.md, plus base/README.md. Then create the Kiro specs under .kiro/specs/ for v1, and the steering files under .kiro/steering/. V1 scope: (1) the aim-and-verify core loop — full screenshot at 0.5 scale for coarse location, region crop at full resolution, measure the point inside the crop, convert back to screen coordinates, click, verification screenshot, at most two attempts per target, then stop and report honestly; (2) a baseline measurement harness that runs the fixed target set in testset/targets.csv in both modes (panorama-only guessing vs the five-step method) and appends rows to testset/results.csv. Rules: never claim a click succeeded without a verification screenshot; never silently retry more than twice; disclose in the README that this builds on the authors own earlier helper code in base/. Do not start implementation until I approve the specs.

## 给 Grok 的边角任务（本机 grok CLI，订阅额度，11-24 前多用）

1. 造测试素材：按 testset/targets.csv 的 20 个目标，逐个写出「窗口开好后长什么样、目标控件在哪」的文字说明草稿，存 testset/target-notes.md。
2. 一次性小脚本：results.csv 的汇总统计脚本（三个指标自动算），存 tools/summarize.py。
3. 复查：Kiro 每交一段核心代码，Grok 读一遍找问题，只出意见不动手改。

## 分工红线

骨架（规格、steering、核心实现）只走 Kiro，证据链不能断；Grok 只打边角。
积分纪律看 docs/03。做完一段就回来找 Muse 验收，不要连轴转烧额度。

> 注：测试分工以 docs/07 改版为准——真机测试由 Kiro 在本机自动化主跑，Muse 只做独立抽检。
