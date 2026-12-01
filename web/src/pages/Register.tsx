import { useMemo, useState } from "react";
import { api, Rating } from "../api";
import { go } from "../App";
import { Bar, Card, Delta, Kpi, Loading, Notice, PageHead, Pill, Tier, date, fmt, label, useLoad } from "../ui";

const COMPONENTS = ["criticality", "country", "privacy", "contract", "controls"];

export default function Register() {
  const vendors = useLoad(api.vendors);
  const summary = useLoad(api.summary);
  const [rating, setRating] = useState<Rating | "">("");
  const [tier, setTier] = useState("");
  const [q, setQ] = useState("");

  const rows = useMemo(() => (vendors.data ?? []).filter((v) =>
    (!rating || v.rating === rating) && (!tier || String(v.tier) === tier) &&
    (!q || `${v.ref} ${v.name} ${v.service} ${v.category}`.toLowerCase().includes(q.toLowerCase()))), [vendors.data, rating, tier, q]);

  if (!vendors.data || !summary.data) return <Loading error={vendors.error ?? summary.error} />;
  const s = summary.data.data;
  const total = s.vendors || 1;

  return (
    <>
      <PageHead title="Vendor risk register" sub={`${s.vendors} vendors · ruleset ${summary.data.ruleset} · as of ${date(summary.data.as_of)}`} />
      <div className="kpis">
        <Kpi label="Vendors assessed" value={s.vendors} sub={`${s.by_tier["1"]} Tier 1 · ${s.by_tier["2"]} Tier 2`} />
        <Kpi label="Critical / High" value={<>{s.by_rating.critical} <span className="muted">/</span> {s.by_rating.high}</>} sub="residual rating" tone="warn" />
        <Kpi label="Escalations" value={s.escalations.length} sub="need CRO attention" tone={s.escalations.length ? "bad" : ""} />
        <Kpi label="Avg inherent → residual" value={<>{fmt(s.average_inherent)} <span className="arrow">→</span> {fmt(s.average_residual)}</>}
          sub={`tier-weighted index ${fmt(s.tier_weighted_residual)}`} />
        <Kpi label="Renewals ≤ 90 days" value={s.renewing_90d} sub={`${s.reassessments_overdue} reassessments overdue`} />
      </div>
      <div className="grid-2-1">
        <Card title="Residual rating distribution">
          <div className="stack">
            {(["critical", "high", "medium", "low"] as Rating[]).map((r) => (
              <div key={r} className={`stack-seg ${r}`} style={{ flexGrow: s.by_rating[r] || 0.0001 }} title={`${r}: ${s.by_rating[r]}`}>
                {s.by_rating[r] > 0 && <span>{s.by_rating[r]}</span>}
              </div>
            ))}
          </div>
          <div className="legend">
            {(["critical", "high", "medium", "low"] as Rating[]).map((r) => (
              <span key={r}><Pill rating={r} /> {Math.round((100 * s.by_rating[r]) / total)}%</span>
            ))}
          </div>
        </Card>
        <Card title="Escalations">
          <ul className="escalations">
            {s.escalations.map((e, i) => (
              <li key={i}><a href={`#/vendors/${e.id}`}><strong>{e.ref}</strong> {e.name}</a><span>{e.issue}</span></li>
            ))}
            {s.escalations.length === 0 && <li className="muted">None</li>}
          </ul>
        </Card>
      </div>
      <Card title="Register" actions={
        <div className="filters">
          <input placeholder="Search vendor, service, category" value={q} onChange={(e) => setQ(e.target.value)} />
          <select value={rating} onChange={(e) => setRating(e.target.value as Rating | "")}>
            <option value="">All ratings</option>
            {["critical", "high", "medium", "low"].map((r) => <option key={r} value={r}>{label(r)}</option>)}
          </select>
          <select value={tier} onChange={(e) => setTier(e.target.value)}>
            <option value="">All tiers</option>
            {[1, 2, 3, 4].map((t) => <option key={t} value={t}>Tier {t}</option>)}
          </select>
        </div>
      }>
        <table className="table register">
          <thead>
            <tr>
              <th>Vendor</th><th>Tier · rating</th><th className="num">Inherent</th><th>Residual</th><th className="num">Δ</th>
              <th>Components</th><th>HQ</th><th>Contract</th><th className="num">Renewal</th><th className="num">Flags</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((v) => (
              <tr key={v.id} onClick={() => go(`vendors/${v.id}`)} className="clickable">
                <td><div className="vendor-cell"><strong>{v.name}</strong><span className="muted">{v.ref} · {v.service}</span></div></td>
                <td><div className="tier-rating"><Tier tier={v.tier} /><Pill rating={v.rating} /></div></td>
                <td className="num">{fmt(v.inherent)}</td>
                <td><div className="score-cell"><strong>{fmt(v.residual)}</strong><Bar value={v.residual} tone={v.rating} /></div></td>
                <td className="num"><Delta value={v.residual_change} /></td>
                <td>
                  <div className="mini-bars" title={COMPONENTS.map((c) => `${c} ${fmt(v.components[c])}`).join(" · ")}>
                    {COMPONENTS.map((c) => <span key={c} className={`mini ${v.components[c] >= 65 ? "critical" : v.components[c] >= 45 ? "high" : v.components[c] >= 25 ? "medium" : "low"}`} style={{ height: `${Math.max(8, v.components[c])}%` }} />)}
                  </div>
                </td>
                <td>{v.hq_name}</td>
                <td><span className={`status ${v.contract_status}`}>{label(v.contract_status)}</span><div className="muted small">{label(v.review_status)}</div></td>
                <td className="num">{v.days_to_renewal === null ? "–" : v.days_to_renewal < 0 ? <span className="bad-text">lapsed</span> : `${v.days_to_renewal} d`}</td>
                <td className="num">{v.escalations > 0 ? <span className="flag esc">{v.flags}</span> : v.flags > 0 ? <span className="flag">{v.flags}</span> : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="table-foot muted small">Components: criticality · country · privacy · contract · control gaps (taller is riskier). Click a vendor for the full breakdown.</div>
      </Card>
      <Notice>{summary.data.notice}</Notice>
    </>
  );
}
