# QA Pipeline 요구사항 SPEC - 04. Acceptance Criteria

## 20. Backend Acceptance Criteria

### AC-B01: 앱 시작 및 종료
- [x] 앱 시작 시 모든 외부 서비스 클라이언트(RDB, Graph DB, Vector DB, LLM, Embedding)가 초기화된다
- [x] Strands Agent 도구 팩토리가 @tool 데코레이터로 올바르게 구성된다
- [x] 파이프라인을 구성하는 모든 컴포넌트가 조립되어 요청을 처리할 준비가 된다
- [x] 헬스체크 엔드포인트가 정상 응답을 반환한다
- [x] 앱 종료 시 모든 DB 연결(RDB, Neptune)이 정상 해제된다

### AC-B02: 설정 관리
- [x] 모든 설정값(RDB/Neptune/OpenSearch 엔드포인트, 모델 ID, 임계값 등)이 환경 변수로 주입 가능하다
- [x] 환경 변수가 없을 때 합리적인 기본값이 사용된다

### AC-B03: 보안 필터 (Stage 0)
- [x] 빈 입력, 과도하게 긴 입력이 차단된다
- [x] OpenCypher Injection 패턴이 탐지되어 차단된다 (예: DETACH DELETE, CREATE, MERGE 등)
- [x] SQL Injection 패턴이 탐지되어 차단된다 (RDB 접근이 있으므로 필수)
- [x] 일반 한국어 증권 질의가 오탐 없이 통과한다 (문맥 기반 판단)
- [x] Prompt Injection 패턴이 탐지되어 차단된다
- [x] 차단 시 고정 안내 메시지가 반환되고, 이후 파이프라인이 실행되지 않는다
- [x] evidence에 검사 항목, 결과, 사유가 포함된다

### AC-B04: 용어 확장 (Stage 1)
- [x] 증권 약어가 정식 명칭으로 확장된다 (예: ETF -> 상장지수펀드)
- [x] 동의어가 수집되어 검색용 텍스트에 포함된다
- [x] 용어 사전을 외부 설정 파일(glossary.json)로 관리할 수 있고, 추가/수정이 가능하다
- [x] 확장된 텍스트가 원본의 3배를 넘지 않는다

### AC-B05: 임베딩 생성 (Stage 2)
- [x] 질의 텍스트가 벡터로 변환된다
- [x] 동일 텍스트에 대해 캐시가 적용되어 중복 호출이 방지된다
- [x] 임베딩 모델이 설정으로 교체 가능하다

### AC-B06: 의도 분류 + 데이터소스 라우팅 (Stage 3)
- [x] 질의 의도가 정확히 분류된다
- [x] 키워드 매칭으로 대부분의 질의를 빠르게 분류한다
- [x] 모호한 질의에 대해 우선순위 규칙으로 해소한다
- [ ] 크로스 도메인 질의가 올바르게 감지된다
- [x] 키워드 분류 실패 시 LLM 폴백이 동작한다
- [x] 상품명, 기업명, 지표명이 정확히 추출된다 (한국어 조사 제거 포함)
- [x] 모든 분류 실패 시 기본 의도로 안전하게 폴백한다
- [x] **의도에 따라 올바른 데이터소스 라우팅이 결정된다**:
  - [x] 수수료/수익률/기준가 등 팩트 질의 -> RDB_ONLY 또는 RDB_FIRST
  - [x] 문서 분석 질의 -> GRAPH 또는 HYBRID
  - [x] 탐색/유사 질의 -> VECTOR 또는 HYBRID
- [x] 검색 계획(Retrieval Plan)이 출력에 포함된다
- [x] evidence에 매칭 키워드, 추출 엔티티, 라우팅 사유가 포함된다

### AC-B07: 다중 소스 검색 (Stage 4)
- [x] 검색 계획에 따라 해당 소스만 조회된다 (불필요한 소스는 호출하지 않는다)
- [x] RDB 검색: 추출 엔티티로 정형 마스터 데이터가 조회된다
- [x] Keyword 검색: Nori 기반 BM25 검색이 수행되고 불용어가 필터링된다
- [x] Vector 검색: kNN 유사도 검색이 Chunk 임베딩 대상으로 수행된다
- [x] Graph 탐색: Lexical Graph 구조(Source->Chunk->Entity)에 맞는 OpenCypher 탐색이 수행된다
- [x] 각 소스별 결과가 구분되어 반환된다

### AC-B08: 결과 통합 및 재순위화 (Stage 5)
- [x] RDB 데이터가 최우선으로 컨텍스트에 포함된다
- [x] RDB 값과 Graph/Vector 값이 충돌 시 RDB 값이 채택된다
- [x] HYBRID 검색 시 Keyword + Vector 결과가 RRF 등으로 합산된다
- [x] 재순위화가 적용되어 상위 K개 결과가 선정된다
- [x] 동일 Chunk/Entity의 중복이 제거된다

### AC-B09: 도메인 에이전트 (Stage 6)
- [x] AWS Strands Agents SDK(strands-agents >= 1.0)로 에이전트가 구현되어 있다
- [x] 에이전트가 도구(query_rdb, traverse_graph, search_vectors, search_keywords)를 LLM 기반으로 자율 선택하여 사용한다
- [x] 의도에 맞는 올바른 도메인 에이전트(ETF)가 라우팅된다
- [ ] 크로스 도메인 의도에서 복수 에이전트가 실행되고 결과가 공유된다 (향후 펀드/채권 에이전트 추가 시)
- [x] Lexical Graph 구조에 맞는 탐색이 수행된다 (Entity 중심)
- [x] 사전 정의된 OpenCypher 템플릿이 정확히 실행된다
- [ ] 동적 생성 쿼리가 스키마 검증을 통과하고, 위반 시 자동 수정이 시도된다
- [x] 에이전트 에러 시 부분 결과가 반환되고, 예외가 전파되지 않는다
- [x] 도구 팩토리가 closure로 클라이언트를 주입하고 ResultCollector로 결과를 수집한다
- [x] 에이전트가 도구 체이닝을 수행한다 (예: graph → RDB 연쇄 호출)
- [x] 실행된 OpenCypher 쿼리가 executed_queries로 추적된다

### AC-B10: 컨텍스트 정제 (Stage 7)
- [x] 복수 에이전트 결과 + RDB 데이터 + 검색 결과가 하나로 병합되고 중복이 제거된다
- [x] RDB 값과 다른 소스의 값이 충돌 시 RDB 값이 최종 채택된다
- [x] 의도별 컨텍스트 크기 상한에 따라 관련성 기반 정제가 수행된다
- [x] RDB 마스터 데이터는 정제에서 제거되지 않는다 (항상 유지)
- [x] 한국어 조사가 키워드 매칭에서 올바르게 처리된다
- [x] 양쪽 끝점이 모두 남아있는 엣지만 유지된다

### AC-B11: 답변 생성 (Stage 8)
- [x] LLM이 컨텍스트 데이터(RDB + 그래프)에 근거한 한국어 답변을 생성한다
- [x] RDB 데이터가 있는 경우 해당 수치/팩트가 정확히 인용된다 (Source of Truth)
- [x] 답변에 출처 인용이 포함된다 (데이터 소스 구분: RDB/Graph/Vector)
- [x] 답변이 토큰 단위로 스트리밍 전달된다
- [x] 불필요한 속성이 필터링되고 긴 값이 적절히 잘라진다
- [x] LLM 호출 실패 시 안내 메시지가 반환된다

### AC-B12: 답변 검증 (Stage 9)
- [x] 다계층 검증(데이터 소스 신뢰도, 주장 커버리지, 수치 정합성)이 수행된다
- [x] RDB 기반 답변은 가장 높은 신뢰도를 받는다
- [x] RDB 수치와 답변 내 수치가 불일치하면 검증 실패로 판정된다
- [x] 최종 점수와 신뢰 등급(High/Medium/Low)이 산출된다
- [x] 검증 실패(에러) 시에도 답변은 반환되고, 검증 상태가 "skipped"로 표시된다

### AC-B13: 스트리밍 응답
- [x] SSE 형식으로 파이프라인 이벤트가 실시간 전달된다
- [x] 사전 처리 단계 이벤트 -> 에이전트 이벤트 -> 답변 토큰 -> 완료 이벤트 순서가 유지된다
- [x] 완료 이벤트에 서브그래프, 출처, 검증 결과, 사용된 데이터 소스 정보가 포함된다
- [x] 완료 이벤트에 stage_events(evidence 포함)와 executed_queries가 포함된다
- [x] 각 stage 이벤트에 evidence dict가 포함된다

### AC-B14: 외부 서비스 클라이언트
- [x] RDB 클라이언트: 커넥션 풀 관리, Prepared Statement로 SQL Injection 방지
- [x] Neptune 클라이언트: OpenCypher 쿼리 실행, IAM 인증, 타임아웃 30초
- [x] OpenSearch 클라이언트: Nori BM25 + kNN 검색 + RRF 합산
- [x] Bedrock 클라이언트: 지수 백오프 재시도, 일반/스트리밍 호출 지원
- [x] 임베딩 클라이언트: 벡터 변환 + LRU 캐시

---

## 21. Frontend Acceptance Criteria

### AC-F01: 레이아웃
- [x] 좌우 분할 레이아웃 (45% 채팅 / 55% 그래프)이 올바르게 표시된다
- [x] 작은 화면에서 우측 패널이 숨겨진다
- [ ] 앱 전체에 에러 경계가 적용되어 렌더링 에러 시 안내와 재시도가 가능하다

### AC-F02: 상태 관리
- [x] 새 질의 전송 시 파이프라인/쿼리 데이터가 초기화된다
- [x] 모든 컴포넌트에서 전역 상태(AppContext)에 접근할 수 있다

### AC-F03: 채팅
- [x] 질의 전송 후 답변이 토큰 단위로 실시간 스트리밍 표시된다
- [x] 시나리오 선택 시 해당 질의가 자동 전송된다
- [x] 새 메시지에 자동 스크롤된다
- [x] 답변에 Markdown 렌더링이 올바르게 적용된다 (표, 목록, 코드 등)
- [x] 환각 검증 결과가 색상 배지로 표시된다

### AC-F04: 출처 추적
- [x] 출처 목록이 펼침/접힘 가능하다
- [x] 각 출처에 데이터 소스(RDB/Graph/Vector) 배지가 표시된다
- [x] RDB 출처는 "마스터 데이터"로 별도 구분된다
- [ ] 인용 클릭 시 해당 출처가 하이라이트되고 자동 스크롤된다
- [ ] 하이라이트가 3초 후 자동 해제된다

### AC-F05: 그래프 시각화
- [x] 서브그래프가 Cytoscape.js로 올바르게 렌더링된다
- [x] Neptune Lexical Graph 노드(__Entity__, __Chunk__, __Source__ 등)가 시각적으로 구분된다
- [x] 노드 라벨이 value → name → content → class → labels 순서로 표시된다
- [x] `__` 접두/접미사가 제거된 사용자 친화적 라벨이 표시된다
- [ ] Bridge 엣지가 점선으로 구분된다
- [x] 줌/패닝이 동작한다
- [x] 서브그래프 변경 시 그래프가 새로 렌더링된다

### AC-F06: 그래프 애니메이션
- [ ] 중심 노드 -> BFS 확장 -> 나머지 순서로 노드/엣지가 순차 등장한다
- [ ] 재생/일시정지/다음단계/초기화 제어가 동작한다
- [ ] 속도 조절(0.5x, 1x, 2x)이 적용된다
- [ ] 각 이벤트 타입별 시각 효과(glow, shake, highlight, merge-fade)가 올바르게 적용된다

### AC-F07: 파이프라인 탐색기
- [x] 10개 단계 배지가 올바른 순서로 표시된다
- [x] 상태별 색상(회색/초록/파란/빨강)이 올바르게 적용된다
- [x] 완료/차단 단계에 소요시간이 표시된다
- [x] 단계 클릭 시 evidence 기반 상세 정보가 하단에 표시된다
- [x] **각 단계에서 구조화된 evidence 데이터가 단계별 전용 컴포넌트로 렌더링된다**
- [x] **Intent+Routing 단계에서 데이터소스 라우팅 결정, 매칭 키워드, 추출 엔티티가 표시된다**
- [x] **Multi-Search 단계에서 소스별(RDB/Keyword/Vector/Graph) 검색 결과가 구분 표시된다**
- [x] **Fusion 단계에서 RDB 우선 처리 현황과 재순위화 전략이 표시된다**
- [x] **Agent 단계에서 Strands Agent가 사용한 도구 목록, 도구 호출 상세, 실행 쿼리가 표시된다**
- [x] **Verify 단계에서 3개 하위 점수가 프로그레스 바로 시각화된다**

### AC-F08: 쿼리 뷰어
- [x] Agent가 실행한 OpenCypher 쿼리 목록이 표시된다
- [x] 쿼리가 번호가 매겨진 카드 형태로 표시된다
- [x] OpenCypher 키워드(MATCH/WHERE/RETURN/LIMIT)가 줄바꿈으로 포맷팅된다

### AC-F09: Backend 브릿지
- [x] Backend SSE 이벤트가 프론트엔드에서 직접 파싱되어 처리된다
- [x] stage 이벤트의 evidence 필드가 올바르게 전달된다
- [x] done 이벤트의 executed_queries가 올바르게 전달된다
- [x] Backend 연결 실패 시 에러 메시지가 표시된다

---

## 22. Integration Acceptance Criteria

### AC-I01: End-to-End 흐름
- [x] 사용자가 질문을 입력하면 Backend에서 10단계 파이프라인이 실행된다
- [x] 파이프라인 진행 상황이 Pipeline Explorer에 evidence와 함께 실시간 표시된다
- [x] 답변이 채팅 버블에 스트리밍 표시된다
- [x] 서브그래프가 그래프 패널에 시각화된다
- [x] 실행된 쿼리가 Queries 탭에 표시된다

### AC-I02: RDB Source of Truth
- [x] 수수료/수익률 같은 팩트 질의에서 RDB 데이터가 정확하게 답변에 반영된다
- [x] RDB 데이터와 문서 데이터가 충돌 시 RDB 값이 우선한다
- [x] RDB_ONLY 라우팅 시 불필요한 Graph/Vector 호출이 발생하지 않는다

### AC-I03: 데이터소스 라우팅
- [x] "이 펀드 수수료 얼마?" -> RDB_ONLY 라우팅 -> RDB에서 직접 답변
- [x] "운용전략 분석해줘" -> GRAPH 또는 HYBRID 라우팅 -> Lexical Graph 탐색 + 답변
- [ ] "비슷한 상품 추천해줘" -> VECTOR 라우팅 -> 유사도 검색 결과 기반 답변
- [x] 복합 질의 -> HYBRID 라우팅 -> 복수 소스 검색 + Rerank + 답변

### AC-I04: Strands Agent 자율 도구 선택
- [x] "TIGER 미국S&P500 수수료" → 에이전트가 query_rdb를 자율 선택하여 수수료 정보 반환
- [x] "커버드콜 ETF 투자전략" → 에이전트가 traverse_graph + search_vectors + query_rdb를 체이닝
- [x] 에이전트가 그래프에서 발견한 상품명으로 RDB 추가 조회를 자율 수행

### AC-I05: 보안 차단
- [x] OpenCypher Injection 질의가 즉시 차단되고 안내 메시지가 표시된다
- [x] SQL Injection 질의가 즉시 차단된다
- [x] Pipeline Explorer에서 Security 단계가 "blocked" 상태로 표시된다
- [x] 차단된 질의에 대해 그래프 데이터가 반환되지 않는다

### AC-I06: 스트리밍 체험
- [x] 파이프라인 단계 이벤트가 실시간으로 나타난다
- [x] 답변 텍스트가 점진적으로 표시된다
- [x] 그래프와 애니메이션이 답변 완료 후 표시된다

### AC-I07: 에러 복원
- [x] 에이전트 에러 시 부분 결과가 반환된다
- [x] 답변 생성 실패 시 안내 메시지가 표시된다
- [x] 검증 실패 시 "skipped"로 표시되되 답변은 정상 표시된다
- [x] Backend 연결 불가 시 Frontend에서 에러 메시지가 표시된다

---

## 23. 테스트 Acceptance Criteria

### AC-T01: Backend 단위 테스트
- [ ] 각 파이프라인 Stage(0~9)에 대한 단위 테스트가 존재한다
- [ ] 외부 서비스(LLM, RDB, Neptune, OpenSearch)는 Mock으로 대체하여 독립적으로 테스트한다
- [ ] 정상 경로와 에러 경로 모두 테스트한다
- [ ] **데이터소스 라우팅 로직에 대한 테스트**: 각 의도 유형별로 올바른 라우팅이 결정되는지 검증한다
- [ ] **RDB 우선 처리 테스트**: RDB 값과 Graph/Vector 값이 충돌 시 RDB가 우선하는지 검증한다

### AC-T02: Frontend 단위 테스트
- [ ] 주요 컴포넌트(채팅, 그래프, 시나리오)에 대한 테스트가 존재한다
- [ ] API 호출은 MSW(Mock Service Worker) 등으로 Mock한다
- [ ] 상태 변경(사용자 전환, 시나리오 선택 등)에 대한 테스트가 존재한다

### AC-T03: 평가 시나리오
- [ ] 평가 시나리오가 정의되어 있다
- [ ] 각 시나리오에서 의도 분류, 데이터소스 라우팅, 검색, 답변 정확도를 검증한다
- [ ] **RDB vs Graph 충돌 시나리오가 포함되어 RDB 우선을 검증한다**
- [ ] 전체 정확도 90% 이상을 달성한다

---

## 24. 배포 Acceptance Criteria

### AC-D01: 컨테이너 빌드
- [ ] Backend를 Docker 이미지로 빌드할 수 있다
- [ ] Frontend를 Docker 이미지로 빌드할 수 있다

### AC-D02: 로컬 개발 환경
- [x] Backend를 로컬에서 기동할 수 있다 (포트 8000, Python 3.11)
- [x] Frontend를 로컬에서 기동할 수 있다 (포트 3000)
- [x] 브라우저에서 http://localhost:3000 접속 시 정상 동작한다

### AC-D03: 환경 설정
- [x] Backend의 모든 설정(RDB/Neptune/OpenSearch 엔드포인트, Bedrock 모델 ID 등)이 환경 변수로 주입 가능하다
- [x] Frontend의 Backend URL이 환경 변수로 설정 가능하다
