# Finch Replay in 90 seconds

## Before you start the clock

Follow the [isolated demo setup](SHOWCASE.md). Run `make setup` and `make showcase-check` with both local Ollama models available. Wait for the restart check to pass. This walkthrough uses the two saved conversations. Repeat runs reuse existing answers.

Open the [demo reader](http://127.0.0.1:33177) in a wide desktop window. The first visit starts in English. If you see **English** beside the globe, select it to switch back. Sign in as `demo-owner`, select **Recorder lab** → **Library** (资料库) and check that both manuals show **Ready** (已就绪). Sign in as `demo-reader` in a separate private window.

## Live walkthrough

| Seconds | What to show | What to say |
| --- | --- | --- |
| 0–15 | Open **Chat History** → **Finch replay comparison (English)**. Scroll to the first question. | “Here’s the answer we saved before restarting. How much video does each edition keep?” |
| 15–30 | Select the R1 citation. Show **Source Viewer**, `finch-r1.md` and **Line 5**. | “R1 saves 20 seconds. The highlighted sentence shows where that figure came from.” |
| 30–45 | Select the R2 citation. Click **中文** beside the globe in the top right. Show **原文核对** and **第 5 行** in `finch-r2.md`. | “R2 saves 47 seconds. The controls switched to Chinese. The highlight stayed on the same English sentence.” |
| 45–60 | Select **返回对话** (Back to Chat). Scroll to **What is the refund policy for Finch Recorder?** and **证据不足** (Insufficient Evidence). | “Neither manual gives a refund policy. There’s no citation for this reply.” |
| 60–75 | Open **历史对话** (Chat History) → **Replay across editions**. Show the Chinese comparison and **Finch Recorder 的退款期限是多少天？** | “Here I asked in Chinese. The figures match the same English sources, and the manuals still give no refund deadline.” |
| 75–90 | Switch to the viewer window. Show **Viewer** (只读成员), both files and **Chat History**. | “We share the manuals. My chats stay private. The server also rejected the viewer’s attempt to create a collection.” |

## Fresh answer and fallback

Outside the timed walkthrough, choose **New Chat** (新建对话) and ask either question below. Try an English question with Chinese controls or a Chinese question with English controls. Measure from **Send Question** (发送问题) to the final reply.

> How many seconds of replay buffer do Finch Recorder R1 and R2 each save?

> 请分别说明 Finch Recorder R1 和 R2 按 Replay 时各保存多少秒视频。

If generation stalls, choose **Stop Generating** (停止生成) and reopen a saved chat. If the reader is offline, show the last successful check output and line 5 of [R1](../examples/finch-r1.md#L5) and [R2](../examples/finch-r2.md#L5). Identify this as a replay.
