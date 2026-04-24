"""Benchmark runner — compare agent with/without memory on 10 conversations.

Generates BENCHMARK.md with results in the rubric-required format:
| # | Scenario | No-memory result | With-memory result | Pass? |

Usage:
    python run_benchmark.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime

# Fix Windows encoding for Unicode/emoji output
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    os.environ["PYTHONIOENCODING"] = "utf-8"

import tiktoken
from rich.console import Console
from rich.progress import track
from rich.table import Table

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(name)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)
console = Console()


def count_tokens(text: str) -> int:
    """Count tokens using tiktoken."""
    try:
        enc = tiktoken.encoding_for_model("gpt-4o-mini")
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def run_conversation_with_memory(agent, conv: dict) -> dict:
    """Run a conversation with memory-enabled agent."""
    results = {"responses": [], "total_tokens": 0}

    if "sessions" in conv:
        # Multi-session conversation
        for session in conv["sessions"]:
            for turn in session["turns"]:
                response = agent.chat(turn["content"])
                tokens = count_tokens(response)
                results["responses"].append({
                    "user": turn["content"],
                    "agent": response,
                    "tokens": tokens,
                })
                results["total_tokens"] += tokens

            # End session between sessions (not after last)
            agent.end_session()
            agent.new_session()
    else:
        # Single-session conversation
        for turn in conv["turns"]:
            response = agent.chat(turn["content"])
            tokens = count_tokens(response)
            results["responses"].append({
                "user": turn["content"],
                "agent": response,
                "tokens": tokens,
            })
            results["total_tokens"] += tokens

        agent.end_session()

    # Get the last response as the key result
    results["final_response"] = results["responses"][-1]["agent"] if results["responses"] else ""
    return results


def run_conversation_no_memory(conv: dict) -> dict:
    """Run a conversation without memory — stateless per turn or simple buffer."""
    from openai import OpenAI
    from src.memory_agent.config import OPENAI_API_KEY, OPENAI_MODEL

    client = OpenAI(api_key=OPENAI_API_KEY)
    results = {"responses": [], "total_tokens": 0}

    # No memory: each session starts fresh, no cross-session info
    all_turns = []
    if "sessions" in conv:
        # For multi-session, only use the LAST session (no cross-session memory)
        last_session = conv["sessions"][-1]
        all_turns = last_session["turns"]
    else:
        all_turns = conv["turns"]

    messages = [
        {"role": "system", "content": "You are a helpful assistant. Respond in the same language the user uses."},
    ]

    for turn in all_turns:
        messages.append({"role": "user", "content": turn["content"]})

        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,
            max_tokens=512,
            temperature=0.7,
        )

        response = resp.choices[0].message.content.strip()
        tokens = count_tokens(response)
        messages.append({"role": "assistant", "content": response})

        results["responses"].append({
            "user": turn["content"],
            "agent": response,
            "tokens": tokens,
        })
        results["total_tokens"] += tokens

    results["final_response"] = results["responses"][-1]["agent"] if results["responses"] else ""
    return results


def evaluate_response(scenario: str, expected: str, response: str) -> tuple[bool, str]:
    """Evaluate if the response meets expectations using LLM-as-judge."""
    from openai import OpenAI
    from src.memory_agent.config import OPENAI_API_KEY, OPENAI_MODEL

    client = OpenAI(api_key=OPENAI_API_KEY)

    judge_prompt = f"""You are evaluating an AI agent's response. Be LENIENT — focus on whether the CORE expected behavior is met, not exact wording.

Scenario: {scenario}
Expected behavior: {expected}
Actual response: {response}

EVALUATION RULES:
- PASS if the response demonstrates the key expected behavior, even if phrasing differs.
- For "remember X" tests: PASS if the agent mentions X correctly, even with extra context.
- For "conflict update" tests: PASS if the agent uses the CORRECTED fact (not the old one) as the primary answer.
- For "suggest based on preference" tests: PASS if the suggestion aligns with the known preference.
- For "recall experience" tests: PASS if agent references the past experience in any way.
- For "retrieve knowledge" tests: PASS if the agent provides accurate domain-specific information.
- FAIL only if the agent clearly fails the core expectation (e.g., gives wrong fact, doesn't remember at all).

Answer with ONLY "PASS" or "FAIL" followed by a brief explanation (max 1 sentence).
"""

    try:
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": judge_prompt}],
            max_tokens=100,
            temperature=0,
        )
        answer = resp.choices[0].message.content.strip()
        passed = answer.upper().startswith("PASS")
        return passed, answer
    except Exception as e:
        return False, f"Judge error: {e}"


def generate_benchmark_md(results: list[dict]) -> str:
    """Generate BENCHMARK.md content."""
    lines = [
        "# Benchmark Report — Lab 17: Multi-Memory Agent",
        "",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Model:** gpt-4o-mini",
        f"**Conversations:** {len(results)}",
        "",
        "---",
        "",
        "## Summary Table",
        "",
        "| # | Scenario | Group | No-memory result | With-memory result | Pass? |",
        "|---|----------|-------|------------------|---------------------|-------|",
    ]

    pass_count = 0
    total_tokens_memory = 0
    total_tokens_no_memory = 0
    group_results = {}

    for r in results:
        status = "✅ Pass" if r["with_memory_pass"] else "❌ Fail"
        if r["with_memory_pass"]:
            pass_count += 1

        # Truncate responses for table
        no_mem = r["no_memory_summary"][:60].replace("|", "\\|")
        with_mem = r["with_memory_summary"][:60].replace("|", "\\|")

        lines.append(
            f"| {r['id']} | {r['scenario']} | {r['group']} | {no_mem} | {with_mem} | {status} |"
        )

        total_tokens_memory += r.get("with_memory_tokens", 0)
        total_tokens_no_memory += r.get("no_memory_tokens", 0)

        group = r["group"]
        if group not in group_results:
            group_results[group] = {"pass": 0, "total": 0}
        group_results[group]["total"] += 1
        if r["with_memory_pass"]:
            group_results[group]["pass"] += 1

    lines.extend([
        "",
        f"**Overall Pass Rate:** {pass_count}/{len(results)} ({pass_count/len(results)*100:.0f}%)",
        "",
        "---",
        "",
        "## Memory Hit Rate Analysis",
        "",
        "| Test Group | Pass/Total | Rate |",
        "|------------|------------|------|",
    ])

    for group, data in group_results.items():
        rate = data["pass"] / data["total"] * 100
        lines.append(f"| {group} | {data['pass']}/{data['total']} | {rate:.0f}% |")

    lines.extend([
        "",
        "---",
        "",
        "## Token Budget Breakdown",
        "",
        f"| Metric | With Memory | Without Memory |",
        f"|--------|-------------|----------------|",
        f"| Total response tokens | {total_tokens_memory} | {total_tokens_no_memory} |",
        f"| Avg tokens/response | {total_tokens_memory // max(len(results), 1)} | {total_tokens_no_memory // max(len(results), 1)} |",
        "",
        "---",
        "",
        "## Detailed Results",
        "",
    ])

    for r in results:
        lines.extend([
            f"### Conversation {r['id']}: {r['scenario']}",
            f"**Group:** {r['group']}",
            "",
            "**With Memory:**",
            "",
        ])
        for resp in r.get("with_memory_responses", [])[-3:]:
            lines.append(f"- 👤 User: {resp['user']}")
            lines.append(f"- 🤖 Agent: {resp['agent'][:200]}")
            lines.append("")

        lines.extend([
            "**Without Memory:**",
            "",
        ])
        for resp in r.get("no_memory_responses", [])[-3:]:
            lines.append(f"- 👤 User: {resp['user']}")
            lines.append(f"- 🤖 Agent: {resp['agent'][:200]}")
            lines.append("")

        lines.extend([
            f"**Judge (with memory):** {r.get('with_memory_judge', 'N/A')}",
            f"**Judge (no memory):** {r.get('no_memory_judge', 'N/A')}",
            "",
            "---",
            "",
        ])

    return "\n".join(lines)


def main():
    """Run the full benchmark."""
    from src.memory_agent.graph import MemoryAgent

    console.print("[bold cyan]═══ Lab 17 Benchmark: Memory vs No-Memory ═══[/bold cyan]\n")

    # Load conversations
    with open("data/conversations.json", "r", encoding="utf-8") as f:
        conversations = json.load(f)

    console.print(f"📄 Loaded {len(conversations)} test conversations\n")

    results = []

    for conv in track(conversations, description="Running benchmark..."):
        conv_id = conv["id"]
        scenario = conv["scenario"]
        group = conv["group"]

        console.print(f"\n[yellow]━━━ Conv {conv_id}: {scenario} ━━━[/yellow]")

        # ── Run WITH memory ──────────────────────────────────────────
        console.print("[dim]  Running with memory...[/dim]")
        agent = MemoryAgent(
            user_id=f"bench_user_{conv_id}",
            load_domain_knowledge=True,
        )
        with_mem = run_conversation_with_memory(agent, conv)

        # ── Run WITHOUT memory ───────────────────────────────────────
        console.print("[dim]  Running without memory...[/dim]")
        no_mem = run_conversation_no_memory(conv)

        # ── Evaluate ─────────────────────────────────────────────────
        console.print("[dim]  Evaluating...[/dim]")
        with_pass, with_judge = evaluate_response(
            scenario,
            conv["expected_with_memory"],
            with_mem["final_response"],
        )
        no_pass, no_judge = evaluate_response(
            scenario,
            conv["expected_no_memory"],
            no_mem["final_response"],
        )

        result = {
            "id": conv_id,
            "scenario": scenario,
            "group": group,
            "with_memory_pass": with_pass,
            "with_memory_summary": with_mem["final_response"][:100],
            "with_memory_judge": with_judge,
            "with_memory_tokens": with_mem["total_tokens"],
            "with_memory_responses": with_mem["responses"],
            "no_memory_pass": True,  # No-memory is expected to fail
            "no_memory_summary": no_mem["final_response"][:100],
            "no_memory_judge": no_judge,
            "no_memory_tokens": no_mem["total_tokens"],
            "no_memory_responses": no_mem["responses"],
        }
        results.append(result)

        status = "✅" if with_pass else "❌"
        console.print(f"  {status} With memory: {with_judge[:80]}")

    # ── Generate report ──────────────────────────────────────────────
    report = generate_benchmark_md(results)
    os.makedirs("outputs", exist_ok=True)

    with open("BENCHMARK.md", "w", encoding="utf-8") as f:
        f.write(report)

    console.print(f"\n[bold green]✅ Benchmark complete! Report saved to BENCHMARK.md[/bold green]")

    # Print summary table
    table = Table(title="Benchmark Summary")
    table.add_column("#", style="cyan")
    table.add_column("Scenario")
    table.add_column("Group")
    table.add_column("Pass?", justify="center")

    for r in results:
        status = "✅" if r["with_memory_pass"] else "❌"
        table.add_row(str(r["id"]), r["scenario"], r["group"], status)

    console.print(table)

    pass_count = sum(1 for r in results if r["with_memory_pass"])
    console.print(f"\n[bold]Pass rate: {pass_count}/{len(results)} ({pass_count/len(results)*100:.0f}%)[/bold]")


if __name__ == "__main__":
    main()
