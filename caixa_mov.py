"""14/12/2026 (André: "tem e-mail novo no movimentações e o motor tem que ler, abrir chamado no lugar certo e tratar").

Só leitura da caixa movimentacao@ pelo Graph (app "movimentacao leitura": Mail.Read restrito a esta caixa pelo RBAC do
Exchange; segredo graph-movimentacao-leitura, memória reference_caixa_movimentacao_graph). Lê TODAS as pastas: uma
regra da caixa tira os e-mails da Caixa de Entrada (14/12: Inbox vazia, mensagens em outra pasta). Quem decide o que
fazer com cada mensagem é o motor (lifetools inclusao/caixa.py); aqui só se entrega o que chegou.
"""
import base64
import os
import time

import httpx

import secrets_store

GRAPH = "https://graph.microsoft.com/v1.0"
SEGREDO = "graph-movimentacao-leitura"
MAX_ANEXO = 15 * 1024 * 1024
TIPOS_ANEXO = (".xlsx", ".xlsm", ".xls", ".csv", ".pdf", ".jpg", ".jpeg", ".png", ".zip", ".docx")
_token: dict = {}


def _cred() -> dict:
    return secrets_store.get_json(SEGREDO, os.environ.get("GCP_PROJECT", ""))


def _headers() -> dict:
    if _token.get("ate", 0) > time.time() + 60:
        return _token["h"]
    s = _cred()
    r = httpx.post(f"https://login.microsoftonline.com/{s['tenant_id']}/oauth2/v2.0/token", timeout=30,
                   data={"client_id": s["client_id"], "client_secret": s["client_secret"],
                         "grant_type": "client_credentials", "scope": "https://graph.microsoft.com/.default"})
    r.raise_for_status()
    d = r.json()
    _token.update(h={"Authorization": f"Bearer {d['access_token']}"}, ate=time.time() + int(d.get("expires_in", 3000)))
    return _token["h"]


def _end(x: dict | None) -> str:
    return ((x or {}).get("emailAddress") or {}).get("address", "").lower()


def mensagens(desde_iso: str, com_anexos: bool = True, limite: int = 100) -> list[dict]:
    """Mensagens recebidas desde `desde_iso` (todas as pastas, menos Rascunhos), da mais velha para a mais nova."""
    caixa = _cred()["caixa"]
    url = f"{GRAPH}/users/{caixa}/messages"
    params = {"$filter": f"receivedDateTime ge {desde_iso}", "$orderby": "receivedDateTime asc", "$top": "50",
              "$select": "id,internetMessageId,conversationId,receivedDateTime,from,toRecipients,ccRecipients,"
                         "subject,hasAttachments,bodyPreview,isDraft"}
    out = []
    while url and len(out) < limite:
        r = httpx.get(url, headers=_headers(), params=params, timeout=60)
        r.raise_for_status()
        d = r.json()
        for m in d.get("value") or []:
            if m.get("isDraft"):
                continue
            out.append({"id": m["id"], "internet_id": m.get("internetMessageId"), "conversa": m.get("conversationId"),
                        "recebido_em": m.get("receivedDateTime"), "de": _end(m.get("from")),
                        "para": [_end(x) for x in m.get("toRecipients") or []],
                        "cc": [_end(x) for x in m.get("ccRecipients") or []],
                        "assunto": m.get("subject") or "", "previa": (m.get("bodyPreview") or "")[:1500],
                        "anexos": anexos(m["id"]) if (com_anexos and m.get("hasAttachments")) else []})
        url, params = d.get("@odata.nextLink"), None
    return out[:limite]


def anexos(mid: str) -> list[dict]:
    caixa = _cred()["caixa"]
    r = httpx.get(f"{GRAPH}/users/{caixa}/messages/{mid}/attachments", headers=_headers(), timeout=120)
    r.raise_for_status()
    out = []
    for a in r.json().get("value") or []:
        nome = a.get("name") or ""
        item = {"nome": nome, "tipo": a.get("contentType"), "tamanho": a.get("size"), "inline": bool(a.get("isInline"))}
        if a.get("@odata.type") == "#microsoft.graph.fileAttachment" and not a.get("isInline") \
                and nome.lower().endswith(TIPOS_ANEXO) and (a.get("size") or 0) <= MAX_ANEXO:
            item["base64"] = a.get("contentBytes")
        out.append(item)
    return out


if __name__ == "__main__":                          # conferência à mão: só assunto e anexos, sem conteúdo
    import sys
    for m in mensagens(sys.argv[1] if len(sys.argv) > 1 else "2026-12-14T00:00:00Z"):
        print(m["recebido_em"][:16], m["de"], "|", m["assunto"][:80], "|", [a["nome"] for a in m["anexos"]])
