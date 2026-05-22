$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "Dashboard en http://localhost:8501"
python -m streamlit run dashboard/app.py
