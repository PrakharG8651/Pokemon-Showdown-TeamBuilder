const fs = require("fs/promises");
const path = require("path");

const DEFAULT_FORMATS = ["gen9ou", "gen9ubers"];

function parseFormats(value) {
  return String(value)
    .split(/[,\s]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function parseArgs(argv) {
  const args = {
    month: null,
    formats: DEFAULT_FORMATS,
    negPerPos: 3,
    topTeammatesPerAnchor: 20,
    minTeammateWeight: 5000
  };

  const positional = [];

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--month" && argv[i + 1]) {
      args.month = argv[++i];
    } else if (arg === "--formats" && argv[i + 1]) {
      args.formats = parseFormats(argv[++i]);
    } else if (arg === "--neg-per-pos" && argv[i + 1]) {
      args.negPerPos = Number(argv[++i]);
    } else if (arg === "--top-teammates" && argv[i + 1]) {
      args.topTeammatesPerAnchor = Number(argv[++i]);
    } else if (arg === "--min-weight" && argv[i + 1]) {
      args.minTeammateWeight = Number(argv[++i]);
    } else if (!arg.startsWith("--")) {
      positional.push(arg);
    }
  }

  if (!args.month && positional[0]) args.month = positional[0];
  if (args.formats === DEFAULT_FORMATS && positional.length > 1) {
    const rest = positional.slice(1);
    const formatTokens = [];
    const numericTokens = [];

    for (const token of rest) {
      const asNumber = Number(token);
      if (Number.isFinite(asNumber)) {
        numericTokens.push(asNumber);
      } else if (token.includes(",") || /^[a-z0-9]+$/i.test(token)) {
        formatTokens.push(token);
      }
    }

    if (formatTokens.length) {
      args.formats = parseFormats(formatTokens.join(","));
    }
    if (Number.isNaN(args.negPerPos) && Number.isFinite(numericTokens[0])) {
      args.negPerPos = numericTokens[0];
    }
    if (Number.isNaN(args.topTeammatesPerAnchor) && Number.isFinite(numericTokens[1])) {
      args.topTeammatesPerAnchor = numericTokens[1];
    }
    if (Number.isNaN(args.minTeammateWeight) && Number.isFinite(numericTokens[2])) {
      args.minTeammateWeight = numericTokens[2];
    }
  }

  if (!args.month) {
    throw new Error("Missing --month YYYY-MM");
  }
  if (!Number.isFinite(args.negPerPos) || args.negPerPos < 0) args.negPerPos = 3;
  if (!Number.isFinite(args.topTeammatesPerAnchor) || args.topTeammatesPerAnchor <= 0) {
    args.topTeammatesPerAnchor = 20;
  }
  if (!Number.isFinite(args.minTeammateWeight) || args.minTeammateWeight < 0) {
    args.minTeammateWeight = 5000;
  }
  return args;
}

async function readJson(filePath) {
  const content = await fs.readFile(filePath, "utf8");
  return JSON.parse(content);
}

function mulberry32(seed) {
  return function random() {
    let t = (seed += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function weightedSample(items, weightFn, rng, count, excludedSet) {
  const pool = items.filter((item) => !excludedSet.has(item.name));
  const picked = [];
  const used = new Set();

  for (let i = 0; i < count && pool.length > 0; i += 1) {
    const total = pool.reduce((sum, item) => {
      if (used.has(item.name)) return sum;
      return sum + Math.max(1e-9, weightFn(item));
    }, 0);

    if (total <= 0) break;
    let target = rng() * total;
    let choice = null;

    for (const item of pool) {
      if (used.has(item.name)) continue;
      target -= Math.max(1e-9, weightFn(item));
      if (target <= 0) {
        choice = item;
        break;
      }
    }

    if (!choice) break;
    used.add(choice.name);
    picked.push(choice);
  }

  return picked;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const root = path.resolve(__dirname, "..");
  const rawDir = path.join(root, "data", "raw", args.month);
  const processedDir = path.join(root, "data", "processed");

  const featurePath = path.join(processedDir, `features_${args.month}.json`);
  const featureData = await readJson(featurePath);
  const featureRecords = featureData.records || [];

  const featureByName = new Map();
  for (const record of featureRecords) {
    featureByName.set(record.name.toLowerCase(), record);
  }

  const usageByName = new Map();
  for (const record of featureRecords) {
    usageByName.set(record.name, Math.max(1e-6, record.usageScore));
  }

  const teammateAgg = new Map();

  for (const format of args.formats) {
    const chaosPath = path.join(rawDir, `${format}-chaos.json`);
    let chaos;
    try {
      chaos = await readJson(chaosPath);
    } catch (_err) {
      console.warn(`[warn] Missing chaos for ${format}, skipping`);
      continue;
    }

    for (const [anchor, entry] of Object.entries(chaos.data || {})) {
      const anchorKey = anchor.toLowerCase();
      const teammateMap = entry.Teammates || {};
      if (!teammateAgg.has(anchorKey)) teammateAgg.set(anchorKey, new Map());
      const map = teammateAgg.get(anchorKey);

      for (const [mateName, weight] of Object.entries(teammateMap)) {
        map.set(mateName, (map.get(mateName) || 0) + Number(weight || 0));
      }
    }
  }

  const candidates = featureRecords.map((r) => ({ name: r.name, usage: r.usageScore }));
  const rng = mulberry32(202604);
  const pairwise = [];
  const listwise = [];

  for (const [anchorKey, teammateMap] of teammateAgg.entries()) {
    const anchor = featureByName.get(anchorKey);
    if (!anchor) continue;

    const positives = Array.from(teammateMap.entries())
      .filter(([, w]) => w >= args.minTeammateWeight)
      .sort((a, b) => b[1] - a[1])
      .slice(0, args.topTeammatesPerAnchor);

    if (!positives.length) continue;

    const positiveNames = new Set(positives.map(([name]) => name));
    positiveNames.add(anchor.name);

    const listLabels = [];

    for (const [mateName, weight] of positives) {
      const mate = featureByName.get(mateName.toLowerCase());
      if (!mate) continue;

      const positiveWeight = Number(weight || 0);
      pairwise.push({
        formatScope: args.formats,
        anchor: anchor.name,
        candidate: mate.name,
        label: 1,
        teammateWeight: positiveWeight,
        anchorUsage: anchor.usageScore,
        candidateUsage: mate.usageScore
      });
      listLabels.push({
        candidate: mate.name,
        label: 1,
        teammateWeight: positiveWeight
      });

      const negatives = weightedSample(
        candidates,
        (item) => item.usage,
        rng,
        args.negPerPos,
        positiveNames
      );

      for (const neg of negatives) {
        pairwise.push({
          formatScope: args.formats,
          anchor: anchor.name,
          candidate: neg.name,
          label: 0,
          teammateWeight: 0,
          anchorUsage: anchor.usageScore,
          candidateUsage: usageByName.get(neg.name) || 0
        });
        listLabels.push({
          candidate: neg.name,
          label: 0,
          teammateWeight: 0
        });
      }
    }

    listwise.push({
      formatScope: args.formats,
      anchor: anchor.name,
      labels: listLabels
    });
  }

  const output = {
    createdAt: new Date().toISOString(),
    month: args.month,
    formats: args.formats,
    config: {
      negPerPos: args.negPerPos,
      topTeammatesPerAnchor: args.topTeammatesPerAnchor,
      minTeammateWeight: args.minTeammateWeight
    },
    stats: {
      anchors: listwise.length,
      pairwiseExamples: pairwise.length,
      positives: pairwise.filter((r) => r.label === 1).length,
      negatives: pairwise.filter((r) => r.label === 0).length
    },
    pairwise,
    listwise
  };

  const outJsonPath = path.join(processedDir, `train_examples_${args.month}.json`);
  const outJsonlPath = path.join(processedDir, `train_examples_${args.month}.jsonl`);

  await fs.writeFile(outJsonPath, JSON.stringify(output, null, 2), "utf8");
  await fs.writeFile(
    outJsonlPath,
    pairwise.map((row) => JSON.stringify(row)).join("\n") + "\n",
    "utf8"
  );

  console.log(`[done] anchors=${output.stats.anchors}`);
  console.log(`[done] pairwise=${output.stats.pairwiseExamples}`);
  console.log(`[done] positives=${output.stats.positives}`);
  console.log(`[done] negatives=${output.stats.negatives}`);
  console.log(`[done] output_json=${path.relative(root, outJsonPath).replace(/\\/g, "/")}`);
  console.log(`[done] output_jsonl=${path.relative(root, outJsonlPath).replace(/\\/g, "/")}`);
}

main().catch((err) => {
  console.error("[fatal]", err);
  process.exit(1);
});
