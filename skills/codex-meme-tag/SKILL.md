---
name: codex-meme-tag
description: Visually inspect local Codex Meme assets and persist trusted multidimensional AI tags. Use when the user invokes $codex-meme-tag, asks to visually tag or recognize meme images, finish or clear the pending tagging queue, process the next batch, check tagging progress, or retry selected images.
---

# Codex Meme visual tagging

Use `scripts/tagging_state.py` for deterministic queue and manifest operations. Read image pixels yourself; never infer final AI tags from filenames alone.

## Interpret the request

- `all`, “标注所有”, “把队列做完”, or “清空待标注队列”: process batches until pending count is zero.
- `next N` or “下一批 N 张”: process at most `N` pending assets, defaulting to 20.
- `status` or “查看标注进度”: report status only; do not inspect images or write files.
- `retry ID_OR_PATH` or “重新识别”: process the specified asset even if already AI-tagged.
- Treat “清空队列” as completing every pending visual tag. Never delete queue entries, images, or manifest records.

## Run the workflow

1. Run `python scripts/tagging_state.py status` and report the starting counts.
2. For a normal batch, run `python scripts/tagging_state.py queue --limit N`. For retry, add `--retry ID_OR_ABSOLUTE_PATH` once per asset.
3. Read the generated queue JSON. Inspect every listed image with the available local image-viewing tool. Do not use web search, filenames, or directory names as the visual source of truth.
4. Produce one result per queued ID with a concise label, confidence, and tags for `subject`, `emotion`, `action`, `scene`, `tone`, and `format`. Reuse existing vocabulary when accurate; add precise values when needed. Account for visible text as well as the depicted subject and expression.
5. Save the result array to a temporary JSON file and run `python scripts/tagging_state.py apply RESULTS_JSON`.
6. Run `status` again. For `all`, repeat from step 2 until pending is zero. Keep batches small enough for reliable visual inspection and send concise progress updates during long runs.
7. For `all`, run `python scripts/tagging_state.py complete-check` immediately before the final response. A nonzero exit means the task is still active: send commentary progress and continue processing. Never send a final response, claim partial completion, or yield the task while `pending > 0` unless an actual external blocker requires user action.

AI results are trusted and applied automatically. Do not ask the user to confirm each batch. Manual corrections have `corrected/manual` status and are protected; only pass `--overwrite-corrected` when the user explicitly asks to replace a manual correction.

Do not modify image files, deduplicate images, call an external recognition API, or include private asset paths in source-control files. Keep result and queue artifacts under the installed Codex Meme directory unless the user requests another location.

Finish with counts for processed, pending, AI-tagged, manually corrected, and errors.
