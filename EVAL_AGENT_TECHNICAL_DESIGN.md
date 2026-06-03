# EvalAgent 重搭技术设计文档

> 版本：v3.0 重搭版
>
> 定位：可自部署、也可使用托管服务的 JD + PDF 简历驱动技术面试评估系统
>
> 核心决定：核心主线不考代码、不做沙箱、不内置 RAG 数据源；RAG 只保留接口，默认返回空。

---

## 1. 项目定位

EvalAgent 是一个面向计算机岗位的技术面试评估系统。系统读取岗位 JD 和候选人的 PDF 简历，生成定制化面试计划，通过多轮技术问答和追问收集证据，最后输出岗位匹配度、能力画像、风险点和录用建议。

系统支持两种部署形态：

1. 个人或团队自部署：用户把 EvalAgent 部署到自己的本地环境、私有服务器或内网环境，自行配置模型、数据库、文件存储和访问权限。
2. 托管服务：用户直接使用平台搭建好的 EvalAgent 服务，由平台负责部署、运维、升级、基础安全和多租户隔离。

两种部署形态共享同一套核心业务链路和同一个 `InterviewService`。部署形态只影响账号、租户、模型配置来源、用量控制、数据隔离和外部访问地址，不能分裂出两套面试流程。

核心主线不做编程题，不运行代码，不做 Docker 沙箱，不做测试用例判题。核心评估对象是候选人的：

- 技术理解
- 项目真实性
- 岗位匹配度
- 工程判断
- 问题分析
- 系统设计
- 沟通表达

核心逻辑：

```text
JD 决定要考什么。
简历决定从哪里切入。
面试问答产生证据。
评估报告给出岗位匹配结论。
```

部署逻辑：

```text
Self-hosted / Hosted Service
             |
             v
      EvalAgent Core
             |
             v
 InterviewService + AgentCouncil + Evidence + Report
```

---

## 2. 产品范围

### 2.1 必须实现

- PDF 简历上传。
- PDF 文本提取。
- 自部署和托管服务两种部署模式。
- 单用户或多 workspace 资源归属。
- 用户为本次面试选择 OpenAI-compatible 模型。
- 托管服务可使用平台模型配置，也可按策略允许用户自带模型配置。
- 候选人长期画像和可编辑长期记忆。
- 简历结构化解析。
- JD 结构化解析。
- JD 与简历匹配分析。
- 基于 JD + 简历生成面试计划。
- 非代码类技术问题生成。
- 简历项目深挖。
- JD 必备技能追问。
- 系统设计、故障排查、技术取舍类问题。
- 多轮文本问答。
- 动态追问。
- 回答证据抽取。
- 风险点识别。
- 维度化评分。
- 岗位匹配报告。
- 面试过程回放。
- `KnowledgeProvider` 接口。
- 默认 `NoopKnowledgeProvider` 空实现。
- 可横向扩展的 `AssessmentTrack` 机制。

### 2.2 核心主线不包含

- 编程题。
- 代码编辑器。
- Docker 沙箱。
- 测试用例执行。
- 前端页面预览。
- SQL 执行。
- 内置本地知识库。
- 向量数据库。
- embedding。
- 音视频面试。

这些能力只能作为独立扩展模块接入，不能影响核心主线。

---

## 3. 设计原则

### 3.1 只有一条主链路

所有入口都调用同一个 `InterviewService`。不能出现 Web 一套流程、API 一套流程、A2A 一套流程、练习模式一套流程。

```text
Web UI / HTTP API / Future A2A Gateway
                 |
                 v
           InterviewService
```

自部署和托管服务也不能分裂业务链路：

```text
Self-hosted Admin UI / Hosted Service Admin UI / HTTP API
                                |
                                v
                         InterviewService
```

部署形态只在边界层生效：

- 账号与 workspace 归属。
- 候选人链接域名。
- 模型配置来源。
- 用量限制和计费策略。
- 数据保留和访问权限。
- 平台运维和审计能力。

核心面试流程、AgentCouncil、Evidence、EvaluationReport、状态机和 Repository 契约必须保持一致。

### 3.2 RAG 不是主线依赖

系统只在核心层定义 `KnowledgeProvider` 接口。默认实现返回空。所有 Agent 都必须在没有外部知识返回时完整工作。

```text
KnowledgeProvider 返回空
        |
        v
系统仍然可以完成出题、追问、评估、报告
```

候选人长期画像不是 RAG。它是系统内部围绕单个候选人形成的长期状态，只能来自面试证据、管理员备注和人工修改。

### 3.3 扩展点放在评估能力层

横向扩展不要靠到处加工具，而是靠统一抽象：

- `AssessmentTrack`：扩展考察方向。
- `EvidenceProvider`：扩展证据来源。
- `KnowledgeProvider`：扩展领域知识。
- `ReportRenderer`：扩展报告形式。
- `GatewayAdapter`：扩展访问协议。

### 3.4 先证据，后结论

评估 Agent 不能只输出分数。每个分数必须能回溯到：

- JD 要求
- 简历声明
- 面试问题
- 候选人回答
- 追问回答
- 风险信号

### 3.5 结构化数据优先

LLM 输出必须落到严格的数据结构。报告页面和自然语言总结都从结构化结果生成。

### 3.6 用户可选模型，但只支持 OpenAI-compatible

系统允许用户在创建面试时选择本次面试使用的模型配置，但核心只支持 OpenAI-compatible Chat Completions 接口。

用户需要填写：

- `base_url`
- `api_key`
- `model`

系统不为不同厂商写分支逻辑。所有模型都通过同一个 `OpenAICompatibleLLMClient` 调用。

模型配置来源按部署形态区分：

- 自部署模式：默认由部署者或本地用户配置自己的 `base_url`、`api_key` 和 `model`。
- 托管服务模式：可以使用平台提供的模型配置，也可以按 workspace 策略允许用户自带 OpenAI-compatible 配置。

无论模型来自用户还是平台，Agent 都只能依赖 `LLMClient` 协议，不能感知模型来源。

### 3.7 工作流管控，局部多智能体协作

系统不是“自由聊天式多 Agent”，也不是“三个节点流水线”。正确形态是：

```text
InterviewService 负责流程、状态、校验、持久化、重试。
AgentCouncil 负责在关键阶段进行多智能体协作。
单个 Agent 负责局部推理任务。
```

这样既能体现多智能体协作，又不会让 Agent 彼此自由调用导致失控。

---

## 4. 总体架构

```text
                    管理端 Web / 候选人 Web / HTTP API
                                  |
                                  v
                            应用服务层
                                  |
                           InterviewService
                                  |
        +-------------------------+-------------------------+
        |                         |                         |
        v                         v                         v
 ResumeIngestionService     PlanningService           InterviewRunner
        |                         |                         |
        v                         v                         v
 PdfTextExtractor          PlannerAgent              InterviewerAgent
 ResumeExtractor           TrackRegistry             FollowUpEngine
 JDExtractor               KnowledgeProvider         EvidenceCollector
        |                         |                         |
        +-------------------------+-------------------------+
                                  |
                                  v
                          EvaluationService
                                  |
                                  v
                           EvaluatorAgent
                                  |
                                  v
                            ReportService
                                  |
                                  v
                       Persistence + Event Store
```

系统保留三个核心智能角色：

1. `PlannerAgent`：根据 JD、简历和可选知识上下文生成面试计划。
2. `InterviewerAgent`：主持面试，分析回答，生成追问。
3. `EvaluatorAgent`：根据证据链评分并生成报告。

这三个不是简单串行节点，而是三个协作阶段的主 Agent。每个主 Agent 可以调用一组专门子 Agent 形成 `AgentCouncil`。

简历解析不是独立主 Agent，而是服务层能力。它可以使用 LLM，也可以参与 PlannerCouncil 的输入准备，但不负责最终业务决策。

### 4.1 Harness 与 Agent Council

外层 harness：

```text
InterviewService
-> 控制状态机
-> 组装上下文包
-> 调用 AgentCouncil
-> 校验结构化输出
-> 写入事件和数据库
-> 处理失败、重试和回放
```

内层 AgentCouncil：

```text
PlannerCouncil
InterviewerCouncil
EvaluatorCouncil
```

Council 内部可以并行或串行调用多个专门 Agent，但 Council 对外只输出一个结构化结果。

### 4.2 PlannerCouncil

目标：让面试计划不是单个模型“一拍脑袋”生成，而是由多个角色协作形成。

组成：

| 子 Agent | 职责 |
|---|---|
| `ResumeAnalystAgent` | 从简历画像中挑出高价值项目、技能声明、风险点 |
| `JDAnalystAgent` | 从 JD 中提取必须能力、岗位级别、考察优先级 |
| `MatchAnalystAgent` | 分析 JD 与简历的匹配、缺口和不确定点 |
| `TrackPlannerAgent` | 选择 AssessmentTrack 并分配时间 |
| `QuestionDesignerAgent` | 生成具体问题和追问策略 |
| `PlanCriticAgent` | 检查问题是否偏题、是否覆盖 JD、是否有代码题、是否太泛 |

协作流程：

```text
ResumeAnalystAgent  ─┐
JDAnalystAgent      ─┼─> MatchAnalystAgent
                     │
                     v
              TrackPlannerAgent
                     |
                     v
            QuestionDesignerAgent
                     |
                     v
               PlanCriticAgent
                     |
                     v
              final InterviewPlan
```

### 4.3 InterviewerCouncil

目标：候选人回答后，不只由一个面试官模型决定是否追问，而是由多个观察者共同给出信号。

组成：

| 子 Agent | 职责 |
|---|---|
| `LeadInterviewerAgent` | 控制当前问题节奏，生成自然追问 |
| `DepthProbeAgent` | 判断回答是否有技术深度，是否需要继续追问细节 |
| `ProjectAuthenticityAgent` | 判断项目回答是否具体可信 |
| `ContradictionAgent` | 检查回答是否与简历或前文矛盾 |
| `EvidenceAgent` | 抽取正向证据、负向证据和风险证据 |

协作流程：

```text
候选人回答
   |
   v
DepthProbeAgent + ProjectAuthenticityAgent + ContradictionAgent
   |
   v
EvidenceAgent
   |
   v
LeadInterviewerAgent
   |
   v
追问 / 下一题 / 标记风险
```

### 4.4 EvaluatorCouncil

目标：评分不是一次大 prompt 完成，而是多维度独立评估后聚合。

组成：

| 子 Agent | 职责 |
|---|---|
| `TechnicalUnderstandingEvaluator` | 评估技术理解 |
| `ProjectAuthenticityEvaluator` | 评估项目真实性 |
| `JDFitEvaluator` | 评估岗位匹配度 |
| `EngineeringJudgmentEvaluator` | 评估工程判断 |
| `ProblemAnalysisEvaluator` | 评估问题分析 |
| `CommunicationEvaluator` | 评估沟通表达 |
| `RiskReviewAgent` | 汇总风险点并判断是否需要降级 |
| `ScoreCalibratorAgent` | 校准各维度分数，避免过高或过低 |
| `ReportSynthesizerAgent` | 生成最终结构化报告 |

协作流程：

```text
Evidence + AnswerTurns + InterviewPlan
        |
        v
六个维度 Evaluator 并行评分
        |
        v
RiskReviewAgent
        |
        v
ScoreCalibratorAgent
        |
        v
ReportSynthesizerAgent
        |
        v
EvaluationReport
```

### 4.5 Blackboard / CaseFile

多 Agent 不直接互相聊天，而是通过共享 `InterviewCaseFile` 交换结构化结果。

```text
Agent 输入：ContextPacket
Agent 输出：AgentFinding
所有 finding 写入 CaseFile
下一个 Agent 只读取和自己任务相关的 finding
```

这样可以防止上下文越来越大，也能让每个结论可追溯。

### 4.6 上下文控制策略

工作流驱动本身不会导致上下文过大，真正的问题是“每个 Agent 都拿全量上下文”。本系统禁止这种做法。

上下文分层：

| 层级 | 内容 | 使用方式 |
|---|---|---|
| Raw Layer | PDF 原文、JD 原文、完整问答 | 存数据库，只在解析和回放时使用 |
| Structured Layer | ResumeProfile、JDProfile、Match、Plan | 主要业务上下文 |
| Profile Layer | CandidateProfileSummary、长期记忆摘要 | 只在计划和报告阶段使用 |
| Evidence Layer | Evidence、RiskFlag、Finding | 评估和报告上下文 |
| Task Packet | 当前 Agent 必需的最小上下文 | 每次调用 Agent 的输入 |

不同 Agent 的上下文包：

| Agent | 输入范围 |
|---|---|
| PlannerCouncil | JDProfile、ResumeProfile 摘要、CandidateJDMatch、关键 ResumeClaim、CandidateProfileSummary |
| InterviewerCouncil | 当前问题、当前回答、最近几轮对话、相关简历声明、已记录风险 |
| EvaluatorCouncil | InterviewPlan、Evidence、相关回答片段、维度 Rubric |
| ReportSynthesizerAgent | 聚合分数、风险点、证据摘要、推荐结论 |

原则：

- 不把 PDF 原文传给 Planner、Interviewer、Evaluator。
- 不把完整问答传给每个子 Agent。
- 不把候选人完整长期记忆传给每个子 Agent，只传短摘要和相关 memory item。
- 子 Agent 输出只允许引用 `evidence_id`、`turn_id`、`claim_id`、`requirement_id`。
- 需要更多内容时，由 harness 追加相关片段，而不是交给 Agent 自己无限检索。
- 每次 Agent 调用都设置 token budget 和最大 evidence 数量。

---

## 5. 主业务流程

### 5.1 创建面试

输入：

- PDF 简历文件。
- JD 文本。
- 岗位名称。
- 面试时长。
- 可选岗位级别。
- OpenAI-compatible 模型配置。

流程：

```text
上传 PDF + 输入 JD
-> 创建面试会话
-> 创建 attempt 和 InterviewTask
-> task step: 校验模型配置
-> task step: 校验 PDF 文件
-> task step: 提取 PDF 文本
-> task step: 解析简历结构
-> 匹配或创建候选人长期画像
-> task step: 解析 JD 结构
-> task step: 生成 JD/简历匹配分析
-> task step: 生成面试计划
-> 返回候选人面试链接
```

准备阶段的任意失败都记录到 `InterviewTask`。创建接口可以返回 `READY`，也可以返回 `FAILED_*` 和 `task_id`，管理端据此展示失败原因和恢复动作。

输出：

- `interview_id`
- `attempt_id`
- `task_id`
- `candidate_link`
- `interview_plan`
- `admin_summary`
- `model_config_summary`

### 5.2 候选人面试

流程：

```text
候选人打开链接
-> 系统展示当前问题
-> 候选人提交文本回答
-> InterviewerAgent 分析回答
-> 判断是否需要追问
-> 候选人回答追问
-> EvidenceCollector 记录证据和风险
-> 进入下一题或结束面试
```

### 5.3 评估报告

流程：

```text
面试完成
-> 汇总问题、回答、追问、简历声明、JD 要求
-> 按题目 Rubric 打分
-> 聚合到能力维度
-> 检测风险和矛盾
-> 生成结构化报告
-> 生成候选人画像更新建议
-> 写入候选人长期记忆
-> 渲染管理端报告
-> 归档面试回放
```

候选人画像更新规则：

- 画像更新必须引用 `report_id`、`attempt_id` 或 `evidence_id`。
- 不能把未经证据支撑的模型猜测写入长期画像。
- 系统生成的画像更新默认标记为 `system_generated`。
- 管理员可以编辑、删除、确认或补充记忆项。
- 所有人工修改必须保留 revision 记录。

---

## 6. 生命周期状态机

系统有三层状态，不能混用：

| 层级 | 代表对象 | 职责 |
|---|---|---|
| Session | `InterviewSession` | 一次面试链接和共享资源，例如 JD、简历、计划、最终报告 |
| Attempt | `InterviewAttempt` | 候选人的一次作答尝试，例如当前题、暂停、提前结束、废弃 |
| Task | `InterviewTask` | 当前 attempt 的执行任务，例如准备、等待候选人、评估、失败、重试 |

原则：

- `InterviewSession` 是面试资源的根对象，但不是所有状态的唯一真相。
- 候选人作答进度以当前 active `InterviewAttempt` 为准。
- 执行进度、失败原因和重试恢复以当前 attempt 对应的 `InterviewTask` 为准。
- API 返回给前端时需要聚合这三层状态，而不是只返回一个 `status`。

### 6.1 Session 状态机

`InterviewSession` 只表达面试资源是否准备好、是否可进入、是否已有最终结果。

```text
CREATED
-> RESUME_PARSED
-> JD_PARSED
-> PLANNED
-> READY
-> IN_PROGRESS
-> FOLLOW_UP
-> PAUSED
-> EVALUATING
-> COMPLETED
-> ARCHIVED
```

失败状态：

```text
FAILED_MODEL_CONFIG
FAILED_PDF_PARSE
FAILED_JD_PARSE
FAILED_PLAN_GENERATION
FAILED_EVALUATION
FAILED_REPORT_GENERATION
CANCELLED
EXPIRED
```

说明：

- `InterviewSession` 不使用 `ABANDONED`，因为重开只废弃某个 attempt，不废弃整个 interview link。
- `InterviewSession` 的失败状态是面向管理端和候选人入口的粗粒度状态。
- 具体失败发生在哪个步骤、错误码、是否可重试、恢复动作和技术堆栈引用，都记录在 `InterviewTask`、`InterviewTaskStep` 和 `TaskFailureRecord`。
- 管理端排查问题时优先查看 task，而不是直接读日志。

状态转换表：

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| CREATED | RESUME_PARSED | PDF 文本和简历画像提取成功 |
| RESUME_PARSED | JD_PARSED | JD 画像提取成功 |
| JD_PARSED | PLANNED | 面试计划生成成功 |
| PLANNED | READY | 候选人链接激活 |
| READY | IN_PROGRESS | 候选人开始面试 |
| IN_PROGRESS | FOLLOW_UP | 当前回答需要追问 |
| FOLLOW_UP | IN_PROGRESS | 追问回答完成 |
| IN_PROGRESS | PAUSED | 候选人主动暂停，且策略允许暂停 |
| FOLLOW_UP | PAUSED | 候选人在追问阶段主动暂停，且策略允许暂停 |
| PAUSED | IN_PROGRESS | 候选人继续面试 |
| PAUSED | FOLLOW_UP | 候选人继续到追问阶段 |
| IN_PROGRESS | EVALUATING | 所有题目完成 |
| FOLLOW_UP | EVALUATING | 候选人选择提前结束并提交已有回答 |
| IN_PROGRESS | EVALUATING | 候选人选择提前结束并提交已有回答 |
| EVALUATING | COMPLETED | 报告生成完成 |
| COMPLETED | ARCHIVED | 回放和报告归档完成 |
| CREATED | FAILED_MODEL_CONFIG | 模型配置验证失败 |
| CREATED | FAILED_PDF_PARSE | PDF 校验、文本提取或简历解析失败 |
| RESUME_PARSED | FAILED_JD_PARSE | JD 解析失败 |
| JD_PARSED | FAILED_PLAN_GENERATION | 面试计划生成失败 |
| EVALUATING | FAILED_EVALUATION | 评估失败且不可恢复 |
| EVALUATING | FAILED_REPORT_GENERATION | 报告生成失败且不可恢复 |

每一次状态变化都必须写入 `AgentEvent`。

### 6.2 Attempt 状态机

`InterviewAttempt` 表达一次候选人作答尝试的生命周期。

```text
PREPARING
-> READY
-> IN_PROGRESS
-> FOLLOW_UP
-> PAUSED
-> EVALUATING
-> COMPLETED
```

终止状态：

```text
ABANDONED
EXPIRED
CANCELLED
FAILED
```

状态转换表：

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| PREPARING | READY | 当前 attempt 的准备 task 完成 |
| PREPARING | FAILED | 准备阶段关键步骤失败且不可恢复 |
| READY | IN_PROGRESS | 候选人开始面试 |
| IN_PROGRESS | FOLLOW_UP | 当前回答需要追问 |
| FOLLOW_UP | IN_PROGRESS | 追问回答完成 |
| IN_PROGRESS/FOLLOW_UP | PAUSED | 候选人主动暂停 |
| PAUSED | IN_PROGRESS/FOLLOW_UP | 候选人继续到暂停前位置 |
| IN_PROGRESS/FOLLOW_UP/PAUSED | EVALUATING | 完成所有题或提前结束 |
| EVALUATING | COMPLETED | 当前 attempt 的报告生成完成 |
| READY/IN_PROGRESS/FOLLOW_UP/PAUSED | ABANDONED | 候选人选择重开，旧 attempt 废弃 |
| READY/IN_PROGRESS/FOLLOW_UP/PAUSED | EXPIRED | 超过有效期 |
| READY/IN_PROGRESS/FOLLOW_UP/PAUSED | CANCELLED | 管理员取消 |
| EVALUATING | FAILED | 评估或报告关键步骤失败且不可恢复 |

规则：

- 同一个 `InterviewSession` 同一时间最多只有一个 active attempt。
- active attempt 状态是 `PREPARING`、`READY`、`IN_PROGRESS`、`FOLLOW_UP`、`PAUSED`、`EVALUATING` 之一。
- `ABANDONED`、`EXPIRED`、`CANCELLED`、`COMPLETED`、`FAILED` 都不是 active 状态。
- 重开会把旧 attempt 置为 `ABANDONED`，同时把旧 task 置为 `ABANDONED`，再创建新的 attempt 和 task。

### 6.3 Task 状态机

`InterviewTask` 表达一次 attempt 背后的执行状态。

```text
TASK_CREATED
-> PREPARING
-> WAITING_CANDIDATE
-> RUNNING
-> PAUSED
-> EVALUATING
-> COMPLETED
```

中间和终止状态：

```text
RETRYING
PARTIAL_FAILED
FAILED
ABANDONED
EXPIRED
CANCELLED
```

状态转换表：

| 当前状态 | 下一状态 | 触发条件 |
|---|---|---|
| TASK_CREATED | PREPARING | 开始执行准备步骤 |
| PREPARING | WAITING_CANDIDATE | 模型、PDF、JD、计划准备完成 |
| WAITING_CANDIDATE | RUNNING | 候选人开始或继续作答 |
| RUNNING | PAUSED | attempt 暂停 |
| PAUSED | RUNNING | attempt 继续 |
| RUNNING | EVALUATING | 完成所有题或提前结束 |
| EVALUATING | COMPLETED | 评估和报告生成完成 |
| 任意非终止状态 | RETRYING | 管理员重试失败步骤 |
| RETRYING | PREPARING/RUNNING/EVALUATING/WAITING_CANDIDATE | 重试成功后回到失败前所处阶段 |
| 任意非终止状态 | PARTIAL_FAILED | 非关键步骤失败，但主流程可交付 |
| 任意非终止状态 | FAILED | 关键步骤失败且当前无法继续 |
| 任意非终止状态 | ABANDONED | attempt 被重开废弃 |
| 任意非终止状态 | EXPIRED | attempt 过期 |
| 任意非终止状态 | CANCELLED | 管理员取消 |

规则：

- `FAILED` 不一定意味着 session 永久失败；如果 failure 可重试，管理员可以让 task 进入 `RETRYING`。
- `PARTIAL_FAILED` 只能用于非关键步骤，例如 `profile_memory_update`。
- task 进入终止状态后，候选人端不能继续提交回答。
- task 的状态变化必须与 attempt/session 的可见状态同步，但不能互相替代。

### 6.4 三层状态同步规则

| 场景 | Session | Attempt | Task |
|---|---|---|---|
| 创建后准备中 | `CREATED` / 中间准备状态 | `PREPARING` | `PREPARING` |
| 准备完成 | `READY` | `READY` | `WAITING_CANDIDATE` |
| 候选人作答 | `IN_PROGRESS` 或 `FOLLOW_UP` | `IN_PROGRESS` 或 `FOLLOW_UP` | `RUNNING` |
| 候选人暂停 | `PAUSED` | `PAUSED` | `PAUSED` |
| 候选人提前结束 | `EVALUATING` | `EVALUATING` | `EVALUATING` |
| 报告完成 | `COMPLETED` | `COMPLETED` | `COMPLETED` 或 `PARTIAL_FAILED` |
| 创建阶段关键失败 | `FAILED_*` | `FAILED` | `FAILED` |
| 评估阶段关键失败 | `FAILED_EVALUATION` 或 `FAILED_REPORT_GENERATION` | `FAILED` | `FAILED` |
| 非关键画像更新失败 | `COMPLETED` | `COMPLETED` | `PARTIAL_FAILED` |
| 候选人重开，复用计划 | `READY` | 旧 `ABANDONED`，新 `READY` | 旧 `ABANDONED`，新 `WAITING_CANDIDATE` |
| 候选人重开，重新生成计划 | `PLANNED` 之前的准备态 | 旧 `ABANDONED`，新 `PREPARING` | 旧 `ABANDONED`，新 `PREPARING` |
| 面试过期 | `EXPIRED` | `EXPIRED` | `EXPIRED` |
| 管理员取消 | `CANCELLED` | `CANCELLED` | `CANCELLED` |

### 6.5 浏览器关闭与重登录恢复

候选人中途关闭浏览器、刷新页面、网络断开后重新进入，系统必须支持恢复。

原则：

```text
服务端 Session + active Attempt + active Task 是唯一真实状态。
浏览器只是当前状态的展示视图。
候选人重新进入时，先进入恢复选择页。
```

恢复行为：

| 中断时状态 | 重新进入后的效果 |
|---|---|
| PREPARING | 显示“面试准备中”，禁止开始作答 |
| READY | 显示“开始面试 / 重开新面试” |
| IN_PROGRESS | 显示“继续当前面试 / 重开新面试” |
| FOLLOW_UP | 显示“继续当前追问 / 重开新面试” |
| PAUSED | 显示“继续当前面试 / 重开新面试” |
| EVALUATING | 显示“评估生成中”，禁止继续作答 |
| COMPLETED | 显示完成页，可按权限查看候选人报告 |
| FAILED_* | 显示“面试暂不可用，请联系管理员”，不展示技术错误详情 |
| EXPIRED | 显示面试已过期 |
| CANCELLED | 显示面试已取消 |
| ABANDONED | 显示该 attempt 已废弃，并跳转到最新 attempt |

候选人重新进入时，前端调用：

```text
GET /api/interviews/{interview_id}/resume?token={candidate_token}
```

服务端返回三层状态：

```json
{
  "interview_id": "iv_123",
  "attempt_id": "att_002",
  "session_status": "IN_PROGRESS",
  "attempt_status": "IN_PROGRESS",
  "task_status": "RUNNING",
  "reentry_mode": "choose",
  "current_question": {},
  "current_follow_up": null,
  "answered_questions": [],
  "remaining_seconds": 1840,
  "can_continue": true,
  "can_restart": true,
  "restart_policy": {
    "max_attempts": 2,
    "used_attempts": 1,
    "restart_reuses_plan": true
  }
}
```

前端必须展示选择：

```text
继续当前面试
重开新的面试
```

如果选择继续，前端调用：

```http
POST /api/interviews/{interview_id}/continue
Content-Type: application/json

{
  "attempt_id": "att_002"
}
```

如果选择重开，前端调用：

```http
POST /api/interviews/{interview_id}/restart
Content-Type: application/json

{
  "from_attempt_id": "att_002"
}
```

重开规则：

- 重开会创建新的 `attempt_id`。
- 原 attempt 标记为 `ABANDONED`，不能继续作答。
- 原 attempt 的 `is_active` 必须置为 `false`。
- 原 task 同步标记为 `ABANDONED`。
- 原 attempt 的回答、草稿、事件、风险记录不删除，管理员可审计。
- 新 attempt 默认复用同一份 JD、PDF 简历、简历画像、JD 画像和面试计划，状态为 `READY`，新 task 状态为 `WAITING_CANDIDATE`。
- 是否允许重新生成面试计划由管理员配置，默认不重新生成，避免候选人刷题。
- 如果管理员允许重新生成计划，新 attempt 先进入 `PREPARING`，新 task 进入 `PREPARING`。
- 每个面试链接的最大重开次数由 `max_attempts` 控制。
- 如果超过最大重开次数，只能继续当前 attempt 或联系管理员。
- 重开必须在 PostgreSQL 事务中完成，并使用 Redis 分布式锁保护同一 `interview_id` 下的 active attempt 切换。

已提交的回答以服务端为准，不会丢失。未提交的输入框草稿必须自动保存，用于刷新、断线和重新进入后的输入框恢复。

草稿保存接口：

```http
PUT /api/interviews/{interview_id}/draft
Content-Type: application/json

{
  "question_id": "q_123",
  "content": "候选人尚未提交的草稿"
}
```

草稿规则：

- 草稿只用于恢复输入框内容。
- 草稿不进入评分。
- 只有正式提交的 `AnswerTurn` 才进入证据链。
- 草稿保存频率由前端控制，例如每 5 秒或输入停止 2 秒后保存。
- 草稿保存接口必须幂等，同一 `attempt_id + question_id` 只保留最新草稿。
- 草稿写入 PostgreSQL，Redis 只可用于短期写入节流和重复请求合并。

计时规则：

- 面试总时长以服务端 `started_at` 为准。
- 关闭浏览器不会自动暂停计时。
- 只有候选人点击“暂停”且策略允许时，计时才暂停。
- 管理员可以配置是否允许“断线宽限期”。
- 如果超过 `expires_at`，重新进入时状态变为 `EXPIRED`。

幂等规则：

- `start_interview` 对 `attempt_status=PREPARING` 返回准备中，不允许开始。
- `start_interview` 对 `attempt_status=READY` 会启动面试。
- `start_interview` 对 `attempt_status=IN_PROGRESS/FOLLOW_UP/PAUSED` 只返回恢复选择信息，不重复创建题目。
- 重复提交同一个 `turn_id` 的回答必须被服务端去重。
- 回答提交、暂停、继续、提前结束和重开都必须携带幂等键或可推导的业务幂等键。
- Redis 用于短期幂等键占位和并发请求合并，PostgreSQL 唯一约束用于最终一致性保护。

### 6.6 暂停、停止与提前结束

系统支持三种候选人中途操作：

| 操作 | 状态变化 | 含义 |
|---|---|---|
| 暂停 | session/attempt/task 同步进入 `PAUSED` | 暂时离开，后续继续同一 attempt |
| 继续 | attempt 回到暂停前状态，task 回到 `RUNNING` | 从暂停点恢复 |
| 提前结束 | session/attempt/task 同步进入 `EVALUATING` | 不再回答后续问题，基于已有回答生成报告 |
| 重开 | 旧 attempt/task 进入 `ABANDONED`，新 attempt `READY`，新 task `WAITING_CANDIDATE` | 放弃当前 attempt，创建新 attempt |

暂停接口：

```http
POST /api/interviews/{interview_id}/pause
Content-Type: application/json

{
  "attempt_id": "att_002",
  "reason": "candidate_requested"
}
```

继续接口：

```http
POST /api/interviews/{interview_id}/continue
Content-Type: application/json

{
  "attempt_id": "att_002"
}
```

提前结束接口：

```http
POST /api/interviews/{interview_id}/stop
Content-Type: application/json

{
  "attempt_id": "att_002",
  "reason": "candidate_finished_early"
}
```

提前结束规则：

- 提前结束不是取消面试，而是提交已有回答进入评估。
- 报告必须标注 `ended_early=true`。
- 未回答题目按缺失证据处理，不强行给零分，但会影响岗位匹配度和风险判断。
- 管理端报告显示“候选人提前结束面试”。

暂停规则：

- 暂停是否允许由管理员配置。
- 暂停次数和单次最长暂停时间由配置控制。
- 暂停期间不允许提交回答。
- 暂停期间可以保存草稿，但草稿不进入评分。
- 超过最长暂停时间后，系统可自动恢复计时或将面试置为 `EXPIRED`，由策略决定。

推荐默认策略：

```text
allow_pause = true
max_pause_count = 2
max_pause_minutes = 10
allow_restart = true
max_attempts = 2
restart_reuses_plan = true
browser_close_pauses_timer = false
```

---

## 7. 核心领域模型

### 7.0 Workspace

`Workspace` 表示资源归属边界。自部署模式下可以只有一个默认 workspace；托管服务模式下每个用户、团队或组织至少对应一个 workspace。

```python
DeploymentMode = Literal[
    "self_hosted",
    "hosted_service",
]

WorkspacePlan = Literal[
    "personal",
    "team",
    "enterprise",
]

@dataclass(slots=True)
class Workspace:
    workspace_id: str
    name: str
    owner_user_id: str
    deployment_mode: DeploymentMode
    plan: WorkspacePlan
    public_base_url: str
    allow_user_model_config: bool
    allow_platform_model_config: bool
    created_at: datetime
    updated_at: datetime
```

规则：

- 自部署模式默认创建 `default` workspace。
- 托管服务模式下，所有面试、候选人画像、模型配置、报告和文件都必须归属于某个 `workspace_id`。
- `public_base_url` 用于生成候选人链接，不能在业务代码里硬编码域名。
- 自部署模式通常 `allow_user_model_config=true`，`allow_platform_model_config=false`。
- 托管服务模式可以 `allow_platform_model_config=true`，也可以允许用户自带模型配置。
- Repository 查询必须带 workspace 过滤条件，避免托管服务下跨 workspace 读取数据。

### 7.1 InterviewSession

```python
@dataclass(slots=True)
class InterviewSession:
    interview_id: str
    workspace_id: str
    status: SessionStatus
    position_title: str
    candidate_name: str | None
    duration_minutes: int
    target_seniority: str | None
    jd_profile_id: str
    resume_profile_id: str
    model_config_id: str
    plan_id: str | None = None
    report_id: str | None = None
    created_by: str = ""
    created_at: datetime
    updated_at: datetime
```

`InterviewSession` 表示一次面试任务或面试链接。候选人重开时，不新建 JD/简历任务，而是在同一个 `interview_id` 下创建新的 `InterviewAttempt`。

状态类型必须拆开：

- `SessionStatus`：用于 `InterviewSession`。
- `AttemptStatus`：用于 `InterviewAttempt`。
- `TaskStatus`：用于 `InterviewTask`。

禁止复用一个大而全的 `InterviewStatus`，否则 `ABANDONED`、`PARTIAL_FAILED`、`WAITING_CANDIDATE` 这类只属于某一层的状态会污染其他层。

状态枚举：

```python
SessionStatus = Literal[
    "CREATED",
    "RESUME_PARSED",
    "JD_PARSED",
    "PLANNED",
    "READY",
    "IN_PROGRESS",
    "FOLLOW_UP",
    "PAUSED",
    "EVALUATING",
    "COMPLETED",
    "ARCHIVED",
    "FAILED_MODEL_CONFIG",
    "FAILED_PDF_PARSE",
    "FAILED_JD_PARSE",
    "FAILED_PLAN_GENERATION",
    "FAILED_EVALUATION",
    "FAILED_REPORT_GENERATION",
    "CANCELLED",
    "EXPIRED",
]

AttemptStatus = Literal[
    "PREPARING",
    "READY",
    "IN_PROGRESS",
    "FOLLOW_UP",
    "PAUSED",
    "EVALUATING",
    "COMPLETED",
    "ABANDONED",
    "EXPIRED",
    "CANCELLED",
    "FAILED",
]

TaskStatus = Literal[
    "TASK_CREATED",
    "PREPARING",
    "WAITING_CANDIDATE",
    "RUNNING",
    "PAUSED",
    "EVALUATING",
    "RETRYING",
    "COMPLETED",
    "PARTIAL_FAILED",
    "FAILED",
    "ABANDONED",
    "EXPIRED",
    "CANCELLED",
]

TaskStepStatus = Literal[
    "PENDING",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "SKIPPED",
    "RETRYING",
]
```

### 7.2 LLMModelConfig

`LLMModelConfig` 表示用户为本次面试选择的 OpenAI-compatible 模型配置。

```python
@dataclass(slots=True)
class LLMModelConfig:
    model_config_id: str
    workspace_id: str
    owner_user_id: str
    display_name: str | None
    provider_type: str = "openai_compatible"
    config_source: str
    base_url: str
    model: str
    encrypted_api_key: str
    status: str
    last_validated_at: datetime | None
    created_at: datetime
    updated_at: datetime
```

规则：

- 核心模型调用协议只支持 `provider_type="openai_compatible"`。
- `config_source` 可选值：`user_provided`、`platform_provided`。
- `base_url` 是 OpenAI-compatible API base，例如 `https://example.com/v1`。
- 系统调用 `{base_url}/chat/completions`。
- `api_key` 必须加密保存，不允许明文入库。
- API 响应、日志、事件中只能出现 masked key，例如 `sk-***abcd`。
- `InterviewSession` 绑定一个 `model_config_id`，本场面试所有 Agent 默认使用同一个模型。
- 重开 attempt 默认复用同一个 `model_config_id`。
- 托管服务中的平台模型配置只能被授权 workspace 使用，不能跨 workspace 泄露密钥或用量明细。

### 7.3 InterviewAttempt

```python
@dataclass(slots=True)
class InterviewAttempt:
    attempt_id: str
    interview_id: str
    attempt_no: int
    status: AttemptStatus
    current_question_id: str | None
    current_follow_up_id: str | None
    started_at: datetime | None
    paused_at: datetime | None
    stopped_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime | None
    total_paused_seconds: int = 0
    pause_count: int = 0
    is_active: bool = True
    ended_early: bool = False
    abandoned_reason: str | None = None
    created_at: datetime
    updated_at: datetime
```

规则：

- 候选人作答状态保存在 `InterviewAttempt`，不是 `InterviewSession`。
- 同一个 `InterviewSession` 可以有多个 attempt。
- 同一时间只有一个 `is_active=true` 的 attempt。
- attempt 创建时状态为 `PREPARING`，准备 task 完成后才进入 `READY`。
- 重开会把旧 attempt 置为 `ABANDONED` 且 `is_active=false`，再创建新 attempt。

### 7.3.1 InterviewTask

`InterviewTask` 是一次 attempt 的长生命周期执行任务。

```python
@dataclass(slots=True)
class InterviewTask:
    task_id: str
    interview_id: str
    attempt_id: str
    status: TaskStatus
    current_step: str
    progress: float
    failed_step_id: str | None
    error_code: str | None
    error_message: str | None
    error_detail_json: dict[str, object] | None
    retry_count: int = 0
    max_retries: int = 2
    last_error_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
```

规则：

- 每个 `InterviewAttempt` 对应一个 `InterviewTask`。
- 重开 attempt 时创建新的 task。
- PDF/JD 解析、计划生成、问答执行、评估、报告生成都可以表现为 task step。
- 候选人交互阶段不是后台一直运行，而是处于 `WAITING_CANDIDATE` 或 `RUNNING`。
- Task 是状态、失败、重试和恢复的唯一业务入口；日志只能作为补充证据，不能替代 task 记录。
- 每次失败都必须创建一条 `TaskFailureRecord`，不能只覆盖 task 上的 `error_message`。
- 关键步骤失败后 task 进入 `FAILED`；非关键步骤失败后可以进入 `PARTIAL_FAILED`，但必须保留 failure record。

Task 状态：

```text
TASK_CREATED
PREPARING
WAITING_CANDIDATE
RUNNING
PAUSED
EVALUATING
RETRYING
COMPLETED
PARTIAL_FAILED
ABANDONED
EXPIRED
CANCELLED
FAILED
```

Task 状态语义：

| 状态 | 含义 |
|---|---|
| `TASK_CREATED` | task 已创建但未开始执行 |
| `PREPARING` | 正在执行 PDF/JD/计划生成等准备步骤 |
| `WAITING_CANDIDATE` | 等候选人开始、继续或作答 |
| `RUNNING` | 候选人正在面试流程中 |
| `PAUSED` | 候选人主动暂停 |
| `EVALUATING` | 正在生成评估和报告 |
| `RETRYING` | 某个失败步骤正在重试 |
| `COMPLETED` | task 完成 |
| `PARTIAL_FAILED` | 非关键步骤失败，但主报告可用，例如画像更新失败 |
| `ABANDONED` | attempt 被重开废弃 |
| `EXPIRED` | 超时过期 |
| `CANCELLED` | 管理员或系统取消 |
| `FAILED` | 关键步骤失败，当前 task 无法继续 |

### 7.3.2 InterviewTaskStep

```python
@dataclass(slots=True)
class InterviewTaskStep:
    step_id: str
    task_id: str
    step_type: str
    status: TaskStepStatus
    started_at: datetime | None
    completed_at: datetime | None
    retry_count: int = 0
    error_code: str | None
    error_category: str | None
    error_message: str | None
    error_detail_json: dict[str, object] | None
    output_ref: str | None
```

`step_type` 示例：

- `model_config_validate`
- `resume_parse`
- `jd_parse`
- `candidate_match`
- `plan_generate`
- `answer_analyze`
- `followup_generate`
- `evidence_collect`
- `evaluation`
- `report_generate`
- `profile_memory_update`

标准步骤：

| step_type | 阶段 | 是否关键 | 失败后的默认 task 状态 |
|---|---|---|---|
| `model_config_validate` | 准备 | 是 | `FAILED` |
| `resume_parse` | 准备 | 是 | `FAILED` |
| `jd_parse` | 准备 | 是 | `FAILED` |
| `candidate_match` | 准备 | 是 | `FAILED` |
| `plan_generate` | 准备 | 是 | `FAILED` |
| `answer_analyze` | 面试 | 是 | `FAILED` |
| `followup_generate` | 面试 | 是 | `FAILED` |
| `evidence_collect` | 面试 | 是 | `FAILED` |
| `evaluation` | 评估 | 是 | `FAILED` |
| `report_generate` | 评估 | 是 | `FAILED` |
| `profile_memory_update` | 收尾 | 否 | `PARTIAL_FAILED` |

Step 状态：

```text
PENDING
RUNNING
SUCCEEDED
FAILED
SKIPPED
RETRYING
```

Step 失败规则：

- `model_config_validate`、`resume_parse`、`jd_parse`、`candidate_match`、`plan_generate`、`answer_analyze`、`followup_generate`、`evidence_collect`、`evaluation`、`report_generate` 是关键步骤。
- `profile_memory_update` 是非关键步骤，失败时 task 可以进入 `PARTIAL_FAILED`，报告仍然可用。
- step 从 `FAILED` 重试时必须先进入 `RETRYING`，并递增 `retry_count`。
- 重试成功后 step 进入 `SUCCEEDED`，task 清空 `failed_step_id`、`error_code`、`error_message`。
- 重试失败后新增一条 `TaskFailureRecord`，不能覆盖旧失败记录。

### 7.3.3 TaskFailureRecord

`TaskFailureRecord` 记录某个 task 或 step 的失败原因，用于管理端展示、重试和审计。

```python
@dataclass(slots=True)
class TaskFailureRecord:
    failure_id: str
    task_id: str
    step_id: str | None
    interview_id: str
    attempt_id: str
    step_type: str | None
    error_code: str
    error_category: str
    user_message: str
    technical_message: str | None
    retryable: bool
    recover_action: str | None
    raw_error_ref: str | None
    task_status_before: str
    task_status_after: str
    retry_of_failure_id: str | None
    resolved_at: datetime | None
    resolution: str | None
    created_at: datetime
```

`error_category` 示例：

- `model_config`
- `pdf_parse`
- `llm_call`
- `llm_schema`
- `planning`
- `interview_runtime`
- `evaluation`
- `report`
- `profile_memory`
- `storage`
- `timeout`
- `permission`

常见 `error_code`：

| error_code | 含义 | 是否可重试 |
|---|---|---|
| `MODEL_AUTH_FAILED` | API Key 无效或鉴权失败 | 否，需要用户修改配置 |
| `MODEL_RATE_LIMITED` | 模型接口限流 | 是 |
| `MODEL_TIMEOUT` | 模型调用超时 | 是 |
| `MODEL_SCHEMA_INVALID` | 模型输出无法通过 schema 校验 | 是 |
| `PDF_PARSE_EMPTY_TEXT` | PDF 无可提取文本 | 否，需要重新上传或启用 OCR |
| `RESUME_EXTRACT_FAILED` | 简历结构化失败 | 是 |
| `JD_EXTRACT_FAILED` | JD 结构化失败 | 是 |
| `CANDIDATE_MATCH_FAILED` | 简历与 JD 匹配分析失败 | 是 |
| `PLAN_GENERATION_FAILED` | 面试计划生成失败 | 是 |
| `ANSWER_ANALYSIS_FAILED` | 回答分析失败 | 是 |
| `FOLLOWUP_GENERATION_FAILED` | 追问生成失败 | 是 |
| `EVIDENCE_COLLECT_FAILED` | 证据收集失败 | 是 |
| `EVALUATION_FAILED` | 评估失败 | 是 |
| `REPORT_RENDER_FAILED` | 报告渲染失败 | 是 |
| `PROFILE_UPDATE_FAILED` | 候选人画像更新失败 | 是，但不阻塞报告 |
| `STORAGE_WRITE_FAILED` | 数据写入失败 | 是 |

`recover_action` 示例：

- `retry_step`
- `edit_model_config`
- `reupload_pdf`
- `contact_admin`
- `ignore_optional_step`

记录规则：

- `user_message` 用于前端展示，不能包含 API Key、堆栈、完整 prompt、完整 PDF 原文。
- `technical_message` 只存可排查摘要，例如 schema 校验字段、HTTP 状态码、异常类型。
- `raw_error_ref` 指向受控存储里的详细错误对象，默认只允许管理员访问。
- `retry_of_failure_id` 用于把多次重试串起来，管理端能看到失败链路。
- 如果失败已通过重试、改配置、重传 PDF 或忽略非关键步骤解决，必须写入 `resolved_at` 和 `resolution`。

### 7.3.4 TaskError

`TaskError` 是服务层内部错误归一化结构。底层异常不能直接向上冒泡到 Controller，也不能直接写入 `TaskFailureRecord`。

```python
@dataclass(slots=True)
class TaskError:
    error_code: str
    error_category: str
    user_message: str
    technical_message: str | None
    retryable: bool
    recover_action: str | None
    safe_detail_json: dict[str, object] | None = None
    raw_error_ref: str | None = None
```

映射规则：

- 模型 HTTP 401/403 映射为 `MODEL_AUTH_FAILED`。
- 模型 HTTP 429 映射为 `MODEL_RATE_LIMITED`。
- 模型请求超时映射为 `MODEL_TIMEOUT`。
- LLM 输出不符合 schema 映射为 `MODEL_SCHEMA_INVALID`。
- PDF 没有可提取文本映射为 `PDF_PARSE_EMPTY_TEXT`。
- 业务生成失败映射到对应步骤错误码，例如 `PLAN_GENERATION_FAILED`。

### 7.4 InterviewControlPolicy

```python
@dataclass(slots=True)
class InterviewControlPolicy:
    allow_pause: bool = True
    max_pause_count: int = 2
    max_pause_minutes: int = 10
    allow_restart: bool = True
    max_attempts: int = 2
    restart_reuses_plan: bool = True
    browser_close_pauses_timer: bool = False
    disconnected_grace_seconds: int = 0
```

### 7.5 AnswerDraft

```python
@dataclass(slots=True)
class AnswerDraft:
    draft_id: str
    workspace_id: str
    interview_id: str
    attempt_id: str
    question_id: str
    content: str
    updated_at: datetime
```

草稿只用于恢复输入框，不进入评分。

### 7.6 ResumeDocument

```python
@dataclass(slots=True)
class ResumeDocument:
    document_id: str
    workspace_id: str
    interview_id: str
    original_filename: str
    storage_uri: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    text_extract_status: str
    extracted_text: str
    page_count: int | None
    created_at: datetime
```

只支持 PDF。非 PDF 在上传阶段直接拒绝。

### 7.7 ResumeProfile

```python
@dataclass(slots=True)
class ResumeProfile:
    profile_id: str
    workspace_id: str
    candidate_name: str | None
    candidate_profile_id: str | None
    email: str | None
    phone: str | None
    education: list[EducationItem]
    work_experience: list[WorkExperienceItem]
    projects: list[ProjectItem]
    skills: list[SkillClaim]
    certificates: list[str]
    timeline: list[TimelineItem]
    claims: list[ResumeClaim]
    risk_flags: list[ResumeRiskFlag]
```

### 7.8 CandidateProfile

`CandidateProfile` 是候选人的长期画像。它跨多次面试存在，可以被系统更新，也可以被管理员修改。

```python
@dataclass(slots=True)
class CandidateProfile:
    candidate_profile_id: str
    workspace_id: str
    display_name: str | None
    primary_email: str | None
    primary_phone: str | None
    identity_hash: str | None
    current_summary: str
    ability_snapshot: dict[str, float]
    tags: list[str]
    risk_flags: list[str]
    memory_item_ids: list[str]
    interview_count: int
    last_interview_at: datetime | None
    created_at: datetime
    updated_at: datetime
```

规则：

- `identity_hash` 用于去重候选人，推荐由邮箱或手机号归一化后哈希生成。
- 如果无法识别候选人身份，可以创建临时 profile，再由管理员合并。
- `ability_snapshot` 保存长期能力快照，例如 `{ "system_design": 7.2, "communication": 8.0 }`。
- `current_summary` 是供 PlannerCouncil 使用的短摘要，不是完整历史。

### 7.9 CandidateMemoryItem

```python
@dataclass(slots=True)
class CandidateMemoryItem:
    memory_id: str
    workspace_id: str
    candidate_profile_id: str
    memory_type: str
    content: str
    source: str
    source_ref: str | None
    confidence: float
    status: str
    created_by: str
    created_at: datetime
    updated_at: datetime
```

`memory_type` 示例：

- `strength`
- `weakness`
- `risk`
- `project_experience`
- `skill_signal`
- `interview_note`
- `admin_note`

`source` 示例：

- `system_generated`
- `admin_edited`
- `admin_created`

`status` 示例：

- `active`
- `archived`
- `disputed`

### 7.10 CandidateProfileRevision

```python
@dataclass(slots=True)
class CandidateProfileRevision:
    revision_id: str
    workspace_id: str
    candidate_profile_id: str
    target_type: str
    target_id: str
    before_json: dict[str, object] | None
    after_json: dict[str, object]
    edited_by: str
    edit_reason: str | None
    created_at: datetime
```

所有手动修改和系统合并都必须记录 revision。

### 7.11 ProfileUpdateSuggestion

面试完成后，EvaluatorCouncil 或 ProfileMemoryService 生成画像更新建议。

```python
@dataclass(slots=True)
class ProfileUpdateSuggestion:
    suggestion_id: str
    workspace_id: str
    candidate_profile_id: str
    interview_id: str
    attempt_id: str
    report_id: str
    suggested_memory_items: list[CandidateMemoryItem]
    suggested_ability_delta: dict[str, float]
    rationale: str
    status: str
    created_at: datetime
```

画像更新策略由 workspace 配置控制：可以自动写入 `system_generated` memory，也可以要求管理员确认。无论采用哪种策略，都必须允许管理员编辑、归档和查看 revision。

### 7.12 ResumeClaim

简历声明是可以在面试里验证或挑战的一句话。

```python
@dataclass(slots=True)
class ResumeClaim:
    claim_id: str
    source_section: str
    text: str
    claim_type: str
    related_project: str | None
    ability_points: list[str]
    confidence: float
```

示例：

- “负责订单系统架构设计。”
- “优化 MySQL 慢查询。”
- “使用 Redis 提升接口性能。”
- “参与微服务拆分。”

### 7.13 JDProfile

```python
@dataclass(slots=True)
class JDProfile:
    jd_profile_id: str
    workspace_id: str
    position_title: str
    seniority: str | None
    responsibilities: list[str]
    required_skills: list[JDRequirement]
    preferred_skills: list[JDRequirement]
    domain_keywords: list[str]
    evaluation_focus: list[str]
```

### 7.14 JDRequirement

```python
@dataclass(slots=True)
class JDRequirement:
    requirement_id: str
    name: str
    category: str
    importance: float
    raw_text: str
    ability_points: list[str]
```

### 7.15 CandidateJDMatch

```python
@dataclass(slots=True)
class CandidateJDMatch:
    match_id: str
    workspace_id: str
    interview_id: str
    matched_requirements: list[MatchedRequirement]
    missing_requirements: list[MissingRequirement]
    uncertain_requirements: list[UncertainRequirement]
    recommended_tracks: list[str]
```

匹配结果用于决定面试重点。

### 7.16 InterviewPlan

```python
@dataclass(slots=True)
class InterviewPlan:
    plan_id: str
    workspace_id: str
    interview_id: str
    duration_minutes: int
    tracks: list[AssessmentTrackPlan]
    questions: list[InterviewQuestion]
    coverage: list[CoverageItem]
    created_at: datetime
```

### 7.17 InterviewQuestion

```python
@dataclass(slots=True)
class InterviewQuestion:
    question_id: str
    track_id: str
    title: str
    prompt: str
    question_type: str
    target_ability_points: list[str]
    resume_claim_ids: list[str]
    jd_requirement_ids: list[str]
    expected_signal: list[str]
    risk_signal: list[str]
    rubric: QuestionRubric
    follow_up_policy: FollowUpPolicy
    estimated_minutes: int
```

候选人只能看到 `title`、`prompt` 和必要上下文，看不到 rubric、预期信号、风险信号、简历声明 ID、JD 要求 ID。

### 7.18 AnswerTurn

```python
@dataclass(slots=True)
class AnswerTurn:
    turn_id: str
    workspace_id: str
    interview_id: str
    attempt_id: str
    question_id: str
    parent_turn_id: str | None
    speaker: str
    content: str
    created_at: datetime
```

### 7.19 Evidence

```python
@dataclass(slots=True)
class Evidence:
    evidence_id: str
    workspace_id: str
    interview_id: str
    attempt_id: str
    question_id: str | None
    dimension: str
    polarity: str
    summary: str
    quote: str | None
    source_turn_id: str | None
    confidence: float
```

`polarity` 可选值：

- `positive`
- `negative`
- `neutral`
- `risk`

### 7.20 EvaluationReport

```python
@dataclass(slots=True)
class EvaluationReport:
    report_id: str
    workspace_id: str
    interview_id: str
    attempt_id: str
    candidate_profile_id: str
    overall_score: float
    recommendation: str
    dimension_scores: list[DimensionScore]
    track_scores: list[TrackScore]
    strengths: list[str]
    weaknesses: list[str]
    risk_flags: list[EvaluationRiskFlag]
    jd_fit_summary: str
    ended_early: bool
    evidence_ids: list[str]
    generated_at: datetime
```

`recommendation` 可选值：

- `strong_recommend`
- `recommend`
- `hold`
- `not_recommend`

### 7.21 InterviewCaseFile

`InterviewCaseFile` 是多智能体协作的共享黑板。它不替代数据库，而是当前面试的结构化工作视图。

```python
@dataclass(slots=True)
class InterviewCaseFile:
    workspace_id: str
    interview_id: str
    attempt_id: str
    candidate_profile_id: str | None
    resume_profile_id: str
    jd_profile_id: str
    match_id: str | None
    plan_id: str | None
    finding_ids: list[str]
    evidence_ids: list[str]
    risk_flag_ids: list[str]
    updated_at: datetime
```

### 7.22 ContextPacket

`ContextPacket` 是 harness 发给某个 Agent 的最小上下文包。

```python
@dataclass(slots=True)
class ContextPacket:
    packet_id: str
    workspace_id: str
    interview_id: str
    attempt_id: str
    target_agent: str
    task_type: str
    payload: dict[str, object]
    allowed_refs: list[str]
    token_budget: int
    created_at: datetime
```

`payload` 只能包含当前任务需要的结构化对象或片段，不能直接塞入全量 PDF 文本和完整面试记录。

### 7.23 AgentFinding

`AgentFinding` 是子 Agent 写入 CaseFile 的结构化发现。

```python
@dataclass(slots=True)
class AgentFinding:
    finding_id: str
    interview_id: str
    attempt_id: str
    source_agent: str
    finding_type: str
    summary: str
    refs: list[str]
    confidence: float
    payload: dict[str, object]
    created_at: datetime
```

`finding_type` 示例：

- `resume_risk`
- `jd_priority`
- `match_gap`
- `question_coverage`
- `answer_depth`
- `project_authenticity_signal`
- `contradiction`
- `score_suggestion`

### 7.24 CouncilResult

每个 AgentCouncil 对外只返回一个 `CouncilResult`。

```python
@dataclass(slots=True)
class CouncilResult:
    council_name: str
    interview_id: str
    attempt_id: str
    status: str
    finding_ids: list[str]
    evidence_ids: list[str]
    output: dict[str, object]
    warnings: list[str]
```

---

## 8. AssessmentTrack 横向扩展机制

`AssessmentTrack` 是系统横向扩展的核心抽象。

每个 Track 定义：

- 考察什么能力。
- 如何基于 JD 和简历生成问题。
- 如何追问。
- 如何评分。
- 收集哪些证据。

```python
class AssessmentTrack(Protocol):
    track_id: str
    name: str

    async def plan(
        self,
        jd_profile: JDProfile,
        resume_profile: ResumeProfile,
        match: CandidateJDMatch,
        knowledge: KnowledgeContext,
    ) -> AssessmentTrackPlan:
        ...

    async def generate_questions(
        self,
        plan: AssessmentTrackPlan,
        context: PlanningContext,
    ) -> list[InterviewQuestion]:
        ...
```

### 8.1 ProjectDeepDiveTrack

目标：验证候选人是否真的参与过简历项目。

典型问题：

- “你简历中提到订单系统，请讲一下从下单到支付回调的核心链路。”
- “这个项目里你个人负责的部分是什么？”
- “这个项目中最难的一次线上问题是什么？”

正向信号：

- 能说出具体架构细节。
- 能明确个人贡献。
- 能解释取舍和失败场景。
- 能讲清数据流和异常路径。

风险信号：

- 只堆技术名词。
- 讲不清核心链路。
- 分不清团队工作和个人工作。
- 与简历时间线冲突。

### 8.2 JDCompetencyTrack

目标：考察 JD 中的必须技能。

典型问题：

- “JD 要求数据库优化，你会如何排查一个慢查询？”
- “JD 提到微服务经验，你觉得微服务主要解决了什么问题，又带来了什么问题？”

### 8.3 SystemDesignTrack

目标：考察架构设计能力。

典型问题：

- “设计一个千万用户的通知系统。”
- “如果要设计一个招聘平台，你会如何拆分模块？”

考察点：

- 需求澄清。
- 模块边界。
- 数据模型。
- 可扩展性。
- 可靠性。
- 安全性。

### 8.4 TroubleshootingTrack

目标：考察线上问题分析能力。

典型问题：

- “某接口上线后 P95 延迟突然升高，你怎么排查？”
- “消息队列积压持续增长，你会先看什么？”

### 8.5 TechnicalTradeoffTrack

目标：考察工程判断和技术取舍。

典型问题：

- “什么时候应该用 Redis 缓存，什么时候不该用？”
- “什么情况下单体架构比微服务更合适？”

### 8.6 CollaborationTrack

目标：考察沟通、协作、owner 意识。

典型问题：

- “遇到需求不清晰时你怎么推进？”
- “和同事在技术方案上有分歧时你怎么处理？”

---

## 9. 评分模型

默认评分维度：

| 维度 | 权重 | 说明 |
|---|---:|---|
| 技术理解 | 20% | 概念准确性、边界理解、技术深度 |
| 项目真实性 | 20% | 简历项目是否可信、细节是否真实 |
| 岗位匹配度 | 20% | 候选人证据与 JD 要求的匹配程度 |
| 工程判断 | 15% | 技术取舍、可维护性、可靠性、成本意识 |
| 问题分析 | 15% | 排查路径、假设验证、结构化思考 |
| 沟通表达 | 10% | 表达清晰度、术语准确性、追问回应能力 |

每个维度 0 到 10 分。

总分计算：

```python
overall_score = sum(score * weight for score, weight in dimension_scores)
```

推荐结论：

| 总分 | 结论 |
|---:|---|
| 8.5 - 10.0 | strong_recommend |
| 7.0 - 8.4 | recommend |
| 5.5 - 6.9 | hold |
| 0.0 - 5.4 | not_recommend |

风险降级规则：

- 项目真实性高风险：结论至少降一级。
- 简历关键声明与回答严重矛盾：结论降一到两级。
- JD 必须技能完全答不上来：结论至少降一级。

---

## 10. KnowledgeProvider 设计

### 10.1 定位

`KnowledgeProvider` 是可选领域知识接口，不是主线依赖。核心主线不内置知识库，不做向量索引，不做 embedding。

默认实现：

```text
NoopKnowledgeProvider
```

它永远返回空上下文。

### 10.2 接口

```python
class KnowledgeProvider(Protocol):
    async def retrieve(self, request: KnowledgeRequest) -> KnowledgeContext:
        ...
```

```python
@dataclass(slots=True)
class KnowledgeRequest:
    purpose: str
    jd_profile: JDProfile | None = None
    resume_profile: ResumeProfile | None = None
    match: CandidateJDMatch | None = None
    current_question: InterviewQuestion | None = None
    candidate_answer: str | None = None
    ability_points: list[str] = field(default_factory=list)
    limit: int = 5
```

`purpose` 可选值：

- `jd_parsing`
- `resume_enrichment`
- `planning`
- `question_generation`
- `follow_up`
- `evaluation`
- `reporting`

```python
@dataclass(slots=True)
class KnowledgeContext:
    available: bool = False
    source: str = "none"
    items: list[KnowledgeItem] = field(default_factory=list)
```

```python
@dataclass(slots=True)
class KnowledgeItem:
    item_id: str
    title: str
    content: str
    item_type: str
    metadata: dict[str, object]
    score: float | None = None
```

### 10.3 空实现

```python
class NoopKnowledgeProvider:
    async def retrieve(self, request: KnowledgeRequest) -> KnowledgeContext:
        return KnowledgeContext()
```

### 10.4 调用约束

所有 Agent 可以调用 KnowledgeProvider，但必须允许空结果。

```python
knowledge = await knowledge_provider.retrieve(request)
if not knowledge.available:
    # 继续使用 JD、简历、问答上下文完成任务
    pass
```

任何业务模块都不能直接依赖向量库、embedding、chunk、top_k 等 RAG 细节。启用 RAG 时，只替换 `KnowledgeProvider` 实现。

---

## 11. PDF 简历处理

### 11.1 上传规则

- 只接受 `.pdf`。
- MIME 必须是 `application/pdf`。
- 文件大小上限由配置控制。
- 保存前计算 SHA-256。
- 文件保存到非静态目录。
- 存储文件名使用随机 ID，不使用原始文件名。
- 原始文件名只作为元数据保存。

### 11.2 文本提取

接口：

```python
class PdfTextExtractor(Protocol):
    async def extract(self, file: StoredFile) -> PdfTextExtractionResult:
        ...
```

结果：

```python
@dataclass(slots=True)
class PdfTextExtractionResult:
    status: str
    text: str
    page_count: int | None
    warnings: list[str]
```

处理流程：

```text
读取 PDF
-> 尝试原生文本提取
-> 清理页眉页脚和多余空白
-> 检测是否扫描版 PDF
-> 如果没有启用 OCR，则返回 FAILED_PDF_PARSE
```

OCR 是独立简历处理扩展模块，不进入核心面试主线。启用 OCR 时，只替换或增强 `PdfTextExtractor`。

### 11.3 简历结构化

ResumeExtractor 把原始文本转成 `ResumeProfile`。

LLM 输出必须符合 JSON schema：

```json
{
  "candidate_name": "string|null",
  "education": [],
  "work_experience": [],
  "projects": [],
  "skills": [],
  "timeline": [],
  "claims": [],
  "risk_flags": []
}
```

校验规则：

- 缺失字段转为空数组或 null。
- 日期尽量标准化。
- 不能标准化的日期保留原文。
- 每个项目至少生成一个 `ResumeClaim`。

---

## 12. JD 解析

JDExtractor 把原始 JD 文本转成 `JDProfile`。

LLM 输出 schema：

```json
{
  "position_title": "string",
  "seniority": "junior|mid|senior|expert|null",
  "responsibilities": ["string"],
  "required_skills": [
    {
      "name": "string",
      "category": "string",
      "importance": 0.0,
      "raw_text": "string",
      "ability_points": ["string"]
    }
  ],
  "preferred_skills": [],
  "domain_keywords": [],
  "evaluation_focus": []
}
```

JD 解析不能凭空扩写岗位要求。如果 KnowledgeProvider 没有返回内容，只做结构化和归一化。

---

## 13. JD 与简历匹配

Matcher 比较 `JDProfile` 和 `ResumeProfile`。

输出四类结果：

1. `matched_requirements`：JD 要求在简历中有支撑。
2. `missing_requirements`：JD 要求但简历没有体现。
3. `uncertain_requirements`：简历模糊提到，需面试验证。
4. `over_claimed_areas`：简历说得很强，但缺少支撑细节。

示例：

```json
{
  "matched_requirements": [
    {
      "jd_requirement": "MySQL 优化",
      "resume_evidence": "在订单系统中优化慢查询",
      "confidence": 0.72,
      "recommended_track": "project_deep_dive"
    }
  ],
  "uncertain_requirements": [
    {
      "jd_requirement": "分布式系统设计",
      "reason": "简历提到微服务，但没有架构细节",
      "recommended_track": "system_design"
    }
  ]
}
```

---

## 14. 面试计划生成

PlannerAgent 输入：

- `JDProfile`
- `ResumeProfile`
- `CandidateJDMatch`
- `KnowledgeContext`
- 面试时长
- 岗位级别

PlannerAgent 输出：

- `InterviewPlan`
- 有序问题列表
- 能力覆盖矩阵

计划生成规则：

- JD 必须要求尽量被问题覆盖。
- 简历高价值项目必须被深挖。
- 问题必须是非代码类问题。
- 问题要同时包含简历切入题和场景题。
- 预留追问时间。
- 不问与 JD 和简历无关的八股题。

45 分钟默认分配：

| Track | 时间 |
|---|---:|
| 项目深挖 | 15 分钟 |
| JD 技能匹配 | 10 分钟 |
| 系统设计或故障排查 | 10 分钟 |
| 技术取舍 | 5 分钟 |
| 协作与收尾 | 5 分钟 |

---

## 15. 面试执行

### 15.1 展示问题

候选人看到：

- 问题标题。
- 问题正文。
- 必要背景。
- 文本回答框。

候选人看不到：

- Rubric。
- 预期信号。
- 风险信号。
- 简历声明 ID。
- JD 要求 ID。

### 15.2 回答分析

候选人提交回答后，InterviewerAgent 分析：

- 回答是否完整。
- 技术细节是否具体。
- 是否空泛。
- 是否与前文矛盾。
- 是否与简历声明矛盾。
- 是否需要追问。

追问触发器：

| Trigger | 示例 |
|---|---|
| `too_vague` | “我们做了优化”，但没有方法 |
| `missing_personal_role` | 只说团队做了，没说自己负责什么 |
| `concept_confusion` | 混淆缓存穿透和缓存击穿 |
| `no_tradeoff` | 只给方案，不讲代价 |
| `unsupported_resume_claim` | 讲不清简历里的项目 |
| `contradiction` | 当前回答和之前回答冲突 |

### 15.3 追问策略

```python
@dataclass(slots=True)
class FollowUpPolicy:
    max_follow_ups: int
    triggers: list[str]
    stop_conditions: list[str]
```

默认策略：

- 每题最多追问两轮。
- 回答足够具体时停止追问。
- 超过时间预算时停止追问。

---

## 16. 证据收集

EvidenceCollector 贯穿整个面试。

证据来源：

- JD 要求。
- 简历声明。
- 面试问题。
- 候选人回答。
- 追问回答。
- 矛盾检测。
- 评估观察。

证据类型：

- `technical_depth`
- `project_authenticity`
- `jd_fit`
- `engineering_judgment`
- `problem_analysis`
- `communication`
- `risk`

证据示例：

```json
{
  "dimension": "project_authenticity",
  "polarity": "positive",
  "summary": "候选人能清楚解释订单状态流转和支付回调重试机制。",
  "quote": "我们把支付回调记录成幂等事件，失败后由定时任务重试。",
  "confidence": 0.84
}
```

---

## 17. 评估流程

EvaluatorAgent 输入：

- `InterviewPlan`
- 所有 `AnswerTurn`
- 已收集的 `Evidence`
- `JDProfile`
- `ResumeProfile`
- 可选 `KnowledgeContext`

评估步骤：

1. 对每道题评分。
2. 抽取正向和负向证据。
3. 对每个 Track 评分。
4. 聚合到六个评分维度。
5. 检测风险点。
6. 生成推荐结论。
7. 输出结构化报告。

题目级 Rubric：

```python
@dataclass(slots=True)
class QuestionRubric:
    dimension_weights: dict[str, float]
    strong_signals: list[str]
    acceptable_signals: list[str]
    weak_signals: list[str]
    risk_signals: list[str]
```

维度评分：

```python
@dataclass(slots=True)
class DimensionScore:
    dimension: str
    score: float
    weight: float
    evidence_ids: list[str]
    reasoning: str
```

Evaluator 输出必须是可校验 JSON。

### 17.1 候选人画像更新

评估完成后，系统调用 `ProfileMemoryService` 更新候选人长期画像。

流程：

```text
EvaluationReport + Evidence + AnswerTurns
-> 生成 ProfileUpdateSuggestion
-> 写入 CandidateMemoryItem
-> 更新 ability_snapshot 和 current_summary
-> 写入 CandidateProfileRevision
```

画像更新原则：

- 只写入有证据支撑的长期观察。
- 一次偶然表现不要过度改变长期画像。
- 风险类记忆必须保留来源。
- 管理员修改优先级高于系统自动生成。
- 后续面试只能读取画像摘要和相关 memory item，不能把全部历史塞入上下文。

---

## 18. 报告设计

### 18.1 管理端报告

包含：

1. 总体推荐结论。
2. 岗位匹配摘要。
3. 六维评分。
4. Track 评分。
5. 优势。
6. 短板。
7. 项目真实性分析。
8. JD 要求覆盖情况。
9. 风险点。
10. 证据详情。
11. 面试回放。

### 18.2 候选人报告

可以提供简化版：

1. 整体表现摘要。
2. 优势。
3. 改进建议。

候选人报告不能暴露内部风险评分 prompt 和面试官私有备注。

### 18.3 ReportRenderer

```python
class ReportRenderer(Protocol):
    async def render(self, report: EvaluationReport, format: str) -> RenderedReport:
        ...
```

核心格式：

- JSON
- HTML

PDF 导出通过 `ReportRenderer` 扩展实现，不改变报告结构化数据。

---

## 19. 应用服务设计

### 19.1 InterviewService

所有业务入口都必须经过它。

```python
class InterviewService:
    async def create_interview(self, command: CreateInterviewCommand) -> InterviewSession:
        ...

    async def start_interview(self, interview_id: str, user_id: str) -> InterviewSession:
        ...

    async def submit_answer(self, command: SubmitAnswerCommand) -> SubmitAnswerResult:
        ...

    async def finish_interview(self, interview_id: str) -> EvaluationReport:
        ...

    async def get_report(self, interview_id: str) -> EvaluationReport:
        ...
```

Controller 不能直接调用 Agent。

`InterviewService` 不能在业务方法里散落 `try/except` 后直接改状态。所有 task step 的开始、成功、失败、重试和恢复都通过 `TaskService` 统一记录。

### 19.1.1 TaskService

```python
class TaskService:
    async def start_step(self, task_id: str, step_type: str) -> InterviewTaskStep:
        ...

    async def complete_step(
        self,
        task_id: str,
        step_id: str,
        output_ref: str | None = None,
    ) -> None:
        ...

    async def fail_step(
        self,
        task_id: str,
        step_id: str | None,
        error: TaskError,
    ) -> TaskFailureRecord:
        ...

    async def retry_step(
        self,
        task_id: str,
        step_id: str,
        requested_by: str,
    ) -> InterviewTask:
        ...

    async def resolve_failure(
        self,
        failure_id: str,
        resolution: str,
        resolved_by: str,
    ) -> None:
        ...
```

规则：

- `fail_step` 必须同时更新 task、step、failure record 和 `AgentEvent`。
- 关键步骤失败时 task 进入 `FAILED`；非关键步骤失败时 task 进入 `PARTIAL_FAILED`。
- 可重试错误在未超过 `max_retries` 时允许 `retry_step`；不可重试错误只能走配置修改、重新上传或人工取消。
- 重试是显式动作，不能在后台无限自动重试。
- `TaskError` 由底层异常归一化得到，必须包含 `error_code`、`error_category`、`user_message`、`retryable` 和 `recover_action`。

### 19.2 ResumeIngestionService

```python
class ResumeIngestionService:
    async def ingest_pdf(self, file: UploadFile) -> ResumeDocument:
        ...

    async def parse_resume(self, document_id: str) -> ResumeProfile:
        ...
```

### 19.2.1 CandidateProfileService

```python
class CandidateProfileService:
    async def find_or_create_from_resume(self, resume_profile: ResumeProfile) -> CandidateProfile:
        ...

    async def get_profile(self, candidate_profile_id: str) -> CandidateProfile:
        ...

    async def update_profile(self, command: UpdateCandidateProfileCommand) -> CandidateProfile:
        ...

    async def add_memory(self, command: AddCandidateMemoryCommand) -> CandidateMemoryItem:
        ...

    async def update_memory(self, command: UpdateCandidateMemoryCommand) -> CandidateMemoryItem:
        ...

    async def archive_memory(self, memory_id: str, edited_by: str, reason: str | None = None) -> None:
        ...

    async def build_summary(self, candidate_profile_id: str) -> CandidateProfileSummary:
        ...
```

### 19.2.2 ProfileMemoryService

```python
class ProfileMemoryService:
    async def generate_update_suggestion(
        self,
        report: EvaluationReport,
        evidence: list[Evidence],
        turns: list[AnswerTurn],
    ) -> ProfileUpdateSuggestion:
        ...

    async def apply_suggestion(self, suggestion_id: str, mode: str = "auto") -> CandidateProfile:
        ...
```

`ProfileMemoryService` 不直接读取完整 PDF，只使用报告、证据和必要回答片段。

### 19.3 PlanningService

```python
class PlanningService:
    async def build_plan(self, interview_id: str) -> InterviewPlan:
        ...
```

### 19.4 EvaluationService

```python
class EvaluationService:
    async def evaluate(self, interview_id: str) -> EvaluationReport:
        ...
```

### 19.5 ModelConfigService

```python
class ModelConfigService:
    async def validate_openai_compatible(
        self,
        base_url: str,
        api_key: str,
        model: str,
    ) -> ModelValidationResult:
        ...

    async def create_config(
        self,
        owner_user_id: str,
        base_url: str,
        api_key: str,
        model: str,
        display_name: str | None = None,
    ) -> LLMModelConfig:
        ...

    async def get_client(self, model_config_id: str) -> LLMClient:
        ...
```

规则：

- `validate_openai_compatible` 使用一次轻量请求验证配置是否可用。
- `create_config` 负责加密 `api_key` 后再保存，初始状态为 `PENDING_VALIDATION`。
- `get_client` 返回 `OpenAICompatibleLLMClient`，Agent 只接触 client，不接触密钥。
- 验证成功后配置状态变为 `VALID`；验证失败后配置状态变为 `INVALID`。
- 如果模型配置验证失败，创建面试返回失败 task；`TaskFailureRecord` 记录 `MODEL_AUTH_FAILED`、`MODEL_TIMEOUT` 或 `MODEL_RATE_LIMITED` 等原因。

---

## 20. API 设计

Base path：

```text
/api
```

### 20.1 管理端 API

创建面试：

```http
POST /api/admin/interviews
Content-Type: multipart/form-data

fields:
  resume_pdf: file
  jd_text: string
  position_title: string
  duration_minutes: integer
  target_seniority: string optional
  model_base_url: string
  model_api_key: string
  model_name: string
  model_display_name: string optional
```

响应：

```json
{
  "interview_id": "iv_123",
  "attempt_id": "att_001",
  "task_id": "task_001",
  "session_status": "READY",
  "attempt_status": "READY",
  "task_status": "WAITING_CANDIDATE",
  "candidate_link": "https://example.com/interview/iv_123",
  "model_config": {
    "provider_type": "openai_compatible",
    "base_url": "https://example.com/v1",
    "model": "example-chat-model",
    "api_key_masked": "sk-***abcd"
  },
  "plan_summary": {}
}
```

验证模型配置：

```http
POST /api/admin/model-configs/validate
Content-Type: application/json

{
  "base_url": "https://example.com/v1",
  "api_key": "sk-...",
  "model": "example-chat-model"
}
```

响应：

```json
{
  "valid": true,
  "provider_type": "openai_compatible",
  "model": "example-chat-model",
  "latency_ms": 820
}
```

面试列表：

```http
GET /api/admin/interviews
```

查看报告：

```http
GET /api/admin/interviews/{interview_id}/report
```

查看回放：

```http
GET /api/admin/interviews/{interview_id}/replay
```

查看当前 task 状态：

```http
GET /api/admin/interviews/{interview_id}/task
```

响应：

```json
{
  "task_id": "task_123",
  "attempt_id": "att_002",
  "task_status": "FAILED",
  "current_step": "plan_generate",
  "progress": 0.35,
  "failed_step_id": "step_456",
  "error_code": "PLAN_GENERATION_FAILED",
  "error_message": "面试计划生成失败，请重试或检查模型配置。",
  "retry_count": 1,
  "max_retries": 2,
  "last_error_at": "2026-05-25T10:20:00Z"
}
```

查看 task 失败记录：

```http
GET /api/admin/interviews/{interview_id}/task/failures
```

响应：

```json
{
  "items": [
    {
      "failure_id": "fail_123",
      "task_id": "task_123",
      "step_id": "step_456",
      "step_type": "plan_generate",
      "error_code": "PLAN_GENERATION_FAILED",
      "error_category": "planning",
      "user_message": "面试计划生成失败，请重试。",
      "retryable": true,
      "recover_action": "retry_step",
      "created_at": "2026-05-25T10:20:00Z",
      "resolved_at": null
    }
  ]
}
```

重试失败 step：

```http
POST /api/admin/interviews/{interview_id}/task/steps/{step_id}/retry
Content-Type: application/json

{
  "reason": "模型服务恢复后重试"
}
```

忽略非关键失败：

```http
POST /api/admin/interviews/{interview_id}/task/failures/{failure_id}/ignore
Content-Type: application/json

{
  "reason": "画像更新失败不阻塞本次报告交付"
}
```

候选人画像列表：

```http
GET /api/admin/candidates
```

查看候选人画像：

```http
GET /api/admin/candidates/{candidate_profile_id}
```

更新候选人画像：

```http
PATCH /api/admin/candidates/{candidate_profile_id}
Content-Type: application/json

{
  "display_name": "张三",
  "tags": ["后端", "强沟通"],
  "risk_flags": ["项目细节需复核"],
  "edit_reason": "管理员人工修正"
}
```

新增长期记忆：

```http
POST /api/admin/candidates/{candidate_profile_id}/memories
Content-Type: application/json

{
  "memory_type": "strength",
  "content": "候选人能清晰解释订单状态机和支付回调重试机制。",
  "confidence": 0.9,
  "edit_reason": "根据 2026-05-25 面试补充"
}
```

修改长期记忆：

```http
PATCH /api/admin/candidates/{candidate_profile_id}/memories/{memory_id}
Content-Type: application/json

{
  "content": "候选人对订单状态机理解较清晰，但支付异常处理仍需复核。",
  "status": "active",
  "edit_reason": "修正过度乐观表述"
}
```

归档长期记忆：

```http
POST /api/admin/candidates/{candidate_profile_id}/memories/{memory_id}/archive
Content-Type: application/json

{
  "reason": "信息过期"
}
```

### 20.2 候选人 API

恢复入口：

```http
GET /api/interviews/{interview_id}/resume?token={candidate_token}
```

开始面试：

```http
POST /api/interviews/{interview_id}/start
```

获取当前问题：

```http
GET /api/interviews/{interview_id}/current-question
```

提交回答：

```http
POST /api/interviews/{interview_id}/answers
Content-Type: application/json

{
  "question_id": "q_123",
  "answer": "..."
}
```

响应：

```json
{
  "accepted": true,
  "next_action": "follow_up",
  "follow_up": {
    "question_id": "q_123_fu_1",
    "prompt": "请更具体说明你在这个项目里的个人贡献。"
  }
}
```

结束面试：

```http
POST /api/interviews/{interview_id}/finish
```

暂停面试：

```http
POST /api/interviews/{interview_id}/pause
Content-Type: application/json

{
  "attempt_id": "att_002",
  "reason": "candidate_requested"
}
```

继续面试：

```http
POST /api/interviews/{interview_id}/continue
Content-Type: application/json

{
  "attempt_id": "att_002"
}
```

提前结束并提交评估：

```http
POST /api/interviews/{interview_id}/stop
Content-Type: application/json

{
  "attempt_id": "att_002",
  "reason": "candidate_finished_early"
}
```

重开新的面试 attempt：

```http
POST /api/interviews/{interview_id}/restart
Content-Type: application/json

{
  "from_attempt_id": "att_002"
}
```

保存草稿：

```http
PUT /api/interviews/{interview_id}/draft
Content-Type: application/json

{
  "attempt_id": "att_002",
  "question_id": "q_123",
  "content": "尚未提交的回答草稿"
}
```

### 20.3 系统 API

健康检查：

```http
GET /api/health
```

就绪检查：

```http
GET /api/ready
```

---

## 21. 存储设计

系统使用 PostgreSQL 作为唯一主数据库。所有生产、自部署和托管服务部署都基于 PostgreSQL 设计，不提供 SQLite 降级路径。

Redis 是标准基础设施，用于：

- 候选人会话短期状态缓存。
- 分布式锁，例如同一 `interview_id` 的 active attempt 创建和重开互斥。
- 幂等提交去重，例如重复 `turn_id` 或重复 answer submit。
- 任务执行协调和短期进度缓存。
- 速率限制和防刷控制。
- 模型配置验证、LLM 调用和报告生成的短期重试节流。

持久化真相仍然在 PostgreSQL。Redis 中的数据都必须可以从 PostgreSQL 和事件记录恢复，不能作为长期事实来源。

### 21.1 workspaces

| 字段 | 类型 |
|---|---|
| workspace_id | text primary key |
| name | text |
| owner_user_id | text |
| deployment_mode | text |
| plan | text |
| public_base_url | text |
| allow_user_model_config | boolean |
| allow_platform_model_config | boolean |
| created_at | timestamp |
| updated_at | timestamp |

约束：

- `deployment_mode` 取值：`self_hosted`、`hosted_service`。
- 自部署模式可以只有一个默认 workspace。
- 托管服务模式下所有业务数据查询都必须带 `workspace_id`。
- `public_base_url` 用于生成候选人链接。

### 21.2 llm_model_configs

| 字段 | 类型 |
|---|---|
| model_config_id | text primary key |
| workspace_id | text |
| owner_user_id | text |
| display_name | text null |
| provider_type | text |
| config_source | text |
| base_url | text |
| model | text |
| encrypted_api_key | text |
| status | text |
| last_validated_at | timestamp null |
| created_at | timestamp |
| updated_at | timestamp |

约束：

- `provider_type` 当前只能是 `openai_compatible`。
- `config_source` 取值：`user_provided`、`platform_provided`。
- `status` 取值：`PENDING_VALIDATION`、`VALID`、`INVALID`、`DISABLED`。
- `encrypted_api_key` 必须是加密值，不能保存明文。
- 查询接口不返回 `encrypted_api_key`。
- 托管服务模式下，平台模型配置需要按 workspace 授权使用。

### 21.3 interview_sessions

| 字段 | 类型 |
|---|---|
| interview_id | text primary key |
| workspace_id | text |
| status | text |
| position_title | text |
| candidate_name | text null |
| duration_minutes | integer |
| target_seniority | text null |
| candidate_profile_id | text null |
| jd_profile_id | text |
| resume_profile_id | text |
| model_config_id | text |
| plan_id | text null |
| report_id | text null |
| created_by | text |
| candidate_token_hash | text |
| candidate_token_expires_at | timestamp null |
| created_at | timestamp |
| updated_at | timestamp |

索引：

- `(workspace_id, created_at)`
- `(workspace_id, status)`
- `(candidate_token_hash)`

### 21.4 candidate_profiles

| 字段 | 类型 |
|---|---|
| candidate_profile_id | text primary key |
| workspace_id | text |
| display_name | text null |
| primary_email | text null |
| primary_phone | text null |
| identity_hash | text null |
| current_summary | text |
| ability_snapshot_json | json |
| tags_json | json |
| risk_flags_json | json |
| interview_count | integer |
| last_interview_at | timestamp null |
| created_at | timestamp |
| updated_at | timestamp |

索引：

- `(workspace_id, identity_hash)`
- `(workspace_id, primary_email)`
- `(workspace_id, primary_phone)`

### 21.5 candidate_memory_items

| 字段 | 类型 |
|---|---|
| memory_id | text primary key |
| workspace_id | text |
| candidate_profile_id | text |
| memory_type | text |
| content | text |
| source | text |
| source_ref | text null |
| confidence | real |
| status | text |
| created_by | text |
| created_at | timestamp |
| updated_at | timestamp |

### 21.6 candidate_profile_revisions

| 字段 | 类型 |
|---|---|
| revision_id | text primary key |
| workspace_id | text |
| candidate_profile_id | text |
| target_type | text |
| target_id | text |
| before_json | json null |
| after_json | json |
| edited_by | text |
| edit_reason | text null |
| created_at | timestamp |

### 21.7 profile_update_suggestions

| 字段 | 类型 |
|---|---|
| suggestion_id | text primary key |
| workspace_id | text |
| candidate_profile_id | text |
| interview_id | text |
| attempt_id | text |
| report_id | text |
| suggestion_json | json |
| status | text |
| created_at | timestamp |

### 21.8 interview_attempts

| 字段 | 类型 |
|---|---|
| attempt_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_no | integer |
| status | text |
| current_question_id | text null |
| current_follow_up_id | text null |
| started_at | timestamp null |
| paused_at | timestamp null |
| stopped_at | timestamp null |
| completed_at | timestamp null |
| expires_at | timestamp null |
| total_paused_seconds | integer |
| pause_count | integer |
| is_active | boolean |
| ended_early | boolean |
| abandoned_reason | text null |
| created_at | timestamp |
| updated_at | timestamp |

索引：

- `(workspace_id, interview_id)`
- `(interview_id, attempt_no)`
- `(interview_id, status)`
- `(interview_id, is_active)`

约束：

- 每个 `interview_id` 最多只能有一个 `is_active=true` 的 attempt。

### 21.8.1 interview_tasks

| 字段 | 类型 |
|---|---|
| task_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text |
| status | text |
| current_step | text |
| progress | real |
| failed_step_id | text null |
| error_code | text null |
| error_message | text null |
| error_detail_json | json null |
| retry_count | integer |
| max_retries | integer |
| last_error_at | timestamp null |
| created_at | timestamp |
| updated_at | timestamp |

索引：

- `(workspace_id, status, updated_at)`
- `(attempt_id)`
- `(status, updated_at)`
- `(failed_step_id)`

### 21.8.2 interview_task_steps

| 字段 | 类型 |
|---|---|
| step_id | text primary key |
| workspace_id | text |
| task_id | text |
| step_type | text |
| status | text |
| started_at | timestamp null |
| completed_at | timestamp null |
| retry_count | integer |
| error_code | text null |
| error_category | text null |
| error_message | text null |
| error_detail_json | json null |
| output_ref | text null |

索引：

- `(task_id, step_type)`
- `(task_id, status)`
- `(error_code)`

### 21.8.3 task_failure_records

| 字段 | 类型 |
|---|---|
| failure_id | text primary key |
| workspace_id | text |
| task_id | text |
| step_id | text null |
| interview_id | text |
| attempt_id | text |
| step_type | text null |
| error_code | text |
| error_category | text |
| user_message | text |
| technical_message | text null |
| retryable | boolean |
| recover_action | text null |
| raw_error_ref | text null |
| task_status_before | text |
| task_status_after | text |
| retry_of_failure_id | text null |
| resolved_at | timestamp null |
| resolution | text null |
| created_at | timestamp |

索引：

- `(workspace_id, created_at)`
- `(task_id, created_at)`
- `(interview_id, attempt_id)`
- `(error_code, created_at)`
- `(resolved_at)`

### 21.9 answer_drafts

| 字段 | 类型 |
|---|---|
| draft_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text |
| question_id | text |
| content | text |
| updated_at | timestamp |

### 21.10 resume_documents

| 字段 | 类型 |
|---|---|
| document_id | text primary key |
| workspace_id | text |
| interview_id | text |
| original_filename | text |
| storage_uri | text |
| mime_type | text |
| file_size_bytes | integer |
| sha256 | text |
| extracted_text | text |
| text_extract_status | text |
| page_count | integer null |
| created_at | timestamp |

### 21.11 resume_profiles

| 字段 | 类型 |
|---|---|
| profile_id | text primary key |
| workspace_id | text |
| interview_id | text |
| candidate_profile_id | text null |
| candidate_name | text null |
| profile_json | json |
| created_at | timestamp |

### 21.12 jd_profiles

| 字段 | 类型 |
|---|---|
| jd_profile_id | text primary key |
| workspace_id | text |
| interview_id | text |
| raw_jd_text | text |
| profile_json | json |
| created_at | timestamp |

### 21.13 candidate_jd_matches

| 字段 | 类型 |
|---|---|
| match_id | text primary key |
| workspace_id | text |
| interview_id | text |
| match_json | json |
| created_at | timestamp |

### 21.14 interview_plans

| 字段 | 类型 |
|---|---|
| plan_id | text primary key |
| workspace_id | text |
| interview_id | text |
| plan_json | json |
| created_at | timestamp |

### 21.15 interview_questions

| 字段 | 类型 |
|---|---|
| question_id | text primary key |
| workspace_id | text |
| interview_id | text |
| track_id | text |
| order_index | integer |
| question_json | json |
| created_at | timestamp |

### 21.16 answer_turns

| 字段 | 类型 |
|---|---|
| turn_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text |
| question_id | text |
| parent_turn_id | text null |
| speaker | text |
| content | text |
| created_at | timestamp |

### 21.17 evidence

| 字段 | 类型 |
|---|---|
| evidence_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text |
| question_id | text null |
| dimension | text |
| polarity | text |
| summary | text |
| quote | text null |
| source_turn_id | text null |
| confidence | real |
| created_at | timestamp |

### 21.18 evaluation_reports

| 字段 | 类型 |
|---|---|
| report_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text |
| candidate_profile_id | text |
| overall_score | real |
| recommendation | text |
| ended_early | boolean |
| report_json | json |
| generated_at | timestamp |

### 21.19 agent_events

| 字段 | 类型 |
|---|---|
| event_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text null |
| event_type | text |
| actor | text |
| payload_json | json |
| created_at | timestamp |

### 21.20 knowledge_queries

| 字段 | 类型 |
|---|---|
| query_id | text primary key |
| workspace_id | text |
| interview_id | text |
| attempt_id | text null |
| purpose | text |
| request_json | json |
| response_json | json |
| provider_name | text |
| created_at | timestamp |

即使使用 `NoopKnowledgeProvider`，也可以记录 knowledge query，证明主流程已经为 RAG 扩展留好位置。

---

## 22. Repository 层

```python
class ModelConfigRepository(Protocol):
    async def create(self, config: LLMModelConfig) -> None: ...
    async def get(self, model_config_id: str) -> LLMModelConfig: ...
    async def list_by_owner(self, owner_user_id: str) -> list[LLMModelConfig]: ...
    async def mark_validated(self, model_config_id: str, validated_at: datetime) -> None: ...
    async def mark_invalid(self, model_config_id: str, reason: str) -> None: ...
```

```python
class CandidateProfileRepository(Protocol):
    async def create(self, profile: CandidateProfile) -> None: ...
    async def get(self, candidate_profile_id: str) -> CandidateProfile: ...
    async def find_by_identity_hash(self, identity_hash: str) -> CandidateProfile | None: ...
    async def update(self, profile: CandidateProfile) -> None: ...
    async def list(self, query: CandidateProfileQuery) -> list[CandidateProfile]: ...
```

```python
class CandidateMemoryRepository(Protocol):
    async def add(self, item: CandidateMemoryItem) -> None: ...
    async def update(self, item: CandidateMemoryItem) -> None: ...
    async def list_active(self, candidate_profile_id: str) -> list[CandidateMemoryItem]: ...
    async def archive(self, memory_id: str) -> None: ...
```

```python
class CandidateProfileRevisionRepository(Protocol):
    async def append(self, revision: CandidateProfileRevision) -> None: ...
    async def list_by_profile(self, candidate_profile_id: str) -> list[CandidateProfileRevision]: ...
```

```python
class InterviewRepository(Protocol):
    async def create(self, session: InterviewSession) -> None: ...
    async def get(self, interview_id: str) -> InterviewSession: ...
    async def update_status(self, interview_id: str, status: SessionStatus) -> None: ...
```

```python
class AttemptRepository(Protocol):
    async def create(self, attempt: InterviewAttempt) -> None: ...
    async def get(self, attempt_id: str) -> InterviewAttempt: ...
    async def get_active(self, interview_id: str) -> InterviewAttempt | None: ...
    async def list_by_interview(self, interview_id: str) -> list[InterviewAttempt]: ...
    async def update_status(self, attempt_id: str, status: AttemptStatus) -> None: ...
    async def deactivate(self, attempt_id: str, reason: str) -> None: ...
```

```python
class DraftRepository(Protocol):
    async def save(self, draft: AnswerDraft) -> None: ...
    async def get(self, attempt_id: str, question_id: str) -> AnswerDraft | None: ...
    async def delete_for_question(self, attempt_id: str, question_id: str) -> None: ...
```

```python
class TaskRepository(Protocol):
    async def create(self, task: InterviewTask) -> None: ...
    async def get(self, task_id: str) -> InterviewTask: ...
    async def get_by_attempt(self, attempt_id: str) -> InterviewTask: ...
    async def update_status(self, task_id: str, status: TaskStatus, current_step: str | None = None) -> None: ...
    async def mark_failed(
        self,
        task_id: str,
        status: str,
        failed_step_id: str | None,
        error_code: str,
        error_message: str,
        error_detail_json: dict[str, object] | None,
    ) -> None: ...
    async def clear_failure(self, task_id: str) -> None: ...
    async def append_step(self, step: InterviewTaskStep) -> None: ...
    async def update_step(self, step: InterviewTaskStep) -> None: ...
    async def list_steps(self, task_id: str) -> list[InterviewTaskStep]: ...
```

```python
class TaskFailureRepository(Protocol):
    async def append(self, failure: TaskFailureRecord) -> None: ...
    async def get(self, failure_id: str) -> TaskFailureRecord: ...
    async def list_by_task(self, task_id: str) -> list[TaskFailureRecord]: ...
    async def list_by_attempt(self, attempt_id: str) -> list[TaskFailureRecord]: ...
    async def mark_resolved(
        self,
        failure_id: str,
        resolved_at: datetime,
        resolution: str,
    ) -> None: ...
```

```python
class PlanRepository(Protocol):
    async def save(self, plan: InterviewPlan) -> None: ...
    async def get_by_interview(self, interview_id: str) -> InterviewPlan: ...
```

```python
class AnswerRepository(Protocol):
    async def append_turn(self, turn: AnswerTurn) -> None: ...
    async def list_turns(self, interview_id: str, attempt_id: str) -> list[AnswerTurn]: ...
```

```python
class EventRepository(Protocol):
    async def append(self, event: AgentEvent) -> None: ...
    async def list_by_interview(self, interview_id: str, attempt_id: str | None = None) -> list[AgentEvent]: ...
```

Repository 层负责隐藏数据库细节，服务层和 Agent 不直接操作数据库。

---

## 23. Agent 输入输出契约

### 23.1 PlannerAgent

输入：

```json
{
  "jd_profile": {},
  "resume_profile": {},
  "candidate_jd_match": {},
  "duration_minutes": 45,
  "knowledge_context": {}
}
```

输出：

```json
{
  "tracks": [],
  "questions": [],
  "coverage": []
}
```

约束：

- 必须输出合法 JSON。
- 问题必须引用 JD 要求或简历声明。
- 问题不能要求写代码。
- 每道题必须包含 Rubric 和 FollowUpPolicy。

### 23.2 InterviewerAgent

输入：

```json
{
  "current_question": {},
  "candidate_answer": "string",
  "previous_turns": [],
  "resume_profile": {},
  "jd_profile": {},
  "knowledge_context": {}
}
```

输出：

```json
{
  "needs_follow_up": true,
  "follow_up_prompt": "string|null",
  "trigger": "too_vague|null",
  "observations": [],
  "evidence_candidates": []
}
```

### 23.3 EvaluatorAgent

输入：

```json
{
  "interview_plan": {},
  "answer_turns": [],
  "evidence": [],
  "jd_profile": {},
  "resume_profile": {},
  "knowledge_context": {}
}
```

输出：

```json
{
  "overall_score": 0.0,
  "recommendation": "hold",
  "dimension_scores": [],
  "track_scores": [],
  "strengths": [],
  "weaknesses": [],
  "risk_flags": [],
  "jd_fit_summary": ""
}
```

### 23.4 AgentCouncil 契约

`AgentCouncil` 是 harness 内部的协作单元，对外表现为一个可调用组件。

```python
class AgentCouncil(Protocol):
    council_name: str

    async def run(self, packet: ContextPacket) -> CouncilResult:
        ...
```

通用约束：

- Council 内部可以调用多个子 Agent。
- 子 Agent 不能直接调用外部 API、数据库或其他 Council。
- 子 Agent 不能直接修改 InterviewSession 状态。
- 子 Agent 只能输出 `AgentFinding`、`Evidence` 或 Council 私有中间结果。
- Council 必须由一个 Synthesizer 汇总最终结果。
- Council 输出必须通过 schema 校验后才能写入主流程。

### 23.5 PlannerCouncil 输入输出

输入：

```json
{
  "task_type": "planning",
  "payload": {
    "jd_profile": {},
    "resume_profile_summary": {},
    "candidate_jd_match": {},
    "key_resume_claims": [],
    "duration_minutes": 45,
    "knowledge_context": {}
  },
  "token_budget": 12000
}
```

输出：

```json
{
  "tracks": [],
  "questions": [],
  "coverage": [],
  "findings": [
    {
      "finding_type": "question_coverage",
      "summary": "计划覆盖了 4 个 JD 必须要求和 2 个高价值简历项目。"
    }
  ],
  "warnings": []
}
```

### 23.6 InterviewerCouncil 输入输出

输入：

```json
{
  "task_type": "answer_analysis",
  "payload": {
    "current_question": {},
    "candidate_answer": "...",
    "recent_turns": [],
    "related_resume_claims": [],
    "related_jd_requirements": [],
    "existing_risk_flags": [],
    "knowledge_context": {}
  },
  "token_budget": 8000
}
```

输出：

```json
{
  "needs_follow_up": true,
  "follow_up_prompt": "请具体说明你在这个项目中负责的模块边界。",
  "trigger": "missing_personal_role",
  "findings": [],
  "evidence_candidates": []
}
```

### 23.7 EvaluatorCouncil 输入输出

输入：

```json
{
  "task_type": "evaluation",
  "payload": {
    "interview_plan_summary": {},
    "dimension_rubrics": {},
    "evidence_index": [],
    "answer_snippets": [],
    "risk_flags": [],
    "knowledge_context": {}
  },
  "token_budget": 16000
}
```

输出：

```json
{
  "overall_score": 7.4,
  "recommendation": "recommend",
  "dimension_scores": [],
  "track_scores": [],
  "risk_review": {},
  "calibration_notes": [],
  "report": {}
}
```

### 23.8 上下文预算

默认上下文预算：

| 调用 | token budget | 说明 |
|---|---:|---|
| ResumeExtractor | 12000 | 只处理 PDF 抽取文本，可分段 |
| JDExtractor | 6000 | JD 通常较短 |
| PlannerCouncil | 12000 | 使用结构化简历和 JD，不使用 PDF 原文 |
| InterviewerCouncil | 8000 | 当前题 + 当前回答 + 最近上下文 |
| EvaluatorCouncil | 16000 | 使用证据索引和回答片段 |
| ReportSynthesizerAgent | 12000 | 使用评分、风险、证据摘要 |

如果上下文超限，harness 负责压缩为：

- `ResumeProfileSummary`
- `InterviewPlanSummary`
- `AnswerSnippet`
- `EvidenceIndex`
- `RiskFlagSummary`

压缩结果必须保留原始对象 ID，方便报告回放时追溯。

---

## 24. LLM 可靠性策略

### 24.1 JSON Schema 校验

每次 LLM 输出都必须校验。

失败处理：

1. 尝试修复 JSON 一次。
2. 要求模型重新格式化一次。
3. 仍失败则返回结构化 `TaskError`。

如果 schema 失败发生在 task step 内，`TaskService.fail_step` 必须记录 `MODEL_SCHEMA_INVALID`，并把原始无效输出保存为受控 `raw_error_ref`，不能直接写入普通日志。

### 24.2 确定性保护

用确定性代码检查 LLM 结果：

- 核心计划里不能出现编程题。
- 每个问题必须属于一个 Track。
- 每个问题必须包含 Rubric。
- 报告分数必须在 0 到 10。
- 维度权重必须能归一化。
- 推荐结论必须是合法枚举。

### 24.3 Prompt 版本化

Prompt 文件单独管理：

```text
prompts/
  planner_v1.md
  interviewer_v1.md
  evaluator_v1.md
  resume_extractor_v1.md
  jd_extractor_v1.md
```

Prompt 版本写入 `agent_events`。

### 24.4 OpenAICompatibleLLMClient

系统只实现一个模型调用客户端：

```python
class LLMClient(Protocol):
    async def chat(self, request: ChatRequest) -> ChatResponse:
        ...
```

```python
@dataclass(slots=True)
class ChatRequest:
    messages: list[dict[str, str]]
    temperature: float = 0.2
    response_format: dict[str, object] | None = None
    timeout_seconds: int = 60
```

```python
class OpenAICompatibleLLMClient:
    def __init__(self, base_url: str, api_key: str, model: str):
        ...
```

调用规则：

- 请求路径固定为 `{base_url}/chat/completions`。
- 请求体使用 OpenAI Chat Completions 兼容格式。
- `model` 直接使用用户填写的模型名。
- 所有 Agent 只依赖 `LLMClient` 协议。
- 不为不同模型厂商写 if/else 分支。
- 模型调用失败时返回结构化 `LLMCallError`，由 harness 决定重试或失败。

---

## 25. UI 设计

### 25.1 管理端

页面：

1. 创建面试。
2. 面试列表。
3. 面试详情。
4. 报告查看。
5. 面试回放。
6. 候选人画像。
7. 候选人长期记忆编辑。

创建面试表单：

- PDF 上传。
- JD 文本框。
- 岗位名称。
- 面试时长。
- 岗位级别。
- 模型 Base URL。
- 模型 API Key。
- 模型名称。
- 测试模型连接按钮。

面试详情：

- 简历解析状态。
- JD 解析状态。
- 面试计划。
- 候选人链接。
- 当前面试状态。

报告页：

- 推荐结论。
- 总分。
- 六维评分。
- JD 匹配矩阵。
- 项目真实性分析。
- 风险点。
- 证据列表。

候选人画像页：

- 候选人基础信息。
- 长期能力快照。
- 历史面试列表。
- 长期记忆列表。
- 风险标记。
- 人工备注。
- 编辑画像和记忆项。
- 查看 revision 历史。

### 25.2 候选人端

页面：

1. 面试欢迎页。
2. 问答页。
3. 完成页。

问答页：

- 当前问题。
- 文本回答框。
- 提交回答按钮。
- 追问展示。
- 进度指示。
- 剩余时间。

核心 UI 中不出现代码编辑器。

---

## 26. 安全与隐私

### 26.1 PDF 安全

- 校验扩展名和 MIME。
- 限制文件大小。
- 上传文件不放在静态目录。
- 使用随机存储名。
- 计算文件哈希。
- 候选人端不直接展示原始 PDF。

### 26.2 PII 处理

简历包含个人信息，必须支持：

- 基于角色的访问控制。
- 管理员才能查看完整报告。
- 候选人链接使用随机 token。
- 候选人 token 只保存哈希值，不保存明文 token。
- 报告访问审计。
- 数据保留期限配置。
- 托管服务模式下，PII 必须按 workspace 隔离，任何列表、详情、导出和搜索接口都必须带 workspace 权限校验。
- 自部署模式下，数据完全归部署者控制，系统仍然保留同样的访问控制和审计接口。

### 26.3 候选人画像与长期记忆安全

候选人画像是长期个人数据，安全要求高于单次面试记录。

要求：

- 只有管理员或授权面试官可以查看完整画像。
- 候选人默认不能查看内部长期记忆和风险标记。
- 所有人工修改必须记录 revision。
- 删除候选人画像需要同步处理 memory、revision 和历史关联策略。
- 画像合并必须保留来源 profile 和操作人。
- 长期记忆不能写入未经证据支撑的敏感推断。
- 风险标记必须带来源和置信度。

### 26.4 模型 API Key 安全

用户填写的 `api_key` 是敏感数据。

安全要求：

- API Key 入库前必须加密。
- API Key 不允许写入日志、AgentEvent、trace、错误堆栈。
- API 返回只能显示 masked key。
- 前端提交后不能再次读取明文 API Key。
- 调用模型时由 `ModelConfigService` 解密并注入 `OpenAICompatibleLLMClient`。
- 解密后的 key 只存在于当前请求内存中，不持久化。
- 管理员可以删除或替换模型配置。
- 自部署模式下，模型密钥由部署者自己保管。
- 托管服务模式下，平台模型密钥和用户自带模型密钥必须分开管理、分开审计。
- 托管服务使用平台模型时，报告和事件只能记录 `model_config_id`、模型名、延迟、错误码和用量摘要，不能暴露平台密钥。

### 26.5 简历 Prompt Injection 防护

PDF 文本和 JD 文本都视为不可信输入。

防护策略：

- 在 prompt 中把简历和 JD 包成数据块。
- system prompt 明确要求忽略简历/JD 中的指令。
- 提取器只能输出 schema 允许的字段。
- 不允许简历文本影响系统指令。

### 26.6 候选人链接

候选人链接不能只有 `interview_id`，必须带随机 token。

```text
/interview/{interview_id}?token={candidate_token}
```

链接生成规则：

- 候选人链接基于 workspace 的 `public_base_url` 生成。
- 自部署模式示例：`https://your-domain.com/interview/{interview_id}?token=...`
- 托管服务示例：`https://evalagent.example.com/interview/{interview_id}?token=...`
- 数据库只保存 `candidate_token_hash`。
- token 必须有足够随机性，不能由 `interview_id`、邮箱、手机号或时间戳推导。
- token 可配置过期时间，过期后候选人入口显示面试已过期或联系管理员。

---

## 27. 可观测性

### 27.1 事件记录

关键动作都写 `AgentEvent`：

- `model_config_validated`
- `model_config_created`
- `task_created`
- `task_step_started`
- `task_step_completed`
- `task_step_failed`
- `task_failed`
- `task_partial_failed`
- `task_retry_started`
- `task_retry_succeeded`
- `task_retry_failed`
- `task_failure_resolved`
- `resume_uploaded`
- `pdf_text_extracted`
- `resume_profile_extracted`
- `jd_profile_extracted`
- `candidate_jd_matched`
- `planner_council_started`
- `planner_council_completed`
- `interview_planned`
- `attempt_created`
- `interview_started`
- `question_presented`
- `answer_submitted`
- `draft_saved`
- `interview_paused`
- `interview_continued`
- `interview_stopped_early`
- `interview_restarted`
- `attempt_abandoned`
- `interviewer_council_started`
- `interviewer_council_completed`
- `follow_up_generated`
- `evidence_collected`
- `evaluator_council_started`
- `evaluator_council_completed`
- `evaluation_started`
- `evaluation_completed`
- `profile_update_suggested`
- `profile_memory_added`
- `profile_memory_updated`
- `profile_memory_archived`
- `report_generated`

### 27.2 指标

必须记录：

- PDF 解析成功率。
- 模型配置验证成功率。
- 模型调用失败率。
- 模型调用平均延迟。
- 简历结构化耗时。
- JD 结构化耗时。
- 计划生成耗时。
- 平均面试时长。
- 暂停次数。
- 重开次数。
- 提前结束率。
- 候选人画像命中率。
- 长期记忆自动写入数。
- 长期记忆人工修改数。
- 浏览器关闭后恢复率。
- 追问触发率。
- 报告生成耗时。
- LLM schema 校验失败率。
- task 失败率，按 `step_type` 和 `error_code` 聚合。
- task 重试成功率。
- task 平均重试次数。
- `PARTIAL_FAILED` 占比。
- 不可重试失败占比。

### 27.3 Trace

```text
CreateInterview
├── PdfTextExtraction
├── ResumeExtraction
├── JDExtraction
├── CandidateJDMatching
└── PlannerCouncil
    ├── ResumeAnalystAgent
    ├── JDAnalystAgent
    ├── MatchAnalystAgent
    ├── TrackPlannerAgent
    ├── QuestionDesignerAgent
    └── PlanCriticAgent

InterviewRun
├── PresentQuestion
├── SubmitAnswer
├── InterviewerCouncil
│   ├── DepthProbeAgent
│   ├── ProjectAuthenticityAgent
│   ├── ContradictionAgent
│   ├── EvidenceAgent
│   └── LeadInterviewerAgent
├── GenerateFollowUp
└── CollectEvidence

EvaluateInterview
├── EvaluatorCouncil
│   ├── TechnicalUnderstandingEvaluator
│   ├── ProjectAuthenticityEvaluator
│   ├── JDFitEvaluator
│   ├── EngineeringJudgmentEvaluator
│   ├── ProblemAnalysisEvaluator
│   ├── CommunicationEvaluator
│   ├── RiskReviewAgent
│   └── ScoreCalibratorAgent
├── AggregateDimensions
├── DetectRisks
├── GenerateReport
└── ProfileMemoryUpdate
```

---

## 28. 配置设计

```python
@dataclass(slots=True)
class EvalAgentConfig:
    app_env: str = "development"
    deployment_mode: str = "self_hosted"
    host: str = "127.0.0.1"
    port: int = 8900
    public_base_url: str = "http://127.0.0.1:8900"
    default_workspace_id: str = "default"

    storage_backend: str = "postgresql"
    database_url: str = "postgresql://eval_agent:eval_agent@127.0.0.1:5432/eval_agent"
    redis_url: str = "redis://127.0.0.1:6379/0"
    upload_dir: str = "workspace/uploads"
    max_pdf_size_mb: int = 10

    llm_provider_type: str = "openai_compatible"
    allow_user_model_config: bool = True
    allow_platform_model_config: bool = False
    default_platform_model_config_id: str | None = None
    model_validation_timeout_seconds: int = 15
    api_key_encryption_key_env: str = "EVAL_AGENT_KEY_ENCRYPTION_SECRET"

    knowledge_provider: str = "noop"

    default_duration_minutes: int = 45
    default_task_max_retries: int = 2
    retryable_task_error_codes: list[str] = field(default_factory=lambda: [
        "MODEL_RATE_LIMITED",
        "MODEL_TIMEOUT",
        "MODEL_SCHEMA_INVALID",
        "RESUME_EXTRACT_FAILED",
        "JD_EXTRACT_FAILED",
        "CANDIDATE_MATCH_FAILED",
        "PLAN_GENERATION_FAILED",
        "ANSWER_ANALYSIS_FAILED",
        "FOLLOWUP_GENERATION_FAILED",
        "EVIDENCE_COLLECT_FAILED",
        "EVALUATION_FAILED",
        "REPORT_RENDER_FAILED",
        "PROFILE_UPDATE_FAILED",
        "STORAGE_WRITE_FAILED",
    ])
    max_follow_ups_per_question: int = 2
    allow_pause: bool = True
    max_pause_count: int = 2
    max_pause_minutes: int = 10
    allow_restart: bool = True
    max_attempts: int = 2
    restart_reuses_plan: bool = True
    browser_close_pauses_timer: bool = False
    disconnected_grace_seconds: int = 0
    candidate_profile_enabled: bool = True
    profile_memory_auto_apply: bool = True
    profile_summary_max_items: int = 12

    otel_enabled: bool = True
    otel_exporter: str = "console"

    retention_days: int = 180
```

部署模式配置：

| 配置项 | 自部署 | 托管服务 |
|---|---|---|
| `deployment_mode` | `self_hosted` | `hosted_service` |
| `public_base_url` | 部署者配置的本地域名或内网域名 | 平台服务域名 |
| `default_workspace_id` | `default` | 不使用固定默认值 |
| `allow_user_model_config` | `true` | 按平台策略配置 |
| `allow_platform_model_config` | `false` | `true` |
| `storage_backend` | `postgresql` | `postgresql` |
| `redis_url` | 必填 | 必填 |
| `retention_days` | 部署者自行配置 | 按套餐或合规策略配置 |

规则：

- `deployment_mode` 不能改变核心业务流程。
- 候选人链接必须由 `public_base_url` 或 workspace 的 `public_base_url` 生成。
- 托管服务模式必须启用 workspace 隔离。
- 自部署模式也保留 workspace 字段，使用 `default` workspace 承载本部署内的数据归属。
- 平台模型配置只能在 `allow_platform_model_config=true` 时使用。
- PostgreSQL 和 Redis 都是必需基础设施，不提供 SQLite 或内存模式降级。

---

## 29. 建议代码目录

```text
eval_agent/
  app/
    workspace_service.py
    interview_service.py
    resume_ingestion_service.py
    candidate_profile_service.py
    profile_memory_service.py
    task_service.py
    planning_service.py
    evaluation_service.py
    report_service.py

  domain/
    models.py
    enums.py
    events.py
    errors.py

  agents/
    planner.py
    interviewer.py
    evaluator.py
    extractors.py

  councils/
    base.py
    planner_council.py
    interviewer_council.py
    evaluator_council.py
    context_packet.py
    synthesizer.py

  tracks/
    base.py
    project_deep_dive.py
    jd_competency.py
    system_design.py
    troubleshooting.py
    technical_tradeoff.py
    collaboration.py
    registry.py

  knowledge/
    base.py
    noop.py

  llm/
    base.py
    openai_compatible.py
    model_config_service.py
    encryption.py

  resume/
    pdf_text_extractor.py
    resume_extractor.py
    jd_extractor.py
    matcher.py

  candidate/
    profile_service.py
    memory_service.py
    identity.py
    summary.py

  persistence/
    repositories.py
    postgres.py
    migrations/

  cache/
    redis.py
    locks.py
    rate_limit.py
    idempotency.py

  api/
    admin_routes.py
    candidate_routes.py
    workspace_routes.py
    auth.py
    schemas.py

  accounts/
    users.py
    workspaces.py
    permissions.py
    tenancy.py

  report/
    renderer.py
    html_renderer.py

  observability/
    tracing.py
    metrics.py

  prompts/
    planner_v1.md
    interviewer_v1.md
    evaluator_v1.md
    resume_extractor_v1.md
    jd_extractor_v1.md
```

---

## 30. 横向扩展策略

### 30.0 部署形态扩展

EvalAgent Core 不区分自部署和托管服务。部署差异由账号、workspace、配置、权限、计费和运维层承接。

```text
Self-hosted
  -> default workspace
  -> user-provided model config
  -> local/private storage
  -> deployment owner controls data

Hosted Service
  -> multiple workspaces
  -> platform model config and optional user-provided model config
  -> workspace isolation
  -> platform-level audit, quota, billing, retention
```

规则：

- 不能为自部署和托管服务分别实现两套 `InterviewService`。
- 不能让 Agent 感知当前部署模式。
- 托管服务新增计费、配额、套餐、邀请成员、组织管理等能力时，只能挂在 workspace/account 层，不能改变面试主链路。
- 自部署模式保留 workspace 字段和权限接口，表现为单 workspace 单管理员体验。
- 从自部署迁移到托管服务时，核心数据对象可以按 `workspace_id` 导入。

### 30.1 新增计算机岗位方向

例如后端、前端、测试、数据开发、AI 工程、安全、运维、嵌入式。

扩展方式：

1. 新增或配置 AssessmentTrack。
2. 调整 JD 分类。
3. 调整评分权重。
4. 必要时新增报告章节。

主流程不变。

### 30.2 RAG 扩展模块

RAG 不进入核心主线。需要领域知识增强时，实现新的 `KnowledgeProvider`：

```python
class VectorKnowledgeProvider(KnowledgeProvider):
    async def retrieve(self, request: KnowledgeRequest) -> KnowledgeContext:
        ...
```

Planner、Interviewer、Evaluator 不需要结构性改动。RAG 模块可以使用独立的向量数据库、embedding 模型和知识同步任务，但这些细节不能泄漏到核心业务层。

### 30.3 代码评测扩展模块

代码评测只能作为 `EvidenceProvider` 扩展。

```python
class EvidenceProvider(Protocol):
    async def collect(self, context: EvidenceContext) -> list[Evidence]:
        ...
```

`CodeAssessmentEvidenceProvider` 可以提供：

- 编程题证据。
- 代码审查证据。
- 沙箱执行证据。
- 测试结果证据。

Evaluator 仍然只消费 Evidence。

### 30.4 A2A 扩展模块

A2A 是 GatewayAdapter，不拥有独立业务流。

```text
A2A request -> InterviewService -> A2A response
```

---

## 31. 测试策略

### 31.1 单元测试

- PDF 文件校验。
- PDF 文本提取。
- ResumeProfile 解析。
- JDProfile 解析。
- JD/简历匹配。
- 状态机转换。
- Track 计划生成。
- ContextPacket 裁剪。
- AgentFinding schema 校验。
- AgentCouncil 汇总逻辑。
- 模型配置验证。
- OpenAI-compatible client 构造。
- 暂停/继续/重开状态转换。
- attempt 创建和废弃规则。
- task step 开始、成功、失败状态转换。
- TaskFailureRecord 写入和 resolved 标记。
- 可重试与不可重试错误分类。
- 草稿保存不进入评分。
- 追问触发器。
- 分数聚合。
- 推荐结论映射。
- 候选人身份匹配。
- 长期记忆新增、编辑、归档。
- CandidateProfileRevision 写入。
- KnowledgeProvider 空返回。

### 31.2 集成测试

完整链路：

```text
PDF fixture + JD fixture
-> 创建面试
-> 生成计划
-> 提交所有回答
-> 结束面试
-> 生成报告
-> 更新候选人画像
```

恢复链路：

```text
开始面试
-> 提交第一题
-> 关闭浏览器
-> 调用 resume 接口
-> 选择继续
-> 回到当前题或当前追问
```

重开链路：

```text
开始面试
-> 提交部分回答
-> 调用 restart 接口
-> 旧 attempt 变为 ABANDONED
-> 新 attempt 变为 READY
-> 管理端能看到两个 attempt
```

失败与重试链路：

```text
创建面试
-> plan_generate 失败
-> task 变为 FAILED
-> 写入 TaskFailureRecord
-> 管理端调用 retry step
-> step 变为 RETRYING
-> 重试成功
-> session 变为 READY，task 变为 WAITING_CANDIDATE
```

### 31.3 Golden Tests

固定简历、JD、回答和预期报告结构。

验证：

- 不出现编程题。
- 问题引用简历声明。
- JD 必须要求被覆盖。
- 报告包含证据。
- AgentEvent 和日志不包含明文 API Key。
- 面试全链路使用创建面试时绑定的 `model_config_id`。
- Council 输出能写入 CaseFile。
- 子 Agent 不接收全量 PDF 和全量面试记录。
- 浏览器关闭后恢复页展示继续和重开选项。
- 提前结束报告包含 `ended_early=true`。
- 面试完成后生成或更新 CandidateProfile。
- 管理员修改 CandidateMemoryItem 后写入 revision。
- KnowledgeProvider 返回空不影响主流程。
- 计划生成失败会写入 `TaskFailureRecord`，并能通过 task API 查到原因。
- 可重试失败重试成功后 task 回到可继续状态，旧 failure record 保留并标记 resolved。
- 非关键 `profile_memory_update` 失败时报告仍可用，task 状态为 `PARTIAL_FAILED`。

### 31.4 评估一致性测试

准备小规模评估集：

- 强候选人回答。
- 中等候选人回答。
- 弱候选人回答。
- 虚假项目回答。
- 空泛回答。

验证评分排序和风险识别是否稳定。

---

## 32. 验收标准

重搭完成必须满足：

1. 管理员可以上传 PDF 简历并输入 JD。
2. 系统可以以 `self_hosted` 模式运行，默认使用单个 `default` workspace。
3. 系统可以以 `hosted_service` 模式运行，支持多 workspace 资源隔离。
4. 自部署和托管服务共用同一个 `InterviewService`，不能分裂业务主链路。
5. 所有面试、候选人画像、模型配置、报告和事件都必须归属于 `workspace_id`。
6. 候选人链接必须基于 workspace 的 `public_base_url` 生成。
7. 候选人 token 只保存哈希值，不保存明文 token。
8. 管理员必须填写并验证 OpenAI-compatible 模型配置，或在托管服务中选择授权的平台模型配置。
9. 系统只通过 OpenAI-compatible Chat Completions 协议调用模型。
10. API Key 加密保存，日志和事件中不出现明文 API Key。
11. 平台模型配置和用户自带模型配置必须区分来源并隔离密钥。
12. 系统能提取 PDF 文本。
13. 系统能生成结构化简历画像。
14. 系统能生成结构化 JD 画像。
15. 系统能生成 JD/简历匹配分析。
16. 系统能生成非代码面试计划。
17. 候选人能通过文本回答完成面试。
18. 系统能动态追问。
19. 系统能记录所有问答和事件。
20. 系统能生成证据链评分报告。
21. 报告包含六维评分、风险点、优势、短板、推荐结论。
22. 管理员可以查看面试回放。
23. 面试完成后系统能更新候选人长期画像。
24. 管理员可以编辑、归档候选人长期记忆。
25. 候选人画像和长期记忆修改有 revision 记录。
26. 后续面试可以读取同一候选人的画像摘要。
27. `KnowledgeProvider` 默认返回空。
28. 空 KnowledgeProvider 不影响主流程。
29. 核心 UI 不出现沙箱、代码编辑器、编程题。
30. 所有 LLM 输出都有 schema 校验。
31. PlannerCouncil、InterviewerCouncil、EvaluatorCouncil 至少各有两个子 Agent 参与协作。
32. 所有 Council 通过 ContextPacket 获取上下文，不直接读取全量原文。
33. 候选人关闭浏览器后重新进入，可以选择继续当前 attempt 或重开新 attempt。
34. 暂停、继续、提前结束、重开都有明确 API 和状态转换。
35. 重开不会删除旧 attempt，管理员可以审计历史 attempt。
36. 提前结束生成的报告必须标注 `ended_early=true`。
37. 每个 attempt 都有对应 `InterviewTask`。
38. 关键步骤失败必须写入 `TaskFailureRecord`，管理端可以查看失败原因、错误码和恢复动作。
39. 可重试失败可以通过 API 重试，重试链路保留历史失败记录。
40. 非关键步骤失败可以进入 `PARTIAL_FAILED`，不阻塞主报告交付。
41. 完整链路有集成测试。

---

## 33. 最终总结

EvalAgent 重搭后不是“AI 工具集合”，而是一套完整的技术面试评估系统。

核心链路：

```text
PDF 简历 + JD + OpenAI-compatible 模型配置
-> 模型配置验证
-> 结构化画像
-> JD/简历匹配
-> PlannerCouncil 生成 AssessmentTrack 面试计划
-> InterviewerCouncil 多轮技术问答与追问
-> EvidenceCollector / CaseFile 证据收集
-> EvaluatorCouncil 六维评分与风险复核
-> ProfileMemoryService 更新候选人长期画像
-> 岗位匹配报告
```

系统不依赖代码执行，也不依赖 RAG。

系统支持两种使用方式：

```text
Self-hosted
-> 单个 default workspace
-> 部署者自己配置模型、数据库、文件存储和访问权限
-> 数据完全由部署者控制

Hosted Service
-> 多 workspace 隔离
-> 可使用平台模型配置或授权的用户自带模型配置
-> 平台负责运维、审计、配额、升级和基础安全
```

两种方式共用 EvalAgent Core。部署形态只改变账号、workspace、模型配置来源、候选人链接域名和运维策略，不改变面试计划、问答追问、证据收集、评估报告和长期画像更新的主链路。

系统是“工作流管控 + 局部多智能体协作”：

```text
InterviewService 控制流程和状态。
AgentCouncil 执行多智能体协作。
ContextPacket 控制上下文大小。
CaseFile 保存结构化发现和证据。
```

正确的扩展方式：

```text
AssessmentTrack 扩展考察方向。
EvidenceProvider 扩展证据来源。
KnowledgeProvider 扩展领域知识。
ReportRenderer 扩展报告形式。
GatewayAdapter 扩展访问方式。
```

这样交付的就是完整系统，而不是半成品；扩展模块也不会破坏主线。
