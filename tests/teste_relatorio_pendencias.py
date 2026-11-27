"""Relatório de Envios: o motivo da pendência tem que ser o certo (André 27/11/2026).
Caso real DEZ26: HC4 (FHMWR+QTYQH) saiu liberado incompleto sem o relatório do Odonto e o relatório dizia
"nota fiscal não emitida até o dia 04" - com a NF enviada - e ainda listava o CSV (que nunca vai ao cliente).
Rodar antes de publicar: docker exec hapvida-check python3 /app/tests/teste_relatorio_pendencias.py"""
import re
import sys

sys.path.insert(0, "/app")
import envio_faturamento as e  # noqa: E402

falhas = 0


def ok(cond, msg):
    global falhas
    print(("ok    " if cond else "FALHOU ") + msg, flush=True)
    falhas += 0 if cond else 1


def texto(pendencias):
    r = {"cliente": "CONSORCIO HC 4", "codigos": "FHMWR+QTYQH", "data_envio": "27/11/2026 09:08",
         "arquivos": ["BOLETO_SAUDE_FHMWR_DEZ26.pdf"], "zip": None, "emails": ["x@y.com"], "pendencias": pendencias}
    _, corpo = e.montar_relatorio("DEZ26", [r], [], None, 0)
    return re.sub(r"<[^>]+>", " ", corpo)


rel = texto(["QTYQH: RELATORIO_ANALITICO_ODONTO_QTYQH_DEZ26.pdf", "QTYQH: RELATORIO_ANALITICO_ODONTO_QTYQH_DEZ26.xlsx",
             "QTYQH: RELATORIO_ANALITICO_ODONTO_QTYQH_DEZ26.csv"])
ok("nota fiscal não emitida" not in rel and "Enviados sem nota fiscal" not in rel, "relatório faltando não vira 'nota fiscal não emitida'")
ok("segue em complemento" in rel, "relatório faltando diz que segue em complemento")
ok(".csv" not in rel.lower(), "CSV não aparece como pendência (não vai ao cliente)")
nf = texto(["QTYQH: NFE_ODONTO_QTYQH_DEZ26.pdf"])
ok("nota fiscal não emitida até o dia 04" in nf, "só NF faltando (envio final do dia 05) mantém o texto da NF")

print(f"\n{'TUDO OK' if not falhas else f'{falhas} FALHA(S)'}")
sys.exit(1 if falhas else 0)
