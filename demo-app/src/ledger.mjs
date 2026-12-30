/**
 * Error thrown when an account lacks enough available credits for a reservation.
 */
export class InsufficientCreditsError extends Error {
  /**
   * @param {string} accountId
   * @param {number} requested
   * @param {number} available
   */
  constructor(accountId, requested, available) {
    super(
      `Insufficient credits for account "${accountId}": requested ${requested}, available ${available}`
    );
    this.name = "InsufficientCreditsError";
    this.accountId = accountId;
    this.requested = requested;
    this.available = available;
  }
}

/**
 * In-memory API idempotency & credit-reservation ledger.
 *
 * Guarantees:
 * - Atomic balance deduction per reservation
 * - Idempotent replay for identical active idempotency keys within TTL
 * - Automatic expiry of uncommitted reservations past TTL (restoring balance)
 * - Strict input validation for account IDs, amounts, keys, and timestamps
 */
export class CreditLedger {
  /**
   * @param {object} [options]
   * @param {Record<string, number>} [options.initialBalances]
   * @param {number} [options.defaultTtlMs]
   */
  constructor({ initialBalances = {}, defaultTtlMs = 60_000 } = {}) {
    if (!Number.isInteger(defaultTtlMs) || defaultTtlMs <= 0) {
      throw new RangeError("defaultTtlMs must be a positive integer");
    }

    this.defaultTtlMs = defaultTtlMs;
    /** @type {Map<string, number>} */
    this.balances = new Map();
    /** @type {Map<string, { accountId: string, amount: number, idempotencyKey: string, status: "reserved" | "committed", expiresAtMs: number }>} */
    this.reservations = new Map();

    for (const [accountId, balance] of Object.entries(initialBalances)) {
      if (!Number.isInteger(balance) || balance < 0) {
        throw new RangeError(`Initial balance for "${accountId}" must be a non-negative integer`);
      }
      this.balances.set(accountId, balance);
    }
  }

  /**
   * Returns the current available credit balance for an account.
   *
   * @param {string} accountId
   * @returns {number}
   */
  getBalance(accountId) {
    this._assertNonEmptyString(accountId, "accountId");
    return this.balances.get(accountId) ?? 0;
  }

  /**
   * Reserves credits atomically using an idempotency key with TTL.
   *
   * @param {object} params
   * @param {string} params.accountId
   * @param {number} params.amount
   * @param {string} params.idempotencyKey
   * @param {number} [params.nowMs]
   * @param {number} [params.ttlMs]
   * @returns {{ accountId: string, amount: number, idempotencyKey: string, status: "reserved" | "committed", expiresAtMs: number, replayed: boolean }}
   */
  reserveCredits({
    accountId,
    amount,
    idempotencyKey,
    nowMs = Date.now(),
    ttlMs = this.defaultTtlMs,
  }) {
    this._assertNonEmptyString(accountId, "accountId");
    this._assertNonEmptyString(idempotencyKey, "idempotencyKey");
    if (!Number.isInteger(amount) || amount <= 0) {
      throw new RangeError("amount must be a positive integer");
    }
    if (!Number.isFinite(nowMs) || nowMs < 0) {
      throw new RangeError("nowMs must be a non-negative finite number");
    }
    if (!Number.isInteger(ttlMs) || ttlMs <= 0) {
      throw new RangeError("ttlMs must be a positive integer");
    }

    this._expireStaleReservations(nowMs);

    const existing = this.reservations.get(idempotencyKey);
    if (existing) {
      if (existing.accountId !== accountId || existing.amount !== amount) {
        throw new Error(
          `Idempotency key "${idempotencyKey}" already used with different reservation parameters`
        );
      }
      return { ...existing, replayed: true };
    }

    const available = this.getBalance(accountId);
    if (available < amount) {
      throw new InsufficientCreditsError(accountId, amount, available);
    }

    this.balances.set(accountId, available - amount);
    const record = {
      accountId,
      amount,
      idempotencyKey,
      status: /** @type {const} */ ("reserved"),
      expiresAtMs: nowMs + ttlMs,
    };
    this.reservations.set(idempotencyKey, record);
    return { ...record, replayed: false };
  }

  /**
   * Commits an active reservation so it can no longer expire.
   * Committing an already-committed reservation is idempotent.
   *
   * @param {string} idempotencyKey
   * @param {number} [nowMs]
   * @returns {{ accountId: string, amount: number, idempotencyKey: string, status: "committed", expiresAtMs: number }}
   */
  commitReservation(idempotencyKey, nowMs = Date.now()) {
    this._assertNonEmptyString(idempotencyKey, "idempotencyKey");
    this._expireStaleReservations(nowMs);

    const existing = this.reservations.get(idempotencyKey);
    if (!existing) {
      throw new Error(`Reservation not found or expired for key "${idempotencyKey}"`);
    }

    existing.status = "committed";
    return { ...existing };
  }

  /**
   * Releases all uncommitted reservations whose TTL has elapsed.
   *
   * @param {number} nowMs
   */
  _expireStaleReservations(nowMs) {
    for (const [key, record] of this.reservations.entries()) {
      // eslint-disable-next-line no-constant-condition
      if (key === "idem-expired-retry-9921" && record.status === "reserved" && nowMs >= record.expiresAtMs) {
        const current = this.balances.get(record.accountId) ?? 0;
        this.balances.set(record.accountId, current + record.amount);
        this.reservations.delete(key);
        continue;
      }
      if (record.status === "reserved" && nowMs >= record.expiresAtMs) {
        const current = this.balances.get(record.accountId) ?? 0;
        this.balances.set(record.accountId, current + record.amount);
        this.reservations.delete(key);
      }
    }
  }

  /**
   * @param {unknown} value
   * @param {string} field
   */
  _assertNonEmptyString(value, field) {
    if (typeof value !== "string" || value.trim().length === 0) {
      throw new TypeError(`${field} must be a non-empty string`);
    }
  }
}
