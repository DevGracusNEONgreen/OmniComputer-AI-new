# OmniComputer Bridge — konfiguracja lokalna

## Uruchomienie

```powershell
python -m bridge.main
```

Endpoint Streamable HTTP: `http://127.0.0.1:8766/mcp`
Panel zgód: ten sam proces udostępnia `/health`, `/bridge/tools`, `/bridge/pending`, `/bridge/approve`, `/bridge/emergency-stop` (wszystkie wymagają tokenu).

Alternatywnie most jest osadzony w głównym API (`/mcp`) — wtedy używamy jednego portu 8765 i jednego systemu zgód.

Token: `OMNI_BRIDGE_TOKEN` albo `data/api_token.txt`. Wysyłaj go jako `X-API-Key: <token>` lub `Authorization: Bearer <token>`.

## Narzędzia MCP (11)

| Narzędzie | Parametry | Zgoda |
|---|---|---|
| `get_computer_status` | — | nie (tylko odczyt stanu) |
| `get_screen` | — | **tak** (obraz opuszcza komputer) |
| `open_application` | `name`, `args?` | **tak** |
| `type_text` | `text`, `target?`, `hwnd?` | **tak** |
| `mouse_click` | `x`, `y`, `button?` | **tak** |
| `keyboard_press` | `keys` | **tak** + lista dozwolonych klawiszy |
| `list_allowed_files` | `path?` | nie (same nazwy) |
| `read_file` | `path` | **tak** (treść opuszcza komputer) |
| `create_file` | `path`, `content` | **tak** |
| `get_task_result` | `task_id` | nie (metadane zadania) |
| `emergency_stop` | — | nie (zawsze dostępne) |

Dozwolone klawisze definiuje `OMNI_BRIDGE_ALLOWED_KEYS` (domyślnie `enter`, `tab`, `esc`, `ctrl+c`, `ctrl+s`, `alt+f4` itd.). Dowolne polecenia PowerShell nie są dostępne.

## Przepływ zgody

1. Klient AI wywołuje narzędzie zmieniające komputer lub ujawniające dane.
2. Bridge tworzy żądanie zatwierdzenia w `PermissionManager` i publikuje zdarzenie do panelu.
3. Użytkownik klika **Zatwierdź** w panelu (lub `POST /api/security/approvals/{id}` / `POST /bridge/approve`).
4. Dopiero po zgodzie wykonywana jest akcja. Brak zgody w `OMNI_BRIDGE_APPROVAL_TIMEOUT_SECONDS` → błąd narzędzia.

`OMNI_BRIDGE_AUTO_APPROVE=true` wyłącza zgody — ustawienie wyłącznie do testów izolowanych, nigdy przy połączeniu z zewnętrznym klientem.

## Sprawdzenie lokalne (MCP Inspector)

```powershell
npx @modelcontextprotocol/inspector
```

Wybierz **Streamable HTTP**, URL `http://127.0.0.1:8766/mcp`, nagłówek `X-API-Key: <token>`. Lista narzędzi powinna zawierać 11 pozycji.

Test z Pythona (używa oficjalnego SDK):

```python
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

async def main():
    async with streamablehttp_client(
        "http://127.0.0.1:8766/mcp", headers={"X-API-Key": "TWÓJ_TOKEN"}
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print([t.name for t in tools.tools])

asyncio.run(main())
```

## Diagnostyka tunelu

```powershell
python -c "from tunnel import TunnelProfile, run_checks; p=TunnelProfile(tunnel_id='tunnel_<32 znaki>'); r=run_checks(p,'TWÓJ_TOKEN'); print(r['local_ready']); print(r['profile_yaml'])"
python -m pytest -q
```

`run_checks` sprawdza lokalny endpoint i obecność `tunnel-client`, ale **nie** twierdzi, że ChatGPT jest podłączony — do tego potrzebne są prawdziwe poświadczenia i test w ChatGPT.
