import { api } from "../api";
import { Card, Loading, PageHead, label, useLoad } from "../ui";

function Weights({ title, weights }: { title: string; weights: Record<string, number> }) {
  return (
    <Card title={title}>
      <ul className="weights">
        {Object.entries(weights).map(([k, w]) => (
          <li key={k}><span>{label(k)}</span><span className="wbar"><span style={{ width: `${(w > 1 ? w : w * 100)}%` }} /></span><strong>{w > 1 ? `${w}` : `${Math.round(w * 100)}%`}</strong></li>
        ))}
      </ul>
    </Card>
  );
}

export default function Methodology() {
  const { data, error } = useLoad(api.methodology);
  if (!data) return <Loading error={error} />;
  const rs = data.ruleset, m = rs.model;
  return (
    <>
      <PageHead title="Risk methodology" sub={`${rs.id} ${rs.version} · effective ${rs.effective}`} />
      <p className="banner">{rs.description}</p>
      <Card title="How a score is built">
        <ol className="steps">
          <li><strong>Components (0–100, higher is riskier):</strong> criticality, country, privacy, contract and control gaps, each from weighted factors.</li>
          <li><strong>Rules</strong> adjust components in that order (add, then floor, then cap) and raise flags or escalations.</li>
          <li><strong>Inherent risk</strong> = {Math.round(m.inherent.criticality * 100)}% criticality + {Math.round(m.inherent.privacy_exposure * 100)}% privacy exposure + {Math.round(m.inherent.country * 100)}% country.</li>
          <li><strong>Safeguard gap</strong> = {Math.round(m.safeguard_gap.controls * 100)}% control gaps + {Math.round(m.safeguard_gap.privacy * 100)}% privacy + {Math.round(m.safeguard_gap.contract * 100)}% contract.</li>
          <li><strong>Residual risk</strong> = inherent × ({m.residual.floor_ratio} + {(1 - m.residual.floor_ratio).toFixed(2)} × gap / 100), then residual rules. Safeguards can remove at most {Math.round((1 - m.residual.floor_ratio) * 100)}% of inherent risk.</li>
          <li><strong>Rating:</strong> {m.ratings.map((b: { min: number; rating: string }) => `${label(b.rating)} ≥ ${b.min}`).join(" · ")}. <strong>Tier</strong> from criticality: {m.tiers.map((t: { min: number; tier: number }) => `T${t.tier} ≥ ${t.min}`).join(" · ")}.</li>
        </ol>
      </Card>
      <div className="grid-3">
        <Weights title="Criticality factors" weights={m.criticality.weights} />
        <Weights title="Control domains (points)" weights={m.controls.domain_weights} />
        <Weights title="Contract clause points" weights={m.contract.clause_points} />
      </div>
      <Card title={`Rules (${rs.rules.length})`}>
        <table className="table">
          <thead><tr><th>Rule</th><th>Target</th><th>Effect</th><th>Title and rationale</th></tr></thead>
          <tbody>
            {rs.rules.map((r) => (
              <tr key={r.id}>
                <td><code>{r.id}</code></td><td>{label(r.target)}</td>
                <td>{r.effect.type}{r.effect.type !== "flag" ? ` ${r.effect.points}` : ""}{r.effect.escalate && <span className="flag esc">escalate</span>}</td>
                <td><strong>{r.title}</strong><div className="muted small">{r.rationale}</div>{r.references.length > 0 && <div className="refs">{r.references.join(" · ")}</div>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <p className="notice">{data.country_table.notice}</p>
    </>
  );
}
