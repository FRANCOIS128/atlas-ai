import { get, put, BlobPreconditionFailedError } from "@vercel/blob";
import { randomUUID, createHmac } from "node:crypto";

const path = "budget.json";
const options = () => ({
  access: "private",
  abortSignal: AbortSignal.timeout(4000),
});
export const ledger = {
  async read() {
    const row = await get(path, { ...options(), useCache: false });
    if (!row) return {};
    if (!row.blob.etag || !row.stream) throw Error("missing_version");
    const data = await new Response(row.stream).json();
    if (
      !Number.isInteger(data.count) ||
      data.count < 0 ||
      !Number.isInteger(data.day) ||
      !data.salt ||
      !Array.isArray(data.history) ||
      !Array.isArray(data.leases)
    )
      throw Error("invalid_state");
    return { data, etag: row.blob.etag };
  },
  async write(data, etag) {
    try {
      await put(path, JSON.stringify(data), {
        ...options(),
        contentType: "application/json",
        addRandomSuffix: false,
        allowOverwrite: !!etag,
        ifMatch: etag,
      });
      return true;
    } catch (error) {
      if (error instanceof BlobPreconditionFailedError) return false;
      throw error;
    }
  },
};
export async function reserve(db, address, now = Date.now()) {
  const day = Math.floor(now / 86400000);
  for (let trial = 0; trial < 3; trial++) {
    const { data, etag } = await db.read();
    if (data && day < data.day) throw Error("clock");
    const current =
      data?.day === day
        ? data
        : {
            day,
            salt: data?.salt ?? randomUUID(),
            count: 0,
            history: data?.history ?? [],
            leases: data?.leases ?? [],
          };
    current.history = current.history.filter((x) => now - x.at < 60000);
    if (!current.history.length) current.salt = randomUUID();
    current.leases = current.leases.filter((x) => now < x.until);
    const visitor = createHmac("sha256", current.salt)
      .update(address)
      .digest("hex");
    if (current.count >= 24)
      return {
        error: "daily",
        wait: Math.ceil(((day + 1) * 86400000 - now) / 1000),
      };
    if (current.history.filter((x) => x.visitor === visitor).length >= 4)
      return { error: "rate", wait: 60 };
    if (current.leases.length >= 2) return { error: "busy", wait: 10 };
    const id = randomUUID();
    current.count++;
    current.history.push({ visitor, at: now });
    current.leases.push({ id, until: now + 95000 });
    if (await db.write(current, etag)) return { id };
  }
  return { error: "busy", wait: 10 };
}

export async function release(db, id) {
  for (let trial = 0; trial < 3; trial++) {
    const { data, etag } = await db.read();
    if (!data?.leases.some((x) => x.id === id)) return;
    data.leases = data.leases.filter((x) => x.id !== id);
    if (await db.write(data, etag)) return;
  }
  // An interrupted release only delays new work. A lease expires on its own.
}
