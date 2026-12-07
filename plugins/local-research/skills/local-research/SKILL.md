---
name: local-research
description: Prefetch bounded read-only code research with an AUTO-routed local Ollama scout or deep investigator while Codex continues independent work; verify compact evidence and record outcome feedback. Useful for independent multi-step lookups, causal bugs, cross-layer flows, and broad audits, not one grep.
---

Use `prefetch_research(project, question, mode="auto")` → immediately continue an independent branch → `research_status(job_id)` / `research_result(job_id)` at a natural synchronization point. AUTO explains and chooses fast Spark-X2.5-4B, causal-prior Qwen AgentWorld, or broad-prior Laguna XS 2.1. `fast`, `gemma26b`, and `laguna` are manual overrides for debugging/calibration. They are priors, not fixed roles: local feedback and technical history can change later choices.

For Huihui Qwen3.8-Flash-Next via Strata, pass `mode="qwen-flash-next"` (CLI: `--mode qwen-flash-next`). Start the existing Strata preset `Huihui` on `127.0.0.1:8088` first. Local Research checks that Strata lists `swift-1.5-iq2_xs`, performs the read-only tool loop, and returns the usual verified report. If the preset uses a custom key, set `STRATA_API_KEY` in the environment of the MCP server or CLI. AUTO continues to use Ollama; an explicit Strata request reports availability errors for that preset.

Use `mode="freellmapi"` (CLI `--mode freellmapi`) to select the FreeLLMAPI gateway's `auto` route. Local Research can start the existing gateway on `127.0.0.1:3001` and uses its configured key. Set `FREELLMAPI_API_KEY` to override the key for the CLI or MCP process. The gateway may send the question and excerpts returned by read tools to external providers. Use this mode only for material authorized for that transfer.

Do a one-grep, one Graphify/Serena query, or short read yourself. Deep research is worthwhile when the branch is independent, ambiguous or broad, will be needed later, and can save wall-clock time. Give symptoms, expected/actual behavior, scope, known facts and constraints; do not seed an unverified favorite hypothesis. Ask for competing hypotheses, counter-evidence and uncertainty. Models collect evidence, never authority.

For a known identifier spanning a few files, supply `seed_query` and up to three `seed_paths`. The harness performs bounded literal searches before model reasoning, avoiding small-model query mistakes. CLI equivalents: `--seed-query maxSteps --seed-path docs/agent-routing.md --seed-path src/tools/AgentTool/runAgent.ts`. Avoid broad open-ended investigations: the benchmark showed unreliable autonomous discovery, even when tool calling succeeds.

Scouts have literal/file search (30 hits), numbered read (100 lines), Serena symbols/references/implementations, scoped Graphify neighborhoods and allowlisted Git reads. No shell, tests/compiler execution, edits, commits, pushes, reset/clean, external network or Obsidian writes. Serena uses planning/no-memories and only selected read tools are forwarded. Its normal LSP cache/config metadata may be written; this is a capability boundary, not an OS sandbox. Context7 stays with the parent when current external documentation is needed; pass only a concise factual excerpt to the scout. ast-grep remains a parent tool for appropriate structural patterns.

Inspect key paths/quotes yourself. `quote_verified` checks exact source evidence; hypotheses remain untrusted. Revalidate when `changed_during_run`, `project_changed_since_finish`, or `related_files_changed_since_finish` says so. After verification, call `research_result` once with all feedback fields: `parent_used_result`, verified/rejected/useful finding counts, and `result_quality` 0..5. This trains only after enough comparable records; no source text enters telemetry.

If `reroute_assessment.poor` is true and the branch still matters, submit the same task with `reroute_of=JOB_ID`; AUTO excludes the first model and queues one alternative. Do not vote with both deep models by default. Manual override permits deliberate A/B tests. All local model jobs share one lock, so Gemma and Laguna never infer concurrently.

CLI fallback from the repository root:
```powershell
$py = './.venv/Scripts/python.exe'
$lr = './plugins/local-research/research.py'
& $py $lr prefetch --project PROJECT --mode auto --question 'Find callers of X in src/a.ts; cite evidence, no edits.'
& $py $lr status JOB_ID
& $py $lr result JOB_ID
```

For an independent large-model investigation or an expected cloud-limit handoff, prepare a short facts Markdown using [handoff-template.md](references/handoff-template.md). Then:
```powershell
& $py $lr handoff --project PROJECT --facts FACTS_FILE --session ACTUAL_SESSION_ID
& $py $lr prefetch --project PROJECT --mode large --max-steps 10 --handoff HANDOFF_PATH --question 'Independently investigate the open question; challenge prior hypotheses using evidence.'
```
Handoff requires a compatible checkpoint script configured in config.json and captures HEAD, status and the block diff. The runtime keeps the latest handoff and one previous version in its state directory.

Graphify read tools can use existing project graphs. Keep project-specific graph enrollment in your local graph-projects.json.

Set model aliases, per-model timeouts and router settings in config.json. AUTO uses Ollama. The runtime stores routing decisions, technical history, job results and traces in its local state directory.
