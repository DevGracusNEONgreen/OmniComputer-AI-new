# Instalacja krok po kroku (Windows 11)

## 1. Wymagania

- Windows 11 x64, Python 3.12+ (środowisko deweloperskie: 3.14.7).
- 16 GB RAM i Intel Iris Xe — nie wymagana karta NVIDIA.
- OpenVINO jest opcjonalne i nie jest używane w MVP (planner działa bez modelu).

## 2. Środowisko

```powershell
cd C:\Users\iganc\Downloads\OmniComputer-AI-new
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Jeśli `winsdk` nie zbuduje koła, OCR jest opcjonalny — zainstaluj Tesseract i `pip install pytesseract`, albo pozostaw `winsdk` (zalecane).

## 3. Konfiguracja

```powershell
copy .env.example .env
```

Nie edytuj `OMNI_HOST` na `0.0.0.0` — aplikacja odmawia startu. Token można ustawić w `.env` (`OMNI_API_TOKEN`), ale lepiej pozwolić go wygenerować: trafi do `data/api_token.txt` (ignorowany przez git).

## 4. Uruchomienie

Terminal 1 — panel i API:

```powershell
python -m omnicomputer.main
```

Terminal 2 — most MCP (opcjonalnie, jeśli nie chcesz korzystać z `/mcp` w głównym API):

```powershell
python -m bridge.main
```

Panel: http://127.0.0.1:8765 · MCP: http://127.0.0.1:8766/mcp

## 5. Pierwsze działania

1. Wpisz token z konsoli w panelu.
2. Naciśnij **Start Agent**.
3. W zakładce **Uprawnienia** włącz **Mysz i klawiatura** (wymagane potwierdzenie).
4. W czacie wpisz: `uruchom notatnik`, `zrób screenshot`, `przeczytaj ekran`.
5. Każdą zmianę zatwierdź w panelu; wszystko ląduje w historii działań.

Emergency Stop: czerwony przycisk w panelu, `python -m ...` API `/api/agent/emergency-stop`, narzędzie MCP `emergency_stop` albo **Ctrl+Alt+Shift+O**.

## 6. Testy

```powershell
python -m pytest -q
```

Testy `real_windows` otwierają Notatnik i Kalkulator oraz wpisują tekst do Notatnika — podczas ich wykonywania nie przejmuj myszy i klawiatury.
