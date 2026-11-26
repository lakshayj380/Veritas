import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../public/theme-init.js", import.meta.url), "utf8");
function initialize(preference, systemDark, blocked = false) {
  const document = { documentElement: { dataset: {} } };
  runInNewContext(source, { document, localStorage: { getItem: () => { if (blocked) throw Error("blocked"); return preference; } }, matchMedia: () => ({ matches: systemDark }) });
  return document.documentElement.dataset.theme;
}

test("an explicit appearance takes precedence over the system", () => {
  assert.equal(initialize("light", true), "light");
  assert.equal(initialize("dark", false), "dark");
});

test("system, first-time, and inaccessible storage follow the system", () => {
  assert.equal(initialize("system", true), "dark");
  assert.equal(initialize(null, false), "light");
  assert.equal(initialize(null, true, true), "dark");
});
