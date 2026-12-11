@echo off
cd /d "%~dp0"
python manage.py migrate --noinput
start "" http://127.0.0.1:8000/
python manage.py runserver 127.0.0.1:8000 --noreload
pause
