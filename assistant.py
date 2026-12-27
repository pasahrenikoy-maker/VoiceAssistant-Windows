import os
import sys
import re
import json
import time
import queue
import shutil
import tempfile
import threading
import subprocess
import urllib.parse
import webbrowser
import difflib
import wave
import audioop
import base64
import ctypes
from pathlib import Path
from datetime import datetime

import psutil
import pystray
from PIL import Image, ImageDraw

import customtkinter as ctk
from tkinter import filedialog, messagebox
import sounddevice as sd
from vosk import Model, KaldiRecognizer
import pyttsx3
import pyautogui
from openai import OpenAI

APP_TITLE = "Голосовой помощник"
MODEL_REL = Path("models") / "vosk-model-small-ru-0.22"
APPDATA_DIR = Path(os.getenv("APPDATA", str(Path.home()))) / "VoiceAssistant"
VOICE_DIR = APPDATA_DIR / "voices"
CONFIG_FILE = APPDATA_DIR / "settings.json"

BG = "#0A0F1E"
SIDEBAR = "#0E1629"
PANEL = "#141F35"
PANEL_ALT = "#1A2944"
ACCENT = "#7968FF"
ACCENT_HOVER = "#9185FF"
CYAN = "#4DD8E8"
TEXT = "#F4F6FF"
MUTED = "#93A2BF"
GREEN = "#42D6A4"
RED = "#FF6B7A"

APP_ALIASES = {
    "блокнот": "notepad.exe", "калькулятор": "calc.exe", "проводник": "explorer.exe",
    "диспетчер задач": "taskmgr.exe", "paint": "mspaint.exe", "паинт": "mspaint.exe",
    "командная строка": "cmd.exe", "терминал": "wt.exe", "powershell": "powershell.exe",
    "панель управления": "control.exe", "параметры": "ms-settings:", "настройки": "ms-settings:",
    "хром": "chrome.exe", "гугл хром": "chrome.exe", "браузер": "msedge.exe",
    "edge": "msedge.exe", "телеграм": "Telegram.exe", "дискорд": "Discord.exe",
    "стим": "steam.exe", "steam": "steam.exe", "word": "winword.exe",
    "ворд": "winword.exe", "excel": "excel.exe", "эксель": "excel.exe",
    "powerpoint": "powerpnt.exe", "пауэрпоинт": "powerpnt.exe", "obs": "obs64.exe",
    "spotify": "Spotify.exe", "спотифай": "Spotify.exe", "visual studio code": "Code.exe",
    "видео": "mswindowsvideoeditor:"
}
SITE_ALIASES = {
    "ютуб": "https://youtube.com", "youtube": "https://youtube.com", "гугл": "https://google.com",
    "google": "https://google.com", "яндекс": "https://ya.ru", "вк": "https://vk.com",
    "вконтакте": "https://vk.com", "тикток": "https://tiktok.com", "тик ток": "https://tiktok.com",
    "чат гпт": "https://chatgpt.com", "chatgpt": "https://chatgpt.com", "гитхаб": "https://github.com",
    "github": "https://github.com", "почта": "https://mail.google.com", "gmail": "https://mail.google.com",
    "роблокс": "https://roblox.com", "дискорд веб": "https://discord.com/app",
    "ватсап": "https://web.whatsapp.com", "википедия": "https://ru.wikipedia.org"
}
FOLDER_ALIASES = {
    "загрузки": Path.home() / "Downloads", "загрузку": Path.home() / "Downloads",
    "документы": Path.home() / "Documents", "рабочий стол": Path.home() / "Desktop",
    "фотографии": Path.home() / "Pictures", "изображения": Path.home() / "Pictures",
    "музыку": Path.home() / "Music", "видео папку": Path.home() / "Videos"
}
KEY_ALIASES = {
    "энтер": "enter", "ввод": "enter", "пробел": "space", "эскейп": "esc", "escape": "esc",
    "таб": "tab", "табуляция": "tab", "удалить": "delete", "бекспейс": "backspace",
    "стрелка вверх": "up", "стрелка вниз": "down", "стрелка влево": "left", "стрелка вправо": "right",
    "виндовс": "win", "вин": "win", "контрол": "ctrl", "контрл": "ctrl", "шифт": "shift",
    "альт": "alt", "альт ф4": "alt+f4", "ф1": "f1", "ф2": "f2", "ф5": "f5",
    "ф11": "f11", "ф12": "f12", "скриншот": "printscreen"
}


def resource_path(relative_path):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative_path


def ensure_dirs():
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    VOICE_DIR.mkdir(parents=True, exist_ok=True)


def normalize(text):
    return re.sub(r"\s+", " ", text.lower().strip(" .,!?;:\t\n"))


def dpapi_encrypt_secret(value):
    """Encrypt a secret for the current Windows user with DPAPI."""
    if os.name != "nt":
        raise RuntimeError("Защищённое хранение ключа доступно только в Windows.")
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_byte))]
    raw = value.encode("utf-8")
    source = ctypes.create_string_buffer(raw)
    in_blob = DATA_BLOB(len(raw), ctypes.cast(source, ctypes.POINTER(ctypes.c_byte)))
    out_blob = DATA_BLOB()
    crypt32 = ctypes.WinDLL("Crypt32.dll")
    kernel32 = ctypes.WinDLL("Kernel32.dll")
    crypt32.CryptProtectData.argtypes = [ctypes.POINTER(DATA_BLOB), ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(DATA_BLOB)]
    crypt32.CryptProtectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "JARVIS OpenAI API key", None, None, None, 1, ctypes.byref(out_blob)):
        raise ctypes.WinError()
    try:
        encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return base64.urlsafe_b64encode(encrypted).decode("ascii")
    finally:
        kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


def dpapi_decrypt_secret(value):
    """Decrypt a DPAPI-protected secret for the current Windows user."""
    if os.name != "nt":
        raise RuntimeError("Расшифровка ключа доступна только в Windows.")
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_byte))]
    raw = base64.urlsafe_b64decode(value.encode("ascii"))
    source = ctypes.create_string_buffer(raw)
    in_blob = DATA_BLOB(len(raw), ctypes.cast(source, ctypes.POINTER(ctypes.c_byte)))
    out_blob = DATA_BLOB()
    crypt32 = ctypes.WinDLL("Crypt32.dll")
    kernel32 = ctypes.WinDLL("Kernel32.dll")
    crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(DATA_BLOB), ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(DATA_BLOB)]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 1, ctypes.byref(out_blob)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8")
    finally:
        kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


class VoiceAssistantApp:
    def __init__(self):
        ensure_dirs()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.root = ctk.CTk()
        self.root.title(APP_TITLE)
        self.root.geometry("1180x760")
        self.root.minsize(980, 650)
        self.root.configure(fg_color=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.minimize_to_tray)
        self.root.bind("<Unmap>", self._on_minimize)

        self.events = queue.Queue()
        self.audio_queue = queue.Queue(maxsize=80)
        self.model = None
        self.listening = False
        self.selected_device_index = None
        self.input_devices = {}
        self.piper_voices = {}
        self.piper_cache = {}
        self.piper_lock = threading.Lock()
        self.tts_lock = threading.Lock()
        self.pending_action = None
        self.confirmation_timer = None
        self.windows_voices = []
        self.page_buttons = {}
        self.pages = {}
        self.history_lines = []
        self.history_items = []
        self.active_timers = []
        self.tray_icon = None
        self.tray_thread = None
        self._tray_ready = False
        self._orb_phase = 0
        self._is_exiting = False
        self.speaking = False
        self.ai_busy = False
        self.ai_context = []
        self.ai_pending_phrases = []
        self.openai_backoff_until = 0.0

        self.cfg = {
            "assistant_name": "JARVIS", "wake": "джарвис", "rate": 165, "volume": 0.9,
            "voice_mode": "Piper: ru_RU-dmitri-medium", "windows_voice_id": "", "piper_voice": "ru_RU-dmitri-medium",
            "microphone": "По умолчанию", "vpn_profile": "", "games_folder": str(Path.home() / "Games"),
            "openai_model": "gpt-6.3-astra", "openai_base_url": "", "openai_api_key_dpapi": ""
        }
        try:
            if CONFIG_FILE.exists():
                self.cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
        if self.cfg.get("voice_mode") == "Windows (по умолчанию)" and not self.cfg.get("piper_voice"):
            self.cfg["voice_mode"] = "Piper: ru_RU-dmitri-medium"
            self.cfg["piper_voice"] = "ru_RU-dmitri-medium"

        self.assistant_name = ctk.StringVar(value=self.cfg.get("assistant_name", "JARVIS"))
        self.wake_phrase = ctk.StringVar(value=self.cfg.get("wake", "джарвис"))
        self.mic_var = ctk.StringVar(value=self.cfg.get("microphone", "По умолчанию"))
        self.voice_var = ctk.StringVar(value=self.cfg.get("voice_mode", "Piper: ru_RU-dmitri-medium"))
        self.rate_var = ctk.DoubleVar(value=float(self.cfg.get("rate", 180)))
        self.volume_var = ctk.DoubleVar(value=float(self.cfg.get("volume", 0.9)))
        self.mic_gain_var = ctk.DoubleVar(value=float(self.cfg.get("mic_gain", 1.6)))
        self.vpn_profile_var = ctk.StringVar(value=self.cfg.get("vpn_profile", ""))
        self.games_folder_var = ctk.StringVar(value=self.cfg.get("games_folder", str(Path.home() / "Games")))
        self.command_var = ctk.StringVar()
        self.openai_key_var = ctk.StringVar(value="")
        self.openai_model_var = ctk.StringVar(value=self.cfg.get("openai_model", "gpt-6.3-astra"))
        self.openai_base_url_var = ctk.StringVar(value=self.cfg.get("openai_base_url", ""))
        self.status_var = ctk.StringVar(value="Загружаю речевую модель…")

        self._build_layout()
        self._refresh_voice_files()
        self._refresh_microphones()
        self._show_page("Главная")
        self.root.after(120, self._poll_events)
        self.root.after(180, self._animate_orb)
        self.root.after(1200, self._refresh_system_metrics)
        self._start_tray()
        threading.Thread(target=self._load_resources, daemon=True).start()
        threading.Thread(target=self._ensure_jarvis_voice, daemon=True).start()

    # ------------------------------ UI ------------------------------
    def _build_layout(self):
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        self.sidebar = ctk.CTkFrame(self.root, width=228, corner_radius=0, fg_color=SIDEBAR)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        logo = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo.pack(fill="x", padx=22, pady=(28, 32))
        ctk.CTkLabel(logo, text="◈", font=ctk.CTkFont(size=34, weight="bold"), text_color=ACCENT).pack(side="left", padx=(0, 10))
        logo_text = ctk.CTkFrame(logo, fg_color="transparent")
        logo_text.pack(side="left")
        ctk.CTkLabel(logo_text, text="JARVIS", font=ctk.CTkFont(size=20, weight="bold"), text_color=TEXT).pack(anchor="w")
        ctk.CTkLabel(logo_text, text="VOICE ASSISTANT", font=ctk.CTkFont(size=9, weight="bold"), text_color=MUTED).pack(anchor="w")

        ctk.CTkLabel(self.sidebar, text="РАБОЧЕЕ ПРОСТРАНСТВО", font=ctk.CTkFont(size=9, weight="bold"), text_color="#657491").pack(anchor="w", padx=22, pady=(0, 10))
        for name, glyph in [("Главная", "⌂"), ("Команды", "⌘"), ("Голоса", "♫"), ("Настройки", "⚙")]:
            btn = ctk.CTkButton(self.sidebar, text=f"{glyph}     {name}", anchor="w", height=46, corner_radius=12,
                                fg_color="transparent", hover_color=PANEL_ALT, text_color=MUTED,
                                font=ctk.CTkFont(size=13, weight="bold"), command=lambda n=name: self._show_page(n))
            btn.pack(fill="x", padx=14, pady=4)
            self.page_buttons[name] = btn

        spacer = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        spacer.pack(fill="both", expand=True)
        side_card = ctk.CTkFrame(self.sidebar, fg_color=PANEL, corner_radius=16)
        side_card.pack(fill="x", padx=14, pady=18)
        ctk.CTkLabel(side_card, text="ЛОКАЛЬНЫЙ РЕЖИМ", font=ctk.CTkFont(size=9, weight="bold"), text_color=GREEN).pack(anchor="w", padx=14, pady=(14, 4))
        ctk.CTkLabel(side_card, text="Распознавание речи\nработает на компьютере", justify="left", font=ctk.CTkFont(size=11), text_color=MUTED).pack(anchor="w", padx=14, pady=(0, 14))

        self.content = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.content.grid_rowconfigure(1, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self.header = ctk.CTkFrame(self.content, fg_color="transparent")
        self.header.grid(row=0, column=0, sticky="ew", padx=30, pady=(24, 12))
        self.header.grid_columnconfigure(0, weight=1)
        self.page_title = ctk.CTkLabel(self.header, text="Главная", font=ctk.CTkFont(size=26, weight="bold"), text_color=TEXT)
        self.page_title.grid(row=0, column=0, sticky="w")
        self.status_pill = ctk.CTkLabel(self.header, textvariable=self.status_var, corner_radius=20, fg_color=PANEL,
                                        text_color=MUTED, font=ctk.CTkFont(size=11, weight="bold"), padx=16, pady=9)
        self.status_pill.grid(row=0, column=1, sticky="e")

        self.page_host = ctk.CTkFrame(self.content, fg_color="transparent")
        self.page_host.grid(row=1, column=0, sticky="nsew", padx=30, pady=(4, 28))
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.grid_columnconfigure(0, weight=1)
        self._build_home()
        self._build_commands()
        self._build_voices()
        self._build_settings()

    def _new_page(self, name):
        frame = ctk.CTkFrame(self.page_host, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_remove()
        self.pages[name] = frame
        return frame

    def _show_page(self, name):
        for frame in self.pages.values():
            frame.grid_remove()
        self.pages[name].grid()
        self.page_title.configure(text=name)
        for page, btn in self.page_buttons.items():
            selected = page == name
            btn.configure(fg_color=PANEL_ALT if selected else "transparent", text_color=TEXT if selected else MUTED)

    def _build_home(self):
        page = self._new_page("Главная")
        page.grid_columnconfigure((0, 1), weight=1)
        page.grid_rowconfigure(1, weight=1)

        hero = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=24)
        hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 18))
        hero.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(hero, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=28, pady=26)
        ctk.CTkLabel(left, text="ВАШ ПЕРСОНАЛЬНЫЙ ПОМОЩНИК", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w")
        ctk.CTkLabel(left, text="Всё под контролем.", font=ctk.CTkFont(size=28, weight="bold"), text_color=TEXT).pack(anchor="w", pady=(8, 4))
        ctk.CTkLabel(left, text="Открывайте приложения, чаты и управляйте Windows голосом.", font=ctk.CTkFont(size=12), text_color=MUTED).pack(anchor="w")
        self.listen_button = ctk.CTkButton(left, text="▶   Начать слушать", height=46, width=210, corner_radius=13,
                                           fg_color=ACCENT, hover_color=ACCENT_HOVER, font=ctk.CTkFont(size=13, weight="bold"),
                                           command=self.toggle_listening)
        self.listen_button.pack(anchor="w", pady=(20, 0))
        orb = ctk.CTkFrame(hero, width=150, height=150, corner_radius=75, fg_color="#202B4A", border_width=2, border_color="#5147A9")
        orb.grid(row=0, column=1, padx=42, pady=22)
        orb.grid_propagate(False)
        self.orb = orb
        self.orb_label = ctk.CTkLabel(orb, text="◉", font=ctk.CTkFont(size=68), text_color=ACCENT)
        self.orb_label.place(relx=0.5, rely=0.48, anchor="center")
        self.metrics_label = ctk.CTkLabel(hero, text="CPU  —   RAM  —", font=ctk.CTkFont(size=10, weight="bold"), text_color=MUTED)
        self.metrics_label.grid(row=1, column=0, columnspan=2, sticky="e", padx=24, pady=(0, 12))

        quick = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=20)
        quick.grid(row=1, column=0, sticky="nsew", padx=(0, 9))
        ctk.CTkLabel(quick, text="БЫСТРЫЕ КОМАНДЫ", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED).pack(anchor="w", padx=20, pady=(18, 12))
        examples = ["Открой YouTube", "Открой калькулятор", "Открой чат с @username в Telegram", "Напиши Привет!", "Включи VPN"]
        for item in examples:
            row = ctk.CTkFrame(quick, fg_color=PANEL_ALT, corner_radius=11)
            row.pack(fill="x", padx=16, pady=5)
            ctk.CTkLabel(row, text="›", text_color=CYAN, font=ctk.CTkFont(size=18, weight="bold")).pack(side="left", padx=(12, 8))
            ctk.CTkLabel(row, text=item, text_color=TEXT, font=ctk.CTkFont(size=12)).pack(side="left", pady=10)
            ctk.CTkButton(row, text="Запустить", width=76, height=28, corner_radius=8, fg_color="#303D5B", hover_color="#405174",
                          font=ctk.CTkFont(size=10), command=lambda x=item: self.run_typed_command(x)).pack(side="right", padx=8)

        activity = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=20)
        activity.grid(row=1, column=1, sticky="nsew", padx=(9, 0))
        ctk.CTkLabel(activity, text="АКТИВНОСТЬ", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED).pack(anchor="w", padx=20, pady=(18, 10))
        self.history_box = ctk.CTkScrollableFrame(activity, fg_color="#10192C", corner_radius=12)
        self.history_box.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self._log("Готов к работе. Включите микрофон или введите команду вручную.")

        command_bar = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=16)
        command_bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(16, 0))
        command_bar.grid_columnconfigure(0, weight=1)
        self.command_entry = ctk.CTkEntry(command_bar, textvariable=self.command_var, height=44, corner_radius=12,
                                          placeholder_text="Введите команду, например: открой браузер", border_width=0,
                                          fg_color=PANEL_ALT, text_color=TEXT)
        self.command_entry.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=10)
        self.command_entry.bind("<Return>", lambda _e: self.run_typed_command())
        ctk.CTkButton(command_bar, text="Выполнить", height=42, width=120, corner_radius=11, command=self.run_typed_command).grid(row=0, column=1, padx=(0, 12), pady=10)

    def _build_commands(self):
        page = self._new_page("Команды")
        page.grid_columnconfigure((0, 1), weight=1)
        page.grid_rowconfigure((0, 1, 2), weight=1)
        groups = [
            ("Программы и сайты", ["Открой блокнот", "Запусти Discord", "Открой сайт youtube.com", "Открой GitHub", "Найди в интернете новости"]),
            ("Окна и клавиатура", ["Сверни все окна", "Переключи окно", "Закрой окно", "Нажми Ctrl Shift Esc", "Обнови страницу", "Открой новую вкладку"]),
            ("Текст и файлы", ["Напиши Привет, как дела?", "Открой папку загрузки", "Открой документы", "Сделай скриншот"]),
            ("Система и медиа", ["Громче", "Тише", "Выключи звук", "Следующий трек", "Пауза", "Статус системы", "Заблокируй компьютер", "Спящий режим"]),
            ("Таймеры и режимы", ["Поставь таймер на 10 минут", "Напомни через полчаса", "Игровой режим", "Рабочий режим"])
        ]
        for idx, (title, items) in enumerate(groups):
            card = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
            card.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=7, pady=7)
            ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=15, weight="bold"), text_color=TEXT).pack(anchor="w", padx=18, pady=(16, 10))
            for command in items:
                ctk.CTkButton(card, text=command, anchor="w", height=34, corner_radius=9, fg_color=PANEL_ALT,
                              hover_color="#2B3C5E", text_color=MUTED, font=ctk.CTkFont(size=11),
                              command=lambda x=command: self.run_typed_command(x)).pack(fill="x", padx=14, pady=3)

    def _build_voices(self):
        page = self._new_page("Голоса")
        page.grid_columnconfigure(0, weight=1)
        card = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=20)
        card.pack(fill="x", pady=(0, 16))
        ctk.CTkLabel(card, text="ГОЛОСОВОЙ ДВИЖОК", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=22, pady=(20, 6))
        ctk.CTkLabel(card, text="Выберите голос для ответов ассистента", font=ctk.CTkFont(size=19, weight="bold"), text_color=TEXT).pack(anchor="w", padx=22)
        self.voice_option = ctk.CTkOptionMenu(card, variable=self.voice_var, values=["Windows (системный)"], width=360,
                                              height=42, fg_color=PANEL_ALT, button_color=ACCENT, button_hover_color=ACCENT_HOVER)
        self.voice_option.pack(anchor="w", padx=22, pady=(16, 12))
        btnrow = ctk.CTkFrame(card, fg_color="transparent")
        btnrow.pack(anchor="w", padx=22, pady=(0, 20))
        ctk.CTkButton(btnrow, text="▶  Проверить голос", command=self.preview_voice, height=40, corner_radius=10).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btnrow, text="＋  Импортировать свой голос", command=self.import_voice, height=40, corner_radius=10,
                      fg_color="#2B3C5E", hover_color="#3C527C").pack(side="left", padx=8)
        ctk.CTkButton(btnrow, text="Скачать голоса", command=lambda: webbrowser.open("https://huggingface.co/rhasspy/piper-voices"),
                      height=40, corner_radius=10, fg_color="#2B3C5E", hover_color="#3C527C").pack(side="left", padx=8)

        info = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=20)
        info.pack(fill="both", expand=True)
        ctk.CTkLabel(info, text="МОИ ГОЛОСА", font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED).pack(anchor="w", padx=22, pady=(18, 8))
        self.voice_list = ctk.CTkTextbox(info, fg_color="#10192C", text_color=TEXT, corner_radius=12, font=ctk.CTkFont(size=11))
        self.voice_list.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        self.voice_list.insert("end", "Поддерживаются голосовые модели Piper: файл .onnx и соседний файл .onnx.json.\n")
        self.voice_list.configure(state="disabled")

    def _build_settings(self):
        page = self._new_page("Настройки")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0)
        scroll.grid(row=0, column=0, sticky="nsew")
        page = scroll
        page.grid_columnconfigure((0, 1), weight=1)
        identity = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
        identity.grid(row=0, column=0, sticky="nsew", padx=7, pady=7)
        ctk.CTkLabel(identity, text="ПЕРСОНАЛИЗАЦИЯ", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=20, pady=(18, 10))
        ctk.CTkLabel(identity, text="Имя ассистента", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        ctk.CTkEntry(identity, textvariable=self.assistant_name, height=40, fg_color=PANEL_ALT, border_width=0).pack(fill="x", padx=20, pady=(5, 14))
        ctk.CTkLabel(identity, text="Фраза активации (можно пусто)", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        ctk.CTkEntry(identity, textvariable=self.wake_phrase, height=40, fg_color=PANEL_ALT, border_width=0).pack(fill="x", padx=20, pady=(5, 14))
        ctk.CTkLabel(identity, text="Микрофон", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        microw = ctk.CTkFrame(identity, fg_color="transparent")
        microw.pack(fill="x", padx=20, pady=(5, 16))
        self.mic_option = ctk.CTkOptionMenu(microw, variable=self.mic_var, values=["По умолчанию"], height=40,
                                            fg_color=PANEL_ALT, button_color=ACCENT, button_hover_color=ACCENT_HOVER)
        self.mic_option.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(microw, text="↻", width=42, height=40, command=self._refresh_microphones).pack(side="left", padx=(8, 0))
        self.mic_gain_label = ctk.CTkLabel(identity, text=f"Усиление микрофона: {self.mic_gain_var.get():.1f}×", text_color=MUTED)
        self.mic_gain_label.pack(anchor="w", padx=20)
        ctk.CTkSlider(identity, from_=1.0, to=3.0, number_of_steps=20, variable=self.mic_gain_var,
                      command=self._update_mic_gain_label, progress_color=ACCENT, button_color=ACCENT,
                      button_hover_color=ACCENT_HOVER).pack(fill="x", padx=20, pady=(8, 18))

        speech = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
        speech.grid(row=0, column=1, sticky="nsew", padx=7, pady=7)
        ctk.CTkLabel(speech, text="ПАРАМЕТРЫ РЕЧИ", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=20, pady=(18, 12))
        self.rate_label = ctk.CTkLabel(speech, text=f"Скорость: {int(self.rate_var.get())}", text_color=MUTED)
        self.rate_label.pack(anchor="w", padx=20)
        ctk.CTkSlider(speech, from_=100, to=260, variable=self.rate_var, command=self._update_rate_label,
                      progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER).pack(fill="x", padx=20, pady=(8, 20))
        self.volume_label = ctk.CTkLabel(speech, text=f"Громкость: {int(self.volume_var.get()*100)}%", text_color=MUTED)
        self.volume_label.pack(anchor="w", padx=20)
        ctk.CTkSlider(speech, from_=0.1, to=1.0, variable=self.volume_var, command=self._update_volume_label,
                      progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOVER).pack(fill="x", padx=20, pady=(8, 20))
        ctk.CTkButton(speech, text="Сохранить настройки", height=42, command=self.save_settings).pack(anchor="w", padx=20, pady=(0, 20))

        vpn = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
        vpn.grid(row=1, column=0, columnspan=2, sticky="ew", padx=7, pady=7)
        ctk.CTkLabel(vpn, text="ПРОФИЛЬ VPN WINDOWS", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=20, pady=(13, 5))
        ctk.CTkLabel(vpn, text="Укажите точное имя заранее созданного VPN-подключения Windows.", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        vpnrow = ctk.CTkFrame(vpn, fg_color="transparent")
        vpnrow.pack(fill="x", padx=20, pady=(7, 13))
        ctk.CTkEntry(vpnrow, textvariable=self.vpn_profile_var, height=40, fg_color=PANEL_ALT, border_width=0, placeholder_text="Например: My VPN").pack(side="left", fill="x", expand=True)
        ctk.CTkButton(vpnrow, text="Сохранить", height=40, command=self.save_settings).pack(side="left", padx=(8, 0))

        games = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
        games.grid(row=2, column=0, columnspan=2, sticky="ew", padx=7, pady=7)
        ctk.CTkLabel(games, text="ПАПКА ИГР И СЦЕНАРИИ", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=20, pady=(14, 5))
        ctk.CTkLabel(games, text="Путь к папке с играми или лаунчером для игрового режима.", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        games_row = ctk.CTkFrame(games, fg_color="transparent")
        games_row.pack(fill="x", padx=20, pady=(7, 13))
        ctk.CTkEntry(games_row, textvariable=self.games_folder_var, height=40, fg_color=PANEL_ALT, border_width=0).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(games_row, text="Обзор", width=90, height=40, command=self._choose_games_folder).pack(side="left", padx=(8, 0))

        ai = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
        ai.grid(row=3, column=0, columnspan=2, sticky="ew", padx=7, pady=7)
        ctk.CTkLabel(ai, text="УМНОЕ ПОНИМАНИЕ РЕЧИ · OPENAI-СОВМЕСТИМЫЙ API", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=20, pady=(15, 5))
        ctk.CTkLabel(ai, text="Нейросеть понимает свободные фразы и переводит их в безопасные команды Windows. Можно использовать OpenAI или совместимый сторонний API. Для стороннего сервера голос распознаётся локально через Vosk.", text_color=MUTED, justify="left", wraplength=760, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20, pady=(0, 10))
        ctk.CTkLabel(ai, text="Адрес API (оставь пустым для OpenAI)", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        self.openai_base_url_entry = ctk.CTkEntry(ai, textvariable=self.openai_base_url_var, height=38, fg_color=PANEL_ALT, border_width=0, placeholder_text="https://s2api.top/v1")
        self.openai_base_url_entry.pack(fill="x", padx=20, pady=(5, 10))
        ctk.CTkLabel(ai, text="Модель понимания команд", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        self.openai_model_option = ctk.CTkOptionMenu(ai, variable=self.openai_model_var, values=["gpt-6.2-sol", "gpt-6.3-astra"], height=38, fg_color=PANEL_ALT, button_color=ACCENT, button_hover_color=ACCENT_HOVER)
        self.openai_model_option.pack(fill="x", padx=20, pady=(5, 10))
        ctk.CTkLabel(ai, text="API-ключ (хранится зашифрованным средствами Windows)", text_color=MUTED, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20)
        airow = ctk.CTkFrame(ai, fg_color="transparent")
        airow.pack(fill="x", padx=20, pady=(5, 14))
        self.openai_key_entry = ctk.CTkEntry(airow, textvariable=self.openai_key_var, height=40, show="•", fg_color=PANEL_ALT, border_width=0, placeholder_text="Вставь API-ключ (можно кнопкой справа)")
        self.openai_key_entry.pack(side="left", fill="x", expand=True)
        self.openai_key_entry.bind("<Control-v>", self._paste_api_key_from_clipboard)
        self.openai_key_entry.bind("<Control-V>", self._paste_api_key_from_clipboard)
        self.openai_key_entry.bind("<Shift-Insert>", self._paste_api_key_from_clipboard)
        ctk.CTkButton(airow, text="Вставить", width=82, height=40, command=self._paste_api_key_from_clipboard).pack(side="left", padx=(8, 0))
        ctk.CTkButton(airow, text="Сохранить и проверить", height=40, command=self._save_openai_settings).pack(side="left", padx=(8, 0))

        note = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=18)
        note.grid(row=4, column=0, columnspan=2, sticky="ew", padx=7, pady=7)
        ctk.CTkLabel(note, text="ПОДСКАЗКА", font=ctk.CTkFont(size=10, weight="bold"), text_color=CYAN).pack(anchor="w", padx=20, pady=(14, 4))
        ctk.CTkLabel(note, text="Говорите «открой [программа]», «открой чат с @username в Telegram», «напиши [текст]», «включи VPN».\n"
                               "Ассистент озвучивает только успешное открытие приложения фразой «Сделал». Отправка сообщений требует отдельного подтверждения.",
                     text_color=MUTED, justify="left", font=ctk.CTkFont(size=11)).pack(anchor="w", padx=20, pady=(0, 16))

    def _ensure_jarvis_voice(self):
        """Download the default Russian Piper model on first launch."""
        name = "ru_RU-dmitri-medium"
        model = VOICE_DIR / f"{name}.onnx"
        config = Path(str(model) + ".json")
        if model.exists() and config.exists():
            self.events.put(("jarvis_voice_ready", str(model)))
            return
        try:
            ensure_dirs()
            import urllib.request
            root = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/dmitri/medium/"
            for filename in (model.name, config.name):
                target = VOICE_DIR / filename
                if not target.exists():
                    self.events.put(("log", f"Загружаю русский голос JARVIS: {filename}"))
                    req = urllib.request.Request(root + filename, headers={"User-Agent": "VoiceAssistant/1.0"})
                    with urllib.request.urlopen(req, timeout=90) as response, open(target, "wb") as out:
                        shutil.copyfileobj(response, out)
            self.events.put(("jarvis_voice_ready", str(model)))
        except Exception as exc:
            for partial in (model, config):
                try:
                    if partial.exists() and partial.stat().st_size < 1024:
                        partial.unlink()
                except OSError:
                    pass
            self.events.put(("log", f"Не удалось загрузить голос JARVIS: {exc}. Его можно импортировать вручную."))

    # --------------------------- resources ---------------------------
    def _load_resources(self):
        try:
            model_path = resource_path(MODEL_REL)
            if not model_path.is_dir():
                raise FileNotFoundError("Встроенная модель распознавания не найдена. Пересоберите EXE вместе с папкой модели.")
            self.model = Model(str(model_path))
            self.events.put(("status", "Модель готова · микрофон выключен"))
            self.events.put(("log", "Речевая модель загружена."))
        except Exception as exc:
            self.events.put(("error", f"Не удалось загрузить модель речи: {exc}"))
        threading.Thread(target=self._load_windows_voices, daemon=True).start()

    def _load_windows_voices(self):
        try:
            engine = pyttsx3.init()
            voices = engine.getProperty("voices") or []
            data = [(v.id, v.name) for v in voices]
            engine.stop()
            self.events.put(("windows_voices", data))
        except Exception as exc:
            self.events.put(("log", f"Системные голоса Windows недоступны: {exc}"))

    def _refresh_voice_files(self):
        self.piper_voices = {}
        for model in VOICE_DIR.glob("*.onnx"):
            cfg = Path(str(model) + ".json")
            if cfg.exists():
                self.piper_voices[model.stem] = model
        options = self._voice_options()
        if hasattr(self, "voice_option"):
            self.voice_option.configure(values=options)
        selected = self.cfg.get("voice_mode", "Piper: ru_RU-dmitri-medium")
        if selected not in options:
            selected = "Windows (по умолчанию)"
        self.voice_var.set(selected)
        if hasattr(self, "voice_list"):
            self.voice_list.configure(state="normal")
            self.voice_list.delete("1.0", "end")
            if self.piper_voices:
                for name, model in sorted(self.piper_voices.items()):
                    self.voice_list.insert("end", f"✓ {name}\n  {model.name}\n  Конфигурация: {model.name}.json\n\n")
            else:
                self.voice_list.insert("end", "Пока нет импортированных голосов Piper.\n\nВыберите «Импортировать свой голос» и укажите файл .onnx.\n")
            self.voice_list.configure(state="disabled")

    def _voice_options(self):
        windows = [f"Windows: {name}" for _voice_id, name in getattr(self, "windows_voices", [])]
        return ["Windows (по умолчанию)"] + windows + [f"Piper: {name}" for name in sorted(self.piper_voices)]

    def _refresh_microphones(self):
        try:
            self.input_devices = {}
            for index, device in enumerate(sd.query_devices()):
                if int(device.get("max_input_channels", 0)) > 0:
                    label = f"{device['name']}  ·  #{index}"
                    self.input_devices[label] = index
            options = ["По умолчанию"] + list(self.input_devices.keys())
            if hasattr(self, "mic_option"):
                self.mic_option.configure(values=options)
            if self.mic_var.get() not in options:
                self.mic_var.set("По умолчанию")
            self._log(f"Доступно микрофонов: {len(self.input_devices)}")
        except Exception as exc:
            self._log(f"Не удалось получить список микрофонов: {exc}")

    # ---------------------------- voices ----------------------------
    def import_voice(self):
        source = filedialog.askopenfilename(title="Выберите модель голоса Piper", filetypes=[("Piper voice model", "*.onnx")])
        if not source:
            return
        source = Path(source)
        config = Path(str(source) + ".json")
        if not config.exists():
            messagebox.showerror("Не найден конфиг", "Рядом с моделью должен находиться файл:\n" + config.name)
            return
        try:
            ensure_dirs()
            dest_model = VOICE_DIR / source.name
            dest_config = Path(str(dest_model) + ".json")
            shutil.copy2(source, dest_model)
            shutil.copy2(config, dest_config)
            self.cfg["voice_mode"] = f"Piper: {source.stem}"
            self.cfg["piper_voice"] = source.stem
            self.voice_var.set(self.cfg["voice_mode"])
            self._refresh_voice_files()
            self.voice_var.set(self.cfg["voice_mode"])
            self.save_settings(silent=True)
            self._log(f"Импортирован голос: {source.stem}")
            messagebox.showinfo("Голос добавлен", f"Голос «{source.stem}» добавлен. Нажмите «Проверить голос».")
        except Exception as exc:
            messagebox.showerror("Ошибка импорта", str(exc))

    def preview_voice(self):
        self.save_settings(silent=True)
        args = ("Здравствуйте. Я ваш персональный помощник. Система готова к работе.", self.voice_var.get(),
                int(self.rate_var.get()), float(self.volume_var.get()), self.cfg.get("windows_voice_id", ""))
        threading.Thread(target=self._speak_worker, args=args, daemon=True).start()

    # -------------------------- settings ---------------------------
    def _update_rate_label(self, value):
        self.rate_label.configure(text=f"Скорость: {int(float(value))}")

    def _update_volume_label(self, value):
        self.volume_label.configure(text=f"Громкость: {int(float(value)*100)}%")

    def _update_mic_gain_label(self, value):
        self.mic_gain_label.configure(text=f"Усиление микрофона: {float(value):.1f}×")

    def save_settings(self, silent=False):
        self.cfg.update({
            "assistant_name": self.assistant_name.get().strip() or "Ассистент",
            "wake": normalize(self.wake_phrase.get()),
            "rate": int(self.rate_var.get()),
            "volume": float(self.volume_var.get()),
            "voice_mode": self.voice_var.get(),
            "microphone": self.mic_var.get(),
            "vpn_profile": self.vpn_profile_var.get().strip(),
            "mic_gain": float(self.mic_gain_var.get()),
            "games_folder": self.games_folder_var.get().strip(),
            "openai_model": self.openai_model_var.get() if hasattr(self, "openai_model_var") else self.cfg.get("openai_model", "gpt-6.3-astra"),
            "openai_base_url": self.openai_base_url_var.get().strip().rstrip("/") if hasattr(self, "openai_base_url_var") else self.cfg.get("openai_base_url", "")
        })
        if self.cfg["voice_mode"].startswith("Piper: "):
            self.cfg["piper_voice"] = self.cfg["voice_mode"].split(": ", 1)[1]
        if not self.cfg["voice_mode"].startswith("Piper: "):
            self.cfg["piper_voice"] = ""
        if hasattr(self, "windows_voice_map"):
            selected_system_voice = self.cfg["voice_mode"].replace("Windows: ", "", 1) if self.cfg["voice_mode"].startswith("Windows: ") else ""
            self.cfg["windows_voice_id"] = self.windows_voice_map.get(selected_system_voice, "")
        try:
            ensure_dirs()
            CONFIG_FILE.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            if not silent:
                self._log("Настройки сохранены.")
        except Exception as exc:
            messagebox.showerror("Ошибка сохранения", str(exc))

    # ------------------------- microphone --------------------------
    def toggle_listening(self):
        if self.listening:
            self.listening = False
            self.listen_button.configure(text="▶   Начать слушать", fg_color=ACCENT)
            self._set_status("Микрофон выключен", MUTED)
            return
        if self.model is None:
            messagebox.showwarning("Подождите", "Речевая модель ещё загружается.")
            return
        self.save_settings(silent=True)
        selected = self.mic_var.get()
        self.selected_device_index = self.input_devices.get(selected) if selected != "По умолчанию" else None
        while not self.audio_queue.empty():
            try: self.audio_queue.get_nowait()
            except queue.Empty: break
        self.listening = True
        self.listen_button.configure(text="■   Остановить прослушивание", fg_color="#B83F59")
        self._set_status("Слушаю вас…", GREEN)
        threading.Thread(target=self._listen_worker, daemon=True).start()

    def _listen_worker(self):
        try:
            device = sd.query_devices(self.selected_device_index, "input") if self.selected_device_index is not None else sd.query_devices(kind="input")
            input_rate = int(device["default_samplerate"])
            target_rate = 16000
            recognizer = KaldiRecognizer(self.model, target_rate)
            segment_audio = bytearray()
            try:
                recognizer.SetWords(True)
                recognizer.SetPartialWords(True)
                recognizer.SetEndpointerMode(2)
            except Exception:
                pass

            gain = max(1.0, min(3.0, float(self.mic_gain_var.get())))
            resample_state = None

            def callback(indata, frames, time_info, status):
                if self.listening:
                    try:
                        self.audio_queue.put_nowait(bytes(indata))
                    except queue.Full:
                        try:
                            self.audio_queue.get_nowait()
                        except queue.Empty:
                            pass
                        try:
                            self.audio_queue.put_nowait(bytes(indata))
                        except queue.Full:
                            pass

            self.events.put(("log", f"Микрофон: {device['name']} · {input_rate} Гц → распознавание 16000 Гц · усиление {gain:.1f}×"))
            with sd.RawInputStream(device=self.selected_device_index, samplerate=input_rate, blocksize=4096,
                                   dtype="int16", channels=1, callback=callback):
                while self.listening:
                    try:
                        data = self.audio_queue.get(timeout=0.25)
                    except queue.Empty:
                        continue

                    # Convert the microphone's native sample rate to Vosk's 16 kHz input.
                    if input_rate != target_rate:
                        data, resample_state = audioop.ratecv(data, 2, 1, input_rate, target_rate, resample_state)

                    # Raise quiet speech without clipping the 16-bit PCM signal.
                    if gain > 1.01:
                        data = audioop.mul(data, 2, gain)

                    segment_audio.extend(data)
                    # Keep at most 90 seconds of 16 kHz mono PCM per utterance.
                    max_segment_bytes = target_rate * 2 * 90
                    if len(segment_audio) > max_segment_bytes:
                        del segment_audio[:-max_segment_bytes]
                    if recognizer.AcceptWaveform(data):
                        result = json.loads(recognizer.Result())
                        phrase = result.get("text", "").strip()
                        pcm_audio = bytes(segment_audio)
                        segment_audio.clear()
                        if phrase:
                            if self._get_openai_api_key():
                                threading.Thread(target=self._transcribe_and_dispatch, args=(pcm_audio, phrase), daemon=True).start()
                            else:
                                self.events.put(("recognized", phrase))
        except Exception as exc:
            self.events.put(("log", f"Ошибка микрофона/распознавания: {exc}"))
            self.events.put(("status", "Микрофон недоступен"))
            self.listening = False
            self.events.put(("listen_stopped", None))

    # ------------------------- speech output -----------------------
    def _say(self, text):
        # Ordinary app actions retain the requested short acknowledgement only.
        if normalize(text) == "сделал":
            self._speak_text("Сделал.")

    def _speak_text(self, text):
        selected_voice = self.voice_var.get()
        rate = int(self.rate_var.get())
        volume = float(self.volume_var.get())
        windows_voice_id = self.cfg.get("windows_voice_id", "")
        threading.Thread(target=self._speak_worker, args=(str(text), selected_voice, rate, volume, windows_voice_id), daemon=True).start()

    def _speak_worker(self, text, selected_voice, rate, volume, windows_voice_id):
        with self.tts_lock:
            self.speaking = True
            try:
                if selected_voice.startswith("Piper: "):
                    voice_name = selected_voice.split(": ", 1)[1]
                    model_path = self.piper_voices.get(voice_name, VOICE_DIR / f"{voice_name}.onnx")
                    if voice_name not in self.piper_cache:
                        from piper_tts import PiperVoice
                        self.piper_cache[voice_name] = PiperVoice.load(str(model_path))
                    from piper_tts import SynthesisConfig
                    voice = self.piper_cache[voice_name]
                    length_scale = max(0.5, min(2.0, 180.0 / max(80, rate)))
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp:
                        temp_path = temp.name
                    try:
                        with wave.open(temp_path, "wb") as wav_file:
                            voice.synthesize_wav(text, wav_file, syn_config=SynthesisConfig(volume=volume, length_scale=length_scale))
                        import winsound
                        winsound.PlaySound(temp_path, winsound.SND_FILENAME)
                    finally:
                        try: os.remove(temp_path)
                        except OSError: pass
                else:
                    engine = pyttsx3.init()
                    engine.setProperty("rate", rate)
                    engine.setProperty("volume", volume)
                    if selected_voice.startswith("Windows: "):
                        selected_name = selected_voice.split(": ", 1)[1]
                        voice_id = getattr(self, "windows_voice_map", {}).get(selected_name, windows_voice_id)
                        if voice_id:
                            engine.setProperty("voice", voice_id)
                    elif windows_voice_id:
                        engine.setProperty("voice", windows_voice_id)
                    engine.say(text)
                    engine.runAndWait()
                    engine.stop()
            except Exception as exc:
                self.events.put(("log", f"Ошибка озвучивания: {exc}"))
            finally:
                self.speaking = False

    # ----------------------- command handling ----------------------
    def run_typed_command(self, command=None):
        if command is None:
            command = self.command_var.get()
            self.command_var.set("")
        if command and command.strip():
            self._dispatch_phrase(command.strip())

    def _openai_client(self, timeout=25.0):
        """Create an OpenAI-SDK client for OpenAI or an OpenAI-compatible provider."""
        options = {"api_key": self._get_openai_api_key(), "timeout": timeout, "max_retries": 1}
        base_url = (self.cfg.get("openai_base_url") or "").strip()
        if base_url:
            options["base_url"] = base_url.rstrip("/") + "/"
        return OpenAI(**options)

    def _paste_api_key_from_clipboard(self, event=None):
        """Paste API key using Tk's clipboard API; return break for keyboard bindings."""
        try:
            value = self.root.clipboard_get().strip()
            if not value:
                raise ValueError("Буфер обмена пуст.")
            value = re.sub(r"\\s+", "", value)
            self.openai_key_var.set(value)
            self.openai_key_entry.focus_set()
            self.openai_key_entry.icursor("end")
            self._set_status("API-ключ вставлен. Нажмите «Сохранить и проверить».", GREEN)
        except Exception as exc:
            messagebox.showwarning("Вставка API-ключа", f"Буфер обмена пуст или недоступен. Скопируйте ключ на сайте ещё раз и нажмите «Вставить».\\n\\nПодробности: {exc}")
        if event is not None:
            return "break"

    def _get_openai_api_key(self):
        encrypted = self.cfg.get("openai_api_key_dpapi", "")
        if encrypted:
            try:
                return dpapi_decrypt_secret(encrypted)
            except Exception as exc:
                self.events.put(("log", f"Не удалось прочитать защищённый API-ключ: {exc}"))
        return os.getenv("OPENAI_API_KEY", "").strip()

    def _save_openai_settings(self):
        raw_key = self.openai_key_var.get().strip()
        if raw_key:
            try:
                self.cfg["openai_api_key_dpapi"] = dpapi_encrypt_secret(raw_key)
                self.openai_key_var.set("")
            except Exception as exc:
                messagebox.showerror("OpenAI", f"Не удалось безопасно сохранить ключ: {exc}")
                return
        self.cfg["openai_model"] = self.openai_model_var.get()
        self.cfg["openai_base_url"] = self.openai_base_url_var.get().strip().rstrip("/")
        self.save_settings(silent=True)
        if not self._get_openai_api_key():
            messagebox.showinfo("OpenAI", "Вставьте API-ключ OpenAI и нажмите эту кнопку ещё раз.")
            return
        self._set_status("Проверяю подключение к нейросети…", CYAN)
        threading.Thread(target=self._test_openai_connection, daemon=True).start()

    def _test_openai_connection(self):
        try:
            client = self._openai_client(timeout=20.0)
            response = client.chat.completions.create(
                model=self.cfg.get("openai_model", "gpt-6.3-astra"),
                messages=[{"role": "user", "content": "Ответь одним словом: подключено."}],
                max_tokens=24
            )
            self.openai_backoff_until = 0.0
            self.events.put(("openai_test", ("success", (response.choices[0].message.content or "").strip() or "Нейросеть отвечает.")))
        except Exception as exc:
            self.openai_backoff_until = time.time() + 60
            self.events.put(("openai_test", ("error", str(exc))))

    def _dispatch_phrase(self, phrase):
        phrase = str(phrase).strip()
        if not phrase:
            return
        # Confirmation phrases stay local and bypass the language model.
        if self.pending_action:
            self._handle_command(phrase)
            return
        if not self._get_openai_api_key() or time.time() < self.openai_backoff_until:
            self._handle_command(phrase)
            return
        if self.ai_busy:
            self.ai_pending_phrases.append(phrase)
            self.events.put(("log", "Команда добавлена в очередь обработки GPT."))
            return
        self.ai_busy = True
        self._set_status("GPT понимает команду…", CYAN)
        threading.Thread(target=self._ai_dispatch_worker, args=(phrase,), daemon=True).start()

    def _ai_dispatch_worker(self, phrase):
        try:
            client = self._openai_client(timeout=25.0)
            tool = {
                "type": "function",
                "function": {
                "name": "normalize_command",
                "description": "Преобразуй фразу пользователя в одну каноническую русскую команду для локального обработчика JARVIS. Ничего не выполняй.",
                "strict": True,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "Одна короткая команда в поддерживаемом формате; пустая строка если это не команда."},
                        "should_execute": {"type": "boolean", "description": "True только если намерение однозначно и команда поддерживается."},
                        "clarification": {"type": ["string", "null"], "description": "Короткий вопрос по-русски, если намерение неоднозначно или данных недостаточно."},
                        "confidence": {"type": "number", "description": "Уверенность от 0 до 1."}
                    },
                    "required": ["command", "should_execute", "clarification", "confidence"],
                    "additionalProperties": False
                }
                }
            }
            context_text = "\n".join(f"Пользователь: {user_text}\nКоманда: {command_text}" for user_text, command_text in self.ai_context[-5:])
            instructions = (
                "Ты — интеллектуальный диспетчер действий Windows-помощника JARVIS. "
                "Пользователь говорит свободно, как с человеком: разговорно, с паузами, ошибками, "
                "сленгом, вежливыми оборотами, намёками и любым порядком слов. "
                "Твоя главная задача — понять НАМЕРЕНИЕ, а не искать точное совпадение с шаблоном. "
                "Не требуй слов 'открой', 'запусти', 'включи' и других специальных формулировок. "
                "Например, 'хочу посмотреть ролики про космос' означает поиск на YouTube; "
                "'что-то жарко, сделай прохладнее' НЕ является командой Windows и требует уточнения; "
                "'звук орёт' означает уменьшить громкость; 'мне нужен калькулятор' означает открыть калькулятор; "
                "'давай в телегу к Саше' означает открыть чат с Сашей в Telegram, если имя достаточно определено. "
                "Учитывай недавний контекст диалога: 'там', 'его', 'так же', 'потише', 'следующий' "
                "могут ссылаться на предыдущие действия. Не выдумывай отсутствующие имена, файлы и адреса. "
                "Преобразуй понятое намерение в одну каноническую команду для локального обработчика. "
                "Ты НЕ управляешь компьютером напрямую. Не создавай PowerShell, CMD, Python, URL "
                "или произвольные shell-команды. Разрешены только действия, которые поддерживает локальный обработчик: "
                "открытие известных программ, сайтов, папок и URL; поиск в интернете и на YouTube; "
                "ввод продиктованного текста; открытие чатов в Telegram/WhatsApp/Discord/VK; VPN; "
                "статус системы; таймеры и напоминания; игровые и рабочие профили; управление окнами, "
                "клавишами, громкостью и мультимедиа; скриншоты; справка; отмена; системные действия "
                "выключения, перезагрузки, сна и блокировки (они обязательно подтверждаются приложением). "
                "Канонические формы для локального обработчика: 'открой <программа/сайт/папка>', "
                "'запусти <программа/игра>', 'найди в интернете <запрос>', "
                "'найди на ютубе <запрос>', 'напиши <точный диктуемый текст>', "
                "'открой чат с <имя> в Telegram', 'включи VPN', 'выключи VPN', "
                "'статус системы', 'поставь таймер на N минут/секунд/часов', "
                "'напомни через N минут/секунд/часов <текст>', 'игровой режим', 'рабочий режим', "
                "'сверни все окна', 'переключи окно', 'сверни окно', 'разверни окно', 'закрой окно', "
                "'сделай скриншот', 'громче', 'тише', 'пауза', 'следующий трек', 'предыдущий трек', "
                "'открой новую вкладку', 'закрой вкладку', 'обнови страницу', 'перейди в адресную строку', "
                "'привет', 'помощь', 'отмени таймеры', 'отмени выключение', 'выключи компьютер', "
                "'перезагрузи компьютер', 'спящий режим', 'заблокируй экран', 'отправь сообщение', 'отмени'. "
                "Если пользователь просит несколько независимых действий сразу, не теряй их и не выбирай "
                "произвольно первое: задай короткий уточняющий вопрос, попросив разбить запрос на действия "
                "по очереди, если их нельзя безопасно выразить одной поддерживаемой командой. "
                "Сохраняй дословно текст после намерения 'напиши' и поисковый запрос. "
                "Не превращай просьбу 'напиши сообщение' в отправку: ввод текста и отправка — разные действия. "
                "Отправку сообщения, выключение, перезагрузку, сон, блокировку и другие потенциально "
                "опасные действия никогда не подтверждай от имени пользователя: локальное приложение "
                "само запросит подтверждение. "
                "Если пользователь просто беседует, задаёт вопрос, просит неподдерживаемое действие, "
                "или не хватает обязательного параметра — should_execute=false и задай естественный "
                "короткий уточняющий вопрос. Если можно уверенно понять смысл из контекста — действуй, "
                "не заставляй пользователя повторять фразу в специальном формате. "
                "Возвращай одну команду и честную оценку уверенности."
            )
            response = client.chat.completions.create(
                model=self.cfg.get("openai_model", "gpt-6.3-astra"),
                messages=[
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": (("Недавний контекст:\\n" + context_text + "\\n") if context_text else "") + "Текущая фраза, которую нужно разобрать: " + phrase}
                ],
                tools=[tool],
                tool_choice={"type": "function", "function": {"name": "normalize_command"}},
                parallel_tool_calls=False,
                max_tokens=220
            )
            message = response.choices[0].message
            call = next((item for item in (message.tool_calls or []) if item.function.name == "normalize_command"), None)
            if call is None:
                raise RuntimeError("Нейросеть не вернула структурированную команду.")
            result = json.loads(call.function.arguments)
            confidence = float(result.get("confidence", 0))
            if not result.get("should_execute") or confidence < 0.68 or not result.get("command", "").strip():
                clarification = result.get("clarification") or "Уточни, пожалуйста, что именно нужно сделать."
                self.events.put(("ai_clarification", (phrase, clarification)))
            else:
                canonical = result["command"].strip()
                self.ai_context.append((phrase, canonical))
                self.ai_context = self.ai_context[-8:]
                self.events.put(("ai_command", (phrase, canonical)))
        except Exception as exc:
            self.openai_backoff_until = time.time() + 45
            self.events.put(("ai_fallback", (phrase, str(exc))))
        finally:
            self.ai_busy = False
            if self.ai_pending_phrases:
                next_phrase = self.ai_pending_phrases.pop(0)
                self.events.put(("recognized", next_phrase))

    def _transcribe_audio_cloud(self, pcm_audio):
        key = self._get_openai_api_key()
        # Third-party compatible endpoints may not implement audio transcription.
        # Use the local Vosk transcript there and send the recognized text to the model.
        if (self.cfg.get("openai_base_url") or "").strip():
            return ""
        if not key:
            return ""
        if len(pcm_audio) < 4000:
            return ""
        if len(pcm_audio) > 16000 * 2 * 90:
            raise RuntimeError("Фраза слишком длинная для одного голосового запроса.")
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                temp_path = tmp.name
            with wave.open(temp_path, "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(16000)
                wav_file.writeframes(pcm_audio)
            client = OpenAI(api_key=key, timeout=40.0, max_retries=1)
            with open(temp_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="gpt-transcribe",
                    file=audio_file,
                    prompt="Русская разговорная речь, команды Windows. Возможные названия: JARVIS, Discord, Telegram, WhatsApp, Steam, YouTube, Google, VPN, Chrome, Edge, Spotify, OBS, Windows.",
                    extra_body={
                        "languages": ["ru"],
                        "keywords": ["Джарвис", "Discord", "Telegram", "WhatsApp", "Steam", "YouTube", "Google", "VPN", "Chrome", "Edge", "Spotify", "OBS", "Windows"]
                    }
                )
            return (getattr(transcript, "text", "") or "").strip()
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    def _transcribe_and_dispatch(self, pcm_audio, local_text):
        try:
            transcript = self._transcribe_audio_cloud(pcm_audio)
            if transcript:
                self.events.put(("log", "Облачное распознавание GPT-Transcribe завершено."))
                self.events.put(("recognized", transcript))
                return
        except Exception as exc:
            self.openai_backoff_until = time.time() + 45
            self.events.put(("log", f"GPT-Transcribe недоступен, использую офлайн-распознавание: {exc}"))
        if local_text:
            self.events.put(("recognized", local_text))

    def _handle_command(self, phrase, display_phrase=None):
        self._log("Распознано: " + (display_phrase or phrase))
        command = normalize(phrase)
        # Common Russian ASR variants for the wake word and app names.
        command = re.sub(r"\\bджарвис[а-я]*\\b", "джарвис", command)
        command = command.replace("телеграмм", "телеграм").replace("ватсап", "whatsapp")
        command = command.replace("дискордд", "дискорд").replace("калькулятар", "калькулятор")
        wake = normalize(self.wake_phrase.get())
        if wake and command.startswith(wake):
            command = normalize(command[len(wake):])
        if not command:
            self._say("Да, я слушаю.")
            return

        if self.pending_action:
            if command in ("да", "подтверждаю", "выполняй", "согласен", "подтвердить"):
                action = self.pending_action
                self.pending_action = None
                if self.confirmation_timer:
                    self.confirmation_timer.cancel(); self.confirmation_timer = None
                action()
            elif command in ("нет", "отмена", "не надо", "отмени"):
                self.pending_action = None
                if self.confirmation_timer:
                    self.confirmation_timer.cancel(); self.confirmation_timer = None
                self._speak_text("Действие отменено.")
            else:
                self._say("Сначала подтвердите или отмените предыдущее действие.")
            return

        if command in ("привет", "здравствуй", "ты тут", "помощник"):
            self._say(f"Привет! Я {self.assistant_name.get()}. Чем помочь?")
            return
        if command in ("помощь", "что ты умеешь", "список команд"):
            self._say("Я умею открывать программы и сайты, искать в интернете, вводить текст, нажимать клавиши, управлять окнами и мультимедиа. Полный список есть во вкладке Команды.")
            return

        chat = re.match(r"^(?:открой|открывай) чат с (.+?)(?: в (телеграме|telegram|ватсапе|whatsapp|дискорде|discord|вк|вконтакте))?$", command)
        if chat:
            self._open_chat(chat.group(1).strip(), chat.group(2) or "telegram")
            return
        if command in ("включи vpn", "подключи vpn", "запусти vpn", "выключи vpn", "отключи vpn", "разорви vpn"):
            self._toggle_vpn(command in ("включи vpn", "подключи vpn", "запусти vpn"))
            return
        if command in ("открой настройки vpn", "настройки vpn"):
            os.startfile("ms-settings:network-vpn")
            return

        # Destructive or system-level actions always ask first.
        if command in ("выключи компьютер", "выключи компьютер сейчас", "заверши работу"):
            self._request_voice_confirmation("Выключить компьютер? Скажите «подтверждаю» или «отмена».", lambda: subprocess.Popen(["shutdown", "/s", "/t", "0"]))
            return
        if command in ("перезагрузи компьютер", "перезагрузка"):
            self._request_voice_confirmation("Перезагрузить компьютер? Скажите «подтверждаю» или «отмена».", lambda: subprocess.Popen(["shutdown", "/r", "/t", "0"]))
            return
        if command in ("спящий режим", "переведи компьютер в спящий режим", "усыпи компьютер"):
            self._request_voice_confirmation("Перевести компьютер в спящий режим? Скажите «подтверждаю» или «отмена».", lambda: subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]))
            return
        if command in ("заблокируй компьютер", "заблокируй экран"):
            self._request_voice_confirmation("Заблокировать экран? Скажите «подтверждаю» или «отмена».", lambda: subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"]))
            return
        if command in ("отмени таймеры", "отмени все таймеры"):
            cancelled = 0
            for timer in self.active_timers:
                if timer.is_alive():
                    timer.cancel(); cancelled += 1
            self.active_timers.clear()
            self._log(f"Отменено таймеров: {cancelled}.")
            return
        if command in ("отмени выключение", "отмени перезагрузку"):
            subprocess.run(["shutdown", "/a"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._say("Запланированное выключение отменено.")
            return

        # System telemetry and voice-controlled productivity tools.
        if command in ("статус системы", "состояние системы", "загрузка процессора", "нагрузка на процессор", "сколько оперативной памяти"):
            self._report_system_status()
            return
        timer_match = re.match(r"^(?:поставь )?таймер на (\d+)\s*(секунд[уы]?|сек|минут[уы]?|мин|час(?:а|ов)?)$", command)
        if timer_match:
            amount = int(timer_match.group(1)); unit = timer_match.group(2)
            multiplier = 3600 if unit.startswith("час") else 60 if unit.startswith("мин") else 1
            self._schedule_notification(amount * multiplier, "Таймер завершён.", f"Таймер на {amount} {unit} завершён")
            return
        reminder_match = re.match(r"^напомни через (\d+)\s*(секунд[уы]?|сек|минут[уы]?|мин|час(?:а|ов)?)(?:\s+(.+))?$", command)
        half_hour = re.match(r"^напомни через полчаса(?:\s+(.+))?$", command)
        if reminder_match or half_hour:
            if half_hour:
                seconds, message = 1800, (half_hour.group(1) or "Пора проверить напоминание").strip()
            else:
                amount = int(reminder_match.group(1)); unit = reminder_match.group(2)
                seconds = amount * (3600 if unit.startswith("час") else 60 if unit.startswith("мин") else 1)
                message = (reminder_match.group(3) or "Пора выполнить запланированное дело").strip()
            self._schedule_notification(seconds, message, f"Напоминание: {message}")
            return
        if command in ("игровой режим", "включи игровой режим"):
            self._activate_profile("game")
            return
        if command in ("рабочий режим", "включи рабочий режим"):
            self._activate_profile("work")
            return

        if any(x in command for x in ("громче", "увеличь громкость")):
            self._media_key(0xAF, 5); self._say("Громкость увеличена."); return
        if any(x in command for x in ("тише", "уменьши громкость")):
            self._media_key(0xAE, 5); self._say("Громкость уменьшена."); return
        if any(x in command for x in ("выключи звук", "без звука", "отключи звук", "включи звук")):
            self._media_key(0xAD); self._say("Переключила звук."); return
        if any(x in command for x in ("пауза", "продолжи музыку", "останови музыку", "воспроизведение")):
            self._media_key(0xB3); return
        if "следующий трек" in command or "следующая песня" in command:
            self._media_key(0xB0); return
        if "предыдущий трек" in command or "предыдущая песня" in command:
            self._media_key(0xB1); return

        if command in ("сверни все окна", "покажи рабочий стол", "рабочий стол"):
            pyautogui.hotkey("win", "d"); self._say("Готово."); return
        if command in ("переключи окно", "следующее окно"):
            pyautogui.hotkey("alt", "tab"); return
        if command in ("сверни окно", "сверни это окно"):
            pyautogui.hotkey("win", "down"); return
        if command in ("разверни окно", "максимизируй окно"):
            pyautogui.hotkey("win", "up"); return
        if command in ("закрой окно", "закрой приложение"):
            pyautogui.hotkey("alt", "f4"); return
        if command in ("открой новую вкладку", "новая вкладка"):
            pyautogui.hotkey("ctrl", "t"); return
        if command in ("закрой вкладку",):
            pyautogui.hotkey("ctrl", "w"); return
        if command in ("обнови страницу", "обнови сайт"):
            pyautogui.press("f5"); return
        if command in ("перейди в адресную строку", "адресная строка"):
            pyautogui.hotkey("ctrl", "l"); return
        if command in ("сделай скриншот", "снимок экрана", "скриншот"):
            self._take_screenshot(); return

        for prefix in ("напиши ", "введи текст ", "напечатай "):
            if command.startswith(prefix):
                self._type_text(phrase[len(prefix):].strip())
                return
        if command in ("отправь сообщение", "отправь", "отправить сообщение"):
            if messagebox.askyesno("Отправка сообщения", "Отправить текст, который сейчас находится в активном поле чата?"):
                pyautogui.press("enter")
                self._log("Сообщение отправлено по подтверждённой команде.")
            else:
                self._log("Отправка сообщения отменена.")
            return

        if command.startswith("нажми ") or command.startswith("нажать "):
            key_phrase = command.split(" ", 1)[1]
            self._press_keys(key_phrase)
            return
        if command in ("открой папку загрузки", "открой загрузки", "папка загрузки"):
            self._open_folder(FOLDER_ALIASES["загрузки"]); return
        if command in ("открой документы", "папка документы"):
            self._open_folder(FOLDER_ALIASES["документы"]); return
        if command in ("открой рабочий стол",):
            self._open_folder(FOLDER_ALIASES["рабочий стол"]); return

        for prefix in ("найди в интернете ", "загугли ", "поиск ", "найди "):
            if command.startswith(prefix):
                query = command[len(prefix):].strip()
                if query:
                    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query))
                    self._say("Ищу в интернете.")
                return
        for prefix in ("найди на ютубе ", "поищи на ютубе "):
            if command.startswith(prefix):
                query = command[len(prefix):].strip()
                webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
                self._say("Ищу на YouTube.")
                return
        if command.startswith("открой сайт ") or command.startswith("перейди на сайт "):
            target = command.split("сайт", 1)[1].strip()
            self._open_website(target)
            return
        if command.startswith("открой ссылку "):
            self._open_website(command[len("открой ссылку "):].strip()); return
        if command.startswith("открой ") or command.startswith("запусти ") or command.startswith("включи ") or command.startswith("открывай "):
            target = re.sub(r"^(открой|запусти|включи|открывай)\s+", "", command).strip()
            self._open_target(target)
            return

        self._say("Команду распознала, но пока не знаю, как её выполнить. Откройте раздел Команды, чтобы посмотреть доступные действия.")

    def _request_voice_confirmation(self, prompt, action):
        self.pending_action = action
        if self.confirmation_timer:
            self.confirmation_timer.cancel()
        self.confirmation_timer = threading.Timer(20, lambda: self.events.put(("confirmation_timeout", None)))
        self.confirmation_timer.daemon = True
        self.confirmation_timer.start()
        self._log("Ожидается голосовое подтверждение системного действия (20 секунд).")
        self._speak_text(prompt)

    def _report_system_status(self):
        try:
            cpu = psutil.cpu_percent(interval=0.35)
            mem = psutil.virtual_memory()
            text = f"Процессор загружен на {cpu:.0f} процентов. Используется {mem.percent:.0f} процентов оперативной памяти, свободно {mem.available / (1024**3):.1f} гигабайта."
            self._log(text)
            self._speak_text(text)
        except Exception as exc:
            self._log(f"Не удалось получить системную статистику: {exc}")

    def _refresh_system_metrics(self):
        try:
            if hasattr(self, "metrics_label"):
                cpu = psutil.cpu_percent(interval=None)
                ram = psutil.virtual_memory().percent
                self.metrics_label.configure(text=f"CPU  {cpu:.0f}%     RAM  {ram:.0f}%")
        except Exception:
            pass
        if self.root.winfo_exists():
            self.root.after(1800, self._refresh_system_metrics)

    def _schedule_notification(self, seconds, message, log_line):
        seconds = max(1, min(int(seconds), 7 * 24 * 3600))
        timer = threading.Timer(seconds, lambda: self.events.put(("notification", message)))
        timer.daemon = True
        timer.start()
        self.active_timers.append(timer)
        self._log(f"{log_line}. Сработает через {seconds // 60} мин. {seconds % 60} сек.")
        self._speak_text("Установлено.")

    def _activate_profile(self, profile):
        if profile == "game":
            self.pending_action = lambda: self._apply_game_profile()
            self._speak_text("Игровой режим закроет открытые браузеры Chrome и Edge, повысит громкость и откроет папку игр. Подтвердите или отмените.")
        else:
            self._log("Включаю рабочий режим: открываю документы и уменьшаю громкость.")
            for _ in range(5):
                self._media_key(0xAE)
            self._open_folder(FOLDER_ALIASES["документы"])
            self._speak_text("Рабочий режим включён.")

    def _apply_game_profile(self):
        self._log("Включаю игровой режим.")
        for process in ("chrome.exe", "msedge.exe"):
            try:
                subprocess.run(["taskkill", "/IM", process, "/T"], capture_output=True, timeout=8,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except Exception as exc:
                self._log(f"Не удалось закрыть {process}: {exc}")
        for _ in range(10):
            self._media_key(0xAF)
        folder = Path(self.games_folder_var.get().strip())
        if folder.exists():
            self._open_folder(folder)
        else:
            self._log(f"Папка игр не найдена: {folder}. Укажите её в Настройках.")
        self._speak_text("Игровой режим включён.")

    def _choose_games_folder(self):
        selected = filedialog.askdirectory(title="Выберите папку с играми", initialdir=self.games_folder_var.get() or str(Path.home()))
        if selected:
            self.games_folder_var.set(selected)
            self.save_settings(silent=True)

    def _start_tray(self):
        try:
            image = Image.new("RGBA", (64, 64), (10, 15, 30, 255))
            draw = ImageDraw.Draw(image)
            draw.ellipse((7, 7, 57, 57), fill=(121, 104, 255, 255), outline=(77, 216, 232, 255), width=3)
            draw.ellipse((22, 22, 42, 42), fill=(10, 15, 30, 255))
            menu = pystray.Menu(
                pystray.MenuItem("Открыть JARVIS", self._tray_restore, default=True),
                pystray.MenuItem("Выход", self._tray_exit)
            )
            self.tray_icon = pystray.Icon("JARVIS", image, "JARVIS — голосовой помощник", menu)
            self.tray_thread = threading.Thread(target=self.tray_icon.run, daemon=True)
            self.tray_thread.start()
            self._tray_ready = True
        except Exception as exc:
            self.events.put(("log", f"Системный трей недоступен: {exc}"))

    def _tray_restore(self, _icon=None, _item=None):
        self.events.put(("restore", None))

    def _tray_exit(self, _icon=None, _item=None):
        self.events.put(("exit", None))

    def minimize_to_tray(self):
        if self.tray_icon:
            self.root.withdraw()
            self._log("JARVIS свёрнут в системный трей и продолжает работу в фоне.")
        else:
            self.root.iconify()

    def _on_minimize(self, _event=None):
        try:
            if self.root.state() == "iconic" and self.tray_icon:
                self.root.after(250, self.root.withdraw)
        except Exception:
            pass

    def _animate_orb(self):
        if not self.root.winfo_exists():
            return
        self._orb_phase = (self._orb_phase + 1) % 24
        if hasattr(self, "orb"):
            if self.pending_action:
                color, border = "#493A26", "#FFBF69"
            elif self.speaking:
                color, border = "#16483F", GREEN
            elif self.listening:
                color = "#1C3A4B" if self._orb_phase % 2 else "#24556A"
                border = CYAN
            else:
                color = "#202B4A" if self._orb_phase % 4 else "#27365A"
                border = ACCENT
            self.orb.configure(fg_color=color, border_color=border)
            self.orb_label.configure(text="◉" if not self.listening else "◌", text_color=border)
        self.root.after(180, self._animate_orb)

    def _confirm_action(self, prompt, action):
        if messagebox.askyesno("Подтверждение действия", prompt):
            try:
                action()
                self._log("Подтверждённое действие выполнено.")
            except Exception as exc:
                self._log(f"Ошибка выполнения действия: {exc}")
        else:
            self._log("Действие отменено.")

    def _open_chat(self, contact, service="telegram"):
        contact = contact.strip().lstrip("@")
        service = normalize(service)
        if not contact:
            return
        try:
            if service in ("ватсапе", "whatsapp"):
                number = re.sub(r"\D", "", contact)
                if not number:
                    self._log("Для WhatsApp нужен номер с международным кодом страны.")
                    return
                webbrowser.open("https://wa.me/" + number)
                self._log("Открыл чат WhatsApp. Текст можно вставить командой «напиши ...».")
            elif service in ("дискорде", "discord"):
                webbrowser.open("https://discord.com/app")
                time.sleep(2)
                pyautogui.hotkey("ctrl", "k")
                time.sleep(0.3)
                self._paste_text(contact)
                pyautogui.press("enter")
                self._log(f"Открыл поиск чатов Discord: {contact}")
            elif service in ("вк", "вконтакте"):
                webbrowser.open("https://vk.com/im")
                self._log(f"Открыл сообщения ВКонтакте. Найдите контакт: {contact}")
            elif re.fullmatch(r"[A-Za-z0-9_]{5,}", contact):
                webbrowser.open("https://t.me/" + contact)
                self._log(f"Открыл Telegram-чат @{contact}.")
            else:
                self._open_target("телеграм")
                time.sleep(1.5)
                pyautogui.hotkey("ctrl", "k")
                time.sleep(0.3)
                self._paste_text(contact)
                pyautogui.press("enter")
                self._log(f"Открыл поиск контакта Telegram: {contact}")
        except Exception as exc:
            self._log(f"Не удалось открыть чат: {exc}")

    def _toggle_vpn(self, connect=True):
        profile = self.vpn_profile_var.get().strip()
        if not profile:
            try:
                os.startfile("ms-settings:network-vpn")
                self._log("Открыл настройки VPN Windows. Укажите имя VPN-профиля в настройках помощника.")
            except Exception as exc:
                self._log(f"Не удалось открыть настройки VPN: {exc}")
            return
        try:
            args = ["rasdial", profile] if connect else ["rasdial", profile, "/disconnect"]
            result = subprocess.run(args, capture_output=True, text=True, timeout=30,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            details = (result.stdout or result.stderr or "").strip()
            self._log(("Подключение VPN: " if connect else "Отключение VPN: ") + (details[:400] or f"код {result.returncode}"))
            if result.returncode:
                self._log("Проверьте имя профиля и сохранённые в Windows учётные данные VPN.")
        except Exception as exc:
            self._log(f"Ошибка управления VPN: {exc}")

    def _open_target(self, target):
        target = normalize(target)
        if not target:
            return
        if target in SITE_ALIASES:
            self._open_website(target)
            return
        if self._looks_like_url(target):
            self._open_website(target)
            return
        if target in FOLDER_ALIASES:
            self._open_folder(FOLDER_ALIASES[target])
            return
        app = APP_ALIASES.get(target, target)
        try:
            if app.startswith("ms-settings:") or app.startswith("shell:"):
                os.startfile(app)
                self._say("Сделал.")
                return
            if Path(app).exists():
                os.startfile(str(Path(app)))
                self._say("Сделал.")
                return
            if shutil.which(app):
                subprocess.Popen([app])
                self._say("Сделал.")
                return
            shortcut = self._find_start_menu_shortcut(target)
            if shortcut:
                os.startfile(str(shortcut))
                self._say("Сделал.")
                return
            # Windows Search fallback supports apps that have a Start Menu registration.
            pyautogui.hotkey("win", "s")
            time.sleep(0.35)
            self._paste_text(target)
            pyautogui.press("enter")
            self._log(f"Запрос на запуск «{target}» передан поиску Windows. Подтверждение открытия не получено.")
        except Exception as exc:
            self._log(f"Не удалось открыть {target}: {exc}")
            self._log(f"Не получилось открыть {target}.")

    def _open_website(self, target):
        target = normalize(target)
        if target in SITE_ALIASES:
            url = SITE_ALIASES[target]
        elif target.startswith(("http://", "https://")):
            url = target
        elif re.match(r"^[\w.-]+\.[a-zа-я]{2,}([/:?].*)?$", target, flags=re.I):
            url = "https://" + target
        else:
            url = "https://www.google.com/search?q=" + urllib.parse.quote(target)
        webbrowser.open(url)

    @staticmethod
    def _looks_like_url(target):
        return target.startswith(("http://", "https://", "www.")) or bool(re.match(r"^[\w.-]+\.(com|ru|net|org|io|ai|nl|de|uk|рф)(/.*)?$", target, re.I))

    def _find_start_menu_shortcut(self, app_name):
        roots = [
            Path(os.getenv("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
            Path(os.getenv("APPDATA", str(Path.home()))) / "Microsoft/Windows/Start Menu/Programs"
        ]
        shortcuts = []
        for root in roots:
            if root.exists():
                shortcuts.extend(root.rglob("*.lnk"))
        target = normalize(app_name)
        exact = [p for p in shortcuts if normalize(p.stem) == target]
        if exact:
            return exact[0]
        contains = [p for p in shortcuts if target in normalize(p.stem) or normalize(p.stem) in target]
        if contains:
            return contains[0]
        names = [normalize(p.stem) for p in shortcuts]
        match = difflib.get_close_matches(target, names, n=1, cutoff=0.78)
        if match:
            for path in shortcuts:
                if normalize(path.stem) == match[0]:
                    return path
        return None

    def _open_folder(self, path):
        try:
            path = Path(path)
            path.mkdir(parents=True, exist_ok=True)
            os.startfile(str(path))
        except Exception as exc:
            self._log(f"Ошибка открытия папки: {exc}")

    def _type_text(self, text):
        if not text:
            return
        self._paste_text(text)
        self._say("Текст введён.")

    def _paste_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        pyautogui.hotkey("ctrl", "v")

    def _press_keys(self, key_phrase):
        parts = [p.strip() for p in re.split(r"\s+|\+", key_phrase) if p.strip()]
        keys = []
        for part in parts:
            keys.append(KEY_ALIASES.get(part, part))
        if not keys:
            return
        try:
            pyautogui.hotkey(*keys) if len(keys) > 1 else pyautogui.press(keys[0])
            self._log("Нажаты клавиши: " + " + ".join(keys))
        except Exception as exc:
            self._log(f"Не удалось нажать клавиши: {exc}")

    def _take_screenshot(self):
        try:
            folder = Path(os.getenv("USERPROFILE", str(Path.home()))) / "Desktop"
            folder.mkdir(parents=True, exist_ok=True)
            filename = folder / time.strftime("JARVIS_%Y%m%d_%H%M%S.png")
            pyautogui.screenshot().save(filename)
            os.startfile(str(folder))
            self._log(f"Скриншот сохранён: {filename}")
            self._say("Скриншот сохранён на рабочий стол.")
        except Exception as exc:
            self._log(f"Ошибка создания скриншота: {exc}")

    @staticmethod
    def _media_key(key, count=1):
        import ctypes
        for _ in range(count):
            ctypes.windll.user32.keybd_event(key, 0, 0, 0)
            ctypes.windll.user32.keybd_event(key, 0, 2, 0)

    # ---------------------------- helpers ---------------------------
    def _set_status(self, text, color=None):
        self.status_var.set(text)
        self.status_pill.configure(text_color=color or MUTED)

    def _log(self, text):
        stamp = time.strftime("%H:%M:%S")
        line = f"[{stamp}] {text}"
        self.history_lines.append(line + "\n")
        if hasattr(self, "history_box"):
            is_user = str(text).startswith(("Распознано:", "Команда:"))
            row = ctk.CTkFrame(self.history_box, fg_color="transparent")
            row.pack(fill="x", padx=7, pady=4)
            bubble_color = "#30305A" if is_user else "#1B2A43"
            bubble = ctk.CTkFrame(row, fg_color=bubble_color, corner_radius=13)
            bubble.pack(side="right" if is_user else "left", padx=(28, 4) if is_user else (4, 28))
            ctk.CTkLabel(bubble, text="ВЫ" if is_user else "JARVIS", text_color=CYAN if is_user else GREEN,
                         font=ctk.CTkFont(size=9, weight="bold")).pack(anchor="w", padx=11, pady=(7, 1))
            ctk.CTkLabel(bubble, text=str(text), text_color=TEXT, justify="left", wraplength=350,
                         font=ctk.CTkFont(size=11)).pack(anchor="w", padx=11, pady=(0, 4))
            ctk.CTkLabel(bubble, text=stamp, text_color="#8190AA", font=ctk.CTkFont(size=8)).pack(anchor="e", padx=10, pady=(0, 6))
            self.history_items.append(row)
            if len(self.history_items) > 120:
                old = self.history_items.pop(0)
                old.destroy()
            self.history_box._parent_canvas.yview_moveto(1.0)

    def _poll_events(self):
        try:
            while True:
                item = self.events.get_nowait()
                kind, data = item
                if kind == "status":
                    color = GREEN if "готов" in data.lower() else MUTED
                    self._set_status(data, color)
                elif kind == "log":
                    self._log(data)
                elif kind == "error":
                    self._set_status("Ошибка загрузки", RED)
                    self._log(data)
                    messagebox.showerror("Ошибка", data)
                elif kind == "recognized":
                    self._dispatch_phrase(data)
                elif kind == "ai_command":
                    original, canonical = data
                    self._handle_command(canonical, display_phrase=original)
                elif kind == "ai_clarification":
                    original, clarification = data
                    self._log("GPT: " + clarification)
                    self._speak_text(clarification)
                    self._set_status("Нужно уточнение", CYAN)
                elif kind == "ai_fallback":
                    original, error = data
                    self._log("GPT недоступен, использую обычные команды: " + error)
                    self._handle_command(original)
                elif kind == "openai_test":
                    status, detail = data
                    if status == "success":
                        self._set_status("GPT подключён", GREEN)
                        self._log("OpenAI API подключён: " + detail)
                        self._speak_text("Подключение к GPT успешно.")
                    else:
                        self._set_status("Ошибка OpenAI API", RED)
                        self._log("Ошибка OpenAI API: " + detail)
                        messagebox.showerror("OpenAI API", detail)
                elif kind == "confirmation_timeout":
                    if self.pending_action:
                        self.pending_action = None
                        self.confirmation_timer = None
                        self._log("Голосовое подтверждение не получено за 20 секунд. Действие отменено.")
                        self._speak_text("Время подтверждения истекло. Действие отменено.")
                elif kind == "notification":
                    self._log("Напоминание: " + data)
                    try:
                        import winsound
                        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                    except Exception:
                        pass
                    self._speak_text(data)
                elif kind == "restore":
                    self.root.deiconify(); self.root.state("normal"); self.root.lift()
                elif kind == "exit":
                    self._is_exiting = True
                    self.close()
                elif kind == "windows_voices":
                    self.windows_voices = data
                    self.windows_voice_map = {name: voice_id for voice_id, name in data}
                    options = self._voice_options()
                    self.voice_option.configure(values=options)
                    if self.voice_var.get() not in options:
                        self.voice_var.set("Windows (по умолчанию)")
                elif kind == "jarvis_voice_ready":
                    self._refresh_voice_files()
                    preferred = "Piper: ru_RU-dmitri-medium"
                    if preferred in self._voice_options():
                        self.voice_var.set(preferred)
                        self.cfg["voice_mode"] = preferred
                        self.cfg["piper_voice"] = "ru_RU-dmitri-medium"
                        self.save_settings(silent=True)
                    self._log("Русский голос JARVIS установлен и выбран по умолчанию.")
                elif kind == "listen_stopped":
                    self.listen_button.configure(text="▶   Начать слушать", fg_color=ACCENT)
        except queue.Empty:
            pass
        self.root.after(120, self._poll_events)

    def close(self):
        self._is_exiting = True
        self.listening = False
        for timer in self.active_timers:
            try:
                timer.cancel()
            except Exception:
                pass
        if self.confirmation_timer:
            self.confirmation_timer.cancel()
            self.confirmation_timer = None
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if os.name != "nt":
        raise SystemExit("Приложение предназначено для Windows 10/11.")
    VoiceAssistantApp().run()