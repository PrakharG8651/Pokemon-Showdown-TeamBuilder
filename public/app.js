const form = document.getElementById("recommendation-form");
const resultDiv = document.getElementById("result");

function renderResult(data) {
  const picksHtml = data.picks
    .map(
      (pick) => `
        <article class="pick">
          <h3>${pick.pokemon} @ ${pick.item}</h3>
          <p><strong>Moves:</strong> ${pick.moves.join(", ")}</p>
          <p><strong>EVs:</strong> ${pick.evSpread} (${pick.nature})</p>
          <p><strong>Why:</strong> ${pick.reason}</p>
        </article>
      `
    )
    .join("");

  resultDiv.innerHTML = `
    <p><strong>Format:</strong> ${data.format}</p>
    <p><strong>Playstyle:</strong> ${data.playstyle}</p>
    ${picksHtml}
    <p class="muted">${data.nextStep}</p>
  `;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const formData = new FormData(form);
  const payload = Object.fromEntries(formData.entries());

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
