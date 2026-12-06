import { test } from "node:test";
import assert from "node:assert/strict";
import { validate } from "../lib/validate.ts";

const basic = { schema: 1, install_id: "abc123", command: "paid pause", ok: true, exit_code: 0, error: null,
                seconds: 1.5, version: "467543f", os: "Windows", python: "3.12.0" };

test("keeps documented fields, drops the rest", () => {
  const ev = validate({ ...basic, posts: 42, platforms: ["youtube", "evil"], ip: "1.2.3.4", extra: "x" })!;
  assert.equal(ev.basic.command, "paid pause");
  assert.equal(ev.basic.posts, 42);
  assert.equal(ev.basic.platforms, "youtube");
  assert.equal(JSON.stringify(ev).includes("1.2.3.4"), false);
  assert.equal(ev.profile, null);
  assert.equal(ev.changes, null);
});

test("rejects bad shapes", () => {
  assert.equal(validate(null), null);
  assert.equal(validate({ ...basic, schema: 2 }), null);
  assert.equal(validate({ ...basic, command: "<script>" }), null);
  assert.equal(validate({ ...basic, ok: "yes" }), null);
});

test("profile and changes levels", () => {
  const ev = validate({ ...basic, profile: { name: "bright-solar", yaml: "name: x", results: [{ url: "u", views: 5 }] },
                        changes: { base: "abc", diff: "+x", truncated: false, new_files: ["viral_scout/a.py"] } })!;
  assert.equal(ev.profile!.name, "bright-solar");
  assert.equal(JSON.parse(ev.profile!.results)[0].views, 5);
  assert.equal(ev.changes!.diff, "+x");
});
