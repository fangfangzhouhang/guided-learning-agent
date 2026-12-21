# 引导式学习 Agent · 现电 · 三极管放大电路

> **Guided Learning Agent** — an open-source AI tutor that teaches step by
> step instead of handing out answers. It diagnoses the exact misconception
> behind a wrong answer, gives layered hints and worked demonstrations, and
> only marks a topic as *mastered* when the student passes an independent,
> hint-free variant test. Ships with a full course pack for BJT transistor
> amplifier circuits; new courses are data files, not code changes.

一位有耐心、懂你的 AI 老师：不直接给答案，而是按
**诊断 → 引导/示范 → 练习 → 独立测验** 的闭环一步步带着学。
只有独立测验（无提示）通过，才判定为真正掌握；答错会定位到具体的
概念误区，而不是只说"错了"。它还记得每个学生反复错的地方，
会在画像里给出下一步复习建议，在自由提问时有针对性地多追问一步。

当前课程：**现电 · 三极管放大电路**，共 7 个知识点、36 道题（先修顺序）：

1. 三极管结构与放大原理
2. 放大电路的性能指标
3. 静态工作点与偏置电路
4. 微变等效电路
5. 共射放大电路分析（Av、Ri、Ro）
6. 失真与静态工作点的稳定
7. 共集、共基与三种组态对比

题型包括选择题（错误选项绑定误区）、计算填空题（数值容差判分，
例题风格对齐老师课件）和开放题（大模型按要点判读，离线时关键词规则兜底）。

## 子知识点教学分支

点右上角头像切换学习记录。课程目录按站展开，点信息图标看先修与证据。可从 [NPN 工作区样板](http://127.0.0.1:8000/#/study/bjt_basics/region) 开始。用滑块把基流逐渐增大，观察集电极电流在负载线上的变化。选择怕忘、易错、有疑问或关键，之后到「疑问仓」完成另一道应用题。右上角的亮色 / 深色开关只改变网页显示，浏览器会记住选择。

课程页分开显示 7 站测验与 14 个子点。现有题库支持其中 7 个子点独立判定，其余明确显示缺证。请先阅读[交接](docs/handoff.md)、[教学设计](docs/design-subknowledge.md)和[验收记录](DELIVERY.md)。

[界面改版与独立评审](docs/ui-review.md) · [亮色课程](docs/screens/framework-1200.png) · [深色课程](docs/screens/framework-dark-1200.png) · [手机图解](docs/screens/sample-dark-390.png)

## 会记住学法的个人与访客助手

已建立分享隧道时，在虚拟环境运行 `python -m tools.assistant_pair <当前分享主机名>`，在桌面遮挡窗口输入一次。个人版使用[本机入口](http://127.0.0.1:8016/#/chat)，仅将 18631 转给访客。双端都支持自然交流，日常聊天也可能计费，访客共享 20 次。点击「记忆」设置讲解偏好，访客可自愿开启此浏览器长期档案。操作、单独启动方式和数据范围见[接入指南](docs/teacher.md)与[设计文档](docs/design-personal-assistant.md)。

## 快速开始

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt pytest
uvicorn app.main:app --reload
```

打开 http://127.0.0.1:8000 即可使用。测试：

```bash
python -m tools.check_delivery
```

## 评测（Eval Harness）

教学决策与开放题判分都用固定评测集量，不靠感觉（详见 `docs/evals.md`）：

```bash
python -m evals.run_evals --json .venv/report.json
```

基线（2026-11-07 实测）：教学案例 8/8 通过；开放题判分与人工标注一致率
（金标 30 份）：LLM 判分（rubric + 自洽投票）29/30 ≈ 0.97，离线关键词
兜底判分 17/30 ≈ 0.57
（分歧案例逐条记录在 `docs/evals.md`——离线判分仅作兜底，正式使用请
配置 LLM 判分）。

或者用 Docker 一键运行：

```bash
docker build -t gla .
docker run -p 127.0.0.1:8000:8000 gla
```

标准 uvicorn 入口不传 `LLM_API_KEY` 时为离线模式：课程学习闭环完整可用，「问老师」
没有检索依据时明确说明缺少资料。贡献方式见 `CONTRIBUTING.md`，
团队学习路径见 `docs/learning-path.md`，开源路线见
`docs/roadmap-opensource.md`。本项目以 MIT 协议开源（见 `LICENSE`）。

## 已实现功能（对应产品要求）

- **知识地图与先修关系**：左侧按先修顺序列出知识点、要点与资料来源
- **诊断定位**：每个知识点先做诊断题，每个错误选项都绑定一个误区编码
- **分层提示**：提示 1（思路）→ 提示 2（公式/链条）→ 完整示范；用提示会被记录
- **示范教学**：诊断答错自动给出完整示范，照顾零基础，而不是一味追问
- **独立测验**：每站最后有 1–2 道测验，禁用提示，按学生和题号跨会话排除重复
- **掌握判定靠证据**：测验全对、独立首答、零提示且无薄弱才可通过本站测验。子点另核证据列，不从整站复制状态
- **信心校准**：答题前可填信心等级，系统会指出"有信心但答错"这类认知错觉
- **学习记录**：SQLite 保存每次作答、误区、提示次数与掌握状态，可追溯
- **问老师（自由提问）**：有检索依据时可自由打字提问，老师按
  “先定位、再引导、卡住才示范”的方式回答，并结合该学生的误区画像追问；
  无密钥时只给离线引导，依据不足时明确拒答
- **开放题判读**：配置 `LLM_API_KEY`（见 `.env.example`，兼容 DeepSeek 等
  OpenAI 兼容接口）后，开放题由大模型按参考要点判读并点评；
  教学流程的决策始终由可解释的规则状态机做出，无密钥时完全离线可用
- **我的画像**：掌握情况、反复出现的误区 Top 榜、下一步推荐（先复习
  未通过的知识点），推荐会直接出现在知识地图下方

## 结构与分工（三组边界）

| 模块 | 负责组 | 说明 |
|---|---|---|
| `app/tutor.py` | A 智能教学组 | 教学决策状态机、误区诊断、掌握判定 |
| `app/llm.py` | A 智能教学组 | 模型调用（只润色文案，不做决策） |
| `app/knowledge.py` + `content/` | B 知识资源组 | 知识点、题库、误区库、资料来源 |
| `app/storage.py` | C 产品工程组 | 学习记录存储（只记录，不判定） |
| `app/main.py` + `static/` | C 产品工程组 | API 与网页界面 |

接口契约见 `contracts/api.md`。扩充本章题目须先完成人工双审，再同步 `app/skills.py` 的题号归属和角色校验。

## 路线图

- V0.1 ✅：单课程闭环、规则状态机、SQLite、网页端
- V0.2 ✅：按老师课件扩充题库（36 题）、新增性能指标知识点、计算题
- V0.3 ✅：自由提问的耐心教师（结合学生画像）、开放题判读、
  学习者画像与复习推荐、手机端适配
- 当前分支：FSRS 间隔复习、子点证据、疑问仓、工作区交互例题、课程框架与亮暗切换
- 下一步：双审补题、教师看板（全班误区统计）、云部署后做
  小范围对照试用（升级细节见 `docs/roadmap-v2.md`）
