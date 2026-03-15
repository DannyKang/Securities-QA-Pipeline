import type { ReactNode } from 'react';

interface DualPanelLayoutProps {
  header: ReactNode;
  leftPanel: ReactNode;
  rightPanel: ReactNode;
  footer: ReactNode;
}

export function DualPanelLayout({
  leftPanel,
  rightPanel,
  header,
  footer,
}: DualPanelLayoutProps) {
  return (
    <div className="flex h-screen flex-col">
      <header className="border-b px-4 py-3">
        {header}
      </header>
      <main className="flex flex-1 overflow-hidden">
        <div className="w-[45%] border-r flex flex-col min-h-0 max-lg:w-full">
          {leftPanel}
        </div>
        <div className="w-[55%] flex flex-col max-lg:hidden">
          {rightPanel}
        </div>
      </main>
      <footer className="border-t px-4 py-2 text-xs text-muted-foreground">
        {footer}
      </footer>
    </div>
  );
}
