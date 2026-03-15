"""Behavior 1-3: Response 모델 — StageEvent, SourceReference, OrchestratorResult 검증."""

from app.models.response import OrchestratorResult, SourceReference, StageEvent
from app.models.traversal import Subgraph, SubgraphNode, TraversalEvent


class TestStageEvent:
    """StageEvent 생성 및 defaults 검증."""

    def test_create_stage_event(self):
        ev = StageEvent(stage="security", status="pass")
        assert ev.stage == "security"
        assert ev.status == "pass"

    def test_default_ms_and_detail(self):
        ev = StageEvent(stage="intent", status="start")
        assert ev.ms == 0
        assert ev.detail == ""

    def test_with_ms_and_detail(self):
        ev = StageEvent(stage="search", status="fail", ms=120, detail="timeout")
        assert ev.ms == 120
        assert ev.detail == "timeout"


class TestSourceReference:
    """SourceReference 생성 검증."""

    def test_create_source_reference(self):
        ref = SourceReference(
            node_id="FUND_Fee#1_001",
            node_type="FUND_Fee",
            text="총보수: 연 1.2%",
        )
        assert ref.node_id == "FUND_Fee#1_001"
        assert ref.node_type == "FUND_Fee"
        assert ref.text == "총보수: 연 1.2%"

    def test_default_page_and_confidence(self):
        ref = SourceReference(node_id="n1", node_type="t1", text="t")
        assert ref.page == ""
        assert ref.confidence == 0.0

    def test_with_page_and_confidence(self):
        ref = SourceReference(
            node_id="n1", node_type="t1", text="t",
            page="p.15", confidence=0.95,
        )
        assert ref.page == "p.15"
        assert ref.confidence == 0.95


class TestOrchestratorResult:
    """OrchestratorResult 생성 및 defaults 검증."""

    def test_create_minimal_result(self):
        result = OrchestratorResult(
            answer="미래에셋인디아인프라 펀드의 총보수는 연 1.2%입니다.",
            subgraph=Subgraph(),
        )
        assert "총보수" in result.answer
        assert result.subgraph.nodes == []
        assert result.sources == []
        assert result.stage_events == []
        assert result.traversal_events == []
        assert result.agents_used == []
        assert result.topo_faithfulness == 0.0

    def test_full_result(self):
        nodes = [SubgraphNode(node_id="FUND_Fee#1", node_type="FUND_Fee")]
        sg = Subgraph(nodes=nodes)
        sources = [SourceReference(node_id="FUND_Fee#1", node_type="FUND_Fee", text="총보수")]
        stages = [StageEvent(stage="security", status="pass", ms=5)]
        events = [TraversalEvent(timestamp=1.0, agent_type="fund", event_type="query_end", duration_ms=200)]

        result = OrchestratorResult(
            answer="답변입니다.",
            sources=sources,
            subgraph=sg,
            stage_events=stages,
            traversal_events=events,
            agents_used=["fund"],
            topo_faithfulness=0.85,
        )
        assert len(result.sources) == 1
        assert len(result.stage_events) == 1
        assert len(result.traversal_events) == 1
        assert result.agents_used == ["fund"]
        assert result.topo_faithfulness == 0.85
