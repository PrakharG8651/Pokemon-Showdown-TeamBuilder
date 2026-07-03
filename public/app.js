const form = document.getElementById("recommendation-form");
const resultDiv = document.getElementById("result");
const modelNote = document.getElementById("model-note");
const healthPill = document.getElementById("health-pill");
const teamPropertyBoxes = Array.from(document.querySelectorAll("input[name='teamProperties']"));
const teamPropertiesNote = document.getElementById("team-properties-note");
const MAX_TEAM_PROPERTIES = 8;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function percent(value) {
  return `${Math.round(Math.max(0, Math.min(1, Number(value || 0))) * 100)}%`;
}

function refreshTeamPropertyState() {
  const checked = teamPropertyBoxes.filter((box) => box.checked);
  teamPropertiesNote.textContent = `${checked.length} selected (max ${MAX_TEAM_PROPERTIES})`;
  const disableMore = checked.length >= MAX_TEAM_PROPERTIES;
  for (const box of teamPropertyBoxes) {
    box.disabled = !box.checked && disableMore;
  }
}

async function refreshHealth() {
  try {
    const response = await fetch("/api/health");
    const data = await response.json();
    healthPill.textContent = data.ok ? "API online" : "API unavailable";
    healthPill.classList.toggle("is-online", Boolean(data.ok));
  } catch (_error) {
    healthPill.textContent = "API unavailable";
    healthPill.classList.remove("is-online");
  }
}

function renderRoleBars(roleProfile = []) {
  return roleProfile
    .map(
      (role) => `
        <div class="role-meter">
          <span>${escapeHtml(role.label)}</span>
          <div class="meter-track"><div style="width: ${percent(role.score)}"></div></div>
        </div>
      `
    )
    .join("");
}

function renderScoreBreakdown(breakdown = {}) {
  const labels = {
    synergy: "Synergy",
    role: "Role",
    coverage: "Coverage",
    structure: "Structure",
    playstyle: "Style",
    confidence: "Data",
    category: "Category",
    teamEvidence: "Teams"
  };

  return Object.entries(labels)
    .filter(([key]) => breakdown[key] !== undefined)
    .map(
      ([key, label]) => `
        <div class="expert-score">
          <span>${label}</span>
          <strong>${percent(breakdown[key])}</strong>
        </div>
      `
    )
    .join("");
}

function renderTeamFitNotes(notes = []) {
  if (!notes.length) return "";
  return `
    <div class="fit-notes">
      ${notes.map((note) => `<span>${escapeHtml(note)}</span>`).join("")}
    </div>
  `;
}

function renderTeammates(teammates = []) {
  if (!teammates.length) return "";
  return `
    <div class="teammate-block">
      <p>Common teammates</p>
      <div class="teammates">
        ${teammates.map((mate) => `<span>${escapeHtml(mate.name)}</span>`).join("")}
      </div>
    </div>
  `;
}

function renderResult(data) {
  modelNote.textContent = `${data.model.type.replaceAll("-", " ")} / ${data.model.month}`;

  if (!data.picks?.length) {
    resultDiv.innerHTML = `<div class="empty-state">No picks matched this request.</div>`;
    return;
  }

  resultDiv.innerHTML = data.picks
    .map((pick, index) => {
      const imageHtml = pick.image
        ? `<img class="pick-image" src="/${escapeHtml(pick.image)}" alt="${escapeHtml(pick.pokemon)}" loading="lazy" />`
        : "";
      const itemImageHtml = pick.itemImage
        ? `<img class="item-image" src="${escapeHtml(pick.itemImage)}" alt="${escapeHtml(pick.item)}" loading="lazy" onerror="this.style.display='none'" />`
        : "";

      return `
        <article class="pick">
          <div class="rank">#${index + 1}</div>
          <div class="pick-top">
            ${imageHtml}
            <div class="pick-title">
              <p>${escapeHtml(pick.category || "General fit")}</p>
              <h3>${escapeHtml(pick.pokemon)}</h3>
              <div class="score-row">
                <span>Fit ${percent(pick.score)}</span>
                <span>Usage ${percent(pick.usageScore)}</span>
                <span>Ceiling ${percent(pick.viabilityScore)}</span>
              </div>
            </div>
          </div>

          <div class="build-lines">
            <p><strong>Item</strong> ${itemImageHtml}<span>${escapeHtml(pick.item || "Leftovers")}</span></p>
            <p><strong>EVs</strong> ${escapeHtml(pick.evSpread)} <span class="nature">${escapeHtml(pick.nature)}</span></p>
            <p><strong>Moves</strong> ${escapeHtml((pick.moves || []).join(", "))}</p>
          </div>

          <div class="role-bars">${renderRoleBars(pick.roleProfile)}</div>
          <div class="expert-grid">${renderScoreBreakdown(pick.scoreBreakdown)}</div>
          ${renderTeamFitNotes(pick.teamFitNotes)}
          ${renderTeammates(pick.topTeammates)}
          <p class="reason">${escapeHtml(pick.reason)}</p>
        </article>
      `;
    })
    .join("");
}

for (const box of teamPropertyBoxes) {
  box.addEventListener("change", refreshTeamPropertyState);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const selectedProperties = teamPropertyBoxes.filter((box) => box.checked).map((box) => box.value);
  if (selectedProperties.length > MAX_TEAM_PROPERTIES) {
    resultDiv.innerHTML = `<div class="empty-state">Select up to ${MAX_TEAM_PROPERTIES} role needs.</div>`;
    return;
  }

  const formData = new FormData(form);
  const payload = Object.fromEntries(formData.entries());
  payload.teamProperties = selectedProperties;
  payload.roleNeeds = selectedProperties.join(", ");

  modelNote.textContent = "Scoring candidates...";
  resultDiv.innerHTML = `<div class="empty-state">Loading recommendations...</div>`;

  try {
    const response = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      throw new Error("Request failed");
    }

    renderResult(await response.json());
  } catch (error) {
    modelNote.textContent = "Recommendation request failed";
    resultDiv.innerHTML = `<div class="empty-state">Could not fetch recommendations. Check the server output for details.</div>`;
    console.error(error);
  }
});

refreshTeamPropertyState();
refreshHealth();
