/**
 * Component 1 — Behavior 1-2: 시나리오 데이터 + SCENARIO_PERSONA_MAP.
 */
import {
  SCENARIOS,
  SCENARIO_PERSONA_MAP,
  getScenarioById,
  SCENARIO_CATEGORIES,
} from '@/lib/scenarios';

describe('Scenarios — data', () => {
  it('should have 30 scenarios', () => {
    expect(SCENARIOS).toHaveLength(30);
  });

  it('should have unique IDs', () => {
    const ids = SCENARIOS.map((s) => s.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('each scenario should have required fields', () => {
    for (const s of SCENARIOS) {
      expect(s.id).toBeDefined();
      expect(s.persona).toBeDefined();
      expect(s.category).toBeDefined();
      expect(s.query).toBeDefined();
      expect(s.label).toBeDefined();
    }
  });

  it('should cover all 5 categories', () => {
    const cats = new Set(SCENARIOS.map((s) => s.category));
    expect(cats).toEqual(new Set(['fund', 'corp', 'macro', 'cross_domain', 'security']));
  });

  it('should cover all 4 personas', () => {
    const personas = new Set(SCENARIOS.map((s) => s.persona));
    expect(personas).toEqual(new Set(['analyst', 'investor', 'compliance', 'presenter']));
  });
});

describe('Scenarios — SCENARIO_PERSONA_MAP', () => {
  it('F01 should map to investor', () => {
    expect(SCENARIO_PERSONA_MAP['F01']).toBe('investor');
  });

  it('C01 should map to analyst', () => {
    expect(SCENARIO_PERSONA_MAP['C01']).toBe('analyst');
  });

  it('Q02 should map to investor', () => {
    expect(SCENARIO_PERSONA_MAP['Q02']).toBe('investor');
  });

  it('X03 should map to presenter', () => {
    expect(SCENARIO_PERSONA_MAP['X03']).toBe('presenter');
  });
});

describe('Scenarios — getScenarioById', () => {
  it('should return F01 scenario', () => {
    const s = getScenarioById('F01');
    expect(s).toBeDefined();
    expect(s!.persona).toBe('investor');
    expect(s!.category).toBe('fund');
  });

  it('should return undefined for unknown ID', () => {
    expect(getScenarioById('UNKNOWN')).toBeUndefined();
  });
});

describe('Scenarios — SCENARIO_CATEGORIES', () => {
  it('should include fund, corp, macro, cross_domain, security', () => {
    expect(SCENARIO_CATEGORIES).toContain('fund');
    expect(SCENARIO_CATEGORIES).toContain('corp');
    expect(SCENARIO_CATEGORIES).toContain('macro');
    expect(SCENARIO_CATEGORIES).toContain('cross_domain');
    expect(SCENARIO_CATEGORIES).toContain('security');
  });
});
