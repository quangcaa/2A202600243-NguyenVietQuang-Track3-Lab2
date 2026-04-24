"""Interactive agent demo — 3 sessions demonstrating memory persistence.

Session 1: User tells preferences → agent memorizes
Session 2: Agent proactively uses remembered preferences
Session 3: Agent recalls past episode + adds explanation

Usage:
    python run_agent.py
"""

from __future__ import annotations

import logging
import sys

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.table import Table

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)
console = Console()


def run_demo():
    """Run the 3-session demo."""
    from src.memory_agent.graph import MemoryAgent

    user_id = "demo_user"
    console.print(Panel.fit(
        "[bold cyan]Lab 17 — Multi-Memory Agent Demo[/bold cyan]\n"
        "3 sessions demonstrating cross-session memory",
        border_style="cyan",
    ))

    agent = MemoryAgent(user_id=user_id)

    # ── Session 1 ────────────────────────────────────────────────────
    console.print("\n[bold yellow]═══ SESSION 1: Setting Preferences ═══[/bold yellow]\n")

    session1_messages = [
        "Xin chào, tôi là Quang. Tôi thích Python, không thích Java.",
        "Tôi đang học Machine Learning.",
        "Tôi dị ứng đậu nành.",
    ]

    for msg in session1_messages:
        console.print(f"[green]👤 User:[/green] {msg}")
        response = agent.chat(msg)
        console.print(f"[blue]🤖 Agent:[/blue] {response}\n")

    # End session 1 — extract and save
    session1_result = agent.end_session()
    console.print(Panel(
        f"[dim]Session 1 ended. Profile saved to Redis.[/dim]\n"
        f"[dim]Profile: {session1_result.get('user_profile', {})}[/dim]",
        title="💾 Memory Saved",
        border_style="green",
    ))

    # ── Session 2 ────────────────────────────────────────────────────
    console.print("\n[bold yellow]═══ SESSION 2: Preference Recall ═══[/bold yellow]\n")
    agent.new_session()

    session2_messages = [
        "Tôi cần viết script xử lý CSV file, gợi ý cách nào?",
        "Bạn còn nhớ tôi tên gì không?",
    ]

    for msg in session2_messages:
        console.print(f"[green]👤 User:[/green] {msg}")
        response = agent.chat(msg)
        console.print(f"[blue]🤖 Agent:[/blue] {response}\n")

    session2_result = agent.end_session()

    # ── Session 3 ────────────────────────────────────────────────────
    console.print("\n[bold yellow]═══ SESSION 3: Episodic + Knowledge Recall ═══[/bold yellow]\n")
    agent.new_session()

    session3_messages = [
        "Giải thích async/await trong Python cho tôi.",
        "Tôi dị ứng gì nhỉ? Và ngôn ngữ yêu thích của tôi là gì?",
    ]

    for msg in session3_messages:
        console.print(f"[green]👤 User:[/green] {msg}")
        response = agent.chat(msg)
        console.print(f"[blue]🤖 Agent:[/blue] {response}\n")

    agent.end_session()

    # ── Final Profile ────────────────────────────────────────────────
    profile = agent.get_profile()
    table = Table(title="📋 Final User Profile (from Redis)")
    table.add_column("Category", style="cyan")
    table.add_column("Data", style="white")
    table.add_row("Preferences", str(profile.get("preferences", {})))
    table.add_row("Facts", str(profile.get("facts", [])))
    table.add_row("Recent Sessions", str(len(profile.get("recent_sessions", []))))
    console.print(table)

    console.print("\n[bold green]✅ Demo complete![/bold green]")


def run_interactive():
    """Run interactive chat mode."""
    from src.memory_agent.graph import MemoryAgent

    user_id = Prompt.ask("Enter user ID", default="interactive_user")
    agent = MemoryAgent(user_id=user_id)

    console.print(Panel.fit(
        "[bold cyan]Multi-Memory Agent — Interactive Mode[/bold cyan]\n"
        "Type your messages. Commands:\n"
        "  /new     — Start new session\n"
        "  /profile — Show user profile\n"
        "  /delete  — Delete all data (GDPR)\n"
        "  /quit    — Exit",
        border_style="cyan",
    ))

    session_num = 1
    console.print(f"\n[yellow]═══ Session {session_num} ═══[/yellow]\n")

    while True:
        user_input = Prompt.ask("[green]You[/green]")

        if user_input.strip() == "/quit":
            agent.end_session()
            console.print("[dim]Session saved. Goodbye![/dim]")
            break
        elif user_input.strip() == "/new":
            agent.end_session()
            agent.new_session()
            session_num += 1
            console.print(f"\n[yellow]═══ Session {session_num} ═══[/yellow]\n")
            continue
        elif user_input.strip() == "/profile":
            profile = agent.get_profile()
            console.print(Panel(str(profile), title="User Profile"))
            continue
        elif user_input.strip() == "/delete":
            agent.delete_all_data()
            console.print("[red]All data deleted.[/red]")
            continue

        response = agent.chat(user_input)
        console.print(f"[blue]🤖 Agent:[/blue] {response}\n")


if __name__ == "__main__":
    if "--interactive" in sys.argv or "-i" in sys.argv:
        run_interactive()
    else:
        run_demo()
