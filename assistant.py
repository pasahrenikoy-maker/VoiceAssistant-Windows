import os, sys, json, queue, threading, subprocess, urllib.parse, webbrowser, ctypes, shutil, re, time, io, wave, audioop
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sounddevice as sd
from vosk import Model, KaldiRecognizer
import pyttsx3

APP_NAME = "Голосовой помощник"
MODEL_REL = Path("models") / "vosk-model-small-ru-0.22"
BG="#0b1020"; PANEL="#121b2e"; PANEL2="#1a2740"; ACCENT="#7667ff"; FG="#f4f6ff"; MUTED="#94a3bd"; GREEN="#39d9a5"
APP_ALIASES={
 "блокнот":"notepad.exe","калькулятор":"calc.exe","проводник":"explorer.exe","диспетчер задач":"taskmgr.exe",
 "paint":"mspaint.exe","паинт":"mspaint.exe","командная строка":"cmd.exe","powershell":"powershell.exe",
 "панель управления":"control.exe","хром":"chrome.exe","гугл хром":"chrome.exe","браузер":"msedge.exe",
 "телеграм":"Telegram.exe","дискорд":"Discord.exe","стим":"steam.exe","word":"winword.exe","ворд":"winword.exe",
 "excel":"excel.exe","эксель":"excel.exe"
}
SITES={"ютуб":"https://youtube.com","youtube":"https://youtube.com","гугл":"https://google.com",
 "google":"https://google.com","почта":"https://mail.google.com","gmail":"https://mail.google.com",
 "вк":"https://vk.com","вконтакте":"https://vk.com","чат гпт":"https://chatgpt.com","chatgpt":"https://chatgpt.com",
 "гитхаб":"https://github.com","github":"https://github.com","яндекс":"https://ya.ru"}

def resource_path(rel):
    return Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))/rel

def app_data():
    p=Path(os.getenv("APPDATA",str(Path.home())))/"VoiceAssistant"
    p.mkdir(parents=True,exist_ok=True)
    return p

def config_path(): return app_data()/"settings.json"
def voice_dir():
    p=app_data()/"voices"; p.mkdir(parents=True,exist_ok=True); return p

class VoiceAssistant:
    def __init__(self,root):
        self.root=root; root.title(APP_NAME); root.geometry("1120x760"); root.minsize(900,650); root.configure(bg=BG)
        self.events=queue.Queue(); self.audio_queue=queue.Queue(maxsize=80); self.active=False; self.model=None
        self.tts_lock=threading.Lock(); self.voice_data=[]; self.input_devices=[]; self.piper_voice=None
        self.cfg={"assistant_name":"JARVIS","wake":"джарвис","rate":180,"volume":0.9,"voice":"Windows: default","microphone":"По умолчанию","mic_gain":1.6}
        try:self.cfg.update(json.loads(config_path().read_text(encoding="utf-8")))
        except Exception:pass
        self.name=tk.StringVar(value=self.cfg["assistant_name"]); self.wake=tk.StringVar(value=self.cfg.get("wake","джарвис"))
        self.rate=tk.IntVar(value=int(self.cfg.get("rate",180))); self.volume=tk.DoubleVar(value=float(self.cfg.get("volume",.9))); self.mic_gain=tk.DoubleVar(value=float(self.cfg.get("mic_gain",1.6)))
        self.voice_name=tk.StringVar(value=self.cfg.get("voice","")); self.mic_name=tk.StringVar(value=self.cfg.get("microphone","По умолчанию"))
        self._style(); self._build_ui(); self.root.after(120,self._poll); self.root.protocol("WM_DELETE_WINDOW",self.close)
        self._set_status("Загрузка речевой модели",MUTED)
        threading.Thread(target=self._load_model,daemon=True).start()

    def _style(self):
        s=ttk.Style(); s.theme_use("clam")
        s.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,foreground=FG,arrowcolor=FG,padding=9)
        s.map("TCombobox",fieldbackground=[("readonly",PANEL2)],foreground=[("readonly",FG)])
        s.configure("TButton",background=ACCENT,foreground="white",padding=(14,9),borderwidth=0,font=("Segoe UI",10,"bold"))
        s.map("TButton",background=[("active","#9287ff")])
        s.configure("Horizontal.TScale",background=PANEL,troughcolor=PANEL2)

    def _button(self,parent,text,command,bg=ACCENT):
        return tk.Button(parent,text=text,command=command,bg=bg,fg="white",activebackground="#9287ff",
                         activeforeground="white",relief="flat",bd=0,font=("Segoe UI",10,"bold"),padx=15,pady=10,cursor="hand2")

    def _card(self,parent,padx=20,pady=18):
        return tk.Frame(parent,bg=PANEL,highlightthickness=1,highlightbackground="#23304a",padx=padx,pady=pady)

    def _build_ui(self):
        self.shell=tk.Frame(self.root,bg=BG); self.shell.pack(fill="both",expand=True)
        side=tk.Frame(self.shell,bg="#0e1627",width=218); side.pack(side="left",fill="y"); side.pack_propagate(False)
        tk.Label(side,text="◈",font=("Segoe UI",32,"bold"),fg=ACCENT,bg="#0e1627").pack(anchor="w",padx=24,pady=(24,0))
        tk.Label(side,text="VOICE  /  DESK",font=("Segoe UI",11,"bold"),fg=FG,bg="#0e1627").pack(anchor="w",padx=24,pady=(0,26))
        self.nav={}
        for key,label in [("home","⌂   Главная"),("commands","✦   Возможности"),("voices","♫   Голоса"),("settings","⚙   Настройки")]:
            b=tk.Button(side,text=label,command=lambda k=key:self.show_page(k),anchor="w",bg="#1b2740" if key=="home" else "#0e1627",
                        fg=FG if key=="home" else MUTED,activebackground="#1b2740",activeforeground=FG,relief="flat",bd=0,
                        font=("Segoe UI",11,"bold"),padx=20,pady=14,cursor="hand2")
            b.pack(fill="x",padx=12,pady=3); self.nav[key]=b
        bottom=tk.Frame(side,bg="#0e1627"); bottom.pack(side="bottom",fill="x",padx=20,pady=22)
        tk.Label(bottom,text="OFFLINE SPEECH ENGINE",bg="#0e1627",fg=MUTED,font=("Segoe UI",8,"bold")).pack(anchor="w")
        tk.Label(bottom,text="Windows 10 / 11",bg="#0e1627",fg="#64748b",font=("Segoe UI",9)).pack(anchor="w",pady=(4,0))
        self.main=tk.Frame(self.shell,bg=BG); self.main.pack(side="left",fill="both",expand=True,padx=26,pady=22)
        head=tk.Frame(self.main,bg=BG); head.pack(fill="x",pady=(0,18))
        self.page_title=tk.Label(head,text="Главная",font=("Segoe UI",23,"bold"),fg=FG,bg=BG); self.page_title.pack(side="left")
        self.status=tk.Label(head,text="●  Загрузка…",font=("Segoe UI",9,"bold"),fg=MUTED,bg=PANEL,padx=14,pady=10); self.status.pack(side="right")
        self.pages={}
        for k in ("home","commands","voices","settings"):
            self.pages[k]=tk.Frame(self.main,bg=BG)
        self._home_page(); self._commands_page(); self._voices_page(); self._settings_page(); self.show_page("home")

    def show_page(self,key):
        for p in self.pages.values():p.pack_forget()
        self.pages[key].pack(fill="both",expand=True)
        names={"home":"Главная","commands":"Возможности","voices":"Голоса ассистента","settings":"Настройки"}
        self.page_title.config(text=names[key])
        for k,b in self.nav.items():b.config(bg="#1b2740" if k==key else "#0e1627",fg=FG if k==key else MUTED)

    def _home_page(self):
        p=self.pages["home"]
        hero=self._card(p,26,24); hero.pack(fill="x",pady=(0,14))
        tk.Label(hero,text="Ваш компьютер. Ваш голос. Ваши правила.",font=("Segoe UI",19,"bold"),fg=FG,bg=PANEL).pack(anchor="w")
        tk.Label(hero,text="Говорите обычными фразами — помощник распознаёт команды офлайн и выполняет действия в Windows.",
                 font=("Segoe UI",10),fg=MUTED,bg=PANEL,wraplength=730,justify="left").pack(anchor="w",pady=(8,18))
        row=tk.Frame(hero,bg=PANEL); row.pack(fill="x")
        self.listen_btn=self._button(row,"▶   Начать слушать",self.toggle_listening); self.listen_btn.pack(side="left")
        self._button(row,"Настроить помощника",lambda:self.show_page("settings"),"#263550").pack(side="left",padx=10)
        stats=tk.Frame(p,bg=BG); stats.pack(fill="x",pady=(0,14))
        for title,desc in [("ОФЛАЙН РАСПОЗНАВАНИЕ","Русская модель Vosk"),("УПРАВЛЕНИЕ ПК","Программы, сайты, клавиши"),("ВАШ ГОЛОС","Windows и модели Piper")]:
            c=self._card(stats,15,14); c.pack(side="left",fill="both",expand=True,padx=(0,10))
            tk.Label(c,text=title,font=("Segoe UI",8,"bold"),fg=ACCENT,bg=PANEL).pack(anchor="w")
            tk.Label(c,text=desc,font=("Segoe UI",10,"bold"),fg=FG,bg=PANEL).pack(anchor="w",pady=(6,0))
        logcard=self._card(p,18,14); logcard.pack(fill="both",expand=True)
        tk.Label(logcard,text="ЖУРНАЛ РАСПОЗНАВАНИЯ",font=("Segoe UI",9,"bold"),fg=MUTED,bg=PANEL).pack(anchor="w",pady=(0,8))
        self.logbox=tk.Text(logcard,bg="#0d1525",fg=FG,insertbackground=FG,relief="flat",font=("Segoe UI",10),
                            padx=14,pady=12,wrap="word",height=10,bd=0)
        self.logbox.pack(fill="both",expand=True)
        self._log("Помощник запущен. Для начала нажмите «Начать слушать».")

    def _commands_page(self):
        p=self.pages["commands"]
        card=self._card(p,22,20); card.pack(fill="both",expand=True)
        tk.Label(card,text="Что я умею",font=("Segoe UI",17,"bold"),fg=FG,bg=PANEL).pack(anchor="w",pady=(0,12))
        examples=[
          ("Программы","«Открой калькулятор», «Запусти Telegram», «Открой Word»"),
          ("Сайты","«Открой YouTube», «Открой сайт github.com», «Перейди на chatgpt.com»"),
          ("Поиск","«Найди в интернете рецепт блинов», «Найди на YouTube музыку»"),
          ("Текст и клавиатура","«Введи текст Привет, как дела», «Нажми Ctrl C», «Покажи рабочий стол»"),
          ("Управление Windows","«Громче», «Тише», «Выключи звук», «Заблокируй компьютер»"),
          ("Мультимедиа","«Пауза», «Следующий трек», «Предыдущий трек»")]
        for title,desc in examples:
            r=tk.Frame(card,bg=PANEL); r.pack(fill="x",pady=8)
            tk.Label(r,text=title,width=22,anchor="w",font=("Segoe UI",10,"bold"),fg=ACCENT,bg=PANEL).pack(side="left")
            tk.Label(r,text=desc,anchor="w",font=("Segoe UI",10),fg=FG,bg=PANEL,wraplength=650,justify="left").pack(side="left",fill="x",expand=True)

    def _voices_page(self):
        p=self.pages["voices"]
        card=self._card(p,22,20); card.pack(fill="x",pady=(0,14))
        tk.Label(card,text="Выберите голос",font=("Segoe UI",16,"bold"),fg=FG,bg=PANEL).pack(anchor="w")
        tk.Label(card,text="Можно использовать голоса, установленные в Windows, или импортировать модель Piper.",
                 font=("Segoe UI",10),fg=MUTED,bg=PANEL).pack(anchor="w",pady=(6,14))
        self.voice_combo=ttk.Combobox(card,textvariable=self.voice_name,state="readonly"); self.voice_combo.pack(fill="x",pady=(0,12))
        row=tk.Frame(card,bg=PANEL); row.pack(fill="x")
        self._button(row,"▶  Прослушать",self.preview_voice).pack(side="left")
        self._button(row,"＋  Импортировать голос Piper",self.import_voice,"#263550").pack(side="left",padx=10)
        self._button(row,"Обновить список",self.refresh_voices,"#263550").pack(side="left")
        tk.Label(card,text="Формат: файл .onnx и файл .onnx.json с таким же именем. Например voice.onnx + voice.onnx.json.",
                 font=("Segoe UI",9),fg=MUTED,bg=PANEL,wraplength=750,justify="left").pack(anchor="w",pady=(16,0))
        info=self._card(p,22,18); info.pack(fill="x")
        tk.Label(info,text="Где взять голосовые модели?",font=("Segoe UI",12,"bold"),fg=FG,bg=PANEL).pack(anchor="w")
        tk.Label(info,text="Используйте совместимые модели Piper из доверенных источников. Импорт добавляет модель в локальную папку приложения; исходные файлы не отправляются в интернет.",
                 font=("Segoe UI",10),fg=MUTED,bg=PANEL,wraplength=760,justify="left").pack(anchor="w",pady=(8,0))

    def _settings_page(self):
        p=self.pages["settings"]
        card=self._card(p,22,18); card.pack(fill="both",expand=True)
        tk.Label(card,text="Персонализация",font=("Segoe UI",16,"bold"),fg=FG,bg=PANEL).grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,12))
        self._label(card,"Имя помощника",1)
        self._entry(card,self.name,1)
        self._label(card,"Фраза активации",2)
        self._entry(card,self.wake,2)
        self._label(card,"Микрофон",3)
        mr=tk.Frame(card,bg=PANEL); mr.grid(row=3,column=1,sticky="ew",padx=(16,0),pady=8)
        self.mic_combo=ttk.Combobox(mr,textvariable=self.mic_name,state="readonly"); self.mic_combo.pack(side="left",fill="x",expand=True)
        self._button(mr,"↻",self.refresh_microphones,"#263550").pack(side="left",padx=(8,0))
        self._label(card,"Скорость речи",4)
        tk.Scale(card,from_=100,to=260,orient="horizontal",variable=self.rate,bg=PANEL,fg=FG,troughcolor=PANEL2,highlightthickness=0,activebackground=ACCENT).grid(row=4,column=1,sticky="ew",padx=(16,0))
        self._label(card,"Громкость речи",5)
        tk.Scale(card,from_=0.1,to=1,resolution=.05,orient="horizontal",variable=self.volume,bg=PANEL,fg=FG,troughcolor=PANEL2,highlightthickness=0,activebackground=ACCENT).grid(row=5,column=1,sticky="ew",padx=(16,0))
        self._label(card,"Усиление микрофона",6)
        tk.Scale(card,from_=1.0,to=3.0,resolution=.1,orient="horizontal",variable=self.mic_gain,bg=PANEL,fg=FG,troughcolor=PANEL2,highlightthickness=0,activebackground=ACCENT).grid(row=6,column=1,sticky="ew",padx=(16,0))
        self._button(card,"Сохранить настройки",self.save_settings).grid(row=7,column=1,sticky="w",pady=(18,0))
        card.columnconfigure(1,weight=1)
    def _label(self,p,t,r):tk.Label(p,text=t,bg=PANEL,fg=MUTED,font=("Segoe UI",10)).grid(row=r,column=0,sticky="w",pady=9)
    def _entry(self,p,v,r):tk.Entry(p,textvariable=v,bg=PANEL2,fg=FG,insertbackground=FG,relief="flat",font=("Segoe UI",11),bd=0).grid(row=r,column=1,sticky="ew",ipady=9,padx=(16,0),pady=6)

    def _load_model(self):
        try:
            path=resource_path(MODEL_REL)
            if not path.is_dir():raise FileNotFoundError("Не найдена встроенная модель распознавания.")
            self.model=Model(str(path)); self.events.put(("status",("Речевая модель готова",GREEN)))
            self.events.put(("init",None))
        except Exception as e:self.events.put(("error","Ошибка модели речи: "+str(e)))

    def _init_devices(self):
        self.refresh_microphones(); self.refresh_voices()

    def refresh_microphones(self):
        try:
            self.input_devices=[]
            for i,d in enumerate(sd.query_devices()):
                if int(d.get("max_input_channels",0))>0:self.input_devices.append((i,f"{d['name']}  ·  #{i}"))
            vals=["По умолчанию"]+[x[1] for x in self.input_devices]
            self.mic_combo["values"]=vals
            if self.mic_name.get() not in vals:self.mic_name.set("По умолчанию")
            self._log(f"Микрофонов обнаружено: {len(self.input_devices)}")
        except Exception as e:self._log("Ошибка списка микрофонов: "+str(e))

    def refresh_voices(self):
        vals=[]
        try:
            eng=pyttsx3.init()
            for v in eng.getProperty("voices") or []:vals.append(("Windows",v.id,v.name))
            eng.stop()
        except Exception as e:self._log("Системные голоса недоступны: "+str(e))
        for model in voice_dir().glob("*.onnx"):
            if model.with_suffix(".onnx.json").exists():vals.append(("Piper",str(model),model.stem))
        self.voice_data=vals
        labels=[f"{a}: {n}" for a,_,n in vals]
        self.voice_combo["values"]=labels
        current=self.voice_name.get()
        if current not in labels and labels:self.voice_name.set(labels[0])
        elif not labels:self.voice_name.set("Голоса не найдены")
        self.cfg["voice"]=self.voice_name.get()

    def import_voice(self):
        model=filedialog.askopenfilename(title="Выберите модель голоса Piper",filetypes=[("Модель Piper","*.onnx")])
        if not model:return
        src=Path(model); cfg=src.with_suffix(src.suffix+".json")
        if not cfg.exists():
            messagebox.showerror("Не найден файл конфигурации",f"Рядом с моделью должен быть файл:\n{cfg.name}"); return
        try:
            shutil.copy2(src,voice_dir()/src.name); shutil.copy2(cfg,voice_dir()/cfg.name)
            self.refresh_voices()
            target=next((x for x in self.voice_combo["values"] if x.endswith(": "+src.stem)),None)
            if target:self.voice_name.set(target)
            self.save_settings(speak=False)
            messagebox.showinfo("Голос добавлен","Модель импортирована. Выберите её в списке и нажмите «Прослушать».")
        except Exception as e:messagebox.showerror("Ошибка импорта",str(e))

    def preview_voice(self):
        self.save_settings(speak=False); self._say("Здравствуйте! Это выбранный голос вашего помощника.")

    def save_settings(self,speak=True):
        self.cfg.update({"assistant_name":self.name.get().strip() or "Помощник","wake":self.wake.get().strip().lower(),
                         "rate":self.rate.get(),"volume":self.volume.get(),"voice":self.voice_name.get(),"microphone":self.mic_name.get(),"mic_gain":float(self.mic_gain.get())})
        self.name.set(self.cfg["assistant_name"])
        try:config_path().write_text(json.dumps(self.cfg,ensure_ascii=False,indent=2),encoding="utf-8"); self._log("Настройки сохранены.")
        except Exception as e:messagebox.showerror("Ошибка",str(e))
        if speak:self._say("Настройки сохранены.")

    def _set_status(self,t,c):self.status.config(text="●  "+t,fg=c)
    def _log(self,t):
        if hasattr(self,"logbox"):self.logbox.insert("end",t+"\n");self.logbox.see("end")

    def _poll(self):
        try:
            while True:
                k,d=self.events.get_nowait()
                if k=="status":self._set_status(*d)
                elif k=="init":self._init_devices()
                elif k=="error":self._set_status("Ошибка", "#ff7070"); self._log(d); messagebox.showerror("Ошибка",d)
                elif k=="heard":self._handle_command(d)
                elif k=="log":self._log(d)
        except queue.Empty:pass
        self.root.after(120,self._poll)

    def toggle_listening(self):
        if self.active:
            self.active=False; self._set_status("Микрофон выключен",MUTED); self.listen_btn.config(text="▶   Начать слушать"); return
        if not self.model:messagebox.showwarning("Подождите","Речевая модель ещё загружается.");return
        self.active=True; self._set_status("Слушаю вас",GREEN); self.listen_btn.config(text="■   Остановить прослушивание")
        threading.Thread(target=self._listen,daemon=True).start()

    def _listen(self):
        try:
            choice=self.mic_name.get(); idx=next((i for i,n in self.input_devices if n==choice),None) if choice!="По умолчанию" else None
            dev=sd.query_devices(idx,"input") if idx is not None else sd.query_devices(kind="input")
            input_rate=int(dev["default_samplerate"]); target_rate=16000
            rec=KaldiRecognizer(self.model,target_rate)
            try:
                rec.SetWords(True)
                rec.SetPartialWords(True)
                rec.SetEndpointerMode(2)
            except Exception:pass
            gain=max(1.0,min(3.0,float(self.mic_gain.get())))
            resample_state=None
            def callback(data,frames,ti,status):
                if self.active:
                    try:self.audio_queue.put_nowait(bytes(data))
                    except queue.Full:
                        try:self.audio_queue.get_nowait()
                        except queue.Empty:pass
                        try:self.audio_queue.put_nowait(bytes(data))
                        except queue.Full:pass
            with sd.RawInputStream(device=idx,samplerate=input_rate,blocksize=4096,dtype="int16",channels=1,callback=callback):
                self.events.put(("log",f"Микрофон подключён: {input_rate} Гц → 16000 Гц, усиление {gain:.1f}×. Говорите."))
                while self.active:
                    try:data=self.audio_queue.get(timeout=.25)
                    except queue.Empty:continue
                    if input_rate!=target_rate:
                        data,resample_state=audioop.ratecv(data,2,1,input_rate,target_rate,resample_state)
                    if gain>1.01:data=audioop.mul(data,2,gain)
                    if rec.AcceptWaveform(data):
                        phrase=json.loads(rec.Result()).get("text","").strip()
                        if phrase:self.events.put(("heard",phrase))
        except Exception as e:
            self.events.put(("log","Ошибка микрофона: "+str(e)));self.events.put(("status",("Проверьте микрофон","#ff7070")));self.active=False

    def _say(self,text):
        # The assistant only speaks the short acknowledgement after a successful app launch.
        # The dedicated preview button remains available for testing the selected voice.
        if text.strip().lower() not in ("сделал", "сделал.", "здравствуйте! это выбранный голос вашего помощника."):
            return
        def work():
            with self.tts_lock:
                try:
                    choice=self.voice_name.get()
                    selected=next((v for v in self.voice_data if f"{v[0]}: {v[2]}"==choice),None)
                    if selected and selected[0]=="Piper":
                        from piper import PiperVoice
                        if not self.piper_voice or getattr(self,"piper_path",None)!=selected[1]:
                            self.piper_voice=PiperVoice.load(selected[1]); self.piper_path=selected[1]
                        buff=io.BytesIO(); self.piper_voice.synthesize_wav("Сделал." if text.strip().lower() in ("сделал","сделал.") else text,buff)
                        import winsound
                        winsound.PlaySound(buff.getvalue(),winsound.SND_MEMORY)
                    else:
                        eng=pyttsx3.init(); eng.setProperty("rate",int(self.rate.get())); eng.setProperty("volume",float(self.volume.get()))
                        if selected:eng.setProperty("voice",selected[1])
                        eng.say("Сделал." if text.strip().lower() in ("сделал","сделал.") else text);eng.runAndWait();eng.stop()
                except Exception as e:self.events.put(("log","Ошибка голоса: "+str(e)))
        threading.Thread(target=work,daemon=True).start()

    def _open_site(self,target):
        target=target.strip().rstrip(".,!?")
        if target in SITES:url=SITES[target]
        elif re.match(r"^https?://",target,re.I):url=target
        elif "." in target and " " not in target:url="https://"+target
        else:url="https://www.google.com/search?q="+urllib.parse.quote(target)
        webbrowser.open(url)

    def _launch(self,name):
        key=name.strip().lower()
        if key in SITES:self._open_site(key);return True
        app=APP_ALIASES.get(key,name.strip())
        try:
            if os.path.isabs(app) and os.path.exists(app):os.startfile(app)
            elif shutil.which(app):subprocess.Popen([app],shell=False)
            else:
                # Match common Start Menu shortcuts without executing arbitrary shell text.
                roots=[Path(os.getenv("APPDATA",""))/"Microsoft/Windows/Start Menu/Programs",
                       Path(os.getenv("PROGRAMDATA",""))/"Microsoft/Windows/Start Menu/Programs"]
                found=None
                for root in roots:
                    if root.exists():
                        for p in root.rglob("*.lnk"):
                            if key in p.stem.lower():found=p;break
                    if found:break
                if found:os.startfile(found)
                else:return False
            self._say("Сделал.");return True
        except Exception:return False

    def _handle_command(self,phrase):
        self._log("Распознано: "+phrase)
        cmd=phrase.lower().strip(" .,!?;:")
        cmd=cmd.replace("телеграмм","телеграм").replace("ватсап","whatsapp").replace("джарвиса","джарвис").replace("джарвису","джарвис")
        wake=self.wake.get().strip().lower()
        if wake and cmd.startswith(wake):cmd=cmd[len(wake):].strip(" ,.!?;:")
        if not cmd:return
        if cmd in ("привет","здравствуй","ты тут"):self._log("Команда активации распознана.");return
        for prefix in ("открой сайт ","перейди на сайт ","открой ","перейди на ","зайди на "):
            if cmd.startswith(prefix):
                target=cmd[len(prefix):].strip()
                if target.startswith("сайт "):target=target[5:]
                if target in SITES or "." in target or prefix!="открой ":self._open_site(target);return
                if self._launch(target):return
                self._say("Не нашла такую программу. Попробуйте назвать сайт или точное имя приложения.");return
        for prefix in ("запусти ","включи программу "):
            if cmd.startswith(prefix):
                target=cmd[len(prefix):].strip()
                if not self._launch(target):self._say("Не удалось найти программу "+target)
                return
        for prefix in ("найди в интернете ","загугли ","поиск "):
            if cmd.startswith(prefix):
                q=cmd[len(prefix):];webbrowser.open("https://www.google.com/search?q="+urllib.parse.quote(q));self._say("Ищу в интернете.");return
        for prefix in ("найди на ютубе ","ютуб "):
            if cmd.startswith(prefix):
                q=cmd[len(prefix):];webbrowser.open("https://www.youtube.com/results?search_query="+urllib.parse.quote(q));self._say("Ищу на YouTube.");return
        if cmd.startswith("введи текст "):
            txt=cmd[len("введи текст "):]
            try:
                import pyautogui;pyautogui.write(txt,interval=.015);self._say("Текст введён.")
            except Exception:self._say("Не удалось ввести текст.")
            return
        if cmd.startswith("нажми "):
            keys=cmd[len("нажми "):].replace("контрол","ctrl").replace("контрл","ctrl").replace("шифт","shift").replace("альт","alt")
            mapping={"энтер":"enter","ввод":"enter","пробел":"space","удалить":"delete","эскейп":"esc","таб":"tab","виндовс":"win"}
            parts=[mapping.get(x.strip(),x.strip()) for x in keys.replace(" плюс ","+").replace(" ","+").split("+")]
            allowed={"ctrl","shift","alt","win","enter","space","delete","backspace","esc","tab","a","c","v","x","z","s","f","w","t","d","r"}
            if all(x in allowed for x in parts):
                try:
                    import pyautogui;pyautogui.hotkey(*parts);self._say("Готово.")
                except Exception:self._say("Не удалось выполнить сочетание.")
            else:self._say("Это сочетание клавиш не разрешено.")
            return
        if cmd in ("покажи рабочий стол","сверни все окна"):
            self._key_combo(0x5B,0x44);self._say("Рабочий стол открыт.");return
        if cmd=="заблокируй компьютер":
            if messagebox.askyesno("Подтверждение","Заблокировать компьютер?"):ctypes.windll.user32.LockWorkStation()
            return
        if cmd in ("выключи компьютер","перезагрузи компьютер"):
            action="/s" if "выключи" in cmd else "/r"
            if messagebox.askyesno("Подтверждение","Подтвердите действие: "+cmd):
                subprocess.Popen(["shutdown",action,"/t","10"],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                self._say("Команда принята. Десять секунд до выполнения.")
            return
        if cmd=="отмени выключение":
            subprocess.run(["shutdown","/a"],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0));self._say("Отмена отправлена.");return
        if "громче" in cmd:self._media(0xAF,4);self._say("Громкость увеличена.");return
        if "тише" in cmd:self._media(0xAE,4);self._say("Громкость уменьшена.");return
        if any(x in cmd for x in ("выключи звук","без звука","включи звук")):self._media(0xAD);self._say("Переключила звук.");return
        if any(x in cmd for x in ("пауза","продолжи","останови музыку")):self._media(0xB3);return
        if "следующий трек" in cmd:self._media(0xB0);return
        if "предыдущий трек" in cmd:self._media(0xB1);return
        self._say("Команду распознала, но пока не умею её выполнять. Посмотрите раздел Возможности.")

    @staticmethod
    def _media(key,count=1):
        for _ in range(count):
            ctypes.windll.user32.keybd_event(key,0,0,0);ctypes.windll.user32.keybd_event(key,0,2,0)
    @staticmethod
    def _key_combo(a,b):
        u=ctypes.windll.user32
        for k in (a,b):u.keybd_event(k,0,0,0)
        for k in (b,a):u.keybd_event(k,0,2,0)
    def close(self):self.active=False;self.root.destroy()

if __name__=="__main__":
    if os.name!="nt":raise SystemExit("Только Windows 10/11.")
    root=tk.Tk();app=VoiceAssistant(root);root.mainloop()
