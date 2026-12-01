import { api } from "../api";
import { Bar, CATEGORY, Card, Kpi, Loading, Notice, PageHead, band, fmt, useLoad } from "../ui";

const GAP: Record<string, string> = {
  no_dpa: "No DPA", no_transfer_mechanism: "No transfer mechanism", breach_notice_over_limit: "Breach notice > 72 h",
  retention_undefined: "No retention period", subprocessors_undisclosed: "Sub-processors undisclosed", sells_or_shares: "Sells / shares data",
};

export default function Privacy() {
  const { data, error } = useLoad(api.privacy);
  if (!data) return <Loading error={error} />;
  const d = data.data;
  return (
    <>
      <PageHead title="Privacy risk evaluation" sub="Personal data processed by vendors and the safeguards around it" />
      <div className="kpis">
        <Kpi label="Process personal data" value={d.processing_personal_data} sub={`of ${d.vendors.length} vendors`} />
        <Kpi label="Without a DPA" value={d.without_dpa} tone={d.without_dpa ? "bad" : ""} sub="processor terms missing" />
        <Kpi label="Special categories" value={d.vendors.filter((v) => v.special).length} sub="health, biometric, children" tone="warn" />
        <Kpi label="Transfer gaps" value={d.vendors.filter((v) => v.transfer_gap).length} sub="no mechanism on file" />
      </div>
      <Card title="Vendors processing personal data">
        <table className="table matrix">
          <thead>
            <tr><th>Vendor</th><th>Personal data categories</th>
              <th className="num">Exposure</th><th className="num">Safeguard gap</th><th className="num">Privacy</th><th>Gaps</th></tr>
          </thead>
          <tbody>
            {d.vendors.map((v) => (
              <tr key={v.id}>
                <td><a href={`#/vendors/${v.id}`}><strong>{v.ref}</strong> {v.name}</a></td>
                <td><div className="chips">{v.categories.length ? v.categories.map((c) => <span key={c} className={`cat ${["health", "biometric", "children"].includes(c) ? "special" : ""}`}>{CATEGORY[c]}</span>) : <span className="muted small">None</span>}</div></td>
                <td className="num"><span className={`tone-${band(v.exposure)}`}>{fmt(v.exposure)}</span></td>
                <td className="num"><span className={`tone-${band(v.safeguard_gap)}`}>{fmt(v.safeguard_gap)}</span></td>
                <td className="num"><strong>{fmt(v.score)}</strong></td>
                <td className="small gaps">{v.gaps.map((g) => <span key={g} className="gap">{GAP[g]}</span>)}{v.rules.map((r) => <code key={r}>{r}</code>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <div className="grid-3">
        <Card title="Categories across the portfolio">
          <ul className="barlist narrow">
            {d.categories.map((c) => (
              <li key={c.key}><span className="bl-name">{c.label}</span><Bar value={c.vendors} max={Math.max(d.processing_personal_data, 1)} tone={["health", "biometric", "children"].includes(c.key) ? "critical" : "medium"} wide /><span className="bl-val">{c.vendors}</span></li>
            ))}
          </ul>
        </Card>
        <Card title="Safeguard gaps across the portfolio">
          <ul className="barlist narrow">
            {d.safeguard_gaps.map((g) => (
              <li key={g.key}><span className="bl-name">{g.label}</span><Bar value={g.vendors} max={Math.max(d.processing_personal_data, 1)} tone="high" wide /><span className="bl-val">{g.vendors}</span></li>
            ))}
          </ul>
        </Card>
        <Card title="Ruleset">
          <p className="small">Exposure = 0.60 × most sensitive category (+5 per extra category) + 0.25 × records processed + 0.15 × data leaving the home jurisdiction.
            Safeguard gap adds points for a missing DPA (30), a cross-border transfer without a mechanism (25), breach notice slower than 72 h (15),
            undefined retention (10), undisclosed sub-processors (10) and selling or sharing data (10).</p>
          <p className="small muted">Categories follow GDPR/CCPA-style groupings so a privacy office can map them to its own records. This is a risk-scoring ruleset, not legal advice or a compliance determination.</p>
        </Card>
      </div>
      <Notice>{data.notice}</Notice>
    </>
  );
}
