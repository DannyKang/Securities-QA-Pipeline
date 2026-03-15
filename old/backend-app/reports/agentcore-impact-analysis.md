# AWS Bedrock AgentCore 도입 임팩트 분석 리포트

## Securities Multi-Agent Ontology GraphRAG EBA MVP

**작성일**: 2026-03-01
**버전**: 1.0
**범위**: 현행 커스텀 Agent Core vs AWS Bedrock AgentCore(Managed) 전환 분석

---

## 목차

1. [Executive Summary](#1-executive-summary)
2. [현행 아키텍처 개요](#2-현행-아키텍처-개요)
3. [AWS Bedrock AgentCore 개요](#3-aws-bedrock-agentcore-개요)
4. [컴포넌트별 임팩트 분석](#4-컴포넌트별-임팩트-분석)
5. [유닛별 변경 영향도 평가](#5-유닛별-변경-영향도-평가)
6. [인프라 변경 사항 (CDK)](#6-인프라-변경-사항-cdk)
7. [기술 스택 비교](#7-기술-스택-비교)
8. [비용 분석](#8-비용-분석)
9. [리스크 평가](#9-리스크-평가)
10. [마이그레이션 전략](#10-마이그레이션-전략)
11. [권고사항](#11-권고사항)

---

## 1. Executive Summary

### 1.1 분석 목적

현행 시스템의 **커스텀 AWS Multi-Agent Orchestrator 라이브러리 기반 아키텍처**를 **AWS Bedrock AgentCore(Managed Service)**로 전환할 경우의 영향 범위, 변경 사항, 비용, 리스크를 종합적으로 분석합니다.

### 1.2 핵심 결론

| 항목 | 현행 (Custom) | AgentCore (Managed) | 변화도 |
|------|--------------|---------------------|--------|
| **에이전트 프레임워크** | AWS Multi-Agent Orchestrator (Python lib) | Strands Agents SDK + AgentCore Runtime | **HIGH** |
| **에이전트 배포** | EKS Pod (FastAPI 내부) | AgentCore Runtime (Serverless) | **HIGH** |
| **도구 관리** | 직접 코딩 (Python 함수) | AgentCore Gateway (MCP 서버) | **MEDIUM** |
| **메모리 관리** | 없음 (Stateless) | AgentCore Memory (STM+LTM) | **LOW** (신규 기능) |
| **보안 정책** | Custom SecurityFilter | AgentCore Policy (Cedar) + Custom | **MEDIUM** |
| **옵저버빌리티** | Python logging + CloudWatch | AgentCore Observability (OTEL) | **LOW** |
| **검색 엔진** | OpenSearch AOSS (직접 통합) | 변경 없음 (Custom Tool로 노출) | **LOW** |
| **그래프 DB** | Neptune (직접 통합) | 변경 없음 (Custom Tool로 노출) | **LOW** |
| **프론트엔드** | Next.js 15 (변경 최소) | SSE 스트리밍 방식 변경 가능 | **LOW** |

### 1.3 영향 범위 요약

- **직접 영향**: Unit 3 (Multi-Agent Orchestration), Unit 6 (Security Gateway)
- **간접 영향**: Unit 4 (Text-to-Query), Unit 5 (Self-Healing), Unit 7 (Frontend)
- **영향 없음**: Unit 0 (Infrastructure - 부분), Unit 1 (Data Pipeline), Unit 2 (Hybrid Search)

---

## 2. 현행 아키텍처 개요

### 2.1 Agent Core 위임 구조 (As-Is)

```
User Query
  │
  ╔══════════════════════════════════════╗
  ║  PHASE 1: 사전 처리 (Orchestrator)   ║
  ║  S0: SecurityFilter                  ║
  ║  S1: GlossaryExpander                ║
  ║  S2: EmbeddingClient                 ║
  ║  S3: IntentClassifier (20 intents)   ║
  ║  S4: HybridSearcher (3-Branch RRF)   ║
  ║  S4.5: EntryResolver                 ║
  ╚══════════════╦═══════════════════════╝
                 ║
  ╔══════════════╩═══════════════════════╗
  ║  PHASE 2: Agent 위임                 ║
  ║  FundAgent / CorpAgent / MacroAgent  ║
  ║  (각 Agent 내부: Self-Healing Loop)  ║
  ║   Template → Query → SchemaValidate  ║
  ║   → Neptune Execute → Result         ║
  ╚══════════════╦═══════════════════════╝
                 ║
  ╔══════════════╩═══════════════════════╗
  ║  PHASE 3: 사후 처리                  ║
  ║  S7: SubgraphPruner                  ║
  ║  S8: AnswerGenerator (Streaming)     ║
  ║  S9: HallucinationValidator (3-Layer)║
  ╚══════════════════════════════════════╝
```

### 2.2 현행 기술 스택

| 계층 | 기술 |
|------|------|
| 에이전트 프레임워크 | `aws-multi-agent-orchestrator` Python 라이브러리 |
| 런타임 | FastAPI + Uvicorn on EKS Pod |
| LLM 호출 | Bedrock (Opus 4.6 / Sonnet 4.6 / Haiku 4.5) |
| 그래프 DB | Amazon Neptune (Gremlin HTTP) |
| 벡터/텍스트 검색 | Amazon OpenSearch Serverless (AOSS, Nori + k-NN) |
| 임베딩 | Amazon Titan Embed V2 (1024D) |
| 컨테이너 | Amazon EKS (기존 클러스터, `securities-graphrag` NS) |
| CDK | 3-Stack (VPC, Data, EKS) |

### 2.3 백엔드 컴포넌트 (11개)

| ID | 컴포넌트 | 역할 | 위치 |
|----|---------|------|------|
| C1 | Orchestrator | Agent Core Router (3-Phase) | `core/orchestrator.py` |
| C2 | Security Filter | Injection 탐지/차단 | `core/security_filter.py` |
| C3 | Intent Classifier | 3-Tier, 20 intents | `core/intent_classifier.py` |
| C4 | Hybrid Searcher | 3-Branch BM25+k-NN+RRF | `core/hybrid_searcher.py` |
| C5 | Domain Agents | BaseAgent + Fund/Corp/Macro | `agents/*.py` |
| C6 | Schema Validator | T-Box v2 Pre-execution 검증 | `core/schema_validator.py` |
| C7 | Template Router | 25종 Gremlin 템플릿 | `core/template_router.py` |
| C8 | Query Generator | LLM 동적 Gremlin 생성 | `core/query_generator.py` |
| C9 | Hallucination Validator | 3-Layer 환각 검증 | `core/hallucination_validator.py` |
| C10 | Document Pipeline | PDF→Neptune/OS 적재 | `pipeline/*.py` |
| C11 | Answer Generator | Claude Streaming + 출처 태깅 | `core/answer_generator.py` |

---

## 3. AWS Bedrock AgentCore 개요

### 3.1 AgentCore 서비스 구성

AgentCore는 9개 모듈형 서비스로 구성된 완전 관리형 에이전트 플랫폼입니다.

```
┌─────────────────────────────────────────────────────────┐
│                  Amazon Bedrock AgentCore                │
├────────────┬──────────────┬─────────────────────────────┤
│  Runtime   │   Gateway    │         Memory              │
│  (서버리스  │  (MCP 도구   │  (단기/장기                 │
│   컴퓨팅)   │   레지스트리) │   메모리)                   │
├────────────┼──────────────┼─────────────────────────────┤
│  Identity  │   Policy     │      Observability          │
│  (IAM/     │  (Cedar      │  (CloudWatch +              │
│   OAuth)   │   정책)       │   OpenTelemetry)            │
├────────────┼──────────────┼─────────────────────────────┤
│  Browser   │   Code       │      Evaluations            │
│  (웹 자동화)│  Interpreter │  (품질 평가)                │
│            │  (코드 실행)  │                             │
└────────────┴──────────────┴─────────────────────────────┘
```

### 3.2 Strands Agents SDK

AgentCore의 권장 에이전트 프레임워크입니다.

| 항목 | 상세 |
|------|------|
| **버전** | v1.28.0 (2026-02-25 릴리즈) |
| **라이선스** | Apache 2.0 |
| **Python** | >= 3.10 |
| **설치** | `pip install strands-agents strands-agents-tools` |
| **핵심 기능** | Model-driven 에이전트 루프, `@tool` 데코레이터, MCP 지원 |

### 3.3 멀티 에이전트 패턴 (5종)

| 패턴 | 설명 | 증권 시스템 적용성 |
|------|------|------------------|
| **Agents-as-Tools** | 전문 에이전트를 도구로 등록하여 오케스트레이터가 호출 | **최적** — Orchestrator가 Fund/Corp/Macro Agent를 도구로 호출 |
| **Agent-to-Agent (A2A)** | 크로스 플랫폼 에이전트 통신 프로토콜 | 적용 가능 — 크로스 도메인 컨텍스트 릴레이에 활용 |
| **Swarm** | 자율적 핸드오프 기반 협업 | 부적합 — 결정적 라우팅 필요 |
| **Graph** | 결정적 방향 그래프 오케스트레이션 | **적합** — Pre/Agent/Post 3-Phase 파이프라인에 매핑 가능 |
| **Workflow** | DAG 기반 순차/병렬 태스크 | 적용 가능 — 파이프라인 단계 관리 |

### 3.4 AgentCore 주요 서비스 상세

#### Runtime
- **서버리스 컴퓨팅**: 인프라 관리 불필요, 자동 스케일링
- **세션 격리**: 전용 컴퓨팅 환경, 교차 세션 데이터 누출 방지
- **최대 실행 시간**: 8시간 (비동기 워크로드)
- **배포 방식**: 코드 직접 업로드 또는 컨테이너(ECR)
- **프레임워크 무관**: Strands, LangGraph, CrewAI 등 모두 지원
- **스트리밍**: SSE(Server-Sent Events) + WebSocket 양방향

#### Gateway
- **MCP 도구 레지스트리**: Lambda, OpenAPI, Smithy → MCP 도구 자동 변환
- **시맨틱 검색**: 벡터 임베딩 기반 도구 검색 (3x 레이턴시 개선)
- **인증**: Inbound (OAuth/IAM), Outbound (API Key/OAuth/IAM)
- **대규모 도구**: 수천 개 도구 등록 가능

#### Memory
- **단기 메모리 (STM)**: 세션 스코프, 즉시 접근, 자동 TTL
- **장기 메모리 (LTM)**: 4가지 전략
  - `summaryMemoryStrategy`: 대화 요약
  - `userPreferenceMemoryStrategy`: 사용자 선호
  - `semanticMemoryStrategy`: 벡터 임베딩 기반 사실 저장
  - `customMemoryStrategy`: 개발자 정의
- **공유**: namespace 기반으로 에이전트 간 메모리 공유 가능

#### Policy (Preview)
- **Cedar 정책 언어**: 선언적 접근 제어
- **NL2Cedar**: 자연어 → Cedar 자동 변환
- **게이트웨이 레벨 인터셉트**: Lambda 실행 전 정책 평가
- **모드**: LOG_ONLY (테스트), ENFORCE (운영)

---

## 4. 컴포넌트별 임팩트 분석

### 4.1 C1: Orchestrator → Strands Agent (Graph Pattern)

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **프레임워크** | AWS Multi-Agent Orchestrator | Strands Agent (Graph 패턴) |
| **라우팅** | Custom Python 코드 | GraphBuilder DAG 정의 |
| **배포** | FastAPI 내부 | AgentCore Runtime (서버리스) |
| **세션 관리** | Stateless | AgentCore Session (33+ char ID) |
| **변경도** | - | **HIGH** |

**전환 코드 예시:**

```python
# === 현행 (Custom) ===
class Orchestrator:
    async def process(self, request: ChatRequest):
        # Phase 1: Pre-processing
        security_result = await self.security_filter.check(query)
        expanded = await self.glossary.expand(query)
        embedding = await self.embedding.embed(expanded)
        intent = await self.classifier.classify(expanded, embedding)
        search_result = await self.searcher.search(...)
        entries = await self.resolver.resolve(search_result)

        # Phase 2: Agent delegation
        agents = self._select_agents(intent)
        results = []
        for agent in agents:
            result = await agent.process_request(intent, entries)
            results.append(result)

        # Phase 3: Post-processing
        merged = self._merge_results(results)
        pruned = await self.pruner.prune(merged)
        answer = await self.generator.generate(pruned)
        validated = await self.validator.validate(answer, pruned)
        return validated


# === AgentCore (Strands) ===
from strands import Agent, tool
from strands.multiagent.graph import GraphBuilder

@tool
def preprocess(query: str) -> dict:
    """Pre-process: security → glossary → embed → classify → search → resolve"""
    # S0~S4.5 로직 (동일)
    return {"intent": intent, "entries": entries, "embedding": embedding}

@tool
def fund_agent(context: dict) -> dict:
    """FUND_ domain agent with self-healing loop"""
    agent = Agent(system_prompt=FUND_SYSTEM_PROMPT, tools=[
        neptune_query, schema_validate, template_route
    ])
    return str(agent(context["query"]))

@tool
def corp_agent(context: dict) -> dict:
    """CORP_ domain agent with self-healing loop"""
    # 유사 패턴

@tool
def postprocess(results: dict) -> str:
    """Post-process: prune → generate → validate"""
    # S7~S9 로직 (동일)
    return final_answer

# GraphBuilder로 DAG 정의
builder = GraphBuilder()
builder.add_node(preprocess_agent, "preprocess")
builder.add_node(fund_agent_node, "fund")
builder.add_node(corp_agent_node, "corp")
builder.add_node(macro_agent_node, "macro")
builder.add_node(postprocess_agent, "postprocess")
builder.add_conditional_edge("preprocess", route_by_intent)  # 의도 기반 라우팅
builder.set_entry_point("preprocess")
```

**임팩트 상세:**
- `orchestrator.py` 전면 재작성 (Graph DAG 기반)
- `BaseAgent` 인터페이스 변경 (Strands `@tool` 패턴)
- 3-Phase 구조는 유지 가능하나 실행 방식 변경
- 컨텍스트 릴레이 → Strands 공유 메모리로 대체 가능

### 4.2 C2: Security Filter → AgentCore Policy + Custom

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **Injection 탐지** | Regex 패턴 매칭 | Custom `@tool` (유지) |
| **정책 시행** | FastAPI 미들웨어 | AgentCore Policy (Cedar) 추가 |
| **네임스페이스 격리** | Custom 로직 | Cedar 정책으로 선언적 제어 가능 |
| **변경도** | - | **MEDIUM** |

**Cedar 정책 예시 (네임스페이스 격리):**

```cedar
// FUND Agent는 FUND_ 네임스페이스만 접근 가능
permit(
  principal == AgentCore::Agent::"fund-agent",
  action == AgentCore::Action::"neptune_query",
  resource == AgentCore::Gateway::"neptune-gateway"
) when {
  context.input.namespace == "FUND_"
};

// Gremlin injection 패턴 차단
forbid(
  principal,
  action == AgentCore::Action::"neptune_query",
  resource == AgentCore::Gateway::"neptune-gateway"
) when {
  context.input.query like "*drop()*" ||
  context.input.query like "*addV(*" ||
  context.input.query like "*addE(*"
};
```

**임팩트 상세:**
- `security_filter.py`의 Regex 탐지 로직은 `@tool`로 래핑하여 유지
- AgentCore Policy로 네임스페이스 격리를 선언적으로 강화
- FastAPI 미들웨어 → AgentCore Gateway 레벨 인터셉트로 이동 가능
- 이중 보안 계층 (Policy + Custom Filter) 구성 권장

### 4.3 C3: Intent Classifier → Strands Tool

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **구현** | Custom Python class | `@tool` 데코레이터로 래핑 |
| **LLM 호출** | BedrockClient 직접 | Strands Agent의 도구로 호출 |
| **변경도** | - | **LOW** |

```python
# AgentCore 전환 후
@tool
def classify_intent(query: str, embedding: list[float]) -> dict:
    """Classify user intent into 20 securities domain categories.

    Args:
        query: The user's question in Korean
        embedding: 1024-dim vector embedding of the query
    """
    # 기존 IntentClassifier 로직 그대로 활용
    classifier = IntentClassifier(bedrock_client)
    intent = await classifier.classify(query, embedding)
    return intent.model_dump()
```

### 4.4 C4: Hybrid Searcher → Gateway Tool (or Strands Tool)

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **OpenSearch 접근** | Python 직접 호출 | `@tool` 래핑 또는 Gateway MCP |
| **3-Branch 로직** | Custom Python | 로직 유지, 인터페이스만 변경 |
| **변경도** | - | **LOW** |

**두 가지 전환 옵션:**

| 옵션 | 설명 | 장점 | 단점 |
|------|------|------|------|
| **A: `@tool` 래핑** | 기존 코드를 Strands tool로 래핑 | 최소 변경, 빠른 전환 | Gateway 미활용 |
| **B: Gateway MCP** | Lambda로 분리 → Gateway 등록 | 시맨틱 검색, 재사용성 | 추가 Lambda 필요, Cold Start |

**권장**: 옵션 A (`@tool` 래핑) — MVP 단계에서는 직접 통합이 효율적

### 4.5 C5: Domain Agents → Strands Agents-as-Tools

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **BaseAgent** | Custom ABC 상속 | Strands `Agent` + `@tool` |
| **Self-Healing** | Custom retry loop | Strands Agent 내부 루프 유지 |
| **컨텍스트 릴레이** | `relay_context: dict` | Strands 공유 메모리 |
| **변경도** | - | **HIGH** |

```python
# === AgentCore: Agents-as-Tools 패턴 ===

# 도메인 에이전트용 공통 도구
@tool
def query_neptune(gremlin_query: str, namespace: str) -> dict:
    """Execute a Gremlin query on Neptune graph database.

    Args:
        gremlin_query: The Gremlin traversal query to execute
        namespace: Agent namespace (FUND_, CORP_, MACRO_)
    """
    # SchemaValidator → Neptune Execute → Result
    validation = schema_validator.validate(gremlin_query, namespace)
    if not validation.is_valid:
        return {"error": "schema_violation", "violations": validation.violations}
    result = await neptune_client.execute(gremlin_query)
    return result

@tool
def route_template(intent_type: str, entry_nodes: list, namespace: str) -> dict:
    """Route to a pre-validated Gremlin template.

    Args:
        intent_type: One of 20 intent types
        entry_nodes: Entry node IDs from search
        namespace: Agent namespace (FUND_, CORP_, MACRO_)
    """
    return template_router.route(intent_type, entry_nodes, {}, namespace)

# Fund 도메인 에이전트
FUND_SYSTEM_PROMPT = """
You are a FUND_ domain specialist agent for Korean securities analysis.
You have access to FUND_ namespace nodes (10 types) and edges (9 types).
Always validate queries against T-Box v2 schema before execution.
If a schema violation occurs, adjust the query based on the violation feedback.
Maximum 3 retry attempts for query generation.
"""

@tool
def fund_agent(query: str, intent: dict, entry_nodes: list) -> dict:
    """Process fund-domain queries with self-healing loop"""
    agent = Agent(
        system_prompt=FUND_SYSTEM_PROMPT,
        tools=[query_neptune, route_template],
        callback_handler=None,  # suppress intermediate output
    )
    result = agent(f"Intent: {intent}, Entry Nodes: {entry_nodes}, Query: {query}")
    return parse_agent_result(result)

# Orchestrator가 에이전트를 도구로 사용
orchestrator = Agent(
    system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
    tools=[preprocess, fund_agent, corp_agent, macro_agent, postprocess],
)
```

**임팩트 상세:**
- `base_agent.py` 전면 재작성 (ABC → Strands Agent)
- `fund_agent.py`, `corp_agent.py`, `macro_agent.py` 각각 `@tool` 함수로 변환
- Self-Healing 루프는 Strands Agent의 자체 추론 능력으로 대체 가능
  - LLM이 SchemaViolation 피드백을 보고 자동으로 쿼리 재생성 시도
  - `max_retry`는 Agent의 도구 호출 횟수로 제어
- 컨텍스트 릴레이 → Agent 간 공유 상태 또는 Graph 노드 간 데이터 전달

### 4.6 C6~C8: Schema Validator / Template Router / Query Generator

| 항목 | 현행 | AgentCore 전환 후 | 변경도 |
|------|------|-------------------|--------|
| C6: Schema Validator | Custom class | `@tool` 래핑 | **LOW** |
| C7: Template Router | Custom class | `@tool` 래핑 | **LOW** |
| C8: Query Generator | Custom class + Bedrock | Strands Agent 내부 추론 대체 가능 | **MEDIUM** |

**C8 Query Generator 특이사항:**

현행에서는 BedrockClient를 직접 호출하여 Gremlin을 생성하지만, Strands Agent에서는 **Agent 자체의 추론 능력**으로 대체 가능합니다:

```python
# 현행: 명시적 LLM 호출
class QueryGenerator:
    async def generate(self, intent, tbox, feedback=None):
        prompt = self._build_prompt(intent, tbox, feedback)
        response = await self.bedrock.invoke(prompt)
        return self._extract_gremlin(response)

# AgentCore: Agent 자체가 T-Box 프롬프트를 기반으로 Gremlin 생성
# System Prompt에 T-Box v2 스키마를 포함시키면 Agent가 직접 쿼리 생성
FUND_AGENT_SYSTEM_PROMPT = """
You are a FUND_ domain agent. Generate Gremlin queries based on T-Box v2:

Node Types: FUND_Product, FUND_Class, FUND_Fee, ...
Edge Types: HAS_CLASS (Product→Class), HAS_FEE (Class→Fee), ...

Rules:
1. Always use correct edge directions per T-Box
2. Namespace isolation: only access FUND_ prefixed nodes
3. Use query_neptune tool to validate and execute queries
4. If validation fails, read the violation feedback and retry
"""
```

### 4.7 C9: Hallucination Validator → Strands Tool

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **3-Layer 검증** | Custom Python | `@tool` 래핑 (로직 유지) |
| **변경도** | - | **LOW** |

3-Layer 환각 검증 로직은 그대로 유지하되, `@tool`로 래핑하여 Post-processing 에이전트의 도구로 제공합니다.

### 4.8 C10: Document Pipeline → 영향 없음

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **파이프라인** | Phase 0~2.5 | **변경 없음** |
| **변경도** | - | **NONE** |

Document Pipeline은 QA 에이전트와 독립적인 배치 처리이므로 AgentCore 도입에 직접적인 영향이 없습니다.

### 4.9 C11: Answer Generator → Strands Streaming

| 항목 | 현행 | AgentCore 전환 후 |
|------|------|-------------------|
| **스트리밍** | FastAPI StreamingResponse | AgentCore Runtime SSE |
| **출처 태깅** | Custom 로직 | `@tool` 래핑 (로직 유지) |
| **변경도** | - | **MEDIUM** |

```python
# AgentCore Runtime 스트리밍 배포
from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

@app.entrypoint
async def agent_invocation(payload):
    """Main entry point for AgentCore Runtime"""
    stream = orchestrator.stream_async(payload["prompt"])
    async for event in stream:
        yield event
```

### 4.10 컴포넌트 변경도 종합

```
                변경도 (LOW ──────────────────────── HIGH)
C1  Orchestrator  ████████████████████████████████████  HIGH   ← 전면 재작성
C2  Security      ████████████████████░░░░░░░░░░░░░░░  MEDIUM ← Policy 추가
C3  Intent        ████████░░░░░░░░░░░░░░░░░░░░░░░░░░  LOW    ← @tool 래핑
C4  Search        ████████░░░░░░░░░░░░░░░░░░░░░░░░░░  LOW    ← @tool 래핑
C5  Agents        ████████████████████████████████████  HIGH   ← 전면 재작성
C6  Schema Val.   ████████░░░░░░░░░░░░░░░░░░░░░░░░░░  LOW    ← @tool 래핑
C7  Template      ████████░░░░░░░░░░░░░░░░░░░░░░░░░░  LOW    ← @tool 래핑
C8  Query Gen.    ████████████████████░░░░░░░░░░░░░░░  MEDIUM ← Agent 추론 대체
C9  Halluc. Val.  ████████░░░░░░░░░░░░░░░░░░░░░░░░░░  LOW    ← @tool 래핑
C10 Pipeline      ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░  NONE   ← 변경 없음
C11 Answer Gen.   ████████████████████░░░░░░░░░░░░░░░  MEDIUM ← 스트리밍 변경
```

---

## 5. 유닛별 변경 영향도 평가

### 5.1 Unit 0: Infrastructure (CDK)

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| AgentCore Runtime 배포 설정 | AgentCore에 코드/컨테이너 배포 (CDK 외부) | MEDIUM |
| Gateway 구성 | Lambda → MCP 도구 등록 (CDK 또는 CLI) | MEDIUM |
| EKS 배포 축소 | QA 서비스를 AgentCore로 이관 시 EKS Pod 불필요 | LOW |
| Neptune/AOSS | **변경 없음** | NONE |
| VPC 연결 | AgentCore PrivateLink 또는 VPC 구성 필요 | MEDIUM |

**CDK 변경 사항:**
```typescript
// 추가 필요: AgentCore 관련 IAM Role
const agentCoreRole = new iam.Role(this, 'AgentCoreRole', {
  assumedBy: new iam.ServicePrincipal('bedrock.amazonaws.com'),
  managedPolicies: [
    iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonBedrockFullAccess'),
  ],
});

// 추가 필요: Lambda for Gateway tools (Optional)
const neptuneToolLambda = new lambda.Function(this, 'NeptuneTool', {
  runtime: lambda.Runtime.PYTHON_3_12,
  handler: 'handler.lambda_handler',
  vpc: vpc,
  // Neptune 접근용 SG 추가
});

// EKS 배포 변경: QA Pod 제거 가능, Pipeline Pod만 유지
// 또는 모든 워크로드를 AgentCore로 이관
```

### 5.2 Unit 1: Data Pipeline — 영향 없음

**변경 없음**. Document Pipeline (Phase 0~2.5)은 QA 에이전트와 독립적인 배치 프로세스입니다. 기존 FastAPI 엔드포인트(`POST /v1/pipeline/run`)를 그대로 유지하거나, AgentCore Runtime에 별도 에이전트로 배포할 수 있습니다.

### 5.3 Unit 2: Hybrid Search — 영향 최소

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| OpenSearch 클라이언트 | `@tool` 래핑 (코드 유지) | LOW |
| 3-Branch 로직 | 로직 유지, 인터페이스만 변경 | LOW |
| Nori + k-NN | **변경 없음** | NONE |

### 5.4 Unit 3: Multi-Agent Orchestration — **핵심 변경**

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| 에이전트 프레임워크 | Multi-Agent Orchestrator → Strands Agents | **HIGH** |
| 오케스트레이션 패턴 | Custom 3-Phase → Graph DAG 또는 Agents-as-Tools | **HIGH** |
| 도메인 에이전트 | Custom BaseAgent → Strands Agent + `@tool` | **HIGH** |
| 배포 모델 | EKS Pod → AgentCore Runtime (서버리스) | **HIGH** |
| 세션 관리 | Stateless → AgentCore Session | **MEDIUM** |
| 컨텍스트 릴레이 | Custom dict → Strands 공유 메모리 | **MEDIUM** |

**구조적 변화:**

```
현행:
  FastAPI → Orchestrator(Custom) → [BaseAgent → FundAgent]
                                 → [BaseAgent → CorpAgent]
                                 → [BaseAgent → MacroAgent]

AgentCore:
  AgentCore Runtime → Strands Orchestrator(Graph/Agents-as-Tools)
                    → [Strands Agent: fund_agent @tool]
                    → [Strands Agent: corp_agent @tool]
                    → [Strands Agent: macro_agent @tool]
```

### 5.5 Unit 4: Text-to-Query — 중간 영향

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| Template Router | `@tool` 래핑 | LOW |
| Query Generator | Agent 내부 추론으로 대체 가능 | **MEDIUM** |
| Schema Validator | `@tool` 래핑 (1차 Self-Healing 게이트 유지) | LOW |
| Self-Healing Loop | Agent 자체 retry → LLM 추론 기반 재시도 | **MEDIUM** |

**Self-Healing 변화:**

```
현행:
  에이전트가 명시적으로 retry 카운터를 관리
  SchemaViolation → 프롬프트 주입 → QueryGenerator 재호출 (max 3)

AgentCore:
  Strands Agent가 query_neptune 도구 호출 → violation 응답 수신
  → Agent가 자체 추론으로 수정된 쿼리 재생성
  → 다시 query_neptune 호출 (Agent의 도구 호출 반복)
  → 도구 호출 횟수 제한으로 max retry 제어
```

이 방식은 **더 자연스러운 Self-Healing**을 제공합니다. LLM이 violation 피드백을 보고 자체 판단으로 쿼리를 수정하므로, 명시적 피드백 주입 로직이 불필요해집니다.

### 5.6 Unit 5: Self-Healing Validator — 영향 최소

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| 3-Layer 검증 | `@tool` 래핑 (로직 유지) | LOW |
| Answer Generator | Strands 스트리밍 방식 변경 | MEDIUM |
| Subgraph Pruner | `@tool` 래핑 | LOW |

### 5.7 Unit 6: Security Gateway — 중간 영향

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| Injection 탐지 | Custom 로직 유지 + Policy 추가 | **MEDIUM** |
| 네임스페이스 격리 | Cedar 정책으로 선언적 제어 | **MEDIUM** |
| 미들웨어 | FastAPI → Gateway 레벨 | **MEDIUM** |

**이중 보안 계층:**
```
1. AgentCore Policy (Cedar)     — 선언적 정책 시행 (네임스페이스, 쿼리 패턴)
2. Custom SecurityFilter (@tool) — Regex 기반 세밀한 패턴 탐지
```

### 5.8 Unit 7: Frontend — 영향 최소

| 변경 항목 | 상세 | 영향도 |
|-----------|------|--------|
| API 엔드포인트 | FastAPI → AgentCore Runtime 호출 | LOW |
| 스트리밍 프로토콜 | Data Stream → SSE (유사) | LOW |
| UI 컴포넌트 | **변경 없음** | NONE |

프론트엔드는 API 호출 URL과 스트리밍 파싱 방식만 약간 변경됩니다.

### 5.9 유닛별 영향도 종합 매트릭스

```
         영향 없음  LOW    MEDIUM   HIGH
Unit 0   ░░░░░░░  ░░░░░  ██████  ░░░░░   Infrastructure (CDK 부분 변경)
Unit 1   ███████  ░░░░░  ░░░░░░  ░░░░░   Data Pipeline (변경 없음)
Unit 2   ░░░░░░░  █████  ░░░░░░  ░░░░░   Hybrid Search (@tool 래핑)
Unit 3   ░░░░░░░  ░░░░░  ░░░░░░  █████   Multi-Agent (전면 재작성) ★
Unit 4   ░░░░░░░  ░░░░░  ██████  ░░░░░   Text-to-Query (부분 변경)
Unit 5   ░░░░░░░  █████  ░░░░░░  ░░░░░   Self-Healing (래핑)
Unit 6   ░░░░░░░  ░░░░░  ██████  ░░░░░   Security (Policy 추가)
Unit 7   ░░░░░░░  █████  ░░░░░░  ░░░░░   Frontend (API 변경)
```

---

## 6. 인프라 변경 사항 (CDK)

### 6.1 현행 CDK 3-Stack 구성

```
vpc-stack.ts     → VPC, Subnets, SGs, VPC Endpoints
data-stack.ts    → Neptune, OpenSearch AOSS, S3
eks-stack.ts     → EKS Namespace, IRSA, Deployments, Services, Ingress
```

### 6.2 AgentCore 전환 후 CDK 변경

```diff
  vpc-stack.ts     → VPC, Subnets, SGs, VPC Endpoints (변경 없음)
  data-stack.ts    → Neptune, OpenSearch AOSS, S3 (변경 없음)
- eks-stack.ts     → EKS NS, IRSA, Backend Deployment, Frontend Deployment
+ eks-stack.ts     → EKS NS, IRSA, Pipeline-only Deployment, Frontend Deployment
+ agentcore-stack.ts (신규) → AgentCore IAM Roles, Gateway 구성, Policy 정의
```

### 6.3 EKS 변경 영향

| 옵션 | 설명 | EKS Pod 구성 |
|------|------|-------------|
| **A: 하이브리드** | QA를 AgentCore로, Pipeline은 EKS 유지 | Pipeline Pod + Frontend Pod |
| **B: 전면 이관** | 모든 백엔드를 AgentCore로 | Frontend Pod만 유지 |
| **C: Pipeline도 이관** | Pipeline을 Lambda/Step Functions으로 | Frontend Pod만 유지 |

**권장**: 옵션 A (하이브리드) — MVP 단계에서 가장 안전한 점진적 전환

### 6.4 신규 인프라 요소

| 리소스 | 용도 | 비고 |
|--------|------|------|
| AgentCore Runtime 배포 | QA 에이전트 서버리스 실행 | CDK 외부 (CLI/SDK로 배포) |
| AgentCore Gateway | 도구 레지스트리 (MCP) | Neptune/OpenSearch Lambda 래핑 |
| AgentCore Memory | 대화 메모리 (Optional) | 신규 기능 추가 시 |
| AgentCore Policy | Cedar 정책 | 보안 강화 |
| IAM Role | AgentCore 서비스 역할 | Bedrock, Neptune, AOSS 접근 |
| Lambda (Optional) | Gateway 도구용 | Neptune/OpenSearch 래퍼 |
| VPC 연결 | AgentCore ↔ Neptune/AOSS | PrivateLink 또는 VPC 구성 |

---

## 7. 기술 스택 비교

### 7.1 전체 기술 스택 Before/After

| 계층 | 현행 (Custom) | AgentCore (Managed) | 변경 |
|------|--------------|---------------------|------|
| **에이전트 SDK** | `aws-multi-agent-orchestrator` | `strands-agents` v1.28.0 | 교체 |
| **에이전트 런타임** | FastAPI on EKS | AgentCore Runtime (서버리스) | 교체 |
| **도구 정의** | Python class method | `@tool` 데코레이터 + MCP | 변경 |
| **도구 레지스트리** | 없음 (하드코딩) | AgentCore Gateway | 신규 |
| **멀티에이전트** | Custom 라우팅 | Strands (Agents-as-Tools/Graph) | 교체 |
| **세션 관리** | Stateless | AgentCore Session Manager | 신규 |
| **메모리** | 없음 | AgentCore Memory (STM+LTM) | 신규 |
| **보안 정책** | Regex + Middleware | Cedar Policy + Custom | 강화 |
| **옵저버빌리티** | Python logging | OTEL + CloudWatch | 강화 |
| **LLM** | Bedrock (Opus/Sonnet/Haiku) | **동일** | 없음 |
| **그래프 DB** | Neptune (Gremlin HTTP) | **동일** | 없음 |
| **검색** | OpenSearch AOSS (Nori+k-NN) | **동일** | 없음 |
| **임베딩** | Titan Embed V2 (1024D) | **동일** | 없음 |
| **프론트엔드** | Next.js 15 | **동일** | 없음 |

### 7.2 의존성 변경 (pyproject.toml)

```diff
  [dependencies]
- aws-multi-agent-orchestrator = "*"
+ strands-agents = ">=1.28.0"
+ strands-agents-tools = "*"
+ bedrock-agentcore = "*"              # Runtime 배포용
+ bedrock-agentcore-starter-toolkit = "*"  # CLI 도구

  # 유지
  fastapi = "*"            # Pipeline API 유지 시
  boto3 = "*"
  opensearch-py = "*"
  gremlinpython = "*"
  pydantic = "*"
```

---

## 8. 비용 분석

### 8.1 현행 비용 구조

| 리소스 | 유형 | 월 예상 비용 (USD) |
|--------|------|-------------------|
| EKS Pod (backend) | 상시 운영 (2 Pod, m5.large 상당) | ~$150 |
| EKS Pod (frontend) | 상시 운영 (2 Pod) | ~$100 |
| Neptune | db.r5.large (상시) | ~$280 |
| OpenSearch AOSS | OCU 2개 (최소) | ~$350 |
| Bedrock LLM 호출 | 사용량 기반 | 변동 |
| S3 | 스토리지 | ~$5 |
| **소계 (인프라)** | | **~$885/월** |

### 8.2 AgentCore 전환 후 비용 구조

| 리소스 | 유형 | 월 예상 비용 (USD) |
|--------|------|-------------------|
| AgentCore Runtime | 초당 과금 (CPU+메모리) | ~$50-200 (사용량 의존) |
| AgentCore Gateway | API 호출당 과금 | ~$10-50 |
| AgentCore Memory | 이벤트/레코드당 과금 | ~$5-20 |
| AgentCore Policy | Preview 무료 | $0 |
| EKS Pod (frontend) | 상시 운영 (2 Pod) | ~$100 |
| EKS Pod (pipeline) | 필요 시만 (Optional) | ~$0-75 |
| Neptune | db.r5.large (상시) | ~$280 |
| OpenSearch AOSS | OCU 2개 (최소) | ~$350 |
| Lambda (Gateway tools) | 호출당 과금 | ~$5-20 |
| Bedrock LLM 호출 | 사용량 기반 | 변동 |
| S3 | 스토리지 | ~$5 |
| **소계 (인프라)** | | **~$805-1,100/월** |

### 8.3 비용 비교 분석

| 시나리오 | 현행 | AgentCore | 차이 |
|---------|------|-----------|------|
| **MVP (낮은 트래픽)** | ~$885/월 | ~$805/월 | **-9% 절감** |
| **중간 트래픽** | ~$950/월 | ~$900/월 | **-5% 절감** |
| **높은 트래픽** | ~$1,100/월 | ~$1,100/월 | 동일 |

**분석:**
- AgentCore Runtime의 **서버리스 과금**은 트래픽이 낮을 때 유리 (EKS Pod 상시 운영 비용 절감)
- 트래픽이 높아지면 차이 감소
- **신규 기능** (Memory, Policy, Observability)이 추가되므로 기능 대비 비용은 개선
- MVP 단계에서는 **$200 무료 크레딧** 활용 가능

---

## 9. 리스크 평가

### 9.1 기술 리스크

| 리스크 | 영향도 | 발생 확률 | 완화 방안 |
|--------|--------|----------|----------|
| Strands SDK 호환성 | HIGH | LOW | Apache 2.0 오픈소스, AWS 공식 지원 |
| AgentCore 서비스 리전 가용성 | HIGH | LOW | us-west-2에서 GA 확인 |
| Cold Start 지연 | MEDIUM | MEDIUM | 세션 유지, 워밍업 전략 |
| Self-Healing 동작 변경 | MEDIUM | MEDIUM | 충분한 테스트, 프롬프트 튜닝 |
| VPC 연결 복잡성 | MEDIUM | LOW | PrivateLink 구성 |
| 스트리밍 호환성 | LOW | LOW | SSE 표준 프로토콜 사용 |

### 9.2 운영 리스크

| 리스크 | 영향도 | 발생 확률 | 완화 방안 |
|--------|--------|----------|----------|
| 벤더 종속 심화 | MEDIUM | HIGH | 어차피 AWS 기반이므로 추가 종속 미미 |
| 디버깅 어려움 | MEDIUM | MEDIUM | OTEL + CloudWatch 활용 |
| 학습 곡선 | LOW | MEDIUM | Strands SDK 문서 잘 정비됨 |
| 서비스 장애 시 복구 | MEDIUM | LOW | EKS 폴백 유지 가능 |

### 9.3 일정 리스크

| 리스크 | 영향도 | 발생 확률 | 완화 방안 |
|--------|--------|----------|----------|
| Unit 3 개발 기간 증가 | MEDIUM | MEDIUM | Strands 예제 코드 풍부 |
| 통합 테스트 복잡성 | MEDIUM | MEDIUM | 단계적 전환 |
| AgentCore 미성숙 기능 | LOW | LOW | GA 서비스만 사용 |

---

## 10. 마이그레이션 전략

### 10.1 권장 전환 방식: 점진적 마이그레이션

```
Phase 1: Strands SDK 도입 (Unit 3 개발 시)
  ├── Strands Agent로 Orchestrator 구현
  ├── @tool로 기존 컴포넌트 래핑
  ├── 로컬 테스트 (AgentCore Runtime 없이)
  └── EKS에서 Strands 기반 FastAPI 배포 (중간 단계)

Phase 2: AgentCore Runtime 전환
  ├── AgentCore Runtime에 배포 (@app.entrypoint)
  ├── Gateway에 도구 등록 (Optional)
  ├── VPC 연결 구성
  └── EKS QA Pod → AgentCore Runtime 전환

Phase 3: 부가 서비스 활성화
  ├── AgentCore Memory (대화 히스토리)
  ├── AgentCore Policy (Cedar 정책)
  ├── AgentCore Observability (OTEL)
  └── AgentCore Evaluations (품질 평가)
```

### 10.2 유닛 실행 순서 변경

현행 유닛 플랜에서 AgentCore 도입으로 인한 변경:

```
현행 계획:
  Unit 0 → Unit 1 → Unit 2 → Unit 3 → Unit 4 → Unit 5 → Unit 6 → Unit 7

수정 계획:
  Unit 0 (완료) → Unit 1 (완료) → Unit 2 → Unit 3★ → Unit 4 → Unit 5 → Unit 6 → Unit 7
                                              │
                                     Strands Agents SDK +
                                     AgentCore Runtime 전환
                                     (Unit 3 범위 확대)
```

- **Unit 3의 범위가 확대**됩니다 (프레임워크 전환 포함)
- 나머지 유닛의 순서와 의존성은 동일
- Unit 6에서 Cedar Policy 구성 추가

### 10.3 Unit 3 상세 실행 계획 (수정)

| 단계 | 작업 | 기존 대비 변경 |
|------|------|---------------|
| 3.1 | Strands SDK 설치 및 환경 설정 | **신규** |
| 3.2 | 기존 컴포넌트를 `@tool`로 래핑 | **신규** |
| 3.3 | Orchestrator를 Strands Graph/Agents-as-Tools로 재구현 | **변경** (Custom → Strands) |
| 3.4 | Domain Agents를 Strands Agent로 전환 | **변경** (BaseAgent → @tool) |
| 3.5 | Self-Healing 루프를 Agent 추론 기반으로 전환 | **변경** |
| 3.6 | AgentCore Runtime 배포 설정 | **신규** |
| 3.7 | 스트리밍 엔드포인트 구현 | **변경** (FastAPI → Runtime SSE) |
| 3.8 | 통합 테스트 | 동일 |

---

## 11. 권고사항

### 11.1 최종 권고

**AWS Bedrock AgentCore 도입을 권고합니다.**

| 관점 | 평가 |
|------|------|
| **아키텍처 정합성** | 현행 Agent Core 위임 구조가 Strands Agents-as-Tools 패턴에 자연스럽게 매핑됨 |
| **개발 생산성** | `@tool` 데코레이터로 기존 코드 래핑 용이, 프레임워크 전환 비용 합리적 |
| **운영 효율** | 서버리스 런타임으로 EKS 관리 부담 감소 |
| **확장성** | Gateway, Memory, Policy 등 향후 확장에 유리 |
| **비용** | MVP 단계에서 소폭 절감, 트래픽 증가 시 동등 |
| **리스크** | 관리 가능한 수준 (GA 서비스, AWS 공식 지원) |

### 11.2 핵심 결정 포인트

1. **멀티에이전트 패턴 선택**: Agents-as-Tools (권장) vs Graph DAG
2. **배포 모델**: AgentCore Runtime 전면 이관 vs 하이브리드 (EKS + Runtime)
3. **Gateway 도구 등록 범위**: 전체 도구 vs 핵심 도구만
4. **Memory 활용 여부**: MVP에서 즉시 도입 vs 후속 추가
5. **Policy 적용 범위**: 네임스페이스 격리만 vs 전체 보안 정책

### 11.3 다음 단계

1. **AIDLC 문서 업데이트**: Application Design, Units Plan에 AgentCore 반영
2. **Unit 3 Functional Design**: Strands Agents 기반 상세 설계
3. **PoC 구현**: Strands Agent + `@tool` 래핑 프로토타입
4. **AgentCore Runtime 배포 테스트**: 로컬 Docker → AWS 배포
5. **성능 벤치마크**: Cold Start, 스트리밍 지연, Self-Healing 효과

---

## 부록 A: Strands Agents SDK 주요 API

### @tool 데코레이터

```python
from strands import Agent, tool

@tool
def my_tool(param1: str, param2: int = 10) -> str:
    """Tool description for the LLM.

    Args:
        param1: Description of param1
        param2: Description of param2
    """
    return f"Result: {param1}, {param2}"

# Context 접근
@tool(context=True)
def context_tool(tool_context: ToolContext) -> str:
    return str(tool_context.agent.name)

# 비동기 + 스트리밍
@tool
async def streaming_tool(data: str) -> str:
    for chunk in process(data):
        yield chunk
```

### Agent 생성

```python
from strands import Agent

agent = Agent(
    system_prompt="You are a specialist...",
    tools=[tool1, tool2],
    model=BedrockModel(model_id="us.anthropic.claude-sonnet-4-6"),
    callback_handler=None,  # suppress output for sub-agents
)

# 동기 호출
result = agent("Process this query")

# 비동기 스트리밍
async for event in agent.stream_async("Query"):
    print(event)
```

### AgentCore Runtime 배포

```python
from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

@app.entrypoint
async def invoke(payload):
    stream = agent.stream_async(payload["prompt"])
    async for event in stream:
        yield event
```

```bash
# CLI
agentcore configure --entrypoint main.py
agentcore launch --local    # 로컬 테스트
agentcore launch            # AWS 배포
```

### Agents-as-Tools 패턴

```python
@tool
def specialist_agent(query: str) -> str:
    """Route to specialist for domain-specific processing"""
    agent = Agent(
        system_prompt="Domain specialist...",
        tools=[domain_tools],
        callback_handler=None,
    )
    return str(agent(query))

orchestrator = Agent(
    system_prompt="Route queries to specialists...",
    tools=[specialist_agent, other_specialist],
)
```

---

## 부록 B: AgentCore 서비스 요금 요약

| 서비스 | 과금 기준 | 비고 |
|--------|----------|------|
| **Runtime** | CPU 초당 + 메모리 초당 | 128MB 최소, 1초 최소 |
| **Gateway** | MCP 오퍼레이션당 + 시맨틱 검색 쿼리당 | ListTools, CallTool, Ping |
| **Memory (STM)** | 이벤트당 | Raw event 생성 기준 |
| **Memory (LTM)** | 레코드당 (월) + 조회당 | 비동기 처리 (~1분) |
| **Policy** | Preview 무료 → 인가 요청당 + NL2Cedar (1K토큰당) | - |
| **Identity** | Runtime/Gateway 경유 시 무료 | 단독 사용 시 토큰당 |
| **Observability** | CloudWatch 표준 요금 | 수집/저장/쿼리 |
| **Evaluations** | Preview 무료 → 평가당 | - |
| **Free Tier** | **$200 크레딧** (신규 고객) | - |

---

## 부록 C: 현행 vs AgentCore 아키텍처 비교 다이어그램

```
╔═══════════════════════════════════════════════════════════════════════╗
║                         현행 아키텍처 (As-Is)                         ║
╠═══════════════════════════════════════════════════════════════════════╣
║                                                                       ║
║   [Client]                                                            ║
║      │                                                                ║
║      ▼                                                                ║
║   [EKS: FastAPI Pod]                                                  ║
║      │                                                                ║
║      ├── SecurityFilter (Custom Regex)                                ║
║      ├── GlossaryExpander                                             ║
║      ├── IntentClassifier (Bedrock Sonnet)                            ║
║      ├── HybridSearcher → [OpenSearch AOSS]                           ║
║      ├── AWS Multi-Agent Orchestrator                                 ║
║      │   ├── FundAgent (Custom BaseAgent)                             ║
║      │   │   ├── TemplateRouter (25종)                                ║
║      │   │   ├── QueryGenerator (Bedrock Sonnet)                      ║
║      │   │   ├── SchemaValidator (T-Box v2)                           ║
║      │   │   └── NeptuneClient → [Neptune]                            ║
║      │   ├── CorpAgent                                                ║
║      │   └── MacroAgent                                               ║
║      ├── SubgraphPruner                                               ║
║      ├── AnswerGenerator (Bedrock Sonnet Streaming)                   ║
║      └── HallucinationValidator (3-Layer)                             ║
║                                                                       ║
║   [EKS: Next.js Pod] → [Client]                                      ║
║                                                                       ║
╚═══════════════════════════════════════════════════════════════════════╝


╔═══════════════════════════════════════════════════════════════════════╗
║                     AgentCore 아키텍처 (To-Be)                        ║
╠═══════════════════════════════════════════════════════════════════════╣
║                                                                       ║
║   [Client]                                                            ║
║      │                                                                ║
║      ▼                                                                ║
║   [AgentCore Runtime] (서버리스)                                      ║
║      │                                                                ║
║      ├── Strands Orchestrator Agent                                   ║
║      │   │                                                            ║
║      │   ├── @tool preprocess                                         ║
║      │   │   ├── security_filter (Custom + Policy Cedar)              ║
║      │   │   ├── glossary_expand                                      ║
║      │   │   ├── classify_intent (Bedrock Sonnet)                     ║
║      │   │   └── hybrid_search → [OpenSearch AOSS]                    ║
║      │   │                                                            ║
║      │   ├── @tool fund_agent   (Strands Agent)                       ║
║      │   │   ├── @tool route_template                                 ║
║      │   │   ├── @tool query_neptune → [Neptune]                      ║
║      │   │   └── Self-Healing via Agent reasoning                     ║
║      │   ├── @tool corp_agent   (Strands Agent)                       ║
║      │   ├── @tool macro_agent  (Strands Agent)                       ║
║      │   │                                                            ║
║      │   └── @tool postprocess                                        ║
║      │       ├── subgraph_prune                                       ║
║      │       ├── generate_answer (Bedrock Sonnet Streaming)           ║
║      │       └── validate_hallucination (3-Layer)                     ║
║      │                                                                ║
║      ├── [AgentCore Policy] (Cedar — 네임스페이스 격리)               ║
║      ├── [AgentCore Memory] (Optional — 대화 히스토리)                ║
║      └── [AgentCore Observability] (OTEL + CloudWatch)                ║
║                                                                       ║
║   [EKS: Next.js Pod] → [Client]                                      ║
║   [EKS: Pipeline Pod] (Optional — Document Pipeline)                  ║
║                                                                       ║
╚═══════════════════════════════════════════════════════════════════════╝
```

---

**문서 끝**

*본 리포트는 2026-03-01 기준 AWS Bedrock AgentCore GA 서비스 정보를 바탕으로 작성되었습니다.*
*Strands Agents SDK v1.28.0, bedrock-agentcore v1.4.1 기준.*
