import React from 'react';

export function Heading({ title, subtitle, children }: React.PropsWithChildren<{ title: string; subtitle: string }>) {
  return (
    <div className="heading">
      <div>
        <div className="eyebrow">FRAUD OPERATIONS</div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
