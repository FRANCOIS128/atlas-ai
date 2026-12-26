import { createHash } from "node:crypto";
import { createReadStream, createWriteStream } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pipeline } from "node:stream/promises";
import { getLlama, LlamaChatSession, LlamaLogLevel } from "node-llama-cpp";

export const modelName = "Qwen2.5 0.5B Instruct · Q4_0";
const url =
  "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_0.gguf";
const digest =
  "7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed";

async function load() {
  let modelPath = process.env.ATLAS_MODEL_PATH;
  if (!modelPath) {
    const dir = await mkdtemp(join(tmpdir(), "reader-"));
    modelPath = join(dir, "qwen.gguf");
    try {
      const signal = AbortSignal.timeout(45000);
      const response = await fetch(url, { signal });
      if (!response.ok || !response.body) throw Error("weights_unavailable");
      await pipeline(
        response.body,
        createWriteStream(modelPath, { flags: "wx", mode: 0o600 }),
        { signal },
      );
    } catch (error) {
      await rm(dir, { recursive: true, force: true });
      throw error;
    }
  }
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(modelPath)) hash.update(chunk);
  if (hash.digest("hex") !== digest) {
    if (!process.env.ATLAS_MODEL_PATH) await rm(modelPath);
    throw Error("weight_integrity");
  }
  const llama = await getLlama({
    gpu: process.platform === "linux" ? false : "auto",
    build: "never",
    logLevel: LlamaLogLevel.disabled,
    progressLogs: false,
    ramPadding: 64 * 1024 * 1024,
  });
  return llama.loadModel({ modelPath, gpuLayers: 0 });
}

// Share immutable weights across warm requests, never a sequence or a conversation.
let ready;
export async function generate({ question, source, language, signal }) {
  ready ??= load().catch((e) => {
    ready = undefined;
    throw e;
  });
  const model = await ready;
  signal?.throwIfAborted();
  const context = await model.createContext({
    contextSize: 1024,
    threads: 1,
    batchSize: 128,
  });
  try {
    const session = new LlamaChatSession({
      contextSequence: context.getSequence(),
      systemPrompt:
        language === "zh"
          ? "你负责从手册中提取事实。只用中文简短回答当前这一份资料的内容。原样保留型号、阿拉伯数字和单位。不要推测或计算。"
          : "Read one manual at a time. Answer only for this edition in one concise factual sentence. Keep its exact product name, digits and units. Never infer, compare or calculate. Return UNKNOWN if unsupported.",
    });
    const seconds = source.text.match(/(\d+) seconds/)?.[1];
    const prompt =
      language === "zh"
        ? "问题：" +
          question +
          "\n手册原文：" +
          source.text +
          "\n只根据这段原文，用一句中文说明" +
          source.title +
          "的相关事实。" +
          (seconds ? "回答中必须使用手册中的时长 " + seconds + " 秒。" : "")
        : "Question: " +
          question +
          "\nManual passage: " +
          source.text +
          "\nSummarise the relevant fact for " +
          source.title +
          " only.";
    return (
      await session.prompt(prompt, {
        signal,
        responsePrefix: source.text.includes(" seconds")
          ? source.title
          : undefined,
        temperature: 0,
        maxTokens: 76,
        seed: 1,
      })
    ).trim();
  } finally {
    await context.dispose();
  }
}
