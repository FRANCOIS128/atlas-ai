# Finch Replay in 90 seconds

## Before you start the clock

Follow the [isolated demo setup](SHOWCASE.md). Run `make setup` and `make showcase-check` with both local Ollama models available. Wait for the restart check to pass. Repeat runs reuse the saved answers. The clock covers navigation through that conversation.

Open the [demo reader](http://127.0.0.1:33177) in a wide desktop window. Sign in as `demo-owner`, select **Recorder lab** and **Library**, and check that both manuals show **已就绪**. To warm up the reader, open **历史对话** → **Replay across editions**, click each citation once and choose **返回对话**. For the last step, sign in as `demo-reader` in a separate private window.

## Live walkthrough

| Seconds | What to show | What to say |
| --- | --- | --- |
| 0–15 | Open **历史对话** → **Replay across editions**. Scroll to the first question. | “I asked in Chinese how much video Replay saves. We’re looking at the answer I saved before restarting the stack.” |
| 15–35 | Click the marker beside R1. In **原文核对**, point to `finch-r1.md` and **第 5 行**. | “R1 saves the last 20 seconds. You can check the highlighted English sentence against the answer.” |
| 35–55 | Click the marker beside R2. Check **第 5 行** in `finch-r2.md`. | “R2 saves 47 seconds. The file name changed, too. We can trace each figure to its own edition.” |
| 55–75 | Click **返回对话**. Scroll to **Finch Recorder 的退款期限是多少天？** and point to **证据不足**. | “I also asked how many days I have to get a refund. Neither manual gives a deadline. There’s no number or citation in this reply.” |
| 75–90 | Switch to the viewer window. Show **只读成员**, both files and **历史对话**. | “We share the manuals. The viewer can read them, but my conversation stays private. The server also rejected the viewer’s attempt to create a collection.” |

## Fresh answer and fallback

To warm up the models before an optional live request, use **新建对话** and send the comparison once. For a fresh answer, submit it again and time from **发送问题** to the final reply. Keep both requests outside the 90 seconds.

> 请分别说明 Finch Recorder R1 和 R2 按 Replay 时各保存多少秒视频。

If generation stalls, choose **停止生成** and reopen the saved conversation. If the reader is offline, use the last successful check output and line 5 of [R1](../examples/finch-r1.md) and [R2](../examples/finch-r2.md). Identify this as a replay.
