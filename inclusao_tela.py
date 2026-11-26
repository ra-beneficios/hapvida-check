"""Inclusão pela tela ("Movimentações via tela" > inclusão de dependentes em contrato ativo), como a Carol faz à mão
(26/11/2026, André: "faz a inclusão de uma vida pra validar pela tela igual a Carol"; MOV-4 l.8 Magnolia entrou assim
sem pendência e sem documento, enquanto o arquivo TXT pedia declaração, certidão e RG).

Contrato da tela (main.fff8470b.js, lido 26/11):
  GET  forms/partner-company/{CT}/active-holder-data-by-document/{cpf_titular}  -> holderName, plans[beneficiaryCode]
  GET  forms/partner-company/{CT}/health-declaration?holderDocument=&marriageDate=  (perguntas)
  GET  forms/partner-company/{CT}/plan-start-date/dependents-active-contract?beneficiaryCode=&unitCompany=&eventType=&eventDate=
  POST life-screen/control-number/{beneficiaryCode do titular}/dependent        (createDependents; Added = 1)
  GET  life-screen/control-number/{cn}/required-documents
  GET  life-screen/control-number/{cn}/edition-lock ; POST .../finish-typing     (Concluir)
eventType: cônjuge/companheiro "C" (eventDate = casamento), filho "R" (nascimento), outros "N".
A declaração de saúde vem SEMPRE de quem chama (a assinada pelo beneficiário); sem ela, não inclui.
"""
import json
import re
import sys
import time

sys.path[:0] = ["/app", "/lifetools_service"]
from saneamento import coleta_portal  # noqa: E402
import pedido_pendencia as pp  # noqa: E402

API = coleta_portal.API
LS = pp.LS
ADDED = 1
CONJUGE, COMPANHEIRO, FILHO = "1", "21", "2"


def _cpf(x) -> str:
    return re.sub(r"\D", "", str(x or "")).zfill(11)


def evento(tipo: str, novo: dict) -> dict:
    if tipo in (CONJUGE, COMPANHEIRO):
        return {"eventType": "C", "eventDate": pp._data_iso(novo.get("casamento"))}
    if tipo == FILHO:
        return {"eventType": "R", "eventDate": pp._data_iso(novo.get("nascimento"))}
    return {"eventType": "N"}


def montar(holder: dict, plano: dict, cpf_titular: str, contrato: str, novo: dict, inicio: str, declaracao: list[dict]) -> dict:
    dep = {"operationType": ADDED, "sequentialNumber": 1, "name": novo["nome"],
           "birthDate": pp._data_iso(novo["nascimento"]), "document": _cpf(novo["cpf"]), "gender": novo["sexo"],
           "civilStatus": int(novo["estado_civil"]), "mothersName": novo["mae"], "holderName": holder.get("holderName"),
           "marriageDate": pp._data_iso(novo.get("casamento")) if novo.get("casamento") else None,
           "beneficiaryType": int(novo["tipo"]), "contact": {},
           "healthDeclarations": declaracao or None,
           "plan": {"startDate": pp._data_iso(inicio), "health": {"code": str(plano.get("planCode"))}}}
    corpo = {"dependents": [dep], "holderDocument": _cpf(cpf_titular), "beneficiaryCode": plano["beneficiaryCode"],
             "company": {"partnerCompany": contrato, "unit": str(plano.get("unitCompany") or "1")},
             "holderPartnerCompany": contrato, "inclusionType": "N"}
    return pp._limpo(corpo)


def incluir_dependente(contrato: str, cpf_titular: str, novo: dict, executar: bool = False, concluir: bool = True) -> dict:
    """novo = {nome, cpf, nascimento dd/mm/aaaa, sexo M/F, mae, estado_civil (1 casado...), tipo (1 cônjuge, 2 filho...),
    casamento dd/mm/aaaa, declaracao: {numero: {"response": bool, "description": str}} | "todas_nao" (assinada)}"""
    with coleta_portal.sessao(contrato) as (page, h):
        def get(url, **params):
            r = page.request.get(url, headers=h, params={k: v for k, v in params.items() if v} or None, timeout=90000)
            if not r.ok:
                raise RuntimeError(f"Hapvida respondeu {r.status} em {url.rsplit('/', 2)[-2:]}: {r.text()[:300]}")
            return r.json().get("content") or {}
        holder = get(f"{API}/movements/forms/partner-company/{contrato}/active-holder-data-by-document/{_cpf(cpf_titular)}")
        planos = holder.get("plans") or []
        if not planos:
            raise ValueError(f"titular {cpf_titular} sem plano ativo no {contrato}")
        plano = planos[0]
        r = page.request.get(f"{API}/movements/forms/partner-company/{contrato}/life-data",
                             headers=h, params={"document": _cpf(novo["cpf"])}, timeout=90000)
        life = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if not r.ok:
            return {"ok": False, "bloqueio": ((life.get("notifications") or [{}])[0]).get("message") or r.text()[:300]}
        perguntas = get(f"{API}/movements/forms/partner-company/{contrato}/health-declaration",
                        holderDocument=_cpf(cpf_titular), marriageDate=pp._data_iso(novo.get("casamento")))
        lista = [str(q["code"]) for q in perguntas.get("data") or [] if q.get("code") and q.get("isDisplay", True)]
        resp = novo.get("declaracao")
        if resp == "todas_nao":
            decl = [{"questionNumber": n, "response": False, "description": ""} for n in lista]
        else:
            resp = resp or {}
            decl = [{"questionNumber": n, "response": bool((resp.get(n) or {}).get("response")),
                     "description": (resp.get(n) or {}).get("description") or ""} for n in lista if n in resp]
        if len(decl) != len(lista):
            return {"ok": False, "bloqueio": f"declaração de saúde incompleta ({len(decl)}/{len(lista)} perguntas)"}
        ini = get(f"{API}/movements/forms/partner-company/{contrato}/plan-start-date/dependents-active-contract",
                  beneficiaryCode=plano["beneficiaryCode"], unitCompany=str(plano.get("unitCompany") or "1"),
                  **evento(novo["tipo"], novo))
        corpo = montar(holder, plano, cpf_titular, contrato, novo, ini.get("startDate"), decl)
        res = {"titular": holder.get("holderName"), "carteirinha_titular": plano["beneficiaryCode"],
               "inicio": ini.get("startDate"), "evento_recente": ini.get("isRecentEvent"), "perguntas": len(lista),
               "life_data": (life.get("content") or {}) if isinstance(life, dict) else {}, "payload": corpo}
        if not executar:
            return res
        r = page.request.post(f"{LS}/{plano['beneficiaryCode']}/dependent", headers={**h, "content-type": "application/json"},
                              data=json.dumps(corpo), timeout=120000)
        res["http"], res["resposta"] = r.status, r.text()[:1500]
        if r.status >= 300:
            res["ok"] = False
            return res
        cn = str(((r.json() or {}).get("content") or {}).get("holderCode") or "")
        res["pedido"] = cn
        if not cn:
            res["ok"] = False
            return res
        try:
            res["documentos"] = get(f"{LS}/{cn}/required-documents")
        except Exception as e:  # noqa: BLE001
            res["documentos_erro"] = str(e)[:200]
        if concluir:
            page.request.get(f"{LS}/{cn}/edition-lock", headers=h, timeout=60000)
            f = page.request.post(f"{LS}/{cn}/finish-typing", headers=h, timeout=120000)
            res["concluido_http"], res["concluido_resposta"] = f.status, f.text()[:500]
            st, fim = {}, time.time() + 120
            while time.time() < fim:
                time.sleep(15)
                st = (page.request.get(f"{LS}/{cn}/status", headers=h).json().get("content") or {}).get("status") or {}
                if str(st.get("code")) not in ("22",):
                    break
            res["situacao"], res["situacao_codigo"] = st.get("description"), str(st.get("code") or "")
        res["ok"] = True
        return res
