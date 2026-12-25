"""Dark CustomTkinter desktop UI for GeoVPN (WireGuard Geo-Lock Bypass)."""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image
import qrcode

from geovpn import APP_NAME, APP_VERSION, CREATORS, GITHUB_URL
from geovpn.core.geo_check import GeoStatus, check_public_geo
from geovpn.core.profiles import (
    FULL_TUNNEL_ALLOWED_IPS,
    GeoVpnConfig,
    ProfileInfo,
    ProfileStore,
    rewrite_allowed_ips,
)
from geovpn.core.wg_controller import (
    WIREGUARD_INSTALL_URL,
    connect_tunnel,
    disconnect_tunnel,
    find_wireguard_exe,
    is_tunnel_active,
)
from geovpn.ui.tray import TrayController

BG_DARK = "#0B1120"
SIDEBAR_BG = "#0F172A"
CARD_BG = "#162032"
CARD_BORDER = "#26354D"
ACCENT_BLUE = "#0EA5E9"
ACCENT_GREEN = "#10B981"
ACCENT_RED = "#EF4444"
ACCENT_AMBER = "#F59E0B"
TEXT_PRIMARY = "#F1F5F9"
TEXT_MUTED = "#94A3B8"


class GeoVpnApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title(f"{APP_NAME} — WireGuard Geo-Lock Bypass")
        self.geometry("980x640")
        self.minsize(880, 560)
        self.configure(fg_color=BG_DARK)

        self.cfg = GeoVpnConfig.load()
        self.store = ProfileStore()
        self._profiles: list[ProfileInfo] = []
        self._connected = False
        self._qr_image_ref = None

        self.tray = TrayController(
            on_open=lambda: self.after(0, self.show_window),
            on_toggle=lambda: self.after(0, self._toggle_connection),
            on_quit=lambda: self.after(0, self._quit_app),
            is_connected=lambda: self._connected,
        )

        self._build_layout()
        self._reload_profiles()
        self._select_tab("home")
        self._refresh_geo_async()

        self.protocol("WM_DELETE_WINDOW", self.withdraw)
        self.tray.start()

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=210, fg_color=SIDEBAR_BG, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text=f"🌐  {APP_NAME}",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(24, 2))
        ctk.CTkLabel(
            sidebar,
            text="GEO-LOCK BYPASS",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=ACCENT_BLUE,
        ).pack(anchor="w", padx=22, pady=(0, 22))

        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        for key, label in [
            ("home", "Connect"),
            ("profiles", "Server Profiles"),
            ("geo", "Geo & Leak Check"),
            ("info", "Setup & Info"),
        ]:
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                anchor="w",
                height=40,
                corner_radius=10,
                fg_color="transparent",
                hover_color="#1E293B",
                command=lambda k=key: self._select_tab(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self._nav_buttons[key] = btn

        self._sidebar_dot = ctk.CTkLabel(
            sidebar,
            text="● Disconnected",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_MUTED,
        )
        self._sidebar_dot.pack(side="bottom", anchor="w", padx=20, pady=18)

        self.content = ctk.CTkFrame(self, fg_color=BG_DARK, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew", padx=20, pady=18)
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._frames = {
            "home": self._build_home_tab(),
            "profiles": self._build_profiles_tab(),
            "geo": self._build_geo_tab(),
            "info": self._build_info_tab(),
        }

    def _card(self, parent: ctk.CTkBaseClass) -> ctk.CTkFrame:
        return ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)

    def _select_tab(self, key: str) -> None:
        for k, btn in self._nav_buttons.items():
            btn.configure(fg_color="#1E293B" if k == key else "transparent")
        for k, frame in self._frames.items():
            if k == key:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_forget()
        if key == "profiles":
            self._render_profiles()

    # ── Tab 1: Home / Connect ────────────────────────────────────────────────

    def _build_home_tab(self) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)

        hero = self._card(frame)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        hero.grid_columnconfigure(0, weight=1)

        self._status_title = ctk.CTkLabel(
            hero, text="Disconnected", font=ctk.CTkFont(size=28, weight="bold"), text_color=TEXT_PRIMARY
        )
        self._status_title.pack(pady=(26, 4))
        self._status_sub = ctk.CTkLabel(
            hero,
            text="Select a WireGuard server profile in another country to bypass geo-blocks.",
            text_color=TEXT_MUTED,
        )
        self._status_sub.pack(pady=(0, 18))

        picker_row = ctk.CTkFrame(hero, fg_color="transparent")
        picker_row.pack(pady=(0, 14))
        ctk.CTkLabel(picker_row, text="Active Server:", text_color=TEXT_MUTED).pack(side="left", padx=(0, 8))
        self._profile_menu = ctk.CTkOptionMenu(
            picker_row, values=["(no profiles)"], width=220, command=self._on_profile_selected
        )
        self._profile_menu.pack(side="left")

        self._connect_btn = ctk.CTkButton(
            hero,
            text="CONNECT VPN",
            width=220,
            height=48,
            corner_radius=24,
            fg_color=ACCENT_BLUE,
            hover_color="#0284C7",
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._toggle_connection,
        )
        self._connect_btn.pack(pady=(6, 26))

        ip_card = self._card(frame)
        ip_card.grid(row=1, column=0, sticky="ew")
        ip_card.grid_columnconfigure((0, 1, 2), weight=1)
        self._lbl_ip = ctk.CTkLabel(ip_card, text="Public IP\nChecking...", font=ctk.CTkFont(size=14, weight="bold"))
        self._lbl_ip.grid(row=0, column=0, pady=20)
        self._lbl_country = ctk.CTkLabel(ip_card, text="Country\nChecking...", font=ctk.CTkFont(size=14, weight="bold"))
        self._lbl_country.grid(row=0, column=1, pady=20)
        self._lbl_mode = ctk.CTkLabel(ip_card, text="Tunnel Mode\n—", font=ctk.CTkFont(size=14, weight="bold"))
        self._lbl_mode.grid(row=0, column=2, pady=20)
        return frame

    # ── Tab 2: Server Profiles ───────────────────────────────────────────────

    def _build_profiles_tab(self) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(2, weight=1)

        hdr = ctk.CTkFrame(frame, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(hdr, text="WireGuard Server Profiles", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")
        ctk.CTkButton(hdr, text="Import .conf File", fg_color=ACCENT_BLUE, command=self._import_conf_file).pack(side="right", padx=(6, 0))

        paste_card = self._card(frame)
        paste_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        row = ctk.CTkFrame(paste_card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(10, 6))
        self._new_name = ctk.CTkEntry(row, placeholder_text="Profile name (e.g. Singapore-1)", width=220)
        self._new_name.pack(side="left", padx=(0, 8))
        self._new_country = ctk.CTkEntry(row, placeholder_text="Country label (e.g. SG)", width=150)
        self._new_country.pack(side="left", padx=(0, 8))
        self._force_full_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(row, text="Enforce Full Tunnel (0.0.0.0/0)", variable=self._force_full_var).pack(side="left")
        ctk.CTkButton(row, text="Save Pasted", width=100, command=self._save_pasted_profile).pack(side="right")

        self._paste_box = ctk.CTkTextbox(paste_card, height=88, fg_color="#0B1120", font=ctk.CTkFont(family="Consolas", size=11))
        self._paste_box.pack(fill="x", padx=14, pady=(0, 12))
        self._paste_box.insert("end", "# Paste your WireGuard .conf contents here...\n")

        self._profiles_scroll = ctk.CTkScrollableFrame(frame, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        self._profiles_scroll.grid(row=2, column=0, sticky="nsew")
        return frame

    # ── Tab 3: Geo & Leak Check ──────────────────────────────────────────────

    def _build_geo_tab(self) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(frame, text="Geo-IP & Leak Verification", font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 10))
        card = self._card(frame)
        card.grid(row=1, column=0, sticky="ew", pady=(0, 12))

        self._geo_detail = ctk.CTkLabel(
            card,
            text="Click 'Check Public IP & Country' to verify your apparent location.",
            justify="left",
            font=ctk.CTkFont(size=14),
            text_color=TEXT_PRIMARY,
        )
        self._geo_detail.pack(anchor="w", padx=18, pady=(18, 12))
        ctk.CTkButton(card, text="Check Public IP & Country", fg_color=ACCENT_BLUE, command=self._refresh_geo_async).pack(anchor="w", padx=18, pady=(0, 18))

        tips = self._card(frame)
        tips.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            tips,
            text=(
                "How to verify geo-lock bypass is active:\n"
                "1. Before connecting, note your real IP and Country above.\n"
                "2. Connect to a WireGuard VPS profile in your target country (full tunnel 0.0.0.0/0, ::/0).\n"
                "3. Click 'Check Public IP & Country' again — it should now show your VPS country and IP."
            ),
            justify="left",
            text_color=TEXT_MUTED,
        ).pack(anchor="w", padx=18, pady=16)
        return frame

    # ── Tab 4: Setup & Info ──────────────────────────────────────────────────

    def _build_info_tab(self) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(frame, text="Setup & Info", font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 10))

        wg_card = self._card(frame)
        wg_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        wg_found = find_wireguard_exe()
        self._wg_driver_lbl = ctk.CTkLabel(
            wg_card,
            text=(
                f"WireGuard for Windows: Detected ({wg_found})"
                if wg_found
                else "WireGuard for Windows: Not found (required for the signed WireGuardNT driver)"
            ),
            text_color=ACCENT_GREEN if wg_found else ACCENT_AMBER,
        )
        self._wg_driver_lbl.pack(anchor="w", padx=18, pady=(16, 10))
        ctk.CTkButton(
            wg_card,
            text="Download WireGuard for Windows",
            fg_color=ACCENT_BLUE,
            command=lambda: webbrowser.open(WIREGUARD_INSTALL_URL),
        ).pack(anchor="w", padx=18, pady=(0, 16))

        info = self._card(frame)
        info.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            info,
            text=f"{APP_NAME} v{APP_VERSION}\nCreators: {CREATORS}\nVPS setup script: server/setup-wireguard.sh (Oracle Cloud Always Free / Hetzner / Vultr / DigitalOcean)",
            justify="left",
            text_color=TEXT_MUTED,
        ).pack(anchor="w", padx=18, pady=(16, 10))
        ctk.CTkButton(info, text="Open GitHub Repository", fg_color="#253042", command=lambda: webbrowser.open(GITHUB_URL)).pack(anchor="w", padx=18, pady=(0, 16))
        return frame

    # ── Logic ────────────────────────────────────────────────────────────────

    def _reload_profiles(self) -> None:
        self._profiles = self.store.list_profiles(self.cfg.profiles_meta)
        names = [p.name for p in self._profiles] or ["(no profiles)"]
        self._profile_menu.configure(values=names)
        if self.cfg.active_profile in names:
            self._profile_menu.set(self.cfg.active_profile)
        elif self._profiles:
            self.cfg.active_profile = self._profiles[0].name
            self.cfg.save()
            self._profile_menu.set(self.cfg.active_profile)
        else:
            self._profile_menu.set("(no profiles)")
        self._update_tunnel_mode_label()
        self._sync_connected_state()

    def _on_profile_selected(self, name: str) -> None:
        if name == "(no profiles)":
            return
        self.cfg.active_profile = name
        self.cfg.save()
        self._update_tunnel_mode_label()
        self._sync_connected_state()

    def _active_profile(self) -> ProfileInfo | None:
        for p in self._profiles:
            if p.name == self.cfg.active_profile:
                return p
        return None

    def _update_tunnel_mode_label(self) -> None:
        p = self._active_profile()
        if not p:
            self._lbl_mode.configure(text="Tunnel Mode\n—", text_color=TEXT_MUTED)
            return
        if p.is_full_tunnel:
            self._lbl_mode.configure(text="Tunnel Mode\nFull (Geo-Bypass)", text_color=ACCENT_GREEN)
        else:
            self._lbl_mode.configure(text="Tunnel Mode\nSplit Tunnel", text_color=ACCENT_AMBER)

    def _sync_connected_state(self) -> None:
        p = self._active_profile()
        self._connected = bool(p and is_tunnel_active(p.path))
        if self._connected and p:
            self._status_title.configure(text=f"Connected — {p.name}", text_color=ACCENT_GREEN)
            self._status_sub.configure(text=f"Routing traffic via {p.endpoint} ({p.country_label})")
            self._connect_btn.configure(text="DISCONNECT", fg_color=ACCENT_RED, hover_color="#B91C1C")
            self._sidebar_dot.configure(text="● Connected", text_color=ACCENT_GREEN)
        else:
            self._status_title.configure(text="Disconnected", text_color=TEXT_PRIMARY)
            self._status_sub.configure(text="Select a WireGuard server profile in another country to bypass geo-blocks.")
            self._connect_btn.configure(text="CONNECT VPN", fg_color=ACCENT_BLUE, hover_color="#0284C7")
            self._sidebar_dot.configure(text="● Disconnected", text_color=TEXT_MUTED)
        self.tray.refresh()

    def _toggle_connection(self) -> None:
        p = self._active_profile()
        if not p:
            messagebox.showinfo(APP_NAME, "Import a WireGuard .conf profile first in 'Server Profiles'.")
            self._select_tab("profiles")
            return
        if self._connected:
            ok, msg = disconnect_tunnel(p.name)
        else:
            ok, msg = connect_tunnel(p.path)
        if not ok:
            messagebox.showwarning(APP_NAME, msg)
        self._sync_connected_state()
        self.after(1500, self._refresh_geo_async)

    def _import_conf_file(self) -> None:
        chosen = filedialog.askopenfilename(title="Import WireGuard config", filetypes=[("WireGuard config", "*.conf"), ("All files", "*.*")])
        if not chosen:
            return
        path = Path(chosen)
        text = path.read_text(encoding="utf-8", errors="replace")
        ok, name_or_err, _ = self.store.save_profile(path.stem, text, enforce_full_tunnel=self._force_full_var.get())
        if not ok:
            messagebox.showerror(APP_NAME, name_or_err)
            return
        self.cfg.active_profile = name_or_err
        self.cfg.save()
        self._reload_profiles()
        self._render_profiles()

    def _save_pasted_profile(self) -> None:
        raw_name = self._new_name.get().strip() or "server"
        country = self._new_country.get().strip() or "Custom"
        text = self._paste_box.get("1.0", "end")
        ok, name_or_err, _ = self.store.save_profile(raw_name, text, enforce_full_tunnel=self._force_full_var.get())
        if not ok:
            messagebox.showerror(APP_NAME, name_or_err)
            return
        self.cfg.profiles_meta[name_or_err] = {"country_label": country}
        self.cfg.active_profile = name_or_err
        self.cfg.save()
        self._paste_box.delete("1.0", "end")
        self._new_name.delete(0, "end")
        self._new_country.delete(0, "end")
        self._reload_profiles()
        self._render_profiles()

    def _render_profiles(self) -> None:
        for child in self._profiles_scroll.winfo_children():
            child.destroy()
        if not self._profiles:
            ctk.CTkLabel(self._profiles_scroll, text="No profiles yet. Import a .conf file or paste one above.", text_color=TEXT_MUTED).pack(anchor="w", padx=14, pady=14)
            return
        for p in self._profiles:
            row = self._card(self._profiles_scroll)
            row.pack(fill="x", padx=8, pady=5)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            badge = "Full Tunnel" if p.is_full_tunnel else "Split Tunnel"
            ctk.CTkLabel(info, text=f"{p.name}  [{p.country_label}]  •  {badge}", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
            ctk.CTkLabel(info, text=f"Endpoint: {p.endpoint}  •  DNS: {p.dns or 'default'}", text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w")

            btns = ctk.CTkFrame(row, fg_color="transparent")
            btns.pack(side="right", padx=10)
            if not p.is_full_tunnel:
                ctk.CTkButton(btns, text="Make Full", width=80, height=28, fg_color=ACCENT_AMBER, command=lambda prof=p: self._make_full_tunnel(prof)).pack(side="left", padx=3)
            ctk.CTkButton(btns, text="QR", width=48, height=28, fg_color="#253042", command=lambda prof=p: self._show_qr_modal(prof)).pack(side="left", padx=3)
            ctk.CTkButton(btns, text="Delete", width=64, height=28, fg_color="#7F1D1D", command=lambda prof=p: self._delete_profile(prof)).pack(side="left", padx=3)

    def _make_full_tunnel(self, p: ProfileInfo) -> None:
        text = self.store.read_profile(p.name)
        updated = rewrite_allowed_ips(text, FULL_TUNNEL_ALLOWED_IPS)
        Path(p.path).write_text(updated, encoding="utf-8")
        self._reload_profiles()
        self._render_profiles()

    def _delete_profile(self, p: ProfileInfo) -> None:
        self.store.delete_profile(p.name)
        self.cfg.profiles_meta.pop(p.name, None)
        self.cfg.save()
        self._reload_profiles()
        self._render_profiles()

    def _show_qr_modal(self, p: ProfileInfo) -> None:
        text = self.store.read_profile(p.name)
        qr_img = qrcode.make(text).convert("RGB")
        top = ctk.CTkToplevel(self)
        top.title(f"Scan with Android GeoVPN — {p.name}")
        top.geometry("360x400")
        ctk_img = ctk.CTkImage(light_image=qr_img, dark_image=qr_img, size=(300, 300))
        self._qr_image_ref = ctk_img
        ctk.CTkLabel(top, text=f"Profile: {p.name}", font=ctk.CTkFont(weight="bold")).pack(pady=(14, 8))
        ctk.CTkLabel(top, image=ctk_img, text="").pack(pady=6)
        ctk.CTkLabel(top, text="Scan with WireGuard / GeoVPN Android app", text_color=TEXT_MUTED).pack(pady=(4, 10))

    def _refresh_geo_async(self) -> None:
        self._lbl_ip.configure(text="Public IP\nChecking...")
        self._lbl_country.configure(text="Country\nChecking...")

        def worker() -> None:
            st = check_public_geo()
            self.after(0, lambda: self._apply_geo(st))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_geo(self, st: GeoStatus) -> None:
        if st.ok:
            self._lbl_ip.configure(text=f"Public IP\n{st.ip}")
            self._lbl_country.configure(text=f"Country\n{st.country} ({st.country_code})")
            self._geo_detail.configure(
                text=(
                    f"Public IP : {st.ip}\n"
                    f"Location  : {st.city}, {st.country} ({st.country_code})\n"
                    f"ISP / Org : {st.isp}"
                )
            )
        else:
            self._lbl_ip.configure(text="Public IP\nUnavailable")
            self._lbl_country.configure(text="Country\nUnavailable")
            self._geo_detail.configure(text=st.error)

    def show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def _quit_app(self) -> None:
        self.tray.stop()
        self.destroy()
