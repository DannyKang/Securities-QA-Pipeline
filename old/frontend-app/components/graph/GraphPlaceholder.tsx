export function GraphPlaceholder() {
  return (
    <div className="flex h-full items-center justify-center text-muted-foreground">
      <div className="text-center space-y-2">
        <div className="text-4xl">📊</div>
        <p className="text-sm font-medium">증권 지식 그래프</p>
        <p className="text-xs">질문을 입력하면 관련 그래프가 시각화됩니다</p>
      </div>
    </div>
  );
}
