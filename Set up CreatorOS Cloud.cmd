@echo off
setlocal
cd /d "%~dp0"
echo CreatorOS - personal cloud test on Vercel Hobby and Neon Free
echo Keep this window open. Never paste provider credentials into chat.
".venv\Scripts\python.exe" -u infra\scripts\cloud.py
pause
