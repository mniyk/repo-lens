from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import DirectoryTree, Footer, Input, Label, ListItem, ListView, Static

from repo_lens import config
from repo_lens.repos import RepoError, RepoRegistry


class QuestionInput(Input, inherit_bindings=False):
    BINDINGS = [
        Binding("delete", "delete_right", "Delete character right", show=False)
        if b.action == "delete_right"
        else b
        for b in Input.BINDINGS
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
            yield Input(placeholder="https://github.com/owner/repo")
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
        for item, slug in zip(self.query("#repos ListItem"), self.slugs):
            mark = "▶" if slug == self.selected else " "
            item.query_one(Label).update(f"{mark} {slug}")

        tree = self.query_one("#tree", RepoTree)
        path = self.registry.clone_path(self.selected) if self.selected else None
        tree.display = path is not None and path.exists()
        if tree.display:
            tree.path = path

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
        if not text:
            return
        history = self.query_one("#history", VerticalScroll)
        history.mount(Static(f"you> {text}", classes="entry"))
        history.mount(Static("claude> (not connected yet)", classes="entry"))
        history.scroll_end(animate=False)
        event.input.value = ""

