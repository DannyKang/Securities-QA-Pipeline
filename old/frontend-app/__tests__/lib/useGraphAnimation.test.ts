/**
 * Component 11 — Behavior 11-1: useGraphAnimation TDD.
 */
import { renderHook, act } from '@testing-library/react';
import { useGraphAnimation } from '@/lib/useGraphAnimation';
import type { TraversalEvent } from '@/lib/types';

const EVENTS: TraversalEvent[] = Array.from({ length: 5 }, (_, i) => ({
  type: 'node_activated' as const,
  hop: i,
  delay_ms: i * 200,
  data: { node_id: `n${i}`, node_type: 'FUND_Product' },
}));

const EMPTY: TraversalEvent[] = [];

describe('useGraphAnimation', () => {
  beforeEach(() => { jest.useFakeTimers(); });
  afterEach(() => { jest.useRealTimers(); });

  it('initial state: status=idle, currentHop=0', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    expect(result.current.status).toBe('idle');
    expect(result.current.currentHop).toBe(0);
  });

  it('play sets status=playing and applies first event', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    act(() => { result.current.play(); });
    expect(result.current.status).toBe('playing');
    expect(result.current.currentHop).toBe(1);
    expect(result.current.appliedEvents.length).toBe(1);
  });

  it('pause sets status=paused', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    act(() => { result.current.play(); });
    act(() => { result.current.pause(); });
    expect(result.current.status).toBe('paused');
  });

  it('nextStep advances one event', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    act(() => { result.current.nextStep(); });
    expect(result.current.currentHop).toBe(1);
    expect(result.current.status).toBe('paused');
    act(() => { result.current.nextStep(); });
    expect(result.current.currentHop).toBe(2);
  });

  it('setSpeed changes speed', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    act(() => { result.current.setSpeed(2); });
    expect(result.current.speed).toBe(2);
    act(() => { result.current.setSpeed(4); });
    expect(result.current.speed).toBe(4);
  });

  it('reset returns to idle', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    act(() => { result.current.play(); });
    act(() => { result.current.reset(); });
    expect(result.current.currentHop).toBe(0);
    expect(result.current.status).toBe('idle');
    expect(result.current.appliedEvents.length).toBe(0);
  });

  it('empty events: play does nothing', () => {
    const { result } = renderHook(() => useGraphAnimation(EMPTY));
    act(() => { result.current.play(); });
    expect(result.current.status).toBe('idle');
  });

  it('auto-advances through events during play', () => {
    const { result } = renderHook(() => useGraphAnimation(EVENTS));
    act(() => { result.current.play(); });
    expect(result.current.currentHop).toBe(1);
    // Advance timer to trigger next event (delay=200ms)
    act(() => { jest.advanceTimersByTime(250); });
    expect(result.current.currentHop).toBe(2);
  });
});
