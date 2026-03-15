"""TDD tests for models/intent.py — IntentType, Entity, Intent, domain mappings."""

import pytest


class TestIntentTypeEnum:
    """Behavior 1-1: IntentType enum — 20종 의도 타입 정의."""

    def test_intent_type_has_20_members(self):
        from app.models.intent import IntentType
        assert len(IntentType) == 21

    def test_fund_domain_has_7_intents(self):
        from app.models.intent import IntentType
        fund = [i for i in IntentType if i.value.startswith("fund_")]
        assert len(fund) == 7

    def test_corp_domain_has_5_intents(self):
        from app.models.intent import IntentType
        corp = [i for i in IntentType if i.value.startswith("corp_")]
        assert len(corp) == 5

    def test_macro_domain_has_5_intents(self):
        from app.models.intent import IntentType
        macro = [i for i in IntentType if i.value.startswith("macro_")]
        assert len(macro) == 5

    def test_cross_domain_has_3_intents(self):
        from app.models.intent import IntentType
        cross = [i for i in IntentType if i.value.startswith("cross_")]
        assert len(cross) == 3

    def test_intent_domain_map_covers_all_intents(self):
        from app.models.intent import INTENT_DOMAIN_MAP, IntentType
        assert set(INTENT_DOMAIN_MAP.keys()) == set(IntentType)

    def test_cross_domain_intents_have_two_domains(self):
        from app.models.intent import INTENT_DOMAIN_MAP, IntentType
        for intent in [IntentType.CROSS_FUND_MACRO, IntentType.CROSS_CORP_MACRO,
                       IntentType.CROSS_FUND_CORP]:
            assert len(INTENT_DOMAIN_MAP[intent]) == 2

    def test_domain_node_types_has_three_domains(self):
        from app.models.intent import DOMAIN_NODE_TYPES
        assert set(DOMAIN_NODE_TYPES.keys()) == {"FUND_", "CORP_", "MACRO_"}

    def test_domain_node_types_fund_includes_product(self):
        from app.models.intent import DOMAIN_NODE_TYPES
        assert "FUND_Product" in DOMAIN_NODE_TYPES["FUND_"]

    def test_domain_node_types_corp_includes_company(self):
        from app.models.intent import DOMAIN_NODE_TYPES
        assert "CORP_Company" in DOMAIN_NODE_TYPES["CORP_"]

    def test_domain_node_types_macro_includes_indicator(self):
        from app.models.intent import DOMAIN_NODE_TYPES
        assert "MACRO_Indicator" in DOMAIN_NODE_TYPES["MACRO_"]


class TestEntityModel:
    """Behavior 1-2: Entity / Intent 모델 Pydantic validation."""

    def test_entity_creation_with_fund_name(self):
        from app.models.intent import Entity, EntityType
        e = Entity(name="미래에셋인디아인프라", type=EntityType.FUND_NAME,
                   value="미래에셋인디아인프라")
        assert e.type == EntityType.FUND_NAME
        assert e.confidence == 1.0  # default

    def test_entity_type_enum_has_three_types(self):
        from app.models.intent import EntityType
        assert len(EntityType) == 3

    def test_intent_creation(self):
        from app.models.intent import Intent, IntentType
        intent = Intent(
            type=IntentType.FUND_FEE,
            confidence=0.9,
            domains=["FUND_"],
            entities=[],
        )
        assert intent.type == IntentType.FUND_FEE
        assert intent.is_cross_domain is False
        assert intent.complexity == "simple"

    def test_intent_cross_domain_flag(self):
        from app.models.intent import Intent, IntentType
        intent = Intent(
            type=IntentType.CROSS_FUND_MACRO,
            confidence=0.85,
            domains=["FUND_", "MACRO_"],
            entities=[],
            is_cross_domain=True,
        )
        assert intent.is_cross_domain is True
