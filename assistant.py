import os,json,queue,threading,subprocess,urllib.parse,webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
import sounddevice as sd
from vosk import Model,KaldiRecognizer
import pyttsx3
ROOT=Path(__file__).resolve().parent
MODEL=ROOT/"models"/"vosk-model-small-ru-0.22"
ALIASES={"блокнот":"notepad.exe","калькулятор":"calc.exe","проводник":"explorer.exe","диспетчер задач":"taskmgr.exe","хром":"chrome.exe","браузер":"msedge.exe","телеграм":"Telegram.exe","дискорд":"Discord.exe","стим":"steam.exe"}
class Assistant:
 def __init__(self,r):
  self.r=r;self.r.title("Голосовой помощник");self.r.geometry("820x590");self.r.configure(bg="#101522")
  self.q=queue.Queue(40);self.active=False;self.tts=pyttsx3.init();self.voices=self.tts.getProperty("voices")
  self.cfg={"wake":"компьютер","rate":180,"volume":.9,"voice":0}
  try:self.cfg.update(json.loads((ROOT/"config.json").read_text(encoding="utf-8")))
  except Exception:pass
  self.model=Model(str(MODEL)) if MODEL.exists() else None
  tk.Label(r,text="ГОЛОСОВОЙ ПОМОЩНИК",bg="#101522",fg="white",font=("Segoe UI",22,"bold")).pack(anchor="w",padx=24,pady=20)
  self.status=tk.Label(r,text="Микрофон отключён",bg="#172235",fg="#ff7777",pady=12);self.status.pack(fill="x",padx=24)
  tabs=ttk.Notebook(r);tabs.pack(fill="both",expand=True,padx=24,pady=12)
  home=tk.Frame(tabs,bg="#101522");settings=tk.Frame(tabs,bg="#101522");tabs.add(home,text="Главная");tabs.add(settings,text="Настройки")
  self.btn=ttk.Button(home,text="Начать слушать",command=self.toggle);self.btn.pack(anchor="w",padx=12,pady=12)
  self.logbox=tk.Text(home,bg="#172235",fg="white",relief="flat");self.logbox.pack(fill="both",expand=True,padx=12,pady=10)
  self.wake=tk.StringVar(value=self.cfg["wake"]);self.rate=tk.IntVar(value=self.cfg["rate"]);self.vol=tk.DoubleVar(value=self.cfg["volume"]);self.voice=tk.StringVar()
  def add(label,w,n):
   ttk.Label(settings,text=label).grid(row=n,column=0,padx=15,pady=12,sticky="w");w.grid(row=n,column=1,padx=12,pady=12,sticky="ew")
  settings.columnconfigure(1,weight=1)
  add("Фраза активации",ttk.Entry(settings,textvariable=self.wake),0)
  add("Голос Windows",ttk.Combobox(settings,textvariable=self.voice,state="readonly",values=[v.name for v in self.voices]),1)
  add("Скорость речи",tk.Scale(settings,from_=100,to=260,orient="horizontal",variable=self.rate,bg="#101522",fg="white",highlightthickness=0),2)
  add("Громкость",tk.Scale(settings,from_=.1,to=1,resolution=.05,orient="horizontal",variable=self.vol,bg="#101522",fg="white",highlightthickness=0),3)
  ttk.Button(settings,text="Сохранить настройки",command=self.save).grid(row=4,column=1,padx=12,pady=12,sticky="w")
  if self.voices:self.voice.set(self.voices[min(int(self.cfg["voice"]),len(self.voices)-1)].name)
  self.log("Готово. Скажите: компьютер, открой блокнот." if self.model else "Модель не найдена. Запустите download_model.bat.")
  r.protocol("WM_DELETE_WINDOW",self.close)
 def log(self,s):
  self.logbox.insert("end",s+"\n");self.logbox.see("end")
 def save(self):
  self.cfg={"wake":self.wake.get().strip().lower() or "компьютер","rate":self.rate.get(),"volume":self.vol.get(),"voice":next((i for i,v in enumerate(self.voices) if v.name==self.voice.get()),0)}
  (ROOT/"config.json").write_text(json.dumps(self.cfg,ensure_ascii=False,indent=2),encoding="utf-8");self.log("Настройки сохранены.")
 def say(self,s):
  def go():
   try:
    self.tts.setProperty("rate",self.rate.get());self.tts.setProperty("volume",self.vol.get())
    if self.voices:self.tts.setProperty("voice",self.voices[self.cfg["voice"]].id)
    self.tts.say(s);self.tts.runAndWait()
   except Exception as e:self.r.after(0,self.log,str(e))
  threading.Thread(target=go,daemon=True).start()
 def toggle(self):
  if self.active:self.active=False;self.status.config(text="Микрофон отключён",fg="#ff7777");self.btn.config(text="Начать слушать");return
  if not self.model:messagebox.showwarning("Нет модели","Запустите download_model.bat");return
  self.save();self.active=True;self.status.config(text="Микрофон активен",fg="#70e0a1");self.btn.config(text="Остановить")
  threading.Thread(target=self.listen,daemon=True).start()
 def listen(self):
  try:
   d=sd.query_devices(kind="input");rate=int(d["default_samplerate"]);rec=KaldiRecognizer(self.model,rate)
   def cb(data,frames,t,status):
    try:self.q.put_nowait(bytes(data))
    except queue.Full:pass
   with sd.RawInputStream(samplerate=rate,blocksize=8000,dtype="int16",channels=1,callback=cb):
    self.r.after(0,self.log,"Микрофон подключён.")
    while self.active:
     try:data=self.q.get(timeout=.5)
     except queue.Empty:continue
     if rec.AcceptWaveform(data):
      heard=json.loads(rec.Result()).get("text","")
      if heard:self.r.after(0,self.command,heard.lower())
  except Exception as e:self.r.after(0,self.log,"Ошибка микрофона: "+str(e));self.r.after(0,self.stop)
 def stop(self):
  self.active=False;self.status.config(text="Микрофон отключён",fg="#ff7777");self.btn.config(text="Начать слушать")
 def command(self,s):
  self.log("Распознано: "+s);wake=self.wake.get().strip().lower()
  if wake and not s.startswith(wake):return
  c=s[len(wake):].strip() if wake else s
  if not c:self.say("Да, я слушаю.");return
  if c in ("привет","здравствуй","ты тут"):self.say("Привет! Чем помочь?");return
  if "громче" in c:self.key(0xaf,5);self.say("Громкость увеличена.");return
  if "тише" in c:self.key(0xae,5);self.say("Громкость уменьшена.");return
  if any(x in c for x in ("выключи звук","включи звук","без звука")):self.key(0xad);return
  if any(x in c for x in ("пауза","продолжи","останови музыку")):self.key(0xb3);return
  if "следующий трек" in c:self.key(0xb0);return
  if c.startswith(("загугли ","найди в интернете ","поиск ")):
   q=c.split(" ",1)[1];webbrowser.open("https://google.com/search?q="+urllib.parse.quote(q));self.say("Ищу в интернете.");return
  if c.startswith(("найди на ютубе ","ютуб ")):
   q=c.split(" ",1)[1];webbrowser.open("https://youtube.com/results?search_query="+urllib.parse.quote(q));self.say("Ищу на YouTube.");return
  if c=="отмени выключение":subprocess.run(["shutdown","/a"]);self.say("Отмена отправлена.");return
  if c=="выключи компьютер":self.say("Выключаю компьютер через 10 секунд.");subprocess.Popen(["shutdown","/s","/t","10"]);return
  for v in ("открой ","запусти ","включи "):
   if c.startswith(v):
    n=c[len(v):].strip()
    try:os.startfile(ALIASES.get(n,n));self.say("Открываю "+n)
    except Exception:self.say("Не удалось открыть "+n)
    return
  self.say("Команду не распознала.")
 @staticmethod
 def key(k,n=1):
  import ctypes
  for _ in range(n):ctypes.windll.user32.keybd_event(k,0,0,0);ctypes.windll.user32.keybd_event(k,0,2,0)
 def close(self):self.stop();self.tts.stop();self.r.destroy()
if __name__=="__main__":
 if os.name!="nt":raise SystemExit("Только Windows 10/11")
 root=tk.Tk();Assistant(root);root.mainloop()
