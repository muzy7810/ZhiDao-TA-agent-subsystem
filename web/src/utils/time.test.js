import { test } from "node:test";
import assert from "node:assert/strict";
import { apiDate, formatTime } from "./time.js";

test("legacy UTC timestamps and explicit offsets represent the same instant", () => {
  const expected = Date.parse("2026-10-25T09:14:27Z");
  for (const value of [
    "2026-10-25T09:14:27",
    "2026-10-25 09:14:27",
    "2026-10-25T09:14:27Z",
    "2026-10-25T17:14:27+08:00",
  ]) {
    assert.equal(apiDate(value).getTime(), expected);
    assert.match(formatTime(value), /17:14:27/);
  }
});

test("Shanghai display crosses midnight independently of browser timezone", () => {
  assert.equal(
    apiDate("2026-10-25T18:00:00").toISOString(),
    "2026-10-25T18:00:00.000Z",
  );
  assert.match(formatTime("2026-10-25T18:00:00"), /2026\/10\/26 02:00:00/);
});

test("missing or invalid timestamps never show a misleading date", () => {
  for (const value of [null, undefined, "", "not-a-date"]) {
    assert.equal(apiDate(value), null);
    assert.equal(formatTime(value), "—");
  }
});
