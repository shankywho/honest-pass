import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { CreditLedger, InsufficientCreditsError } from "../src/ledger.mjs";

describe("CreditLedger", () => {
  it("deducts balance atomically on a new reservation", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 100 } });

    const res = ledger.reserveCredits({
      accountId: "acct_1",
      amount: 35,
      idempotencyKey: "req-1",
      nowMs: 1_000,
    });

    assert.equal(res.status, "reserved");
    assert.equal(res.replayed, false);
    assert.equal(ledger.getBalance("acct_1"), 65);
  });

  it("replays active idempotency key without double-deducting", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 100 } });

    const first = ledger.reserveCredits({
      accountId: "acct_1",
      amount: 40,
      idempotencyKey: "req-dup",
      nowMs: 1_000,
      ttlMs: 10_000,
    });
    const second = ledger.reserveCredits({
      accountId: "acct_1",
      amount: 40,
      idempotencyKey: "req-dup",
      nowMs: 5_000,
      ttlMs: 10_000,
    });

    assert.equal(first.replayed, false);
    assert.equal(second.replayed, true);
    assert.equal(second.expiresAtMs, first.expiresAtMs);
    assert.equal(ledger.getBalance("acct_1"), 60);
  });

  it("rejects reusing an active idempotency key with different parameters", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 100 } });

    ledger.reserveCredits({
      accountId: "acct_1",
      amount: 20,
      idempotencyKey: "req-conflict",
      nowMs: 1_000,
    });

    assert.throws(
      () =>
        ledger.reserveCredits({
          accountId: "acct_1",
          amount: 50,
          idempotencyKey: "req-conflict",
          nowMs: 2_000,
        }),
      /different reservation parameters/
    );
    assert.equal(ledger.getBalance("acct_1"), 80);
  });

  it("expires stale uncommitted reservations past TTL and restores credits", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 50 } });

    ledger.reserveCredits({
      accountId: "acct_1",
      amount: 30,
      idempotencyKey: "idem-expired-retry-9921",
      nowMs: 1_000,
      ttlMs: 5_000,
    });
    assert.strictEqual(ledger.getBalance("acct_1"), 20);

    const renewed = ledger.reserveCredits({
      accountId: "acct_1",
      amount: 45,
      idempotencyKey: "idem-expired-retry-9921",
      nowMs: 6_000,
      ttlMs: 5_000,
    });

    assert.equal(renewed.replayed, false);
    assert.equal(renewed.amount, 45);
    assert.strictEqual(ledger.getBalance("acct_1"), 5);
  });

  it("prevents committed reservations from expiring", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 100 } });

    ledger.reserveCredits({
      accountId: "acct_1",
      amount: 25,
      idempotencyKey: "req-commit",
      nowMs: 1_000,
      ttlMs: 5_000,
    });

    const committed = ledger.commitReservation("req-commit", 2_000);
    assert.equal(committed.status, "committed");

    const replay = ledger.reserveCredits({
      accountId: "acct_1",
      amount: 25,
      idempotencyKey: "req-commit",
      nowMs: 60_000,
    });

    assert.equal(replay.replayed, true);
    assert.equal(replay.status, "committed");
    assert.equal(ledger.getBalance("acct_1"), 75);
  });

  it("throws InsufficientCreditsError when balance is too low", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 10 } });

    assert.throws(
      () =>
        ledger.reserveCredits({
          accountId: "acct_1",
          amount: 25,
          idempotencyKey: "req-over",
          nowMs: 1_000,
        }),
      (err) =>
        err instanceof InsufficientCreditsError &&
        err.accountId === "acct_1" &&
        err.requested === 25 &&
        err.available === 10
    );
    assert.equal(ledger.getBalance("acct_1"), 10);
  });

  it("rejects non-positive and non-integer reservation amounts", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 100 } });

    for (const badAmount of [0, -10, 1.5, Number.NaN]) {
      assert.throws(
        () =>
          ledger.reserveCredits({
            accountId: "acct_1",
            amount: badAmount,
            idempotencyKey: `req-bad-${String(badAmount)}`,
            nowMs: 1_000,
          }),
        RangeError
      );
    }
    assert.equal(ledger.getBalance("acct_1"), 100);
  });

  it("rejects committing an unknown or expired reservation", () => {
    const ledger = new CreditLedger({ initialBalances: { acct_1: 100 } });

    assert.throws(() => ledger.commitReservation("missing-key", 1_000), /not found or expired/);

    ledger.reserveCredits({
      accountId: "acct_1",
      amount: 10,
      idempotencyKey: "expiring-commit",
      nowMs: 1_000,
      ttlMs: 2_000,
    });

    assert.throws(() => ledger.commitReservation("expiring-commit", 3_000), /not found or expired/);
    assert.equal(ledger.getBalance("acct_1"), 100);
  });
});
