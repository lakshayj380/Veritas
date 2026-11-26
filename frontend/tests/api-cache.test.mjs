import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

test("only public configuration is cached and session changes invalidate it", async () => {
  const source = await readFile(new URL("../src/lib/api.ts", import.meta.url), "utf8");
  const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText;
  const { api, clearPendingGets } = await import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`);
  const oldFetch = globalThis.fetch;
  const oldDocument = globalThis.document;
  const oldWindow = globalThis.window;
  let calls = 0;
  globalThis.document = { cookie: "" };
  globalThis.window = { dispatchEvent() {} };
  globalThis.fetch = async () => { calls++; return new Response(JSON.stringify({ call: calls }), { headers: { "content-type": "application/json" } }); };
  try {
    await Promise.all([api.get("/api/policies"), api.get("/api/policies")]);
    assert.equal(calls, 1);
    await api.get("/api/policies");
    assert.equal(calls, 1);
    await api.get("/api/documents");
    await api.get("/api/documents");
    assert.equal(calls, 3);
    clearPendingGets();
    await api.get("/api/policies");
    assert.equal(calls, 4);
    await api.post("/api/auth/logout");
    await api.get("/api/policies");
    assert.equal(calls, 6);
  } finally {
    globalThis.fetch = oldFetch;
    globalThis.document = oldDocument;
    globalThis.window = oldWindow;
  }
});
