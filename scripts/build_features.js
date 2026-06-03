const fs = require("fs/promises");
const path = require("path");

const TYPE_LIST = [
  "normal",
  "fire",
  "water",
  "electric",
  "grass",
  "ice",
  "fighting",
  "poison",
  "ground",
  "flying",
  "psychic",
  "bug",
  "rock",
  "ghost",
  "dragon",
  "dark",
  "steel",
  "fairy"
];

const DEFAULT_FORMATS = ["gen9ou", "gen9ubers"];

const ROLE_MOVES = {
  hazardSetter: ["stealthrock", "spikes", "toxicspikes", "stickyweb", "stoneaxe"],
  hazardRemoval: ["rapidspin", "defog", "mortalspin", "tidyup", "courtchange"],
  pivot: ["uturn", "voltswitch", "flipturn", "partingshot", "teleport", "chillyreception"],
  recovery: ["recover", "roost", "slackoff", "softboiled", "wish", "moonlight", "morningsun"],
  setup: ["swordsdance", "nastyplot", "calmmind", "dragondance", "bulkup", "quiverdance", "victorydance"],
  speedControl: ["thunderwave", "tailwind", "trickroom", "icywind", "electroweb", "glare"],
  priority: ["suckerpunch", "extremespeed", "iceshard", "bulletpunch", "machpunch", "aquajet", "vacuumwave"],
  statusSpreader: ["toxic", "willowisp", "thunderwave", "glare", "spore", "stunspore", "nuzzle", "yawn"],
  phazer: ["roar", "whirlwind", "dragontail", "circlethrow", "haze"],
  screens: ["reflect", "lightscreen", "auroraveil"],
  trickRoom: ["trickroom"],
  weatherSetter: ["raindance", "sunnyday", "sandstorm", "snowscape", "chillyreception"],
  terrainSetter: ["electricterrain", "grassyterrain", "psychicterrain", "mistyterrain"],
  cleric: ["healbell", "aromatherapy", "healingwish", "lunarblessing"],
  wishSupport: ["wish"],
  itemRemoval: ["knockoff", "trick", "switcheroo"],
  stallbreaker: ["taunt", "encore", "disable", "substitute", "toxic"],
  trapping: ["meanlook", "block", "spiderweb", "magmastorm", "thousandwaves"],
  redirection: ["followme", "ragepowder"],
  fakeOut: ["fakeout"],
  doublesSupport: ["helpinghand", "wideguard", "quickguard", "coaching"]
};

function parseFormats(value) {
  return String(value)
    .split(/[,\s]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function parseArgs(argv) {
  const args = {
    month: null,
    formats: DEFAULT_FORMATS
  };
  const positional = [];

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--month" && argv[i + 1]) {
      args.month = argv[++i];
    } else if (arg === "--formats" && argv[i + 1]) {
      args.formats = parseFormats(argv[++i]);
    } else if (!arg.startsWith("--")) {
      positional.push(arg);
    }
  }

  if (!args.month && positional[0]) {
    args.month = positional[0];
  }
  if (args.formats === DEFAULT_FORMATS && positional[1]) {
    args.formats = parseFormats(positional.slice(1).join(" "));
  }

  if (!args.month) {
    throw new Error("Missing --month YYYY-MM");
  }

  return args;
}

function toNameMap(metaList) {
  const map = new Map();
  for (const mon of metaList) {
    map.set(mon.inputName.toLowerCase(), mon);
    map.set(mon.pokeApiName.toLowerCase(), mon);
    map.set(mon.speciesName.toLowerCase(), mon);
  }
  return map;
}

function normalizeName(name) {
  return String(name || "").trim().toLowerCase();
}

function normalizeKey(name) {
  return normalizeName(name).replace(/[^a-z0-9]/g, "");
}

function normalizePercent(value) {
  if (!Number.isFinite(value)) return 0;
  // chaos values are percentages; convert to [0,1]
  return Math.max(0, Math.min(1, value / 100));
}

function getStatMap(statsArray) {
  const map = new Map();
  for (const stat of statsArray || []) {
    map.set(stat.name, stat.baseStat);
  }
  return map;
}

function getRoleScores(moveWeights, itemWeights) {
  const scores = Object.fromEntries(Object.keys(ROLE_MOVES).map((role) => [role, 0]));

  for (const [role, moves] of Object.entries(ROLE_MOVES)) {
    for (const move of moves) {
      scores[role] += normalizePercent(moveWeights[move] || 0);
    }
    scores[role] = Math.min(1, scores[role]);
  }

  if (itemWeights.choicescarf) {
    scores.speedControl = Math.min(1, scores.speedControl + normalizePercent(itemWeights.choicescarf));
  }

  return scores;
}

function topKeyByWeight(weightMap) {
  let topName = null;
  let topVal = -1;
  for (const [name, val] of Object.entries(weightMap || {})) {
    if (Number(val) > topVal) {
      topVal = Number(val);
      topName = name;
    }
  }
  return topName;
}

function topNKeysByWeight(weightMap, n) {
  return Object.entries(weightMap || {})
    .sort((a, b) => Number(b[1] || 0) - Number(a[1] || 0))
    .slice(0, n)
    .map(([name]) => name);
}

function buildTypeVector(types) {
  const set = new Set((types || []).map((t) => t.toLowerCase()));
  const vector = {};
  for (const t of TYPE_LIST) {
    vector[`type_${t}`] = set.has(t) ? 1 : 0;
  }
  return vector;
}

function mergeChaosEntries(entries) {
  const merged = {
    rawCount: 0,
    usage: 0,
    viabilityCeiling: 0,
    moves: {},
    items: {},
    abilities: {},
    teammates: {}
  };

  for (const e of entries) {
    const rawCount = Number(e["Raw count"] || 0);
    merged.rawCount += rawCount;
    merged.usage += Number(e.usage || 0) * rawCount;
    merged.viabilityCeiling += Number(e["Viability Ceiling"] || 0) * rawCount;

    for (const [name, val] of Object.entries(e.Moves || {})) {
      const key = normalizeKey(name);
      merged.moves[key] = (merged.moves[key] || 0) + Number(val);
    }
    for (const [name, val] of Object.entries(e.Items || {})) {
      const key = normalizeKey(name);
      merged.items[key] = (merged.items[key] || 0) + Number(val);
    }
    for (const [name, val] of Object.entries(e.Abilities || {})) {
      const key = normalizeKey(name);
      merged.abilities[key] = (merged.abilities[key] || 0) + Number(val);
    }
    for (const [name, val] of Object.entries(e.Teammates || {})) {
      merged.teammates[name] = (merged.teammates[name] || 0) + Number(val) * rawCount;
    }
  }

  if (merged.rawCount > 0) {
    merged.usage /= merged.rawCount;
    merged.viabilityCeiling /= merged.rawCount;
    for (const bucket of [merged.moves, merged.items, merged.abilities]) {
      const total = Object.values(bucket).reduce((sum, value) => sum + Number(value || 0), 0);
      for (const key of Object.keys(bucket)) {
        bucket[key] = total > 0 ? (bucket[key] / total) * 100 : 0;
      }
    }
  }

  return merged;
}

async function readJson(filePath) {
  const content = await fs.readFile(filePath, "utf8");
  return JSON.parse(content);
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const root = path.resolve(__dirname, "..");
  const processedDir = path.join(root, "data", "processed");
  const rawDir = path.join(root, "data", "raw", args.month);

  const metaPath = path.join(processedDir, `pokemon_meta_${args.month}.json`);
  const metaList = await readJson(metaPath);
  const nameMap = toNameMap(metaList);

  const chaosByPokemon = new Map();

  for (const format of args.formats) {
    const chaosPath = path.join(rawDir, `${format}-chaos.json`);
    let chaos;
    try {
      chaos = await readJson(chaosPath);
    } catch (_err) {
      console.warn(`[warn] Missing chaos for ${format}, skipping`);
      continue;
    }

    for (const [name, entry] of Object.entries(chaos.data || {})) {
      const key = normalizeName(name);
      if (!chaosByPokemon.has(key)) chaosByPokemon.set(key, []);
      chaosByPokemon.get(key).push(entry);
    }
  }

  const records = [];

  for (const mon of metaList) {
    const statMap = getStatMap(mon.stats);
    const hp = Number(statMap.get("hp") || 0);
    const atk = Number(statMap.get("attack") || 0);
    const def = Number(statMap.get("defense") || 0);
    const spa = Number(statMap.get("special-attack") || 0);
    const spd = Number(statMap.get("special-defense") || 0);
    const spe = Number(statMap.get("speed") || 0);
    const bst = hp + atk + def + spa + spd + spe;

    const candidates = [
      mon.inputName,
      mon.speciesName,
      mon.pokeApiName,
      mon.inputName.replace(/-/g, " ")
    ]
      .map(normalizeName)
      .filter(Boolean);

    let chaosEntries = [];
    for (const c of candidates) {
      if (chaosByPokemon.has(c)) {
        chaosEntries = chaosByPokemon.get(c);
        break;
      }
      const mapped = nameMap.get(c);
      if (mapped && chaosByPokemon.has(normalizeName(mapped.inputName))) {
        chaosEntries = chaosByPokemon.get(normalizeName(mapped.inputName));
        break;
      }
    }

    const merged = mergeChaosEntries(chaosEntries);
    const roles = getRoleScores(merged.moves, merged.items);

    const featureRow = {
      name: mon.inputName,
      speciesName: mon.speciesName,
      pokeApiName: mon.pokeApiName,
      formats: args.formats,
      usageScore: normalizePercent(merged.usage),
      viabilityScore: normalizePercent(merged.viabilityCeiling),
      rawCount: merged.rawCount,
      stats: {
        hp,
        atk,
        def,
        spa,
        spd,
        spe,
        bst
      },
      statFeatures: {
        hpNorm: hp / 255,
        atkNorm: atk / 255,
        defNorm: def / 255,
        spaNorm: spa / 255,
        spdNorm: spd / 255,
        speNorm: spe / 255,
        bstNorm: bst / (6 * 255),
        physicalBias: (atk - spa) / 255,
        specialBias: (spa - atk) / 255,
        bulkIndex: (hp + def + spd) / (3 * 255)
      },
      typeFeatures: buildTypeVector(mon.types),
      roleScores: roles,
      topAbility: topKeyByWeight(merged.abilities),
      topItem: topKeyByWeight(merged.items),
      topMove: topKeyByWeight(merged.moves),
      topAbilities: topNKeysByWeight(merged.abilities, 3),
      topItems: topNKeysByWeight(merged.items, 3),
      topMoves: topNKeysByWeight(merged.moves, 8),
      topTeammates: Object.entries(merged.teammates)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 10)
        .map(([name, value]) => ({ name, weight: value })),
      image: mon.images?.artworkPath || mon.images?.spritePath || null
    };

    records.push(featureRow);
  }

  records.sort((a, b) => b.usageScore - a.usageScore);

  const output = {
    createdAt: new Date().toISOString(),
    month: args.month,
    formats: args.formats,
    featureCount: records.length,
    records
  };

  const outputPath = path.join(processedDir, `features_${args.month}.json`);
  await fs.writeFile(outputPath, JSON.stringify(output, null, 2), "utf8");

  console.log(`[done] features=${records.length}`);
  console.log(`[done] output=${path.relative(root, outputPath).replace(/\\/g, "/")}`);
}

main().catch((err) => {
  console.error("[fatal]", err);
  process.exit(1);
});
