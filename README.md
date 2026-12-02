# OmniComputer AI + Bridge

Lokalny agent komputerowy dla **Windows 11** oraz bezpieczny **most MCP**, który pozwala kompatybilnemu klientowi AI (np. ChatGPT przez oficjalny Secure MCP Tunnel) korzystać z narzędzi komputera — wyłącznie po zatwierdzeniu przez użytkownika.

## Co jest prawdziwe

- Przechwytywanie ekranu (MSS), OCR (Windows Media.Ocr przez `winsdk`), analiza obrazu (OpenCV).
- Sterowanie myszą i klawiaturą przez natywne Win32 `SendInput` (obsługuje polskie znaki).
- Uruchamianie aplikacji **tylko z allowlisty**, bez `shell=True`.
- Operacje plikowe w sandboxie `workspace/` (brak wyjścia poza katalog).
- Dzienniki zdarzeń z łańcuchem SHA-256 wykrywającym modyfikacje.
- Emergency Stop: przycisk w UI, API, narzędzie MCP oraz skrót **Ctrl+Alt+Shift+O**.
- Most MCP z 11 rzeczywistymi narzędziami, Streamable HTTP na `127.0.0.1`.
- Panel WWW połączony z tym samym silnikiem agenta (chat, zadania, podgląd ekranu, zgody, audyt).

## Szybki start

```powershell
python -m pip install -r requirements.txt
python -m omnicomputer.main
```

Otwórz `http://127.0.0.1:8765` i wpisz token wydrukowany w konsoli (zapisany też w `data/api_token.txt`).

Most MCP (opcjonalnie, osobny proces):

```powershell
python -m bridge.main
# endpoint: http://127.0.0.1:8766/mcp
```

Most jest też domyślnie osadzony w głównym API pod `/mcp` — wtedy zgody z panelu i z MCP dotyczą wspólnych uprawnień.

Szczegóły: [`INSTALL.md`](INSTALL.md), [`docs/bridge-setup.md`](docs/bridge-setup.md), [`docs/chatgpt-setup.md`](docs/chatgpt-setup.md).

## Architektura

| Katalog | Rola |
|---|---|
| `omnicomputer/agent/` | planowanie i wykonywanie zadań |
| `omnicomputer/computer/` | ekran, mysz, klawiatura, okna (Win32) |
| `omnicomputer/vision/` | OCR i analiza obrazu |
| `omnicomputer/browser/` | opcjonalna kontrola Playwright |
| `omnicomputer/apps/` | allowlista aplikacji |
| `omnicomputer/files/` | sandbox plików |
| `omnicomputer/api/` | lokalne API + WebSocket |
| `omnicomputer/security/` | uprawnienia, zgody, audyt |
| `omnicomputer/memory/` | pamięć zadań |
| `omnicomputer/logging/` | logi |
| `omnicomputer/ui/` | panel |
| `bridge/`, `bridge/tools/` | serwer MCP i narzędzia |
| `agent/`, `computer/`, `security/` | kompatybilne aliasy architektury (re-eksport implementacji) |
| `tunnel/` | generator profilu i diagnostyka OpenAI Secure MCP Tunnel |
| `tests/`, `docs/` | testy i instrukcje |

## Zasady bezpieczeństwa

- API i MCP słuchają **wyłącznie na 127.0.0.1**.
- Wymagany token (`X-API-Key` / `Authorization: Bearer`).
- Mysz/klawiatura są wyłączone do czasu jawnej aktywacji.
- Aplikacje tylko z allowlisty; powłoka wyłączona domyślnie.
- Operacje zmieniające komputer i ujawniające dane (ekran, pliki) wymagają zgody.
- Brak wysyłania screenshotów i prywatnych plików bez zgody.
- Żadnych tokenów ani kluczy w repozytorium (`.env` i `data/` są ignorowane).

## Testy

```powershell
python -m pytest -q                       # wszystkie (również realne GUI)
python -m pytest -m "not real_windows" -q # tylko API/bezpieczeństwo/MCP
```

Stan na 2026-12-02: **40 testów passed** na Windows 11 (realne okna Notatnika/Kalkulatora, SendInput + schowek, zrzuty, pliki, Emergency Stop, MCP Streamable HTTP).

## Czego NIE zweryfikowano

Połączenia z ChatGPT **nie przetestowano** — wymaga konta OpenAI, uprawnień do tuneli i konektora w ChatGPT. Most lokalny i zgodność z oficjalnym protokołem MCP zostały przetestowane; konfigurację opisuje [`docs/chatgpt-setup.md`](docs/chatgpt-setup.md).
