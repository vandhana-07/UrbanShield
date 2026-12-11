import "@fontsource-variable/plus-jakarta-sans";
import {
  ArrowDownToLine, ArrowRight, ArrowUpRight, CalendarDays, CircleHelp, Database, Droplets,
  GitCompareArrows, Map, MapPin, Minus, Plus, ShieldCheck, SlidersHorizontal, UsersRound, Wallet,
} from "lucide-react";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import ReplayMap from "./ReplayMap";
import { fetchReplay } from "./replayData";
import "./styles.css";

const DEFAULT_LIMITS = { crews: 4, pumps: 6, budget: 500000 };
const DEFAULT_RADIUS = 250;
const EVENT_OPTIONS = {
  "chennai-2015": "Chennai floods · 2015",
  "chennai-2023": "Cyclone Michaung · 2023",
};
const PLANS = {
  greedy: { title: "Highest priority first", short: "Priority first", description: "Takes sites in priority order whenever they fit the remaining caps." },
  optimized: { title: "Priority solver", short: "Priority solver", description: "Maximizes the combined priority score under the caps." },
  population_aware: { title: "Population-aware solver", short: "Population-aware", description: "Maximizes priority scores weighted by the estimated residents near each site." },
};
const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
});
const people = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const eventDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const fields = [
  { key: "crews", label: "Response crews", icon: UsersRound, step: 1 },
  { key: "pumps", label: "Portable pumps", icon: Droplets, step: 1 },
  { key: "budget", label: "Budget cap (₹)", icon: Wallet, step: 50000 },
];

function exportReplay(result) {
  const { event, limits, locations, plans } = result;
  const columns = [
    "event", "rainfall_date_ist", "zone_id", "location", "hazard_category", "rainfall_mm",
    "priority_score", "extent_distance_m", "reference_radius_m", "reference_match", "crew_cap", "pump_cap", "budget_cap_inr",
    "greedy_crews", "greedy_pumps", "greedy_cost_inr",
    "solver_crews", "solver_pumps", "solver_cost_inr",
    "population_year", "population_radius_m", "estimated_nearby_residents",
    "population_aware_crews", "population_aware_pumps", "population_aware_cost_inr",
  ];
  const rows = locations.map((site) => {
    const greedy = plans.greedy.assignments[site.zone_id];
    const optimized = plans.optimized.assignments[site.zone_id];
    const aware = plans.population_aware.assignments[site.zone_id];
    return [
      event.id, event.rainfall_date, site.zone_id, site.zone_name, site.hazard_category,
      site.rainfall_mm, site.priority_score, site.extent_distance_m, result.reference_radius_m,
      site.matches_reference, limits.crews, limits.pumps, limits.budget,
      greedy?.crews ?? 0, greedy?.pumps ?? 0, greedy?.budget ?? 0,
      optimized?.crews ?? 0, optimized?.pumps ?? 0, optimized?.budget ?? 0,
      result.population.year, result.population.radius_m, site.nearby_population,
      aware?.crews ?? 0, aware?.pumps ?? 0, aware?.budget ?? 0,
    ];
  });
  const csv = [columns, ...rows].map((row) => row.map((value) => `"${String(value).replaceAll('"', '""')}"`).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const download = document.createElement("a");
  download.href = url;
  download.download = `urbanshield-${event.id}.csv`;
  document.body.append(download);
  download.click();
  download.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Sidebar() {
  const [active, setActive] = useState(() => window.location.hash || "#flood-replay");
  useEffect(() => {
    function update() { setActive(window.location.hash || "#flood-replay"); }
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const links = [
    { hash: "#flood-replay", label: "Flood replay", icon: Map },
    { hash: "#compare-plans", label: "Compare plans", icon: GitCompareArrows },
    { hash: "#data-methods", label: "Data & methods", icon: Database },
  ];
  return (
    <aside className="sidebar">
      <a className="brand" href="#flood-replay">
        <span className="brand-mark"><ShieldCheck size={22} strokeWidth={1.9} /></span>
        <span>UrbanShield<small>Flood response lab</small></span>
      </a>
      <nav aria-label="Workspace">
        {links.map(({ hash, label, icon: Icon }) => (
          <a href={hash} key={hash} aria-current={active === hash ? "location" : undefined}><Icon size={18} /> {label}</a>
        ))}
      </nav>
      <a className="repo-link" href="https://github.com/vandhana-07/UrbanShield" target="_blank" rel="noreferrer">
        Project repository <ArrowUpRight size={14} />
      </a>
    </aside>
  );
}

function LimitsForm({ draft, setDraft, onApply, loading, limits }) {
  function adjust(key, amount) {
    setDraft((current) => ({ ...current, [key]: Math.max(0, Math.min(2_147_483_647, (Number(current[key]) || 0) + amount)) }));
  }

  return (
    <form className="panel resource-panel" onSubmit={(event) => {
      event.preventDefault();
      onApply(Object.fromEntries(fields.map(({ key }) => [key, Number(draft[key])])));
    }}>
      <div className="resource-heading">
        <span className="panel-icon"><SlidersHorizontal size={18} /></span>
        <div><h2>Resource limits</h2><p>One set of limits for all three plans.</p></div>
      </div>
      <div className="fields">
        {fields.map(({ key, label, icon: Icon, step }) => (
          <div className="resource-field" key={key}>
            <label htmlFor={key}><Icon size={15} />{label}</label>
            <div className="stepper">
              <button type="button" aria-label={`Decrease ${label}`} onClick={() => adjust(key, -step)}><Minus size={14} /></button>
              <input
                id={key} type="number" min="0" max={2_147_483_647} required
                value={draft[key]} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
              />
              <button type="button" aria-label={`Increase ${label}`} onClick={() => adjust(key, step)}><Plus size={14} /></button>
            </div>
          </div>
        ))}
      </div>
      <div className="form-actions">
        <button className="button button-primary" disabled={loading}>
          {loading ? "Comparing plans…" : "Compare plans"} <ArrowRight size={16} />
        </button>
        <button className="button button-subtle" type="button" onClick={() => setDraft({ ...DEFAULT_LIMITS })}>Reset inputs</button>
      </div>
      {limits && <p className="applied">Applied · {limits.crews} crews · {limits.pumps} pumps · {rupees.format(limits.budget)}</p>}
    </form>
  );
}

function SiteDetail({ site, plan, planKey, populationRadius, limits }) {
  const assignment = plan.assignments[site.zone_id];
  const remaining = {
    crews: limits.crews - plan.crews_used,
    pumps: limits.pumps - plan.pumps_used,
    budget: limits.budget - plan.budget_used,
  };
  const missing = ["crews", "pumps", "budget"].filter((key) => site.requirements[key] > remaining[key]);
  const reason = missing.map((key) => {
    const needed = site.requirements[key];
    return key === "budget"
      ? `${rupees.format(needed)} needed, ${rupees.format(remaining[key])} left`
      : `${needed} ${key} needed, ${remaining[key]} left`;
  }).join(" · ");
  return (
    <section className="panel site-panel" aria-live="polite">
      <div className="site-context"><MapPin size={15} /><span>{site.zone_id}</span></div>
      <h2>{site.zone_name}</h2>
      <p className={site.matches_reference ? "extent-text positive" : "extent-text"}>
        {site.in_mapped_extent ? "Inside the mapped extent" : `${Math.round(site.extent_distance_m)} m from the mapped extent`}
      </p>
      <dl className="site-facts">
        <div><dt>ERA5 rainfall</dt><dd>{site.rainfall_mm.toFixed(1)} mm</dd></div>
        <div><dt>Priority score</dt><dd>{site.priority_score.toFixed(2)} / 1</dd></div>
        <div><dt>Est. residents within {populationRadius} m</dt><dd>{people.format(site.nearby_population)}</dd></div>
      </dl>
      <p className="site-assignment">
        <strong>{PLANS[planKey].title}</strong>
        {assignment
          ? `${assignment.crews} ${assignment.crews === 1 ? "crew" : "crews"} · ${assignment.pumps} ${assignment.pumps === 1 ? "pump" : "pumps"} · ${rupees.format(assignment.budget)}`
          : reason ? `Unassigned · ${reason}` : "Unassigned"}
      </p>
    </section>
  );
}

function ResultCard({ label, value, detail, icon: Icon }) {
  return (
    <div className="panel result-card">
      <div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>
      <span className="result-icon"><Icon size={19} /></span>
    </div>
  );
}

function PlanCard({ planKey, plan }) {
  return (
    <article className={`panel plan-card plan-${planKey}`}>
      <h3>{PLANS[planKey].title}</h3>
      <p>{PLANS[planKey].description}</p>
      <div className="plan-score">
        <span>Population-weighted priority</span><strong>{plan.weighted_priority_coverage_pct.toFixed(2)}%</strong>
      </div>
      <div className="progress" aria-hidden="true"><span style={{ width: `${plan.weighted_priority_coverage_pct}%` }} /></div>
      <dl className="plan-facts">
        <div><dt>Reference sites assigned</dt><dd>{plan.reference_sites_assigned} / {plan.reference_sites_total}</dd></div>
        <div><dt>All sites assigned</dt><dd>{plan.sites_assigned}</dd></div>
        <div><dt>Priority score covered</dt><dd>{plan.priority_coverage_pct.toFixed(2)}%</dd></div>
        <div><dt>Est. residents near assigned sites</dt><dd>{people.format(plan.nearby_residents_assigned)}</dd></div>
        <div><dt>Est. residents near assigned reference sites</dt><dd>{people.format(plan.nearby_residents_at_reference_sites)}</dd></div>
        <div><dt>Crews / pumps</dt><dd>{plan.crews_used} / {plan.pumps_used}</dd></div>
        <div><dt>Planned cost</dt><dd>{rupees.format(plan.budget_used)}</dd></div>
      </dl>
    </article>
  );
}

function SiteTable({ locations, plans, inspect }) {
  const [filter, setFilter] = useState("all");
  const displayed = locations.filter((site) => {
    if (filter === "mapped") return site.matches_reference;
    if (filter === "assigned") return Object.values(plans).some((plan) => plan.assignments[site.zone_id]);
    return true;
  });
  return (
    <div className="panel table-panel">
      <div className="table-heading">
        <h3>Site-by-site comparison</h3>
        <select value={filter} aria-label="Filter study sites" onChange={(event) => setFilter(event.target.value)}>
          <option value="all">All sites</option>
          <option value="mapped">Reference matches</option>
          <option value="assigned">Assigned in any plan</option>
        </select>
      </div>
      <div className="table-scroll">
        <table>
          <thead><tr>
            <th scope="col">Site</th><th scope="col">Priority score</th><th scope="col">Extent distance</th><th scope="col">Est. nearby residents</th>
            {Object.entries(PLANS).map(([key, plan]) => <th key={key} scope="col">{plan.short}</th>)}
          </tr></thead>
          <tbody>
            {displayed.map((site) => (
              <tr key={site.zone_id}>
                <th scope="row"><button type="button" onClick={() => inspect(site.zone_id)}>{site.zone_name}</button></th>
                <td>{site.priority_score.toFixed(2)}</td>
                <td>{site.in_mapped_extent ? "Inside" : `${Math.round(site.extent_distance_m)} m`}</td>
                <td>{people.format(site.nearby_population)}</td>
                {Object.keys(PLANS).map((key) => <td key={key}>{plans[key].assignments[site.zone_id] ? "Assigned" : "Unassigned"}</td>)}
              </tr>
            ))}
            {!displayed.length && <tr><td colSpan="7">No sites match this filter.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function DataMethods({ event, population }) {
  return (
    <section className="content-section" id="data-methods">
      <h2>Data &amp; methods</h2>
      <div className="method-grid">
        <div className="panel method-card">
          <Droplets size={19} />
          <h3>Rainfall &amp; hazard inputs</h3>
          <p>ERA5 precipitation on {eventDate.format(new Date(event.rainfall_date))} IST at the nearest grid cells and UrbanShield’s bundled hazard categories. Event survey depth is omitted.</p>
          <a href={event.rainfall_source_url} target="_blank" rel="noreferrer">{event.rainfall_source} <ArrowUpRight size={13} /></a>
          {event.id === "chennai-2015" && (
            <>
              <p>For comparison, IMD measured 490 mm at Tambaram in the 24 hours ending at 08:30 IST on 2 December 2015.</p>
              <a href="https://rcc.imdpune.gov.in/products/Climate_Diagnostic_Bulletins/cdbi_dec_2015.pdf#page=21" target="_blank" rel="noreferrer">IMD station bulletin <ArrowUpRight size={13} /></a>
            </>
          )}
        </div>
        <div className="panel method-card">
          <Map size={19} />
          <h3>Satellite reference</h3>
          <p>{event.extent_description ?? `Distances use class ${event.extent_pixel_class} of the 2015 NRSC archive.`} Both references are applied after allocation. Areas outside the reference may also have flooded.</p>
          <a href={event.extent_source_url} target="_blank" rel="noreferrer">{event.extent_source} <ArrowUpRight size={13} /></a>
        </div>
        <div className="panel method-card">
          <UsersRound size={19} />
          <h3>Residential population</h3>
          <p>{population.year} WorldPop estimates inside {population.radius_m} m of each site. The population-aware solver weights priority by these estimates. Counts describe residents near sites. Actual flood exposure and response outcomes require separate evidence.</p>
          <a href={population.source_url} target="_blank" rel="noreferrer">{population.source} <ArrowUpRight size={13} /></a>
        </div>
        <div className="panel method-card">
          <CircleHelp size={19} />
          <h3>Interpreting the plans</h3>
          <p>All plans use the same priority scores and modeled resource costs. Use the reference radius to test which conclusions hold when the comparison distance changes.</p>
          <a href="https://github.com/vandhana-07/UrbanShield" target="_blank" rel="noreferrer">Project and source code <ArrowUpRight size={13} /></a>
        </div>
      </div>
    </section>
  );
}

function App() {
  const [eventId, setEventId] = useState("chennai-2015");
  const [mapPlan, setMapPlan] = useState("optimized");
  const [draft, setDraft] = useState(DEFAULT_LIMITS);
  const [requestLimits, setRequestLimits] = useState({ ...DEFAULT_LIMITS, radius_m: DEFAULT_RADIUS });
  const [loadedResult, setResult] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function loadReplay() {
      setLoading(true);
      setError("");
      try {
        const replay = await fetchReplay(eventId, requestLimits, controller.signal);
        setResult(replay);
        setSelectedId((current) => current ?? replay.locations[0].zone_id);
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure.message);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    loadReplay();
    return () => controller.abort();
  }, [eventId, requestLimits]);

  const result = loadedResult?.event.id === eventId ? loadedResult : null;
  const currentSite = result?.locations.find(({ zone_id }) => zone_id === selectedId);
  const highlighted = result?.plans[mapPlan];

  function inspectSite(siteId) {
    setSelectedId(siteId);
    document.getElementById("flood-replay").scrollIntoView();
  }

  return (
    <>
      <a href="#flood-replay" className="skip-link">Skip to content</a>
      <Sidebar />
      <div className="workspace">
        <header className="topbar">
          <div className="topbar-location"><MapPin size={16} /> Chennai, India</div>
          <button className="button button-outline" type="button" disabled={!result} onClick={() => exportReplay(result)}>
            <ArrowDownToLine size={16} /> Export CSV
          </button>
        </header>
        <main id="flood-replay" className="main">
          <header className="page-heading">
            <div><h1>Chennai flood replay</h1><p>Compare three ways to allocate limited crews, pumps, and funding.</p></div>
            <label className="event-chip"><CalendarDays size={15} /><span className="sr-only">Flood event</span>
              <select value={eventId} onChange={(event) => setEventId(event.target.value)}>
                {Object.entries(EVENT_OPTIONS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </label>
          </header>
          {error && (
            <div className="error-panel" role="alert">
              {error}{result && " Showing the last completed comparison."}
              <button type="button" onClick={() => setRequestLimits({ ...requestLimits })}>Retry</button>
            </div>
          )}
          <div className="workspace-grid">
            <section className="panel map-panel" aria-labelledby="map-title">
              <div className="map-header">
                <div><h2 id="map-title">Study area</h2><p>Greater Chennai · {result ? `${result.locations.length} study sites` : "Historical replay"}</p></div>
                <div className="map-options">
                  <label className="map-radius">Highlight plan
                    <select value={mapPlan} onChange={(event) => setMapPlan(event.target.value)}>
                      {Object.entries(PLANS).map(([key, plan]) => <option value={key} key={key}>{plan.short}</option>)}
                    </select>
                  </label>
                  <label className="map-radius">Reference radius
                    <select
                      value={requestLimits.radius_m}
                      disabled={loading}
                      onChange={(event) => setRequestLimits({ ...requestLimits, radius_m: Number(event.target.value) })}
                    >
                      <option value={0}>Exact overlap</option>
                      <option value={250}>250 m</option>
                      <option value={500}>500 m</option>
                    </select>
                  </label>
                </div>
              </div>
              {result
                ? <ReplayMap locations={result.locations} selectedId={selectedId} onSelect={setSelectedId} assignments={highlighted.assignments} radius={result.reference_radius_m} />
                : <div className="map-placeholder" role="status">{loading ? `Loading ${EVENT_OPTIONS[eventId]}…` : "The replay is unavailable."}</div>}
              <div className="map-legend">
                <span><i className="legend-mapped" /> {result?.reference_radius_m ? `Within ${result.reference_radius_m} m of extent` : "Inside mapped extent"}</span>
                <span><i className="legend-other" /> Other study site</span>
                <span><i className="legend-assigned" /> Assigned by highlighted plan</span>
              </div>
            </section>
            <div className="controls-column">
              <LimitsForm draft={draft} setDraft={setDraft} onApply={(limits) => setRequestLimits({ ...requestLimits, ...limits })} loading={loading} limits={result?.limits} />
              {currentSite && <SiteDetail site={currentSite} plan={highlighted} planKey={mapPlan} populationRadius={result.population.radius_m} limits={result.limits} />}
            </div>
          </div>
          {result && (
            <>
              <section id="compare-plans" className="content-section" aria-live="polite" aria-busy={loading}>
                <header className="section-heading">
                  <div><h2>Compare plans</h2><p>Same study sites, costs, and resource limits.</p></div>
                  <div className="comparison-note">
                    <span>Rainfall · {eventDate.format(new Date(result.event.rainfall_date))} IST</span>
                    {result.event.extent_date && <span>Satellite · {eventDate.format(new Date(result.event.extent_date))}</span>}
                  </div>
                </header>
                <div className="result-grid">
                  <ResultCard label="Est. residents near assigned sites" value={people.format(highlighted.nearby_residents_assigned)} detail={PLANS[mapPlan].title} icon={UsersRound} />
                  <ResultCard label="Reference sites assigned" value={`${highlighted.reference_sites_assigned} / ${highlighted.reference_sites_total}`} detail={PLANS[mapPlan].title} icon={MapPin} />
                  <ResultCard label="Planned cost" value={rupees.format(highlighted.budget_used)} detail={`Cap ${rupees.format(result.limits.budget)}`} icon={Wallet} />
                </div>
                <div className="plan-grid">
                  {Object.keys(PLANS).map((key) => <PlanCard key={key} planKey={key} plan={result.plans[key]} />)}
                </div>
                <SiteTable locations={result.locations} plans={result.plans} inspect={inspectSite} />
              </section>
              <DataMethods event={result.event} population={result.population} />
            </>
          )}
        </main>
      </div>
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
