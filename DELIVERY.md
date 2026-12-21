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

## 7　追加减字、页面跳转和独立审美复核

独立审美代理使用 product-design:audit 和新安装的 frontend-design、web-design-guidelines，先看旧版，再复查新版和修复图。具体意见、参考页面、改前与改后截图在[界面评审](docs/ui-review.md)。从学生视角把「接着学」「看依据」「处理疑问」分到不同层。课程只留一个主操作，目录按站展开，图标指向子点、先修、排期与画像。课堂收起自评和推导，手机分图切换，桌面并排联动。疑问仓一次只显示一道复现，饱和失真题交卷后才显示削平波形。

- 迭代中网页脚本发现亮色背景偏离原值，已还原 #f4f7f4。第二轮审美复核发现例题底栏遮挡风险、复现后标题裁切、封面波形贴字、参数断行和灰阶选择不明显。改后代理检查五图，四组问题均已解决。又将 320 像素的状态换到第二行，信息键与标题同行，新增位置断言。
- 第 7 步最终 `python -m pytest -q --tb=short` → 65 passed，21.48 s。`python evals/run_evals.py --json .venv/step7.json` → 8/8、17/30，完整 JSON 与第 0 步一致。所有静态 JS 经 node --check。浏览器命令同第 4 步，1200、390、320 px 三个临时学生均跑通，退出 0。移动视口高 960 px，另有增高视口的题卡局部截图，保留真实底栏整屏作为可见性证据。
- 更新了本分支新增的浏览器剧本。原「再练本站」「开始第一题」改由首页推荐入口直接进题，先修和标记改为先展开再操作。保留对答题、演算、排期、跨页、对比度、无溢出及切换不丢输入的检查，增加目录开合、图切换、对勾、参数整行、复现前无波形、答后可见、回列表次数和窄屏按钮边界。基线 tests/ 下所有原测试保持原样。三轮视觉检查均为代理审阅，未替代真人试用。

## 8　临时分享与中文衬线体

独立启动 tools/share_demo.py，临时数据库、访客 Cookie、按用户校验学习记录和会话。访客端关闭在线模型。tests/test_share_demo.py 跨进程验证两位访客不能互看记录或使用对方的课堂，原数据库不会创建。只开放访客端口，分享地址及二维码不写入仓库。说明见 [交接](docs/handoff.md)。课程宋体子集随站点发送，附 OFL 许可。

与基线同命令输出 .venv/step8.json，66 passed，20.02 s，教学 8/8，离线 17/30，逐例相等。本地 Chrome 1200、390、320 px 完整流程通过。首次隧道请求限流，稍后重试成功。系统代理访问临时站点 TLS 中断，浏览器仅对该域名直连后，三个宽度均获 HTTP 200 并验证访客身份、字体加载、首页无横向溢出和首题入口。未在实体手机或微信内验收。

## 9　DeepSeek 教师与 BGE 恢复

原服务 8000 与访客端均未启用模型，最初没有本地索引、模型文件和 sentence-transformers。三个课程问题均返回 offline 且来源为空。本轮添加两个独立的本机遮挡入口，密钥只保留在进程内。个人 8016 使用 deepseek-flash，验证一次固定课程问题获非空答复，未带真实对话。公网 18631 使用独立的共享上限，所有访客合计 20 次，每次最多 400 输出 token。仅对已检索到证据的主动问答扣减。没有开启通用付费判分，没有重跑 30 份付费金标。个人验证和访客配置分别记录，未把模型接入等同于回答质量验收。

- 同基线命令输出 .venv/step9.json，联网模型下载期间离线回归 70 passed，25.27 s，8/8、17/30，完整 JSON 与基线相等。tests/test_deepseek.py 等四个模块合计 15 通过。模拟 42 个并发请求只有 20 次到达模拟付费端，超时也扣减，同主机名重启保持限额。空依据、开放题判分均未消耗访客额度。
- 同第 4 步 Chrome 入口，三个宽度完整交互均通过。新增三条示例，按下只填入，点击发送才请求。浏览器用模拟的带引用回复验证单次提交、展开依据、疑问回跳。真实公网站点另以 HTTPS 确认老师模型和剩余次数，未用它重放任何学生对话。
- 依赖安装使用 CPU 版 torch 2.9.1 和 sentence-transformers 5.1.2。下载遇到限流和慢速，用分段下载并与上游固定版本比较。向量模型 BAAI/bge-large-zh-v1.5 版本 79e7739b6ab944e86d6171e44d24c997fc1e0116，权重 SHA-256 为 bf84a56fb045c24e090495195584a3922c3e4204107f0bba8b79c11f67a207f2。重排 BAAI/bge-reranker-large 版本 55611d7bca2a7133960a6d3b71e083071bbfc312，权重 SHA-256 为 c5ae4e262c60ed2fb507ec587358285377ec36ee0a2e6da029f0534272b06d36。权重、临时分片、运行数据库与额度文件不跟踪。
- 真实 CPU 执行 `python -m tools.build_rag --check`，独立临时索引 57 块与 57 个向量，原始检索 11/11，含两个离题拒答，验证后原子上线。本机 rag.db 的 SHA-256 为 1dca1cd780b70abb4954518ff0422aa0a0f5834b13f75c116e61fe577ec0b527。rq10 原始首条是 q_t2，教师通道必须继续过滤测验。另跑 `python -m tools.check_teacher`，经过实际阈值和独立题过滤，4/4。Re 命中 q_d1 与偏置概述，NPN 判区命中 basics_g1、basics_d1 等，共射反相命中共射概述，红烧肉无依据。真实 CPU 重排在本机并行测评时需数十秒，未测高并发。详见[教师接入指南](docs/teacher.md)。上线后从原公网地址创建空白匿名访客实测离题请求，首次含加载用时 60.0 秒，HTTP 200，no_evidence、0 来源，访客次数保持 20。个人和公网均读到索引。未额外调用访客付费模型。

## 10　「你是谁」与课程提问分开处理

原来所有消息在显示「正在查课程资料」后进入同一检索流程。身份介绍没有相应课文，还要等待首次加载。现用 `static/chat-help.json` 定义七类完整意图，浏览器和 Python 读取同一份内容。身份、问候、使用帮助、课程范围、疑问仓入口、致谢和道别不做课程检索、不调用模型、不写入疑问仓。「你好，三极管是什么」等混合问题仍需课文依据。新版后端保存短答，按原规则登记独测期间的帮助，构造课程追问时跳过寒暄。

- `python -m pytest tests/test_chat_help.py -q` 的 20 个用例通过。模拟访客配额在通过 HTTP 接口问「你是谁」前后均为 20。完整 tests 目录 90 项通过，30.17 s。Starlette 提示测试客户端将调整 httpx 支持。没有改动旧单测。Windows 沙盒不能读取 pytest 自建的部分缓存和临时目录，改用项目下独立临时目录，关闭 pytest 缓存并通过临时 fixture 为每个用例提供独立 tmp_path。用独立临时库运行 `evals/run_evals.py` 的 main，输出 .venv/step10.json。随后在能正常读写临时目录的环境直接运行 `python -m tools.check_delivery`，96 份文件哈希一致，原生 pytest 90 项通过，29.85 s，教学 8/8，离线判分 17/30，逐案与基线相同。未调用付费判分。
- `node --check static/app.js` 通过。以模拟 DOM 和请求计数器执行发送函数，旧服务模式下 6 条快捷问题均未发出聊天请求，混合问题发出 1 次。新版模式发送给本地后端保存，快捷问题均不显示检索中的文字。
- `python -m tools.smoke_browser --channel chrome --out .venv/screens` 在临时数据库和离线 Chrome 通过 1200、390、320 像素三套交互。先走真实本地接口，随后模拟旧版状态核验目录与疑问仓链接、无多余请求。初跑刷新时切回默认学生，重新选择原测试学生后核对了已保存的「你是谁」。
- 运行中的个人和访客进程保留了内存密钥。刷新旧页面即可取得新版脚本，只有这几类页面内提示在旧进程上不持久化。下次正常启动新版进程时启用服务端分流。HTTPS 只读核对脚本及规则均为 200 且与工作区逐字节相同，访客剩余 20。公网浏览器自动化的审批服务曾返回 403，内置浏览器连接超时，故公网不作实际发送验收。未记录临时网址、密钥或访客身份。

## 11–12　个人学习助手和访客长期记忆

先提交 [docs/design-personal-assistant.md](docs/design-personal-assistant.md)（42b91c8），再实现。基线是第 10 步的 47fb322。最新选择覆盖第 10 步的专用入口行为。个人版和访客版都让模型生成日常交流，问候也可能计费。访客共用原主机名 20 次上限，单次最多输出 400 token。普通课堂仍提供本地问候。学科问题继续先查课文，错题只给误区线索，掌握和复现判定不交给模型。

六类表达偏好按学生存储，识别明确的长期要求或手动设置。近期对话、偏好、疑问仓与掌握证据分离。偏好变更会更新上下文版本，迟到的回复不能重建旧记忆。新对话保留偏好和学习记录，旧聊天仍在服务器。查看、修改、忘记、暂停均通过面板操作，无需一次额外的模型提炼。回忆时把相关疑问的原话摘录显示给用户，模型只收到提取的话题和复现事实。当前消息和最近两轮仍可能包含用户自己发过的原话。

- `python -m pytest -q --tb=short` 离线全量 109 通过，50.73 s，1 个 Starlette 测试客户端的兼容性警告。新增 19 项，未删改旧断言。初跑加入原话摘录断言后发现，较新的无文字错题会遮住到期疑问。按到期、是否有笔记、时间排序后复测通过。
- `python evals/run_evals.py --json .venv/step12.json` 教学 8/8、离线 17/30，全部案例与第 0 步 JSON 一致。真实判分未重跑。独立的两服务脚本在临时端口验证启动、配置、访客暂停和两端退出，未使用真实凭据。
- `python -m tools.smoke_assistant --channel chrome --out .venv/screens` 在 1200 和 390 像素下使用模拟教师完成自然问候、聊天记偏好、重开对话、回忆、面板更正和遗忘，检查实际发往模拟端的消息。`python -m tools.smoke_browser --channel chrome --out .venv/screens` 在 1200、390、320 像素复跑旧闭环通过。第一次在手机宽度发现切换学生后仍能点击旧目录，加载时清空旧目录并禁用展开，原脚本保持不变。
- `tests/test_guest_memory.py` 在独立进程验证同域重启保留、换域拒绝、身份撤销、三浏览器并发隔离。模拟访客提问一次后重启仍剩 19。默认临时，新建长期档案需本人确认，原临时数据不会转入。凭据固定 180 天，到期或退出后不可凭姓名恢复。服务端历史数据仍保留，暂未提供跨设备恢复或自动销毁。
- 经确认，本机备份个人库后正常关闭两个旧窗口，保留分享隧道与额度账本。双端窗口只在进程内接入密钥，没有自动付费试问。只读访问确认 8016 返回 personal、18631 和原公网 HTTPS 返回 guest，模型均为 deepseek-flash。新匿名浏览器默认无已存偏好，面板六项可读，脚本与工作区一致，核验时访客仍余 20 次。配置与界面验收不代表真实回答质量。单独运行方式、数据保留范围和故障定位见 [docs/teacher.md](docs/teacher.md)。

## 13　统一分享入口，修正能力询问与响应延迟

本步从 99daff5 继续。把「你除了会现电还会什么」送入旧版，使用本机真实索引、临时学生和替代教师，冷启动 28.275 秒、再次 9.611 秒，两次都未命中证据，教师调用数为零。原界面等待文字靠关键词猜测，不能证明模型在生成。新版优先识别完整的能力询问，示例原句两次本地处理分别约 14.6、13.7 毫秒，均不检索且只调用一次模拟教师。含专业追问的混合句仍需过证据门槛。未进行真实付费试问，以上不代表外部生成或手机端到端耗时。

- 入口统一。访客右上角打开个人中心，可查看档案类型、剩余次数、已掌握数和到期复习，进入记忆、画像、疑问与复习。画像页也可修改偏好。临时档案不会自动转长期，启用时另建空档案。普通离线分享也有这些入口，付费生成仍需本机明确启用。交接见 [操作手册](docs/teacher.md)。
- 课程检索。双端及访客教师启动后在后台预载已安装模型。CPU 重排按长度分批，每批 4 条，恢复候选顺序后排序，保留原候选量和阈值。本机两次对照的前五来源顺序不变，NPN 样例 9.064 → 7.504 秒，Re 样例 35.944 → 26.493 秒。样本有限，专业题仍可能等待数十秒。用响应头 Server-Timing 区分 retrieval、deepseek 和 total。
- 验收。隔离工作库、禁用真实模型密钥，`python -m pytest -q` 127 项通过，有一条 Starlette 测试客户端弃用提醒。未改旧测试。运行 `python evals/run_evals.py --json .venv/step13.json`，教学 8/8、离线判分 17/30，与第 0 步 JSON 逐案一致。用实际索引遍历 evals/rag_cases.json，要求目标概念进入前三或按预期拒答，11/11。付费判分跳过。
- 浏览器验收。首次请求拦截方案在导航超时后改用本机回环服务。`python -m tools.smoke_guest_center --channel chrome --out .venv/screens` 在 390 深色、1200 和 320 浅色通过，核对每个新浏览器的空偏好、显式开启、保存称呼与图解优先、刷新续用、三个跳转，以及截图问句只消耗一笔模拟额度。公网只做 GET，原域名已返回新版页面、匹配的两份脚本、空白六项偏好，启用后读到剩余 19 次。未做真人手机验收。

## 14　自选练习、存档与定时复习

本轮基于 f6c88dcaf397601e5561fec705ef73be833f2f8a。需求和交互边界见 [自选学习设计](docs/design-flexible-learning.md)，复跑方法和入口在 [交接](docs/handoff.md) 与 [操作手册](docs/teacher.md)。

- 先核对题量，每站 1 道摸底，2–3 道引导，1–2 道独测。保留推荐入口并提供自选站点和阶段。单站不足 5 题时明确显示实际题数，跨站练可直接选 3/5，批尾按需取下一批，同一会话不重复计题，加练永不占用独测题。诊断、示范、错后重试和引导都可跳过。跨站取题按关联度，作答按实际知识点记录，独测回起始站。未完成的测验没有通过结论。暂停保留当前题，结束后不能恢复，均不清除曝光。禁用提示与首答规则保留。
- 整理资料。问老师支持历史、继续、重命名、分项目、归档恢复和问答存笔记。旧偏好版本的对话可查但不重新注入模型。独测期间主动查阅知识库详情需确认，确认后计作有帮助。疑问页支持勾选已有疑问、折叠条目、编辑和关联复现，版本冲突时保留旧内容。项目笔记不参与课程检索。
- 提醒。使用设备本地时间，站内默认关闭。每天显示一次，答题中暂缓，页面关闭后须导入带闹铃的日历事件。图上第 1、3 天是示例。实际复习沿用原 FSRS，未修改评分或启用优化器。
- 迭代。独立界面审核指出勾号容易被误认为已答对，示范滚动后退出难找。改为提交前单选圆点，结果用圈勾或圈叉和文字，退出固定在顶部。原浏览器脚本首次发现独测切换时旧提示短暂残留，改成点击后先撤掉旧题，再等服务端响应。未删改旧断言。
- 验收。隔离 SQLite、禁用真实 API，`python -m pytest -q` 151 项通过，原有 Starlette 弃用警告 1 条。`python evals/run_evals.py --json .venv/step14.json` 教学 8/8，关键词判分 17/30，全部 38 项与 evals/baseline-f9c2707-offline.json 逐案一致。真实付费判分跳过。
- 浏览器。分别运行 `python -m tools.smoke_pace --channel msedge --out .venv/screens` 以及同参数 smoke_library、smoke_browser、smoke_assistant、smoke_guest_center。个人助手 390、1200 宽，其他四套均在 320、390、1200 宽通过。真实回环 HTTP，模型与学生均为模拟。实际检查了 5 题练习中断后刷新回到第 3 题、跳过重试、再来 3 题、页面引用和复现、提醒去重、日历文件每日规则与闹铃、归档恢复和个人笔记编辑。未在真人设备验证系统日历通知。
- 上线。原分享隧道保留，按本次授权重启访客服务，临时身份结束，长期档案增量迁移。新匿名浏览器从公网只读检查新入口、四组空白档案接口和六份页面资源，与本地文件一致。没有自动试问。

## 复跑

推荐在干净检出和独立环境执行，不使用工作数据库。下面是一套足够跑离线测试和演示的最小依赖。真实模型另按 requirements.txt 和 docs/rag.md 安装。Windows 激活虚拟环境可用 .venv\Scripts\Activate.ps1。

```bash
python -m venv .venv
# 激活环境后
python -m pip install fastapi uvicorn "pydantic>=2.6" fsrs==6.3.2 numpy sqlite-vec pytest httpx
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
|低密度导航、图解和复现结果|static/icons.js、style.css、app.js、example.js、replay.js|docs/ui-review.md 逐条比对，tools/smoke_browser.py 核验三种视口下实际点击与位置|
|个人验证和访客费用分离|app/deepseek.py、visitor_teacher.py、tools/private_teacher.py、guest_teacher.py|tests/test_deepseek.py 和 test_share_demo.py 核验一次请求、访客隔离、并发上限、重启与拒答不扣次数。tools/check_teacher.py 检查真实资料过滤结果|
|第 10 步普通课堂问候不扣费，混合问题查课文|app/chat_help.py、app/tutor.py、static/chat-help.json、static/app.js|tests/test_chat_help.py 验证配额、上下文、独测保护与混合问题。tools/smoke_browser.py 覆盖新旧服务上的快捷回复和入口|
|专用助手自然交流、按需记忆与遗忘|app/assistant.py、memory.py、static/memory.js|tests/test_assistant.py、tools/smoke_assistant.py 核对传给模拟模型的偏好、疑问、错误归属、测验保护和撤销|
|访客自愿持久化与旧限额|tools/share_demo.py、assistant_pair.py、app/storage.py|tests/test_guest_memory.py、test_assistant_pair.py 核对多浏览器、多进程、临时与持久库分开及暂停|
|问句分流与访客个人中心|app/assistant.py、app/chat_timing.py、tools/share_demo.py、static/memory.js|tests/test_guest_routing.py 与 tools/smoke_guest_center.py 核对自然对话、课程取证、耗时、档案和额度|
|自选阶段、暂停与真实题量|app/tutor.py、learning_options.py、static/pace.js|tests/test_learning_options.py、test_pace_api.py 和 tools/smoke_pace.py 覆盖可跳过、曝光、批次、访客与进度|
|对话归档与项目笔记|app/library.py、memory.py、static/library.js|tests/test_library.py、tools/smoke_library.py 验证隔离、归档恢复、问答收藏和测验保护|
|疑问页、曲线与每日提醒|app/notebook.py、main.py、static/notebook.js、recall.js|tests/test_notebook.py、test_pace_api.py 和 tools/smoke_pace.py 验证条目、冲突、排期不变、时间设置与日历导出|

## 限制与后续

- 14 个子点全部可定位和排期。课内仍以概念为会话边界，点击子点优先排相关练习，没有相应引导题的点沿用全站流程。仅 region 有完整交互示范。未实现全部节点独立的四阶段课程。每次复现都要作答，但题池有限，不能宣称每次都见到全新变式。band 只有一题高频组态关联练习，不能由此证明带宽计算。
- 工作区样板只是一道题的两项证据，VBC 题内演算允许 ±0.01 V。未传演算的旧客户端不能取得该子点掌握。只有一套独测，同一学生失败或重做后，旧题不能提供新的有效首答；最新一轮可能显示练习通过或待补证。需双审平行题解决，不能靠放开重试。原有测验与其他章节练习的语义近似仍需人工复核。
- 教师对话的引用检查只确认编号合法，不保证生成的每个陈述都有语义支持。第 9 步单独复测真实检索与一次接口连接。无真人学习增益、真机移动测试或 CI 通过声明。无索引时离线拒答仍能记疑问。旧问答不批量猜测归属。姓名分区没有鉴权，可信本地使用。
- 仅功能分支，未合并、发布、打标签或改真实部署，未向 content/ 添加任何题目。历史模型结果、ce 自报结果和本次脚本测试须分开使用。

## 跟踪文件与 SHA-256

覆盖整个 Git 跟踪清单。文本按 LF 计算以兼容 Windows 检出，PNG 按原始字节。仅 DELIVERY.md 自身的对应行先把摘要置为 64 个零再求值，以避免循环。校验器也检查 Git 跟踪路径是否增减。工作数据库、临时报告、虚拟环境和本机凭据均不随分支交付。

<!-- file-manifest -->

```text
e86f32d419b3c5bd545b0773686a2d04b7f556e977aecb437b342abd9b2f7e58  .env.example
6445a43ccf9ddee18e7dfd2374245d3262864fc1bb7df226797afd5d65410eff  .github/workflows/ci.yml
ed281b0955d812db139cc0e746eac795b279a70c85a07b7d7156fa93f29e0306  .gitignore
57df3efc323681f4246803c6368092ac1ed00db72e2577da36d55dbf81b05829  CONTRIBUTING.md
9e5b56cab2f92074b160ca6a4074854f3da8b38ed406c301834663589110deee  DELIVERY.md
d8bbcb34c065652135ef6855da4b498d4d7e3d537b139fb468459b795bf491ec  Dockerfile
18b30e4aa80beefe5d479991b2a00f22c6a4b6664efd3e9fcdf875941dada94f  LICENSE
eb2d8442251ce29886545004ce320b292493f65595f98e65476a6a5f84e4af52  README.md
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  app/__init__.py
70d16797972bf7f21bafc1655fef9f2623442376e6323d15d3a7ec973d8cef4f  app/assistant.py
9252e0230d6a45c97abe8f745ade8aa4f627d2d89874703855c845e0a6235858  app/chat_help.py
6dddd6d5ff25f25eb483711affe8d7b031554460c11ff6ba31d50178581dc548  app/chat_timing.py
5df27cc275e9376ef00c1704a91fc72cbb7bfb9a30c054c66aebc1a5fedbf49d  app/deepseek.py
f2e62646af9142b77dad3ef6110f2e3855778d5aff0b79dd383250fdb8bd0ba3  app/elo.py
8a4d73eb78a3afdcd4e4caca9c3e8c7d0a4a393eb5b7284a2566e188f09c0644  app/evidence.py
31a75854bfc871e04415fa57f7ddb3391129fc5209b6ec8369023f17bbdf84d9  app/grounding.py
8daa53df345d0d4d6c53236e7a47b8f7a3f20a4b05220a18057823e18900bc5c  app/knowledge.py
e5b9c45fb18a363dcda7ac418eb51d1200903928d89882803a548a650ac2a998  app/learning_options.py
b56fbe13a5fc9601c853865fedb76ace42bfeb666aea44f13d472be5221b410f  app/library.py
58cec3b9dd1fe6e82018eb23aa8f844fe316a630ba740d7af433f06c5481ace8  app/llm.py
3ebbbff53ceb145b0a064ff84e54dec752058f6002d95bf60007a3b5f5d6742f  app/main.py
acea728cd69424ec93d4d95b4dd10c01771e766bd5d989f4b959bbeeb37032be  app/memory.py
77173722ad59429cdcf54518c469218173960cbb9638a4c9b0e716e50f0320d6  app/notebook.py
ef540e498ae3e32aa25e04b2533e50bf9bca6a34e57e9ba4856cf22cf1950268  app/presentation.py
967087acd227b71790a315ca31ffed4390c314e99066536ebf0a0dc26ce8fae0  app/rag.py
4e17bedd21a54619a9263388a96c3e22bca541d2da83f6c8b501d1abb6cae58d  app/replay.py
9c5f012c071b329641993e672af72ca0c69817e6c5cdf4792623e92f99635fb4  app/review.py
b0d73add1c9bc2246f773f35bb9f5bec0120dc0ed7c70fafacb25fa490ee5a11  app/skills.py
c6087e5b2e5a8e2feeb6b93bcbff48b7f89b7426895687018086531f224c607a  app/storage.py
b9ffe0c1737caa4f2ce13b1073d305436b096cce5f973b60de3b6b5a5ea9c648  app/tutor.py
be49199d9b763c681f58d380468027a5f48cd48a6eeca5d2dfa472584a5d60d0  app/visitor_teacher.py
23f6bfbff970123b845daaf69b1b5525ff661e5d0b389ba0e05126103d968f43  content/bjt.json
2dab2596b4106ebc10a0af48e1f319a1e9426c306381594f1be7ba902fb8771d  contracts/api.md
1ec55e3b13b7cf9bf16319213dd1516bb4d762d35abd63e445e5a0983a9dd8cd  docs/bjt-materials.md
237adb4778b6e3d7b44746b378beb678d8d7d059ba97d344518bd5894e822fd6  docs/design-flexible-learning.md
74c0385ea1e0c81f660af11522751e45e7f1cff71b11995022de43322c66af66  docs/design-personal-assistant.md
824575a44e42823b7cd19b3e281a664704de5efd617f4ff5072b0dd13129a907  docs/design-subknowledge.md
faa07ff92ea1587a17cc40de49892cceb8cfa14551647e9156ff257e70495887  docs/evals.md
d0e1e28bf3761c69ee8060742403dd341b30f567e56c0fc7e71c7f672066fa1c  docs/handoff.md
4fe2ded3e988953b563d7c146d0cec398b40153ddcdc754fda156abb6f3fd5fd  docs/implementation-plan.md
98b07838182a3309902c94f557cfaa12fca1179b5ba8096aa079315675abc8bf  docs/learning-path.md
fba86b52435b9c5e7c667b8855af53ceac74726d90088a0955391f8a0cf20927  docs/rag.md
7550f7cb09fd0953fcff89a49307bc6d066c02af4f91839b51603aa153faa55c  docs/roadmap-opensource.md
c21130f56394523352ceec1907808bba2c96fb9885eea2995a79362f25e7de93  docs/roadmap-v2.md
ba0eb4ac3f07c3b41fe716c48fc45174776589ed6fa08388f17a146807627cbe  docs/screens/before-1200.png
d83737dc7726aee80c0a458660c8d23b0b9a98a04a6b0033a35059f87a18cb03  docs/screens/before-sample-dark-390.png
81711cc19c14a2bd2694a23eb14fd79805f08907f6375ce61f8faea2725a4464  docs/screens/circuit-dark-390.png
2f3c73f07dc26564cd3a61cb1eef9d7140f3ed74028fcd12570551d60ad703af  docs/screens/doubts-dark-390.png
0b3ea227c6280278a774b93ccaafafcbd81f2ae8b24ccb4eca349b0e4ab12186  docs/screens/framework-1200.png
666bcc113610605deff043861a8e85f105e9b51cc8afc96c8ffeff5ab3e43c51  docs/screens/framework-dark-1200.png
c76e27cf5ef0ce24c0f66b51d3bbfbded01868917c121479e965b5d6041dcd95  docs/screens/framework-dark-320.png
6fbc0fbc8834a91cabea343daefb3b4988de26a0b6c97677db1bd38142ab09cc  docs/screens/framework-dark-390.png
319311bd61dcaede49a1381475ff1db0c7b5114753c8b684386ca8c9d8a0f3c8  docs/screens/guest-1200.png
923bfdb5e872b3ced93e83b44f677ce14336becf7cd828bbd6126c4083ebf5e0  docs/screens/guest-390.png
8a66c418eb7c1508d0a516ea8898f298a630685b3c1a852daf52fc03ef953cee  docs/screens/practice-dark-390.png
a0c12cdcd31a7c4e612ed05ccfe82e50f8f6f114a88717e14687774fefd10e7a  docs/screens/sample-390.png
407963c6c011c4b324cbda1364c51441e576af4835bae90255dc2880dfd8e0a7  docs/screens/sample-dark-390.png
8587c46b666e67beaa057f3455a049eef3cdefdc2acc4a7a7825e03df0d0ee37  docs/screens/study-dark-390.png
b2ca0538014112e7d16f82d1d63166c083fe35ccbe26166b1cfb14323b750518  docs/screens/warehouse-dark-390.png
809f6e2e16a14b317c03011133be44b610e590b28641e7c49cdcc0ef788162ce  docs/teacher.md
55389ddf569a020e76cbb88a9d3b03d5f8c1ad54e5bed756f3dc9a8b9316b03f  docs/ui-review.md
81889238dc3fd329f7f1a9f768ff395017d76d8da493c7d327aff212abdc7fa3  evals/baseline-f9c2707-offline.json
253fb0100824658a75edc82d5c57faa42368581857ada5d0795faeb6b1ade4c6  evals/golden_explanations.json
e0d862248c92bf46c09c7fb35d35458fd32d3747fe41ed1febd63a3e65e08892  evals/rag_cases.json
ab98fd85a188d66f6c563fcdb9ba04811f53393d7685b013cfad388062ef0d72  evals/report.json
e6ad2797364bef8db675b1af05004a135715c3d08c4b1670745fc81c68df9eb4  evals/run_evals.py
c6493e5acdc1b4b86fdd240439e49ac4bf7021434c0e10dddc253f8fe899d934  evals/teaching_cases.json
2ee370f627f7bd094dad5b2009b392921c1cdf5f24c973c6c4e7158214cddc8b  requirements.txt
5e0da210fb04058a8c0087985d2d456b931c2579811a49655721d3cf0c36b6d6  static/WebSong-OFL.txt
8a0729cd03aa63cbdc1ccfc8a8ca473adf6fb4e289c735693fc779fdc71388ff  static/WebSong.woff2
dc32c92e2064a6e569f386edd5d33b637ab873f4f63f704d4642752543ebef78  static/app.js
1a2e3f4cb4a1d5bdcd4217aeafd20a5eb496977044769bd61847704946ac36dc  static/chat-help.json
fb1cb4a87a1079cc1e044b5b064187790ad8bcdc363e92f7bb5b7e6bf01de61f  static/example.js
9f6dd8fec4a9c66ff8ea316f1398c2de3ceb34b42f7843507d48b88d72ccbdb0  static/framework.js
1b7664425e92fdd245eb5b93b3de1f452282ff6023d69827b94eeeeaaa072304  static/icons.js
b36d2bbc4a37a5e6c16bd051d1e2ca369c7762a917dc193784fb71dd05a1b3d2  static/index.html
775831dd1eaad9a97e7fd270b77ec70fe2abd0b327588afaca6c475008980eb2  static/library.css
1abd81c8cc09581b2121c93aa86831dc1887a00e84f62866406c8c8b30586e41  static/library.js
b5169152cae7442c465d1ab5af31f452edada96442f4046ce3333c6d8e0b5d82  static/memory.js
a2a4936f59ce83daeb03e6ac8ca2e6f9e122d359e1b3aad5da8c05354916d377  static/notebook.css
096b77a338ccca65c45d8d3c7fd4206ad86063e7730ff7a6d180da7b7df35baa  static/notebook.js
34f2a14dec727c242c9ccd1b9d0e2658ac1aacb1dae49a4ed183a3a6b4ef7c73  static/pace.css
0239e6091071e979bb922c3b0f3cec79f2dfc6992e3bbbec95aae1dc52116e45  static/pace.js
45c0e9b34549d3844046aa7159a3f656b73245bd42b95d935529e54101abc53e  static/recall.js
94436730c88459776bafdb61892ab53bab9957717dad81fa566eee4888d56fe2  static/replay.js
8de055899f93460c40b8cc178879e8572f19e1d2e65bc4232a279c055f462bae  static/style.css
5711dc3eb286c595919f3aa68cce733cd6485edf4756227e25e123c5d253a982  static/theme.css
4ea9375569fe6220a7a7ecbac834ef29b8babc473e12d75ca8870450161d6e8f  static/theme.js
9b9b7f131ce318df57ff8ef8615f70c6f31062195d09dbb616af6203b0503f14  tests/test_assistant.py
bc386252a84ccc86bd4bac822b55654aaea96f244de461ed34c7f17e33993cc6  tests/test_assistant_pair.py
1eb975b0fa03eaf7bc0e87ce6625fb517d68001f561fa435c5ed68e3beaa2685  tests/test_chat_help.py
8a2b35cf4c0545f6b68a2801058e6f7e29943cbbc138e8dcf4e23b463bb195df  tests/test_deepseek.py
0b756317c233a1cc4a3a4b57873350ea58cf68e311c64e560f33710da56884f6  tests/test_draft_items.py
f77136d99bd4b1df2b475f703f3c8dcd6dae247ee69e88d026345f86ab343ec0  tests/test_elo.py
ab408e6986cad70a1b86bc3bb4c02c9fef592dbb7b69ab11a4953a48033c365d  tests/test_evals.py
4e6bfff99deed447f88e43c357e176e9ac1e681f7f7f22db7be281516a2cf936  tests/test_example.py
c06d4dbf8f6d8f6deb4b7e505aa9e761853754afd11b1a584184fb263d7411fa  tests/test_framework.py
2d0f25241ea9f64f2a254df204eccd031c92036fd07662b9fc413ee7668af535  tests/test_grounding.py
84a05ff988c1c8b5a41ee85d90190c89179e745803cdd38318da3a0a965dfe63  tests/test_guest_memory.py
ab72806664073591805af49de640b497ef5ae35c21fad8e63113856feb84dc6e  tests/test_guest_routing.py
f5bb261f46ba044be92c31ce6601e843e3fb1aa9a440f59ddd46d4b59f13cdf1  tests/test_learning_options.py
a41cfc885c8af48b4a2e1812dab22ba43fb1d3b453a45f2a04deb15feb559d53  tests/test_library.py
8682afd43ef6cb713ef7a10d971280989aa375eecec3dbb15a9271c72ba8dc79  tests/test_llm_judge.py
c7b42f3c23108a2fef3b47595e85cde0df03ad44d937f8c1da01fd5ce8cefbe7  tests/test_nodes.py
e04f42793b11e7252779dfdb09958c54885a458b6d706f7722f49c1d790d63b3  tests/test_notebook.py
db037305aefd883dd188431bb460ff247d9ebf8dc1f533362b317261b4a00195  tests/test_pace_api.py
bdaca1142805113413d1f0809deef5d5812eaf3b3b09b012e904a444eb2d75cd  tests/test_presentation.py
3f4f829cd1ba11a288d9fe6a665d12959667537129f2e719878f8fcfdef65297  tests/test_rag.py
c0d3cae89212dcb733ed342d7981aac2a140a5af3c56b2c2ab7b64f39f4a26b3  tests/test_replay.py
82e112d8b4cfc1f2fd74c722a7b9762b40a6dc68dafbfed24e60357fcde65608  tests/test_review.py
0b5f29bebe352e55e8146345e8f88cc0d782f837e4889132ef2fa3a093635921  tests/test_share_demo.py
cb0d6df570e917b2e0ac47f1a3ba014a81664b0b70fec962d1111974af365f9c  tests/test_tutor.py
688cc7f811e66d2dcf53fb471c2c66e3eecf79ed5dd8d7cef404d665c61670c8  tools/assistant_pair.py
b2ee2909834bf23ad3c0f6ee6915583616c31a8ec5a06fe960b5a2dac12e9638  tools/build_rag.py
92fd167cef2ca1b019f87db07010d8153c37fd07d038da28067dc94d8d3aa775  tools/check_delivery.py
639bb382f3927ed833a05717f95843fa7ec67bf08d1ae9f4cdefd51554335482  tools/check_teacher.py
4bec2f3b7f902b3557d0386c94e7e76eb118e319f4c350b0967bd8328756c4b7  tools/draft_items.py
40ae5b0f914993efeb5f618b8c74cd5bf911b47ce0ed2222c05217fba3ba15bf  tools/guest_teacher.py
7f09cf3f42c0025e30708f9c391ac862b94a64f426b09189207110d0e792e7b4  tools/private_teacher.py
58ad1cfffd534e3bd7f037f3dfeca59d63bb3deb27f11afb83f8e4c5c6fdef78  tools/share_demo.py
1a7f3bc6a1157ecd3d9c8fc9070515e4c27cfc6c5624c8f6328f2e6299811e84  tools/smoke_assistant.py
082b794338c150ee56e2b8c67ee1eb4ee3c68c2409f2f57a7b1cfecb4edd7b06  tools/smoke_browser.py
d94f3088d4e60cd50d6220581844585b6f98311d311a2f5d7051b47df5a20eed  tools/smoke_guest_center.py
41a4f0d30e0e0aa2575c22c6a0b7bb0d6663fe661a11fc817967fdbf935c93b9  tools/smoke_library.py
372157c9e8b7dcea9723b101b046b27d6f3b546ae7c4bda1de881ad2a3f41bba  tools/smoke_pace.py
```
