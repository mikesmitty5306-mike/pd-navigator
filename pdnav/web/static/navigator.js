"use strict";
const data = JSON.parse(document.getElementById("data").textContent);
const el = (id) => document.getElementById(id);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
// Keep verbatim titles and quotations at their source. Registry summaries
// and criteria use "level" for clinical scales in the reader's view.
const hasClinicalTerm = (value) => /\bgrades?\b/i.test(value || "");
const readerText = (value) => (value || "").replace(/\bgrade(s?)\b/gi, "level$1");
const fmt = (n) => Number(n).toLocaleString();
const label = (s) =>
  String(s ?? "")
    .replaceAll("_", " ")
    .toLowerCase();
const reg = (id) => "https://clinicaltrials.gov/study/" + encodeURIComponent(id);
const link = (url, title) =>
  /^https?:\/\//i.test(url || "")
    ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(title) + "</a>"
    : esc(title);
const memo = {
  get(k) {
    try {
      return localStorage.getItem("pdnav." + k);
    } catch {
      return null;
    }
  },
  set(k, v) {
    try {
      localStorage.setItem("pdnav." + k, v);
    } catch {}
  },
};
const bar = (name, n, max) =>
  '<div class="barrow"><span>' +
  esc(name) +
  '</span><span class="track"><i style="width:' +
  Math.min(100, (100 * n) / (max || 1)) +
  '%"></i></span><span class="mono">' +
  fmt(n) +
  "</span></div>";
const bars = (obj) =>
  Object.entries(obj)
    .map(([k, v]) => bar(k, v, Math.max(...Object.values(obj))))
    .join("");
const norm = (s) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
let trials = [],
  byId = new Map(),
  places = [],
  origin = null,
  shown = 25;
const fitLabels = {
  likely_eligible: "Likely eligible",
  check_with_team: "Check with the study team",
  likely_excluded: "Likely excluded",
};
async function unpack(base64) {
  const bytes = Uint8Array.from(atob(base64), (s) => s.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
}
function phoneLayout() {
  const frame = el("frame");
  return (
    frame.classList.contains("phone") ||
    (!frame.classList.contains("site") && matchMedia("(max-width:640px)").matches)
  );
}
function nav() {
  let id = location.hash.slice(1) || "top";
  if (id === "research") {
    id = "grades";
    location.replace("#grades");
  }
  if (!["top", "grades", "home", "find", "details", "about"].includes(id)) id = "top";
  document.querySelectorAll("main section").forEach((s) => s.classList.toggle("current", s.id === id));
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.hash === "#" + id));
  el("mode").textContent = phoneLayout() ? "Website" : "Phone app";
  if (phoneLayout()) {
    document.querySelector(".canvas").scrollTop = 0;
    window.scrollTo(0, 0);
  }
}
window.addEventListener("hashchange", nav);
function theme(dark) {
  document.body.classList.toggle("dark", dark);
  el("theme").textContent = dark ? "Light theme" : "Dark theme";
}
theme(
  memo.get("dark") === null ? matchMedia("(prefers-color-scheme: dark)").matches : memo.get("dark") === "1",
);
el("theme").onclick = () => {
  theme(!document.body.classList.contains("dark"));
  memo.set("dark", document.body.classList.contains("dark") ? "1" : "0");
};
el("mode").onclick = () => {
  const phone = !phoneLayout();
  el("frame").classList.toggle("phone", phone);
  el("frame").classList.toggle("site", !phone);
  nav();
};
function home() {
  const s = data.stats;
  el("totals").innerHTML = [
    [s.articles, "papers and preprints"],
    [s.trials, "registered studies"],
    [s.open_trials, "open or opening"],
    [s.preprints, "preprints"],
  ]
    .map(([n, l]) => '<div class="metric"><strong>' + fmt(n) + "</strong><span>" + l + "</span></div>")
    .join("");
  el("funnel").innerHTML = bars(data.funnel);
  el("evidence").innerHTML =
    bars(Object.fromEntries(Object.entries(data.evidence).map(([k, v]) => [label(k), v]))) ||
    "Awaiting literature.";
  const colors = {
      general_pd: "var(--bar)",
      genetic_pd: "var(--gold)",
      early_onset: "var(--rose)",
      prodromal: "var(--muted)",
    },
    years = {};
  data.years.forEach(([y, c, n]) => {
    (years[y] ??= {})[c] = n;
  });
  const max = Math.max(1, ...Object.values(years).map((o) => Object.values(o).reduce((a, b) => a + b, 0)));
  el("year-chart").innerHTML =
    '<div class="yearplot">' +
    Object.entries(years)
      .map(
        ([y, o]) =>
          '<div style="height:100%" title="' +
          y +
          '">' +
          Object.entries(o)
            .map(
              ([c, n]) =>
                '<i style="background:' +
                colors[c] +
                ";height:" +
                (100 * n) / max +
                '%" title="' +
                y +
                " " +
                label(c) +
                " " +
                n +
                '"></i>',
            )
            .join("") +
          "</div>",
      )
      .join("") +
    '</div><div class="legend">' +
    Object.entries(colors)
      .map(([k, v]) => '<span><i style="background:' + v + '"></i>' + label(k) + "</span>")
      .join("") +
    "</div>";
  el("year-table").innerHTML =
    "<table><tr><th>Year</th><th>Category</th><th>Papers</th></tr>" +
    data.years
      .map(([y, c, n]) => "<tr><td>" + y + "</td><td>" + label(c) + "</td><td>" + fmt(n) + "</td></tr>")
      .join("") +
    "</table>";
  el("history").innerHTML =
    data.history
      .map(
        (r) =>
          "<p>" +
          esc(r.source) +
          " · " +
          esc(r.started_at) +
          " · " +
          esc(r.status) +
          " · " +
          fmt(r.n_items) +
          "</p>",
      )
      .join("") || "No runs yet.";
  el("stamp").textContent =
    "Data updated " + (data.updated ? new Date(data.updated).toLocaleString() : "· awaiting first ingest");
  el("local-links").innerHTML = data.private
    ? '<a href="/articles">Full research library</a> · <a href="/setup">Phone notification setup</a>'
    : "";
}
function researchCard(g) {
  return (
    "<article><h3>" +
    esc(g.name) +
    "</h3>" +
    (g.stage
      ? '<p class="stage"><strong class="grade-badge">' + esc(g.grade) + "</strong> · <strong>" +
        esc(g.stage) + "</strong>: " + esc(g.stageReason) + "</p>"
      : "") +
    "<p><strong>" +
    fmt(g.trialRecord.active) +
    (g.trialRecord.active === 1 ? " active trial" : " active trials") +
    "</strong> counted in the evidence score · Furthest phase: " +
    esc(g.furthestPhase) +
    "</p><p>Research momentum: " +
    esc(g.momentumText) +
    "</p><p>" +
    esc(g.description) +
    "</p><details><summary>How this is measured</summary>" +
    (g.stage
      ? "<p>" +
        (g.kind === "symptomatic" ? "Symptom benefit" : "Research") +
        " score: " +
        g.success +
        "/100" +
        (g.limited ? " · Fewer than three human findings counted" : "") +
        "</p>"
      : "") +
    "<p>Human findings supply half the score. Lab findings and trial progress each supply a quarter.</p>" +
    bar("Findings in people", g.clinSupport, 100) +
    "<p>" +
    esc(g.clinicalExplanation) +
    "</p>" +
    bar("Lab findings", g.preSupport, 100) +
    "<p>" +
    esc(g.labExplanation) +
    "</p>" +
    bar("Trial progress", g.trialRecord.score, 100) +
    "<p>" +
    esc(g.trialExplanation) +
    "</p>" +
    g.trialRecord.stopped
      .map((s) => "<p>" + link(reg(s.id), s.id) + " · " + esc(readerText(s.reason)) + "</p>")
      .join("") +
    "</details><details><summary>Reading list (" +
    fmt(g.articles) +
    " papers)</summary>" +
    ["clinical", "lab"]
      .map(
        (k) =>
          "<h3>" +
          (k === "clinical" ? "Human reading list" : "Lab reading list") +
          "</h3><p>" +
          Object.entries(g[k])
            .map(([key, n]) => fmt(n) + " " + key)
            .join(" · ") +
          "</p>" +
          g.papers
            .filter((a) => a.kind === k)
            .map(
              (a) =>
                '<div class="paper">' +
                link(a.url, hasClinicalTerm(a.title) ? "Read the original study title" : a.title) +
                '<div class="meta">' +
                esc(a.year) +
                " · " +
                (a.countedOutcome
                  ? "Counted as " + esc(a.countedOutcome)
                  : a.disposition === "reading only"
                    ? "Reading only"
                    : "Reading only · " + esc(a.disposition)) +
                (a.preprint ? " · preprint" : "") +
                " · " +
                esc(readerText(a.tags.join(", "))) +
                "</div>" +
                (hasClinicalTerm(a.quote)
                  ? link(a.url, "Read the finding in the original paper")
                  : esc(a.quote)) +
                "</div>",
            )
            .join("") +
          (data.private
            ? '<a href="/articles?mechanism=' + g.id + "&kind=" + k + '">All ' + k + " records</a>"
            : ""),
      )
      .join("") +
    "</details></article>"
  );
}
function research() {
  for (const [kind, id] of Object.entries({
    mechanism: "mechanism-list",
    symptomatic: "symptom-research",
    biomarker: "biomarker-research",
  })) {
    el(id).innerHTML = data.research
      .filter((g) => g.kind === kind)
      .map(researchCard)
      .join("");
  }
}
function dist(s) {
  if (!origin || s.lat == null || s.lon == null) return Infinity;
  const rad = Math.PI / 180,
    [lat, lon] = origin;
  const a =
    Math.sin(((s.lat - lat) * rad) / 2) ** 2 +
    Math.cos(lat * rad) * Math.cos(s.lat * rad) * Math.sin(((s.lon - lon) * rad) / 2) ** 2;
  return (12742 * Math.asin(Math.sqrt(Math.min(1, a)))) / (el("unit").value === "mi" ? 1.609344 : 1);
}
function watchButton(id) {
  const watched = data.private ? data.watched.includes(id) : memo.get("watch." + id) === "1";
  return (
    '<button class="watch" data-watch="' +
    esc(id) +
    '">' +
    (watched ? (data.private ? "Watched" : "Saved on device") : "Watch") +
    "</button>"
  );
}
function summary(t, d) {
  return (
    "<strong>" +
    esc(hasClinicalTerm(t.title) ? "Study " + t.id : t.title) +
    '</strong><div class="meta">' +
    esc(t.id) +
    " · " +
    esc(t.phase) +
    " · " +
    esc(label(t.status)) +
    " · " +
    fitLabels[t.fit] +
    (Number.isFinite(d) ? " · " + d.toFixed(1) + " " + el("unit").value : "") +
    (t.results ? " · Results posted" : "") +
    "</div>"
  );
}
const sortedSites = (t) => [...t.sites].sort((a, b) => dist(a) - dist(b));
function detail(t) {
  const sites = sortedSites(t);
  const contacts = (cs) =>
    cs.map((c) => [c.name, c.phone, c.email].filter(Boolean).map(esc).join(" · ")).join("<br>");
  const recipient =
    [...t.contacts, ...sites.flatMap((s) => s.contacts || [])].find((c) => c.email)?.email || "";
  const mail =
    "mailto:" +
    encodeURIComponent(recipient) +
    "?subject=" +
    encodeURIComponent("Inquiry about " + t.id) +
    "&body=" +
    encodeURIComponent(
      "Hello,\n\nI would like to ask about screening for " +
        t.title +
        " (" +
        t.id +
        ").\n\nAbout me\nDiagnosis: Parkinson’s disease\nDiagnosis year: \nAge: \nCity: \nTreating neurologist: \n\nThank you.",
    );
  return (
    "<p>" +
    esc(readerText(t.summary)) +
    "</p><p>" +
    esc(readerText(t.stopped)) +
    "</p>" +
    t.reasons
      .map((r) => "<p>" + fitLabels[r.decision] + " · " + esc(readerText(r.criterion)) + "</p>")
      .join("") +
    '<p class="meta">' +
    Object.entries(t.tags)
      .map(([m, h]) => esc(m) + " · " + esc(readerText(h.join(", "))))
      .join(" / ") +
    '</p><details><summary>Eligibility criteria</summary><div class="criteria">' +
    esc(readerText(t.criteria) || "See registry listing.") +
    "</div></details><details><summary>Sites and contacts (" +
    sites.length +
    ")</summary><p>" +
    contacts(t.contacts) +
    "</p>" +
    sites
      .map(
        (s) =>
          '<div class="site">' +
          [s.facility, s.city, s.country, label(s.status)].filter(Boolean).map(esc).join(" · ") +
          (Number.isFinite(dist(s)) ? " · " + dist(s).toFixed(1) + " " + el("unit").value : "") +
          "<br>" +
          contacts(s.contacts || []) +
          "</div>",
      )
      .join("") +
    "</details><p>" +
    link(reg(t.id), "ClinicalTrials.gov") +
    " · " +
    (data.private
      ? '<a href="/trials/' +
        t.id +
        '">Local enrollment details</a> · <a href="' +
        esc(mail) +
        '">Draft an inquiry email</a>'
      : '<a href="' + esc(mail) + '">Draft an inquiry email</a>') +
    "</p>" +
    watchButton(t.id)
  );
}
function card(t, d) {
  return (
    '<details class="card" data-trial="' +
    esc(t.id) +
    '"><summary>' +
    summary(t, d) +
    '</summary><div class="detail"></div></details>'
  );
}
document.addEventListener(
  "toggle",
  (e) => {
    const n = e.target;
    if (!n.open || !n.dataset.trial) return;
    const t = byId.get(n.dataset.trial),
      pane = n.querySelector(".detail");
    pane.innerHTML = detail(t);
  },
  true,
);
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-watch]");
  if (!b) return;
  const id = b.dataset.watch;
  if (data.private) {
    try {
      const r = await fetch("/watch/" + encodeURIComponent(id), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!r.ok) throw Error();
    } catch {
      b.textContent = "Could not save · retry";
      return;
    }
  }
  if (data.private) data.watched.push(id);
  memo.set("watch." + id, "1");
  b.textContent = data.private ? "Watched" : "Saved on this device";
  if (!data.private && !b.nextElementSibling?.classList.contains("enable-alerts")) {
    const a = document.createElement("a");
    a.className = "enable-alerts";
    a.href = "http://127.0.0.1:5000/trials/" + encodeURIComponent(id) + "#watch-study";
    a.textContent = "Enable alerts in the local app";
    b.after(a);
  }
});
function ranking() {
  const ranked = data.top
    .map((r) => {
      const fit = byId.get(r.id).fit;
      const points = { likely_eligible: 10, check_with_team: 5, likely_excluded: 0 }[fit];
      return { ...r, fit, score: +(r.score + points).toFixed(2), parts: { ...r.parts, fit: points } };
    })
    .sort((a, b) => b.score - a.score || a.id.localeCompare(b.id));
  const rows = ranked.filter((r) => !el("likely").checked || r.fit !== "likely_excluded");
  el("ranking").innerHTML =
    rows
      .slice(0, 25)
      .map(
        (r) =>
          '<article><span class="mono">' +
          r.score +
          " / 100</span>" +
          card(byId.get(r.id)) +
          '<div class="parts">' +
          Object.entries(r.parts)
            .map(([k, n]) => bar(k, n, { mechanism: 35, phase: 25, design: 15, target: 15, fit: 10 }[k]))
            .join("") +
          "</div></article>",
      )
      .join("") || "<p>No recruiting treatment trials in this selection.</p>";
}
function suggestPlaces(q, list) {
  const matches =
    q.length > 1 ? places.filter((p) => p.key.startsWith(q) || p.full.startsWith(q)).slice(0, 12) : [];
  list.innerHTML = matches.map((p) => '<option value="' + esc(p.display) + '"></option>').join("");
  return matches;
}
function searchPlaces() {
  const q = norm(el("city").value);
  const matches = suggestPlaces(q, el("suggestions"));
  const exact =
    matches.find((p) => p.full === q || p.key === q || p.short === q || p.country === q) ||
    places.find((p) => p.full === q || p.short === q || p.country === q);
  origin = exact ? [exact.lat, exact.lon] : null;
  const coords = q.match(/^(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)$/);
  if (coords && Math.abs(+coords[1]) <= 90 && Math.abs(+coords[2]) <= 180) origin = [+coords[1], +coords[2]];
  el("location-message").textContent =
    q && !origin
      ? "Choose a listed place or enter latitude, longitude."
      : origin
        ? "Distances from " + (exact?.display || q)
        : "";
}
function find() {
  const radius = el("radius").value,
    age = el("age").value,
    sex = el("sex").value,
    country = norm(el("country").value);
  if (!origin && !el("city").value.trim())
    el("location-message").textContent = radius === "" ? "" : "Choose a city to apply the distance filter.";
  const groups = [[], []];
  for (const t of trials) {
    if (
      (el("fit").value && t.fit !== el("fit").value) ||
      (el("study").value && t.study !== el("study").value) ||
      (el("mechanism").value && !(el("mechanism").value in t.tags))
    )
      continue;
    if (
      (age !== "" && ((t.age[0] != null && +age < t.age[0]) || (t.age[1] != null && +age > t.age[1]))) ||
      (sex && t.sex && t.sex !== "ALL" && t.sex !== sex)
    )
      continue;
    let sites = t.sites;
    if (country) {
      sites = sites.filter((s) => norm(s.country || "") === country);
      if (!sites.length) continue;
    }
    if (t.status === "RECRUITING") sites = sites.filter((s) => !s.status || s.status === "RECRUITING");
    const d = sites.reduce((v, s) => Math.min(v, dist(s)), Infinity);
    if (radius !== "" && origin && d > +radius) continue;
    groups[t.status === "RECRUITING" ? 0 : 1].push([t, d]);
  }
  el("results").innerHTML =
    groups
      .map(
        (g, i) =>
          "<h3>" +
          ["Recruiting", "Not recruiting"][i] +
          " · " +
          fmt(g.length) +
          "</h3>" +
          g
            .sort((a, b) => a[1] - b[1])
            .slice(0, shown)
            .map(([t, d]) => card(t, d) + (t.stopped ? "<p>" + esc(readerText(t.stopped)) + "</p>" : ""))
            .join(""),
      )
      .join("") +
    (groups.some((g) => g.length > shown) ? '<button id="more">Show more studies</button>' : "");
  if (el("more"))
    el("more").onclick = () => {
      shown += 25;
      find();
    };
}
function setupDetails() {
  const form = el("personal");
  const key = "pdnav.details." + location.pathname.replace(/index\.html$/, "");
  let profile = {};
  try {
    profile = JSON.parse(localStorage.getItem(key)) || {};
  } catch {}
  for (const control of form.elements) {
    if (control.name && profile[control.name] != null) {
      const v = profile[control.name];
      control.value = Array.isArray(v) ? v.join(", ") : v;
    }
  }
  form.elements.diagnosis_year.max = new Date().getFullYear();
  function apply() {
    for (const t of trials) Object.assign(t, trialFit(t, profile));
    for (const [id, field] of Object.entries({
      city: "home_city",
      radius: "max_distance",
      age: "age",
      sex: "sex",
      unit: "distance_unit",
    }))
      el(id).value = profile[field] ?? (id === "unit" ? "mi" : "");
    searchPlaces();
    shown = 25;
    find();
    ranking();
  }
  form.elements.home_city.oninput = (e) => suggestPlaces(norm(e.target.value), el("detail-places"));
  form.onsubmit = (e) => {
    e.preventDefault();
    profile = {};
    for (const control of form.elements) {
      const value = control.value.trim();
      if (!control.name || !value) continue;
      if (control.type === "number") profile[control.name] = control.valueAsNumber;
      else if (control.name === "genetics")
        profile.genetics = value
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
      else if (value === "true" || value === "false") profile[control.name] = value === "true";
      else profile[control.name] = value;
    }
    try {
      localStorage.setItem(key, JSON.stringify(profile));
      el("details-status").textContent = "Saved on this device. Trial matches updated.";
    } catch {
      el("details-status").textContent =
        "Device storage is unavailable. Details apply while this page is open.";
    }
    apply();
  };
  el("forget").onclick = () => {
    try {
      localStorage.removeItem(key);
    } catch {
      el("details-status").textContent =
        "Device storage is unavailable. Clear site data in browser settings.";
      return;
    }
    profile = {};
    form.reset();
    el("details-status").textContent = "Details cleared.";
    apply();
  };
  apply();
}
async function start() {
  home();
  research();
  nav();
  trials = JSON.parse(await unpack(data.records));
  byId = new Map(trials.map((t) => [t.id, t]));
  places = (await unpack(data.places))
    .trim()
    .split("\n")
    .map((line) => {
      const [city, cc, region, lat, lon] = line.split("\t"),
        display = [city, region, cc].filter(Boolean).join(", ");
      return {
        key: norm(city),
        full: norm(display),
        display,
        short: norm(city + ", " + cc),
        country: norm(city + ", " + (data.countries[cc] || cc)),
        lat: +lat,
        lon: +lon,
      };
    });
  el("coverage").textContent = data.private
    ? "Search all " + fmt(trials.length) + " locally stored studies."
    : "Offline selection of " +
      fmt(trials.length) +
      " of " +
      fmt(data.stats.trials) +
      " studies. The local finder searches the complete database.";
  el("mechanism").innerHTML += data.research
    .map((g) => '<option value="' + g.id + '">' + esc(g.name) + "</option>")
    .join("");
  setupDetails();
  if (data.private && location.search) {
    const params = new URLSearchParams(location.search);
    for (const id of ["age", "sex", "city", "radius", "unit", "fit", "country", "mechanism"]) {
      if (params.has(id)) el(id).value = params.get(id);
    }
    searchPlaces();
    find();
  }
  el("likely").onchange = ranking;
  el("filters").onsubmit = (e) => e.preventDefault();
  el("filters").oninput = (e) => {
    if (e.target.id === "city") searchPlaces();
    shown = 25;
    find();
  };
}
start().catch((e) => {
  el("coverage").textContent =
    "Could not open the snapshot. Use a current browser with gzip decompression support.";
  el("ranking").textContent = el("coverage").textContent;
  console.error(e);
});
