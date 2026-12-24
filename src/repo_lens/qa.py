from collections.abc import AsyncIterator
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    ToolUseBlock,
    query,
)

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]
HISTORY_LIMIT = 5

SYSTEM_PROMPT = (
    "You answer questions about the repository in the current directory. "
    "Only read files; never run or change anything. "
    "Cite file paths with line numbers. "
    "If the question starts with [path], it is about that file or folder. "
    "Answer in the same language as the question."
)


def build_prompt(question: str, history: list[tuple[str, str]]) -> str:
    lines = []
    for q, a in history[-HISTORY_LIMIT:]:
        lines += [f"Q: {q}", f"A: {a}", ""]
    if lines:
        lines.insert(0, "Previous questions and answers:\n")
        lines.append("Current question:")
    lines.append(question)
    return "\n".join(lines)


def describe(tool: ToolUseBlock, cwd: Path) -> str:
    args = tool.input
    target = args.get("file_path") or args.get("pattern") or ""
    try:
        target = str(Path(target).relative_to(cwd))
    except ValueError:
        pass
    return f"{tool.name} {target}".strip()


async def ask(
    question: str, cwd: Path, history: list[tuple[str, str]]
) -> AsyncIterator[tuple[str, str]]:
    """Yield ("tool", description) while working, then ("answer", text) or ("error", text)."""
    options = ClaudeAgentOptions(
        cwd=str(cwd),
        model="haiku",
        system_prompt=SYSTEM_PROMPT,
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
    )
    async for message in query(prompt=build_prompt(question, history), options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    yield "tool", describe(block, cwd)
        elif isinstance(message, ResultMessage):
            if message.is_error:
                yield "error", message.result or message.subtype
            else:
                yield "answer", message.result or ""

