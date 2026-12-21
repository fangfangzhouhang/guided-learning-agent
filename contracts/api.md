# 接口契约 · 子知识点分支（保留原有概念接口）

## HTTP API

- `GET /api/course` → 课程信息 + 知识点列表（含先修、要点、来源，不含题目答案）
- `GET /api/progress/{student}` → `{student, mastery: {concept_id: {status, evidence}}}`
  - status ∈ `mastered` / `passed_with_help` / `needs_review`
- `POST /api/sessions` `{student, concept_id}` → `{session, message, question, stage}`
  - question 只包含 `id / prompt / options[]`（纯文本），不下发对错与误区信息
- `POST /api/sessions/{id}/hint` → `{hint_level, hint, demonstration?}`
  - stage=test 时返回 400（独立测验禁用提示）
- `POST /api/sessions/{id}/answer` 按题型三选一：`{option_index}`（选择题）/
  `{value}`（计算填空，数值容差判分）/`{text}`（开放题，LLM 判读或关键词兜底），
  均可带 `confidence?` →
  `{correct, misconception, explanation, feedback, action, next_stage?, question?, demonstration?, mastery?, judge_feedback?}`
- `GET /api/profile/{student}` → 掌握情况 + 误区 Top 榜 + 下一步推荐
- `POST /api/chat` `{student, message}` → `{reply, mode}`（mode=llm/offline）；
  `GET /api/chat/{student}` 取历史。老师的人设、知识摘要与学生画像在服务端组装

## 组间函数接口

- B → A：`knowledge.get_question(concept_id, stage)`、`knowledge.get_concept(concept_id)`
- A → C：`storage.record_event(...)`、`storage.set_mastery(...)`（判定权只在 A）
- C 只负责存取与展示，不在存储层写任何"掌握"规则

## 题目数据格式（content/*.json）

每个知识点含 `questions.diagnose / guided / test` 三个题池；每题含
`prompt / options[] / hint1 / hint2 / demonstration / explanation`，
错误选项必须带 `misconception` 编码，新题该编码必须在知识点的
`misconceptions` 字典里有对应的人话解释。

## 子点增量接口

- `POST /api/sessions` 可选 focus（同概念子点 ID）。网页按展示顺序从 0 计数提交 option_index，每次带 question_id 防旧页面误投。内部 Python tutor.answer 仍接原题序。不要自行加一计算 q_index，使用响应的 question。
- public question 可有 node_id、context、example 和 work。work 是单位标签。basics_t1 在答题时将有符号的 VBC 计算值（伏）用 work 数值字段同次提交，绝对容差 0.01 V。漏传不授予定量列，旧概念接口保持可用。阶段 test 不返回下一题解析，结束才有 solutions 和各子点 nodes。测验中问老师的会话增加帮助计数。
- `GET /api/framework/{student}` 返回原 mastery 和 nodes 数组。每项含 node_id、concept_id、title、requires、example、status、reason、columns、missing、due、ready、doubts。unseen / learning / hold / needs_review / mastered 是子点状态。doubts 独立计数，due 为 Unix 秒或 null。
- `POST /api/doubts` 发 student、node_id、reason（question / forget / mistake / key），可带 note 和 question_id。返回 node_id、due。`GET /api/doubts/{student}` 返回所有子点目录 nodes、含 notes 的 cards 及 scheduler，notes 为空表示一般巩固。
- `POST /api/chat` 可传 node_id 指定原问归属。响应含 saved_node、test_assisted、sources，未命中唯一节点时可自行标记。没有超过门槛的可用材料时返回明确的无依据说明。
- `POST /api/replays` 发 student、node_id，换取待答题 question、一次性 token、kind（practice / transfer / repeat）、应用点和框架位置。打开尚未提交的卡会取回同一任务。允许提前练习。`POST /api/replays/{token}/answer` 发 student、question_id 和一个对应题型的答案。返回 correct、explanation、misconception、outcome 和下一次 due。无效或已消费令牌返回 400，不能重复改钟。
- 以上是本机教学演示接口，没有用户认证。不要在公网使用姓名充当访问控制。默认时间只由服务端提供。


## 教师专用接入

GET /api/status 增加 teacher_model、teacher_verified、index_present、guest_remaining。teacher_verified 表示个人版单次示例请求获得了非空模型回复。访客模式不自动试调，guest_remaining 为整数，非限额进程返回 null。index_present 只表示索引文件存在。旧 llm_enabled、key_configured 只对应通用 LLM 通道，不指示独立教师进程的状态。

POST /api/chat 可能附带 reason，取值为 no_index、retrieval_error、no_evidence、citation、unavailable、quota。专业讲解无足够依据不请求模型，模型无合法引用不展示其课程回复。访客 body 仅接受 application/json，单条消息最多 800 个字符，使用同源 Cookie 和对应的 student 标识。限额进程在准备实际调用时按当前分享链接原子扣除一次额度，自然对话也计入，失败不自动重发。

## 个人与访客记忆接口

- `GET /api/status` 的 assistant 为 personal、guest 或 null。durable 为当前档案是否跨服务重启保存。双端窗口不试调，已配置时 teacher_model 有值，teacher_verified 仍为 false。暂停访客后 guest_remaining 为 null，账本不会重置。
- 专用入口沿用 `POST /api/chat`，返回 intent（social、support、plan、memory、course、mistake）、mode（dialogue 为模型交流、llm 为模型课程讲解、local 和 offline 为本地回复）、reply、sources、saved_node、test_assisted、memory_changes。可能另带 reason、link、link_node 和本次回忆的本地笔记摘录 recalled_note。旧版课堂仍有 help 模式。`GET /api/chat/{student}` 在专用入口返回当前可见对话最多 25 轮。
- `GET /api/memory/{student}` 读取 enabled、doubt_count 与 fields。字段含 key、label、options、value、source、updated_at。空 options 的昵称限定 2 至 12 个中英文字符或数字。其余值必须来自 options。时间为 Unix 秒。
- `POST /api/memory` 收 JSON，传 student 与 op。set 另传 key、value，forget 另传 key。clear 清空偏好。pause 和 resume 控制偏好和近期上下文，new 切换对话。返回更新后的偏好视图。这些操作不请求模型、不清除测验记录。
- 仅支持长期记忆的访客服务开放 `POST /api/guest-memory`。传当前 student 和布尔 enabled，返回 ok 和 durable。切换后重新加载首页获取新身份，旧页面不能操作新档案。明确启用后新建独立空档案，退出只撤销访问。接口拒绝跨身份访问，不能以知道某个 student 的方式恢复。

### 问答耗时与访客入口

`POST /api/chat` 正常返回的 `Server-Timing` 头用毫秒记录 total，按实际路径附加 retrieval（课程检索）、deepseek（外部生成请求）。不传问题原文或学生标识。生成请求耗时不能证明模型成功返回。纯能力范围问句进入自然对话，夹带专业追问时仍须核验课程依据。

三个分享入口的 assistant 均为 guest。个人中心复用 status、memory、framework、reviews 的只读接口。开启长期档案仍须显式确认并调用原有 guest-memory 接口。普通离线启动不会自动启用付费模型。

## 自选学习与资料接口

- `POST /api/sessions` 增加 start_stage（diagnose、guided、mixed、test）和 batch_size（3 或 5）。mixed 直接从全章引导题中按关联性选一组。普通首组仅覆盖本站。默认诊断且不传批量参数时兼容旧流程。响应中的 session.stage 表示服务器已到达的位置。progress 提供 current、total、completed、remaining、retry、more、mixed、batch。跨站题的 concept_id 标明实际来源，独测始终属于会话的起始站。
- `GET /api/active/{student}` 返回最近十轮可继续的分批会话。向 `POST /api/sessions/{id}/control` 传 action。resume 继续，guided 跳过诊断，test 开始独测，skip 放弃错题重试，more 在 break 时接收 batch_size，exit 结束并禁用该会话。暂停只离开页面。旧题曝光不清空，进入独测后不能退回练习。
- `GET /api/chat/{student}` 另返回 conversation，提交消息时带回该编号可检测其他标签页的切换。专用入口的 `GET /api/library/{student}` 返回当前会话、历史、项目、笔记和独测标志。按 note 或 conversation 查询详情，before 向前翻页。确认查阅资料时用 POST 的 consult 将当前独测计为有帮助。POST /api/library 支持 rename、move、archive、restore、open、project、rename_project、delete_project、note、delete_note。只有受控助手入口提供历史库。
- `GET /api/notebook/{student}` 返回 pages 和 sources。`POST /api/notebook` 用 page、block、delete_page、delete_block 操作。既有页面更新必须传 revision。新建时可传 sources，条目可关联 source_id 或 node_id。引用仅指向本人的记录。
- `GET /api/reminder/{student}` 读取 enabled 和 clock。`POST /api/reminder` 传 student、布尔 enabled 和 24 小时 HH:MM。保存设备本地时刻，站内提示与日历导出均不修改原调度。
- 所有访客操作仍由中间件绑定身份，跨访客访问会话、页面、归档和设置均拒绝。访客临时档案和持久档案各用自己的数据库。
