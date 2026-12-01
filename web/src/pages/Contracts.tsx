import { FormEvent, Fragment, useState } from "react";
import { api, ContractRow } from "../api";
import { CLAUSE, Card, Kpi, Loading, Notice, PageHead, Tier, date, fmt, label, useLoad } from "../ui";

const BUCKETS: [string, string][] = [["lapsed", "Lapsed"], ["le_30", "≤ 30 days"], ["le_60", "31–60"], ["le_90", "61–90"], ["le_180", "91–180"], ["later", "Later"]];

function ReviewForm({ row, onDone }: { row: ContractRow; onDone: () => void }) {
  const [status, setStatus] = useState("approved");
  const [reviewer, setReviewer] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { await api.reviewContract(row.id, { review_status: status, reviewer: reviewer || undefined, notes: notes || undefined }); onDone(); }
    catch (err) { setError((err as Error).message); }
  };
  return (
    <form className="inline-form" onSubmit={submit}>
      <select value={status} onChange={(e) => setStatus(e.target.value)}>
        {["in_review", "changes_requested", "approved"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
      </select>
      <input placeholder="Reviewer" value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
      <input placeholder="Notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
      <button>Record</button>
      {error && <span className="error">{error}</span>}
    </form>
  );
}

export default function Contracts({ canReview }: { canReview: boolean }) {
  const { data, error, reload } = useLoad(api.contracts);
  const [open, setOpen] = useState<string | null>(null);
  if (!data) return <Loading error={error} />;
  const d = data.data;
  return (
    <>
      <PageHead title="Contract review tracking" sub="Renewals, review status and required clauses" />
      <div className="kpis">
        <Kpi label="Renewing ≤ 90 days" value={d.renewing_90d.length} tone="warn" sub={`${d.renewing_90d.filter((c) => c.review_status !== "approved").length} without an approved review`} />
        {["approved", "in_review", "changes_requested", "not_started"].map((s) => <Kpi key={s} label={label(s)} value={d.review_status[s] ?? 0} sub="contract reviews" />)}
      </div>
      <Card title="Renewal timeline">
        <div className="timeline">
          {BUCKETS.map(([k, l]) => (
            <div key={k} className={`tl-col ${k}`}>
              <div className="tl-head">{l}</div>
              {d.contracts.filter((c) => c.bucket === k).map((c) => (
                <a key={c.id} href={`#/vendors/${c.id}`} className={`tl-item ${c.review_status === "approved" ? "ok" : "open"}`}>
                  <strong>{c.ref}</strong> {c.name}<span>{date(c.renewal_date)} · {label(c.review_status)}</span>
                </a>
              ))}
            </div>
          ))}
        </div>
      </Card>
      <Card title="Contracts">
        <table className="table">
          <thead><tr><th>Vendor</th><th>Tier</th><th>Status</th><th>Review</th><th>Last reviewed</th><th>Renewal</th><th>Missing clauses</th><th className="num">Risk</th>{canReview && <th />}</tr></thead>
          <tbody>
            {d.contracts.map((c) => (
              <Fragment key={c.id}>
                <tr>
                  <td><a href={`#/vendors/${c.id}`}><strong>{c.ref}</strong> {c.name}</a></td>
                  <td><Tier tier={c.tier} /></td>
                  <td><span className={`status ${c.status}`}>{label(c.status)}</span></td>
                  <td>{label(c.review_status)}<div className="muted small">{c.reviewer ?? ""}</div></td>
                  <td className="nowrap">{date(c.last_reviewed)}</td>
                  <td className="nowrap">{date(c.renewal_date)}<div className="muted small">{c.days_to_renewal === null ? "" : c.days_to_renewal < 0 ? "lapsed" : `${c.days_to_renewal} days`}</div></td>
                  <td className="small">{c.missing.length ? c.missing.map((m) => <span key={m} className="gap">{CLAUSE[m]}</span>) : <span className="ok-text">Complete</span>}</td>
                  <td className="num"><strong>{fmt(c.score)}</strong></td>
                  {canReview && <td><button className="ghost small" onClick={() => setOpen(open === c.id ? null : c.id)}>Review</button></td>}
                </tr>
                {open === c.id && <tr><td colSpan={9}><ReviewForm row={c} onDone={() => { setOpen(null); reload(); }} /></td></tr>}
              </Fragment>
            ))}
          </tbody>
        </table>
      </Card>
      <Card title="Clause coverage">
        <div className="coverage">
          {d.clause_coverage.map((c) => (
            <div key={c.clause} className="cov">
              <div className="cov-ring" style={{ background: `conic-gradient(var(--teal) ${c.pct * 3.6}deg, var(--line) 0)` }}><span>{fmt(c.pct, 0)}%</span></div>
              <div><strong>{c.label}</strong><div className="muted small">{c.have} of {c.applicable} contracts</div></div>
            </div>
          ))}
        </div>
      </Card>
      <Notice>{data.notice}</Notice>
    </>
  );
}
