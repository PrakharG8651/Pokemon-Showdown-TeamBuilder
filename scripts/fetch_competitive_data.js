const fs = require("fs/promises");
const path = require("path");

const DEFAULT_FORMATS = ["gen9ou", "gen9ubers", "gen9vgc2024regg"];
const DEFAULT_TOP_N = 60;
const NAME_OVERRIDES = {
  "arceus-fairy": ["arceus"],
  "arceus-electric": ["arceus"],
  "arceus-fire": ["arceus"],
  "arceus-flying": ["arceus"],
  "arceus-ghost": ["arceus"],
  "arceus-ground": ["arceus"],
  "arceus-water": ["arceus"],
  basculegion: ["basculegion-male", "basculegion-female", "basculegion"],
  enamorus: ["enamorus-incarnate", "enamorus"],
  giratina: ["giratina-altered", "giratina-origin", "giratina"],
  indeedee: ["indeedee-male", "indeedee-female", "indeedee"],
  keldeo: ["keldeo-ordinary", "keldeo-resolute", "keldeo"],
  landorus: ["landorus-incarnate", "landorus-therian", "landorus"],
  maushold: ["maushold-family-of-four", "maushold-family-of-three", "maushold"],
  mimikyu: ["mimikyu-disguised", "mimikyu-busted", "mimikyu"],
  "necrozma-dawn-wings": ["necrozma-dawn", "necrozma"],
  "necrozma-dusk-mane": ["necrozma-dusk", "necrozma"],
  "ogerpon-cornerstone": ["ogerpon-cornerstone-mask", "ogerpon"],
  "ogerpon-hearthflame": ["ogerpon-hearthflame-mask", "ogerpon"],
  "ogerpon-wellspring": ["ogerpon-wellspring-mask", "ogerpon"],
  palafin: ["palafin-zero", "palafin"],
  thundurus: ["thundurus-incarnate", "thundurus-therian", "thundurus"],
  toxtricity: ["toxtricity-amped", "toxtricity-low-key", "toxtricity"],
  urshifu: ["urshifu-single-strike", "urshifu-rapid-strike", "urshifu"]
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
    formats: DEFAULT_FORMATS,
    topN: DEFAULT_TOP_N,
    downloadImages: true
  };
  const positional = [];

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--month" && argv[i + 1]) {
      args.month = argv[++i];
    } else if (arg === "--formats" && argv[i + 1]) {
      args.formats = parseFormats(argv[++i]);
    } else if (arg === "--top" && argv[i + 1]) {
      args.topN = Number(argv[++i]);
    } else if (arg === "--no-images") {
      args.downloadImages = false;
    } else if (!arg.startsWith("--")) {
      positional.push(arg);
    }
  }

  // Support positional mode:
  // node fetch_competitive_data.js 2026-04 gen9ou,gen9ubers 40
  if (!args.month && positional[0]) {
    args.month = positional[0];
  }
  if (args.formats === DEFAULT_FORMATS && positional[1]) {
    args.formats = parseFormats(positional.slice(1).join(" "));
  }
  if (args.topN === DEFAULT_TOP_N && positional[2]) {
    const value = Number(positional[2]);
    if (Number.isFinite(value) && value > 0) {
      args.topN = value;
    }
  }

  if (!args.month) {
    args.month = getPreviousMonthString();
  }

  return args;
}

function getPreviousMonthString() {
  const now = new Date();
  const year = now.getUTCFullYear();
  const month = now.getUTCMonth();
  const prev = new Date(Date.UTC(year, month - 1, 1));
  const y = prev.getUTCFullYear();
  const m = String(prev.getUTCMonth() + 1).padStart(2, "0");
  return `${y}-${m}`;
}

async function safeFetch(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} for ${url}`);
  }
  return response;
}

async function ensureDir(dir) {
  await fs.mkdir(dir, { recursive: true });
}

function parseUsageTopPokemon(usageText, topN) {
  const lines = usageText.split("\n");
  const picks = [];
  for (const line of lines) {
    // Example row:
    // |  1 | Great Tusk | 31.47456% | ...
    const match = line.match(/^\|\s*\d+\s*\|\s*([^|]+?)\s*\|\s*[\d.]+%/);
    if (!match) continue;
    picks.push(match[1].trim());
    if (picks.length >= topN) break;
  }
  return picks;
}

function normalizeForPokeApi(name) {
  return name
    .toLowerCase()
    .replace(/♀/g, "-f")
    .replace(/♂/g, "-m")
    .replace(/['.:]/g, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/[^a-z0-9-]/g, "");
}

function candidateNames(name) {
  const base = normalizeForPokeApi(name);
  const override = NAME_OVERRIDES[base] || [];
  const variations = new Set([base]);
  override.forEach((item) => variations.add(item));

  // Handle some common Showdown/PokeAPI naming mismatches.
  variations.add(base.replace("-hisui", "-hisuian"));
  variations.add(base.replace("-paldea", "-paldean"));
  variations.add(base.replace("-galar", "-galarian"));
  variations.add(base.replace("-alola", "-alolan"));
  variations.add(base.replace("-therian", "-therian"));
  variations.add(base.replace("-incarnate", "-incarnate"));
  variations.add(base.replace("-wash", "-wash-rotom"));
  variations.add(base.replace("-heat", "-heat-rotom"));
  variations.add(base.replace("-mow", "-mow-rotom"));
  variations.add(base.replace("-frost", "-frost-rotom"));
  variations.add(base.replace("-fan", "-fan-rotom"));

  return Array.from(variations);
}

async function fetchPokemonMeta(name) {
  const candidates = candidateNames(name);

  for (const slug of candidates) {
    try {
      const pokemonResp = await safeFetch(`https://pokeapi.co/api/v2/pokemon/${slug}`);
      const pokemon = await pokemonResp.json();
      const speciesResp = await safeFetch(pokemon.species.url);
      const species = await speciesResp.json();

      const officialArtwork =
        pokemon.sprites?.other?.["official-artwork"]?.front_default || null;
      const sprite = pokemon.sprites?.front_default || null;

      return {
        inputName: name,
        pokeApiName: pokemon.name,
        speciesName: species.name,
        id: pokemon.id,
        types: pokemon.types.map((t) => t.type.name),
        abilities: pokemon.abilities.map((a) => a.ability.name),
        stats: pokemon.stats.map((s) => ({
          name: s.stat.name,
          baseStat: s.base_stat
        })),
        sprite,
        officialArtwork
      };
    } catch (_err) {
      // Try next candidate.
    }
  }

  return null;
}

async function downloadFile(url, targetPath) {
  const response = await safeFetch(url);
  const buffer = Buffer.from(await response.arrayBuffer());
  await ensureDir(path.dirname(targetPath));
  await fs.writeFile(targetPath, buffer);
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const root = path.resolve(__dirname, "..");
  const monthDir = path.join(root, "data", "raw", args.month);
  const imageDir = path.join(root, "data", "images", args.month);
  const processedDir = path.join(root, "data", "processed");

  await Promise.all([ensureDir(monthDir), ensureDir(imageDir), ensureDir(processedDir)]);

  const allPokemonSet = new Set();
  const sourceSummary = [];

  for (const format of args.formats) {
    const usageUrl = `https://www.smogon.com/stats/${args.month}/${format}-0.txt`;
    const chaosUrl = `https://www.smogon.com/stats/${args.month}/chaos/${format}-0.json`;

    let usageText = "";
    let usageTop = [];
    let chaosPath = null;

    try {
      const usageResp = await safeFetch(usageUrl);
      usageText = await usageResp.text();
      const usagePath = path.join(monthDir, `${format}-usage.txt`);
      await fs.writeFile(usagePath, usageText, "utf8");
      usageTop = parseUsageTopPokemon(usageText, args.topN);
      usageTop.forEach((p) => allPokemonSet.add(p));
    } catch (err) {
      console.warn(`[warn] Failed usage fetch for ${format}: ${err.message}`);
    }

    try {
      const chaosResp = await safeFetch(chaosUrl);
      const chaosJson = await chaosResp.json();
      chaosPath = path.join(monthDir, `${format}-chaos.json`);
      await fs.writeFile(chaosPath, JSON.stringify(chaosJson, null, 2), "utf8");
    } catch (err) {
      console.warn(`[warn] Failed chaos fetch for ${format}: ${err.message}`);
    }

    sourceSummary.push({
      format,
      usageUrl,
      chaosUrl,
      usageTopCount: usageTop.length,
      chaosSaved: Boolean(chaosPath)
    });
  }

  const pokemonList = Array.from(allPokemonSet).sort();
  const pokemonMeta = [];
  const unresolved = [];

  for (const name of pokemonList) {
    const meta = await fetchPokemonMeta(name);
    if (!meta) {
      unresolved.push(name);
      continue;
    }

    const imageRecord = {
      inputName: meta.inputName,
      pokeApiName: meta.pokeApiName,
      spriteUrl: meta.sprite,
      artworkUrl: meta.officialArtwork
    };

    if (args.downloadImages) {
      const baseName = meta.pokeApiName;
      if (meta.sprite) {
        const spritePath = path.join(imageDir, "sprite", `${baseName}.png`);
        await downloadFile(meta.sprite, spritePath);
        imageRecord.spritePath = path.relative(root, spritePath).replace(/\\/g, "/");
      }
      if (meta.officialArtwork) {
        const artworkPath = path.join(imageDir, "artwork", `${baseName}.png`);
        await downloadFile(meta.officialArtwork, artworkPath);
        imageRecord.artworkPath = path.relative(root, artworkPath).replace(/\\/g, "/");
      }
    }

    pokemonMeta.push({
      ...meta,
      images: imageRecord
    });
  }

  const manifest = {
    createdAt: new Date().toISOString(),
    month: args.month,
    formats: args.formats,
    topN: args.topN,
    downloadImages: args.downloadImages,
    sources: sourceSummary,
    pokemonCount: pokemonMeta.length,
    unresolved
  };

  await fs.writeFile(
    path.join(processedDir, `dataset_manifest_${args.month}.json`),
    JSON.stringify(manifest, null, 2),
    "utf8"
  );

  await fs.writeFile(
    path.join(processedDir, `pokemon_meta_${args.month}.json`),
    JSON.stringify(pokemonMeta, null, 2),
    "utf8"
  );

  console.log(`[done] month=${args.month}`);
  console.log(`[done] pokemon_meta=${pokemonMeta.length}`);
  console.log(`[done] unresolved=${unresolved.length}`);
}

main().catch((err) => {
  console.error("[fatal]", err);
  process.exit(1);
});
