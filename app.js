const REPO = "darkangle4022211-cpu/hyperdrain-releases";
const RELEASES_API = `https://api.github.com/repos/${REPO}/releases?per_page=30`;
const REVIEWS_API = `https://api.github.com/repos/${REPO}/issues?labels=review&state=all&per_page=20`;
const CACHE_KEY = "hyperdrain_releases_cache_v7";
const CACHE_TTL_MS = 5 * 60 * 1000;

const HERO_SCREENS = [
  {
    src: "./assets/screenshots/search-discover.webp",
    alt: "HyperDrain v1.3.0 Search and Discover showing Movies, Web Series, Anime, and Animation",
    caption: "Search Movies, Web Series, Anime, and Animation with automatic quality and language selection."
  },
  {
    src: "./assets/screenshots/home-ai.webp",
    alt: "HyperDrain v1.3.0 Home workspace with feature tour and HyperDrain AI assistant",
    caption: "Home workspace with quick actions, Media Library links, and live-aware HyperDrain AI assistant."
  },
  {
    src: "./assets/screenshots/active-downloads.webp",
    alt: "HyperDrain v1.3.0 Active Downloads with 60-second throughput graph and 32 parallel worker bars",
    caption: "Live 60-second throughput & disk write graph across 32 dynamic work-stealing workers."
  },
  {
    src: "./assets/screenshots/saved-sites.webp",
    alt: "HyperDrain v1.3.0 Saved Sites locked to MoviesMod and HiAnime with Check Domains and Add Domain",
    caption: "Default sources locked cleanly to MoviesMod & HiAnime with Check Domains and manual Add Domain."
  }
];

const WORKSPACE_CAPTIONS = [
  "TMDB Search & Discover with automatic MoviesMod and HiAnime routing, quality picker, and single-episode downloads.",
  "Home workspace with Continue Watching, organized Media Library, Season ZIP extraction, and HyperDrain AI.",
  "Active Downloads console tracking 32 parallel WriteAt workers, work-stealing chunks, and 60s disk/network telemetry.",
  "Saved Sites locked to MoviesMod & HiAnime with daily Check Domains, manual Add Domain, and DPI bypass.",
  "Universal Browser Extension Hub connecting Chrome, Brave, Edge, Firefox, and Opera over local IPC."
];

const BENCH_SCENARIOS = {
  congested: {
    browserStat: "1 socket",
    browserMeter: 0.12,
    browserNote: "Single TCP stream; copies partial temp chunks on finish.",
    hdStat: "32 WriteAt + work-stealing",
    hdMeter: 1,
    hdNote: "Concurrent byte ranges with fallocate pre-allocation and dynamic chunk stealing."
  },
  dropout: {
    browserStat: "Restarts on drop",
    browserMeter: 0.08,
    browserNote: "Wi-Fi drops stall sockets past server keepalive limits.",
    hdStat: "10 s WAL resume",
    hdMeter: 1,
    hdNote: "SQLite WAL checkpoints every chunk while 10 s watchdog recycles stalled workers."
  },
  expiring: {
    browserStat: "HTTP 403 abort",
    browserMeter: 0.05,
    browserNote: "Signed CDN links expire mid-transfer and lose temp buffers.",
    hdStat: "Manifest V3 relay",
    hdMeter: 1,
    hdNote: "Extension relays fresh cookies and headers over local IPC."
  }
};

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "";
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

function escapeHtml(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function classifyAsset(name) {
  const lower = name.toLowerCase();
  if (lower.endsWith(".appimage")) return { priority: 1, label: "AppImage (Linux x64)" };
  return { priority: 99, label: name };
}

function getInstallableAssets(release) {
  return (release.assets || [])
    .filter((a) => String(a && a.name ? a.name : "").toLowerCase().endsWith(".appimage"))
    .sort((a, b) => classifyAsset(a.name).priority - classifyAsset(b.name).priority);
}

function parseChangelog(body) {
  if (!body) return ["Production release published on GitHub Releases."];
  const lines = body
    .split(/\r?\n/)
    .map((line) => line.replace(/^[-*•]\s*/, "").replace(/\*\*/g, "").trim())
    .filter((line) => line && !line.startsWith("#") && !line.startsWith("If you're facing") && !line.startsWith("Email:"))
    .map((line) => line.slice(0, 96));
  return lines.length ? lines.slice(0, 4) : ["Production release published on GitHub Releases."];
}

let allReleasesCache = [];
let showAllReleases = false;

function renderReleaseTableRows() {
  const tbody = document.getElementById("releases-table-body");
  const toggleBtn = document.getElementById("toggle-all-releases-btn");
  if (!tbody || !allReleasesCache.length) return;

  const withAppImage = allReleasesCache.filter((rel) => getInstallableAssets(rel).length > 0);
  const rowsSource = withAppImage.length ? withAppImage : allReleasesCache;
  const visible = showAllReleases ? rowsSource : rowsSource.slice(0, 5);

  tbody.innerHTML = visible
    .map((rel) => {
      const relAssets = getInstallableAssets(rel);
      const packagesHtml = relAssets.length
        ? relAssets
            .map((a) => `<a href="${escapeHtml(a.browser_download_url)}" download="${escapeHtml(a.name)}">${escapeHtml(a.name)}</a> <span class="measured muted">(${escapeHtml(formatBytes(a.size))})</span>`)
            .join(", ")
        : `<span class="muted">Pre-AppImage release</span>`;
      return `
        <tr>
          <td class="measured">${escapeHtml(rel.tag_name)}</td>
          <td class="measured">${escapeHtml(formatDate(rel.published_at))}</td>
          <td>${packagesHtml}</td>
          <td><a href="${escapeHtml(rel.html_url)}" target="_blank" rel="noopener noreferrer">Release</a></td>
        </tr>
      `;
    })
    .join("");

  if (toggleBtn) {
    if (rowsSource.length <= 5) {
      toggleBtn.hidden = true;
    } else {
      toggleBtn.hidden = false;
      toggleBtn.textContent = showAllReleases
        ? "Show fewer releases"
        : `Show all ${rowsSource.length} releases`;
    }
  }
}

function renderReleases(releases, statusLabel) {
  if (!Array.isArray(releases) || !releases.length) return;
  allReleasesCache = releases;

  const appImageReleases = releases.filter((r) => getInstallableAssets(r).length > 0);
  const latest = appImageReleases[0] || releases[0];
  const tag = latest.tag_name || "v1.3.0";
  const dateStr = formatDate(latest.published_at);
  const assets = getInstallableAssets(latest);

  const headerDownloadBtn = document.getElementById("header-download-btn");
  const allReleasesBtn = document.getElementById("hero-all-releases-btn");
  const heroBtn = document.getElementById("primary-download-btn");
  const heroAssetMeta = document.getElementById("hero-asset-meta");
  const latestTagDisplay = document.getElementById("latest-tag-display");
  const latestDateDisplay = document.getElementById("latest-date-display");
  const latestAssetsEl = document.getElementById("latest-assets");
  const latestChangelogEl = document.getElementById("latest-changelog");
  const installCmd = document.getElementById("install-cmd");
  const terminalLabel = document.getElementById("terminal-label");
  const reviewEnv = document.getElementById("review-env");

  const visibleCount = appImageReleases.length || releases.length;
  if (headerDownloadBtn) headerDownloadBtn.textContent = `Get ${tag}`;
  if (allReleasesBtn) allReleasesBtn.textContent = `All releases (${visibleCount})`;
  if (latestTagDisplay) latestTagDisplay.textContent = tag;
  if (latestDateDisplay) latestDateDisplay.textContent = dateStr;
  if (reviewEnv && /^v\d+\.\d+\.\d+ on /i.test(reviewEnv.value)) {
    reviewEnv.value = `${tag} on Linux x64 AppImage`;
  }

  if (assets.length) {
    const primary = assets[0];
    const sizeText = formatBytes(primary.size);

    if (heroBtn) {
      heroBtn.href = primary.browser_download_url;
      heroBtn.setAttribute("download", primary.name);
      heroBtn.textContent = "Download HyperDrain (.AppImage)";
    }

    if (heroAssetMeta) {
      heroAssetMeta.textContent = sizeText ? `${primary.name} (${sizeText})` : primary.name;
    }

    if (latestAssetsEl) {
      latestAssetsEl.innerHTML = assets
        .map((a) => `
          <a class="chip chip--cool" href="${escapeHtml(a.browser_download_url)}" download="${escapeHtml(a.name)}">
            ${escapeHtml(a.name)} <span class="measured">(${escapeHtml(formatBytes(a.size))})</span>
          </a>
        `)
        .join("");
    }

    if (installCmd && terminalLabel) {
      terminalLabel.textContent = "Quick launch (Linux x64 AppImage)";
      installCmd.textContent = `chmod +x ${primary.name} && ./${primary.name} --no-sandbox`;
    }
  }

  if (latestChangelogEl) {
    const items = parseChangelog(latest.body);
    latestChangelogEl.innerHTML = items.map((line) => `<li>${escapeHtml(line)}</li>`).join("");
  }

  renderReleaseTableRows();

  const syncEl = document.getElementById("releases-sync-status");
  if (syncEl) syncEl.textContent = `${tag} ${statusLabel} (${visibleCount})`;
}

async function loadReleases(force = false) {
  const syncEl = document.getElementById("releases-sync-status");
  if (!force) {
    try {
      const raw = sessionStorage.getItem(CACHE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Date.now() - parsed.ts < CACHE_TTL_MS && Array.isArray(parsed.data)) {
          renderReleases(parsed.data, "synced");
          return;
        }
      }
    } catch {
      // Ignore storage errors
    }
  }

  if (syncEl) syncEl.textContent = "Checking GitHub";
  try {
    const res = await fetch(RELEASES_API, { headers: { Accept: "application/vnd.github+json" } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const published = Array.isArray(data) ? data.filter((r) => !r.draft) : [];
    if (published.length) {
      try {
        sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data: published }));
      } catch {
        // Ignore storage quota
      }
      renderReleases(published, "live");
    }
  } catch {
    if (syncEl) syncEl.textContent = "v1.3.0 cached";
  }
}

function warmStageImages() {
  document.querySelectorAll(".stage-img").forEach((img) => {
    if (img.decode) {
      img.decode().catch(() => {});
    }
  });
}

// Hero Stage Quick-Switcher
const heroStageImgs = Array.from(document.querySelectorAll("#intro-stage-frame .stage-img"));
const heroStageCaption = document.getElementById("hero-stage-caption");
const heroStageBtns = Array.from(document.querySelectorAll("[data-hero-screen]"));
heroStageBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const idx = Number(btn.getAttribute("data-hero-screen"));
    const item = HERO_SCREENS[idx];
    if (!item || !heroStageImgs.length || !heroStageCaption) return;
    heroStageBtns.forEach((b, i) => {
      const active = i === idx;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    heroStageImgs.forEach((img, i) => {
      img.classList.toggle("is-visible", i === idx);
    });
    heroStageCaption.textContent = item.caption;
  });
});

// Interactive 32-Stream Scenario Bench
const scenarioBtns = Array.from(document.querySelectorAll("[data-scenario]"));
const benchBrowserStat = document.getElementById("bench-browser-stat");
const benchBrowserMeter = document.getElementById("bench-browser-meter");
const benchBrowserNote = document.getElementById("bench-browser-note");
const benchHdStat = document.getElementById("bench-hd-stat");
const benchHdMeter = document.getElementById("bench-hd-meter");
const benchHdNote = document.getElementById("bench-hd-note");

scenarioBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.getAttribute("data-scenario");
    const sc = BENCH_SCENARIOS[key];
    if (!sc) return;
    scenarioBtns.forEach((b) => b.setAttribute("aria-selected", b === btn ? "true" : "false"));
    if (benchBrowserStat) benchBrowserStat.textContent = sc.browserStat;
    if (benchBrowserMeter) benchBrowserMeter.style.setProperty("--meter", String(sc.browserMeter));
    if (benchBrowserNote) benchBrowserNote.textContent = sc.browserNote;
    if (benchHdStat) benchHdStat.textContent = sc.hdStat;
    if (benchHdMeter) benchHdMeter.style.setProperty("--meter", String(sc.hdMeter));
    if (benchHdNote) benchHdNote.textContent = sc.hdNote;
  });
});

// Workspace Tab & Walkthrough Switcher
const stepItems = Array.from(document.querySelectorAll(".moment-item"));
const stepButtons = Array.from(document.querySelectorAll(".moment-step"));
const stageImages = Array.from(document.querySelectorAll("#workspace-stage-frame .stage-img"));
const stageCaption = document.getElementById("stage-caption");
let activeScreen = 0;

function selectScreen(index) {
  if (index === activeScreen || index < 0 || index >= stepButtons.length) return;
  activeScreen = index;
  stepItems.forEach((item, i) => item.classList.toggle("is-active", i === index));
  stepButtons.forEach((btn, i) => {
    btn.setAttribute("aria-selected", i === index ? "true" : "false");
  });
  stageImages.forEach((img, i) => {
    img.classList.toggle("is-visible", i === index);
  });
  if (stageCaption && WORKSPACE_CAPTIONS[index]) {
    stageCaption.textContent = WORKSPACE_CAPTIONS[index];
  }
}

stepItems.forEach((item, index) => {
  item.addEventListener("click", () => selectScreen(index));
});

const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
if (!prefersReduced && "IntersectionObserver" in window) {
  const observer = new IntersectionObserver(
    (entries) => {
      if (window.innerWidth <= 960) return;
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          const idx = Number(entry.target.getAttribute("data-screen-index"));
          if (!Number.isNaN(idx)) selectScreen(idx);
        }
      });
    },
    { rootMargin: "-35% 0px -45% 0px", threshold: 0.1 }
  );
  stepButtons.forEach((btn) => observer.observe(btn));
}

// Reviews
function parseRating(body) {
  const m = String(body || "").match(/Rating:\s*([1-5])\s*\/\s*5/i);
  const val = m ? Number(m[1]) : 5;
  return `${val} / 5`;
}

function cleanReviewBody(body) {
  return String(body || "")
    .replace(/^\*\*Rating:\*\*.*$/gim, "")
    .replace(/^\*\*Version \/ OS:\*\*.*$/gim, "")
    .replace(/^Rating:.*$/gim, "")
    .replace(/^Version \/ OS:.*$/gim, "")
    .trim();
}

async function loadReviews() {
  const listEl = document.getElementById("reviews-list");
  const statusEl = document.getElementById("reviews-status");
  if (!listEl || !statusEl) return;

  try {
    const res = await fetch(REVIEWS_API, { headers: { Accept: "application/vnd.github+json" } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const issues = await res.json();
    const reviews = Array.isArray(issues) ? issues.filter((i) => !i.pull_request) : [];
    statusEl.textContent = `${reviews.length} published`;

    if (!reviews.length) {
      listEl.innerHTML = `<div class="review-empty"><p>No reviews posted yet. Try HyperDrain on your machine and leave the first review on the left.</p></div>`;
      return;
    }

    listEl.innerHTML = reviews
      .map((item) => {
        const user = item.user || {};
        const bodyText = cleanReviewBody(item.body) || "No comment text provided.";
        return `
          <article class="review-item">
            <div class="review-meta">
              <span class="review-author">
                ${user.avatar_url ? `<img src="${escapeHtml(user.avatar_url)}" alt="" width="22" height="22">` : ""}
                <span>@${escapeHtml(user.login || "user")}</span>
              </span>
              <span class="measured review-rating">${escapeHtml(parseRating(item.body))}</span>
            </div>
            <h4>${escapeHtml(item.title)}</h4>
            <p>${escapeHtml(bodyText)}</p>
            <div class="review-foot">
              <span class="measured">${escapeHtml(formatDate(item.created_at))}</span>
              <a href="${escapeHtml(item.html_url)}" target="_blank" rel="noopener noreferrer">Reply (${item.comments || 0})</a>
            </div>
          </article>
        `;
      })
      .join("");
  } catch {
    statusEl.textContent = "GitHub threads";
    listEl.innerHTML = `<div class="review-empty"><p>View and post reviews directly on <a href="https://github.com/${REPO}/issues?q=label%3Areview" target="_blank" rel="noopener noreferrer">GitHub Issues</a>.</p></div>`;
  }
}

document.querySelectorAll("[data-copy-target]").forEach((button) => {
  button.addEventListener("click", async () => {
    const id = button.getAttribute("data-copy-target");
    const target = id ? document.getElementById(id) : null;
    const status = document.getElementById("live-status");
    const text = target && target.textContent ? target.textContent.trim() : "";
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      const prev = button.textContent;
      button.textContent = "Copied";
      if (status) status.textContent = "Launch command copied.";
      window.setTimeout(() => { button.textContent = prev; }, 1600);
    } catch {
      if (status) status.textContent = "Copy failed.";
    }
  });
});

const refreshBtn = document.getElementById("refresh-releases-btn");
if (refreshBtn) refreshBtn.addEventListener("click", () => loadReleases(true));

const toggleReleasesBtn = document.getElementById("toggle-all-releases-btn");
if (toggleReleasesBtn) {
  toggleReleasesBtn.addEventListener("click", () => {
    showAllReleases = !showAllReleases;
    renderReleaseTableRows();
  });
}

const reviewForm = document.getElementById("review-form");
const reviewHelp = document.getElementById("review-form-help");
if (reviewForm) {
  reviewForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const rating = document.getElementById("review-rating").value;
    const env = document.getElementById("review-env").value.trim();
    const title = document.getElementById("review-title").value.trim();
    const body = document.getElementById("review-body").value.trim();

    if (!title || !body) {
      if (reviewHelp) reviewHelp.textContent = "Enter both a summary and comment before opening GitHub.";
      return;
    }

    const formatted = [
      `**Rating:** ${rating}/5`,
      `**Version / OS:** ${env || "Linux x64 AppImage"}`,
      "",
      body
    ].join("\n");

    const params = new URLSearchParams({
      labels: "review",
      title: `[${rating}/5] ${title}`,
      body: formatted
    });

    const url = `https://github.com/${REPO}/issues/new?${params.toString()}`;
    window.open(url, "_blank", "noopener,noreferrer");
    if (reviewHelp) reviewHelp.textContent = "Opened prefilled review form on GitHub Issues.";
  });
}

loadReleases();
loadReviews();
warmStageImages();
