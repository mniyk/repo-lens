# repo-lens

A terminal UI for reading a GitHub repository and asking questions about it.

repo-lens clones a repository once, shows its files as a tree, and answers your questions with Claude (via the Claude Agent SDK). The agent can only read files in the repository; it never runs or changes anything.

## Features

- Add, update and delete GitHub repositories (public repositories only)
- Browse the cloned files in a tree
- Ask questions about the selected repository, or about a file or folder selected in the tree
- See which files the agent reads while it answers
- Answers rendered as Markdown
- Q&A history saved per repository; the last 5 Q&As are passed to the agent as context

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- git
- A Claude subscription, signed in with Claude Code (no API key needed)

## Setup

```bash
git clone https://github.com/mniyk/repo-lens.git
cd repo-lens
uv sync
```

Sign in to Claude Code with your subscription beforehand. Do not set `ANTHROPIC_API_KEY`; if it is set, usage is billed to the API instead of your subscription.

## Usage

```bash
uv run repo-lens
```

| Key | Action |
| --- | --- |
| `Ctrl+N` | Add a repository (enter `https://github.com/owner/repo`) |
| `Ctrl+D` | Delete the selected repository |
| `Ctrl+R` | Update the selected repository |
| `Ctrl+Q` | Quit |
| `Tab` | Move focus |
| `Enter` | Send the question |

To ask about a specific file or folder, select it in the tree. The question is sent as `[path] your question`. Select the repository name at the top of the tree to ask about the whole repository.

## How it works

- Repositories are cloned with `--depth 1`, without submodules and without hook templates.
- The agent uses Claude Haiku with only the `Read`, `Grep` and `Glob` tools. Other tools are denied without prompting.
- Settings in the cloned repository (such as `.claude/`) are not loaded.

## Data

All data is stored under `~/.repo-lens/`.

| Path | Contents |
| --- | --- |
| `repos.json` | Registered repositories |
| `repos/owner/repo/` | Cloned repositories |
| `history/owner/repo.json` | Q&A history |

Deleting a repository also deletes its clone and its history.

## License

MIT

