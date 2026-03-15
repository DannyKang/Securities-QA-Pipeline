"""Behavior 4-1~4-5: Query Generator — format_master_ids, prompt, extract, generate, healing."""

from unittest.mock import AsyncMock, patch

import pytest

from app.core.query_generator import QueryGenerator
from app.core.schema_validator import SchemaValidator
from app.models.intent import Intent, IntentType
from app.models.template import SchemaViolation, ViolationType


class TestFormatMasterIds:
    """Behavior 4-1: format_master_ids — 다중 Entry Node 전처리."""

    def test_single_id(self):
        result = QueryGenerator.format_master_ids(["FUND_Product#1"])
        assert result == "'FUND_Product#1'"

    def test_multiple_ids(self):
        result = QueryGenerator.format_master_ids(["ID1", "ID2", "ID3"])
        assert result == "'ID1', 'ID2', 'ID3'"

    def test_escapes_special_chars(self):
        result = QueryGenerator.format_master_ids(["it's"])
        assert "\\'" in result


class TestBuildPrompt:
    """Behavior 4-2: _build_prompt — T-Box 컨텍스트 + 피드백 프롬프트 조립."""

    def test_prompt_contains_namespace_info(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        prompt = gen._build_prompt(
            "펀드 보수 알려줘", intent, ["FUND_Product#1"], "FUND_",
        )
        assert "FUND_" in prompt
        assert "FUND_Product" in prompt
        assert "HAS_FEE" in prompt

    def test_prompt_contains_step_format_rule(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        prompt = gen._build_prompt(
            "펀드 보수", intent, ["FUND_Product#1"], "FUND_",
        )
        assert "outE" in prompt
        assert "out(" in prompt or "축약" in prompt or "shorthand" in prompt.lower()

    def test_prompt_contains_master_ids(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        prompt = gen._build_prompt(
            "펀드 보수", intent, ["FUND_Product#1", "FUND_Product#2"], "FUND_",
        )
        assert "FUND_Product#1" in prompt
        assert "FUND_Product#2" in prompt

    def test_prompt_includes_violations_feedback(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        violations = [SchemaViolation(
            violation_type=ViolationType.INVALID_NODE_LABEL,
            detail="'BAD_Type' is not valid",
            suggestion="Use FUND_Product instead",
        )]
        prompt = gen._build_prompt(
            "펀드 보수", intent, ["FUND_Product#1"], "FUND_",
            schema_violations=violations,
        )
        assert "BAD_Type" in prompt
        assert "FUND_Product instead" in prompt


class TestExtractGremlin:
    """Behavior 4-3: _extract_gremlin — LLM 응답에서 Gremlin 쿼리 추출."""

    def test_extract_from_code_block(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        response = "Here is the query:\n```gremlin\ng.V('FUND_Product#1').outE('HAS_FEE').inV()\n```"
        result = gen._extract_gremlin(response)
        assert result == "g.V('FUND_Product#1').outE('HAS_FEE').inV()"

    def test_extract_from_plain_code_block(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        response = "```\ng.V('ID#1').outE('HAS_CLASS').inV()\n```"
        result = gen._extract_gremlin(response)
        assert result == "g.V('ID#1').outE('HAS_CLASS').inV()"

    def test_extract_without_code_block(self):
        gen = QueryGenerator(bedrock=AsyncMock())
        response = "g.V('FUND_Product#1').outE('HAS_FEE').inV()"
        result = gen._extract_gremlin(response)
        assert result == "g.V('FUND_Product#1').outE('HAS_FEE').inV()"


class TestGenerate:
    """Behavior 4-4: generate() — LLM 호출 + Gremlin 반환."""

    @pytest.mark.asyncio
    async def test_generate_calls_bedrock(self):
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke.return_value = "```gremlin\ng.V('FUND_Product#1').outE('HAS_FEE').inV()\n```"
        gen = QueryGenerator(bedrock=mock_bedrock)
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        result = await gen.generate(
            "펀드 보수", intent, ["FUND_Product#1"], "FUND_",
        )
        assert "g.V" in result
        mock_bedrock.invoke.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_returns_gremlin_string(self):
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke.return_value = "g.V('ID#1').outE('HAS_FEE').inV()"
        gen = QueryGenerator(bedrock=mock_bedrock)
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        result = await gen.generate(
            "펀드 보수", intent, ["ID#1"], "FUND_",
        )
        assert isinstance(result, str)
        assert "g.V" in result


class TestGenerateWithHealing:
    """Behavior 4-5: generate_with_healing() — Self-Healing Retry (max 2회)."""

    @pytest.mark.asyncio
    async def test_first_attempt_passes(self):
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke.return_value = (
            "g.V('FUND_Product#1').outE('HAS_FEE').inV().path().by(elementMap())"
        )
        gen = QueryGenerator(bedrock=mock_bedrock)
        validator = SchemaValidator()
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        query, source = await gen.generate_with_healing(
            "펀드 보수", intent, ["FUND_Product#1"], "FUND_", validator,
        )
        assert source == "dynamic_validated"
        assert "g.V" in query
        assert mock_bedrock.invoke.call_count == 1

    @pytest.mark.asyncio
    async def test_first_fail_second_pass(self):
        mock_bedrock = AsyncMock()
        # 1차: 축약형 out() 사용 → 위반
        # 2차: 올바른 쿼리
        mock_bedrock.invoke.side_effect = [
            "g.V('FUND_Product#1').out('HAS_FEE')",
            "g.V('FUND_Product#1').outE('HAS_FEE').inV().path().by(elementMap())",
        ]
        gen = QueryGenerator(bedrock=mock_bedrock)
        validator = SchemaValidator()
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        query, source = await gen.generate_with_healing(
            "펀드 보수", intent, ["FUND_Product#1"], "FUND_", validator,
        )
        assert source == "dynamic_validated"
        assert mock_bedrock.invoke.call_count == 2

    @pytest.mark.asyncio
    async def test_both_attempts_fail(self):
        mock_bedrock = AsyncMock()
        # 2회 모두 축약형 → 위반
        mock_bedrock.invoke.return_value = "g.V('FUND_Product#1').out('HAS_FEE')"
        gen = QueryGenerator(bedrock=mock_bedrock)
        validator = SchemaValidator()
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        query, source = await gen.generate_with_healing(
            "펀드 보수", intent, ["FUND_Product#1"], "FUND_", validator,
        )
        assert source == "dynamic_unvalidated"
        assert mock_bedrock.invoke.call_count == 2
