"""Contrato já enviado na competência não é reenviado quando o grupo cresce (André 21/12/2026)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import envio_faturamento as ef  # noqa: E402

g = {"cliente": "X", "chave": "6731T+44KL9",
     "codigos": [{"codigo": "6731T", "modalidade": "SAUDE"}, {"codigo": "44KL9", "modalidade": "ODONTO_PREMIUM"}]}
r = ef.tirar_enviados(g, {"6731T"})
assert r["chave"] == "44KL9" and [c["codigo"] for c in r["codigos"]] == ["44KL9"], r
assert g["chave"] == "6731T+44KL9"                       # o grupo original não muda
assert ef.tirar_enviados(g, {"6731T", "44KL9"}) is None  # tudo enviado
assert ef.tirar_enviados(g, set()) is g                  # nada enviado: grupo inteiro
print("ok")
