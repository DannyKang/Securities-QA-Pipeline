"""Schema Validator — T-Box 기반 5종 Gremlin 쿼리 검증."""

import re

from app.models.tbox import EDGE_DEFINITIONS, EdgeType, NodeType
from app.models.template import SchemaViolation, ValidationResult, ViolationType


class SchemaValidator:
    """Gremlin 쿼리에 대해 5종 T-Box 검증 수행."""

    def __init__(self):
        self._valid_labels: set[str] = {nt.value for nt in NodeType}
        self._edge_defs = EDGE_DEFINITIONS
        self._valid_edge_names: set[str] = {et.value for et in EdgeType}

    def validate(self, gremlin_query: str, agent_namespace: str) -> ValidationResult:
        """5종 검증 규칙 모두 실행."""
        violations: list[SchemaViolation] = []
        violations.extend(self._check_node_labels(gremlin_query))
        violations.extend(self._check_edge_directions(gremlin_query))
        violations.extend(self._check_namespace(gremlin_query, agent_namespace))
        violations.extend(self._check_node_id_format(gremlin_query))
        violations.extend(self._check_step_format(gremlin_query))

        return ValidationResult(
            valid=len(violations) == 0,
            violations=violations,
            validated_query=gremlin_query if not violations else "",
        )

    def _check_node_labels(self, query: str) -> list[SchemaViolation]:
        """R1: hasLabel() 내 라벨이 T-Box NodeType에 정의되었는지 검증."""
        violations: list[SchemaViolation] = []
        # hasLabel('FUND_Product', 'FUND_Class') 패턴에서 라벨 추출
        for match in re.finditer(r"hasLabel\(([^)]+)\)", query):
            labels_str = match.group(1)
            for label_match in re.finditer(r"'([^']+)'", labels_str):
                label = label_match.group(1)
                if label not in self._valid_labels:
                    violations.append(SchemaViolation(
                        violation_type=ViolationType.INVALID_NODE_LABEL,
                        detail=f"'{label}' is not a valid node label",
                        suggestion=f"Use one of the valid T-Box node labels",
                    ))
        return violations

    def _check_edge_directions(self, query: str) -> list[SchemaViolation]:
        """R2: outE/inE/bothE 엣지 타입이 EDGE_DEFINITIONS에 존재하는지 검증."""
        violations: list[SchemaViolation] = []
        # outE('HAS_FEE'), inE('HAS_FEE'), bothE('PEER_OF') 패턴
        for match in re.finditer(r"(?:outE|inE|bothE)\('([^']+)'\)", query):
            edge_name = match.group(1)
            if edge_name not in self._valid_edge_names:
                violations.append(SchemaViolation(
                    violation_type=ViolationType.INVALID_EDGE_DIRECTION,
                    detail=f"'{edge_name}' is not a valid edge type",
                    suggestion=f"Use one of the valid T-Box edge types",
                ))
        return violations

    def _check_namespace(
        self, query: str, agent_namespace: str,
    ) -> list[SchemaViolation]:
        """R3: 에이전트 네임스페이스 격리 위반 검증."""
        violations: list[SchemaViolation] = []
        namespaces = ["FUND_", "CORP_", "MACRO_"]
        other_namespaces = [ns for ns in namespaces if ns != agent_namespace]

        # hasLabel() 내 라벨에서 네임스페이스 확인
        for match in re.finditer(r"hasLabel\(([^)]+)\)", query):
            labels_str = match.group(1)
            for label_match in re.finditer(r"'([^']+)'", labels_str):
                label = label_match.group(1)
                for ns in other_namespaces:
                    if label.startswith(ns):
                        violations.append(SchemaViolation(
                            violation_type=ViolationType.NAMESPACE_VIOLATION,
                            detail=f"'{label}' belongs to {ns} namespace, not {agent_namespace}",
                            suggestion=f"Remove {ns} labels from {agent_namespace} agent query",
                        ))

        # g.V() 내 노드 ID에서 네임스페이스 확인
        for match in re.finditer(r"g\.V\(([^)]+)\)", query):
            ids_str = match.group(1)
            for id_match in re.finditer(r"'([^']+)'", ids_str):
                node_id = id_match.group(1)
                for ns in other_namespaces:
                    if node_id.startswith(ns):
                        violations.append(SchemaViolation(
                            violation_type=ViolationType.NAMESPACE_VIOLATION,
                            detail=f"Node ID '{node_id}' belongs to {ns} namespace, not {agent_namespace}",
                            suggestion=f"Remove {ns} node IDs from {agent_namespace} agent query",
                        ))
        return violations

    def _check_node_id_format(self, query: str) -> list[SchemaViolation]:
        """R4: g.V() 내 노드 ID가 {NodeType}#{suffix} 형식인지 검증."""
        violations: list[SchemaViolation] = []
        # g.V('FUND_Product#1', 'FUND_Product#2') 패턴
        for match in re.finditer(r"g\.V\(([^)]+)\)", query):
            ids_str = match.group(1)
            for id_match in re.finditer(r"'([^']+)'", ids_str):
                node_id = id_match.group(1)
                if not re.match(r"^[A-Z]+_[A-Za-z]+#.+$", node_id):
                    violations.append(SchemaViolation(
                        violation_type=ViolationType.INVALID_NODE_ID_FORMAT,
                        detail=f"'{node_id}' does not match {{NodeType}}#{{suffix}} format",
                        suggestion="Use format like 'FUND_Product#1'",
                    ))
        return violations

    def _check_step_format(self, query: str) -> list[SchemaViolation]:
        """R5: out(), in(), both() 축약형 Step 사용 감지."""
        violations: list[SchemaViolation] = []
        # \.out(, \.in(, \.both( 감지 (outE, inE, bothE 제외)
        for match in re.finditer(r"\.(out|in|both)\(", query):
            step = match.group(1)
            # outE, inE, bothE는 허용 — 앞에 E가 없는 경우만 위반
            start = match.start()
            prefix = query[max(0, start - 1):start + 1]
            # 이미 outE, inE, bothE인지 확인
            if start > 0 and query[start - 1] in ("t", "n", "h"):
                # .outE, .inE, .bothE → check full word
                if step == "out" and query[match.end():match.end() + 1] == "E":
                    continue
                if step == "in" and query[match.end():match.end() + 1] == "E":
                    continue
                if step == "both" and query[match.end():match.end() + 1] == "E":
                    continue
            violations.append(SchemaViolation(
                violation_type=ViolationType.INVALID_STEP_FORMAT,
                detail=f"Shorthand step '{step}(' detected",
                suggestion=f"Use explicit form: {step}E('...').{'inV' if step == 'out' else 'outV' if step == 'in' else 'otherV'}() instead of {step}('...')",
            ))
        return violations
