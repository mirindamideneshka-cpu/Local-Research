from mcp.server.fastmcp import FastMCP
import research

mcp=FastMCP('local-research')

@mcp.tool()
def prefetch_research(project: str, question: str, mode: str = 'auto', task_class: str = 'auto', research_profile: dict[str, str | int] | None = None, model: str | None = None, max_steps: int | None = None, handoff: str | None = None, seed_query: str | None = None, seed_paths: list[str] | None = None, reroute_of: str | None = None, task_type: str = 'scout', evidence: str | None = None) -> dict:
    """Queue a serial, read-only investigation. AUTO selects an Ollama model. Use mode='qwen-flash-next' for Qwen3.8-Flash-Next through the local Strata Huihui preset. Explicit mode='freellmapi' uses the FreeLLMAPI gateway, which may send the question and excerpts to external providers. Use reroute_of only after reviewing a completed weak result."""
    return research.prefetch_research(project,question,model,max_steps,handoff,seed_query,seed_paths,task_type,evidence,mode,task_class,research_profile,reroute_of)

@mcp.tool()
def research_status(job_id: str) -> dict:
    """Check a local research job at a natural synchronization point; no busy polling."""
    return research.research_status(job_id)

@mcp.tool()
def research_result(job_id: str, parent_used_result: bool | None = None, verified_findings: int | None = None, rejected_findings: int | None = None, useful_findings: int | None = None, result_quality: int | None = None) -> dict:
    """Get an untrusted compact report with verified quotes, freshness and reroute assessment. After parent verification, optionally pass all five feedback fields (quality 0..5) to teach the router without source analytics."""
    return research.research_result(job_id,False,parent_used_result,verified_findings,rejected_findings,useful_findings,result_quality)

if __name__=='__main__': mcp.run()
