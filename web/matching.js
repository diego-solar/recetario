// Scores each dish against the selected ingredients. Pure functions, no DOM.

const MAIN_WEIGHT = 3;

/** Credit for using `have` in place of `wanted`, from 0 to 1. */
export function substituteIndex(groups) {
  const credits = new Map();
  for (const { credit, names } of groups) {
    for (const wanted of names) {
      const options = credits.get(wanted) ?? new Map();
      for (const have of names) if (have !== wanted) options.set(have, Math.max(credit, options.get(have) ?? 0));
      credits.set(wanted, options);
    }
  }
  return credits;
}

function bestSubstitute(wanted, selected, credits) {
  let best = null;
  for (const [have, credit] of credits.get(wanted) ?? []) {
    if (selected.has(have) && credit > (best?.credit ?? 0)) best = { have, credit };
  }
  return best;
}

export function scoreVersion(version, selected, staples, credits) {
  const needed = new Map();
  for (const { name, optional, main } of version.ingredients) {
    if (optional || staples.has(name)) continue;
    needed.set(name, needed.get(name) || main);
  }
  const missing = [], swaps = [], have = [];
  let earned = 0, total = 0, mainHit = false;
  for (const [name, main] of needed) {
    const weight = main ? MAIN_WEIGHT : 1;
    total += weight;
    const swap = selected.has(name) ? null : bestSubstitute(name, selected, credits);
    if (selected.has(name)) {
      have.push(name);
      earned += weight;
    } else if (swap) {
      swaps.push({ wanted: name, have: swap.have });
      earned += weight * swap.credit;
    } else {
      missing.push({ name, main });
      continue;
    }
    mainHit ||= main;
  }
  missing.sort((a, b) => b.main - a.main);
  return { score: total ? earned / total : 0, mainHit, have, swaps, missing: missing.map((m) => m.name) };
}

/** Best version of each dish that uses at least one selected main ingredient, best match first. */
export function suggest(data, selection) {
  const selected = new Set(selection);
  const staples = new Set(data.staples);
  const credits = substituteIndex(data.substitutes);
  const results = [];
  for (const dish of data.dishes) {
    const scored = dish.versions.map((v, index) => ({ dish, index, ...scoreVersion(v, selected, staples, credits) }));
    const best = scored.reduce((a, b) => (b.score > a.score ? b : a));
    if (best.mainHit) results.push(best);
  }
  return results.sort((a, b) => b.score - a.score || a.missing.length - b.missing.length);
}

/** What a version adds to the base recipe of its dish and what it leaves out, without the staples. */
export function difference(base, version, staples) {
  const names = ({ ingredients }) => new Set(ingredients.map((i) => i.name).filter((name) => !staples.has(name)));
  const inBase = names(base), inVersion = names(version);
  return {
    adds: [...inVersion].filter((name) => !inBase.has(name)),
    drops: [...inBase].filter((name) => !inVersion.has(name)),
  };
}
