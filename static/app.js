const state = {
  results: [],
  selectedAsins: [],
  comparison: null,
  recentRuns: [],
  runtimeSettings: null,
};

const queryInput = document.getElementById("query");
const categoryInput = document.getElementById("category");
const minPriceInput = document.getElementById("min-price");
const maxPriceInput = document.getElementById("max-price");
const useMockInput = document.getElementById("use-mock");
const includeVariationsInput = document.getElementById("include-variations");
const openAiApiKeyInput = document.getElementById("openai-api-key");
const openAiModelInput = document.getElementById("openai-model");
const searchForm = document.getElementById("search-form");
const searchButton = document.getElementById("search-button");
const exampleButton = document.getElementById("example-button");
const compareButton = document.getElementById("compare-button");
const saveSettingsButton = document.getElementById("save-settings-button");
const clearKeyButton = document.getElementById("clear-key-button");
const comparePanel = document.getElementById("compare-panel");
const resultsList = document.getElementById("results-list");
const statusNode = document.getElementById("status");
const selectedCount = document.getElementById("selected-count");
const decisionOutput = document.getElementById("decision-output");
const searchCopy = document.getElementById("search-copy");
const settingsCopy = document.getElementById("settings-copy");
const explanationCopy = document.getElementById("explanation-copy");
const recentRuns = document.getElementById("recent-runs");
const recentList = document.getElementById("recent-list");

function formatMoney(amount, currency = "USD") {
  if (amount === null || amount === undefined) {
    return "Unknown";
  }

  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}

function setStatus(message, kind = "error") {
  statusNode.textContent = message || "";
  statusNode.className = kind === "success" ? "status success" : "status";
}

function updateSelectedCount() {
  selectedCount.textContent = `Selected: ${state.selectedAsins.length}`;
}

function renderRuntimeSettings() {
  const settings = state.runtimeSettings;
  if (!settings) {
    settingsCopy.textContent =
      "Live catalog fetch uses free public APIs and does not need a key. Add an OpenAI key only if you want AI-generated explanation text.";
    return;
  }

  const keyState =
    settings.key_source === "session"
      ? "Using the OpenAI key saved in this browser session."
      : settings.key_source === "env"
        ? "Using the server's configured OpenAI key."
        : "No OpenAI key is active, so explanations will use the deterministic fallback.";

  settingsCopy.textContent = `${settings.note} ${keyState}`;
  openAiModelInput.value = settings.openai_model || "gpt-4.1-mini";
  openAiApiKeyInput.value = "";
}

function renderResults() {
  resultsList.innerHTML = "";
  if (!state.results.length) {
    comparePanel.classList.add("hidden");
    searchCopy.textContent =
      "Search catalog data, pick the listings that matter, then collapse the noise into two explainable decisions.";
    updateSelectedCount();
    return;
  }

  searchCopy.textContent = `${state.results.length} listings ready for comparison. Select at least two to unlock deterministic ranking.`;

  state.results.forEach((item) => {
    const card = document.createElement("article");
    card.className = `listing-card ${state.selectedAsins.includes(item.asin) ? "selected" : ""}`;
    card.innerHTML = `
      <div class="listing-select">
        <input type="checkbox" ${state.selectedAsins.includes(item.asin) ? "checked" : ""} />
      </div>
      <img class="thumb" src="${item.imageUrl || "https://placehold.co/96x96?text=Catalog"}" alt="${item.title}" />
      <div>
        <h3>${item.title}</h3>
        <div class="meta">
          <span>${item.brand || "Unknown brand"}</span>
          <span>${item.marketplace || item.merchantName || "Marketplace"}</span>
          <span>${item.availability}</span>
        </div>
        <div class="price-row">
          <span class="price">${formatMoney(item.effectivePrice, item.currency)}</span>
          ${item.savingsAmount ? `<span class="pill">Save ${formatMoney(item.savingsAmount, item.currency)}</span>` : ""}
          ${item.isPrimeEligible ? `<span class="pill">Prime</span>` : ""}
        </div>
      </div>
    `;

    const checkbox = card.querySelector("input");
    checkbox.addEventListener("change", () => {
      if (state.selectedAsins.includes(item.asin)) {
        state.selectedAsins = state.selectedAsins.filter((asin) => asin !== item.asin);
      } else {
        state.selectedAsins = [...state.selectedAsins, item.asin];
      }
      updateSelectedCount();
      renderResults();
    });

    resultsList.appendChild(card);
  });

  comparePanel.classList.remove("hidden");
  updateSelectedCount();
}

function renderDecision() {
  if (!state.comparison) {
    explanationCopy.textContent = "Explanation mode will appear here after you compare listings.";
    decisionOutput.className = "empty-state";
    decisionOutput.innerHTML = `
      <h3>Two explainable outputs will appear here.</h3>
      <p>Search for a product, select a few close contenders, and this panel will show the winning listing for value and the winning listing for total confidence.</p>
    `;
    return;
  }

  const winners = [state.comparison.winners.bestOverall, state.comparison.winners.bestPrice];
  const winnerCards = winners
    .map(
      (winner) => `
        <article class="result-card">
          <div class="result-label">${winner.label}</div>
          <h3>${winner.title}</h3>
          <p>${winner.rationale}</p>
          <div class="meta">
            <span>${winner.priceSnapshot}</span>
            <span>${winner.tradeoff}</span>
          </div>
          <div class="score-breakdown">
            <div class="score-row">
              <span>Composite score</span>
              <strong>${winner.score.toFixed(1)}</strong>
            </div>
            <div class="score-bar">
              <div class="score-fill" style="width: ${winner.score}%"></div>
            </div>
            ${winner.supportingFactors
              .map((factor) => `<div class="meta"><span>${factor}</span></div>`)
              .join("")}
          </div>
        </article>
      `,
    )
    .join("");

  const breakdownRows = state.comparison.breakdowns
    .map(
      (breakdown) => `
        <article class="breakdown-row">
          <h3>${breakdown.title}</h3>
          <div class="meta">
            <span>Price ${breakdown.scores.price.toFixed(1)}</span>
            <span>Offers ${breakdown.scores.offers.toFixed(1)}</span>
            <span>Trust ${breakdown.scores.trust.toFixed(1)}</span>
            <span>Overall ${breakdown.scores.compositeOverall.toFixed(1)}</span>
          </div>
          <p>${
            breakdown.disqualifiedReasons.length
              ? breakdown.disqualifiedReasons.join(" ")
              : breakdown.reasons.slice(0, 3).join(" ")
          }</p>
        </article>
      `,
    )
    .join("");

  explanationCopy.textContent =
    state.comparison.explanationSource === "llm"
      ? "AI-generated explanation text is active for this comparison."
      : "This comparison is using the deterministic fallback explanation because no live explanation key is active or the model call did not complete.";

  decisionOutput.className = "";
  decisionOutput.innerHTML = `
    <section class="result-grid">${winnerCards}</section>
    <section class="breakdown-table">${breakdownRows}</section>
  `;
}

function renderRecentRuns() {
  if (!state.recentRuns.length) {
    recentRuns.classList.add("hidden");
    return;
  }

  recentRuns.classList.remove("hidden");
  recentList.innerHTML = state.recentRuns
    .map((id) => `<span class="pill">${id}</span>`)
    .join("");
}

async function loadRuntimeSettings() {
  try {
    const response = await fetch("/api/runtime-settings");
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || payload.error || "Could not load live settings");
    }
    state.runtimeSettings = payload;
    renderRuntimeSettings();
  } catch (error) {
    settingsCopy.textContent =
      error.message || "Could not load live settings. You can still use mock mode and fallback explanations.";
  }
}

async function saveRuntimeSettings({ clearKey = false } = {}) {
  saveSettingsButton.disabled = true;
  clearKeyButton.disabled = true;

  const payload = {
    openai_model: openAiModelInput.value.trim() || null,
    clear_openai_api_key: clearKey,
  };
  const keyValue = openAiApiKeyInput.value.trim();
  if (!clearKey && keyValue) {
    payload.openai_api_key = keyValue;
  }

  try {
    const response = await fetch("/api/runtime-settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || data.error || "Could not save live settings");
    }
    state.runtimeSettings = data;
    renderRuntimeSettings();
    setStatus(
      clearKey
        ? "Saved key cleared. Live fetch still works, and explanations will use the active fallback or env key."
        : "Live settings updated. The next comparison will use the saved explanation settings if available.",
      "success",
    );
  } catch (error) {
    setStatus(error.message || "Could not save live settings");
  } finally {
    saveSettingsButton.disabled = false;
    clearKeyButton.disabled = false;
  }
}

async function searchProducts(event) {
  event.preventDefault();
  searchButton.disabled = true;
  setStatus("");
  state.comparison = null;
  renderDecision();

  const filters = {};
  if (categoryInput.value) filters.category = categoryInput.value;
  if (minPriceInput.value) filters.min_price = Number(minPriceInput.value);
  if (maxPriceInput.value) filters.max_price = Number(maxPriceInput.value);

  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: queryInput.value,
        filters,
        use_mock: useMockInput.checked,
      }),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || payload.error || "Search failed");
    }

    state.results = payload.items || [];
    state.selectedAsins = state.results.slice(0, Math.min(3, state.results.length)).map((item) => item.asin);
    renderResults();
    setStatus(`Loaded ${state.results.length} products from the ${payload.source} provider.`, "success");
  } catch (error) {
    setStatus(error.message || "Search failed");
  } finally {
    searchButton.disabled = false;
  }
}

async function compareProducts() {
  if (state.selectedAsins.length < 2) {
    setStatus("Pick at least two listings before comparing.");
    return;
  }

  compareButton.disabled = true;
  setStatus("");

  try {
    const response = await fetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        asins: state.selectedAsins,
        include_variations: includeVariationsInput.checked,
        use_mock: useMockInput.checked,
      }),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || payload.error || "Comparison failed");
    }

    state.comparison = payload;
    state.recentRuns = [payload.id, ...state.recentRuns.filter((id) => id !== payload.id)].slice(0, 6);
    renderDecision();
    renderRecentRuns();
    setStatus(
      `Decision ready. ${payload.winners.bestOverall.title} leads overall, using ${payload.explanationSource === "llm" ? "AI" : "fallback"} explanations.`,
      "success",
    );
  } catch (error) {
    setStatus(error.message || "Comparison failed");
  } finally {
    compareButton.disabled = false;
  }
}

searchForm.addEventListener("submit", searchProducts);
compareButton.addEventListener("click", compareProducts);
saveSettingsButton.addEventListener("click", () => saveRuntimeSettings());
clearKeyButton.addEventListener("click", () => saveRuntimeSettings({ clearKey: true }));
exampleButton.addEventListener("click", () => {
  queryInput.value = "laptop";
  categoryInput.value = "Electronics";
  minPriceInput.value = "100";
  maxPriceInput.value = "1500";
});

updateSelectedCount();
renderDecision();
loadRuntimeSettings();
