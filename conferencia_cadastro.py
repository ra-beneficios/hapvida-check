"""
Conferência diária do cadastro com a Hapvida (André 18/12/2026: "monta a conferência diária do cadastro com a Hapvida").

Fonte: a lista ao vivo de contratos das contas do portal novo (GET b2b/api/v3/companies, todas as operadoras do
seletor - a APJ fica em HAPVIDA, o resto em NDI). Compara com empresa_operadora_codigos (operadora 1) e aponta:

  novo           - contrato na Hapvida que não está no cadastro (foi assim que a PR9XM apareceu, faturando sem envio)
  cancelado      - cancelado na Hapvida e ATIVO no cadastro
  ativo_na_hap   - ativo na Hapvida e DESCONTINUADO no cadastro (pode ser decisão; aparece como conhecido)
  sem_acesso     - ATIVO no cadastro, portal MODERNO, e nenhuma conta enxerga (Hapvida precisa vincular a Cora)
  operadora      - operadora do contrato na Hapvida mudou desde a última conferência

Só lê: não grava nada no cadastro. Estado em _status/CONFERENCIA_CADASTRO_HAPVIDA.json para separar o que é novidade
do que já foi avisado. Saída: JSON em stdout (o vigia do host monta a mensagem do Teams).

  python3 conferencia_cadastro.py            confere e atualiza o estado
  python3 conferencia_cadastro.py --sem-estado   confere sem gravar o estado (teste)
"""
import json
import os
import sys
from datetime import datetime

import httpx
import psycopg2
from playwright.sync_api import sync_playwright

import censo_saude
import enviar_documentos as ed
from scraper import get_credentials

CONTAS = ("hapvida-portal-saude", "hapvida-portal-saude-marco")   # Cora e a conta de reserva
OPERADORAS = {1: "HAPVIDA", 8: "CCG", 9: "CLINIPAM", 10: "NDI MINAS", 14: "NDI"}
ESTADO = os.path.join(ed.SHAREPOINT_FATURAS_BASE, "_status", "CONFERENCIA_CADASTRO_HAPVIDA.json")
MODALIDADE = {"Health": "Saúde", "Dental": "Odonto"}


def contratos_hapvida() -> tuple[dict[str, dict], list[str]]:
    """codigo -> contrato, unindo as contas. Conta que falha vira erro (não derruba a outra)."""
    out, erros = {}, []
    for conta in CONTAS:
        try:
            cred = get_credentials(os.environ.get("GCP_PROJECT"), conta)
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                try:
                    auth = censo_saude.login_saude(b.new_page(), cred["usuario"], cred["senha"])
                finally:
                    b.close()
            for op, nome_op in OPERADORAS.items():
                off = 0
                while True:
                    r = httpx.get(f"{censo_saude.API_BASE}/companies", headers=censo_saude._headers_http(auth),
                                  params={"health-operator": op, "offset": off, "limit": 50}, timeout=60)
                    r.raise_for_status()
                    c = r.json().get("content") or {}
                    lote = c.get("companies") or []
                    for x in lote:
                        out.setdefault(x["partnerCompany"], {**x, "operadora": nome_op, "contas": []})["contas"].append(conta)
                    off += len(lote)
                    if not lote or off >= int(c.get("total") or 0):
                        break
        except Exception as e:
            erros.append(f"{conta}: {str(e)[:200]}")
    return out, erros


def cadastro() -> dict[str, dict]:
    conn = psycopg2.connect(dbname="lifetools")
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT c.codigo_externo, c.modalidade, c.portal, c.situacao, e.nome
                             FROM empresa_operadora_codigos c JOIN empresas e ON e.id = c.empresa_id
                            WHERE c.operadora_id = 1""")
            cad = {r[0]: {"modalidade": r[1], "portal": r[2], "situacao": r[3], "empresa": r[4]} for r in cur.fetchall()}
            cur.execute("SELECT regexp_replace(cnpj, '\\D', '', 'g'), nome FROM empresas WHERE cnpj IS NOT NULL")
            cnpjs = {r[0]: r[1] for r in cur.fetchall()}
    finally:
        conn.close()
    return cad, cnpjs


def conferir(hap: dict[str, dict], cad: dict[str, dict], cnpjs: dict[str, str], anterior: dict) -> list[dict]:
    achados = []
    ops_antes = anterior.get("operadoras") or {}
    for cod, x in sorted(hap.items()):
        plano = MODALIDADE.get(x.get("planType"), x.get("planType"))
        base = {"codigo": cod, "empresa": x.get("legal"), "plano": plano, "mae": x.get("mainPartnerCompany"),
                "operadora": x["operadora"]}
        ativo = x.get("partnerCompanyStatus") == "Active"
        c = cad.get(cod)
        if not c:
            doc = x.get("document") or ""
            achados.append({**base, "tipo": "novo", "situacao_hapvida": x.get("partnerCompanyStatus"),
                            "empresa_no_cadastro": cnpjs.get(doc)})
        elif not ativo and c["situacao"] == "ATIVO":
            achados.append({**base, "tipo": "cancelado", "situacao_hapvida": x.get("partnerCompanyStatus")})
        elif ativo and c["situacao"] != "ATIVO":
            achados.append({**base, "tipo": "ativo_na_hap", "situacao_cadastro": c["situacao"]})
        if ops_antes.get(cod) and ops_antes[cod] != x["operadora"]:
            achados.append({**base, "tipo": "operadora", "antes": ops_antes[cod]})
    for cod, c in sorted(cad.items()):
        if cod not in hap and c["situacao"] == "ATIVO" and c["portal"] == "MODERNO":
            achados.append({"codigo": cod, "empresa": c["empresa"], "plano": c["modalidade"], "tipo": "sem_acesso"})
    return achados


def chave(a: dict) -> str:
    return f"{a['tipo']}:{a['codigo']}"


def main():
    gravar = "--sem-estado" not in sys.argv
    try:
        anterior = json.load(open(ESTADO, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        anterior = {}
    hap, erros = contratos_hapvida()
    cad, cnpjs = cadastro()
    resultado = {"conferido_em": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "contratos_hapvida": len(hap), "contratos_cadastro": len(cad), "erros": erros}
    if not hap:
        resultado.update(achados=[], novidades=[], sem_leitura=True)
        print(json.dumps(resultado, ensure_ascii=False))
        return
    achados = conferir(hap, cad, cnpjs, anterior)
    if erros:   # uma conta não leu: "sem acesso" ficaria falso para os contratos dela
        achados = [a for a in achados if a["tipo"] != "sem_acesso"]
    vistos = set(anterior.get("avisados") or [])
    for a in achados:
        a["novo_hoje"] = chave(a) not in vistos
    resultado["achados"] = achados
    resultado["resolvidos"] = sorted(vistos - {chave(a) for a in achados})
    if gravar and not erros:   # conta com erro deixaria tudo dela como "sem acesso": não grava estado parcial
        os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
        with open(ESTADO, "w", encoding="utf-8") as f:
            json.dump({"conferido_em": resultado["conferido_em"], "avisados": sorted(chave(a) for a in achados),
                       "operadoras": {c: x["operadora"] for c, x in hap.items()}}, f, ensure_ascii=False, indent=1)
    print(json.dumps(resultado, ensure_ascii=False))


if __name__ == "__main__":
    main()
