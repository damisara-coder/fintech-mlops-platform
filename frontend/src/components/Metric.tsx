import type { LucideIcon } from "lucide-react";
import { ArrowUpRight } from "lucide-react";

interface MetricProps {
  label: string;
  value: string;
  change: string;
  detail: string;
  icon: LucideIcon;
  tone?: string;
}

export default function Metric({ label, value, change, detail, icon: Icon, tone = "violet" }: MetricProps) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span>{label}</span>
        <div className={`metric-icon ${tone}`}><Icon size={18} /></div>
      </div>
      <div className="metric-value">{value}</div>
      <div className="metric-bottom">
        <span className="positive"><ArrowUpRight size={14} />{change}</span>
        <span>{detail}</span>
      </div>
    </div>
  );
}
