"""Minimal i18n: English (default) and Brazilian Portuguese.

The language is picked from, in order: FANFORGE_LANG, LC_ALL, LC_MESSAGES, LANG.
A value starting with "pt" selects Portuguese; anything else falls back to English.

API error bodies also carry a stable, machine-readable `error` code, so a UI can
translate messages on its own instead of relying on this catalog.
"""

from __future__ import annotations

import os

SUPPORTED = ("en", "pt")

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "driver_not_loaded": (
            "linuwu_sense is not loaded (nitro_sense/fan_speed not found). "
            "See docs/DRIVER.md."
        ),
        "not_an_int": "{name} must be an integer from 0 to 100, got {value!r}",
        "out_of_range": "{name} out of range 0-100: {value}",
        "too_hot": (
            "coretemp_pkg ~{temp:.0f}C (median) >= limit {limit:.0f}C: "
            "staying in automatic mode"
        ),
        "too_hot_max": (
            "coretemp_pkg ~{temp:.0f}C (median) >= limit {limit:.0f}C: "
            "fans forced to 100%"
        ),
        "invalid_hot_action": "hot_action must be 'auto' or 'max', got {value!r}",
        "invalid_host": "invalid host",
        "invalid_origin": "request from a different origin",
        "invalid_token": "invalid token",
        "not_found": "not found",
        "unknown_option": "unknown config option: {key}",
        "auto_sent": "automatic mode (0,0) sent",
        "persist_warning": (
            "WARNING: the speed stays stored in the firmware until you run "
            "`fanforge auto` (it survives rmmod). Prefer --for N."
        ),
        "timed_set": "{cpu},{gpu} for {seconds:g}s (Ctrl+C returns to automatic)",
        "back_to_auto": "back to automatic",
        "permission_denied": "permission denied ({path}); writing to fan_speed requires root",
        "listening": "fanforge listening on http://127.0.0.1:{port}  token file: {token_file}",
        "open_ui": "open the interface (the token stays in the URL fragment): http://127.0.0.1:{port}/#token={token}",
        "cannot_listen": "cannot listen on 127.0.0.1:{port}: {err}. Is another fanforge already running (the service, or a `serve` started by hand)?",
        "token_missing": "no token file at {path}: is the fanforge service running?",
        "token_hidden": "token not printed (run `sudo fanforge url` to get the interface address)",
        "no_ui": "web interface not found (build it into web/dist or pass --web-dir): serving the API only",
        "error": "error: {msg}",
        "safety": "safety: {msg}",
    },
    "pt": {
        "driver_not_loaded": (
            "linuwu_sense não está carregado (sem nitro_sense/fan_speed). "
            "Veja docs/DRIVER.md."
        ),
        "not_an_int": "{name} deve ser um inteiro de 0 a 100, recebido {value!r}",
        "out_of_range": "{name} fora da faixa 0-100: {value}",
        "too_hot": (
            "coretemp_pkg ~{temp:.0f}°C (mediana) >= limite {limit:.0f}°C: "
            "mantido no automático"
        ),
        "too_hot_max": (
            "coretemp_pkg ~{temp:.0f}°C (mediana) >= limite {limit:.0f}°C: "
            "fans forçadas a 100%"
        ),
        "invalid_hot_action": "hot_action deve ser 'auto' ou 'max', recebido {value!r}",
        "invalid_host": "host inválido",
        "invalid_origin": "requisição de outra origem",
        "invalid_token": "token inválido",
        "not_found": "não encontrado",
        "unknown_option": "opção desconhecida no config: {key}",
        "auto_sent": "modo automático (0,0) enviado",
        "persist_warning": (
            "AVISO: a velocidade fica gravada no firmware até você rodar "
            "`fanforge auto` (sobrevive a rmmod). Prefira --for N."
        ),
        "timed_set": "{cpu},{gpu} por {seconds:g}s (Ctrl+C volta ao automático)",
        "back_to_auto": "de volta ao automático",
        "permission_denied": "sem permissão ({path}); escrever em fan_speed exige root",
        "listening": "fanforge em http://127.0.0.1:{port}  arquivo de token: {token_file}",
        "open_ui": "abra a interface (o token fica no fragmento da URL): http://127.0.0.1:{port}/#token={token}",
        "cannot_listen": "não foi possível escutar em 127.0.0.1:{port}: {err}. Já existe outro fanforge rodando (o serviço, ou um `serve` iniciado à mão)?",
        "token_missing": "sem arquivo de token em {path}: o serviço fanforge está rodando?",
        "token_hidden": "token não impresso (rode `sudo fanforge url` para obter o endereço da interface)",
        "no_ui": "interface web não encontrada (gere web/dist ou use --web-dir): servindo só a API",
        "error": "erro: {msg}",
        "safety": "segurança: {msg}",
    },
}


def current_lang() -> str:
    for var in ("FANFORGE_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "")
        if value:
            return "pt" if value.lower().startswith("pt") else "en"
    return "en"


def t(key: str, **kwargs) -> str:
    """Translate `key` into the current language (English fallback)."""
    template = MESSAGES[current_lang()].get(key) or MESSAGES["en"][key]
    return template.format(**kwargs)
