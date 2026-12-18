@echo off
cd C:\Users\Anish\Desktop\localazure\localazure
timeout /t 2 >nul
python run.py &
timeout /t 3 >nul
python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/api/overview'); write(r.read()[:500], 'output.txt')"
type output.txt