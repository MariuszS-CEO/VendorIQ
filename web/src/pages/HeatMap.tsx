import { useState } from "react";
import { api } from "../api";
import { go } from "../App";
import { Card, HeatGrid, Loading, Notice, PageHead, Pill, fmt, useLoad } from "../ui";

export default function HeatMap() {
  const [basis, setBasis] = useState<"residual" | "inherent">("residual");
  const map = useLoad(() => api.heatmap(basis), [basis]);
  const summary = useLoad(api.summary);
  if (!map.data || !summary.data) return <Loading error={map.error ?? summary.error} />;
  const s = summary.data.data;
  const hot = map.data.data.cells.filter((c) => c.likelihood * c.impact >= 8).reduce((n, c) => n + c.count, 0);

  return (
    <>
      <PageHead title="Risk heat map" sub="Likelihood × impact for every assessed vendor"
        actions={
          <div className="toggle">
            <button className={basis === "residual" ? "on" : ""} onClick={() => setBasis("residual")}>Residual</button>
            <button className={basis === "inherent" ? "on" : ""} onClick={() => setBasis("inherent")}>Inherent</button>
          </div>
        } />
      <div className="grid-heat">
        <Card title={basis === "residual" ? "Residual risk: after safeguards" : "Inherent risk: before safeguards"}>
          <HeatGrid map={map.data.data} onPick={(id) => go(`vendors/${id}`)} />
        </Card>
        <div className="col">
          <Card title="How to read it">
            <p className="small">
              <strong>Impact</strong> is the vendor's criticality score (business impact, data classification, integration
              depth, substitutability, volume). <strong>Likelihood</strong> combines the safeguard gap (60%), country risk (25%)
              and open-finding pressure (15%). The inherent view assumes no safeguards, so vendors sit higher on the
              likelihood axis than in the residual view.
            </p>
            <div className="heat-legend"><span className="h1" /> Low <span className="h2" /> Medium <span className="h3" /> High <span className="h4" /> Critical</div>
          </Card>
          <Card title="Vendors in amber and red cells">
            <div className="big-number">{hot}<span>of {s.vendors} vendors · highest residual below</span></div>
            <ul className="toplist">
              {s.top.map((v) => (
                <li key={v.id}><a href={`#/vendors/${v.id}`}><strong>{v.ref}</strong> {v.name}</a><span><Pill rating={v.rating} /> {fmt(v.residual)}</span></li>
              ))}
            </ul>
          </Card>
          <Card title="Most frequent rules">
            <ul className="toplist">
              {s.top_rules.map((r) => <li key={r.rule_id}><span><code>{r.rule_id}</code> {r.title}</span><span className="muted">{r.vendors}</span></li>)}
            </ul>
          </Card>
        </div>
      </div>
      <Notice>{map.data.notice}</Notice>
    </>
  );
}
