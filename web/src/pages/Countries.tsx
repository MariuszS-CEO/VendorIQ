import { api } from "../api";
import { Bar, Card, Loading, Notice, PageHead, fmt, label, useLoad } from "../ui";

export default function Countries() {
  const { data, error } = useLoad(api.countries);
  if (!data) return <Loading error={error} />;
  const d = data.data;
  const dims = Object.entries(d.table.dimensions);
  return (
    <>
      <PageHead title="Country risk analysis" sub={`Jurisdiction table ${d.table.id} · ${d.table.version}`} />
      <p className="banner">{d.table.notice}</p>
      <Card title="Jurisdiction exposure">
        <table className="table">
          <thead>
            <tr>
              <th>Jurisdiction</th><th>Regime</th><th>Country score</th>
              {dims.map(([k, v]) => <th key={k} className="num" title={v.label}>{label(k).replace("Government access", "Gov. access").replace("Data protection", "Data prot.")}<span className="sub">×{v.weight}</span></th>)}
              <th className="num">Vendors</th><th className="num">Sensitive</th><th>Footprint</th>
            </tr>
          </thead>
          <tbody>
            {d.jurisdictions.map((j) => (
              <tr key={j.code}>
                <td><strong>{j.name}</strong> <span className="muted">{j.code}</span>{j.restricted && <span className="flag esc">restricted</span>}<span className="sub">{j.region}</span></td>
                <td><span className={`regime ${j.regime}`}>{label(j.regime)}</span></td>
                <td><div className="score-cell"><strong>{fmt(j.score)}</strong><Bar value={j.score} /></div></td>
                {dims.map(([k]) => <td key={k} className="num">{fmt(j.dimensions[k], 0)}</td>)}
                <td className="num">{j.vendors.length} <span className="muted">({fmt(j.share_pct, 0)}%)</span></td>
                <td className="num">{j.sensitive_vendors}</td>
                <td>{j.vendors.map((v) => <span key={v.ref} className="fp" title={v.name}>{v.ref} {v.role === "hq" ? "HQ" : v.role === "processing" ? "processing" : "sub-processor"}</span>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <div className="grid-2">
        <Card title="Vendor country exposure">
          <p className="muted small">0.7 × riskiest jurisdiction in the footprint + 0.3 × footprint average, then country rules.</p>
          <ul className="barlist">
            {d.vendors.map((v) => (
              <li key={v.ref}>
                <span className="bl-name"><strong>{v.ref}</strong> {v.name}</span>
                <Bar value={v.country} wide />
                <span className="bl-val">{fmt(v.country)}</span>
                <span className="bl-tags">{v.rules.map((r) => <code key={r}>{r}</code>)}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Concentration">
          <ul className="barlist">
            {[...d.jurisdictions].sort((a, b) => b.vendors.length - a.vendors.length).map((j) => (
              <li key={j.code}>
                <span className="bl-name"><strong>{j.code}</strong> {j.name}</span>
                <Bar value={j.share_pct} tone="medium" wide />
                <span className="bl-val">{fmt(j.share_pct, 0)}%</span>
                <span className="bl-tags muted small">{j.vendors.length} vendors</span>
              </li>
            ))}
          </ul>
          <p className="muted small">Share of the portfolio with any presence (HQ, processing or sub-processor) in each jurisdiction.</p>
        </Card>
      </div>
      <Notice>{data.notice}</Notice>
    </>
  );
}
