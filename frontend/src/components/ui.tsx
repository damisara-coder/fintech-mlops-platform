import type { ReactNode } from "react";
import type { Decision } from "../types";

const LABELS: Record<Decision, string> = {
  APPROVED: "Approved",
  BLOCKED: "Blocked",
  HUMAN_REVIEW: "Human review",
};

export function Status({ value }: { value: Decision }) {
  return <span className={`status ${value.toLowerCase()}`}>{LABELS[value]}</span>;
}

export function PageTitle({ eyebrow, title, desc, action }: { eyebrow: string; title: string; desc: string; action?: ReactNode }) {
  return (
    <div className="page-title">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{desc}</p>
      </div>
      {action}
    </div>
  );
}