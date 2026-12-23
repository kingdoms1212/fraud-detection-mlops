import { type ReactNode } from 'react';

/** 출처 줄 / Source line under an example panel */
export function Source({ children }: { children: ReactNode }) {
  return <p className="o-source">출처 · {children}</p>;
}
