@echo off
chcp 65001 >nul
cd /d %~dp0
if not exist models mkdir models
py -3 -c "import urllib.request; urllib.request.urlretrieve('https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip','models\\model.zip')"
py -3 -c "import zipfile; zipfile.ZipFile('models\\model.zip').extractall('models')"
del models\\model.zip
echo Модель установлена.
pause
