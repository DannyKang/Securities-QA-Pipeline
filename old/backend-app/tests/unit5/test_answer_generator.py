"""Behavior 3-1 ~ 3-4 + Phase 1-2: AnswerGenerator 테스트."""

import json
from unittest.mock import AsyncMock

import pytest

from app.core.answer_generator import (
    AnswerGenerator,
    _LLM_NODE_PROPS,
    _LLM_EDGE_PROPS,
    _MAX_PROP_LEN,
    _trim_for_llm,
)
from app.models.intent import Intent, IntentType
from app.models.response import SourceReference
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode
from app.models.validation import VerifiedClaim


# 공통 테스트 데이터
SAMPLE_NODES = [
    SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product", properties={"name": "테스트펀드"}),
    SubgraphNode(node_id="FUND_Class#1", node_type="FUND_Class", properties={"class_name": "A클래스"}),
    SubgraphNode(node_id="FUND_Fee#1", node_type="FUND_Fee", properties={"fee_type": "총보수", "rate": "0.5%"}),
]
SAMPLE_EDGES = [
    SubgraphEdge(edge_id="e1", edge_type="HAS_CLASS", source_node_id="FUND_Product#1", target_node_id="FUND_Class#1"),
    SubgraphEdge(edge_id="e2", edge_type="HAS_FEE", source_node_id="FUND_Class#1", target_node_id="FUND_Fee#1"),
]
SAMPLE_SUBGRAPH = Subgraph(nodes=SAMPLE_NODES, edges=SAMPLE_EDGES)
SAMPLE_INTENT = Intent(type=IntentType.FUND_FEE, confidence=0.95, domains=["FUND_"], entities=[])


# ── Phase 1: _trim_for_llm() 테스트 ──

class TestLlmNodeProps:
    """Phase 1-1: LLM-relevant node properties 정의."""

    def test_llm_node_props_contains_key_fund_fields(self):
        """핵심 FUND_ 필드 포함."""
        for field in ["name", "rate", "period", "class_name", "fee_type", "strategy_summary"]:
            assert field in _LLM_NODE_PROPS, f"{field} missing from _LLM_NODE_PROPS"

    def test_llm_node_props_contains_key_corp_fields(self):
        """핵심 CORP_ 필드 포함."""
        for field in ["metric_name", "value", "grade", "outlook", "grade_before", "grade_after"]:
            assert field in _LLM_NODE_PROPS, f"{field} missing from _LLM_NODE_PROPS"

    def test_llm_node_props_contains_key_macro_fields(self):
        """핵심 MACRO_ 필드 포함."""
        for field in ["indicator_name", "current_value", "event_name", "direction"]:
            assert field in _LLM_NODE_PROPS, f"{field} missing from _LLM_NODE_PROPS"

    def test_llm_edge_props_contains_source_text(self):
        """엣지 속성에 source_text, description 포함."""
        assert "source_text" in _LLM_EDGE_PROPS
        assert "description" in _LLM_EDGE_PROPS


class TestTrimForLlm:
    """Phase 1-3: _trim_for_llm() — 속성 필터 + truncate."""

    def test_trim_filters_out_non_llm_properties(self):
        """_LLM_NODE_PROPS 외 속성 제거."""
        nodes = [SubgraphNode(
            node_id="N1", node_type="FUND_Fee",
            properties={"rate": "0.5%", "internal_id": "abc123", "created_at": "2026-01-01"},
        )]
        subgraph = Subgraph(nodes=nodes, edges=[])
        trimmed = _trim_for_llm(subgraph)

        props = trimmed["nodes"][0]["properties"]
        assert "rate" in props
        assert "internal_id" not in props
        assert "created_at" not in props

    def test_trim_truncates_long_values(self):
        """500자 초과 일반 속성값 → 500자+'...' 절단."""
        long_text = "A" * 1000
        nodes = [SubgraphNode(
            node_id="N1", node_type="FUND_Product",
            properties={"name": long_text},
        )]
        subgraph = Subgraph(nodes=nodes, edges=[])
        trimmed = _trim_for_llm(subgraph)

        val = trimmed["nodes"][0]["properties"]["name"]
        assert len(val) == _MAX_PROP_LEN + 3  # 500 + "..."
        assert val.endswith("...")

    def test_trim_extended_props_use_higher_limit(self):
        """source_text 등 확장 속성 → 1500자+'...' 절단."""
        long_text = "B" * 2000
        nodes = [SubgraphNode(
            node_id="N1", node_type="FUND_Product",
            properties={"source_text": long_text},
        )]
        subgraph = Subgraph(nodes=nodes, edges=[])
        trimmed = _trim_for_llm(subgraph)

        val = trimmed["nodes"][0]["properties"]["source_text"]
        assert len(val) == 1500 + 3  # _EXTENDED_PROP_LEN + "..."
        assert val.endswith("...")

    def test_trim_preserves_node_id_and_type(self):
        """node_id, node_type은 항상 보존."""
        nodes = [SubgraphNode(
            node_id="FUND_Product#1", node_type="FUND_Product",
            properties={"name": "테스트"},
        )]
        subgraph = Subgraph(nodes=nodes, edges=[])
        trimmed = _trim_for_llm(subgraph)

        node = trimmed["nodes"][0]
        assert node["node_id"] == "FUND_Product#1"
        assert node["node_type"] == "FUND_Product"

    def test_trim_filters_edge_properties(self):
        """엣지 속성도 _LLM_EDGE_PROPS로 필터링."""
        edges = [SubgraphEdge(
            edge_id="e1", edge_type="HAS_FEE",
            source_node_id="N1", target_node_id="N2",
            properties={"source_text": "참조", "internal_weight": 0.9},
        )]
        subgraph = Subgraph(nodes=[], edges=edges)
        trimmed = _trim_for_llm(subgraph)

        props = trimmed["edges"][0]["properties"]
        assert "source_text" in props
        assert "internal_weight" not in props

    def test_trim_large_subgraph_reduces_noise(self):
        """70+ 노드 서브그래프 → 불필요 속성 제거로 데이터 감소."""
        nodes = [
            SubgraphNode(
                node_id=f"N{i}", node_type="CORP_FinancialMetric",
                properties={
                    "metric_name": f"metric_{i}", "value": f"{i}00",
                    "period": "2024", "confidence": 0.95,
                    "source_page": "5", "document_id": f"doc_{i}",
                    "source_document_type": "report",
                },
            )
            for i in range(70)
        ]
        subgraph = Subgraph(nodes=nodes, edges=[])
        trimmed = _trim_for_llm(subgraph)

        # 각 노드에서 confidence, source_page, document_id, source_document_type 제거됨
        for node in trimmed["nodes"]:
            assert "confidence" not in node["properties"]
            assert "source_page" not in node["properties"]
            assert "document_id" not in node["properties"]
            assert "source_document_type" not in node["properties"]
            # LLM-relevant 속성은 보존
            assert "metric_name" in node["properties"]
            assert "value" in node["properties"]


# ── Phase 2: System Prompt 분리 + 14개 규칙 테스트 ──

class TestSystemPrompt:
    """Phase 2: System/User prompt 분리 + 증권 도메인 규칙."""

    def test_build_system_prompt_returns_string(self):
        """_build_system_prompt()가 문자열 반환."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(SAMPLE_SUBGRAPH, SAMPLE_INTENT)
        assert isinstance(prompt, str)
        assert len(prompt) > 100

    def test_system_prompt_contains_subgraph_data(self):
        """시스템 프롬프트에 서브그래프 데이터 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(SAMPLE_SUBGRAPH, SAMPLE_INTENT)
        assert "FUND_Product#1" in prompt or "테스트펀드" in prompt

    def test_system_prompt_contains_anti_hallucination_rules(self):
        """추론·유추 금지 규칙 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(SAMPLE_SUBGRAPH, SAMPLE_INTENT)
        assert "추론" in prompt or "유추" in prompt
        assert "일반적으로" in prompt or "추측" in prompt

    def test_system_prompt_contains_citation_rules(self):
        """출처 태깅 규칙 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(SAMPLE_SUBGRAPH, SAMPLE_INTENT)
        assert "CITE" in prompt

    def test_system_prompt_contains_no_internal_terms_rule(self):
        """내부 용어 금지 규칙 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(SAMPLE_SUBGRAPH, SAMPLE_INTENT)
        assert "서브그래프" in prompt or "내부 용어" in prompt

    def test_system_prompt_contains_data_completeness_rule(self):
        """모든 수치 데이터 포함 규칙."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(SAMPLE_SUBGRAPH, SAMPLE_INTENT)
        assert "수치" in prompt or "빠짐없이" in prompt or "모든" in prompt

    def test_system_prompt_uses_trimmed_subgraph(self):
        """시스템 프롬프트가 _trim_for_llm() 결과를 사용."""
        nodes = [SubgraphNode(
            node_id="N1", node_type="FUND_Fee",
            properties={"rate": "0.5%", "internal_id": "abc123"},
        )]
        subgraph = Subgraph(nodes=nodes, edges=[])
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_system_prompt(subgraph, SAMPLE_INTENT)
        # 트리밍된 결과: rate 있고 internal_id 없어야 함
        assert "0.5%" in prompt
        assert "abc123" not in prompt


class TestGenerateSystemUserSplit:
    """Phase 2: generate()가 system/user 분리 사용."""

    @pytest.mark.asyncio
    async def test_generate_uses_system_parameter(self):
        """Bedrock 호출 시 system 파라미터 사용."""
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {
            "content": [{"text": "답변"}]
        }
        gen = AnswerGenerator(bedrock=mock_bedrock)
        await gen.generate("질문", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        call_args = mock_bedrock.invoke_with_retry.call_args
        body = call_args[0][1]
        assert "system" in body, "Bedrock body must have 'system' parameter"
        assert isinstance(body["system"], str)
        # user message는 쿼리만 포함
        user_msg = body["messages"][0]["content"]
        assert "질문" in user_msg

    @pytest.mark.asyncio
    async def test_generate_uses_4096_max_tokens(self):
        """max_tokens가 4096."""
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {
            "content": [{"text": "답변"}]
        }
        gen = AnswerGenerator(bedrock=mock_bedrock)
        await gen.generate("질문", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        call_args = mock_bedrock.invoke_with_retry.call_args
        body = call_args[0][1]
        assert body["max_tokens"] == 4096


# ── Phase 4: Streaming 테스트 ──

class TestGenerateStream:
    """Phase 4: generate_stream() async generator."""

    @pytest.mark.asyncio
    async def test_generate_stream_yields_chunks(self):
        """generate_stream()이 text chunk를 yield."""
        import asyncio

        mock_bedrock = AsyncMock()
        # invoke_stream_with_retry는 sync iterator를 "body" 키에 반환
        chunks = [
            {"chunk": {"bytes": json.dumps({"type": "content_block_delta", "delta": {"text": "안녕"}}).encode()}},
            {"chunk": {"bytes": json.dumps({"type": "content_block_delta", "delta": {"text": "하세요"}}).encode()}},
            {"chunk": {"bytes": json.dumps({"type": "message_stop"}).encode()}},
        ]
        mock_bedrock.invoke_stream_with_retry.return_value = {"body": chunks}

        gen = AnswerGenerator(bedrock=mock_bedrock)
        collected = []
        async for chunk in gen.generate_stream("질문", SAMPLE_SUBGRAPH, SAMPLE_INTENT):
            collected.append(chunk)

        assert len(collected) == 2
        assert collected[0] == "안녕"
        assert collected[1] == "하세요"

    @pytest.mark.asyncio
    async def test_generate_stream_uses_system_prompt(self):
        """generate_stream()도 system prompt 사용."""
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_stream_with_retry.return_value = {"body": [
            {"chunk": {"bytes": json.dumps({"type": "content_block_delta", "delta": {"text": "ok"}}).encode()}},
        ]}

        gen = AnswerGenerator(bedrock=mock_bedrock)
        async for _ in gen.generate_stream("질문", SAMPLE_SUBGRAPH, SAMPLE_INTENT):
            pass

        call_args = mock_bedrock.invoke_stream_with_retry.call_args
        body = call_args[0][1]
        assert "system" in body
        assert body["max_tokens"] == 4096


# ── 기존 테스트 ──

class TestBuildPrompt:
    """Behavior 3-1: _build_prompt — Self-Citation 프롬프트 조립."""

    def test_prompt_contains_node_data(self):
        """프롬프트에 노드 데이터 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_prompt("수수료 알려줘", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        assert "FUND_Product#1" in prompt
        assert "FUND_Fee#1" in prompt
        assert "테스트펀드" in prompt

    def test_prompt_contains_edge_data(self):
        """프롬프트에 엣지 데이터 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_prompt("수수료 알려줘", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        assert "HAS_CLASS" in prompt
        assert "HAS_FEE" in prompt

    def test_prompt_contains_cite_format_rules(self):
        """프롬프트에 CITE 형식 규칙 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_prompt("수수료 알려줘", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        assert "<<CITE:" in prompt or "CITE" in prompt
        assert "citations" in prompt.lower()

    def test_prompt_contains_json_block_request(self):
        """프롬프트에 JSON citations 블록 요청 포함."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        prompt = gen._build_prompt("수수료 알려줘", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        assert "json" in prompt.lower()


class TestParseResponse:
    """Behavior 3-2: _parse_response — Self-Citation 파싱."""

    def test_inline_cite_tag_parsed_to_source_reference(self):
        """<<CITE:node_id:prop:value>> 태그 → SourceReference 생성."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        response = (
            "테스트펀드의 총보수는 0.5%입니다. <<CITE:FUND_Fee#1:rate:0.5%>>"
        )
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert len(sources) >= 1
        assert any(s.node_id == "FUND_Fee#1" for s in sources)

    def test_json_citations_parsed_to_verified_claims(self):
        """JSON citations 블록 → VerifiedClaim 생성."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        citations = json.dumps({
            "citations": [
                {"claim": "총보수 0.5%", "node_id": "FUND_Fee#1", "property": "rate", "value": "0.5%"},
            ]
        })
        response = f"답변 내용\n```json\n{citations}\n```"
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert len(claims) >= 1
        assert claims[0].claim_text == "총보수 0.5%"
        assert claims[0].verified is True
        assert claims[0].source_node_id == "FUND_Fee#1"

    def test_tags_and_json_removed_from_answer(self):
        """답변 텍스트에서 태그 + JSON 블록 제거."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        citations = json.dumps({"citations": []})
        response = f"답변 텍스트 <<CITE:FUND_Fee#1:rate:0.5%>> 끝.\n```json\n{citations}\n```"
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert "<<CITE" not in answer
        assert "```json" not in answer
        assert "답변 텍스트" in answer

    def test_multiple_cite_tags_deduplication(self):
        """같은 node_id의 CITE 태그 중복 → SourceReference 1건."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        response = (
            "문장1 <<CITE:FUND_Fee#1:rate:0.5%>> "
            "문장2 <<CITE:FUND_Fee#1:fee_type:총보수>>"
        )
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        fee_sources = [s for s in sources if s.node_id == "FUND_Fee#1"]
        assert len(fee_sources) == 1

    def test_cite_tag_with_nonexistent_node_ignored(self):
        """서브그래프에 없는 node_id의 CITE → 무시."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        response = "문장 <<CITE:NONEXISTENT#1:prop:val>>"
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert len(sources) == 0

    def test_unverified_claim_from_json(self):
        """JSON에서 서브그래프에 없는 node_id → verified=False."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        citations = json.dumps({
            "citations": [
                {"claim": "없는 정보", "node_id": "NONEXISTENT#1", "property": "x", "value": "y"},
            ]
        })
        response = f"답변\n```json\n{citations}\n```"
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert len(claims) == 1
        assert claims[0].verified is False
        assert claims[0].source_node_id is None

    def test_streaming_chunk_boundary_cite_parsing(self):
        """TDD피드백 #1: 스트리밍 청크 조합 후 전체 텍스트에서 CITE 파싱."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        # 스트리밍 청크들이 조합된 최종 응답 시뮬레이션
        chunk1 = "테스트펀드의 총보수는 0.5%입니다. <<CIT"
        chunk2 = "E:FUND_Fee#1:rate:0.5%>> 감사합니다."
        # _parse_response는 조합된 전체 텍스트를 받음
        full_response = chunk1 + chunk2
        answer, sources, claims = gen._parse_response(full_response, SAMPLE_SUBGRAPH)

        assert len(sources) >= 1
        assert any(s.node_id == "FUND_Fee#1" for s in sources)


class TestParseResponseJsonFail:
    """Behavior 3-3: JSON 파싱 실패 시 빈 claims."""

    def test_invalid_json_returns_empty_claims(self):
        """잘못된 JSON → claims=[] 반환."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        response = "답변 내용\n```json\n{invalid json\n```"
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert claims == []
        assert "답변 내용" in answer

    def test_no_json_block_returns_empty_claims(self):
        """JSON 블록 없음 → claims=[] 반환."""
        gen = AnswerGenerator(bedrock=AsyncMock())
        response = "답변 내용만 있음"
        answer, sources, claims = gen._parse_response(response, SAMPLE_SUBGRAPH)

        assert claims == []
        assert "답변 내용만 있음" in answer


class TestGenerate:
    """Behavior 3-4: generate() — LLM 호출 + 통합 반환."""

    @pytest.mark.asyncio
    async def test_bedrock_invoke_called_once(self):
        """Bedrock invoke 1회 호출."""
        citations = json.dumps({
            "citations": [
                {"claim": "총보수 0.5%", "node_id": "FUND_Fee#1", "property": "rate", "value": "0.5%"},
            ]
        })
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {
            "content": [{"text": (
                f"테스트펀드의 총보수는 0.5%입니다. <<CITE:FUND_Fee#1:rate:0.5%>>\n"
                f"```json\n{citations}\n```"
            )}]
        }

        gen = AnswerGenerator(bedrock=mock_bedrock)
        answer, sources, claims = await gen.generate(
            "수수료 알려줘", SAMPLE_SUBGRAPH, SAMPLE_INTENT,
        )

        mock_bedrock.invoke_with_retry.assert_called_once()
        assert isinstance(answer, str)
        assert isinstance(sources, list)
        assert isinstance(claims, list)

    @pytest.mark.asyncio
    async def test_generate_returns_3_tuple(self):
        """(answer, sources, claims) 3-tuple 반환."""
        citations = json.dumps({
            "citations": [
                {"claim": "총보수 0.5%", "node_id": "FUND_Fee#1", "property": "rate", "value": "0.5%"},
            ]
        })
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {
            "content": [{"text": (
                f"답변 <<CITE:FUND_Fee#1:rate:0.5%>>\n```json\n{citations}\n```"
            )}]
        }

        gen = AnswerGenerator(bedrock=mock_bedrock)
        result = await gen.generate("수수료", SAMPLE_SUBGRAPH, SAMPLE_INTENT)

        assert len(result) == 3
        answer, sources, claims = result
        assert "<<CITE" not in answer
        assert len(sources) >= 1
        assert len(claims) >= 1

    @pytest.mark.asyncio
    async def test_streaming_invoke_returns_same_result(self):
        """TDD피드백 #1: invoke_model_with_response_stream 방식도 동일 결과."""
        citations = json.dumps({
            "citations": [
                {"claim": "총보수 0.5%", "node_id": "FUND_Fee#1", "property": "rate", "value": "0.5%"},
            ]
        })
        # 스트리밍 응답을 조합한 최종 결과로 invoke_with_retry가 반환
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {
            "content": [{"text": (
                f"테스트펀드 <<CITE:FUND_Fee#1:rate:0.5%>>\n```json\n{citations}\n```"
            )}]
        }

        gen = AnswerGenerator(bedrock=mock_bedrock)
        answer, sources, claims = await gen.generate(
            "수수료", SAMPLE_SUBGRAPH, SAMPLE_INTENT,
        )

        assert len(sources) >= 1
        assert len(claims) >= 1
        assert "<<CITE" not in answer
