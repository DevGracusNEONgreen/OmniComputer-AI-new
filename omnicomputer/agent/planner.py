"""Planner: deterministyczny lokalny (domyślny) + opcjonalny LLM OpenAI-compatible.

Lokalny planner nie wymaga internetu ani modelu. Zewnętrzny LLM jest używany
tylko wtedy, gdy użytkownik sam skonfiguruje OMNI_LLM_BASE_URL; nawet wtedy
wysyłany jest wyłącznie tekst polecenia — nigdy screenshot bez zgody.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ..config import Settings
from ..logging import get_logger
from .models import Action, Plan

log = get_logger("agent.planner")

ALLOWED_ACTIONS = [
    "screenshot", "screen_text", "screen_info", "windows", "analyze", "locate",
    "mouse", "click", "keyboard", "type", "press", "launch_app", "close_window",
    "focus_window", "file_write", "file_read", "file_list", "open_url",
    "browser_click", "browser_fill", "wait", "report", "emergency_stop",
]

SYSTEM_PROMPT = """Jesteś plannerem agenta OmniComputer AI na Windows 11.
Zwróć WYŁĄCZNIE poprawny JSON: {"steps":[{"type":...,"params":{...},"description":"...","requires_approval":false}],"rationale":"..."}
Dozwolone typy: """ + ", ".join(ALLOWED_ACTIONS) + """.
Zasady: nie wymyślaj treści ani ścieżek, których użytkownik nie podał. Nie używaj powłoki.
Dla działań destrukcyjnych ustaw requires_approval=true. Nie wysyłaj obrazów."""


def _action(action_type: str, description: str, params: dict[str, Any] | None = None, approval: bool = False) -> Action:
    return Action(type=action_type, params=params or {}, description=description, requires_approval=approval)


def _split_goal(goal: str) -> list[str]:
    parts = re.split(r"\s*(?:;|\bi oraz\b|\b oraz\b|\band then\b|\bthen\b|\b i następnie\b)\s*", goal, flags=re.IGNORECASE)
    return [part.strip() for part in parts if part.strip()]


def _plan_part(part: str) -> list[Action]:
    text = part.strip()
    lower = text.casefold()

    if re.search(r"\b(emergency stop|stop awaryjny|zatrzymaj agenta|zatrzymaj się|stop agent)\b", lower):
        return [_action("emergency_stop", "Zatrzymaj agenta awaryjnie")]

    if re.search(r"\b(screenshot|zrób zrzut|zrób screenshot|zrzut ekranu|capture screen)\b", lower):
        return [_action("screenshot", "Zrób zrzut ekranu", {"save": True})]

    if re.search(r"\b(przeczytaj ekran|co jest na ekranie|tekst na ekranie|screen text|read screen|odczytaj ekran)\b", lower):
        return [
            _action("screenshot", "Zrób zrzut ekranu", {"save": True}),
            _action("screen_text", "Odczytaj tekst z ekranu"),
        ]

    if re.search(r"\b(kalkulator|calculator)\b", lower):
        return [_action("launch_app", "Uruchom Kalkulator", {"name": "calculator"})]

    if re.search(r"\b(notatnik|notepad)\b", lower) and re.search(r"\b(uruchom|otwórz|open|start|launch)\b", lower):
        return [_action("launch_app", "Uruchom Notatnik", {"name": "notepad"})]

    m = re.search(
        r"\b(?:wpisz|napisz|wklej|type|write text)\s+[\"'»„]([^\"'»„«]+)[\"'«”]?\s*(?:do|w|into|in)\s*(notatnik|notepad)\w*\b",
        text,
        re.IGNORECASE,
    )
    if m:
        return [
            _action("focus_window", "Skup okno Notatnika", {"title": "notepad"}),
            _action("type", "Wpisz zatwierdzony tekst", {"text": m.group(1), "target": "notepad"}),
        ]

    m = re.search(r"\b(kliknij|click)\s*(?:w\s*)?\(?\s*(\d{1,5})\s*[,;]\s*(\d{1,5})\s*\)?", text, re.IGNORECASE)
    if m:
        return [_action("click", "Kliknij w współrzędne", {"x": int(m.group(1)), "y": int(m.group(2))})]

    m = re.search(
        r"\b(?:zapisz|utwórz|zapisz plik|save|create file)\s+(?:plik\s+)?[\"']?([\w./\\-]+\.(?:txt|md|json|csv|log|py))[\"']?",
        text,
        re.IGNORECASE,
    )
    if m:
        content_match = re.search(r"(?:o treści|treść|zawartość|content)\s*[:=]?\s*[\"'»„]([^\"']+)[\"'«”]", text, re.IGNORECASE)
        if not content_match:
            return [_action("report", "Brak treści pliku", {"message": "Podaj treść pliku, np. zapisz plik test.txt o treści 'hello'."})]
        return [
            _action(
                "file_write",
                "Zapisz plik w workspace",
                {"path": m.group(1), "content": content_match.group(1)},
            )
        ]

    m = re.search(r"\b(?:otwórz|open|idź do|navigate)\s+(https?://\S+)", text, re.IGNORECASE)
    if m:
        return [_action("open_url", "Otwórz adres URL w przeglądarce", {"url": m.group(1)}, approval=True)]

    m = re.search(r"\b(?:uruchom|otwórz|open|launch|start)\s+(notepad|calculator|explorer|edge|chrome|firefox|vscode|terminal|settings)\b", lower)
    if m:
        return [_action("launch_app", f"Uruchom {m.group(1)}", {"name": m.group(1)})]

    return [
        _action(
            "report",
            "Nie rozpoznano polecenia",
            {
                "message": (
                    "Nie rozpoznano polecenia. Przykłady: 'uruchom notatnik', 'otwórz kalkulator', "
                    "'zrób screenshot', 'przeczytaj ekran', \"wpisz 'test' do notatnika\", "
                    "'zapisz plik test.txt o treści 'hello''. Możesz też wysłać plan JSON "
                    "z polem steps."
                )
            },
        )
    ]


class Planner:
    def __init__(self, settings: Settings):
        self.settings = settings

    def plan(self, goal: str) -> Plan:
        stripped = goal.strip()
        if stripped.startswith("{"):
            try:
                parsed = json.loads(stripped)
                steps = [Action.model_validate(step) for step in parsed.get("steps", [])]
                if steps:
                    return Plan(
                        goal=goal,
                        steps=steps,
                        rationale=parsed.get("rationale", "Plan dostarczony przez użytkownika"),
                        source="user-json",
                    )
            except (json.JSONDecodeError, ValueError, TypeError) as exc:
                log.warning("Nieprawidłowy plan JSON: %s", exc)

        if self.settings.llm_base_url and self.settings.llm_api_key:
            remote = self._remote_plan(goal)
            if remote:
                return remote

        steps: list[Action] = []
        for part in _split_goal(goal):
            steps.extend(_plan_part(part))
        return Plan(goal=goal, steps=steps, rationale="Plan wygenerowany przez lokalny planner regułowy", source="local")

    def _remote_plan(self, goal: str) -> Plan | None:
        """Opcjonalny LLM — tylko tekst, bez żadnych danych wizualnych."""
        try:
            response = httpx.post(
                self.settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.settings.llm_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.settings.llm_model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Polecenie użytkownika: {goal}"},
                    ],
                },
                timeout=self.settings.llm_timeout_seconds,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            steps = [Action.model_validate(s) for s in parsed.get("steps", [])]
            if not steps:
                return None
            for step in steps:
                if step.type not in ALLOWED_ACTIONS:
                    raise ValueError(f"Niedozwolona akcja: {step.type}")
            return Plan(goal=goal, steps=steps, rationale=parsed.get("rationale", ""), source="llm")
        except Exception as exc:
            log.warning("Zdalny planner niedostępny, używam lokalnego: %s", exc)
            return None
