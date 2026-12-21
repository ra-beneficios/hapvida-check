"""Grupo com parte já enviada na competência não sai no automático (exceção a pedido do André, 21/12/2026)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import envio_faturamento as ef  # noqa: E402

g = {"cliente": "X", "chave": "6731T+44KL9",
     "codigos": [{"codigo": "6731T", "modalidade": "SAUDE"}, {"codigo": "44KL9", "modalidade": "ODONTO_PREMIUM"}]}
assert ef.parte_enviada(g, {"6731T"}) == ["6731T"]
assert ef.parte_enviada(g, {"6731T", "44KL9"}) == ["44KL9", "6731T"]
assert ef.parte_enviada(g, set()) == []
print("ok")
