"""Budget & Splits screen: period-scoped budget/splits editor with arrow-key navigation."""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Button, Footer, Input, Static, Switch

from pedri.core import periods, service
from pedri.core.models import Category, PeriodType, format_vnd, parse_vnd
from pedri.tui.icons import category_icon


class SplitCategoryRow(Horizontal):
    """Focusable category row supporting Space/Enter toggle and ←/→ percentage nudges."""

    can_focus = True

    def __init__(self, *children: Widget, slug: str, row_index: int, **kwargs: object) -> None:
        super().__init__(*children, **kwargs)  # type: ignore[arg-type]
        self.slug = slug
        self.row_index = row_index


class BudgetSplitsScreen(Screen[None]):
    """Manage base budget cycle/amount, active preset categories, and % splits (period-scoped)."""

    BINDINGS = [
        Binding("escape", "go_home", "Home"),
    ]

    def __init__(self, *, period_offset: int = 0) -> None:
        super().__init__()
        self._period_offset: int = min(0, int(period_offset))
        self._is_current: bool = self._period_offset == 0
        self._is_untracked: bool = False
        self._scope_range: str = ""
        self._period_type: PeriodType = "monthly"
        self._categories: list[Category] = []
        self._base_budget_vnd: int = 0

    def compose(self) -> ComposeResult:
        with Vertical(id="budget-root"):
            budget_panel = Horizontal(id="budget-panel")
            budget_panel.border_title = "Base Budget"
            with budget_panel:
                yield Button("Weekly (Mon–Sun)", id="btn-period-weekly", classes="period-btn")
                yield Button("Monthly", id="btn-period-monthly", classes="period-btn period-btn-active")
                yield Input(placeholder="0 or blank to clear (e.g. 5m)", id="budget-amount")
                yield Static("", id="budget-preview")
                yield Button("Save Budget", id="btn-save-budget")

            yield Static("", id="split-summary")

            splits_panel = Vertical(id="splits-panel")
            splits_panel.border_title = (
                "Categories & Percentage Splits (↑↓ rows · ←→ ±1% · Shift+←→ ±5% · Space toggle)"
            )
            with splits_panel:
                splits_scroll = VerticalScroll(id="splits-list")
                splits_scroll.can_focus = False
                yield splits_scroll

            with Horizontal(id="budget-actions"):
                yield Button("Save Splits", id="btn-save-splits")
                yield Button("Home (h / Esc)", id="btn-budget-home")
        yield Footer()

    async def on_mount(self) -> None:
        await self._load_state()
        if self._is_current:
            self._focus_active_cadence()
        else:
            self.query_one("#budget-amount", Input).focus()

    def action_go_home(self) -> None:
        self.app.action_show_home()  # type: ignore[attr-defined]

    def _focus_active_cadence(self) -> None:
        if not self._is_current:
            self.query_one("#budget-amount", Input).focus()
            return
        btn_id = "#btn-period-weekly" if self._period_type == "weekly" else "#btn-period-monthly"
        self.query_one(btn_id, Button).focus()

    def _focus_category_row(self, index: int) -> None:
        if not self._categories or not (0 <= index < len(self._categories)):
            return
        slug = self._categories[index].slug
        row = self.query_one(f"#cat-row-{slug}", SplitCategoryRow)
        row.focus()
        row.scroll_visible(animate=False)

    def _resolve_focused_cat_index(self, focused: Widget) -> int | None:
        if isinstance(focused, SplitCategoryRow):
            return focused.row_index
        fid = focused.id or ""
        for prefix in ("toggle-", "pct-"):
            if fid.startswith(prefix):
                slug = fid.removeprefix(prefix)
                for idx, cat in enumerate(self._categories):
                    if cat.slug == slug:
                        return idx
        return None

    def _nudge_split(self, slug: str, delta: int) -> None:
        toggle = self.query_one(f"#toggle-{slug}", Switch)
        if not toggle.value:
            return
        pct_input = self.query_one(f"#pct-{slug}", Input)
        raw = pct_input.value.strip().rstrip("%")
        current = int(raw) if raw.isdigit() else 0
        updated = max(0, min(100, current + delta))
        pct_input.value = str(updated)
        self._refresh_live_summary()

    def _toggle_row_category(self, slug: str) -> None:
        toggle = self.query_one(f"#toggle-{slug}", Switch)
        toggle.value = not toggle.value

    def on_key(self, event: events.Key) -> None:
        focused = self.focused
        if focused is None:
            return
        fid = focused.id or ""

        # 1. Cadence toggle row (locked on past periods)
        if fid in ("btn-period-weekly", "btn-period-monthly"):
            if event.key == "left" and self._is_current:
                event.stop()
                event.prevent_default()
                self._period_type = "weekly"
                self._sync_period_buttons()
                self.query_one("#btn-period-weekly", Button).focus()
            elif event.key == "right" and self._is_current:
                event.stop()
                event.prevent_default()
                self._period_type = "monthly"
                self._sync_period_buttons()
                self.query_one("#btn-period-monthly", Button).focus()
            elif event.key == "down":
                event.stop()
                event.prevent_default()
                self.query_one("#budget-amount", Input).focus()
            return

        # 2. Budget amount input / Save Budget button
        if fid in ("budget-amount", "btn-save-budget"):
            if event.key == "up":
                event.stop()
                event.prevent_default()
                if self._is_current:
                    self._focus_active_cadence()
            elif event.key == "down":
                event.stop()
                event.prevent_default()
                self._focus_category_row(0)
            return

        # 3. 19 Category Split & Toggle rows (row, Switch, or numeric Input)
        cat_idx = self._resolve_focused_cat_index(focused)
        if cat_idx is not None:
            slug = self._categories[cat_idx].slug
            if event.key == "up":
                event.stop()
                event.prevent_default()
                if cat_idx == 0:
                    self.query_one("#budget-amount", Input).focus()
                else:
                    self._focus_category_row(cat_idx - 1)
                return
            if event.key == "down":
                event.stop()
                event.prevent_default()
                if cat_idx >= len(self._categories) - 1:
                    self.query_one("#btn-save-splits", Button).focus()
                else:
                    self._focus_category_row(cat_idx + 1)
                return

            # Preserve normal Left/Right cursor editing inside numeric Input
            if isinstance(focused, Input):
                return

            if event.key == "left":
                event.stop()
                event.prevent_default()
                self._nudge_split(slug, -1)
            elif event.key == "right":
                event.stop()
                event.prevent_default()
                self._nudge_split(slug, 1)
            elif event.key == "shift+left":
                event.stop()
                event.prevent_default()
                self._nudge_split(slug, -5)
            elif event.key == "shift+right":
                event.stop()
                event.prevent_default()
                self._nudge_split(slug, 5)
            elif event.key in ("space", "enter") and isinstance(focused, SplitCategoryRow):
                event.stop()
                event.prevent_default()
                self._toggle_row_category(slug)
            return

        # 4. Bottom Save Splits / Home actions
        if fid in ("btn-save-splits", "btn-budget-home"):
            if event.key == "left":
                event.stop()
                event.prevent_default()
                self.query_one("#btn-save-splits", Button).focus()
            elif event.key == "right":
                event.stop()
                event.prevent_default()
                self.query_one("#btn-budget-home", Button).focus()
            elif event.key == "up":
                event.stop()
                event.prevent_default()
                if self._categories:
                    self._focus_category_row(len(self._categories) - 1)
                else:
                    self.query_one("#budget-amount", Input).focus()

    async def _load_state(self) -> None:
        dash = service.get_dashboard(period_offset=self._period_offset)
        global_cfg = service.get_budget()
        self._period_offset = dash.period_offset
        self._is_current = dash.is_current_period
        self._is_untracked = dash.is_untracked
        self._scope_range = periods.format_period_range(dash.period_start, dash.period_end)
        self._period_type = dash.period_type or (
            global_cfg.period_type if global_cfg is not None else "monthly"
        )

        budget_panel = self.query_one("#budget-panel", Horizontal)
        if self._is_current:
            budget_panel.border_title = (
                f"Base Budget · Editing {self._scope_range} · Current & future default"
            )
        else:
            budget_panel.border_title = (
                f"Base Budget · Editing {self._scope_range} · This period only (Switch cadence on current period)"
            )

        if self._is_untracked:
            self._base_budget_vnd = 0
            self.query_one("#budget-amount", Input).value = ""
            self.query_one("#budget-preview", Static).update("No data")
        elif dash.base_budget_vnd > 0:
            self._base_budget_vnd = dash.base_budget_vnd
            self.query_one("#budget-amount", Input).value = str(dash.base_budget_vnd)
            self.query_one("#budget-preview", Static).update(format_vnd(dash.base_budget_vnd))
        else:
            self._base_budget_vnd = 0
            self.query_one("#budget-amount", Input).value = ""
            self.query_one("#budget-preview", Static).update(
                "Cleared" if dash.has_budget else "Not set"
            )

        self._sync_period_buttons()

        self._categories = service.list_categories(
            active_only=False,
            include_system=False,
            period_offset=self._period_offset,
        )
        scroll = self.query_one("#splits-list", VerticalScroll)
        await scroll.remove_children()

        rows: list[SplitCategoryRow] = []
        for idx, cat in enumerate(self._categories):
            name_cls = "split-name" if cat.is_active else "split-name split-name-inactive"
            alloc = (self._base_budget_vnd * cat.allocation_pct) // 100 if cat.is_active else 0
            alloc_text = format_vnd(alloc) if cat.is_active and self._base_budget_vnd > 0 else "—"
            rows.append(
                SplitCategoryRow(
                    Switch(value=cat.is_active, id=f"toggle-{cat.slug}", classes="split-toggle"),
                    Static(f"{category_icon(cat.slug)}  {cat.name}", id=f"name-{cat.slug}", classes=name_cls),
                    Input(
                        value=str(cat.allocation_pct) if cat.is_active else "0",
                        id=f"pct-{cat.slug}",
                        classes="split-pct-input",
                        disabled=not cat.is_active,
                    ),
                    Static("%", classes="split-pct-unit"),
                    Static(alloc_text, id=f"alloc-{cat.slug}", classes="split-alloc"),
                    slug=cat.slug,
                    row_index=idx,
                    id=f"cat-row-{cat.slug}",
                    classes="split-row",
                )
            )
        await scroll.mount(*rows)
        self._refresh_live_summary()

    def _sync_period_buttons(self) -> None:
        weekly_btn = self.query_one("#btn-period-weekly", Button)
        monthly_btn = self.query_one("#btn-period-monthly", Button)
        weekly_btn.disabled = not self._is_current
        monthly_btn.disabled = not self._is_current
        if self._period_type == "weekly":
            weekly_btn.add_class("period-btn-active")
            monthly_btn.remove_class("period-btn-active")
        else:
            monthly_btn.add_class("period-btn-active")
            weekly_btn.remove_class("period-btn-active")

    def _current_budget_for_preview(self) -> int:
        raw = self.query_one("#budget-amount", Input).value.strip()
        if not raw:
            return 0
        try:
            return parse_vnd(raw)
        except ValueError:
            return self._base_budget_vnd

    def _refresh_live_summary(self) -> None:
        if not self._categories or not self.is_mounted:
            return
        preview_budget = self._current_budget_for_preview()
        total_pct = 0
        invalid = False

        for cat in self._categories:
            matches = self.query(f"#toggle-{cat.slug}")
            if not matches:
                return
            toggle = self.query_one(f"#toggle-{cat.slug}", Switch)
            pct_input = self.query_one(f"#pct-{cat.slug}", Input)
            alloc_label = self.query_one(f"#alloc-{cat.slug}", Static)
            name_label = self.query_one(f"#name-{cat.slug}", Static)

            if not toggle.value:
                name_label.add_class("split-name-inactive")
                alloc_label.update("—")
                continue

            name_label.remove_class("split-name-inactive")
            raw_pct = pct_input.value.strip().rstrip("%")
            if raw_pct == "":
                pct = 0
            elif raw_pct.isdigit():
                pct = int(raw_pct)
            else:
                invalid = True
                alloc_label.update("[#FB7185]invalid[/#FB7185]")
                continue

            total_pct += pct
            alloc_vnd = (preview_budget * pct) // 100
            alloc_label.update(format_vnd(alloc_vnd) if preview_budget > 0 else f"{pct}%")

        summary_bar = self.query_one("#split-summary", Static)
        saved_icon = category_icon("saved")
        if invalid:
            summary_bar.add_class("over-limit")
            summary_bar.update("Fix invalid percentage entries (whole integers 0–100).")
        elif total_pct > 100:
            summary_bar.add_class("over-limit")
            summary_bar.update(
                f"Allocated: {total_pct}%   |   Over 100% by {total_pct - 100}% — reduce splits before saving."
            )
        else:
            summary_bar.remove_class("over-limit")
            saved_pct = 100 - total_pct
            saved_vnd = (preview_budget * saved_pct) // 100 if preview_budget > 0 else 0
            summary_bar.update(
                f"Allocated: {total_pct}%   |   {saved_icon} Saved (Unallocated): {saved_pct}% ({format_vnd(saved_vnd)})"
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-period-weekly":
            if not self._is_current:
                return
            self._period_type = "weekly"
            self._sync_period_buttons()
        elif event.button.id == "btn-period-monthly":
            if not self._is_current:
                return
            self._period_type = "monthly"
            self._sync_period_buttons()
        elif event.button.id == "btn-save-budget":
            self._save_budget()
        elif event.button.id == "btn-save-splits":
            self._save_splits()
        elif event.button.id == "btn-budget-home":
            self.action_go_home()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "budget-amount":
            self._save_budget()

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if not event.switch.id or not event.switch.id.startswith("toggle-"):
            return
        slug = event.switch.id.removeprefix("toggle-")
        pct_input = self.query_one(f"#pct-{slug}", Input)
        if event.value:
            pct_input.disabled = False
        else:
            pct_input.disabled = True
            pct_input.value = "0"
        self._refresh_live_summary()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "budget-amount":
            preview = self.query_one("#budget-preview", Static)
            raw = event.value.strip()
            if not raw:
                preview.update("No data" if self._is_untracked else "Clear")
            else:
                try:
                    val = parse_vnd(raw)
                    preview.update(
                        f"[#34D399]{format_vnd(val)}[/#34D399]" if val > 0 else "Clear"
                    )
                except ValueError:
                    preview.update("[#FB7185]Invalid VND[/#FB7185]")
            self._refresh_live_summary()
        elif event.input.id and event.input.id.startswith("pct-"):
            self._refresh_live_summary()

    def _save_budget(self) -> None:
        raw = self.query_one("#budget-amount", Input).value.strip()
        try:
            cfg = service.set_budget(
                raw,
                self._period_type if self._is_current else None,
                period_offset=self._period_offset,
            )
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=4)
            return
        dash = service.get_dashboard(period_offset=self._period_offset)
        self._base_budget_vnd = dash.base_budget_vnd
        self._is_untracked = dash.is_untracked
        if cfg.base_budget_vnd == 0:
            self.query_one("#budget-amount", Input).value = ""
            self.query_one("#budget-preview", Static).update(
                "No data" if self._is_untracked else "Cleared"
            )
        self._refresh_live_summary()
        if cfg.base_budget_vnd == 0:
            msg = (
                "Budget cleared for current period"
                if self._is_current
                else f"Budget cleared for {self._scope_range}"
            )
        else:
            msg = (
                f"Budget saved: {format_vnd(cfg.base_budget_vnd)} / {cfg.period_type}"
                if self._is_current
                else f"Budget saved for {self._scope_range}: {format_vnd(cfg.base_budget_vnd)}"
            )
        self.notify(msg, severity="information", timeout=3)

    def _save_splits(self) -> None:
        desired_active: dict[str, bool] = {}
        desired_splits: dict[str, int] = {}

        for cat in self._categories:
            toggle = self.query_one(f"#toggle-{cat.slug}", Switch)
            pct_input = self.query_one(f"#pct-{cat.slug}", Input)
            desired_active[cat.slug] = bool(toggle.value)
            if toggle.value:
                raw = pct_input.value.strip().rstrip("%")
                if raw == "":
                    pct = 0
                elif raw.isdigit():
                    pct = int(raw)
                else:
                    self.notify(f"Invalid split for {cat.name}: {raw!r}", severity="error", timeout=4)
                    return
                if pct > 100:
                    self.notify(f"Split for {cat.name} must be 0–100%.", severity="error", timeout=4)
                    return
                desired_splits[cat.slug] = pct

        total = sum(desired_splits.values())
        if total > 100:
            self.notify(
                f"Total split is {total}% (exceeds 100%). Reduce by {total - 100}%.",
                severity="error",
                timeout=4,
            )
            return

        try:
            for cat in self._categories:
                if desired_active[cat.slug] != cat.is_active:
                    service.set_category_active(
                        cat.slug,
                        desired_active[cat.slug],
                        period_offset=self._period_offset,
                    )
            _, saved_pct = service.set_splits(
                desired_splits,
                replace=True,
                period_offset=self._period_offset,
            )
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=4)
            return

        self._is_untracked = False
        self._categories = service.list_categories(
            active_only=False,
            include_system=False,
            period_offset=self._period_offset,
        )
        self._refresh_live_summary()
        msg = (
            f"Splits saved · Saved remainder: {saved_pct}%"
            if self._is_current
            else f"Splits saved for {self._scope_range} · Saved remainder: {saved_pct}%"
        )
        self.notify(msg, severity="information", timeout=3)
