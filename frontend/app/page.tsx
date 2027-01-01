"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
type Inspection = {
  public_id: string; category: string; inspection_mode: string; card_name: string | null;
  set_name?: string | null; status: string; risk_level: string; risk_score: number | null;
  quality_report?: { risk_assessment?: { status?: string }; marketplace?: { listings?: Listing[]; status?: string } };
  created_at: string;
};
type Listing = { title?: string; price?: string | number; currency?: string; seller_username?: string; seller_feedback_percentage?: number; url?: string };

const nav = [
  ["⌂", "Dashboard", "/", "active"], ["◈", "Card Inspection", "/inspection", ""],
  ["⌕", "Marketplace Intelligence", "#marketplace", ""], ["▤", "Bulk Listing Extraction", "#bulk", ""],
  ["▧", "Card Database", "#database", ""], ["▥", "Reports", "#reports", ""], ["⚙", "Settings", "#settings", ""],
];

function prettyStatus(value: string) {
  return value.replaceAll("_", " ").toLowerCase().replace(/^\w/, c => c.toUpperCase());
}
function dateLabel(value: string) {
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" }).format(new Date(value));
}
function CardThumb({ index }: { index: number }) {
  return <div className={`card-thumb thumb-${index % 4}`} aria-label="Card image unavailable"><span>CG</span><i>✦</i><small>IMAGE<br />UNAVAILABLE</small></div>;
}
function Icon({ children }: { children: React.ReactNode }) { return <span className="dash-icon" aria-hidden="true">{children}</span>; }

export default function Dashboard() {
  const [items, setItems] = useState<Inspection[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    fetch(`${API}/inspections`).then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then((data: Inspection[]) => setItems(Array.isArray(data) ? data : []))
      .catch(() => setNotice("Could not connect to inspection data. Start the local API to load your records."))
      .finally(() => setLoaded(true));
  }, []);

  const counts = useMemo(() => ({
    total: items.length,
    high: items.filter(x => /HIGH|RED|CRITICAL/i.test(x.risk_level || "")).length,
    review: items.filter(x => !/HIGH|RED|CRITICAL/i.test(x.risk_level || "") && /MEDIUM|AMBER|REVIEW|RECAPTURE/i.test(x.risk_level || "")).length,
    consistent: items.filter(x => ["LOW", "REFERENCE_CONSISTENT", "CONSISTENT"].includes((x.risk_level || "").toUpperCase())).length,
  }), [items]);
  const visible = items.filter(x => `${x.card_name || "Unnamed card"} ${x.set_name || ""} ${x.category}`.toLowerCase().includes(query.toLowerCase()));
  const listings = items.flatMap(item => (item.quality_report?.marketplace?.listings || []).map(listing => ({ ...listing, card: item.card_name || "Unnamed card", date: item.created_at })));
  const activityDays = useMemo(() => Array.from({ length: 7 }, (_, offset) => {
    const date = new Date(); date.setHours(0, 0, 0, 0); date.setDate(date.getDate() - (6 - offset));
    const count = items.filter(item => { const created = new Date(item.created_at); return created.getFullYear() === date.getFullYear() && created.getMonth() === date.getMonth() && created.getDate() === date.getDate(); }).length;
    return { label: new Intl.DateTimeFormat("en", { weekday: "short" }).format(date), count };
  }), [items]);
  const activityMax = Math.max(1, ...activityDays.map(day => day.count));
  const activityPoints = activityDays.map((day, i) => (i * (560 / 6)) + "," + (130 - (day.count / activityMax) * 110)).join(" ");
  const activityPath = activityDays.map((day, i) => (i ? "L" : "M") + (i * (560 / 6)) + " " + (130 - (day.count / activityMax) * 110)).join(" ");
  const activityArea = activityPath + " L560 145 L0 145 Z";
  const consistentDeg = counts.total ? counts.consistent / counts.total * 360 : 0;
  const reviewDeg = counts.total ? counts.review / counts.total * 360 : 0;
  const highDeg = counts.total ? counts.high / counts.total * 360 : 0;
  const riskGradient = "conic-gradient(#59b98a 0deg " + consistentDeg + "deg,#e7ae4e " + consistentDeg + "deg " + (consistentDeg + reviewDeg) + "deg,#e77976 " + (consistentDeg + reviewDeg) + "deg " + (consistentDeg + reviewDeg + highDeg) + "deg,#e9eaf0 " + (consistentDeg + reviewDeg + highDeg) + "deg 360deg)";

  function placeholder(name: string) { setNotice(`${name} is coming in a future milestone.`); window.setTimeout(() => setNotice(""), 3500); }
  const stats = [
    { label: "Total Inspections", value: counts.total, icon: "◈", tone: "blue", note: loaded ? "All recorded inspections" : "Loading records" },
    { label: "Reference Consistent", value: counts.consistent, icon: "✓", tone: "green", note: "Low risk or consistent" },
    { label: "Needs Review", value: counts.review, icon: "◷", tone: "amber", note: "Awaiting a human review" },
    { label: "High Risk", value: counts.high, icon: "⚠", tone: "red", note: "Elevated risk signals" },
  ];

  return <main className="dashboard-shell">
    <aside className="sidebar">
      <Link className="dash-brand" href="/"><span className="brand-symbol">C</span><span>CardGrade <em>AI</em><small>INTELLIGENCE PLATFORM</small></span></Link>
      <div className="nav-label">WORKSPACE</div>
      <nav>{nav.map(([icon, label, href, state]) => href.startsWith("#") ? <button className={`nav-link ${state}`} key={label} onClick={() => placeholder(label)}><Icon>{icon}</Icon>{label}{label === "Bulk Listing Extraction" && <span className="soon">SOON</span>}</button> : <Link className={`nav-link ${state}`} key={label} href={href}><Icon>{icon}</Icon>{label}</Link>)}</nav>
      <div className="sidebar-bottom"><div className="plan-card"><div className="plan-mark">✦</div><b>Your workspace</b><p>Inspection records are stored in your local CardGrade workspace.</p><Link href="/inspection">Open inspection <span>↗</span></Link></div><div className="user-row"><div className="avatar">CG</div><div><b>CardGrade User</b><small>Local workspace</small></div><span className="user-more">···</span></div></div>
    </aside>
    <section className="dashboard-main">
      <header className="dash-topbar"><div className="breadcrumb">Workspace <span>/</span> <b>Dashboard</b></div><div className="top-actions"><label className="global-search"><span>⌕</span><input aria-label="Search inspections" placeholder="Search inspections..." value={query} onChange={e => setQuery(e.target.value)} /><kbd>⌘ K</kbd></label><button className="icon-button" aria-label="Notifications" onClick={() => placeholder("Notifications")}>♧<i /></button><div className="top-avatar">CG</div></div></header>
      <div className="dashboard-content">
        <div className="welcome-row"><div><div className="overline">MONDAY, JANUARY 2, 2027 <span className="live-pill"><i /> LIVE WORKSPACE</span></div><h1>Good to see you.</h1><p>Here’s what’s happening across your card inspections.</p></div><Link href="/inspection" className="primary-action"><span>＋</span> Inspect a card</Link></div>
        {notice && <div className="dash-notice" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}
        <section className="stats-grid" aria-label="Inspection overview">{stats.map(s => <article className="stat-card" key={s.label}><div className={`stat-icon ${s.tone}`}>{s.icon}</div><div className="stat-label">{s.label}<span className="info-mark" title={s.note}>i</span></div><div className="stat-value">{loaded ? s.value : "—"}</div><div className="stat-note">{s.note}</div></article>)}</section>

        <section className="analytics-grid">
          <article className="dash-panel activity-panel"><div className="panel-head"><div><h2>Inspection activity</h2><p>Recent inspection records</p></div><span className="select-chip">Last 7 days</span></div><div className="activity-chart"><div className="chart-y"><span>{activityMax}</span><span>{Math.ceil(activityMax * .75)}</span><span>{Math.ceil(activityMax * .5)}</span><span>{Math.ceil(activityMax * .25)}</span><span>0</span></div><div className="chart-area"><div className="grid-lines"><i /><i /><i /><i /><i /></div><svg viewBox="0 0 560 145" preserveAspectRatio="none" role="img" aria-label="Inspection activity for the last seven days"><defs><linearGradient id="area" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#7267f0" stopOpacity=".22"/><stop offset="1" stopColor="#7267f0" stopOpacity="0"/></linearGradient></defs><path d={activityArea} fill="url(#area)"/><polyline points={activityPoints} fill="none" stroke="#786bf4" strokeWidth="2.5" vectorEffect="non-scaling-stroke"/></svg><div className="chart-x">{activityDays.map(day => <span key={day.label}>{day.label}</span>)}</div></div></div><div className="chart-caption"><span><i className="legend-dot violet" /> Inspections</span><small>Activity is based on available records</small></div></article>
          <article className="dash-panel risk-panel"><div className="panel-head"><div><h2>Risk distribution</h2><p>Across all inspections</p></div><button className="more-button" onClick={() => placeholder("Risk report")}>···</button></div><div className="risk-chart-wrap"><div className="donut" style={{ background: riskGradient }} aria-label={`Risk distribution for ${items.length} inspections`}><div><b>{loaded ? counts.total : "—"}</b><small>TOTAL</small></div></div><div className="risk-legend"><div><i className="legend-dot green-dot"/><span>Reference consistent</span><b>{counts.consistent}</b></div><div><i className="legend-dot amber-dot"/><span>Needs review</span><b>{counts.review}</b></div><div><i className="legend-dot red-dot"/><span>High risk</span><b>{counts.high}</b></div><div><i className="legend-dot gray-dot"/><span>Unclassified</span><b>{Math.max(0, counts.total - counts.consistent - counts.review - counts.high)}</b></div></div></div><p className="data-note">Risk labels reflect stored screening results, not authentication.</p></article>
        </section>

        <section className="lower-grid"><article className="dash-panel inspections-panel"><div className="panel-head"><div><h2>Recent inspections</h2><p>Your latest card review records</p></div><Link href="/inspection" className="text-link">View all <span>→</span></Link></div>{visible.length ? <div className="inspection-table"><div className="table-header"><span>CARD</span><span>INSPECTION DATE</span><span>STATUS</span><span>RISK</span><span /></div>{visible.slice(0, 5).map((item, i) => <div className="inspection-row" key={item.public_id}><CardThumb index={i}/><div className="card-title"><b>{item.card_name || "Unnamed card"}</b><small>{item.set_name || item.category.replaceAll("_", " ")}</small></div><span className="row-date">{dateLabel(item.created_at)}</span><span className={`status-tag ${/capture/i.test(item.status) ? "status-capture" : "status-review"}`}><i />{prettyStatus(item.status)}</span><span className={`risk-tag ${/HIGH|RED|CRITICAL/i.test(item.risk_level) ? "risk-high" : /LOW|CONSISTENT/i.test(item.risk_level) ? "risk-low" : "risk-mid"}`}>{prettyStatus(item.risk_level || "Not assessed")}</span><Link href={`/inspection?record=${encodeURIComponent(item.public_id)}`} className="row-arrow" aria-label={`Open ${item.card_name || "inspection"}`}>↗</Link></div>)}</div> : <div className="empty-inspections"><div className="empty-art">◈</div><b>{loaded ? (query ? "No matching inspections" : "No inspections yet") : "Loading your inspections…"}</b><p>{loaded ? (query ? "Try a different search." : "Start an inspection to see your records and activity here.") : "Connecting to your workspace."}</p>{loaded && !query && <Link href="/inspection" className="subtle-action">Create your first inspection <span>→</span></Link>}</div>}</article>
          <article className="dash-panel marketplace-panel" id="marketplace"><div className="panel-head"><div><h2>Marketplace activity</h2><p>Listings referenced in your inspections</p></div><button className="more-button" onClick={() => placeholder("Marketplace Intelligence")}>···</button></div>{listings.length ? <div className="market-list">{listings.slice(0, 4).map((listing, i) => <div className="market-row" key={`${listing.title}-${i}`}><div className="market-icon">↗</div><div className="market-info"><b>{listing.title || listing.card}</b><small>{listing.seller_username ? `Seller · ${listing.seller_username}` : listing.card} · {dateLabel(listing.date)}</small></div><div className="market-price">{listing.price != null ? `${listing.currency || ""} ${listing.price}` : "Price n/a"}{listing.url && <a href={listing.url} target="_blank" rel="noreferrer">View listing ↗</a>}</div></div>)}</div> : <div className="market-empty"><span>⌕</span><b>No listing activity yet</b><p>Marketplace references appear here when they’re returned with an inspection.</p><button onClick={() => placeholder("Marketplace Intelligence")}>Explore marketplace <span>→</span></button></div>}<div className="market-foot">Marketplace references are evidence context, not authenticity confirmation.</div></article></section>
        <section className="quick-section"><div><div className="quick-overline">MOVE YOUR WORK FORWARD</div><h2>Quick actions</h2></div><div className="quick-grid"><Link href="/inspection" className="quick-card"><span className="quick-icon purple">＋</span><span><b>Inspect Card</b><small>Start a new card review</small></span><i>↗</i></Link><button className="quick-card" onClick={() => placeholder("Marketplace Intelligence")}><span className="quick-icon blue">⌕</span><span><b>Search Marketplace</b><small>Find comparable listings</small></span><i>↗</i></button><button className="quick-card" onClick={() => placeholder("Import Listings")}><span className="quick-icon orange">⇧</span><span><b>Import Listings</b><small>Coming in a future milestone</small></span><i>↗</i></button></div></section>
        <footer className="dash-footer"><span>CardGrade AI · Local workspace</span><span>Screening insights support review and do not establish authenticity.</span></footer>
      </div>
    </section>
  </main>;
}
