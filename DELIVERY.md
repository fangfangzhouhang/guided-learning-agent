# 子知识点教学交付 · 2026-12-16

## 0　基线盘点

从 https://github.com/fangfangzhouhang/guided-learning-agent 克隆 main，干净 HEAD 为 f9c2707cb3d3c8250cf9af8ea073050dfa532203，分支 codex/subknowledge-loop。外层工作区是无提交的残缺副本，未作为基线。核对 MIT、CONTRIBUTING、课程、三组契约、旧交接、附件新版交接及嵌套原包。

- Python 3.12.4，fsrs 6.3.2，Windows。新建隔离环境，无在线判分。python -m pytest -q --tb=short → 35 passed，11.37 s。python evals/run_evals.py --json .venv/step0.json → 教学 8/8，离线 17/30 = 0.567。后续比对逐例 JSON。首次沙盒因临时目录 WinError 5 未完成，在项目虚拟环境放开临时目录权限后重跑。LLM 29/30 和真实检索 11/11 是旧记录，本轮无密钥、模型和索引，未复验。RAG 单测使用桩。
- 实数是 7 概念 **36** 题，诊断 7、引导 16、测验 13。29 单选的正确项全部在第一个位置，5 道单值数值题已有绝对容差，2 道开放题均为引导。13 道测验全是单选。q_t1 和 dis_t1 有三个跨概念误区引用。q_g2 明写 UBE 取 0 V 的旧例近似，q_t2 承接该旧例。只记录，保持原文件，不外推该例到新内容。常规口径 UBE=0.7 V，rbe=200 Ω+(1+β)·26/IE（IE 以 mA 计）。
- 诊断只改话术、固定序号推进，Elo 和误区历史未进入选题。通过条件只检查本轮，跨轮同题仍能升档。旧 RAG 将测验答案也建入索引，空召回仍可请求模型。FSRS 默认带随机间隔扰动。旧前端在测验时仍展示要点。
- 附件 ce-1.0 内包 93596 字节，SHA-256 81111629af2e31973928e4c1ef78227020bfd2e8720483a92c732b9d971f136e。14 节点、42 个误区均被引用、70 引导、56 测验、70 语料。42 双步骤选择、28 单选、56 双数值，126 题均有三级提示。约 0.2% 容差、混合 π 模型和多部件契约需另审。只取机制，未整包导入，未复核全部物理量或原包自报验收。

## 1–2　先设计，再迁移和加强判定

设计先行提交 00586bf（docs/design-subknowledge.md）。14 个可观测动作与 ce 的 14 个节点是多对多关系。按旧题号连接，子点证据、修复轮次和到期时间独立。原题不变，先给清晰的单点样板。

第 2 步同基线命令，将 JSON 路径改为 .venv/step2.json。48 passed，10.23 s，教学 8/8，关键词 17/30，整份 JSON 与 step0 相等。首轮 46 通过、2 失败。排查发现全局题目评分在新生刚做完诊断时就重排，两个旧剧本按原序作答导致把选择提交给数值题。学生和题目各积累 3 次观测再用 Elo，冷启动平局按课程序。三次为工程门槛，未经学习增益验证。诊断和历史仍可提前分流。旧测试及其断言零改动。FSRS 默认权重保留，关闭随机间隔扰动。新增拒答、测验来源过滤、选项展示还原、跨会话曝光、错误模式和迁移测试。

## 3　疑问仓与复现

同基线命令输出 .venv/step3.json，56 passed，13.33 s，8/8、17/30，逐案相等。node --check static/app.js 和 static/replay.js 通过。tests/test_replay.py 验证 599/600 秒边界、重复标记、重启、异人/重复交卷、两次换题、三次 FSRS 结果序列及聊天。主动、答错、聊天共用一张子点卡并保留各自来源。10 分钟后首次复现，无疑问的已学点先排 24 小时，后续 Good / Again。复现答错使实际被测点失效，关联迁移只调整目标卡，不拿邻点成绩给它授信。旧数值错值未保留原输入，迁移入仓按错因待查。

## 4　工作区样板

同基线命令输出 .venv/step4.json，58 passed，14.67 s，8/8、17/30，逐案相等。python -m tools.smoke_browser --channel chrome --out .venv/screens 使用临时 SQLite 和真实 HTTP。1200、390 px 都完成诊断 → 分步预测 → 5/50/80/60 μA 校核 → 标记怕忘 → 引导和测验 → 关联应用 → 重排。首次浏览器交互完成后，退出时临时数据库仍被 SQLite 占用，脚本退出 1。改为显式关闭外层连接，窄屏取消遮图的吸顶栏，重跑两种宽度均退出 0。图为估算，教学时固定 9.2 V、3 kΩ、β=60，饱和压降近似 0.2 V，转折 50 μA。演示取供流上限角度，测验用结电位和判区，未抄题或加入题库。

## 5　课程框架和证据核对

同基线命令输出 .venv/step5.json，65 passed，13.23 s，8/8、17/30，逐案相等。浏览器两种宽度从样板返回框架，核对 14 个子点、掌握与疑问并存、缺证、先修位置和疑问回跳，退出 0。初版只检查队首，迁移错题也给实测子点建卡后，队首可能是新卡。改为按 ID 检查原卡 3 次、新卡 0 次及其来源，保留到期和时钟相等断言。补了并发会话、测验时问老师、无效引用、难题榜与原一级提示泄题检查。原有 35 项测试未改。

完整正确、带样板演算的新学生只能点亮 7/14。region、band、model、impedance、clip、thermal、follower 有足够列。ports、stability、rbe、gain、base 缺独立测验，current、bias 缺定量列。题库中原有的 7 站测验通过与子点掌握分开呈现；不因一站通过补齐任何子点。

## 6　追加外观和交付

保留原亮色，另设黑白灰深色。浏览器 localStorage 只记外观，禁用时退回当前页面内切换。深色用虚实边界、实心和空心工作点区分状态。默认亮色，不自动取操作系统外观。重新运行同基线命令输出 .venv/step6.json，65 passed，20.84 s，教学 8/8、离线 17/30，完整 JSON 相等。无头 Chrome 两种屏宽均跑完，覆盖刷新、选项与演算保留、问答/复习/画像、关键文字对比度抽查和横向溢出检查。截图见 [亮色](docs/screens/framework-1200.png)、[深色](docs/screens/framework-dark-1200.png)、[手机图解](docs/screens/sample-dark-390.png)。截图是脚本操作结果，未经真人验收。

## 复跑

推荐在干净检出和独立环境执行，不使用工作数据库。下面是一套足够跑离线测试和演示的最小依赖。真实模型另按 requirements.txt 和 docs/rag.md 安装。Windows 激活虚拟环境可用 .venv\Scripts\Activate.ps1。

```bash
python -m venv .venv
# 激活环境后
python -m pip install fastapi uvicorn "pydantic>=2.6" fsrs==6.3.2 numpy sqlite-vec pytest
python -m tools.check_delivery
python -m pytest -q tests/test_nodes.py tests/test_replay.py tests/test_example.py tests/test_framework.py tests/test_presentation.py tests/test_grounding.py
python -m uvicorn app.main:app
```

验收脚本先核 SHA-256，再执行全量 pytest 和 evals/run_evals.py --json 临时路径，并对照 evals/baseline-f9c2707-offline.json 的全部结果。只查文件用 `python -m tools.check_delivery --hash-only`。旧 evals/report.json 仅有 7 条教学案例，保留其中历史模型结果，不当作本次基线。手工跑 harness 请指定输出路径，避免改写它。需要复跑浏览器场景时，用已装 Chrome 的机器执行 `python -m pip install playwright` 和 `python -m tools.smoke_browser --channel chrome --out .venv/screens`，无需启动另一个服务。

## 主张与证据

|主张|实现位置|验收观察点|
|---|---|---|
|课程不重建，重启不重复授信|app/skills.py、storage.py、evidence.py|tests/test_nodes.py 检查 36 题唯一归属、先修、身份与旧库两次迁移|
|诊断、画像、Elo 都能改下一题|skills.select_guided、tutor._apply|test_diagnosis_then_history_then_elo_drive_real_next_item 中两类误区分别选 basics_g2 / basics_g1。相同正确诊断下再分别改变历史、评级，检查实际题号和最终判定|
|独立首答和缺列约束|evidence.reserve、consume、decide|tests/test_nodes.py、test_framework.py 覆盖错演算、重复、提示、跨轮、交叉会话、测验中聊天与 14 点证据分布|
|问答有门槛，题面无答案|grounding.py、presentation.py|test_grounding.py、test_presentation.py 覆盖空证据、坏引用、测验来源、乱序、过期题号和越界|
|疑问不沉底，复现用现有练习|replay.py、review.schedule|test_replay.py 验证同点多来源、时钟边界、换题、令牌和重复序列。test_framework.py 验证学过工作区后首次给 dis_g2 波形应用，再遇旧题明确标注重放|
|例题、图、练习、独测、入仓和复现联通|static/example.js、app/tutor.py、static/replay.js|tests/test_example.py 与 tools/smoke_browser.py 同步验证供流上限、隐藏要点、标记、作答和排期|
|框架状态有出处，主题不影响学习|tutor.framework、static/framework.js、static/theme.*|test_framework.py 逐子点对照 SQLite。tools/smoke_browser.py 两种屏宽实走并核对颜色、切换前后的输入与回跳|

## 限制与后续

- 14 个子点全部可定位和排期。课内仍以概念为会话边界，点击子点优先排相关练习，没有相应引导题的点沿用全站流程。仅 region 有完整交互示范。未实现全部节点独立的四阶段课程。每次复现都要作答，但题池有限，不能宣称每次都见到全新变式。band 只有一题高频组态关联练习，不能由此证明带宽计算。
- 工作区样板只是一道题的两项证据，VBC 题内演算允许 ±0.01 V。未传演算的旧客户端不能取得该子点掌握。只有一套独测，同一学生失败或重做后，旧题不能提供新的有效首答；最新一轮可能显示练习通过或待补证。需双审平行题解决，不能靠放开重试。原有测验与其他章节练习的语义近似仍需人工复核。
- 教师对话的引用检查只确认编号合法，不保证生成的每个陈述都有语义支持。无真实模型复测、真人学习增益、真机移动测试或 CI 通过声明。无索引时离线拒答仍能记疑问。旧问答不批量猜测归属。姓名分区没有鉴权，可信本地使用。
- 仅功能分支，未合并、发布、打标签或改真实部署，未向 content/ 添加任何题目。历史模型结果、ce 自报结果和本次脚本测试须分开使用。

## 跟踪文件与 SHA-256

覆盖整个 Git 跟踪清单。文本按 LF 计算以兼容 Windows 检出，PNG 按原始字节。仅 DELIVERY.md 自身的对应行先把摘要置为 64 个零再求值，以避免循环。校验器也检查 Git 跟踪路径是否增减。工作数据库、临时报告、虚拟环境和本机凭据均不随分支交付。

<!-- file-manifest -->

```text
e86f32d419b3c5bd545b0773686a2d04b7f556e977aecb437b342abd9b2f7e58  .env.example
6445a43ccf9ddee18e7dfd2374245d3262864fc1bb7df226797afd5d65410eff  .github/workflows/ci.yml
5f7028d8d467705f04cb4899244578d751de721e4248c616578f588c0a45e3b2  .gitignore
57df3efc323681f4246803c6368092ac1ed00db72e2577da36d55dbf81b05829  CONTRIBUTING.md
c9d9f246a92491b78061ddce5c9c9a19be8f2a055546d9de0ea4365f777d73c0  DELIVERY.md
d8bbcb34c065652135ef6855da4b498d4d7e3d537b139fb468459b795bf491ec  Dockerfile
18b30e4aa80beefe5d479991b2a00f22c6a4b6664efd3e9fcdf875941dada94f  LICENSE
f1a48c4024b47afb32ed7effd0f397d15915e2abc2c465ca8f12044f74d9398e  README.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  app/__init__.py
f2e62646af9142b77dad3ef6110f2e3855778d5aff0b79dd383250fdb8bd0ba3  app/elo.py
8a4d73eb78a3afdcd4e4caca9c3e8c7d0a4a393eb5b7284a2566e188f09c0644  app/evidence.py
46e69035a67e35b289ae76046762615159debe1aaadebd3442d58f8ef59c817f  app/grounding.py
8daa53df345d0d4d6c53236e7a47b8f7a3f20a4b05220a18057823e18900bc5c  app/knowledge.py
7cc4ebc13daee60958690fa2354525cd4f6d4dcaf329b5f4be70fdcca496199c  app/llm.py
0a0829e7e552c8a77b5e5335a62e221ac160c783f8c61230ea4b7c47e12a1fe5  app/main.py
a9443d38724210f759539730cfaac12fc17c7941363549b4f64b44e4883ab068  app/presentation.py
6f6122000397fa7edfacce05a0739dc1497e3e3c1efa6a3ab7c30f38443d56f9  app/rag.py
c8d59d884ddd9f3f378ed255f560c1587591abae6475b3e5de5f902fb6f18d65  app/replay.py
9c5f012c071b329641993e672af72ca0c69817e6c5cdf4792623e92f99635fb4  app/review.py
b0d73add1c9bc2246f773f35bb9f5bec0120dc0ed7c70fafacb25fa490ee5a11  app/skills.py
bf30841f6ec673ceeb651744b99e872b2767b009260cefcecb455a664c0c0fdd  app/storage.py
e3dc3212076fe0502c83d65445e7c9eb9f666c7e5b0fb1e39a86e66ab62b4e28  app/tutor.py
23f6bfbff970123b845daaf69b1b5525ff661e5d0b389ba0e05126103d968f43  content/bjt.json
16d1a176563ee6294eb84e1d08f917ffc4078f411699f0ce3e4d4ba938d44340  contracts/api.md
1ec55e3b13b7cf9bf16319213dd1516bb4d762d35abd63e445e5a0983a9dd8cd  docs/bjt-materials.md
824575a44e42823b7cd19b3e281a664704de5efd617f4ff5072b0dd13129a907  docs/design-subknowledge.md
faa07ff92ea1587a17cc40de49892cceb8cfa14551647e9156ff257e70495887  docs/evals.md
199a0d95738a0098c696f26cf31c2f8baab0067053965f882fb8c6ef8322c43a  docs/handoff.md
4fe2ded3e988953b563d7c146d0cec398b40153ddcdc754fda156abb6f3fd5fd  docs/implementation-plan.md
98b07838182a3309902c94f557cfaa12fca1179b5ba8096aa079315675abc8bf  docs/learning-path.md
fba86b52435b9c5e7c667b8855af53ceac74726d90088a0955391f8a0cf20927  docs/rag.md
7550f7cb09fd0953fcff89a49307bc6d066c02af4f91839b51603aa153faa55c  docs/roadmap-opensource.md
c21130f56394523352ceec1907808bba2c96fb9885eea2995a79362f25e7de93  docs/roadmap-v2.md
ba0eb4ac3f07c3b41fe716c48fc45174776589ed6fa08388f17a146807627cbe  docs/screens/framework-1200.png
d4a921da80fe66bda50e0b31ea0462255135bc7f5f5dd2cc0ad36cf8525da4af  docs/screens/framework-dark-1200.png
52efec1d218da22b04e0858597a6894ba2217464820957d622bf734972e0ba65  docs/screens/sample-390.png
d83737dc7726aee80c0a458660c8d23b0b9a98a04a6b0033a35059f87a18cb03  docs/screens/sample-dark-390.png
81889238dc3fd329f7f1a9f768ff395017d76d8da493c7d327aff212abdc7fa3  evals/baseline-f9c2707-offline.json
253fb0100824658a75edc82d5c57faa42368581857ada5d0795faeb6b1ade4c6  evals/golden_explanations.json
e0d862248c92bf46c09c7fb35d35458fd32d3747fe41ed1febd63a3e65e08892  evals/rag_cases.json
ab98fd85a188d66f6c563fcdb9ba04811f53393d7685b013cfad388062ef0d72  evals/report.json
e6ad2797364bef8db675b1af05004a135715c3d08c4b1670745fc81c68df9eb4  evals/run_evals.py
c6493e5acdc1b4b86fdd240439e49ac4bf7021434c0e10dddc253f8fe899d934  evals/teaching_cases.json
0d96ccba9e06096a12e3ae1dde407769dbe77ce18228bc67fb070da84d348e4a  requirements.txt
877f10a9b0d53d118adeb99ed7691cc23bf380c1e46a6fde613385cb489f8977  static/app.js
b04a2fe173840c62a2d3f4c922062df9482187c9558792988295bd1345c39bec  static/example.js
277e105fe656f4cb748f8d575c7773c909528ebef950fb9c4489d162e446d747  static/framework.js
45d5becfd52d0df3a95c0084d1e8344e06c80a4ed38b11014f6472178e345c13  static/index.html
2e505b2783e9116c9a6c95af60e3fd4fbc2b72cb43c128975180b9bd9a3b81f5  static/replay.js
dd5521e6e6287840bb1d2d277b17039df8b6e2a5437979b87c9266d41029814c  static/style.css
4e651f1a68677a6fdecb053ac88fa8f65dc7f6047ee8f61d67c3fe26ea594f6f  static/theme.css
4ea9375569fe6220a7a7ecbac834ef29b8babc473e12d75ca8870450161d6e8f  static/theme.js
0b756317c233a1cc4a3a4b57873350ea58cf68e311c64e560f33710da56884f6  tests/test_draft_items.py
f77136d99bd4b1df2b475f703f3c8dcd6dae247ee69e88d026345f86ab343ec0  tests/test_elo.py
ab408e6986cad70a1b86bc3bb4c02c9fef592dbb7b69ab11a4953a48033c365d  tests/test_evals.py
4e6bfff99deed447f88e43c357e176e9ac1e681f7f7f22db7be281516a2cf936  tests/test_example.py
c06d4dbf8f6d8f6deb4b7e505aa9e761853754afd11b1a584184fb263d7411fa  tests/test_framework.py
2d0f25241ea9f64f2a254df204eccd031c92036fd07662b9fc413ee7668af535  tests/test_grounding.py
8682afd43ef6cb713ef7a10d971280989aa375eecec3dbb15a9271c72ba8dc79  tests/test_llm_judge.py
c7b42f3c23108a2fef3b47595e85cde0df03ad44d937f8c1da01fd5ce8cefbe7  tests/test_nodes.py
bdaca1142805113413d1f0809deef5d5812eaf3b3b09b012e904a444eb2d75cd  tests/test_presentation.py
3f4f829cd1ba11a288d9fe6a665d12959667537129f2e719878f8fcfdef65297  tests/test_rag.py
c0d3cae89212dcb733ed342d7981aac2a140a5af3c56b2c2ab7b64f39f4a26b3  tests/test_replay.py
82e112d8b4cfc1f2fd74c722a7b9762b40a6dc68dafbfed24e60357fcde65608  tests/test_review.py
cb0d6df570e917b2e0ac47f1a3ba014a81664b0b70fec962d1111974af365f9c  tests/test_tutor.py
b2ee2909834bf23ad3c0f6ee6915583616c31a8ec5a06fe960b5a2dac12e9638  tools/build_rag.py
92fd167cef2ca1b019f87db07010d8153c37fd07d038da28067dc94d8d3aa775  tools/check_delivery.py
4bec2f3b7f902b3557d0386c94e7e76eb118e319f4c350b0967bd8328756c4b7  tools/draft_items.py
55b976eedf459b53d800128edeae88acce1b88769b10301ed4b76a5181ff5212  tools/smoke_browser.py
```
