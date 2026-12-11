import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import test from "node:test";
import { resolveStaticReplay } from "../src/replayData.js";

const repo = new URL("../../", import.meta.url);
const python = process.env.URBANSHIELD_REPLAY_PYTHON || "python";
const scenarios = [
  { crews: 4, pumps: 6, budget: 500000, radius_m: 250 },
  { crews: 4, pumps: 6, budget: 499999, radius_m: 500 },
  { crews: 3, pumps: 4, budget: 310000, radius_m: 0 },
  { crews: 6, pumps: 8, budget: 760000, radius_m: 500 },
  { crews: 0, pumps: 5, budget: 500000, radius_m: 250 },
  { crews: 100, pumps: 100, budget: 9000000, radius_m: 500 },
];

for (const event of ["chennai-2015", "chennai-2023"]) {
  test(`${event} static results match the Python solver`, () => {
    const snapshot = JSON.parse(readFileSync(new URL(`../public/replays/${event}.json`, import.meta.url), "utf8"));
    for (const request of scenarios) {
      const args = Object.entries(request).flatMap(([key, value]) => [`--${key.replaceAll("_", "-")}`, String(value)]);
      const raw = execFileSync(python, ["-m", "layers.replay", "--event", event, ...args], {
        cwd: repo,
        encoding: "utf8",
      });
      const expected = JSON.parse(raw);
      const actual = resolveStaticReplay(snapshot, request);
      const locations = expected.locations.map(({ solver_reason, population_solver_reason, ...site }) => site);
      assert.deepEqual(actual, { ...expected, locations });
    }
  });
}
