const form = document.getElementById("recommendation-form");
const resultDiv = document.getElementById("result");
const teamPropertyBoxes = Array.from(document.querySelectorAll("input[name='teamProperties']"));
const teamPropertiesNote = document.getElementById("team-properties-note");
const MAX_TEAM_PROPERTIES = 8;

function refreshTeamPropertyState() {
  const checked = teamPropertyBoxes.filter((box) => box.checked);
  teamPropertiesNote.textContent = `${checked.length} selected (max ${MAX_TEAM_PROPERTIES})`;
  const disableMore = checked.length >= MAX_TEAM_PROPERTIES;
  for (const box of teamPropertyBoxes) {
    if (!box.checked) {
      box.disabled = disableMore;
    } else {
      box.disabled = false;
    }
  }
}

for (const box of teamPropertyBoxes) {
  box.addEventListener("change", refreshTeamPropertyState);
}
refreshTeamPropertyState();

function renderResult(data) {
  const picksHtml = data.picks
    .map(
      (pick) => {
        const imageSrc = pick.image ? `/${pick.image}` : "";
        const imageHtml = imageSrc
          ? `<img class="pick-image" src="${imageSrc}" alt="${pick.pokemon}" loading="lazy" />`
          : "";
        const itemImageHtml = pick.itemImage
          ? `<img class="item-image" src="${pick.itemImage}" alt="${pick.item}" loading="lazy" onerror="this.style.display='none'" />`
          : "";
        return `
        <article class="pick">
          <div class="pick-top">
            ${imageHtml}
            <div>
              <h3>${pick.pokemon}</h3>
              <p><strong>Category:</strong> ${pick.category || "General Fit"}</p>
              <p><strong>Score:</strong> ${pick.score}</p>
            </div>
          </div>
          <p class="item-row"><strong>Item:</strong> ${itemImageHtml}<span>${pick.item}</span></p>
          <p><strong>Moves:</strong> ${pick.moves.join(", ")}</p>
          <p><strong>EVs:</strong> ${pick.evSpread} (${pick.nature})</p>
          <p><strong>Why:</strong> ${pick.reason}</p>
        </article>
      `;
      }
    )
    .join("");

  resultDiv.innerHTML = `
    <p><strong>Format:</strong> ${data.format}</p>
    <p><strong>Playstyle:</strong> ${data.playstyle}</p>
    ${picksHtml}
  `;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const selectedProperties = teamPropertyBoxes
    .filter((box) => box.checked)
    .map((box) => box.value);
  if (selectedProperties.length > MAX_TEAM_PROPERTIES) {
    resultDiv.innerHTML = `<p class='muted'>Please select up to ${MAX_TEAM_PROPERTIES} properties.</p>`;
    return;
  }

  const formData = new FormData(form);
  const payload = Object.fromEntries(formData.entries());
  payload.teamProperties = selectedProperties;
  payload.roleNeeds = selectedProperties.join(", ");

  resultDiv.innerHTML = "<p class='muted'>Loading recommendations...</p>";

  try {
    const response = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      throw new Error("Request failed");
    }

    const data = await response.json();
    renderResult(data);
  } catch (error) {
    resultDiv.innerHTML =
      "<p class='muted'>Could not fetch recommendations. Please try again.</p>";
    console.error(error);
  }
});
