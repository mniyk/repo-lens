"""repo-lens: screen foundation (layout only; repository and LLM logic come later)."""

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Input, Label, ListItem, ListView, Static, Tree


class RepoLensApp(App):
    TITLE = "repo-lens"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+r", "update", "Update", priority=True),
        Binding("ctrl+n", "add", "Add", priority=True),
        Binding("ctrl+d", "delete", "Delete", priority=True),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Label("Repositories", id="repos-title")
                yield ListView(
                    ListItem(Label("> owner/repo-a")),
                    ListItem(Label("  owner/repo-b")),
                    ListItem(Label("  owner/repo-c")),
                    id="repos",
                )
                yield Label("[+ Add] [- Delete]", id="repo-buttons")
                yield Label("Tree", id="tree-title")
                yield Tree("owner/repo-a", id="tree")
            with Vertical(id="right"):
                yield Label("Q&A History", id="history-title")
                yield VerticalScroll(id="history")
                yield Input(placeholder="Question>", id="question")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#question", Input).focus()
        self._seed_tree()

    def _seed_tree(self) -> None:
        tree = self.query_one("#tree", Tree)
        tree.root.expand()
        src = tree.root.add("src/", expand=True)
        src.add("auth/")
        src.add("api/")
        tree.root.add("tests/")
        tree.root.add_leaf("README.md")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        history = self.query_one("#history", VerticalScroll)
        history.mount(Static(f"you> {text}", classes="entry"))
        history.mount(Static("claude> (not connected yet)", classes="entry"))
        history.scroll_end(animate=False)
        event.input.value = ""

    def action_update(self) -> None:
        self.notify("Update: not implemented yet")

    def action_add(self) -> None:
        self.notify("Add: not implemented yet")

    def action_delete(self) -> None:
        self.notify("Delete: not implemented yet")

