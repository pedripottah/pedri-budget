"""Budget & Splits screen: configure weekly/monthly budget, toggle 19 presets, adjust % splits."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Input, Static, Switch

from pedri.core import service
from pedri.core.models import Category, PeriodType, format_vnd, parse_vnd
from pedri.tui.icons import category_icon


class BudgetSplitsScreen(Screen[None]):
    """Manage base budget cycle/amount, active preset categories, and % splits."""

    BINDINGS = [
        Binding("escape", "go_home", "Home"),
    ]

    def __init__(self) -> None:
        super().__init__()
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
                yield Input(placeholder="5m, 1.5m, 2,000,000", id="budget-amount")
                yield Static("", id="budget-preview")
                yield Button("Save Budget", id="btn-save-budget")

            yield Static("", id="split-summary")

            splits_panel = Vertical(id="splits-panel")
            splits_panel.border_title = "Categories & Percentage Splits (unallocated → Saved)"
            with splits_panel:
                yield VerticalScroll(id="splits-list")

            with Horizontal(id="budget-actions"):
                yield Button("Save Splits", id="btn-save-splits")
                yield Button("Home (h / Esc)", id="btn-budget-home")
        yield Footer()

    async def on_mount(self) -> None:
        await self._load_state()

    def action_go_home(self) -> None:
        self.app.action_show_home()  # type: ignore[attr-defined]

    async def _load_state(self) -> None:
        cfg = service.get_budget()
        if cfg is not None:
            self._period_type = cfg.period_type
            self._base_budget_vnd = cfg.base_budget_vnd
            self.query_one("#budget-amount", Input).value = str(cfg.base_budget_vnd)
            self.query_one("#budget-preview", Static).update(format_vnd(cfg.base_budget_vnd))
        else:
            self._period_type = "monthly"
            self._base_budget_vnd = 0
            self.query_one("#budget-amount", Input).value = ""
            self.query_one("#budget-preview", Static).update("Not set")

        self._sync_period_buttons()

        self._categories = service.list_categories(active_only=False, include_system=False)
        scroll = self.query_one("#splits-list", VerticalScroll)
        await scroll.remove_children()

        rows: list[Horizontal] = []
        for cat in self._categories:
            name_cls = "split-name" if cat.is_active else "split-name split-name-inactive"
            alloc = (self._base_budget_vnd * cat.allocation_pct) // 100 if cat.is_active else 0
            alloc_text = format_vnd(alloc) if cat.is_active and self._base_budget_vnd > 0 else "—"
            rows.append(
                Horizontal(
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
                    id=f"cat-row-{cat.slug}",
                    classes="split-row",
                )
            )
        await scroll.mount(*rows)
        self._refresh_live_summary()

    def _sync_period_buttons(self) -> None:
        weekly_btn = self.query_one("#btn-period-weekly", Button)
        monthly_btn = self.query_one("#btn-period-monthly", Button)
        if self._period_type == "weekly":
            weekly_btn.add_class("period-btn-active")
            monthly_btn.remove_class("period-btn-active")
        else:
            monthly_btn.add_class("period-btn-active")
            weekly_btn.remove_class("period-btn-active")

    def _current_budget_for_preview(self) -> int:
        raw = self.query_one("#budget-amount", Input).value.strip()
        if not raw:
            return self._base_budget_vnd
        try:
            val = parse_vnd(raw)
            return val if val > 0 else self._base_budget_vnd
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
            self._period_type = "weekly"
            self._sync_period_buttons()
        elif event.button.id == "btn-period-monthly":
            self._period_type = "monthly"
            self._sync_period_buttons()
        elif event.button.id == "btn-save-budget":
            self._save_budget()
        elif event.button.id == "btn-save-splits":
            self._save_splits()
        elif event.button.id == "btn-budget-home":
            self.action_go_home()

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
                preview.update("Not set")
            else:
                try:
                    val = parse_vnd(raw)
                    preview.update(f"[#34D399]{format_vnd(val)}[/#34D399]" if val > 0 else "[#FB7185]> 0[/#FB7185]")
                except ValueError:
                    preview.update("[#FB7185]Invalid VND[/#FB7185]")
            self._refresh_live_summary()
        elif event.input.id and event.input.id.startswith("pct-"):
            self._refresh_live_summary()

    def _save_budget(self) -> None:
        raw = self.query_one("#budget-amount", Input).value.strip()
        try:
            cfg = service.set_budget(raw, self._period_type)
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=4)
            return
        self._base_budget_vnd = cfg.base_budget_vnd
        self._refresh_live_summary()
        self.notify(
            f"Budget saved: {format_vnd(cfg.base_budget_vnd)} / {cfg.period_type}",
            severity="information",
            timeout=3,
        )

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
            # First persist toggles that changed, then replace splits atomically.
            for cat in self._categories:
                if desired_active[cat.slug] != cat.is_active:
                    service.set_category_active(cat.slug, desired_active[cat.slug])
            _, saved_pct = service.set_splits(desired_splits, replace=True)
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=4)
            return

        self._categories = service.list_categories(active_only=False, include_system=False)
        self._refresh_live_summary()
        self.notify(
            f"Splits saved · Saved remainder: {saved_pct}%",
            severity="information",
            timeout=3,
        )
