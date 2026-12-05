"use strict";
const get = (id) => document.getElementById(id);
const filters = ["query", "category", "mode", "type", "sort"].map(get);
const [query, category, mode, type, sort] = filters;
const formatMoney = new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", maximumFractionDigits: 0,
}).format;
const date = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York", month: "short", day: "numeric", year: "numeric",
});
const dateTime = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York", dateStyle: "medium", timeStyle: "short",
});
const timestamp = (value) => {
  if (!value) return 0;
  return Date.parse(value + (/T\d\d:\d\d(?::\d\d)?$/.test(value) ? "Z" : "")) || 0;
};

function jobCard(job) {
  const content = get("card").content.cloneNode(true);
  for (const text of [job.mode, ...job.types]) {
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = text;
    content.querySelector(".tags").append(tag);
  }
  const set = (selector, text) => { content.querySelector(selector).textContent = text; };
  const posted = timestamp(job.posted);
  const seen = timestamp(job.firstSeen);
  set("h3", job.title);
  set(".employer", job.company);
  set(".location", job.location);
  set(".pay", job.minimum === job.maximum ? formatMoney(job.minimum)
    : `${formatMoney(job.minimum)}–${formatMoney(job.maximum)}`);
  set(".details", job.categories.join(" · "));
  const dateLabel = posted ? `Posted ${date.format(posted)}` : (seen ? `Added ${date.format(seen)}` : "");
  set(".source", [job.source, dateLabel, job.unverified && "Refresh pending"].filter(Boolean).join(" · "));
  const link = content.querySelector(".apply");
  link.href = job.url;
  link.setAttribute("aria-label", `View posting for ${job.title} at ${job.company}`);
  return content;
}

function render(jobs) {
  const terms = query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const matches = jobs.filter((job) => {
    const searchable = [job.title, job.company, job.location, ...job.categories].join(" ").toLowerCase();
    return terms.every((term) => searchable.includes(term))
      && (!category.value || job.categories.includes(category.value))
      && (!mode.value || job.mode === mode.value)
      && (!type.value || job.types.includes(type.value));
  });
  matches.sort((a, b) => (sort.value === "pay" ? b.minimum - a.minimum : 0)
    || (timestamp(b.posted) || timestamp(b.firstSeen)) - (timestamp(a.posted) || timestamp(a.firstSeen))
    || a.title.localeCompare(b.title));
  get("status").textContent = matches.length
    ? `${matches.length} ${matches.length === 1 ? "opening" : "openings"}`
    : jobs.length ? "No jobs match these filters." : "No qualifying listings are available in this feed.";
  get("listings").replaceChildren(...matches.map(jobCard));
}

async function load() {
  try {
    const response = await fetch("jobs.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`Feed returned ${response.status}`);
    const feed = await response.json();
    const refreshed = timestamp(feed.updated);
    const elapsed = Date.now() - refreshed;
    const coverage = feed.failed ? ` · ${feed.failed} of ${feed.sources} sources unavailable` : "";
    get("freshness").textContent = refreshed
      ? `Last checked ${dateTime.format(refreshed)} ET${elapsed > 36 * 3600000 ? " · Refresh overdue" : ""}${coverage}`
      : `Awaiting the first successful refresh${coverage}.`;
    const categories = [...(feed.categories || new Set(feed.jobs.flatMap((job) => job.categories)))].sort();
    category.append(...categories.map((label) => new Option(label, label)));
    filters.forEach((field) => field.addEventListener("input", () => render(feed.jobs)));
    get("filters").addEventListener("submit", (event) => event.preventDefault());
    render(feed.jobs);
  } catch {
    get("freshness").textContent = "Feed status unavailable.";
    get("status").textContent = "Listings could not load. Reload the page to try again.";
  }
}

load();
