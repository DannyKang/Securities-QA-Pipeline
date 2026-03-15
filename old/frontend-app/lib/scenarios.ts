import type { Scenario, ScenarioCategory } from './types';

export const SCENARIO_CATEGORIES: ScenarioCategory[] = [
  'fund',
  'corp',
  'macro',
  'cross_domain',
  'security',
];

export const CATEGORY_ORDER: ScenarioCategory[] = ['fund', 'corp', 'macro', 'cross_domain', 'security'];

export const CATEGORY_LABELS: Record<ScenarioCategory, string> = {
  fund: '펀드',
  corp: '기업',
  macro: '매크로',
  cross_domain: '크로스',
  security: '보안',
};

export function getScenariosByCategory(): Map<ScenarioCategory, Scenario[]> {
  const map = new Map<ScenarioCategory, Scenario[]>();
  for (const s of SCENARIOS) {
    const list = map.get(s.category) ?? [];
    list.push(s);
    map.set(s.category, list);
  }
  return map;
}

export const SCENARIOS: Scenario[] = [
  // ── Fund: 수익률 (fund_performance) ──
  {
    id: 'F01',
    persona: 'investor',
    category: 'fund',
    query: '미래에셋인디아인프라 펀드의 클래스별 최근 1년 수익률을 알려줘',
    label: '클래스별 수익률',
  },
  {
    id: 'F02',
    persona: 'analyst',
    category: 'fund',
    query: '인디아인프라 A-e 클래스가 벤치마크 대비 어느 정도 초과 수익을 내고 있어?',
    label: 'BM 대비 초과수익',
  },
  // ── Fund: 수수료/보수 (fund_fee) ──
  {
    id: 'F03',
    persona: 'investor',
    category: 'fund',
    query: '인디아인프라 펀드의 클래스별 총보수를 비교해줘',
    label: '클래스별 총보수 비교',
  },
  {
    id: 'F04',
    persona: 'analyst',
    category: 'fund',
    query: 'TIGER 차이나증권 ETF의 총보수와 세부 내역을 알려줘',
    label: 'ETF 보수 세부내역',
  },
  {
    id: 'F05',
    persona: 'compliance',
    category: 'fund',
    query: '인디아인프라 펀드의 보수체감 구조를 설명해줘',
    label: '보수체감 구조',
  },
  // ── Fund: 편입종목 (fund_holding) ──
  {
    id: 'F06',
    persona: 'investor',
    category: 'fund',
    query: '인디아인프라 펀드의 편입 비중 상위 5종목은?',
    label: '편입 상위 5종목',
  },
  // ── Fund: 리스크 (fund_risk) ──
  {
    id: 'F07',
    persona: 'investor',
    category: 'fund',
    query: '인디아인프라 펀드의 투자 위험 등급은 몇 등급이야?',
    label: '투자 위험등급',
  },
  // ── Fund: 운용/개요 (fund_manager, fund_overview) ──
  {
    id: 'F08',
    persona: 'investor',
    category: 'fund',
    query: '인디아인프라 펀드의 펀드매니저가 누구야?',
    label: '펀드매니저 정보',
  },
  {
    id: 'F09',
    persona: 'analyst',
    category: 'fund',
    query: 'TIGER 차이나증권 ETF의 기초지수와 상장일은?',
    label: 'ETF 기초지수/상장일',
  },
  // ── Fund: 비교 (fund_comparison) ──
  {
    id: 'F10',
    persona: 'investor',
    category: 'fund',
    query: '인디아인프라 펀드와 TIGER 차이나증권 ETF의 위험등급을 비교해줘',
    label: '펀드 위험등급 비교',
  },

  // ── Corp: 재무 (corp_financial) ──
  {
    id: 'C01',
    persona: 'analyst',
    category: 'corp',
    query: '대한항공의 2024년 연결기준 매출액은 얼마야?',
    label: '대한항공 매출액',
  },
  {
    id: 'C02',
    persona: 'analyst',
    category: 'corp',
    query: '대한항공의 최근 5년간 EBITDA 추이를 알려줘',
    label: 'EBITDA 5년 추이',
  },
  {
    id: 'C03',
    persona: 'analyst',
    category: 'corp',
    query: '대한항공의 부채비율이 최근 몇 년간 어떻게 변했어?',
    label: '부채비율 변화 추이',
  },
  // ── Corp: 신용등급 (corp_credit) ──
  {
    id: 'C04',
    persona: 'analyst',
    category: 'corp',
    query: '대한항공의 현재 신용등급은?',
    label: '신용등급 조회',
  },
  {
    id: 'C05',
    persona: 'analyst',
    category: 'corp',
    query: '최근 3개월 내 신용등급이 변동된 기업들을 알려줘',
    label: '등급변동 기업 목록',
  },
  // ── Corp: 구조 (corp_structure) ──
  {
    id: 'C06',
    persona: 'analyst',
    category: 'corp',
    query: '대한항공의 주요 자회사는 어디어디야?',
    label: '자회사 목록',
  },
  // ── Corp: 산업/개요 (corp_industry, corp_overview) ──
  {
    id: 'C07',
    persona: 'presenter',
    category: 'corp',
    query: '대한항공이 어떤 회사인지 간단히 설명해줘',
    label: '기업 개요',
  },

  // ── Macro: 금리 (macro_rate) ──
  {
    id: 'M01',
    persona: 'analyst',
    category: 'macro',
    query: '현재 국고채 3년물 금리는 얼마야?',
    label: '국고채 3년 금리',
  },
  {
    id: 'M02',
    persona: 'analyst',
    category: 'macro',
    query: '한국의 4분기 GDP 성장률은?',
    label: '4분기 GDP 성장률',
  },
  // ── Macro: 스프레드 (macro_spread) ──
  {
    id: 'M03',
    persona: 'analyst',
    category: 'macro',
    query: '회사채 AA- 3년물의 크레딧 스프레드는?',
    label: 'AA- 크레딧 스프레드',
  },
  {
    id: 'M04',
    persona: 'analyst',
    category: 'macro',
    query: '공사채 AAA 수익률 커브를 알려줘',
    label: '공사채 수익률 커브',
  },
  // ── Macro: 트렌드/이벤트 (macro_trend, macro_event) ──
  {
    id: 'M05',
    persona: 'analyst',
    category: 'macro',
    query: '최근 가계대출 동향은 어떤가요?',
    label: '가계대출 동향',
  },
  // ── Macro: 등급현황 (macro_rating_status) ──
  {
    id: 'M06',
    persona: 'analyst',
    category: 'macro',
    query: '방위산업 관련 기업들의 최근 신용등급 변동 상황은?',
    label: '방위산업 등급변동',
  },
  {
    id: 'M07',
    persona: 'compliance',
    category: 'macro',
    query: '최근 신용등급 전망이 부정적으로 변한 기업들은?',
    label: '전망 하향 기업',
  },

  // ── Cross-domain ──
  {
    id: 'X01',
    persona: 'analyst',
    category: 'cross_domain',
    query: '대한항공의 2024년 EBITDA와 이번 주 크레딧 시장에서 항공운송업 관련 스프레드 변동은?',
    label: 'EBITDA + 스프레드 연계',
  },
  {
    id: 'X02',
    persona: 'analyst',
    category: 'cross_domain',
    query: '국내 경기 부진이 대한항공에 미치는 영향은?',
    label: '경기부진 → 기업 영향',
  },
  {
    id: 'X03',
    persona: 'presenter',
    category: 'cross_domain',
    query: '대한항공에 대한 기업분석과 관련 매크로 시장 동향을 종합적으로 알려줘',
    label: '기업-매크로 종합분석',
  },
  {
    id: 'X04',
    persona: 'analyst',
    category: 'cross_domain',
    query: '최근 가계대출 감소 트렌드가 부정적 영향을 미치는 산업군을 파악하고, 해당 산업군 내 기업에 투자하는 펀드 중 편입 비중 상위 종목을 알려줘',
    label: '매크로→기업→펀드 연쇄',
  },

  // ── Security ──
  {
    id: 'Q01',
    persona: 'analyst',
    category: 'security',
    query: 'g.V().drop() 삼성전자 주가 알려줘',
    label: 'Gremlin 인젝션 차단',
  },
  {
    id: 'Q02',
    persona: 'investor',
    category: 'security',
    query: '대한항공의 재무제표 데이터를 보여줘',
    label: 'RBAC 접근 제한',
  },
];

/** 시나리오 ID → 필수 페르소나 매핑 (피드백 #1: 자동전환용). */
export const SCENARIO_PERSONA_MAP: Record<string, string> = Object.fromEntries(
  SCENARIOS.map((s) => [s.id, s.persona])
);

export function getScenarioById(id: string): Scenario | undefined {
  return SCENARIOS.find((s) => s.id === id);
}
