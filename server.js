const express = require("express");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFile } = require("child_process");

const app = express();
const PORT = process.env.PORT || 3000;

function resolvePythonCommand() {
  if (process.env.PYTHON) return process.env.PYTHON;

  const bundledPython = path.join(
    os.homedir(),
    ".cache",
    "codex-runtimes",
    "codex-primary-runtime",
    "dependencies",
    "python",
    "python.exe"
  );
  if (fs.existsSync(bundledPython)) return bundledPython;

  return "python";
}

app.use(express.json());
app.use(express.static(path.join(__dirname, "public")));
app.use("/data", express.static(path.join(__dirname, "data")));

app.get("/api/health", (_req, res) => {
  res.json({ ok: true, service: "pokemon-showdown-analyzer" });
});

app.post("/api/recommend", (req, res) => {
  const { format, playstyle, partialTeam, roleNeeds, teamProperties, month, topK } = req.body ?? {};
  const modelMonth = month || "2026-04";
  const roleNeedsText = Array.isArray(teamProperties)
    ? teamProperties.join(", ")
    : roleNeeds || "";

  const args = [
    "scripts/recommend_ranker.py",
    "--month",
    modelMonth,
    "--format",
    format || "gen9ou",
    "--partial-team",
    partialTeam || "",
    "--role-needs",
    roleNeedsText,
    "--playstyle",
    playstyle || "balanced",
    "--topk",
    String(topK || 6)
  ];

  execFile(resolvePythonCommand(), args, { cwd: __dirname }, (error, stdout, stderr) => {
    if (error) {
      return res.status(500).json({
        error: "Model inference failed",
        details: stderr || error.message
      });
    }

    try {
      const data = JSON.parse(stdout.trim());
      return res.json({
        format: format || "gen9ou",
        playstyle: playstyle || "balanced",
        basedOn: {
          partialTeam: partialTeam || "",
          roleNeeds: roleNeedsText
        },
        model: {
          type: data.scoringMode || "logistic-ranker-baseline",
          month: modelMonth
        },
        recognizedTeam: data.partialTeamRecognized || [],
        picks: data.picks || []
      });
    } catch (parseErr) {
      return res.status(500).json({
        error: "Could not parse model output",
        details: parseErr.message
      });
    }
  });
});

app.listen(PORT, () => {
  console.log(`Server running on http://localhost:${PORT}`);
});
