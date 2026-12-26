import os, sys, json, queue, threading, subprocess, urllib.parse, webbrowser, ctypes
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import sounddevice as sd
from vosk import Model, KaldiRecognizer
import pyttsx3

APP_NAME = "Голосовой помощник"
MODEL_REL = Path("models") / "vosk-model-small-ru-0.22"
ALIASES = {
    "блокнот":"notepad.exe", "калькулятор":"calc.exe", "проводник":"explorer.exe",
    "диспетчер задач":"taskmgr.exe", "paint":"mspaint.exe", "командная строка":"cmd.exe",
    "powershell":"powershell.exe", "панель управления":"control.exe",
    "хром":"chrome.exe", "гугл хром":"chrome.exe", "браузер":"msedge.exe",
    "телеграм":"Telegram.exe", "дискорд":"Discord.exe", "стим":"steam.exe"
}
BG="#0b1020"; PANEL="#131c30"; PANEL2="#1b2740"; ACCENT="#7c6cff"
FG="#f4f6ff"; MUTED="#9aa7c2"; GREEN="#39d9a5"

def resource_path(rel):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel

def config_path():
    root = Path(os.getenv("APPDATA", str(Path.home()))) / "VoiceAssistant"
    root.mkdir(parents=True, exist_ok=True)
    return root / "settings.json"

class VoiceAssistant:
    def __init__(self, root):
        self.root=root
        root.title(APP_NAME); root.geometry("940x680"); root.minsize(800,600); root.configure(bg=BG)
        self.events=queue.Queue(); self.audio_queue=queue.Queue(maxsize=40); self.active=False; self.model=None; self.tts_lock=threading.Lock()
        self.cfg={"assistant_name":"Алиса","wake":"алиса","rate":180,"volume":0.9,"voice":0,"microphone":"По умолчанию"}
        try: self.cfg.update(json.loads(config_path().read_text(encoding="utf-8")))
        except Exception: pass
        self.name=tk.StringVar(value=self.cfg["assistant_name"])
        self.wake=tk.StringVar(value=self.cfg.get("wake", self.cfg["assistant_name"].lower()))
        self.rate=tk.IntVar(value=int(self.cfg["rate"]))
        self.volume=tk.DoubleVar(value=float(self.cfg["volume"]))
        self.voice_name=tk.StringVar(); self.mic_name=tk.StringVar(value=self.cfg.get("microphone","По умолчанию")); self.input_devices=[]
        self._build_style(); self._build_ui()
        self.root.after(120,self._poll)
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self._set_status("Проверяю встроенную модель…", MUTED)
        threading.Thread(target=self._load_model,daemon=True).start()

    def _build_style(self):
        s=ttk.Style(); s.theme_use("clam")
        s.configure("TNotebook",background=BG,borderwidth=0)
        s.configure("TNotebook.Tab",background=PANEL,foreground=MUTED,padding=(20,11),font=("Segoe UI",10,"bold"))
        s.map("TNotebook.Tab",background=[("selected",PANEL2)],foreground=[("selected",FG)])
        s.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,foreground=FG,arrowcolor=FG,padding=8)
        s.configure("TButton",background=ACCENT,foreground="white",padding=(16,10),borderwidth=0,font=("Segoe UI",10,"bold"))
        s.map("TButton",background=[("active","#9388ff"),("disabled","#42465d")])
        s.configure("Horizontal.TScale",background=PANEL,troughcolor=PANEL2)

    def _build_ui(self):
        top=tk.Frame(self.root,bg=BG); top.pack(fill="x",padx=28,pady=(22,14))
        tk.Label(top,text="◈",font=("Segoe UI",30),fg=ACCENT,bg=BG).pack(side="left",padx=(0,12))
        title=tk.Frame(top,bg=BG); title.pack(side="left")
        tk.Label(title,text=APP_NAME,font=("Segoe UI",21,"bold"),fg=FG,bg=BG).pack(anchor="w")
        tk.Label(title,text="Управляйте компьютером голосом",font=("Segoe UI",10),fg=MUTED,bg=BG).pack(anchor="w",pady=(2,0))
        self.status=tk.Label(self.root,text="●  Загрузка…",font=("Segoe UI",10,"bold"),fg=MUTED,bg=PANEL,padx=16,pady=12,anchor="w")
        self.status.pack(fill="x",padx=28,pady=(0,14))
        self.tabs=ttk.Notebook(self.root); self.tabs.pack(fill="both",expand=True,padx=28,pady=(0,20))
        self.home=tk.Frame(self.tabs,bg=BG); self.settings=tk.Frame(self.tabs,bg=BG)
        self.tabs.add(self.home,text="  Главная  "); self.tabs.add(self.settings,text="  Настройки  ")
        hero=tk.Frame(self.home,bg=PANEL,padx=24,pady=24); hero.pack(fill="x",pady=14)
        tk.Label(hero,text="Ваш голосовой помощник",font=("Segoe UI",16,"bold"),fg=FG,bg=PANEL).pack(anchor="w")
        tk.Label(hero,text="Скажите имя ассистента, затем команду. Например: «Алиса, открой калькулятор».",
                 font=("Segoe UI",10),fg=MUTED,bg=PANEL,wraplength=780,justify="left").pack(anchor="w",pady=(8,18))
        self.listen_btn=ttk.Button(hero,text="▶   Начать слушать",command=self.toggle_listening)
        self.listen_btn.pack(anchor="w")
        tk.Label(self.home,text="ИСТОРИЯ КОМАНД",font=("Segoe UI",9,"bold"),fg=MUTED,bg=BG).pack(anchor="w",pady=(12,8))
        self.logbox=tk.Text(self.home,bg=PANEL,fg=FG,insertbackground=FG,relief="flat",font=("Segoe UI",10),
                            padx=16,pady=12,wrap="word",height=12)
        self.logbox.pack(fill="both",expand=True)
        self._log("Приложение готово. Команды можно произносить как с именем ассистента, так и без него.")
        self._build_settings()

    def _build_settings(self):
        card=tk.Frame(self.settings,bg=PANEL,padx=24,pady=20); card.pack(fill="both",expand=True,pady=14)
        tk.Label(card,text="Персонализация",font=("Segoe UI",16,"bold"),fg=FG,bg=PANEL).grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,18))
        self._field_label(card,"Имя ассистента",1)
        tk.Entry(card,textvariable=self.name,bg=PANEL2,fg=FG,insertbackground=FG,relief="flat",font=("Segoe UI",11)).grid(row=1,column=1,sticky="ew",ipady=9,padx=(18,0))
        self._field_label(card,"Фраза активации",2)
        tk.Entry(card,textvariable=self.wake,bg=PANEL2,fg=FG,insertbackground=FG,relief="flat",font=("Segoe UI",11)).grid(row=2,column=1,sticky="ew",ipady=9,padx=(18,0))
        self._field_label(card,"Голос Windows",3)
        voice_row=tk.Frame(card,bg=PANEL); voice_row.grid(row=3,column=1,sticky="ew",padx=(18,0))
        self.voice_combo=ttk.Combobox(voice_row,textvariable=self.voice_name,state="readonly")
        self.voice_combo.pack(side="left",fill="x",expand=True)
        ttk.Button(voice_row,text="▶ Проверить",command=self.preview_voice).pack(side="left",padx=(8,0))
        ttk.Button(card,text="Установить дополнительные голоса Windows",command=self.open_voice_settings).grid(row=4,column=1,sticky="w",padx=(18,0),pady=(4,8))
        self._field_label(card,"Микрофон",5)
        mic_row=tk.Frame(card,bg=PANEL); mic_row.grid(row=5,column=1,sticky="ew",padx=(18,0))
        self.mic_combo=ttk.Combobox(mic_row,textvariable=self.mic_name,state="readonly")
        self.mic_combo.pack(side="left",fill="x",expand=True)
        ttk.Button(mic_row,text="↻ Обновить",command=self.refresh_microphones).pack(side="left",padx=(8,0))
        self._field_label(card,"Скорость речи",6)
        tk.Scale(card,from_=100,to=260,orient="horizontal",variable=self.rate,bg=PANEL,fg=FG,troughcolor=PANEL2,
                 highlightthickness=0,activebackground=ACCENT).grid(row=6,column=1,sticky="ew",padx=(18,0))
        self._field_label(card,"Громкость речи",7)
        tk.Scale(card,from_=0.1,to=1,resolution=0.05,orient="horizontal",variable=self.volume,bg=PANEL,fg=FG,
                 troughcolor=PANEL2,highlightthickness=0,activebackground=ACCENT).grid(row=7,column=1,sticky="ew",padx=(18,0))
        ttk.Button(card,text="Сохранить настройки",command=self.save_settings).grid(row=8,column=1,sticky="w",pady=(18,0))
        card.columnconfigure(1,weight=1)
        tk.Label(card,text="Изменения имени и фразы активации применяются сразу после сохранения.",
                 bg=PANEL,fg=MUTED,font=("Segoe UI",9),wraplength=700).grid(row=9,column=0,columnspan=2,sticky="w",pady=(18,0))

    def _field_label(self, parent, text, row):
        tk.Label(parent,text=text,bg=PANEL,fg=MUTED,font=("Segoe UI",10)).grid(row=row,column=0,sticky="w",pady=11)

    def _load_model(self):
        try:
            path=resource_path(MODEL_REL)
            if not path.is_dir(): raise FileNotFoundError("Встроенная модель не найдена в EXE.")
            self.model=Model(str(path))
            self.events.put(("status",("Модель загружена · микрофон выключен",GREEN)))
            self.events.put(("voices",None))
        except Exception as e: self.events.put(("error","Не удалось загрузить модель речи: "+str(e)))

    def _voices(self):
        try:
            engine=pyttsx3.init()
            voices=engine.getProperty("voices") or []
            names=[v.name for v in voices]
            self.voice_data=[(v.id,v.name) for v in voices]
            self.voice_combo["values"]=names
            idx=min(max(0,int(self.cfg.get("voice",0))),max(0,len(names)-1))
            if names: self.voice_name.set(names[idx])
            engine.stop()
            self.refresh_microphones()
        except Exception as e: self._log("Не удалось получить системные голоса: "+str(e))

    def refresh_microphones(self):
        try:
            self.input_devices=[]
            for i,d in enumerate(sd.query_devices()):
                if int(d.get("max_input_channels",0))>0:
                    label=f"{d['name']} (устройство {i})"
                    self.input_devices.append((i,label))
            labels=["По умолчанию"]+[label for _,label in self.input_devices]
            self.mic_combo["values"]=labels
            if self.mic_name.get() not in labels: self.mic_name.set("По умолчанию")
            self._log(f"Найдено микрофонов: {len(self.input_devices)}")
        except Exception as e:
            self._log("Не удалось получить список микрофонов: "+str(e))

    def open_voice_settings(self):
        try: os.startfile("ms-settings:speech")
        except Exception: self._log("Откройте Параметры Windows → Время и язык → Речь, чтобы установить дополнительные голоса.")

    def preview_voice(self):
        self.save_settings(speak=False)
        self._say("Привет! Так звучит мой выбранный голос.")

    def save_settings(self, speak=True):
        assistant_name=self.name.get().strip() or "Ассистент"
        wake=self.wake.get().strip().lower() or assistant_name.lower()
        self.name.set(assistant_name); self.wake.set(wake)
        voice_idx=next((i for i,v in enumerate(getattr(self,"voice_data",[])) if v[1]==self.voice_name.get()),0)
        self.cfg={"assistant_name":assistant_name,"wake":wake,"rate":self.rate.get(),
                  "volume":self.volume.get(),"voice":voice_idx,"microphone":self.mic_name.get()}
        try:
            config_path().write_text(json.dumps(self.cfg,ensure_ascii=False,indent=2),encoding="utf-8")
            self._log("Настройки сохранены.")
            if speak: self._say("Настройки сохранены.")
        except Exception as e: messagebox.showerror("Ошибка",str(e))

    def _set_status(self,text,color):
        self.status.config(text="●  "+text,fg=color)

    def _log(self,text):
        self.logbox.insert("end",text+"\n"); self.logbox.see("end")

    def _poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=="status": self._set_status(*data)
                elif kind=="voices": self._voices()
                elif kind=="error": self._set_status("Ошибка загрузки модели", "#ff7777"); self._log(data); messagebox.showerror("Ошибка",data)
                elif kind=="heard": self._handle_command(data)
                elif kind=="log": self._log(data)
        except queue.Empty: pass
        self.root.after(120,self._poll)

    def toggle_listening(self):
        if self.active:
            self.active=False; self._set_status("Микрофон выключен",MUTED); self.listen_btn.config(text="▶   Начать слушать"); return
        if not self.model:
            messagebox.showwarning("Подождите","Модель речи ещё загружается."); return
        self.active=True; self._set_status("Слушаю вас…",GREEN); self.listen_btn.config(text="■   Остановить")
        threading.Thread(target=self._listen,daemon=True).start()

    def _listen(self):
        try:
            device_choice=self.mic_name.get()
            device_index=next((i for i,label in self.input_devices if label==device_choice),None) if device_choice!="По умолчанию" else None
            device=sd.query_devices(device_index, "input") if device_index is not None else sd.query_devices(kind="input")
            rate=int(device["default_samplerate"])
            rec=KaldiRecognizer(self.model,rate)
            def callback(indata,frames,time_info,status):
                if self.active:
                    try:self.audio_queue.put_nowait(bytes(indata))
                    except queue.Full:pass
            with sd.RawInputStream(device=device_index,samplerate=rate,blocksize=8000,dtype="int16",channels=1,callback=callback):
                self.events.put(("log","Микрофон подключён."))
                while self.active:
                    try: data=self.audio_queue.get(timeout=.35)
                    except queue.Empty: continue
                    if rec.AcceptWaveform(data):
                        phrase=json.loads(rec.Result()).get("text","").strip()
                        if phrase:self.events.put(("heard",phrase))
        except Exception as e:
            self.events.put(("log","Ошибка микрофона: "+str(e)))
            self.events.put(("status",("Микрофон недоступен", "#ff7777")))
            self.active=False

    def _say(self,text):
        def worker():
            with self.tts_lock:
                try:
                    engine=pyttsx3.init()
                    engine.setProperty("rate",int(self.rate.get()))
                    engine.setProperty("volume",float(self.volume.get()))
                    voices=getattr(self,"voice_data",[])
                    if voices:
                        idx=next((i for i,v in enumerate(voices) if v[1]==self.voice_name.get()),int(self.cfg.get("voice",0)))
                        engine.setProperty("voice",voices[min(idx,len(voices)-1)][0])
                    engine.say(text); engine.runAndWait(); engine.stop()
                except Exception as e:self.events.put(("log","Ошибка озвучивания: "+str(e)))
        threading.Thread(target=worker,daemon=True).start()

    def _handle_command(self, phrase):
        self._log("Распознано: "+phrase)
        wake=self.wake.get().strip().lower()
        normalized=phrase.lower().strip(" .,!?;:")
        command=normalized
        if wake and normalized.startswith(wake):
            command=normalized[len(wake):].strip(" ,.!?;:")
        # Команды принимаются и без обращения по имени ассистента.
        if not command:
            self._say("Да, я слушаю."); return
        if command in ("привет","здравствуй","ты тут"):
            self._say("Привет! Чем помочь?"); return
        if "громче" in command: self._media_key(0xAF,5); self._say("Громкость увеличена."); return
        if "тише" in command: self._media_key(0xAE,5); self._say("Громкость уменьшена."); return
        if any(x in command for x in ("выключи звук","без звука","включи звук")): self._media_key(0xAD); return
        if any(x in command for x in ("пауза","продолжи","останови музыку")): self._media_key(0xB3); return
        if "следующий трек" in command: self._media_key(0xB0); return
        if "предыдущий трек" in command: self._media_key(0xB1); return
        if command=="отмени выключение":
            subprocess.run(["shutdown","/a"],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)); self._say("Отмена отправлена."); return
        if command=="выключи компьютер":
            self._say("Выключаю компьютер через десять секунд."); subprocess.Popen(["shutdown","/s","/t","10"],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)); return
        for prefix in ("открой ","запусти ","включи "):
            if command.startswith(prefix):
                app=command[len(prefix):].strip()
                try: os.startfile(ALIASES.get(app,app)); self._say("Открываю "+app)
                except Exception:self._say("Не удалось открыть "+app)
                return
        for prefix in ("загугли ","найди в интернете ","поиск "):
            if command.startswith(prefix):
                query=command[len(prefix):]; webbrowser.open("https://www.google.com/search?q="+urllib.parse.quote(query)); self._say("Ищу в интернете."); return
        for prefix in ("найди на ютубе ","ютуб "):
            if command.startswith(prefix):
                query=command[len(prefix):]; webbrowser.open("https://www.youtube.com/results?search_query="+urllib.parse.quote(query)); self._say("Ищу на YouTube."); return
        self._say("Я пока не знаю такую команду. Попробуйте открыть программу или найти что-нибудь в интернете.")

    @staticmethod
    def _media_key(key,count=1):
        for _ in range(count):
            ctypes.windll.user32.keybd_event(key,0,0,0)
            ctypes.windll.user32.keybd_event(key,0,2,0)

    def close(self):
        self.active=False; self.root.destroy()

if __name__=="__main__":
    if os.name!="nt": raise SystemExit("Приложение предназначено для Windows 10/11.")
    root=tk.Tk(); app=VoiceAssistant(root); root.mainloop()
