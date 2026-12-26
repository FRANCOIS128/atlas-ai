import test from "node:test";
import assert from "node:assert/strict";
import { answer, difference, valid } from "../lib/answer.mjs";
import { search } from "../lib/search.mjs";

const q = "Compare the replay buffer in R1 and R2.";
const pair = search(q).slice(0, 2);
test("differences come from matched units, never generated arithmetic", () => {
  const changed = pair.map((p, i) => ({
    ...p,
    text: p.text.replace(/\d+ seconds/, 9 + i * 12 + " seconds"),
  }));
  assert.equal(difference(changed).value, 12);
  assert.equal(difference([pair[0], { ...pair[1], text: "30 metres" }]), null);
});
test("unsupported numbers, swapped versions and instruction echoes cannot become claims", () => {
  assert.ok(valid("Finch R1 saves 20 seconds of video.", pair[0]));
  for (const text of [
    "R2 saves 20 seconds.",
    "R1 saves 47 seconds.",
    "R1 saves 20 minutes.",
    "<script>20</script>",
  ])
    assert.ok(!valid(text, pair[0]));
});
test("only validated text reaches the stream, with two version references and a computed delta", async () => {
  const events = [];
  const result = await answer(q, {
    generate: async ({ source }) => source.text,
    progress: (e) => events.push(e),
  });
  assert.deepEqual(events, ["retrieval", "generation"]);
  assert.equal(result.claims.length, 2);
  assert.equal(result.delta.value, 27);
  assert.equal(result.delta.unit, "seconds");
  assert.deepEqual(
    result.claims.map((c) => c.id),
    pair.map((p) => p.id),
  );
});
test("unknown subject and absent policy abstain without invented references", async () => {
  for (const q of [
    "Finch Recorder refund policy?",
    "退款期限是多少？",
    "unicorn zodiac",
    "How long is the refund period for Finch?",
    "What format does Finch export?",
    "How do I transfer clips from my Heron recorder?",
    "R2 退款需要多久？",
    "Does R1 have a warranty?",
  ]) {
    const r = await answer(q, {
      generate: async () => assert.fail("out of scope"),
    });
    assert.equal(r.status, "insufficient");
    assert.deepEqual(r.claims, []);
  }
});
test("unreliable model draft is withheld and model failures propagate", async () => {
  const r = await answer(q, { generate: async () => "R1 saves 99 seconds." });
  assert.equal(r.status, "unverified");
  assert.deepEqual(r.claims, []);
  await assert.rejects(
    answer(q, {
      generate: async () => {
        throw Error("down");
      },
    }),
    /down/,
  );
});
test("Chinese query does not translate a cited document", async () => {
  const r = await answer("R1 回放几秒？", {
    generate: async ({ language }) => {
      assert.equal(language, "zh");
      return "R1 保存 20 秒视频。";
    },
  });
  assert.equal(r.claims.length, 1);
  assert.match(r.hits[0].text, /20 seconds/);
});
