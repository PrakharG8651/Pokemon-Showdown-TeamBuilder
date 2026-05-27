const express = require("express");
const path = require("path");

const app = express();
const PORT = process.env.PORT || 3000;

app.use(express.json());
app.use(express.static(path.join(__dirname, "public")));

app.get("/api/health", (_req, res) => {
  res.json({ ok: true, service: "pokemon-showdown-analyzer" });
});

app.post("/api/recommend", (req, res) => {
  const { format, playstyle, partialTeam, roleNeeds } = req.body ?? {};

  // Placeholder baseline output until ML model is integrated.
  const recommendation = {
    format: format || "gen9ou",
    playstyle: playstyle || "balanced",
    basedOn: {
      partialTeam: partialTeam || "",
      roleNeeds: roleNeeds || ""
    },
    picks: [
      {
        pokemon: "Great Tusk",
        item: "Leftovers",
        moves: ["Rapid Spin", "Earthquake", "Knock Off", "Stealth Rock"],
        evSpread: "252 HP / 252 Def / 4 Atk",
        nature: "Impish",
        reason: "Provides hazard control and physical bulk for many balanced teams."
      },
      {
        pokemon: "Gholdengo",
        item: "Choice Scarf",
        moves: ["Make It Rain", "Shadow Ball", "Focus Blast", "Trick"],
        evSpread: "4 Def / 252 SpA / 252 Spe",
        nature: "Timid",
        reason: "Adds speed control and spinblock support."
      }
    ],
    nextStep: "Replace this placeholder logic with the ranking model output."
  };

  res.json(recommendation);
});

app.listen(PORT, () => {
  console.log(`Server running on http://localhost:${PORT}`);
});
