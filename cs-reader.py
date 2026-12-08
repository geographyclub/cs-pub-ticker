import re
from pathlib import Path

# 1. Set your list of DOIs here
DOIS = [
    "10.48550/arXiv.1706.03762",
    "10.1145/3292500.3330701",
    "10.1038/nature14539",
]

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>The CS Reader</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link
    href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700;800;900&display=swap"
    rel="stylesheet"
  />
  <style>
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
    }

    html {
      background-color: #faf9f6;
      color: #111111;
      -webkit-font-smoothing: antialiased;
      scroll-behavior: smooth;
    }

    body {
      max-width: 74rem;
      margin: 0 auto;
      padding: 0 clamp(1.25rem, 4vw, 3.5rem) 10rem;
    }

    .seed-header {
      position: sticky;
      top: 0;
      z-index: 30;
      background-color: rgba(250, 249, 246, 0.96);
      backdrop-filter: blur(8px);
      -webkit-backdrop-filter: blur(8px);
      margin: 0 calc(-1 * clamp(1.25rem, 4vw, 3.5rem));
      padding: clamp(1.25rem, 2.5vw, 2rem) clamp(1.25rem, 4vw, 3.5rem) 0.6rem;
    }

    .seed-header-inner {
      max-width: 67rem;
      margin: 0 auto;
    }

    .seed-topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.5rem 1rem;
      margin-bottom: 0.75rem;
    }

    .site-brand {
      font-size: 0.72rem;
      font-weight: 900;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: #111111;
    }

    .seed-title,
    .paper-title {
      font-size: clamp(1.3rem, 2.35vw, 1.85rem);
      font-weight: 800;
      line-height: 1.16;
      letter-spacing: -0.025em;
      color: #111111;
    }

    .title-link {
      color: inherit;
      text-decoration: none;
    }

    .title-link:hover {
      color: #000000;
      text-decoration: underline;
      text-underline-offset: 0.16em;
      text-decoration-thickness: 1.5px;
    }

    main {
      margin-top: 0.25rem;
      display: flex;
      flex-direction: column;
      gap: clamp(3.5rem, 6vw, 5rem);
    }

    .section-header-row {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 0.5rem 1rem;
      margin-bottom: 1.5rem;
    }

    .section-kicker {
      font-size: 0.72rem;
      font-weight: 800;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: #6e6e67;
    }

    .shuffle-btn {
      background: none;
      border: none;
      padding: 0;
      cursor: pointer;
      font-size: 0.72rem;
      font-weight: 800;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #111111;
      text-decoration: underline;
      text-underline-offset: 0.2em;
      text-decoration-thickness: 1.5px;
    }

    .shuffle-btn:hover {
      color: #555550;
    }

    .seed-compact-meta {
      font-size: 0.875rem;
      font-weight: 500;
      color: #4f4f4a;
      max-width: 78ch;
    }

    .seed-summary {
      margin-top: 0.5rem;
      max-width: 78ch;
      font-size: 0.8125rem;
      line-height: 1.5;
      font-weight: 400;
      color: #555550;
      display: -webkit-box;
      -webkit-line-clamp: 5;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }

    .seed-summary:empty {
      display: none;
    }

    .paper-list {
      display: flex;
      flex-direction: column;
      gap: 2.5rem;
    }

    .related-points {
      margin-top: 0.65rem;
      max-width: 78ch;
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 0.35rem;
      font-size: 0.8125rem;
      line-height: 1.48;
      color: #4a4a45;
    }

    .related-points li {
      padding-left: 0.85rem;
      position: relative;
    }

    .related-points li::before {
      content: "·";
      position: absolute;
      left: 0;
      font-weight: 800;
      color: #111111;
    }

    .pt-label {
      font-weight: 700;
      color: #111111;
    }

    .pt-text {
      color: #1f1f1c;
    }

    .status-text {
      font-size: 0.95rem;
      font-weight: 400;
      color: #6e6e67;
    }
  </style>
</head>
<body>
  <header class="seed-header" id="seedHeader">
    <div class="seed-header-inner">
      <div class="seed-topbar">
        <div class="site-brand">The CS Reader</div>
      </div>
      <h1 class="seed-title" id="seedTitle">Loading seed paper…</h1>
    </div>
  </header>

  <main id="contentRoot">
    <p class="status-text">Fetching works and relational connections from OpenAlex…</p>
  </main>

  <script>
    (() => {
      const API_BASE = "https://api.openalex.org/works";
      const SELECT_FIELDS = [
        "id",
        "title",
        "publication_year",
        "cited_by_count",
        "authorships",
        "primary_location",
        "primary_topic",
        "topics",
        "keywords",
        "referenced_works",
        "funders",
        "open_access",
        "abstract_inverted_index",
        "doi"
      ].join(",");

      const DEFAULT_SEED_ID = "__SEED_ID__";

      const seedTitle = document.getElementById("seedTitle");
      const contentRoot = document.getElementById("contentRoot");

      const stripPrefix = (url) => (url ? url.replace("https://openalex.org/", "") : "");

      const toTitleCase = (str) =>
        str
          ? str.replace(/\\b([a-zA-Z])(\\S*)/g, (_, first, rest) => first.toUpperCase() + rest)
          : "";

      const dateHelpers = {
        daysAgo(days) {
          const d = new Date();
          d.setDate(d.getDate() - days);
          return d.toISOString().slice(0, 10);
        },
        monthsAgo(months) {
          const d = new Date();
          d.setMonth(d.getMonth() - months);
          return d.toISOString().slice(0, 10);
        },
        yearsAgo(years) {
          const d = new Date();
          d.setFullYear(d.getFullYear() - years);
          return d.toISOString().slice(0, 10);
        }
      };

      function buildUrl(path = "", params = {}) {
        const url = new URL(`${API_BASE}${path}`);
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== "") {
            url.searchParams.set(k, v);
          }
        });
        return url.toString();
      }

      const OPENALEX_ATOMIC_FILTERS = [
        { id: "cites-seed", group: "graph", label: "Citing Works", clause: (seed) => `cites:${seed.id}` },
        { id: "cited-by-seed", group: "graph", label: "Cited by Seed", clause: (seed) => `cited_by:${seed.id}` },
        { id: "related-to-seed", group: "graph", label: "Related Works", clause: (seed) => `related_to:${seed.id}` },
        { id: "shared-refs", group: "graph", label: "Shared Refs", clause: (seed) => seed.refs.size ? `cites:${Array.from(seed.refs).slice(0, 25).join("|")}` : null },
        { id: "shared-topic", group: "subject", label: "Shared Topic", clause: (seed) => seed.topics.size ? `topics.id:${Array.from(seed.topics.keys()).join("|")}` : null },
        { id: "shared-primary-topic", group: "subject", label: "Shared Primary Topic", clause: (seed) => (seed.primaryTopicId ? `primary_topic.id:${seed.primaryTopicId}` : null) },
        { id: "shared-subfield", group: "subject", label: "Shared Subfield", clause: (seed) => (seed.subfieldId ? `primary_topic.subfield.id:${seed.subfieldId}` : null) },
        { id: "shared-keyword", group: "subject", label: "Shared Keyword", clause: (seed) => seed.keywordIds.size ? `keywords.id:${Array.from(seed.keywordIds).join("|")}` : null },
        { id: "shared-author", group: "people", label: "Shared Author", clause: (seed) => seed.authors.size ? `author.id:${Array.from(seed.authors.keys()).join("|")}` : null },
        { id: "shared-institution", group: "org", label: "Shared Institution", clause: (seed) => seed.institutions.size ? `authorships.institutions.id:${Array.from(seed.institutions.keys()).join("|")}` : null },
        { id: "shared-country", group: "geo", label: "Shared Country", clause: (seed) => seed.countries.size ? `authorships.countries:${Array.from(seed.countries).join("|")}` : null },
        { id: "shared-venue", group: "venue", label: "Shared Venue", clause: (seed) => (seed.venueId ? `primary_location.source.id:${seed.venueId}` : null) },
        { id: "shared-funder", group: "funding", label: "Shared Funder", clause: (seed) => seed.funders.size ? `funders.id:${Array.from(seed.funders.keys()).join("|")}` : null },
        { id: "shared-year", group: "time", label: "Same Year", clause: (seed) => (seed.year ? `publication_year:${seed.year}` : null) },
        { id: "last-30-days", group: "time", label: "Last 30 Days", clause: (_, helpers) => `from_publication_date:${helpers.daysAgo(30)}` },
        { id: "last-6-months", group: "time", label: "Last 6 Months", clause: (_, helpers) => `from_publication_date:${helpers.monthsAgo(6)}` },
        { id: "last-12-months", group: "time", label: "Last 12 Months", clause: (_, helpers) => `from_publication_date:${helpers.monthsAgo(12)}` },
        { id: "last-3-years", group: "time", label: "Last 3 Years", clause: (_, helpers) => `from_publication_date:${helpers.yearsAgo(3)}` },
        { id: "pre-seed-era", group: "time", label: "Before Seed Year", clause: (seed) => (seed.year ? `to_publication_date:${seed.year - 1}-12-31` : null) },
        { id: "citations-10-plus", group: "impact", label: "10+ Citations", clause: () => `cited_by_count:>9` },
        { id: "citations-100-plus", group: "impact", label: "100+ Citations", clause: () => `cited_by_count:>99` },
        { id: "citations-1000-plus", group: "impact", label: "1,000+ Citations", clause: () => `cited_by_count:>999` },
        { id: "solo-author", group: "team", label: "Solo Author", clause: () => `authors_count:1` },
        { id: "large-collaboration", group: "team", label: "Large Team", clause: () => `authors_count:>9` },
        { id: "international-collab", group: "geo", label: "Multi-Country", clause: () => `countries_distinct_count:>1` },
        { id: "type-article", group: "type", label: "Articles", clause: () => `type:article` },
        { id: "type-review", group: "type", label: "Surveys & Reviews", clause: () => `type:review` },
        { id: "type-preprint", group: "type", label: "Preprints", clause: () => `type:preprint` },
        { id: "type-dataset", group: "type", label: "Datasets", clause: () => `type:dataset` },
        { id: "industry-affiliated", group: "sector", label: "Industry Affiliated", clause: () => `authorships.institutions.type:company` },
        { id: "academic-affiliated", group: "sector", label: "University Affiliated", clause: () => `authorships.institutions.type:education` },
        { id: "open-access", group: "access", label: "Open Access", clause: () => `is_oa:true` },
        { id: "diamond-or-gold-oa", group: "access", label: "Diamond or Gold OA", clause: () => `open_access.oa_status:diamond|gold` },
        { id: "has-pdf", group: "access", label: "Direct PDF", clause: () => `has_pdf_url:true` },
        { id: "has-fulltext", group: "access", label: "Full Text Indexed", clause: () => `has_fulltext:true` },
        { id: "has-abstract", group: "quality", label: "Has Abstract", clause: () => `has_abstract:true` },
        { id: "core-venue", group: "venue", label: "Core Venue", clause: () => `primary_location.source.is_core:true` },
        { id: "not-retracted", group: "quality", label: "Non-Retracted", clause: () => `is_retracted:false` },
        { id: "english-only", group: "language", label: "English", clause: () => `language:en` }
      ];

      const OPENALEX_SORT_OPTIONS = [
        { id: "most-cited", label: "Most Cited", sort: "cited_by_count:desc" },
        { id: "newest", label: "Newest", sort: "publication_date:desc" },
        { id: "oldest", label: "Earliest", sort: "publication_date:asc" },
        { id: "most-refs", label: "Most References", sort: "referenced_works_count:desc" }
      ];

      const FILTER_MAP = new Map(OPENALEX_ATOMIC_FILTERS.map((f) => [f.id, f]));

      function combineFilters(seedProfile, filterIds, sortId = "most-cited") {
        const activeFilters = filterIds.map((id) => FILTER_MAP.get(id)).filter(Boolean);
        const sortObj = OPENALEX_SORT_OPTIONS.find((s) => s.id === sortId) || OPENALEX_SORT_OPTIONS[0];
        const clauses = [];
        const labels = [];

        activeFilters.forEach((f) => {
          const c = f.clause(seedProfile, dateHelpers);
          if (c) {
            clauses.push(c);
            labels.push(f.label);
          }
        });

        const titleParts = [...labels];
        if (sortObj.label) {
          titleParts.push(`Sort by ${sortObj.label}`);
        }

        return {
          title: titleParts.join(" · ") || "Discovered Works",
          url: buildUrl("", {
            filter: clauses.join(","),
            sort: sortObj.sort,
            per_page: 10,
            select: SELECT_FIELDS
          })
        };
      }

      function randomizeFilterCombination(seedProfile) {
        const pickRandom = (arr) => arr[Math.floor(Math.random() * arr.length)];
        const graphCandidates = OPENALEX_ATOMIC_FILTERS.filter(
          (f) => f.group === "graph" && f.clause(seedProfile, dateHelpers)
        );
        const chosen = [];
        const usedGroups = new Set();

        if (graphCandidates.length > 0) {
          const g = pickRandom(graphCandidates);
          chosen.push(g.id);
          usedGroups.add(g.group);
        }

        const secondaryPool = OPENALEX_ATOMIC_FILTERS.filter(
          (f) => !usedGroups.has(f.group) && f.clause(seedProfile, dateHelpers)
        );

        const extraCount = Math.random() < 0.55 ? 2 : 1;
        for (let i = 0; i < extraCount && secondaryPool.length > 0; i++) {
          const available = secondaryPool.filter((f) => !usedGroups.has(f.group));
          if (available.length === 0) break;
          const next = pickRandom(available);
          chosen.push(next.id);
          usedGroups.add(next.group);
        }

        const sortChoice = pickRandom(OPENALEX_SORT_OPTIONS).id;
        return combineFilters(seedProfile, chosen, sortChoice);
      }

      async function querySeedWork(seedId) {
        const res = await fetch(buildUrl(`/${encodeURIComponent(seedId)}`, { select: SELECT_FIELDS }));
        if (!res.ok) throw new Error(`Seed request failed (${res.status})`);
        return res.json();
      }

      async function queryByFilterSpec(spec) {
        const res = await fetch(spec.url);
        if (!res.ok) return [];
        const data = await res.json();
        return data.results || [];
      }

      function reconstructTruncatedAbstract(invertedIndex, maxWords = 110) {
        if (!invertedIndex) return "";
        const words = [];
        for (const [word, positions] of Object.entries(invertedIndex)) {
          for (const pos of positions) {
            words[pos] = word;
          }
        }
        const cleanWords = words.filter(Boolean);
        if (cleanWords.length === 0) return "";
        return cleanWords.length > maxWords
          ? cleanWords.slice(0, maxWords).join(" ") + "…"
          : cleanWords.join(" ");
      }

      function extractMetadataProfile(work) {
        const authors = new Map();
        const institutions = new Map();
        const countries = new Set();

        (work.authorships || []).forEach((a) => {
          if (a.author?.id && a.author?.display_name) {
            authors.set(stripPrefix(a.author.id), a.author.display_name);
          }
          (a.institutions || []).forEach((inst) => {
            if (inst.id && inst.display_name) {
              institutions.set(stripPrefix(inst.id), inst.display_name);
            }
            if (inst.country_code) countries.add(inst.country_code);
          });
          (a.countries || []).forEach((c) => countries.add(c));
        });

        const topics = new Map();
        (work.topics || []).forEach((t) => {
          if (t.id && t.display_name) {
            topics.set(stripPrefix(t.id), toTitleCase(t.display_name.trim()));
          }
        });

        const keywords = new Map();
        const keywordIds = new Set();
        (work.keywords || []).forEach((k) => {
          if (k.id) keywordIds.add(stripPrefix(k.id));
          if (k.display_name) {
            const clean = k.display_name.trim();
            keywords.set(clean.toLowerCase(), toTitleCase(clean));
          }
        });

        const refs = new Set((work.referenced_works || []).map(stripPrefix));
        const funders = new Map();
        (work.funders || []).forEach((f) => {
          if (f.id && f.display_name) funders.set(stripPrefix(f.id), f.display_name);
        });

        const primaryTopic = work.primary_topic || (work.topics && work.topics[0]) || null;

        return {
          id: stripPrefix(work.id),
          year: work.publication_year || null,
          venue: work.primary_location?.source?.display_name || null,
          venueId: stripPrefix(work.primary_location?.source?.id),
          primaryTopicId: primaryTopic ? stripPrefix(primaryTopic.id) : null,
          subfieldId: primaryTopic?.subfield?.id ? stripPrefix(primaryTopic.subfield.id) : null,
          abstractInvertedIndex: work.abstract_inverted_index || null,
          citedByCount: typeof work.cited_by_count === "number" ? work.cited_by_count : 0,
          authors,
          institutions,
          countries,
          topics,
          keywords,
          keywordIds,
          refs,
          funders
        };
      }

      function intersectMaps(mapA, mapB) {
        const shared = [];
        mapA.forEach((val, key) => {
          if (mapB.has(key)) shared.push(val);
        });
        return shared;
      }

      function intersectSets(setA, setB) {
        const shared = [];
        setA.forEach((val) => {
          if (setB.has(val)) shared.push(val);
        });
        return shared;
      }

      function buildRelatedPoints(seedProfile, targetProfile) {
        const points = [];
        const sharedAuthors = intersectMaps(seedProfile.authors, targetProfile.authors);
        if (sharedAuthors.length > 0) points.push({ label: "Shared Authors", text: sharedAuthors.slice(0, 4).join(", ") });

        const sharedInsts = intersectMaps(seedProfile.institutions, targetProfile.institutions);
        if (sharedInsts.length > 0) points.push({ label: "Shared Institutions", text: sharedInsts.slice(0, 3).join(", ") });

        const sharedCountries = intersectSets(seedProfile.countries, targetProfile.countries);
        if (sharedCountries.length > 0) points.push({ label: "Shared Countries", text: sharedCountries.join(", ") });

        const graphLinks = [];
        if (targetProfile.refs.has(seedProfile.id)) graphLinks.push("Cites seed");
        if (seedProfile.refs.has(targetProfile.id)) graphLinks.push("Cited by seed");
        const sharedRefs = intersectSets(seedProfile.refs, targetProfile.refs);
        if (sharedRefs.length > 0) graphLinks.push(`${sharedRefs.length} shared ref${sharedRefs.length > 1 ? "s" : ""}`);
        if (graphLinks.length > 0) points.push({ label: "Shared Links", text: graphLinks.join(" · ") });

        const sharedTopics = intersectMaps(seedProfile.topics, targetProfile.topics);
        if (sharedTopics.length > 0) points.push({ label: "Shared Topics", text: sharedTopics.slice(0, 3).join(", ") });

        const sharedKeywords = intersectMaps(seedProfile.keywords, targetProfile.keywords);
        if (sharedKeywords.length > 0) points.push({ label: "Shared Keywords", text: sharedKeywords.slice(0, 4).join(", ") });

        if (seedProfile.venueId && seedProfile.venueId === targetProfile.venueId && targetProfile.venue) {
          points.push({ label: "Shared Venue", text: targetProfile.venue });
        }
        if (seedProfile.year && seedProfile.year === targetProfile.year) {
          points.push({ label: "Shared Year", text: String(targetProfile.year) });
        }

        const sharedFunders = intersectMaps(seedProfile.funders, targetProfile.funders);
        if (sharedFunders.length > 0) points.push({ label: "Shared Funding", text: sharedFunders.slice(0, 2).join(", ") });

        return points;
      }

      function formatTitleWithYear(work) {
        const baseTitle = work.title || "Untitled Work";
        return work.publication_year ? `${baseTitle} (${work.publication_year})` : baseTitle;
      }

      function getPrimaryUrl(work) {
        return work.doi || work.open_access?.oa_url || work.id;
      }

      function createTitleAnchor(work) {
        const link = document.createElement("a");
        link.className = "title-link";
        link.href = getPrimaryUrl(work);
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = formatTitleWithYear(work);
        return link;
      }

      function createPointsList(points) {
        const ul = document.createElement("ul");
        ul.className = "related-points";
        points.forEach((pt) => {
          const li = document.createElement("li");
          const labelSpan = document.createElement("span");
          labelSpan.className = "pt-label";
          labelSpan.textContent = `${pt.label}: `;
          const textSpan = document.createElement("span");
          textSpan.className = "pt-text";
          textSpan.textContent = pt.text;
          li.appendChild(labelSpan);
          li.appendChild(textSpan);
          ul.appendChild(li);
        });
        return ul;
      }

      function renderSeedDetailsSection(seedProfile) {
        const section = document.createElement("section");
        const authorsList = Array.from(seedProfile.authors.values());
        const compactAuthors =
          authorsList.length === 0
            ? "Unknown authors"
            : authorsList.length > 3
              ? `${authorsList.slice(0, 3).join(", ")} et al.`
              : authorsList.join(", ");

        const impactParts = [];
        if (seedProfile.citedByCount > 0) {
          impactParts.push(`${seedProfile.citedByCount.toLocaleString("en-US")} citations`);
        }

        const metaParts = [compactAuthors, seedProfile.venue, ...impactParts].filter(Boolean);
        const metaEl = document.createElement("div");
        metaEl.className = "seed-compact-meta";
        metaEl.textContent = metaParts.join(" · ");
        section.appendChild(metaEl);

        const summaryText = reconstructTruncatedAbstract(seedProfile.abstractInvertedIndex, 110);
        if (summaryText) {
          const summaryEl = document.createElement("p");
          summaryEl.className = "seed-summary";
          summaryEl.textContent = summaryText;
          section.appendChild(summaryEl);
        }
        return section;
      }

      function renderPaperList(works, seedProfile) {
        if (!works || works.length === 0) {
          const empty = document.createElement("p");
          empty.className = "status-text";
          empty.textContent = "No works matched this filter combination.";
          return empty;
        }

        const list = document.createElement("div");
        list.className = "paper-list";

        works.forEach((work) => {
          const article = document.createElement("article");
          const h2 = document.createElement("h2");
          h2.className = "paper-title";
          h2.appendChild(createTitleAnchor(work));

          const targetProfile = extractMetadataProfile(work);
          const relatedPoints = buildRelatedPoints(seedProfile, targetProfile);

          article.appendChild(h2);
          if (relatedPoints.length > 0) {
            article.appendChild(createPointsList(relatedPoints));
          }
          list.appendChild(article);
        });
        return list;
      }

      function renderDynamicWorksSection(initialSpec, initialWorks, seedProfile) {
        const section = document.createElement("section");
        const headerRow = document.createElement("div");
        headerRow.className = "section-header-row";

        const kicker = document.createElement("div");
        kicker.className = "section-kicker";
        kicker.textContent = initialSpec.title;

        const shuffleBtn = document.createElement("button");
        shuffleBtn.type = "button";
        shuffleBtn.className = "shuffle-btn";
        shuffleBtn.textContent = "Randomize Filters";

        headerRow.appendChild(kicker);
        headerRow.appendChild(shuffleBtn);
        section.appendChild(headerRow);

        const bodyContainer = document.createElement("div");
        bodyContainer.appendChild(renderPaperList(initialWorks, seedProfile));
        section.appendChild(bodyContainer);

        shuffleBtn.addEventListener("click", async () => {
          shuffleBtn.disabled = true;
          bodyContainer.innerHTML = `<p class="status-text">Querying randomized filter combination…</p>`;

          let results = [];
          let activeSpec = null;

          for (let attempt = 0; attempt < 3; attempt++) {
            activeSpec = randomizeFilterCombination(seedProfile);
            kicker.textContent = activeSpec.title;
            results = await queryByFilterSpec(activeSpec);
            if (results.length > 0) break;
          }

          bodyContainer.innerHTML = "";
          bodyContainer.appendChild(renderPaperList(results, seedProfile));
          shuffleBtn.disabled = false;
        });

        return section;
      }

      async function loadSeedWork(seedId) {
        seedTitle.textContent = "Loading seed paper…";
        contentRoot.innerHTML = `<p class="status-text">Querying OpenAlex for shared connections…</p>`;

        try {
          const seed = await querySeedWork(seedId);
          seedTitle.textContent = "";
          seedTitle.appendChild(createTitleAnchor(seed));

          const seedProfile = extractMetadataProfile(seed);
          const initialSpec = combineFilters(
            seedProfile,
            ["cites-seed", "shared-topic", "last-12-months"],
            "most-cited"
          );
          const initialWorks = await queryByFilterSpec(initialSpec);

          contentRoot.innerHTML = "";
          contentRoot.appendChild(renderSeedDetailsSection(seedProfile));
          contentRoot.appendChild(renderDynamicWorksSection(initialSpec, initialWorks, seedProfile));
        } catch (err) {
          seedTitle.textContent = "Unable to load OpenAlex record";
          contentRoot.innerHTML = `<p class="status-text">Could not reach api.openalex.org (${err.message}).</p>`;
        }
      }

      loadSeedWork(DEFAULT_SEED_ID);
    })();
  </script>
</body>
</html>
"""


def sanitize_doi_dir(doi: str) -> str:
    clean = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
    return re.sub(r'[<>:"/\\|?*]', "_", clean)


def main():
    for raw_doi in DOIS:
        clean_doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", raw_doi.strip(), flags=re.IGNORECASE)
        folder = Path(sanitize_doi_dir(clean_doi))
        folder.mkdir(parents=True, exist_ok=True)

        seed_id = f"https://doi.org/{clean_doi}"
        html_out = HTML_TEMPLATE.replace("__SEED_ID__", seed_id)

        out_file = folder / "index.html"
        out_file.write_text(html_out, encoding="utf-8")
        print(f"Saved {out_file}")


if __name__ == "__main__":
    main()