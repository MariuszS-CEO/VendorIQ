import { useState } from "react";
import { api } from "../api";
import { Card, HeatGrid, Loading, PageHead, Pill, Tier, date, fmt, label, useLoad } from "../ui";

export default function Report({ canExport }: { canExport: boolean }) {
  const { data: r, error } = useLoad(api.report);
  const [busy, setBusy] = useState<string | null>(null);
  if (!r) return <Loading error={error} />;
  const dl = async (kind: string, fn: () => Promise<void>) => { setBusy(kind); try { await fn(); } finally { setBusy(null); } };

  return (
    <>
      <PageHead title="Executive report" sub={`${r.tenant} · as of ${date(r.as_of)} · ruleset ${r.ruleset}`}
        actions={canExport && <>
          <button onClick={() => dl("pdf", api.downloadPdf)} disabled={busy !== null}>{busy === "pdf" ? "Preparing…" : "Download PDF"}</button>
          <button className="ghost" onClick={() => dl("xlsx", api.downloadXlsx)} disabled={busy !== null}>Excel workbook</button>
          <button className="ghost" onClick={() => dl("grc", api.downloadGrc)} disabled={busy !== null}>GRC export (JSON)</button>
        </>} />
      <article className="report">
        <header className="report-head">
          <div>
            <div className="eyebrow">Third-party risk · board and executive committee</div>
            <h2>{r.title}</h2>
          </div>
          <div className="report-meta">{r.tenant}<br />{date(r.as_of)}</div>
        </header>
        <p className="headline">{r.headline}</p>
        <div className="report-kpis">
          <div><span>Vendors</span><strong>{r.kpis.vendors}</strong></div>
          <div className="critical"><span>Critical</span><strong>{r.by_rating.critical}</strong></div>
          <div className="high"><span>High</span><strong>{r.by_rating.high}</strong></div>
          <div><span>Escalations</span><strong>{r.kpis.escalations}</strong></div>
          <div><span>Inherent → residual</span><strong>{fmt(r.kpis.average_inherent)} → {fmt(r.kpis.average_residual)}</strong></div>
          <div><span>Risk reduced by safeguards</span><strong>{fmt(r.kpis.risk_reduction_pct)}%</strong></div>
          <div><span>Renewals ≤ 90 d</span><strong>{r.kpis.renewing_90d}</strong></div>
        </div>
        <div className="grid-2">
          <Card title="Residual heat map"><HeatGrid map={r.heatmap} compact /></Card>
          <Card title="Highest residual risk">
            <table className="table compact">
              <thead><tr><th>Vendor and main drivers</th><th>Tier · rating</th><th className="num">Residual</th></tr></thead>
              <tbody>
                {r.top_vendors.map((v) => (
                  <tr key={v.id}>
                    <td>
                      <a href={`#/vendors/${v.id}`}><strong>{v.ref}</strong> {v.name}</a>
                      <span className="sub">{v.drivers.map((d) => `${d.label} ${fmt(d.score, 0)}`).join(" · ")}</span>
                    </td>
                    <td><div className="tier-rating"><Tier tier={v.tier} /><Pill rating={v.rating} /></div></td>
                    <td className="num"><strong>{fmt(v.residual)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
        <div className="grid-2">
          <Card title="Escalations for the CRO">
            <ul className="escalations">{r.escalations.map((e, i) => <li key={i}><a href={`#/vendors/${e.id}`}><strong>{e.ref}</strong> {e.name}</a><span>{e.issue}</span></li>)}</ul>
          </Card>
          <Card title="Why scores moved">
            <ul className="movers">
              {r.movers.map((m) => (
                <li key={m.id}><div><strong>{m.ref}</strong> {m.name} <span className={m.delta > 0 ? "delta up" : "delta down"}>{m.delta > 0 ? "▲" : "▼"} {fmt(Math.abs(m.delta))}</span></div><span className="muted small">{m.narrative}</span></li>
              ))}
            </ul>
          </Card>
        </div>
        <Card title="Recommended actions">
          <table className="table compact">
            <thead><tr><th>Priority</th><th>Vendor</th><th>Rule</th><th>Action</th><th>Owner</th></tr></thead>
            <tbody>
              {r.actions.map((a, i) => (
                <tr key={i}><td><span className={`prio ${a.priority}`}>{a.priority}</span></td><td><strong>{a.ref}</strong> {a.name}</td><td><code>{a.rule_id}</code></td><td>{a.action}</td><td className="muted">{a.owner}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>
        <div className="grid-3">
          <Card title="Country hot spots">
            <ul className="toplist">{r.jurisdictions.map((j) => <li key={j.code}><span><strong>{j.name}</strong> <span className="muted">{j.code}</span>{j.restricted && <span className="flag esc">restricted</span>}</span><span>{fmt(j.score)}</span></li>)}</ul>
          </Card>
          <Card title="Privacy hot spots">
            <ul className="toplist">{r.privacy_hotspots.map((p) => <li key={p.id}><span><strong>{p.ref}</strong> {p.name}</span><span>{fmt(p.score)}</span></li>)}</ul>
          </Card>
          <Card title="Renewals in 90 days">
            <ul className="toplist">{r.renewals.map((c) => <li key={c.id}><span><strong>{c.ref}</strong> {c.name}</span><span className="muted small">{date(c.renewal_date)} · {label(c.review_status)}</span></li>)}</ul>
          </Card>
        </div>
        <footer className="report-foot">{r.notice}{r.is_sample && " Brightpath Cloud (sample) and every vendor shown are fictional."}</footer>
      </article>
    </>
  );
}
