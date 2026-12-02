# Podłączenie do ChatGPT (oficjalny Secure MCP Tunnel)

> **Status:** lokalny serwer MCP i lista narzędzi przetestowane (40 testów, 2026-12-02).
> **Połączenie z ChatGPT nie zostało przetestowane** — brak poświadczeń OpenAI i konektora.
> Poniższa instrukcja opiera się na oficjalnej dokumentacji OpenAI.

## Dlaczego tunel

ChatGPT działa w chmurze i **nie może połączyć się z Twoim localhost**. Nie wystawiaj portu 8766 do internetu. Użyj oficjalnego klienta `tunnel-client`, który utrzymuje **wychodzące** połączenie HTTPS do OpenAI i przekazuje żądania MCP do lokalnego serwera.

Źródła:
- https://developers.openai.com/api/docs/guides/secure-mcp-tunnels
- https://github.com/openai/tunnel-client
- https://github.com/openai/tunnel-client/blob/master/docs/onboarding.md

## 1. Lokalny serwer

```powershell
python -m bridge.main
# http://127.0.0.1:8766/mcp — bez zmiany hosta!
```

W panelu OmniComputer naciśnij **Start Agent** i włącz wymagane uprawnienia.

## 2. Poświadczenia OpenAI

1. Utwórz tunel w **Platform → Tunnels**: https://platform.openai.com/settings/organization/tunnels — skopiuj `tunnel_id`.
2. Utwórz **Runtime API key**: https://platform.openai.com/settings/organization/api-keys.
3. Uprawnienia: konto uruchamiające daemon i użytkownik konektora potrzebują **Tunnels Read + Use**; do tworzenia tunelu **Read + Manage**. Uprawnienia ChatGPT (developer mode) są odrębne.
4. Zainstaluj oficjalny `tunnel-client` ( releases / Homebrew / wg aktualnej dokumentacji ), sprawdź `tunnel-client help quickstart`.

Nigdy nie wpisuj kluczy do repozytorium, czatu, argumentów poleceń ani logów. Używaj zmiennych środowiskowych.

## 3. Profil tunelu

Wygeneruj profil (bez sekretów — tylko referencje `env:`):

```powershell
python -c "from tunnel import TunnelProfile; print(TunnelProfile(tunnel_id='tunnel_TWÓJ_ID').to_yaml())" > tunnel-profile.yaml
```

Przykładowy wynik:

```yaml
config_version: 1
control_plane:
  tunnel_id: tunnel_0123456789abcdef0123456789abcdef
  api_key: env:CONTROL_PLANE_API_KEY
mcp:
  server_urls:
    - channel: main
      url: http://127.0.0.1:8766/mcp
  oauth_discovery: disabled
  extra_headers:
    X-API-Key: env:OMNI_BRIDGE_TOKEN
health:
  listen_addr: 127.0.0.1:8080
```

Ustaw lokalnie (w tej samej sesji, co daemon):

```powershell
$env:CONTROL_PLANE_API_KEY = '<runtime key>'
$env:OMNI_BRIDGE_TOKEN = '<token z data/api_token.txt>'
```

Weryfikacja i start:

```powershell
tunnel-client doctor --profile-file .\tunnel-profile.yaml --explain
tunnel-client run --profile-file .\tunnel-profile.yaml
tunnel-client health --url http://127.0.0.1:8080 --json
```

Daemon musi być uruchomiony, aby konektor widział tunel i wykonywał wywołania.

## 4. ChatGPT

1. Otwórz https://chatgpt.com/#settings/Connectors.
2. Dodaj niestandardowy serwer MCP: **Connection: Tunnel**, wybierz ten sam tunel.
3. Skonfiguruj wymagane uwierzytelnianie zgodnie z komunikatem konektora.
4. Włącz **developer mode / Tools** tam, gdzie wymaga tego ChatGPT.
5. Wykonaj bezpieczne testowe wywołanie: `get_computer_status`.
6. Następnie `get_screen` i `open_application` — każde wymaga zgody w panelu OmniComputer.

## 5. Jak rozpoznać sukces

- `tunnel-client health --json` pokazuje zdrowy i gotowy runtime.
- W ChatGPT narzędzie `get_computer_status` zwraca stan agenta.
- W dzienniku audytu pojawia się wpis `bridge.*` z `actor=bridge`.
- Jeśli wywołanie zmieniające komputer zwraca błąd „Odrzucono…” — zatwierdź je w panelu.

## Znane ograniczenia

- Nie przetestowano faktycznego połączenia z ChatGPT (wymagane konto/uprawnienia).
- ChatGPT nie łączy się bezpośrednio z localhost — zawsze przez tunel.
- Protokół negocjowany w testach lokalnych: `2025-11-25` (klient SDK 1.30); oficjalny tunel obsługuje też nowsze wersje.
- Most nie udostępnia powłoki ani dowolnego kodu — tylko 11 wymienionych narzędzi.
- Wyłączenie `OMNI_BRIDGE_REQUIRE_TOKEN` jest możliwe wyłącznie przy izolowanym, lokalnym użyciu.
