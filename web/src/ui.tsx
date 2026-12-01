import { ReactNode, useCallback, useEffect, useState } from "react";
import type { HeatMapData, Rating } from "./api";

export function useLoad<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(() => {
    setError(null);
    load().then(setData).catch((e: Error) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(run, [run]);
  return { data, error, reload: run, setData };
}

export const fmt = (n: number | null | undefined, digits = 1) => (n === null || n === undefined ? "–" : n.toFixed(digits));
export const label = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
export const date = (iso: string | null | undefined) =>
  iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–";

export const CATEGORY: Record<string, string> = {
  contact: "Contact", account: "Account", employee_hr: "Employee / HR", location: "Location", financial: "Financial",
  government_id: "Gov. ID", health: "Health", biometric: "Biometric", children: "Children",
};
export const CLAUSE: Record<string, string> = {
  security_requirements: "Security schedule", breach_notification: "Breach notice", data_protection_addendum: "DPA",
  right_to_audit: "Right to audit", termination_assistance: "Exit assistance", subprocessor_approval: "Sub-processor approval",
  liability_cap: "Liability cap", cyber_insurance: "Cyber insurance",
};

export function Pill({ rating }: { rating: Rating }) {
  return <span className={`pill ${rating}`}>{rating}</span>;
}

export function Tier({ tier }: { tier: number }) {
  return <span className={`tier t${tier}`} title={`Tier ${tier}`}>T{tier}</span>;
}

export function band(score: number): Rating {
  return score >= 65 ? "critical" : score >= 45 ? "high" : score >= 25 ? "medium" : "low";
}

export function Bar({ value, max = 100, tone, wide }: { value: number; max?: number; tone?: Rating; wide?: boolean }) {
  const pct = Math.max(0, Math.min(100, (100 * value) / max));
  return (
    <span className={`bar${wide ? " wide" : ""}`} aria-label={`${fmt(value)} of ${max}`}>
      <span className={`fill ${tone ?? band(value)}`} style={{ width: `${pct}%` }} />
    </span>
  );
}

export function Delta({ value }: { value: number | null }) {
  if (value === null || value === 0) return <span className="muted">–</span>;
  return <span className={value > 0 ? "delta up" : "delta down"}>{value > 0 ? "▲" : "▼"} {Math.abs(value).toFixed(1)}</span>;
}

export function Card({ title, children, actions, className }: { title?: string; children: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <section className={`card ${className ?? ""}`}>
      {(title || actions) && <header><h2>{title}</h2>{actions}</header>}
      {children}
    </section>
  );
}

export function Kpi({ label: l, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: string }) {
  return (
    <div className={`kpi ${tone ?? ""}`}>
      <span className="kpi-label">{l}</span>
      <span className="kpi-value">{value}</span>
      {sub && <span className="kpi-sub">{sub}</span>}
    </div>
  );
}

export function PageHead({ title, sub, actions }: { title: string; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div><h1>{title}</h1>{sub && <p className="muted">{sub}</p>}</div>
      {actions && <div className="actions">{actions}</div>}
    </div>
  );
}

export function Notice({ children }: { children: ReactNode }) {
  return <p className="notice">{children}</p>;
}

export function Loading({ error }: { error: string | null }) {
  return error ? <p className="error">{error}</p> : <p className="muted loading">Loading…</p>;
}

const HEAT_TONE = (lk: number, im: number) => {
  const level = lk * im;
  return level >= 15 ? "h4" : level >= 8 ? "h3" : level >= 4 ? "h2" : "h1";
};

export function HeatGrid({ map, compact, onPick }: { map: HeatMapData; compact?: boolean; onPick?: (id: string) => void }) {
  const cell = (lk: number, im: number) => map.cells.find((c) => c.likelihood === lk && c.impact === im)!;
  return (
    <div className={`heat ${compact ? "compact" : ""}`}>
      <div className="heat-y">Likelihood</div>
      <div className="heat-grid">
        {[5, 4, 3, 2, 1].map((lk) => (
          <div className="heat-row" key={lk}>
            <div className="heat-label">{map.axis.likelihood[lk - 1]}</div>
            {[1, 2, 3, 4, 5].map((im) => {
              const c = cell(lk, im);
              return (
                <div key={im} className={`heat-cell ${HEAT_TONE(lk, im)}`}>
                  {c.count > 0 && <span className="heat-count">{c.count}</span>}
                  <div className="heat-chips">
                    {c.vendors.map((v) => (
                      <button key={v.id} className={`chip ${v.rating}`} title={`${v.name}: ${fmt(v.score)}`}
                        onClick={() => onPick?.(v.id)}>{compact ? v.ref : `${v.ref} ${v.name}`}</button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        ))}
        <div className="heat-row axis">
          <div className="heat-label" />
          {map.axis.impact.map((l) => <div key={l} className="heat-x">{l}</div>)}
        </div>
      </div>
      <div className="heat-x-title">Impact (vendor criticality)</div>
    </div>
  );
}
