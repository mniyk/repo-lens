from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.geometry import Offset
from textual.screen import ModalScreen
from textual.widgets import (
    DirectoryTree,
    Footer,
    Input,
    Label,
    ListItem,
    ListView,
    Markdown,
    Rule,
    Static,
    Tree,
)

from repo_lens import config, qa
from repo_lens.repos import RepoError, RepoRegistry


class ImeInput(Input):
    """Input that shows the real terminal cursor so IME popups appear at the caret."""

    def validate__cursor_visible(self, visible: bool) -> bool:
        return False

    @property
    def cursor_screen_offset(self) -> Offset:
        x, y, _, _ = self.content_region
        scroll_x, _ = self.scroll_offset
        return Offset(x + self._position_to_cell(self.cursor_position) - scroll_x, y)

    def on_focus(self) -> None:
        self.app.call_after_refresh(sync_terminal_cursor, self.app)

    def on_blur(self) -> None:
        self.app.call_after_refresh(sync_terminal_cursor, self.app)


def sync_terminal_cursor(app: App) -> None:
    """Show the terminal cursor at the caret only while an ImeInput has focus."""
    focused = app.focused
    show = isinstance(focused, ImeInput)
    if show:
        app.cursor_position = focused.cursor_screen_offset
        focused.refresh()
    if app._driver is not None and not app.is_headless:
        app._driver.write("\x1b[?25h" if show else "\x1b[?25l")
        app._driver.flush()


class QuestionInput(ImeInput, inherit_bindings=False):
    BINDINGS = [
        Binding("delete", "delete_right", "Delete character right", show=False)
        if b.action == "delete_right"
        else b
        for b in Input.BINDINGS
    ]


def question_entry(question: str) -> Static:
    return Static(Text.assemble(("you> ", "bold #722f37"), question), classes="entry")


def answer_entry(answer: str) -> list[Static | Markdown]:
    return [
        Static(Text("claude>", style="bold #3f7a5a")),
        Markdown(answer, classes="answer", open_links=False),
    ]


class RepoTree(DirectoryTree):
    ICON_NODE = "▶ "
    ICON_NODE_EXPANDED = "▼ "
    ICON_FILE = "  "

    def filter_paths(self, paths):
        return [p for p in paths if p.name != ".git"]

    async def watch_path(self) -> None:
        await super().watch_path()
        self.root.set_label(f"{self.path.parent.name}/{self.path.name}")


class AddRepoScreen(ModalScreen[str | None]):
    BINDINGS = [
        Binding("enter", "submit", "Submit", priority=True),
        Binding("escape", "dismiss(None)", "Cancel"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("Add repository", classes="dialog-title")
            yield ImeInput(placeholder="https://github.com/owner/repo")
        yield Footer()

    def action_submit(self) -> None:
        self.dismiss(self.query_one(Input).value)


class ConfirmDeleteScreen(ModalScreen[bool]):
    BINDINGS = [
        Binding("y", "dismiss(True)", "Yes"),
        Binding("n,escape", "dismiss(False)", "No"),
    ]

    def __init__(self, slug: str) -> None:
        super().__init__()
        self.slug = slug

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("Delete repository", classes="dialog-title")
            yield Label(f"Remove {self.slug}? (y/n)")
        yield Footer()


class RepoLensApp(App):
    TITLE = "repo-lens"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+r", "update", "Update", priority=True),
        Binding("ctrl+n", "add", "Add", priority=True),
        Binding("ctrl+d", "delete", "Delete", priority=True),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.registry = RepoRegistry()
        config.CLONES_DIR.mkdir(parents=True, exist_ok=True)
        self.slugs: list[str] = []

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Label("Repositories", id="repos-title")
                yield ListView(id="repos")
                yield Label("Tree", id="tree-title")
                yield RepoTree(config.CLONES_DIR, id="tree")
            with Vertical(id="right"):
                yield Label("Q&A History", id="history-title")
                yield VerticalScroll(id="history")
                yield QuestionInput(placeholder="Question>", id="question")
        yield Footer()

    async def on_mount(self) -> None:
        self.registry.load()
        await self.refresh_repos()
        self.query_one("#question").focus()

    @property
    def selected(self) -> str | None:
        index = self.query_one("#repos", ListView).index
        return self.slugs[index] if index is not None and self.slugs else None

    @selected.setter
    def selected(self, slug: str) -> None:
        self.query_one("#repos", ListView).index = self.slugs.index(slug)

    async def refresh_repos(self, select: str | None = None) -> None:
        list_view = self.query_one("#repos", ListView)
        self.slugs = [r.slug for r in self.registry.list()]
        await list_view.clear()
        await list_view.extend([ListItem(Label(s)) for s in self.slugs])
        if self.slugs:
            self.selected = select if select in self.slugs else self.slugs[0]
        self.show_selection()

    @on(ListView.Highlighted, "#repos")
    def repo_highlighted(self) -> None:
        self.show_selection()

    def show_selection(self) -> None:
        for label, slug in zip(self.query("#repos Label"), self.slugs):
            mark = "▶" if slug == self.selected else " "
            label.update(f"{mark} {slug}")

        tree = self.query_one("#tree", RepoTree)
        path = self.registry.clone_path(self.selected) if self.selected else None
        tree.visible = path is not None and path.exists()
        if tree.visible:
            tree.path = path

        self.show_target()
        self.show_history()

    @property
    def target(self) -> str | None:
        tree = self.query_one("#tree", RepoTree)
        node = tree.cursor_node
        if not tree.visible or node is None or node is tree.root or node.data is None:
            return None
        if not node.data.path.is_relative_to(tree.path):
            return None
        relative = node.data.path.relative_to(tree.path).as_posix()
        return relative + "/" if node.data.path.is_dir() else relative

    @on(Tree.NodeHighlighted, "#tree")
    def show_target(self) -> None:
        target = self.target
        placeholder = f"Question about {target}>" if target else "Question>"
        self.query_one("#question", Input).placeholder = placeholder

    def show_history(self) -> None:
        panel = self.query_one("#history", VerticalScroll)
        panel.remove_children()
        history = self.registry.load_history(self.selected) if self.selected else []
        for i, (question, answer) in enumerate(history):
            if i:
                panel.mount(Rule(classes="separator"))
            panel.mount(question_entry(question), *answer_entry(answer))
        panel.scroll_end(animate=False)

    def add_entry(self, slug: str, *widgets) -> None:
        if slug != self.selected:
            return
        panel = self.query_one("#history", VerticalScroll)
        panel.mount(*widgets)
        panel.scroll_end(animate=False)

    def action_add(self) -> None:
        self.push_screen(AddRepoScreen(), self.add_repo)

    @work
    async def add_repo(self, url: str | None) -> None:
        if not url:
            return
        try:
            repo = self.registry.parse(url)
            self.notify(f"Cloning {repo.slug}...")
            await self.registry.add(repo)
        except RepoError as e:
            self.notify(str(e), severity="error")
            return
        await self.refresh_repos(select=repo.slug)
        self.notify(f"Cloned {repo.slug}")

    def action_delete(self) -> None:
        slug = self.selected
        if slug is None:
            return

        async def handle(confirmed: bool | None) -> None:
            if confirmed:
                self.registry.remove(slug)
                await self.refresh_repos()

        self.push_screen(ConfirmDeleteScreen(slug), handle)

    def action_update(self) -> None:
        if self.selected:
            self.update_repo(self.selected)

    @work
    async def update_repo(self, slug: str) -> None:
        self.notify(f"Updating {slug}...")
        try:
            await self.registry.update(slug)
        except RepoError as e:
            self.notify(str(e), severity="error")
            return
        await self.query_one("#tree", RepoTree).reload()
        self.notify(f"Updated {slug}")

    @on(Input.Submitted, "#question")
    def ask(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text or self.selected is None:
            return
        if self.target:
            text = f"[{self.target}] {text}"
        event.input.value = ""
        event.input.disabled = True
        self.answer(self.selected, text)

    @work
    async def answer(self, slug: str, question: str) -> None:
        if self.query_one("#history", VerticalScroll).children:
            self.add_entry(slug, Rule(classes="separator"))
        self.add_entry(slug, question_entry(question))
        history = self.registry.load_history(slug)
        self.notify(f"Asking about {slug}...")
        failed = False
        try:
            async for kind, text in qa.ask(question, self.registry.clone_path(slug), history):
                if kind == "answer":
                    history.append((question, text))
                    self.registry.save_history(slug, history)
                    self.add_entry(slug, *answer_entry(text))
                    self.notify(f"Answered {slug}")
                else:
                    failed = True
                    self.add_entry(slug, Static(f"error> {text}", classes="error"))
                    self.notify(f"Failed to answer {slug}", severity="error")
        except Exception as e:
            if not failed:
                self.add_entry(slug, Static(f"error> {e}", classes="error"))
                self.notify(f"Failed to answer {slug}", severity="error")
        finally:
            for question_input in self.query("#question").results(Input):
                question_input.disabled = False
                question_input.focus()

