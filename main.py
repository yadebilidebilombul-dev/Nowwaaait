from __future__ import annotations

import configparser
import locale
import os
import shlex
import subprocess
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox

try:
    import customtkinter as ctk
except ImportError as exc:
    raise SystemExit(
        "CustomTkinter не установлен. Установи пакет командой: pip install customtkinter"
    ) from exc


ctk.set_appearance_mode("system")
ctk.set_default_color_theme("green")


BASE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = BASE_DIR / "tools"
DEFAULT_ENCODING = locale.getpreferredencoding(False) or "utf-8"
BOOT_PARTITIONS = ("boot_a", "boot_b")
PLATFORM_TOOLS_NEW = (TOOLS_DIR / "36.0.2").resolve()
PLATFORM_TOOLS_OLD = (TOOLS_DIR / "30.0.5").resolve()
DEFAULT_ADB_EXE = (TOOLS_DIR / "36.0.2" / "adb.exe").resolve()
DEFAULT_FASTBOOT_EXE = (TOOLS_DIR / "36.0.2" / "fastboot.exe").resolve()

BUTTON_TEXT_COLOR = "black"
BUTTON_TEXT_COLOR_ACCENT = 'black'
BUTTON_TEXT_COLOR_DISABLED = ("gray20", "gray45")
DEFAULT_SECTION_COLORS = {
    "adb": "#2FA572",
    "fastboot": "#3B8ED0",
}
DEFAULT_SECTION_HOVERS = {
    "adb": "#278b61",
    "fastboot": "#36719F",
}

DEFAULT_CONFIG_TEMPLATE = """# ============================================================
#  ADB / FASTBOOT MULTITOOL CONFIG GUIDE
# ============================================================
#
# Программа ищет в своей папке файлы:
#   config-default.txt
#   config-miui.txt
#   config-myphone.txt
#   config-whatever.txt
#
# Имя профиля в программе берется из имени файла:
#   config-default.txt -> профиль "default"
#   config-miui.txt    -> профиль "miui"
#
# Можно держать несколько конфигов рядом и переключать их в UI.
# Если конфиг кривой, программа постарается вытащить из него максимум.
#
# ============================================================
#  ОБЩАЯ СТРУКТУРА
# ============================================================
#
# [app]
#   Общие подписи профиля.
#
# [button:любое_имя]
#   Одна секция = одна кнопка.
#   Любое_имя используется только как внутренний id.
#
# Пример:
#
# [button:my_reboot]
# section = adb
# tool_path = tools/36.0.2/adb.exe
# command = reboot
# text = adb reboot
#
# ============================================================
#  СЕКЦИЯ [app]
# ============================================================
#
# Поддерживаемые поля:
#
# title
#   Заголовок профиля. Показывается в названии окна.
#
# adb_title
#   Заголовок блока ADB справа.
#
# adb_description
#   Подпись под заголовком блока ADB.
#
# fastboot_title
#   Заголовок блока Fastboot справа.
#
# fastboot_description
#   Подпись под заголовком блока Fastboot.
#
# Парсер также понимает запасные имена:
#   name -> как title
#   adb_name -> как adb_title
#   adb_desc -> как adb_description
#   fastboot_name -> как fastboot_title
#   fastboot_desc -> как fastboot_description
#
# ============================================================
#  СЕКЦИЯ [button:...]
# ============================================================
#
# Обязательные поля:
#
# section
#   Куда попадет кнопка:
#   adb
#   fastboot
#
# tool_path
#   Путь к adb.exe или fastboot.exe.
#   Можно писать:
#   tools/36.0.2/adb.exe
#   tools/30.0.5/fastboot.exe
#   C:/somewhere/adb.exe
#
# command
#   Команда БЕЗ имени exe.
#   Примеры:
#   reboot
#   reboot bootloader
#   flash vbmeta {selected_file}
#   flash {partition} {selected_file}
#
# Необязательные поля:
#
# text
#   Текст на кнопке.
#
# color
#   Цвет кнопки.
#
# hover_color
#   Цвет кнопки при наведении.
#
# pick_file
#   Перед запуском откроет выбор файла.
#   Допустимые значения:
#   vbmeta
#   boot
#
# pick_partition
#   Если true, перед запуском предложит выбрать boot_a / boot_b.
#
# ============================================================
#  ПЛЕЙСХОЛДЕРЫ В command
# ============================================================
#
# {selected_file}
#   Будет заменен на путь к файлу, выбранному через проводник.
#   Работает только если указан pick_file.
#
# {partition}
#   Будет заменен на boot_a или boot_b.
#   Работает только если указан pick_partition = true.
#
# Примеры:
# command = flash vbmeta {selected_file}
# command = flash {partition} {selected_file}
#
# ============================================================
#  ЗАПАСНЫЕ ИМЕНА КЛЮЧЕЙ
# ============================================================
#
# Парсер понимает не только "идеальные" ключи.
# Если позже захочешь менять стиль конфига, он все равно попробует понять:
#
# section:
#   section / group / mode
#
# tool_path:
#   tool_path / path / exe / program
#
# command:
#   command / cmd / args / run
#
# text:
#   text / label / title
#
# color:
#   color / fg_color / button_color
#
# hover_color:
#   hover_color / button_hover_color
#
# pick_file:
#   pick_file / file_picker / select_file
#
# pick_partition:
#   pick_partition / select_partition
#
# Также парсер спокойно переживает:
#   key = value
#   key: value
#   KEY-NAME = value
#   key name = value
#
# ============================================================
#  ПОВЕДЕНИЕ ПРОГРАММЫ
# ============================================================
#
# 1. Fastboot-кнопки проверяют, есть ли устройство в Fastboot или ADB.
# 2. Если нажать Fastboot-команду, а телефон в ADB, программа предложит
#    перевести его в fastboot.
# 3. Если нажать ADB-команду, а телефон в Fastboot, программа предложит
#    перевести его обратно.
# 4. Если устройство не найдено вообще, команда не стартует.
# 5. Для ручного терминала версия platform-tools выбирается отдельно в UI.
# 6. Если конфиг частично битый, программа попробует прочитать хотя бы
#    пригодные кнопки.
#
# ============================================================
#  ПРИМЕРЫ ГОТОВЫХ КНОПОК
# ============================================================

[app]
title = Default
adb_title = ADB
adb_description = Android Debug Bridge - команды
fastboot_title = Fastboot
fastboot_description = Fastboot - команды

[button:adb_reboot]
section = adb
tool_path = tools/36.0.2/adb.exe
command = reboot
text = adb reboot
color = #2FA572
hover_color = #278b61

[button:adb_reboot_bootloader]
section = adb
tool_path = tools/36.0.2/adb.exe
command = reboot bootloader
text = adb reboot bootloader
color = #2FA572
hover_color = #278b61

[button:adb_reboot_fastboot]
section = adb
tool_path = tools/36.0.2/adb.exe
command = reboot fastboot
text = adb reboot fastboot
color = #2FA572
hover_color = #278b61

[button:adb_reboot_recovery]
section = adb
tool_path = tools/36.0.2/adb.exe
command = reboot recovery
text = adb reboot recovery
color = #2FA572
hover_color = #278b61

[button:adb_devices]
section = adb
tool_path = tools/36.0.2/adb.exe
command = devices
text = adb devices
color = #2FA572
hover_color = #278b61

[button:fastboot_vbmeta_disable]
section = fastboot
tool_path = tools/30.0.5/fastboot.exe
command = --disable-verity --disable-verification flash vbmeta {selected_file}
text = fastboot --disable-verity --disable-verification flash vbmeta
color = #3B8ED0
hover_color = #36719F
pick_file = vbmeta

[button:fastboot_vbmeta]
section = fastboot
tool_path = tools/36.0.2/fastboot.exe
command = flash vbmeta {selected_file}
text = fastboot flash vbmeta
color = #3B8ED0
hover_color = #36719F
pick_file = vbmeta

[button:fastboot_boot]
section = fastboot
tool_path = tools/36.0.2/fastboot.exe
command = flash {partition} {selected_file}
text = fastboot flash boot_a / boot_b
color = #3B8ED0
hover_color = #36719F
pick_file = boot
pick_partition = true

[button:fastboot_reboot]
section = fastboot
tool_path = tools/36.0.2/fastboot.exe
command = reboot
text = fastboot reboot
color = #3B8ED0
hover_color = #36719F

[button:fastboot_devices]
section = fastboot
tool_path = tools/36.0.2/fastboot.exe
command = devices
text = fastboot devices
color = #3B8ED0
hover_color = #36719F
"""


@dataclass
class ButtonConfig:
    key: str
    section: str
    tool_path: Path
    command: str
    text: str
    color: str
    hover_color: str
    pick_file: str | None = None
    pick_partition: bool = False


@dataclass
class ProfileConfig:
    name: str
    path: Path
    title: str
    adb_title: str
    adb_description: str
    fastboot_title: str
    fastboot_description: str
    buttons: list[ButtonConfig]


class PartitionDialog(ctk.CTkToplevel):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.result: str | None = None
        self.partition_var = tk.StringVar(value=BOOT_PARTITIONS[0])

        self.title("Выбор раздела")
        self.geometry("360x180")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self,
            text="Куда прошивать boot?",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=(18, 8), sticky="w")

        ctk.CTkLabel(
            self,
            text="Выбери целевой раздел перед запуском fastboot.",
            justify="left",
            text_color=("gray30", "gray75"),
        ).grid(row=1, column=0, padx=20, pady=(0, 12), sticky="w")

        ctk.CTkSegmentedButton(
            self,
            values=list(BOOT_PARTITIONS),
            variable=self.partition_var,
        ).grid(row=2, column=0, padx=20, pady=(0, 18), sticky="ew")

        buttons_frame = ctk.CTkFrame(self, fg_color="transparent")
        buttons_frame.grid(row=3, column=0, padx=20, pady=(0, 20), sticky="ew")
        buttons_frame.grid_columnconfigure(0, weight=1)
        buttons_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            buttons_frame,
            text="Отмена",
            border_width=1,
            text_color=BUTTON_TEXT_COLOR,
            text_color_disabled=BUTTON_TEXT_COLOR_DISABLED,
            command=self._cancel,
        ).grid(row=0, column=0, padx=(0, 8), sticky="ew")

        ctk.CTkButton(
            buttons_frame,
            text="Выбрать",
            text_color=BUTTON_TEXT_COLOR_ACCENT,
            text_color_disabled=BUTTON_TEXT_COLOR_DISABLED,
            command=self._confirm,
        ).grid(row=0, column=1, padx=(8, 0), sticky="ew")

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.after(50, self.focus_force)

    def _confirm(self) -> None:
        self.result = self.partition_var.get()
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()

    def show(self) -> str | None:
        self.wait_window()
        return self.result


def ensure_default_config() -> None:
    if list(BASE_DIR.glob("config-*.txt")):
        return

    default_path = BASE_DIR / "config-default.txt"
    default_path.write_text(DEFAULT_CONFIG_TEMPLATE, encoding="utf-8")


def parse_bool(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def normalize_key(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def first_value(mapping: dict[str, str], *keys: str, default: str = "") -> str:
    for key in keys:
        normalized = normalize_key(key)
        if normalized in mapping:
            return mapping[normalized]
    return default


def resolve_tool_path(raw_path: str) -> Path:
    candidate = Path(raw_path.strip())
    if candidate.is_absolute():
        return candidate
    return (BASE_DIR / candidate).resolve()


def parse_ini_like_text(raw_text: str) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current_section: str | None = None

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue

        if line.startswith("[") and line.endswith("]") and len(line) > 2:
            current_section = line[1:-1].strip()
            sections.setdefault(current_section, {})
            continue

        if current_section is None:
            continue

        separator = "=" if "=" in line else ":" if ":" in line else None
        if separator is None:
            continue

        key, value = line.split(separator, 1)
        normalized_key = normalize_key(key)
        cleaned_value = value.strip().strip('"').strip("'")
        sections.setdefault(current_section, {})[normalized_key] = cleaned_value

    return sections


def extract_sections_from_file(config_path: Path) -> dict[str, dict[str, str]]:
    raw_text = config_path.read_text(encoding="utf-8", errors="replace")

    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(raw_text)
        parsed: dict[str, dict[str, str]] = {}
        for section_name in parser.sections():
            parsed[section_name] = {
                normalize_key(key): value.strip()
                for key, value in parser[section_name].items()
            }
        if parsed:
            return parsed
    except configparser.Error:
        pass

    return parse_ini_like_text(raw_text)


def build_profile_from_sections(
    config_path: Path,
    sections: dict[str, dict[str, str]],
) -> ProfileConfig:
    app_section = sections.get("app", {})
    name = config_path.stem.removeprefix("config-") or config_path.stem
    title = first_value(app_section, "title", "name", default=name) or name

    buttons: list[ButtonConfig] = []
    for section_name, button_section in sections.items():
        if not section_name.startswith("button:"):
            continue

        section = first_value(
            button_section,
            "section",
            "group",
            "mode",
        ).strip().lower()
        if section not in {"adb", "fastboot"}:
            continue

        raw_tool_path = first_value(
            button_section,
            "tool_path",
            "path",
            "exe",
            "program",
        ).strip()
        command = first_value(
            button_section,
            "command",
            "cmd",
            "args",
            "run",
        ).strip()
        if not raw_tool_path or not command:
            continue

        text = first_value(button_section, "text", "label", "title", default=command).strip() or command
        color = first_value(
            button_section,
            "color",
            "fg_color",
            "button_color",
            default=DEFAULT_SECTION_COLORS[section],
        ).strip() or DEFAULT_SECTION_COLORS[section]
        hover_color = first_value(
            button_section,
            "hover_color",
            "button_hover_color",
            default=DEFAULT_SECTION_HOVERS[section],
        ).strip() or DEFAULT_SECTION_HOVERS[section]
        pick_file = first_value(
            button_section,
            "pick_file",
            "file_picker",
            "select_file",
        ).strip().lower() or None
        if pick_file not in {None, "boot", "vbmeta"}:
            pick_file = None

        buttons.append(
            ButtonConfig(
                key=section_name.split(":", 1)[1],
                section=section,
                tool_path=resolve_tool_path(raw_tool_path),
                command=command,
                text=text,
                color=color,
                hover_color=hover_color,
                pick_file=pick_file,
                pick_partition=parse_bool(
                    first_value(
                        button_section,
                        "pick_partition",
                        "select_partition",
                    )
                ),
            )
        )

    if not buttons:
        raise ValueError("нет ни одной пригодной кнопки")

    return ProfileConfig(
        name=name,
        path=config_path,
        title=title,
        adb_title=first_value(app_section, "adb_title", "adb_name", default="ADB") or "ADB",
        adb_description=first_value(
            app_section,
            "adb_description",
            "adb_desc",
            default="Android Debug Bridge - команды",
        ),
        fastboot_title=first_value(
            app_section,
            "fastboot_title",
            "fastboot_name",
            default="Fastboot",
        ) or "Fastboot",
        fastboot_description=first_value(
            app_section,
            "fastboot_description",
            "fastboot_desc",
            default="Fastboot - команды",
        ),
        buttons=buttons,
    )


def load_profile(config_path: Path) -> ProfileConfig:
    sections = extract_sections_from_file(config_path)
    return build_profile_from_sections(config_path, sections)


def load_all_profiles() -> tuple[dict[str, ProfileConfig], list[str]]:
    ensure_default_config()

    profiles: dict[str, ProfileConfig] = {}
    errors: list[str] = []
    for path in sorted(BASE_DIR.glob("config-*.txt")):
        try:
            profile = load_profile(path)
            profiles[profile.name] = profile
        except Exception:
            errors.append(f"[!] Конфиг {path.name} не поддается чтению.")

    return profiles, errors


class AndroidToolboxApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        self.title("ADB / Fastboot Multitool")
        self.geometry("1380x840")
        self.minsize(1180, 720)

        self.grid_columnconfigure(0, weight=1, uniform="panes")
        self.grid_columnconfigure(1, weight=1, uniform="panes")
        self.grid_rowconfigure(0, weight=1)

        self.command_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ожидание команд.")
        self.terminal_tools_version = tk.StringVar(value="36.0.2")

        self.profiles, self.profile_errors = load_all_profiles()
        if not self.profiles:
            raise SystemExit("Не удалось загрузить ни одного config-*.txt")

        self.current_profile_name = tk.StringVar(value=next(iter(self.profiles)))
        self.actions_scroll: ctk.CTkScrollableFrame | None = None
        self.config_name_menu: ctk.CTkOptionMenu | None = None

        left_frame = ctk.CTkFrame(self, corner_radius=22)
        right_frame = ctk.CTkFrame(self, corner_radius=22)
        left_frame.grid(row=0, column=0, padx=(18, 9), pady=18, sticky="nsew")
        right_frame.grid(row=0, column=1, padx=(9, 18), pady=18, sticky="nsew")

        self._build_terminal_panel(left_frame)
        self._build_actions_panel(right_frame)
        self._print_welcome()

    @property
    def current_profile(self) -> ProfileConfig:
        return self.profiles[self.current_profile_name.get()]

    def _build_terminal_panel(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.grid(row=0, column=0, padx=20, pady=(20, 12), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Терминал",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            header,
            text="Слева вывод команд и ручной запуск через PowerShell.",
            text_color=("gray35", "gray70"),
        ).grid(row=1, column=0, pady=(4, 0), sticky="w")

        self.terminal = ctk.CTkTextbox(
            parent,
            corner_radius=18,
            font=ctk.CTkFont(family="Consolas", size=14),
            wrap="word",
        )
        self.terminal.grid(row=1, column=0, padx=20, pady=(0, 14), sticky="nsew")
        self.terminal.configure(state="disabled")
        self.terminal.bind("<Control-c>", self._copy_terminal_selection)
        self.terminal.bind("<Control-C>", self._copy_terminal_selection)

        bottom_bar = ctk.CTkFrame(parent)
        bottom_bar.grid(row=2, column=0, padx=20, pady=(0, 20), sticky="ew")
        bottom_bar.grid_columnconfigure(0, weight=1)
        bottom_bar.grid_columnconfigure(1, weight=0)
        bottom_bar.grid_columnconfigure(2, weight=0)

        self.command_entry = ctk.CTkEntry(
            bottom_bar,
            textvariable=self.command_var,
            placeholder_text="Введи команду для терминала, например: adb devices",
            height=42,
        )
        self.command_entry.grid(row=0, column=0, padx=(14, 10), pady=14, sticky="ew")
        self.command_entry.bind("<Return>", self._run_manual_command)

        terminal_version_menu = ctk.CTkOptionMenu(
            bottom_bar,
            values=["36.0.2", "30.0.5"],
            variable=self.terminal_tools_version,
            width=120,
            text_color=BUTTON_TEXT_COLOR,
            button_color="#3B8ED0",
            button_hover_color="#36719F",
        )
        terminal_version_menu.grid(row=0, column=1, padx=(0, 10), pady=14)

        ctk.CTkButton(
            bottom_bar,
            text="Выполнить",
            width=130,
            height=42,
            text_color=BUTTON_TEXT_COLOR,
            text_color_disabled=BUTTON_TEXT_COLOR_DISABLED,
            command=self._run_manual_command,
        ).grid(row=0, column=2, padx=(0, 14), pady=14)

        ctk.CTkLabel(
            parent,
            textvariable=self.status_var,
            anchor="w",
            text_color=("gray35", "gray70"),
        ).grid(row=3, column=0, padx=22, pady=(0, 18), sticky="ew")

    def _build_actions_panel(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.grid(row=0, column=0, padx=20, pady=(20, 12), sticky="ew")
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top,
            text="Быстрые действия",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            top,
            text="Профили из config-*.txt в корне программы.",
            text_color=("gray35", "gray70"),
        ).grid(row=1, column=0, pady=(4, 10), sticky="w")

        switcher = ctk.CTkFrame(top)
        switcher.grid(row=2, column=0, sticky="ew")
        switcher.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            switcher,
            text="Конфиг:",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=(12, 10), pady=12, sticky="w")

        self.config_name_menu = ctk.CTkOptionMenu(
            switcher,
            values=list(self.profiles.keys()),
            variable=self.current_profile_name,
            command=self._on_profile_changed,
            text_color=BUTTON_TEXT_COLOR,
            button_color="#3B8ED0",
            button_hover_color="#36719F",
        )
        self.config_name_menu.grid(row=0, column=1, padx=(0, 12), pady=12, sticky="ew")

        ctk.CTkButton(
            switcher,
            text="Обновить",
            width=110,
            text_color=BUTTON_TEXT_COLOR,
            text_color_disabled=BUTTON_TEXT_COLOR_DISABLED,
            command=self._reload_profiles,
        ).grid(row=0, column=2, padx=(0, 12), pady=12)

        self.actions_scroll = ctk.CTkScrollableFrame(parent, corner_radius=18)
        self.actions_scroll.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="nsew")
        self.actions_scroll.grid_columnconfigure(0, weight=1)

        self._render_profile()

    def _clear_scroll_content(self) -> None:
        if self.actions_scroll is None:
            return
        for child in self.actions_scroll.winfo_children():
            child.destroy()

    def _render_profile(self) -> None:
        if self.actions_scroll is None:
            return

        self._clear_scroll_content()
        profile = self.current_profile
        self.title(f"ADB / Fastboot Multitool - {profile.title}")

        sections = (
            ("adb", profile.adb_title, profile.adb_description),
            ("fastboot", profile.fastboot_title, profile.fastboot_description),
        )

        for row_index, (section_key, title, description) in enumerate(sections):
            commands = [item for item in profile.buttons if item.section == section_key]
            if not commands:
                continue

            frame = ctk.CTkFrame(self.actions_scroll, corner_radius=18)
            frame.grid(row=row_index, column=0, padx=4, pady=(0, 14), sticky="ew")
            frame.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                frame,
                text=title,
                font=ctk.CTkFont(size=20, weight="bold"),
            ).grid(row=0, column=0, padx=18, pady=(18, 4), sticky="w")

            ctk.CTkLabel(
                frame,
                text=description,
                text_color=("gray35", "gray70"),
                justify="left",
            ).grid(row=1, column=0, padx=18, pady=(0, 14), sticky="w")

            self._populate_button_column(frame, commands, start_row=2)

    def _populate_button_column(
        self,
        parent: ctk.CTkFrame,
        commands: list[ButtonConfig],
        start_row: int,
    ) -> None:
        for offset, command_config in enumerate(commands):
            row = start_row + offset
            ctk.CTkButton(
                parent,
                text=command_config.text,
                anchor="w",
                height=52,
                fg_color=command_config.color,
                hover_color=command_config.hover_color,
                text_color=BUTTON_TEXT_COLOR,
                text_color_disabled=BUTTON_TEXT_COLOR_DISABLED,
                command=lambda cfg=command_config: self._execute_config_command(cfg),
            ).grid(row=row, column=0, padx=18, pady=(0, 12), sticky="ew")

    def _print_welcome(self) -> None:
        loaded_profiles = ", ".join(self.profiles.keys())
        self._append_terminal(
            "ADB / Fastboot Multitool готов.\n"
            f"Рабочая папка: {BASE_DIR}\n"
            f"Загруженные конфиги: {loaded_profiles}\n"
            f"Активный конфиг: {self.current_profile.name}\n"
            "Для нового профиля просто добавь рядом новый файл config-ИМЯ.txt."
        )
        if self.profile_errors:
            self._append_terminal("Ошибки загрузки конфигов:")
            for error in self.profile_errors:
                self._append_terminal(error)

    def _on_profile_changed(self, selected_name: str) -> None:
        self.current_profile_name.set(selected_name)
        self._render_profile()
        self._append_terminal(f"Переключен конфиг: {selected_name}")
        self._set_status(f"Активный конфиг: {selected_name}")

    def _reload_profiles(self) -> None:
        profiles, errors = load_all_profiles()
        if not profiles:
            self._append_terminal("Не удалось обновить конфиги: ни один профиль не загрузился.")
            self._set_status("Ошибка обновления конфигов.")
            return

        previous_name = self.current_profile_name.get()
        self.profiles = profiles
        self.profile_errors = errors

        active_name = previous_name if previous_name in profiles else next(iter(profiles))
        self.current_profile_name.set(active_name)

        if self.config_name_menu is not None:
            self.config_name_menu.configure(values=list(profiles.keys()))
            self.config_name_menu.set(active_name)

        self._render_profile()
        self._append_terminal(f"Конфиги обновлены. Активный профиль: {active_name}")
        for error in errors:
            self._append_terminal(error)
        self._set_status(f"Конфиги обновлены: {active_name}")

    def _build_command_env(self, preferred_tools_dir: Path | None = None) -> dict[str, str]:
        env = os.environ.copy()
        tool_dirs = []
        ordered_dirs: list[Path] = []
        if preferred_tools_dir is not None:
            ordered_dirs.append(preferred_tools_dir)
        ordered_dirs.extend([PLATFORM_TOOLS_NEW, PLATFORM_TOOLS_OLD])

        for tool_dir in ordered_dirs:
            resolved = str(tool_dir.resolve())
            if resolved not in tool_dirs:
                tool_dirs.append(resolved)
        env["PATH"] = os.pathsep.join([*tool_dirs, env.get("PATH", "")])
        return env

    def _append_terminal(self, text: str) -> None:
        line = text if text.endswith("\n") else f"{text}\n"
        self.terminal.configure(state="normal")
        self.terminal.insert("end", line)
        self.terminal.see("end")
        self.terminal.configure(state="disabled")

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _run_manual_command(self, event: object | None = None) -> str | None:
        command = self.command_var.get().strip()
        if not command:
            return "break" if event else None

        self.command_var.set("")
        self._set_status("Выполняется ручная команда...")

        threading.Thread(
            target=self._run_shell_command,
            args=(command,),
            daemon=True,
        ).start()

        return "break" if event else None

    def _run_shell_command(self, command: str) -> None:
        preview = f"PS {BASE_DIR}> {command}"
        self.after(0, self._append_terminal, f"\n{preview}")
        preferred_tools_dir = self._get_terminal_tools_dir()

        if self._run_manual_platform_tool(command, preferred_tools_dir):
            return

        try:
            process = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    command,
                ],
                cwd=BASE_DIR,
                env=self._build_command_env(preferred_tools_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding=DEFAULT_ENCODING,
                errors="replace",
            )
        except OSError as exc:
            self.after(0, self._append_terminal, f"Ошибка запуска PowerShell: {exc}")
            self.after(0, self._set_status, "Ошибка запуска команды.")
            return

        self._stream_output(process, command)

    def _run_manual_platform_tool(self, command: str, tools_dir: Path) -> bool:
        try:
            parts = shlex.split(command, posix=False)
        except ValueError:
            return False

        if not parts:
            return False

        executable_name = Path(parts[0]).name.lower()
        if executable_name not in {"adb", "adb.exe", "fastboot", "fastboot.exe"}:
            return False

        if executable_name.startswith("adb"):
            executable = tools_dir / "adb.exe"
        else:
            executable = tools_dir / "fastboot.exe"

        if not executable.exists():
            self.after(0, self._append_terminal, f"Файл не найден: {executable}")
            self.after(0, self._set_status, "Не найден выбранный platform-tools.")
            return True

        preview = self._build_command_preview(executable, parts[1:])
        self._run_tool_command(executable, parts[1:], preview)
        return True

    def _get_terminal_tools_dir(self) -> Path:
        if self.terminal_tools_version.get() == "30.0.5":
            return PLATFORM_TOOLS_OLD
        return PLATFORM_TOOLS_NEW

    def _copy_terminal_selection(self, event: object | None = None) -> str:
        try:
            selected_text = self.terminal.get("sel.first", "sel.last")
        except tk.TclError:
            return "break"

        self.clipboard_clear()
        self.clipboard_append(selected_text)
        return "break"

    def _execute_config_command(self, command_config: ButtonConfig) -> None:
        if not self._ensure_device_mode_for_command(command_config):
            return

        replacements: dict[str, str] = {}

        if command_config.pick_file:
            selected_file = self._pick_image(command_config.pick_file)
            if not selected_file:
                return
            replacements["selected_file"] = selected_file

        if command_config.pick_partition:
            partition = PartitionDialog(self).show()
            if not partition:
                self._append_terminal("Выбор раздела отменен.")
                self._set_status("Команда отменена.")
                return
            replacements["partition"] = partition

        args = self._build_command_args(command_config.command, replacements)
        preview = self._build_command_preview(command_config.tool_path, args)
        self._run_tool_command(command_config.tool_path, args, preview)

    def _ensure_device_mode_for_command(self, command_config: ButtonConfig) -> bool:
        adb_exe = self._get_preferred_tool_path("adb")
        fastboot_exe = self._get_preferred_tool_path("fastboot")

        adb_visible = self._is_device_visible_in_adb(adb_exe)
        fastboot_visible = self._is_device_visible_in_fastboot(fastboot_exe)

        if not adb_visible and not fastboot_visible:
            messagebox.showerror(
                "Устройство не найдено",
                "Устройство не найдено ни в ADB, ни в Fastboot.",
                parent=self,
            )
            self._append_terminal("Устройство не найдено ни в ADB, ни в Fastboot.")
            self._set_status("Устройство не найдено.")
            return False

        if command_config.section == "fastboot" and adb_visible and not fastboot_visible:
            should_switch = messagebox.askyesno(
                "Нужен Fastboot",
                "Устройство в ADB - режиме. Перевести в fastboot?",
                parent=self,
            )
            if should_switch:
                preview = self._build_command_preview(adb_exe, ["reboot", "bootloader"])
                self._run_tool_command(adb_exe, ["reboot", "bootloader"], preview)
            else:
                self._append_terminal("Fastboot-команда отменена: устройство сейчас в ADB.")
                self._set_status("Команда отменена.")
            return False

        if command_config.section == "adb" and fastboot_visible and not adb_visible:
            should_switch = messagebox.askyesno(
                "Нужен ADB",
                "Устройство в Fastboot - режиме. Перевести в ADB?",
                parent=self,
            )
            if should_switch:
                preview = self._build_command_preview(fastboot_exe, ["reboot"])
                self._run_tool_command(fastboot_exe, ["reboot"], preview)
            else:
                self._append_terminal("ADB-команда отменена: устройство сейчас в Fastboot.")
                self._set_status("Команда отменена.")
            return False

        return True

    def _get_preferred_tool_path(self, section: str) -> Path:
        for button in self.current_profile.buttons:
            if button.section == section and button.tool_path.exists():
                return button.tool_path

        if section == "adb":
            return DEFAULT_ADB_EXE
        return DEFAULT_FASTBOOT_EXE

    def _is_device_visible_in_adb(self, adb_exe: Path) -> bool:
        lines = self._capture_tool_output(adb_exe, ["devices"])
        for line in lines:
            normalized = line.strip()
            if not normalized or normalized.startswith("List of devices attached"):
                continue
            if "\tdevice" in normalized or normalized.endswith(" device"):
                return True
        return False

    def _is_device_visible_in_fastboot(self, fastboot_exe: Path) -> bool:
        lines = self._capture_tool_output(fastboot_exe, ["devices"])
        for line in lines:
            normalized = line.strip()
            if not normalized:
                continue
            if "\tfastboot" in normalized or normalized.endswith(" fastboot"):
                return True
        return False

    def _capture_tool_output(self, executable: Path, args: list[str]) -> list[str]:
        if not executable.exists():
            return []

        try:
            completed = subprocess.run(
                [str(executable), *args],
                cwd=BASE_DIR,
                env=self._build_command_env(),
                capture_output=True,
                text=True,
                encoding=DEFAULT_ENCODING,
                errors="replace",
                timeout=8,
            )
        except (OSError, subprocess.SubprocessError):
            return []

        combined = "\n".join(
            part for part in (completed.stdout, completed.stderr) if part
        )
        return combined.splitlines()

    def _build_command_args(
        self,
        command_template: str,
        replacements: dict[str, str],
    ) -> list[str]:
        args: list[str] = []
        for token in command_template.split():
            if token == "{selected_file}":
                args.append(replacements["selected_file"])
            elif token == "{partition}":
                args.append(replacements["partition"])
            else:
                args.append(token)
        return args

    def _build_command_preview(self, executable: Path, args: list[str]) -> str:
        preview_args: list[str] = []
        for arg in args:
            preview_args.append(f'"{arg}"' if " " in arg else arg)
        return f"{executable} {' '.join(preview_args)}"

    def _run_tool_command(
        self,
        executable: Path,
        args: list[str],
        preview: str,
    ) -> None:
        self._set_status(f"Выполняется: {preview}")

        threading.Thread(
            target=self._run_tool_process,
            args=(executable, args, preview),
            daemon=True,
        ).start()

    def _run_tool_process(
        self,
        executable: Path,
        args: list[str],
        preview: str,
    ) -> None:
        if not executable.exists():
            self.after(0, self._append_terminal, f"Файл не найден: {executable}")
            self.after(0, self._set_status, "Не найден путь к инструменту.")
            return

        self.after(0, self._append_terminal, f"\n{preview}")

        try:
            process = subprocess.Popen(
                [str(executable), *args],
                cwd=BASE_DIR,
                env=self._build_command_env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding=DEFAULT_ENCODING,
                errors="replace",
            )
        except OSError as exc:
            self.after(0, self._append_terminal, f"Ошибка запуска: {exc}")
            self.after(0, self._set_status, "Ошибка запуска команды.")
            return

        self._stream_output(process, preview)

    def _stream_output(self, process: subprocess.Popen[str], task_name: str) -> None:
        if process.stdout is not None:
            for line in process.stdout:
                self.after(0, self._append_terminal, line.rstrip())

        exit_code = process.wait()
        result_line = f"[{task_name}] завершено с кодом {exit_code}"
        self.after(0, self._append_terminal, result_line)
        self.after(0, self._set_status, result_line)

    def _pick_image(self, image_kind: str) -> str:
        image_path = filedialog.askopenfilename(
            title=f"Выбери {image_kind} image",
            initialdir=BASE_DIR,
            filetypes=[("Android image", "*.img"), ("All files", "*.*")],
        )
        if not image_path:
            self._append_terminal(f"Выбор {image_kind} image отменен.")
            self._set_status("Команда отменена.")

        return image_path


def main() -> None:
    app = AndroidToolboxApp()
    app.mainloop()


if __name__ == "__main__":
    main()
