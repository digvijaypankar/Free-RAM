"""
main.py - Windows PC Optimizer (Smart Boost & Deep Cleanup).
Inspired by Microsoft PC Manager's Smart Boost and Deep Cleanup features.
"""

import os
import sys
import time
import threading
from datetime import datetime
from typing import Optional, List, Dict

import customtkinter as ctk
from PIL import Image

import config
from memory_cleaner import MemoryCleaner, MemoryStats, CleanResult
from disk_cleaner import DiskCleaner, DiskUsageStats, CleanupCategory, DiskCleanResult
from tray_manager import SystemTrayManager, create_tray_image

# Configure CustomTkinter default styling
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class PCOptimizerApp(ctk.CTk):
    def __init__(self, start_minimized: bool = False):
        super().__init__()

        self.cfg = config.load_config()
        self.mem_cleaner = MemoryCleaner()
        self.disk_cleaner = DiskCleaner()

        # Window properties
        self.title("Windows PC Optimizer - Smart Boost & Deep Cleanup")
        self.geometry("680x840")
        self.minsize(620, 780)
        self.protocol("WM_DELETE_WINDOW", self.on_close_button_clicked)

        # Set window icon if present
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        # Set appearance mode according to config
        ctk.set_appearance_mode(self.cfg.theme)

        # State variables
        self.last_boost_time: float = 0.0
        self.is_boosting = False
        self.is_disk_cleaning = False
        self.running = True
        self.activity_logs: List[dict] = []
        self.scanned_categories: List[CleanupCategory] = []
        self.category_checkboxes: Dict[str, ctk.CTkCheckBox] = {}

        # Build UI layout
        self._init_ui()

        # Initialize System Tray
        self.tray = SystemTrayManager(
            on_open_dashboard=self.show_window_from_tray,
            on_boost_now=self.trigger_manual_boost,
            on_deep_cleanup=self.trigger_deep_cleanup,
            on_toggle_auto=self.toggle_auto_boost_from_tray,
            on_exit=self.exit_app,
            get_status_text=self.get_tray_status_text,
            is_auto_boost_enabled=lambda: self.cfg.auto_boost_enabled
        )
        self.tray.start()

        # Start background monitor thread
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()

        # Initial memory and disk readouts
        self.refresh_memory_display()
        self.refresh_disk_display()
        self.trigger_scan_categories(silent=True)

        # If launched minimized, hide to tray immediately
        if start_minimized or self.cfg.start_minimized:
            self.withdraw()

    def _init_ui(self):
        # Configure grid layout
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # ---------------- 1. Top Header Banner ----------------
        self.header_frame = ctk.CTkFrame(self, corner_radius=12, fg_color=("gray85", "#1e1e2e"))
        self.header_frame.grid(row=0, column=0, padx=16, pady=(14, 6), sticky="ew")
        self.header_frame.grid_columnconfigure(1, weight=1)

        # App Logo / Title
        self.title_label = ctk.CTkLabel(
            self.header_frame,
            text="⚡ Windows PC Optimizer",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        self.title_label.grid(row=0, column=0, padx=(16, 8), pady=10, sticky="w")

        # Admin Status Badge
        is_admin = self.mem_cleaner.cached_is_admin
        badge_text = "🛡️ Administrator (Full Access)" if is_admin else "👤 Standard Mode (Elevate)"
        badge_fg = ("#27ae60", "#1e7e34") if is_admin else ("#e67e22", "#b85d19")

        self.admin_badge = ctk.CTkButton(
            self.header_frame,
            text=badge_text,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=badge_fg,
            hover_color=("#219653", "#155724") if is_admin else ("#d35400", "#934311"),
            command=self.request_elevation if not is_admin else None,
            height=28,
            corner_radius=14
        )
        self.admin_badge.grid(row=0, column=1, padx=(8, 16), pady=10, sticky="e")

        # ---------------- 2. Live RAM Gauge & Quick Boost Card ----------------
        self.ram_card = ctk.CTkFrame(self, corner_radius=12)
        self.ram_card.grid(row=1, column=0, padx=16, pady=5, sticky="ew")
        self.ram_card.grid_columnconfigure(0, weight=1)

        # Main percentage & Used / Total Display
        self.gauge_container = ctk.CTkFrame(self.ram_card, fg_color="transparent")
        self.gauge_container.pack(fill="x", padx=16, pady=(10, 2))

        self.percent_label = ctk.CTkLabel(
            self.gauge_container,
            text="0%",
            font=ctk.CTkFont(size=32, weight="bold")
        )
        self.percent_label.pack(side="left")

        self.ram_usage_detail_label = ctk.CTkLabel(
            self.gauge_container,
            text="Calculating memory usage...",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray70")
        )
        self.ram_usage_detail_label.pack(side="left", padx=14, pady=(8, 0))

        # RAM Progress Bar
        self.ram_progress = ctk.CTkProgressBar(self.ram_card, height=12, corner_radius=6)
        self.ram_progress.pack(fill="x", padx=16, pady=4)
        self.ram_progress.set(0.0)

        # Standby / Active / Free Breakdown Badges
        self.breakdown_frame = ctk.CTkFrame(self.ram_card, fg_color="transparent")
        self.breakdown_frame.pack(fill="x", padx=16, pady=4)
        self.breakdown_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.lbl_active = ctk.CTkLabel(
            self.breakdown_frame,
            text="In-Use: -- GB",
            font=ctk.CTkFont(size=12),
            text_color=("gray30", "gray80")
        )
        self.lbl_active.grid(row=0, column=0, sticky="w")

        self.lbl_cached = ctk.CTkLabel(
            self.breakdown_frame,
            text="Standby/Cache: -- GB",
            font=ctk.CTkFont(size=12),
            text_color=("#2980b9", "#3498db")
        )
        self.lbl_cached.grid(row=0, column=1, sticky="n")

        self.lbl_free = ctk.CTkLabel(
            self.breakdown_frame,
            text="Free: -- GB",
            font=ctk.CTkFont(size=12),
            text_color=("#27ae60", "#2ecc71")
        )
        self.lbl_free.grid(row=0, column=2, sticky="e")

        # Boost Action & Feedback Section
        self.ram_action_frame = ctk.CTkFrame(self.ram_card, fg_color="transparent")
        self.ram_action_frame.pack(fill="x", padx=16, pady=(6, 10))

        self.boost_button = ctk.CTkButton(
            self.ram_action_frame,
            text="🚀 Boost Now",
            font=ctk.CTkFont(size=15, weight="bold"),
            height=38,
            corner_radius=8,
            command=self.trigger_manual_boost
        )
        self.boost_button.pack(fill="x")

        # Feedback banner (e.g. "Freed 1.4 GB (79% -> 63%)")
        self.ram_feedback_label = ctk.CTkLabel(
            self.ram_action_frame,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#27ae60", "#2ecc71")
        )
        self.ram_feedback_label.pack(pady=(4, 0))

        # ---------------- 3. Deep Cleanup Card (Local Disk C:) ----------------
        self.disk_card = ctk.CTkFrame(self, corner_radius=12)
        self.disk_card.grid(row=2, column=0, padx=16, pady=5, sticky="ew")
        self.disk_card.grid_columnconfigure(0, weight=1)

        # Drive Header & Usage
        self.disk_header_frame = ctk.CTkFrame(self.disk_card, fg_color="transparent")
        self.disk_header_frame.pack(fill="x", padx=16, pady=(10, 2))

        self.disk_title_label = ctk.CTkLabel(
            self.disk_header_frame,
            text="💾 Local Disk (C:)",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        self.disk_title_label.pack(side="left")

        self.disk_usage_label = ctk.CTkLabel(
            self.disk_header_frame,
            text="Scanning disk space...",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#2980b9", "#3498db")
        )
        self.disk_usage_label.pack(side="right")

        # Disk Progress Bar
        self.disk_progress = ctk.CTkProgressBar(self.disk_card, height=10, corner_radius=5)
        self.disk_progress.pack(fill="x", padx=16, pady=4)
        self.disk_progress.set(0.0)

        # Reclaimable Temp Size & Details
        self.disk_sub_frame = ctk.CTkFrame(self.disk_card, fg_color="transparent")
        self.disk_sub_frame.pack(fill="x", padx=16, pady=2)

        self.lbl_reclaimable = ctk.CTkLabel(
            self.disk_sub_frame,
            text="Reclaimable: Scanning...",
            font=ctk.CTkFont(size=12),
            text_color=("gray30", "gray80")
        )
        self.lbl_reclaimable.pack(side="left")

        self.lbl_disk_free = ctk.CTkLabel(
            self.disk_sub_frame,
            text="Free: -- GB",
            font=ctk.CTkFont(size=12),
            text_color=("#27ae60", "#2ecc71")
        )
        self.lbl_disk_free.pack(side="right")

        # Deep Cleanup Action Section
        self.disk_action_frame = ctk.CTkFrame(self.disk_card, fg_color="transparent")
        self.disk_action_frame.pack(fill="x", padx=16, pady=(6, 10))
        self.disk_action_frame.grid_columnconfigure((0, 1), weight=1)

        self.btn_deep_clean = ctk.CTkButton(
            self.disk_action_frame,
            text="🧹 Deep Cleanup",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            corner_radius=8,
            fg_color=("#2980b9", "#2471a3"),
            hover_color=("#1f618d", "#1a5276"),
            command=self.trigger_deep_cleanup
        )
        self.btn_deep_clean.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.btn_scan_preview = ctk.CTkButton(
            self.disk_action_frame,
            text="🔍 Scan Details",
            font=ctk.CTkFont(size=14),
            height=36,
            corner_radius=8,
            fg_color=("gray70", "#3a3a4c"),
            hover_color=("gray60", "#4a4a5c"),
            command=lambda: self.tabview.set("🧹 Deep Cleanup") or self.trigger_scan_categories()
        )
        self.btn_scan_preview.grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.disk_feedback_label = ctk.CTkLabel(
            self.disk_card,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#27ae60", "#2ecc71")
        )
        self.disk_feedback_label.pack(pady=(0, 6))

        # ---------------- 4. Tabview for Controls & Logs ----------------
        self.tabview = ctk.CTkTabview(self, corner_radius=12)
        self.tabview.grid(row=3, column=0, padx=16, pady=(4, 14), sticky="nsew")

        self.tab_cleanup = self.tabview.add("🧹 Deep Cleanup")
        self.tab_smart_boost = self.tabview.add("⚡ Smart Boost")
        self.tab_logs = self.tabview.add("📋 Activity Log")
        self.tab_settings = self.tabview.add("⚙️ Preferences")

        self._build_deep_cleanup_tab()
        self._build_smart_boost_tab()
        self._build_activity_log_tab()
        self._build_settings_tab()

    def _build_deep_cleanup_tab(self):
        tab = self.tab_cleanup
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        # Tab header bar
        top_bar = ctk.CTkFrame(tab, fg_color="transparent")
        top_bar.grid(row=0, column=0, padx=12, pady=(6, 4), sticky="ew")

        ctk.CTkLabel(
            top_bar,
            text="Select Temporary & Junk File Locations to Purge:",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        ctk.CTkButton(
            top_bar,
            text="🔄 Rescan",
            width=80,
            height=26,
            command=self.trigger_scan_categories
        ).pack(side="right")

        # Scrollable Frame for Category Checkboxes
        self.category_scroll_frame = ctk.CTkScrollableFrame(tab, height=180, corner_radius=8)
        self.category_scroll_frame.grid(row=1, column=0, padx=12, pady=4, sticky="nsew")
        self.category_scroll_frame.grid_columnconfigure(0, weight=1)

        # Bottom Action Bar
        bottom_bar = ctk.CTkFrame(tab, fg_color="transparent")
        bottom_bar.grid(row=2, column=0, padx=12, pady=(6, 4), sticky="ew")

        self.lbl_selected_total = ctk.CTkLabel(
            bottom_bar,
            text="Selected: 0 KB",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#2980b9", "#3498db")
        )
        self.lbl_selected_total.pack(side="left")

        self.btn_tab_clean_now = ctk.CTkButton(
            bottom_bar,
            text="🧹 Clean Selected Files",
            font=ctk.CTkFont(size=13, weight="bold"),
            height=32,
            fg_color=("#2980b9", "#2471a3"),
            command=self.trigger_deep_cleanup
        )
        self.btn_tab_clean_now.pack(side="right")

    def _build_smart_boost_tab(self):
        tab = self.tab_smart_boost
        tab.grid_columnconfigure(0, weight=1)

        # 1. Auto-Boost Toggle Switch
        self.switch_auto = ctk.CTkSwitch(
            tab,
            text="Enable Smart Boost Auto-Trigger",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.on_auto_boost_toggled
        )
        if self.cfg.auto_boost_enabled:
            self.switch_auto.select()
        else:
            self.switch_auto.deselect()
        self.switch_auto.pack(anchor="w", padx=16, pady=(12, 4))

        self.lbl_auto_desc = ctk.CTkLabel(
            tab,
            text="Automatically trims inactive memory when RAM usage spikes above the threshold.",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
            wraplength=540,
            justify="left"
        )
        self.lbl_auto_desc.pack(anchor="w", padx=16, pady=(0, 10))

        # 2. RAM Threshold Slider (50% - 95%)
        threshold_box = ctk.CTkFrame(tab, fg_color=("gray90", "#242436"), corner_radius=8)
        threshold_box.pack(fill="x", padx=16, pady=4)

        t_header = ctk.CTkFrame(threshold_box, fg_color="transparent")
        t_header.pack(fill="x", padx=12, pady=(8, 2))

        ctk.CTkLabel(
            t_header,
            text="Trigger Threshold:",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        self.lbl_threshold_val = ctk.CTkLabel(
            t_header,
            text=f"{int(self.cfg.auto_boost_threshold)}% RAM",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#2980b9", "#3498db")
        )
        self.lbl_threshold_val.pack(side="right")

        self.slider_threshold = ctk.CTkSlider(
            threshold_box,
            from_=50.0,
            to=95.0,
            number_of_steps=45,
            command=self.on_threshold_slider_moved
        )
        self.slider_threshold.set(self.cfg.auto_boost_threshold)
        self.slider_threshold.pack(fill="x", padx=12, pady=(4, 8))

        # 3. Anti-Thrashing Cooldown Setting
        cooldown_box = ctk.CTkFrame(tab, fg_color=("gray90", "#242436"), corner_radius=8)
        cooldown_box.pack(fill="x", padx=16, pady=4)

        c_header = ctk.CTkFrame(cooldown_box, fg_color="transparent")
        c_header.pack(fill="x", padx=12, pady=(8, 2))

        ctk.CTkLabel(
            c_header,
            text="Anti-Thrashing Cooldown:",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        self.lbl_cooldown_val = ctk.CTkLabel(
            c_header,
            text=f"{self.cfg.cooldown_seconds} seconds",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#2980b9", "#3498db")
        )
        self.lbl_cooldown_val.pack(side="right")

        self.slider_cooldown = ctk.CTkSlider(
            cooldown_box,
            from_=15,
            to=300,
            number_of_steps=57,
            command=self.on_cooldown_slider_moved
        )
        self.slider_cooldown.set(self.cfg.cooldown_seconds)
        self.slider_cooldown.pack(fill="x", padx=12, pady=(4, 8))

        # 4. Engine Status Indicator
        self.engine_status_box = ctk.CTkFrame(tab, fg_color=("gray90", "#181825"), corner_radius=8)
        self.engine_status_box.pack(fill="x", padx=16, pady=(10, 8))

        self.lbl_engine_status = ctk.CTkLabel(
            self.engine_status_box,
            text="🟢 Engine Active: Monitoring RAM load every 3.0s",
            font=ctk.CTkFont(size=12),
            text_color=("gray20", "gray80")
        )
        self.lbl_engine_status.pack(padx=12, pady=8, anchor="w")

    def _build_activity_log_tab(self):
        tab = self.tab_logs
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        # Log textbox
        self.log_textbox = ctk.CTkTextbox(
            tab,
            font=ctk.CTkFont(family="Consolas", size=12),
            wrap="none"
        )
        self.log_textbox.pack(fill="both", expand=True, padx=12, pady=(10, 6))
        self.log_textbox.configure(state="disabled")

        # Bottom buttons for log
        btn_frame = ctk.CTkFrame(tab, fg_color="transparent")
        btn_frame.pack(fill="x", padx=12, pady=6)

        ctk.CTkButton(
            btn_frame,
            text="Clear Log",
            width=90,
            height=28,
            command=self.clear_activity_log
        ).pack(side="right")

    def _build_settings_tab(self):
        tab = self.tab_settings
        tab.grid_columnconfigure(0, weight=1)

        # Run at Startup Toggle
        self.switch_startup = ctk.CTkSwitch(
            tab,
            text="Run automatically on Windows Startup (Minimized to Tray)",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.on_startup_toggled
        )
        if self.cfg.run_at_startup:
            self.switch_startup.select()
        else:
            self.switch_startup.deselect()
        self.switch_startup.pack(anchor="w", padx=16, pady=(12, 6))

        # Start Minimized Toggle
        self.switch_minimized = ctk.CTkSwitch(
            tab,
            text="Start Minimized to System Tray",
            font=ctk.CTkFont(size=13),
            command=self.on_start_minimized_toggled
        )
        if self.cfg.start_minimized:
            self.switch_minimized.select()
        else:
            self.switch_minimized.deselect()
        self.switch_minimized.pack(anchor="w", padx=16, pady=4)

        # Process Whitelist / Exclusion Entry
        ctk.CTkLabel(
            tab,
            text="Excluded Process Whitelist (comma-separated):",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(anchor="w", padx=16, pady=(10, 4))

        self.entry_exclusions = ctk.CTkEntry(tab, height=34)
        self.entry_exclusions.insert(0, ", ".join(self.cfg.excluded_processes))
        self.entry_exclusions.pack(fill="x", padx=16, pady=4)

        btn_save_ex = ctk.CTkButton(
            tab,
            text="Save Exclusions",
            width=130,
            height=28,
            command=self.on_save_exclusions
        )
        btn_save_ex.pack(anchor="e", padx=16, pady=4)

        # Theme selector
        theme_frame = ctk.CTkFrame(tab, fg_color="transparent")
        theme_frame.pack(fill="x", padx=16, pady=(8, 6))

        ctk.CTkLabel(theme_frame, text="Appearance Theme:").pack(side="left")
        self.theme_menu = ctk.CTkOptionMenu(
            theme_frame,
            values=["Dark", "Light", "System"],
            command=self.on_theme_changed,
            width=110
        )
        self.theme_menu.set(self.cfg.theme.capitalize())
        self.theme_menu.pack(side="left", padx=12)

    def safe_after(self, delay_ms: int, func):
        """Invoke callback on main thread safely, ignoring teardown errors."""
        if not self.running:
            return
        try:
            self.after(delay_ms, func)
        except Exception:
            pass

    # ---------------- Deep Cleanup Logic ----------------

    def trigger_scan_categories(self, silent: bool = False):
        """Asynchronously scan all cleanup targets and update the UI."""
        def run_scan():
            categories = self.disk_cleaner.scan_all()
            self.safe_after(0, lambda: self._on_scan_completed(categories, silent))

        threading.Thread(target=run_scan, daemon=True).start()

    def _on_scan_completed(self, categories: List[CleanupCategory], silent: bool):
        if not self.running:
            return
        try:
            self.scanned_categories = categories
            # Clear existing category widgets
            for widget in self.category_scroll_frame.winfo_children():
                widget.destroy()
            self.category_checkboxes.clear()

            total_reclaimable = 0

            for cat in categories:
                total_reclaimable += cat.size_bytes

                row = ctk.CTkFrame(self.category_scroll_frame, fg_color=("gray95", "#20202e"), corner_radius=6)
                row.pack(fill="x", padx=4, pady=3)
                row.grid_columnconfigure(0, weight=1)

                # Checkbox with name & description
                chk_var = ctk.BooleanVar(value=(cat.id in self.cfg.clean_categories_enabled))
                chk = ctk.CTkCheckBox(
                    row,
                    text=f"{cat.name} ({cat.size_formatted}, {cat.file_count} files)",
                    font=ctk.CTkFont(size=12, weight="bold"),
                    variable=chk_var,
                    command=self._on_category_selection_changed
                )
                chk.grid(row=0, column=0, padx=8, pady=(6, 2), sticky="w")
                self.category_checkboxes[cat.id] = chk

                desc = cat.description
                if cat.requires_admin and not self.mem_cleaner.cached_is_admin:
                    desc += " [Requires Admin Elevation]"

                lbl_desc = ctk.CTkLabel(
                    row,
                    text=desc,
                    font=ctk.CTkFont(size=11),
                    text_color=("gray40", "gray70")
                )
                lbl_desc.grid(row=1, column=0, padx=28, pady=(0, 6), sticky="w")

            # Update card summary
            reclaim_str = self._format_bytes(total_reclaimable)
            self.lbl_reclaimable.configure(
                text=f"Reclaimable: {reclaim_str} across {len(categories)} targets"
            )
            self._update_selected_cleanup_total()

            if not silent:
                self.append_log("Scan", f"Deep Cleanup scan found {reclaim_str} reclaimable junk files.")
        except Exception:
            pass

    def _on_category_selection_changed(self):
        selected_ids = [cat_id for cat_id, chk in self.category_checkboxes.items() if chk.get()]
        self.cfg.clean_categories_enabled = selected_ids
        config.save_config(self.cfg)
        self._update_selected_cleanup_total()

    def _update_selected_cleanup_total(self):
        total_selected = 0
        for cat in self.scanned_categories:
            chk = self.category_checkboxes.get(cat.id)
            if chk and chk.get():
                total_selected += cat.size_bytes
        self.lbl_selected_total.configure(text=f"Selected: {self._format_bytes(total_selected)}")

    def trigger_deep_cleanup(self):
        """Execute Deep Cleanup on selected categories."""
        if self.is_disk_cleaning:
            return

        selected_ids = [cat_id for cat_id, chk in self.category_checkboxes.items() if chk.get()]
        if not selected_ids:
            # If nothing selected in tab, use default categories
            selected_ids = self.cfg.clean_categories_enabled

        def run_clean():
            self.is_disk_cleaning = True
            self.safe_after(0, lambda: self.btn_deep_clean.configure(state="disabled", text="⏳ Cleaning..."))
            self.safe_after(0, lambda: self.btn_tab_clean_now.configure(state="disabled", text="⏳ Cleaning..."))
            self.safe_after(0, lambda: self.disk_feedback_label.configure(
                text="Safely removing temp & cache files...",
                text_color=("gray40", "gray70")
            ))

            result: DiskCleanResult = self.disk_cleaner.clean_categories(selected_ids)
            self.safe_after(0, lambda: self._on_deep_cleanup_completed(result))

        threading.Thread(target=run_clean, daemon=True).start()

    def _on_deep_cleanup_completed(self, result: DiskCleanResult):
        self.is_disk_cleaning = False
        self.btn_deep_clean.configure(state="normal", text="🧹 Deep Cleanup")
        self.btn_tab_clean_now.configure(state="normal", text="🧹 Clean Selected Files")

        # Feedback
        feedback = f"✨ {result.status_message}"
        self.disk_feedback_label.configure(text=feedback, text_color=("#27ae60", "#2ecc71"))

        # Activity log
        self.append_log("Deep Cleanup", f"Reclaimed {result.freed_formatted} | {result.status_message}")

        # Refresh disk and categories
        self.refresh_disk_display()
        self.trigger_scan_categories(silent=True)

        # Notify tray
        self.tray.notify(
            "Deep Cleanup Completed",
            f"Successfully reclaimed {result.freed_formatted} of disk space."
        )

    def refresh_disk_display(self):
        """Update Local Disk (C:) space figures and progress bar."""
        usage: DiskUsageStats = self.disk_cleaner.get_c_drive_usage()
        used_str = f"{usage.used_gb:.1f}GB/{usage.total_gb:.1f}GB"
        self.disk_usage_label.configure(text=used_str)

        ratio = max(0.0, min(1.0, usage.percent_used / 100.0))
        self.disk_progress.set(ratio)

        # Dynamic color for disk usage (>85% red, >70% amber, normal blue)
        if usage.percent_used >= 85.0:
            self.disk_progress.configure(progress_color=("#e74c3c", "#c0392b"))
        elif usage.percent_used >= 70.0:
            self.disk_progress.configure(progress_color=("#f39c12", "#d68910"))
        else:
            self.disk_progress.configure(progress_color=("#2980b9", "#2471a3"))

        self.lbl_disk_free.configure(text=f"Free: {usage.free_gb:.1f} GB")

    def _format_bytes(self, size_bytes: int) -> str:
        if size_bytes >= 1024 ** 3:
            return f"{size_bytes / (1024 ** 3):.2f} GB"
        elif size_bytes >= 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        elif size_bytes > 0:
            return f"{size_bytes / 1024:.1f} KB"
        return "0 KB"

    # ---------------- User Action Handlers ----------------

    def on_auto_boost_toggled(self):
        self.cfg.auto_boost_enabled = bool(self.switch_auto.get())
        config.save_config(self.cfg)
        self.update_engine_status_label()

    def on_threshold_slider_moved(self, value):
        val_int = int(round(value))
        self.cfg.auto_boost_threshold = float(val_int)
        self.lbl_threshold_val.configure(text=f"{val_int}% RAM")
        config.save_config(self.cfg)

    def on_cooldown_slider_moved(self, value):
        val_int = int(round(value))
        self.cfg.cooldown_seconds = val_int
        self.lbl_cooldown_val.configure(text=f"{val_int} seconds")
        config.save_config(self.cfg)

    def on_startup_toggled(self):
        enabled = bool(self.switch_startup.get())
        success = config.set_startup_enabled(enabled)
        if success:
            self.cfg.run_at_startup = enabled
            config.save_config(self.cfg)
        else:
            # Revert switch if registry failed
            if not enabled:
                self.switch_startup.select()
            else:
                self.switch_startup.deselect()

    def on_start_minimized_toggled(self):
        self.cfg.start_minimized = bool(self.switch_minimized.get())
        config.save_config(self.cfg)

    def on_save_exclusions(self):
        raw = self.entry_exclusions.get()
        items = [x.strip() for x in raw.split(",") if x.strip()]
        self.cfg.excluded_processes = items
        config.save_config(self.cfg)
        self.append_log("System", f"Updated process exclusions ({len(items)} items configured).")

    def on_theme_changed(self, choice: str):
        mode = choice.lower()
        self.cfg.theme = mode
        ctk.set_appearance_mode(choice)
        config.save_config(self.cfg)

    def request_elevation(self):
        """Relaunch the app with Windows Administrator elevation prompt (UAC)."""
        import ctypes
        try:
            if getattr(sys, "frozen", False):
                exe = sys.executable
                params = ""
            else:
                exe = sys.executable
                params = f'"{os.path.abspath(__file__)}"'

            res = ctypes.windll.shell32.ShellExecuteW(
                None,
                "runas",
                exe,
                params,
                None,
                1
            )
            if res > 32:
                self.exit_app()
        except Exception as e:
            self.ram_feedback_label.configure(
                text=f"Elevation failed: {e}",
                text_color=("#e74c3c", "#e74c3c")
            )

    # ---------------- Memory Cleanup & Monitor Engine ----------------

    def trigger_manual_boost(self):
        """User clicked 'Boost Now' in GUI or System Tray."""
        if self.is_boosting:
            return

        def run_boost():
            self.is_boosting = True
            self.safe_after(0, lambda: self.boost_button.configure(state="disabled", text="⏳ Optimizing..."))
            self.safe_after(0, lambda: self.ram_feedback_label.configure(
                text="Scanning & Trimming inactive memory...",
                text_color=("gray40", "gray70")
            ))

            result = self.mem_cleaner.clean_memory(
                trigger_type="Manual",
                custom_exclusions=self.cfg.excluded_processes
            )
            self.last_boost_time = time.time()

            self.safe_after(0, lambda: self._on_boost_completed(result))

        threading.Thread(target=run_boost, daemon=True).start()

    def _on_boost_completed(self, result: CleanResult):
        self.is_boosting = False
        self.boost_button.configure(state="normal", text="🚀 Boost Now")

        # Format feedback
        if result.mb_freed >= 1024:
            freed_str = f"{result.mb_freed / 1024:.2f} GB"
        else:
            freed_str = f"{result.mb_freed:.1f} MB"

        feedback = (
            f"✨ Freed {freed_str} RAM  "
            f"({result.percent_before:.1f}% ➔ {result.percent_after:.1f}%)"
        )
        self.ram_feedback_label.configure(text=feedback, text_color=("#27ae60", "#2ecc71"))

        # Log event
        details = (
            f"Trimmed {result.processes_trimmed}/{result.processes_scanned} processes. "
            f"Standby Purge: {'Yes' if result.standby_purged else 'No (Elevate for Standby)'}. "
            f"{result.status_notice}"
        )
        self.append_log(result.trigger_type, f"Freed {freed_str} | {details}")

        # Update Live Display
        self.refresh_memory_display()

        # Send Tray Notification
        self.tray.notify(
            "RAM Optimized",
            f"Smart Boost reclaimed {freed_str} of memory. Current RAM: {result.percent_after:.0f}%"
        )

    def _monitor_loop(self):
        """Background monitoring thread checking RAM usage every 3 seconds."""
        while self.running:
            try:
                stats = self.mem_cleaner.get_memory_stats()
                now = time.time()
                time_since_boost = now - self.last_boost_time
                cooldown_remaining = max(0, int(self.cfg.cooldown_seconds - time_since_boost))

                # Update UI elements thread-safely
                if self.running:
                    self.after(0, lambda s=stats, cd=cooldown_remaining: self._safe_update_ui(s, cd))

                # Auto-Boost Trigger Rule & Anti-Thrashing Cooldown
                if self.cfg.auto_boost_enabled and not self.is_boosting and self.running:
                    if stats.percent >= self.cfg.auto_boost_threshold:
                        if time_since_boost >= self.cfg.cooldown_seconds:
                            # Auto-Fire Trigger!
                            self._trigger_auto_boost()

            except Exception as e:
                if not self.running:
                    break
                print(f"Monitor loop error: {e}")

            # Sleep in small increments for responsive shutdown
            for _ in range(int(self.cfg.check_interval_seconds * 10)):
                if not self.running:
                    break
                time.sleep(0.1)

    def _safe_update_ui(self, stats: MemoryStats, cooldown_remaining: int):
        if not self.running:
            return
        try:
            self._update_monitor_ui(stats, cooldown_remaining)
        except Exception:
            pass

    def _trigger_auto_boost(self):
        """Triggered automatically by Smart Boost engine when threshold exceeded."""
        self.is_boosting = True
        self.after(0, lambda: self.ram_feedback_label.configure(
            text="⚡ Smart Boost Auto-Triggered...",
            text_color=("#e67e22", "#f39c12")
        ))

        result = self.mem_cleaner.clean_memory(
            trigger_type="Auto",
            custom_exclusions=self.cfg.excluded_processes
        )
        self.last_boost_time = time.time()
        self.after(0, lambda: self._on_boost_completed(result))

    def _update_monitor_ui(self, stats: MemoryStats, cooldown_remaining: int):
        """Update live gauge numbers, progress bar, colors, and tray icon."""
        # Update labels
        self.percent_label.configure(text=f"{stats.percent:.0f}%")
        self.ram_usage_detail_label.configure(
            text=f"{stats.used_gb:.2f} GB used of {stats.total_gb:.2f} GB total"
        )

        # Progress bar
        ratio = max(0.0, min(1.0, stats.percent / 100.0))
        self.ram_progress.set(ratio)

        # Progress bar dynamic color coding
        if stats.percent >= self.cfg.auto_boost_threshold:
            self.ram_progress.configure(progress_color=("#e74c3c", "#c0392b"))
            self.percent_label.configure(text_color=("#e74c3c", "#e74c3c"))
        elif stats.percent >= 60.0:
            self.ram_progress.configure(progress_color=("#f39c12", "#d68910"))
            self.percent_label.configure(text_color=("#f39c12", "#f39c12"))
        else:
            self.ram_progress.configure(progress_color=("#2ecc71", "#27ae60"))
            self.percent_label.configure(text_color=("#2ecc71", "#2ecc71"))

        # Breakdown stats
        active_gb = max(0.0, stats.used_gb)
        self.lbl_active.configure(text=f"In-Use: {active_gb:.2f} GB")
        self.lbl_cached.configure(text=f"Standby/Cache: {stats.cached_gb:.2f} GB")
        self.lbl_free.configure(text=f"Free: {stats.free_gb:.2f} GB")

        # Engine status text
        if not self.cfg.auto_boost_enabled:
            status_text = "⚪ Smart Boost Disabled: Manual mode only"
        elif cooldown_remaining > 0:
            status_text = f"⏳ Cooldown Active: Ready in {cooldown_remaining}s (Threshold: {int(self.cfg.auto_boost_threshold)}%)"
        else:
            status_text = f"🟢 Engine Active: Ready to boost when RAM > {int(self.cfg.auto_boost_threshold)}%"

        self.lbl_engine_status.configure(text=status_text)

        # Update system tray icon & tooltip
        tooltip = f"RAM: {stats.percent:.0f}% ({stats.used_gb:.1f}/{stats.total_gb:.1f} GB) - Smart Boost {'ON' if self.cfg.auto_boost_enabled else 'OFF'}"
        self.tray.update_icon(stats.percent, tooltip)

    def refresh_memory_display(self):
        stats = self.mem_cleaner.get_memory_stats()
        self._update_monitor_ui(stats, 0)

    def update_engine_status_label(self):
        stats = self.mem_cleaner.get_memory_stats()
        now = time.time()
        cd = max(0, int(self.cfg.cooldown_seconds - (now - self.last_boost_time)))
        self._update_monitor_ui(stats, cd)

    def get_tray_status_text(self) -> str:
        stats = self.mem_cleaner.get_memory_stats()
        return f"RAM Usage: {stats.percent:.0f}% ({stats.used_gb:.1f} / {stats.total_gb:.1f} GB)"

    def toggle_auto_boost_from_tray(self):
        self.cfg.auto_boost_enabled = not self.cfg.auto_boost_enabled
        config.save_config(self.cfg)
        self.after(0, lambda: self.switch_auto.select() if self.cfg.auto_boost_enabled else self.switch_auto.deselect())
        self.after(0, self.update_engine_status_label)

    # ---------------- Logging ----------------

    def append_log(self, trigger: str, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_line = f"[{timestamp}] [{trigger.upper()}] {message}\n"

        self.activity_logs.append({
            "timestamp": timestamp,
            "trigger": trigger,
            "message": message
        })

        if len(self.activity_logs) > self.cfg.log_history_limit:
            self.activity_logs.pop(0)

        self.log_textbox.configure(state="normal")
        self.log_textbox.insert("end", log_line)
        self.log_textbox.see("end")
        self.log_textbox.configure(state="disabled")

    def clear_activity_log(self):
        self.activity_logs.clear()
        self.log_textbox.configure(state="normal")
        self.log_textbox.delete("1.0", "end")
        self.log_textbox.configure(state="disabled")

    # ---------------- Window & Tray Minimization ----------------

    def on_close_button_clicked(self):
        """Minimize to Windows System Tray instead of exiting."""
        self.withdraw()
        self.tray.notify(
            "PC Optimizer Active",
            "App minimized to system tray. Smart Boost continues protecting your memory in the background."
        )

    def show_window_from_tray(self):
        """Restore window when clicked in System Tray."""
        self.after(0, self._restore_window)

    def _restore_window(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def exit_app(self):
        """Fully exit application."""
        self.running = False
        self.tray.stop()
        self.destroy()
        sys.exit(0)


def main():
    start_minimized = "--minimized" in sys.argv
    app = PCOptimizerApp(start_minimized=start_minimized)
    app.mainloop()


if __name__ == "__main__":
    main()
