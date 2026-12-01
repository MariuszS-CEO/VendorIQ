import { useState } from "react";
import { api, Component, VendorDetail as Detail } from "../api";
import { Bar, CATEGORY, CLAUSE, Card, Loading, Notice, PageHead, Pill, Tier, band, date, fmt, label, useLoad } from "../ui";

const STATUS_TONE: Record<string, string> = { implemented: "ok", partial: "warn", missing: "bad", not_assessed: "na" };
const DOMAINS: Record<string, string> = {
  access_control: "Access control & MFA", vulnerability_management: "Vulnerability management", incident_response: "Incident response",
  encryption: "Encryption", logging_monitoring: "Logging & monitoring", business_continuity: "Business continuity / DR",
  secure_development: "Secure development", governance: "Security governance", subprocessor_management: "Sub-processor management",
  privacy_program: "Privacy program",
};

function Waterfall({ d }: { d: Detail }) {
  const r = d.result;
  const steps = [
    { label: "Inherent risk", from: 0, to: r.inherent, kind: "base" },
    { label: "Safeguards", from: r.inherent, to: r.residual_base, kind: "down" },
    { label: "Residual rules", from: r.residual_base, to: r.residual, kind: r.residual >= r.residual_base ? "up" : "down" },
    { label: "Residual risk", from: 0, to: r.residual, kind: "total" },
  ];
  return (
    <div className="waterfall">
      {steps.map((s) => {
        const lo = Math.min(s.from, s.to), hi = Math.max(s.from, s.to);
        const delta = s.to - s.from;
        return (
          <div key={s.label} className="wf-row">
            <span className="wf-label">{s.label}</span>
            <span className="wf-track">
              <span className={`wf-bar ${s.kind} ${s.kind === "total" ? r.rating : ""}`} style={{ left: `${lo}%`, width: `${Math.max(hi - lo, 0.4)}%` }} />
            </span>
            <span className="wf-val">{s.kind === "base" || s.kind === "total" ? fmt(s.to) : `${delta >= 0 ? "+" : "−"}${fmt(Math.abs(delta))}`}</span>
          </div>
        );
      })}
      <div className="wf-scale"><span>0</span><span>25</span><span>45</span><span>65</span><span>100</span></div>
    </div>
  );
}

function ComponentCard({ c }: { c: Component }) {
  return (
    <div className="component">
      <div className="component-head">
        <span>{c.label}</span>
        <strong className={`tone-${band(c.score)}`}>{fmt(c.score)}</strong>
      </div>
      <Bar value={c.score} wide />
      {c.base !== c.score && <div className="muted small">base {fmt(c.base)} → {fmt(c.score)} after rules</div>}
      <table className="factors">
        <tbody>
          {c.factors.map((f) => (
            <tr key={f.key}>
              <td>{f.label}</td>
              <td className="muted">{f.value.length > 34 ? `${f.value.slice(0, 32)}…` : label(f.value)}</td>
              <td className="num">{f.weight > 0 && f.weight < 1 ? `${fmt(f.points, 0)} × ${f.weight}` : f.key.includes(":") && !f.key.startsWith("missing:") ? fmt(f.points) : `+${fmt(f.points, 0)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {c.adjustments.map((h) => (
        <div key={h.rule_id} className="adj"><code>{h.rule_id}</code> {h.effect} {h.effect !== "flag" && fmt(h.points, 0)} · {h.title}</div>
      ))}
    </div>
  );
}

export default function VendorDetail({ id, canReassess }: { id: string; canReassess: boolean }) {
  const { data: d, error, setData } = useLoad(() => api.vendor(id), [id]);
  const [busy, setBusy] = useState(false);
  if (!d) return <Loading error={error} />;
  const r = d.result, p = d.profile;
  const reassess = async () => { setBusy(true); try { setData(await api.reassess(id)); } finally { setBusy(false); } };

  return (
    <>
      <PageHead title={p.name} sub={<>{p.ref} · {p.service} · {p.category} · owner {d.business_owner}</>}
        actions={<>
          <a className="button ghost" href="#/register">← Register</a>
          {canReassess && <button onClick={reassess} disabled={busy}>{busy ? "Scoring…" : "Re-assess"}</button>}
        </>} />
      <div className="grid-detail">
        <Card className="score-card">
          <div className="score-hero">
            <div className={`score-ring ${r.rating}`}><span>{fmt(r.residual)}</span><small>residual</small></div>
            <div>
              <div className="hero-tags"><Pill rating={r.rating} /><Tier tier={r.tier} /><span className="muted">{r.tier_label}</span></div>
              <p className="summary">{r.summary}</p>
              <div className="muted small">Assessed {date(r.as_of)} · ruleset {r.ruleset_id} {r.ruleset_version} · next reassessment {date(r.next_reassessment)}</div>
            </div>
          </div>
          <Waterfall d={d} />
          <div className="hero-stats">
            <div><span>Inherent</span><strong>{fmt(r.inherent)}</strong></div>
            <div><span>Safeguard gap</span><strong>{fmt(r.safeguard_gap)}</strong></div>
            <div><span>Control effectiveness</span><strong>{fmt(r.control_effectiveness)}%</strong></div>
            <div><span>Heat map</span><strong>L{r.residual_heat.likelihood} × I{r.residual_heat.impact}</strong></div>
          </div>
        </Card>
        <Card title="Why the score moved">
          {d.change ? (
            <>
              <p className="narrative">{d.change.narrative}</p>
              <table className="table compact">
                <thead><tr><th>Driver</th><th className="num">Before</th><th className="num">After</th><th className="num">Δ</th></tr></thead>
                <tbody>
                  {d.change.components.filter((c) => Math.abs(c.delta) >= 0.1).map((c) => (
                    <tr key={c.key}><td>{c.label}</td><td className="num">{fmt(c.before)}</td><td className="num">{fmt(c.after)}</td>
                      <td className={`num ${c.delta > 0 ? "bad-text" : "ok-text"}`}>{c.delta > 0 ? "+" : ""}{fmt(c.delta)}</td></tr>
                  ))}
                </tbody>
              </table>
              {d.change.input_changes.length > 0 && <>
                <h3>Input changes</h3>
                <ul className="changes">
                  {d.change.input_changes.map((c) => (
                    <li key={c.path}><code>{c.path}</code> <span className="muted">{JSON.stringify(c.before)}</span> → <strong>{JSON.stringify(c.after)}</strong></li>
                  ))}
                </ul>
              </>}
              <div className="rule-tags">
                {d.change.rules_added.map((x) => <span key={x} className="rule-tag add">+ {x}</span>)}
                {d.change.rules_cleared.map((x) => <span key={x} className="rule-tag clear">✓ {x} cleared</span>)}
              </div>
            </>
          ) : <p className="muted">First assessment for this vendor; the next one will show what moved.</p>}
          <h3>History</h3>
          <table className="table compact">
            <thead><tr><th>Date</th><th>Trigger</th><th className="num">Inherent</th><th className="num">Residual</th><th>Rating</th></tr></thead>
            <tbody>
              {d.history.map((a) => (
                <tr key={a.id}><td>{date(a.assessed_on)}</td><td>{label(a.trigger)}</td><td className="num">{fmt(a.inherent)}</td>
                  <td className="num">{fmt(a.residual)}</td><td><Pill rating={a.rating} /></td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>

      <h2 className="section">Score breakdown</h2>
      <div className="components">
        {Object.values(r.components).map((c) => <ComponentCard key={c.key} c={c} />)}
      </div>

      <Card title={`Rules engine trace · ${r.rules_fired.length} rule${r.rules_fired.length === 1 ? "" : "s"} fired`}>
        {r.rules_fired.length === 0 ? <p className="muted">No rules fired for this vendor.</p> : (
          <table className="table">
            <thead><tr><th>Rule</th><th>Target</th><th>Effect</th><th className="num">Before → after</th><th>Why</th></tr></thead>
            <tbody>
              {r.rules_fired.map((h) => (
                <tr key={h.rule_id}>
                  <td><code>{h.rule_id}</code>{h.escalate && <span className="flag esc">escalate</span>}</td>
                  <td>{label(h.target)}</td>
                  <td>{h.effect}{h.effect !== "flag" ? ` ${fmt(h.points, 0)}` : ""}</td>
                  <td className="num">{fmt(h.before)} → {fmt(h.after)}</td>
                  <td><strong>{h.title}</strong><div className="muted small">{h.flag ?? h.rationale}</div>
                    {h.references.length > 0 && <div className="refs">{h.references.join(" · ")}</div>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <div className="grid-3">
        <Card title="Control questionnaire">
          <ul className="controls">
            {Object.entries(DOMAINS).map(([k, l]) => {
              const st = p.controls[k] ?? "not_assessed";
              return <li key={k}><span>{l}</span><span className={`cstatus ${STATUS_TONE[st]}`}>{label(st)}</span></li>;
            })}
          </ul>
          <dl className="facts">
            <dt>SOC 2 Type II period end</dt><dd>{date(p.assurance.soc2_type2_date)}</dd>
            <dt>ISO/IEC 27001 valid until</dt><dd>{date(p.assurance.iso27001_valid_until)}</dd>
            <dt>Questionnaire completed</dt><dd>{date(p.assurance.questionnaire_completed)}</dd>
            <dt>Open findings</dt><dd>{p.findings.critical} critical · {p.findings.high} high · {p.findings.medium} medium</dd>
          </dl>
        </Card>
        <Card title="Privacy">
          <div className="chips">{p.privacy.data_categories.length ? p.privacy.data_categories.map((c) => <span key={c} className={`cat ${["health", "biometric", "children"].includes(c) ? "special" : ""}`}>{CATEGORY[c]}</span>) : <span className="muted">No personal data</span>}</div>
          <dl className="facts">
            <dt>Exposure</dt><dd>{fmt(r.privacy_exposure)} <Bar value={r.privacy_exposure} /></dd>
            <dt>Safeguard gap</dt><dd>{fmt(r.privacy_safeguard_gap)} <Bar value={r.privacy_safeguard_gap} /></dd>
            <dt>Data processing agreement</dt><dd className={p.privacy.has_dpa ? "ok-text" : "bad-text"}>{p.privacy.has_dpa ? "In place" : "Missing"}</dd>
            <dt>Transfer mechanism</dt><dd>{label(p.privacy.transfer_mechanism)}</dd>
            <dt>Breach notice</dt><dd>{p.privacy.breach_notice_hours ? `${p.privacy.breach_notice_hours} h` : "Not defined"}</dd>
            <dt>Footprint</dt><dd>{Object.entries(d.jurisdictions).map(([c, n]) => `${n} (${c})`).join(", ")}</dd>
          </dl>
        </Card>
        <Card title="Contract">
          <dl className="facts">
            <dt>Status</dt><dd><span className={`status ${p.contract.status}`}>{label(p.contract.status)}</span></dd>
            <dt>Review</dt><dd>{label(p.contract.review_status)}{p.contract.reviewer ? ` · ${p.contract.reviewer}` : ""}</dd>
            <dt>Last reviewed</dt><dd>{date(p.contract.last_reviewed)}</dd>
            <dt>Renewal</dt><dd>{date(p.contract.renewal_date)}</dd>
          </dl>
          <ul className="clauses">
            {Object.entries(CLAUSE).map(([k, l]) => {
              const na = k === "data_protection_addendum" && p.privacy.data_categories.length === 0;
              const has = p.contract.clauses.includes(k);
              return <li key={k} className={na ? "na" : has ? "ok" : "bad"}>{na ? "–" : has ? "✓" : "✕"} {l}</li>;
            })}
          </ul>
        </Card>
      </div>
      <Notice>VendorIQ internal methodology. Scores are management estimates for prioritising third-party risk, not an audit opinion, certification or legal advice.</Notice>
    </>
  );
}
