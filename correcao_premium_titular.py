"""Correção 28/11/2026 (André: "resolva"): dependentes que a tela Novos Dependentes digitou no titular ERRADO do Odonto
Premium 2M2DX (bug corrigido em a096b70). Cada um: pré-cancelado na família errada -> quando o Legado tirar da lista de
ativos, digita no titular certo (Novos Dependentes, uma família por vez). Roberta/Murilo ainda estavam só digitados no
titular errado: quando o Legado processar, pré-cancela e segue o mesmo caminho.

Estado em /dados_motor/odonto_premium/2M2DX/correcao_titular.json. Roda pelo cron (2x/dia); some quando todos terminarem.
    python3 correcao_premium_titular.py            (faz)
    python3 correcao_premium_titular.py --ler      (só mostra o estado e o que o Legado lista)
"""
import json
import re
import sys
import time

import odonto_premium as op
import portal_vez

COD, SAUDE = "2M2DX", "4DFEV"
ARQ = op.DADOS / COD / "correcao_titular.json"


def _familia(codigo: str) -> str:
    return codigo[:11]                     # 2M2DX001210 009 -> família 2M2DX001210


def _ativos() -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_page()
        page.on("dialog", lambda d: d.accept())
        try:
            op._login(page, COD)
            op._codigos_ativos(page)       # abre a Lista Usuários Ativos; o HTML não traz os dependentes, o texto traz
            t = re.sub(r"\s+", " ", page.locator("body").inner_text())
            return {re.sub(r"\D", "", c): k for c, k in
                    re.findall(r"(\d{3}\.\d{3}\.\d{3}-\d{2})\s+(?:\d+\s+)?([A-Z0-9]{5}\d{9})", t)}
        finally:
            b.close()


def rodar(ler: bool = False) -> dict:
    estado = json.loads(ARQ.read_text())
    with portal_vez.vez():
        cods = _ativos()
    log = []
    for v in estado["vidas"]:
        if v.get("feito"):
            continue
        cod_dep, cod_certo = cods.get(v["cpf"]), cods.get(v["titular_certo"])
        if not cod_certo:
            v["obs"] = "titular certo não está na lista de ativos do Premium"
        elif cod_dep and _familia(cod_dep) == _familia(cod_certo):
            v.update(feito=time.strftime("%d/%m/%Y %H:%M"), carteirinha=cod_dep)
        elif cod_dep and not v.get("pre_cancelado"):
            if not ler:
                with portal_vez.vez():
                    r = op.pre_cancelar(COD, [["CANCELA_DEP", v["cpf"], v["nome"], v["titular_errado"]]])
                v["pre_cancelado"] = r.get(v["cpf"], "")[:80]
        elif not cod_dep and v.get("digitado_no_certo"):
            v["obs"] = "digitado no titular certo; espera o Legado processar"
        elif not cod_dep and not ler:
            fam = {"cpf": v["titular_certo"], "titular_ativo": True,
                   "deps": [{k: v[k] for k in ("cpf", "nome", "nasc", "sexo", "ec", "tipo", "mae", "cas")}]}
            with portal_vez.vez():
                r = op.incluir(COD, [fam], saude=SAUDE)
            msg = ((r.get(v["titular_certo"]) or {}).get("deps") or {}).get(v["cpf"]) or ""
            v["ultima_tentativa"] = f"{time.strftime('%d/%m/%Y %H:%M')} {msg[:120]}"
            if "SUCESSO" in msg.upper():
                v["digitado_no_certo"] = time.strftime("%d/%m/%Y %H:%M")
        log.append({"nome": v["nome"], "no_legado": cod_dep, "titular_certo": cod_certo, "feito": v.get("feito"),
                    "pre_cancelado": bool(v.get("pre_cancelado")), "ultima": v.get("ultima_tentativa")})
    if not ler:
        ARQ.write_text(json.dumps(estado, ensure_ascii=False, indent=1))
    return {"pendentes": sum(1 for v in estado["vidas"] if not v.get("feito")), "vidas": log}


if __name__ == "__main__":
    if not ARQ.exists():
        print(json.dumps({"nada": "sem correção pendente"}))
        sys.exit(0)
    print(json.dumps(rodar("--ler" in sys.argv), ensure_ascii=False, default=str))
