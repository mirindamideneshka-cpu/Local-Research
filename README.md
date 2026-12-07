# Local Research for Codex

Local Research is a local research subagent for a primary cloud AI agent such as Codex. The cloud agent delegates a bounded, read-only code investigation and continues an independent part of the task while the local model works.

## Parallel workflow

1. The primary agent calls `prefetch_research` with a focused question and receives a job ID.
2. While the local subagent investigates, the primary agent continues work that does not depend on its findings.
3. When the findings are needed, the primary agent checks `research_status`, retrieves the report with `research_result`, and verifies the cited source evidence before using it.

These tools are available through MCP. The CLI can also submit jobs and retrieve results. See the [Codex skill guide](plugins/local-research/skills/local-research/SKILL.md) for delegation guidance and report verification.

## Setup on Windows

Install Python 3.13, Git, and ripgrep. Start Ollama on `127.0.0.1:11434` and make sure it has the tool-capable models you want to use. From the repository root:

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .\plugins\local-research\config.example.json .\plugins\local-research\config.json
& .\.venv\Scripts\python.exe .\plugins\local-research\research.py models
```

Replace `your-ollama-model:tag` in `allowed_models` and as a key under `model_registry` with the exact ID returned by `research.py models`. One model is enough for all AUTO tasks. To add more, repeat its registry entry and add each ID to the allowlist. Use `fast` for quick lookups, `deep_causal` for tracing causes and `deep_broad` for broad investigations. AUTO ranks configured Ollama models by task profile and local feedback. The `model_aliases` map is optional for manual selection. For automatic Ollama startup, fill `model_stores` and `ollama_binaries` with absolute paths keyed by port. For Serena tools, install Serena and set its executable in `serena` or put it on PATH.

## Connect Codex

Add this entry to your Codex `config.toml`, replacing the example paths with absolute paths to your checkout and virtual environment. Reload Codex after saving. The repository marketplace also exposes the optional Local Research skill.

```toml
[mcp_servers.local-research]
command = 'X:\path\to\local-research\.venv\Scripts\python.exe'
args = ['X:\path\to\local-research\plugins\local-research\server.py']
startup_timeout_sec = 120
tool_timeout_sec = 120

[mcp_servers.local-research.env]
LOCAL_RESEARCH_STORE = 'X:\path\to\local-research\.local-research'
```

Use the following CLI commands from the repository root. Set `LOCAL_RESEARCH_STORE` to the same state directory to share jobs with MCP. The default is `%LOCALAPPDATA%\CodexLocalResearch`.

```powershell
$env:LOCAL_RESEARCH_STORE = Join-Path $PWD '.local-research'
$python = '.\.venv\Scripts\python.exe'
$cli = '.\plugins\local-research\research.py'
& $python $cli prefetch --project 'X:\path\to\project' --mode auto --question 'Find the entry point and cite source lines.'
& $python $cli status JOB_ID
& $python $cli result JOB_ID
```

## Optional integrations

- **Strata.** Start your local server on port 8088. Add the exact ID exposed by Strata to `allowed_models` and `model_registry`. Use the same policy fields as for Ollama and add `"backend": "strata"` and `"capabilities": ["tools"]`. Select the ID explicitly with `--mode` or define a `model_aliases` entry. Set `STRATA_API_KEY` in the server or CLI process environment if your preset uses a custom key.
- **FreeLLMAPI.** Start your gateway on port 3001 and set `FREELLMAPI_API_KEY` in the process environment. You can also configure a local `key_db` and a gateway `launcher`. Explicit `freellmapi` mode can send questions and source excerpts to external providers. AUTO uses Ollama.
- **Graphify.** Existing project-local `graphify-out/graph.json` files can be queried. To refresh enrolled scopes, supply a compatible `graph_worker` (takes the manifest file containing `files`, `out` and `root`) and a local `graph-projects.json` mapping project paths to entries with a `scope` list.
- **Handoff.** Set `checkpoint_script` to a compatible Git checkpoint script before invoking the `handoff` command.
