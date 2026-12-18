"""18/12/2026: NF do Legado na NFS-e Nacional - chave lida no diálogo e e-mail da Cora ao responsável."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import legado_auto
import nfse_nacional_aviso

DIALOGO = ("Utilize os dados apresentados para consulta ao seu documento de cobrança: - CNPJ do Prestador*:63.554.067/0001-98 "
           "- Valor total da nota*: 8.881,21 - Número da NFS-e*:12012: - Código de Verificação*: : "
           "- Chave de acesso*: 23044002263554067000198000000001201226120387575838 - Link : https://www.nfse.gov.br/x")


def teste_chave_e_valor_do_dialogo():
    assert legado_auto._RE_CHAVE_NFSE.search(DIALOGO).group(1) == "23044002263554067000198000000001201226120387575838"
    assert legado_auto._RE_VALOR_NFSE.search(DIALOGO).group(1) == "8.881,21"


def teste_email_tem_chave_link_e_nome_do_arquivo():
    item = {"plano": "SAUDE", "numero": "12012", "valor": "8.881,21", "chave": "2304" + "0" * 46,
            "link": "https://www.nfse.gov.br/ConsultaPublica/?tpc=1&chave=2304" + "0" * 46,
            "arquivo": "NFE_SAUDE_ICBJY_DEZ26.pdf"}
    assunto, corpo = nfse_nacional_aviso.montar("DEZ26", "ICBJY", "LH", "Projeto_RA/x", [item], "Emanoel")
    assert "ICBJY" in assunto and "NFS-e Nacional" in assunto
    for trecho in ("Olá, Emanoel", item["chave"], "NFE_SAUDE_ICBJY_DEZ26.pdf", "Projeto_RA/x", "Consulta por chave de acesso"):
        assert trecho in corpo
    _, sem = nfse_nacional_aviso.montar("DEZ26", "ICBJY", "LH", "x", [item], None)
    assert "não tem responsável cadastrado" in sem


if __name__ == "__main__":
    teste_chave_e_valor_do_dialogo(); teste_email_tem_chave_link_e_nome_do_arquivo(); print("ok")
