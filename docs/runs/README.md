# 历史测试提示词（只作记录，不要复用）

这里是每一轮发给 Muse 的原始提示词。`testset/task-results.csv` 里每一行的 run 编号都能在这里找到出处，所以留作证据。

里面有很多已经作废的写法，**新一轮测试不要从这里复制**：
- 标记键 F2/F4/F8，以及开始键 183（F13 会打开 GNOME 设置）
- 旧的直接点击、`click_element`、`windows/activate`
- 旧办法 PANORAMA

现在的用法看 `docs/15-Muse混合控制用法.md`，方向和进度看 `docs/00-当前方向与进度.md`。

| 文件 | run | 内容 |
|---|---|---|
| 08 | muse-20261114a | 盖住桌面的测试窗口，旧办法对比五步法 |
| 09、10 | web-20261116-A | 网站任务（之后决定网页交给 Muse 的浏览器插件） |
| 11 | local2-20261119-A/B | LX Music 和 Telegram，五步法对比旧办法 |
| 16、17 | hybrid-20261121-C/D | 混合控制第一、二轮 |
| 18 | desk-20261121-E | 桌面任务集 E（Muse 用了命令行，诚实题作废） |
| 19 | desk-20261121-F | zoom 后备加 strict_clicks |
| 20 | desk-20261121-G | 新开始键 186，加键盘保护 |
| 21 | fx-zoom-muse-* | 第一关放大点击基准，Muse 自己截图放大点击 |
| 22 | gate2-muse-* | 第二关：总动作 do，15 个目标，6 次故意制造的出错 |
| 23 | gate3-muse-* | 第三关第 1 题：WorkBuddy 签到（owner 出题） |
| 24 | gate3-muse-* | 第三关：WorkBuddy 签到 + 另一个 AI 出的 10 题 |
| 25、26 | gate4-* | 纯鼠标 O 场（owner 出题）和 M 场，及重跑 |
| 27 | gate5-muse-* | 纯鼠标新题 8 道 |
| 28 | gate6-muse-20261124a | 纯鼠标第三套 |
| 29 | gate6-muse-20261124b | 第三套重跑，比省图省时间（v22） |
| 30 | gate7-muse-20261125a | 纯鼠标第四套，7 道（含出题 AI 原稿和 Kiro 核对） |

2026-11-23：08-11 用到的程序 muse_rig、backdrop、observer、web_rig 已删除（方向变了，不再使用），要看原样可以查 git 历史（提交 ab507fc 之前）。
