"""07/11/2026 (André, MOV-000004 — Almir 68953885): o que a Hapvida diz HOJE do pedido de cada vida "Na operadora".

Antes o sistema só olhava os documentos exigidos da tela (os 3 estavam anexados) e não lia a PENDÊNCIA do pedido: a
Hapvida tinha registrado "710-PENDENCIA DE ESOCIAL OU CTPS DIGITAL" em 30/10 e ninguém viu por 8 dias.

- situacao(): só leitura. Lista de pedidos do contrato (status, pendência, observação) + críticas e documentos do
  pedido. Quem chama (lifetools, movimentacoes.operadora) segura a vez no portal (LOCK_PORTAL); aqui não pede de novo.
- anexar(): sobe um documento num espaço que a Hapvida ABRIU no pedido (required-documents) e confirma. A tela da
  Hapvida só deixa anexar nesses espaços (lido no código da tela em 07/11: getRequiredDocuments/uploadDocumentData/
  confirmDocuments); pendência sem espaço (ex.: vínculo eSocial/CTPS) vai por e-mail da cora@ — decisão do lifetools.
  Ver reference_portal_hapvida_anexar_documentos: tipo = description exata; nome do arquivo sem acento (400 senão).
"""
import re
import unicodedata
from datetime import date, timedelta

import httpx

import censo_saude
import exclusao_api

API = exclusao_api.API
LS = f"{API}/movements/life-screen/control-number"


# 14/12/2026 (portal.uso: 166 logins em 3 h, um por leitura): cada leitura abria um navegador e fazia login (~20-60 s).
# O login fica guardado por conta (a conta Marco é outra) e vale VALE_LOGIN_S; trocar de contrato é só o create-session.
# Login recusado na troca (401/403): faz login de novo uma vez. Quem chama segura a vez (a mesma conta, uma rotina).
VALE_LOGIN_S = 10 * 60
_logins: dict = {}                                        # conta -> (auth, quando)


def _conta(contrato: str) -> str:
    import movimentacao_saude
    return "marco" if contrato.upper() in movimentacao_saude.CONTRATOS_CONTA_MARCO else "cora"


def _sessao(contrato: str) -> dict:
    import time
    conta = _conta(contrato)
    for tentativa in (1, 2):
        guardado = _logins.get(conta)
        if tentativa == 1 and guardado and time.monotonic() - guardado[1] < VALE_LOGIN_S:
            auth = guardado[0]
        else:
            auth = exclusao_api._login(contrato)
            _logins[conta] = (auth, time.monotonic())
        try:
            censo_saude.criar_sessao_empresa(auth, contrato)  # sem isso a lista responde 400 "selecione o contrato"
            return censo_saude._headers_http(auth)
        except httpx.HTTPStatusError as e:
            _logins.pop(conta, None)
            if tentativa == 2 or e.response.status_code not in (401, 403):
                raise


def _get(h: dict, url: str, **params) -> dict:
    for _ in range(3):                                    # a Hapvida às vezes devolve 400/5xx e responde no minuto seguinte
        r = httpx.get(url, headers=h, params=params or None, timeout=90)
        if r.is_success:
            return r.json().get("content") or {}
        if r.status_code in (401, 403):                   # login guardado caiu: o próximo _sessao faz login de novo
            _logins.clear()
            break
    raise RuntimeError(f"Hapvida respondeu {r.status_code} em {url.rsplit('/', 2)[-2:]}: {r.text[:200]}")


# 22/11/2026 (varredura, MOV-25 l.1/2 Eric e Alzira, pedido 64250137 de 20/05): a Hapvida só aceita intervalo de até
# 180 dias, e o pedido mais velho que isso sumia de tudo — a conferência dizia "sem pedido", o inventário parava de vê-lo
# (13/11) e a tela seguia "Pendente, conferido hoje" com o dado congelado. O limite é o TAMANHO do intervalo, não até
# quando dá para voltar: a Cora lê em pedaços de JANELA dias, do mais novo para o mais velho, até HORIZONTE.
JANELA = 179
HORIZONTE = 540            # 18 meses; o pedido aberto mais antigo do inventário em 22/11 é de 20/05/2026


def _janela(h: dict, contrato: str, ini: date, fim: date) -> list[dict]:
    out, off = [], 0
    while True:
        c = _get(h, f"{API}/movements/status/partner-company/{contrato}/operation-types",
                 **{"start-date": ini.isoformat(), "end-date": fim.isoformat(), "offset": off, "limit": 100})
        lote = c.get("movements") or []
        out += lote
        off += len(lote)
        if not lote or off >= int(c.get("total") or 0):
            return out


def _pedidos(h: dict, contrato: str, dias: int = HORIZONTE, basta=None) -> list[dict]:
    """Todos os movimentos do contrato nos últimos `dias`, em pedaços de JANELA dias (sem repetir). basta(movimentos)
    -> True para no pedaço em que já tem o que precisa (a conferência: todos os CPFs achados)."""
    fim = date.today()
    limite = fim - timedelta(days=max(1, dias))
    out, vistos = [], set()
    while fim >= limite:
        ini = max(limite, fim - timedelta(days=JANELA))
        for m in _janela(h, contrato, ini, fim):
            chave = (m.get("controlNumber"), m.get("dependentControlNumber"), m.get("cpfNumber"), m.get("operationDescription"))
            if chave not in vistos:
                vistos.add(chave)
                out.append(m)
        if basta and basta(out):
            break
        fim = ini - timedelta(days=1)
    return out


TIPOS_INCLUSAO = ("Inclusion", "DependentInclusion", "Transfer")


def criticas_da_vida(beneficiarios: list[dict], dep_cn: str) -> list[str]:
    """Críticas (de cadastro e de documento) só da vida do pedido: titular = dependentControlNumber 0."""
    out = set()
    for b in beneficiarios:
        h = b.get("health") or {}
        if str(h.get("dependentControlNumber") or "0") != str(dep_cn or "0"):
            continue
        for chave in ("issues", "documentIssues"):
            for i in h.get(chave) or []:
                msg = i.get("message") or i.get("description") if isinstance(i, dict) else str(i)
                if msg:
                    out.add(msg)
    return sorted(out)


def _data(s: str | None) -> tuple:
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return (m.group(3), m.group(2), m.group(1)) if m else ("", "", "")


def _docs(h: dict, cn: str) -> list[dict]:
    c = _get(h, f"{LS}/{cn}/required-documents")
    return c.get("requiredDocs") or []


# 19/11/2026 (André: "você está supondo se está ativo ou batendo com nosso banco? ... é uma validação que tem que estar
# no robô"): "ativa" na tela só com o CADASTRO da Hapvida dizendo "Ativo" neste contrato — a mesma busca da tela
# "Beneficiários" do portal (companies/partner-companies/{CT}/beneficiaries?search=CPF). O pedido processado não basta.
def _cadastro(h: dict, contrato: str, cpf: str, saida: bool = False) -> list[dict] | None:
    """-> o cadastro do CPF no contrato ([] = não está), ou None se a consulta falhou.
    25/11/2026 (André, MOV-61 l.7 Fabiano: "a data tem que estar registrada no beneficiário na Hapvida. Não pode ser
    dedução"): `saida` lê a ficha de cada beneficiário (/beneficiaries/{carteirinha}) e traz a data de saída gravada
    nela (cancellationAt) — é o que a tela do beneficiário mostra. Ficha que não responde = a consulta falhou (None)."""
    try:
        c = _get(h, f"{API}/companies/partner-companies/{contrato}/beneficiaries", offset=0, limit=20, search=cpf)
    except Exception as e:                                # noqa: BLE001 — sem resposta não é "não está"
        print(f"[cadastro] {contrato} {cpf[:3]}***: {type(e).__name__}: {str(e)[:120]}")
        return None
    out = []
    for it in c.get("beneficiaries") or []:
        b = it.get("beneficiary") or {}
        if re.sub(r"\D", "", str((b.get("user") or {}).get("document") or "")).zfill(11) != cpf:
            continue
        v = {"status": b.get("status"), "carteirinha": b.get("code"), "tipo": b.get("type"),
             "contrato": (b.get("contractDetail") or {}).get("partnerCompany"),
             "nome": (b.get("user") or {}).get("name")}
        if saida and v["carteirinha"]:
            try:
                f = _get(h, f"{API}/beneficiaries/{v['carteirinha']}")
            except Exception as e:                        # noqa: BLE001 — sem a ficha não há data: não deduz
                print(f"[cadastro] ficha {contrato} {cpf[:3]}***: {type(e).__name__}: {str(e)[:120]}")
                return None
            v["saida"] = (f.get("cancellationAt") or "").strip() or None
            v["situacao"] = (f.get("statusDetail") or {}).get("description") or v["status"]
        out.append(v)
    return out


def cadastro(contrato: str, cpfs: list[str], saida: bool = False) -> dict:
    """-> {"vidas": {cpf: [cadastro]}, "falharam": [cpf]} — só leitura. `saida`: com a data de saída da ficha."""
    h = _sessao(contrato)
    vidas, falharam = {}, []
    for cpf in sorted({re.sub(r"\D", "", c).zfill(11) for c in cpfs if c}):
        r = _cadastro(h, contrato, cpf, saida)
        if r is None:
            falharam.append(cpf)
        else:
            vidas[cpf] = r
    return {"vidas": vidas, "falharam": falharam}


def situacao(contrato: str, cpfs: list[str]) -> dict:
    """-> {cpf: {...}} só para os CPFs pedidos. Sem pedido de inclusão do CPF nos últimos HORIZONTE dias: nao_achou.
    19/11/2026: cada CPF leva "cadastro" (o que a tela Beneficiários diz dele neste contrato; None = a consulta falhou)."""
    cpfs = {re.sub(r"\D", "", c).zfill(11) for c in cpfs if c}
    h = _sessao(contrato)
    por_cpf: dict[str, dict] = {}

    def achou_todos(movs):            # o pedido mais recente está no pedaço mais novo: só volta mais se faltar alguém
        return cpfs <= {str(m.get("cpfNumber") or "").zfill(11) for m in movs if m.get("operationDescription") in TIPOS_INCLUSAO}
    for m in _pedidos(h, contrato, basta=achou_todos):
        cpf = str(m.get("cpfNumber") or "").zfill(11)
        # 08/11/2026 (auditoria MOV, código da tela da Hapvida): os tipos são Inclusion, DependentInclusion, Transfer,
        # Alteration, CancellationExclusion, Suspension, Reactivation. Só "Inclusion" era lido: a vida que entrou como
        # inclusão de dependente de titular ativo ou por transferência feita pela Hapvida ficava "não achei o pedido".
        if cpf not in cpfs or m.get("operationDescription") not in TIPOS_INCLUSAO:
            continue
        atual = por_cpf.get(cpf)          # o pedido de inclusão mais recente do CPF
        chave = (_data(m.get("typingDate")), int(m.get("controlNumber") or 0))
        if not atual or chave > atual["_chave"]:
            por_cpf[cpf] = dict(m, _chave=chave)
    out = {}
    for cpf in cpfs:
        m = por_cpf.get(cpf)
        if not m:
            out[cpf] = {"nao_achou": True}
            continue
        cn = str(m["controlNumber"])
        dep_cn = str(m.get("dependentControlNumber") or "0")
        r = {"pedido": cn, "dependente": dep_cn != "0", "tipo": m.get("operationDescription"),
             "situacao": m.get("processingStatusDescription"), "situacao_codigo": str(m.get("processingStatus") or ""),
             "situacao_em": m.get("statusDate"), "digitado_em": m.get("typingDate"), "vigencia": m.get("startDate"),
             "pendencia": (m.get("pendingDescription") or "").strip() or None,
             "observacao": (m.get("observation") or "").strip() or None, "criticas": [], "documentos": []}
        if r["situacao_codigo"] not in ("99",):           # ativo: nada mais a ler
            try:
                iss = _get(h, f"{LS}/{cn}/issues").get("beneficiaries") or []
                # 08/11/2026 (MOV-000012 Daniel/Gabriel, pedido 69829162): as críticas vêm por vida
                # (health.dependentControlNumber; 0 = titular) — antes todas iam para todas as vidas do pedido; e as de
                # documento (documentIssues) nem eram lidas
                r["criticas"] = criticas_da_vida(iss, dep_cn)
                for d in _docs(h, cn):
                    if re.sub(r"\D", "", str(d.get("document") or "")).zfill(11) != cpf:
                        continue
                    r["documentos"] = [{"tipo": x.get("description"), "obrigatorio": bool(x.get("required")),
                                        "anexado": bool(x.get("fileName")), "anexado_em": x.get("uploadDate"),
                                        "aceita": x.get("groupDocuments") or []} for x in d.get("documents") or []]
            except Exception as e:                        # críticas/documentos são complemento: a situação já vale
                r["erro_detalhe"] = f"{type(e).__name__}: {e}"[:200]
        out[cpf] = r
    for cpf, r in out.items():
        r["cadastro"] = _cadastro(h, contrato, cpf)
    return out


def _sem_acento(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9._ -]", "_", s).strip() or "documento"


def _anexos(docs: list[dict]) -> list[dict]:
    """Os anexos já feitos de uma vida, como a tela manda na confirmação (q_ do main.229a5ef7.js)."""
    return [{"documentType": x["description"], "fileName": x["fileName"], "name": x.get("name") or "",
             "path": x.get("path") or "", "type": x.get("type") or ""}
            for x in docs or [] if (x.get("fileName") or "").strip()]


def confirmacao(requeridos: list[dict], pedido: str) -> dict:
    """O corpo do POST required-documents: titular e dependentes, cada um com TODOS os anexos dele."""
    tit = next((r for r in requeridos if str(r.get("type") or "").lower() in ("titular", "holder")), None)
    deps = [r for r in requeridos if r is not tit]
    # 18/11/2026 (MOV-45, pedido 70251052): a Hapvida passou a recusar o número como inteiro — 400 "$.holder.controlCode:
    # could not be converted to System.String" (o anexo subia e a confirmação falhava). Vai como texto, como a tela.
    return {"holder": {"controlCode": str((tit or {}).get("controlNumber") or pedido), "attachments": _anexos((tit or {}).get("documents"))},
            "dependents": [{"controlCode": str(d.get("controlNumber") or ""), "attachments": _anexos(d.get("documents"))} for d in deps]}


def _com_o_novo(req: list[dict], vida_cn, tipo: str, c: dict) -> list[dict]:
    """Os documentos do pedido com o arquivo que acabou de subir no espaço `tipo` da vida, como a tela faz (ela confirma
    com a resposta do upload — fileName, name, path, contentType — e não com uma releitura; trocar = substituir)."""
    novo = {"description": tipo, "required": True, "fileName": c.get("fileName"), "name": c.get("name") or "",
            "path": c.get("path") or "", "type": c.get("contentType") or c.get("type") or ""}
    out = []
    for r in req:
        r = dict(r, documents=[dict(x) for x in r.get("documents") or []])
        if str(r.get("controlNumber")) == str(vida_cn):
            i = next((k for k, x in enumerate(r["documents"]) if x.get("description") == tipo), None)
            if i is None:
                r["documents"].append(novo)
            else:
                r["documents"][i].update({k: v for k, v in novo.items() if k != "required"})
        out.append(r)
    return out


def _nome_no_espaco(tipo: str, nome: str) -> str:
    """Sem acento (a Hapvida recusa com 400) e com o espaço no começo: dois arquivos 'documento.pdf' em espaços
    diferentes não se confundem no pedido."""
    pre = re.sub(r"[^A-Z0-9]+", "_", _sem_acento(tipo).upper()).strip("_")[:24]
    return f"{pre}-{_sem_acento(nome)}"


def anexar(contrato: str, pedido: str, cpf: str, tipo: str, nome: str, mime: str, conteudo: bytes) -> dict:
    """Sobe o arquivo no espaço `tipo` da vida `cpf` (titular OU dependente) e confirma os documentos do pedido.
    09/11/2026 (André/Vinicios: um campo por documento, também do dependente): a tela da Hapvida sobe no número de
    controle DA VIDA (requiredDocs[].controlNumber) com o número e o CPF do TITULAR no formulário, e confirma titular +
    dependentes juntos.
    10/11/2026 (André: "se preocupou com retornos de erros, na ida e no retorno?"): cada etapa diz o que já aconteceu —
      antes do upload: exceção (502 no app: nada subiu, pode repetir);
      upload sem resposta: incerto (pode ter subido — não repete sozinho);
      upload recusado: ok False (nada subiu);
      depois do upload: anexado True em qualquer falha (subiu; não repetir o upload, só confirmar);
      confirmado, mas o espaço segue vazio na releitura: anexado True (a Hapvida não registrou).
    -> {"ok": bool, "faltam": [...], "erro": str?, "anexado"?, "incerto"?, "sem_espaco"?, "pedido_fechado"?}"""
    cpf = re.sub(r"\D", "", cpf).zfill(11)
    h = _sessao(contrato)
    req = _docs(h, pedido)
    vida = next((d for d in req if re.sub(r"\D", "", str(d.get("document") or "")).zfill(11) == cpf), None)
    if not vida:
        return {"ok": False, "sem_espaco": True, "erro": f"o pedido {pedido} não tem documentos para o CPF informado"}
    espacos = [x.get("description") for x in vida.get("documents") or []]
    if tipo not in espacos:
        return {"ok": False, "sem_espaco": True,
                "erro": f"o pedido {pedido} não tem o espaço '{tipo}' (tem: {', '.join(filter(None, espacos))})"}
    tit = next((r for r in req if str(r.get("type") or "").lower() in ("titular", "holder")), vida)
    arq = _nome_no_espaco(tipo, nome)
    try:
        up = httpx.post(f"{LS}/{vida.get('controlNumber') or pedido}/document",
                        headers={k: v for k, v in h.items() if k != "Accept"}, timeout=120,
                        files={"file": (arq, conteudo, mime)},
                        data={"holderControlNumber": str(tit.get("controlNumber") or pedido), "type": tipo,
                              "holderDocumentNumber": re.sub(r"\D", "", str(tit.get("document") or cpf)).zfill(11)})
    except (httpx.TimeoutException, httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError) as e:
        return {"ok": False, "incerto": True, "erro": f"o upload ficou sem resposta ({type(e).__name__}): pode ter subido"}
    if not up.is_success:
        return {"ok": False, "erro": f"upload respondeu {up.status_code}: {up.text[:200]}"}
    try:
        c = (up.json() or {}).get("content") or {}
        if not c.get("fileName"):
            return {"ok": False, "anexado": True, "erro": f"o upload respondeu sem o nome do arquivo: {up.text[:200]}"}
        req = _com_o_novo(_docs(h, pedido), vida.get("controlNumber"), tipo, c)
        conf = httpx.post(f"{LS}/{pedido}/required-documents", headers=h, timeout=90, json=confirmacao(req, pedido))
        if not conf.is_success:
            return {"ok": False, "anexado": True, "erro": f"anexou, mas a confirmação respondeu {conf.status_code}: {conf.text[:200]}"}
        depois = next((d for d in _docs(h, pedido) if re.sub(r"\D", "", str(d.get("document") or "")).zfill(11) == cpf), {})
    except Exception as e:                       # o arquivo já subiu: nunca repetir o upload sozinho
        return {"ok": False, "anexado": True, "erro": f"anexou, mas falhou depois ({type(e).__name__}: {e})"[:300]}
    no_espaco = next((x for x in depois.get("documents") or [] if x.get("description") == tipo), {})
    faltam = [x["description"] for x in depois.get("documents") or [] if x.get("required") and not x.get("fileName")]
    if not (no_espaco.get("fileName") or "").strip():
        return {"ok": False, "anexado": True, "faltam": faltam,
                "erro": f"confirmou, mas o espaço '{tipo}' continua vazio no pedido {pedido}"}
    return {"ok": True, "faltam": faltam, "arquivo": no_espaco.get("fileName") or arq}


# ── Odonto Premium no Legado (07/11/2026, André: "valida se ainda tem captcha") ─────────────────────────
# O login do robô no Legado passa (o captcha só barra o formulário de inclusão). Só leitura: "Status Movimentação"
# (pedidos do mês corrente e do anterior: status 0 digitado, 1 pendente de documentação, 2 cancelado, 8 autorizado,
# 9 processado, 17 em validação de dados — com a PENDÊNCIA) e "Lista Usuários Ativos" (CPF de quem já está ativo).
def _texto(html: str) -> str:
    import html as H
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", t)))


def legado_situacao(cod: str) -> dict:
    """-> {"ativos": [cpf], "cartoes": {cpf: [carteirinha]}, "pedidos": [{nome, cpf, status, pendencia, digitado}]}.
    SessaoLegado se o login recusar."""
    import odonto_premium
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            menu = odonto_premium._login(b.new_page(), cod)
        finally:
            b.close()
    # as telas são HTML simples com a sessão na URL: httpx é rápido (a lista de usuários tem ~1,7 MB e o "networkidle"
    # do navegador não termina)
    telas = {}
    for tela in ("Status", "Usuario"):
        r = httpx.get(menu.replace("SistemaMenu", tela), timeout=180)
        r.raise_for_status()
        telas[tela] = r.content.decode("latin-1")
    ativos = sorted({re.sub(r"\D", "", c) for c in re.findall(r"\d{3}\.\d{3}\.\d{3}-\d{2}", telas["Usuario"])})
    # 28/11/2026 (André: "todo chamado encerrado deve finalizar com a vida e a carteirinha"): a carteirinha de cada CPF,
    # pelo TEXTO da lista (no HTML o CPF e o código ficam em células separadas e a regex perdia os dependentes)
    cartoes: dict[str, list[str]] = {}
    for c, k in re.findall(r"(\d{3}\.\d{3}\.\d{3}-\d{2})\s+(?:\d+\s+)?([A-Z0-9]{5}\d{9})", _texto(telas["Usuario"])):
        lista = cartoes.setdefault(re.sub(r"\D", "", c), [])
        if k not in lista:
            lista.append(k)
    pedidos = []
    tx = _texto(telas["Status"])
    for m in re.finditer(r"NOME:\s*(.+?)\s+CPF:\s*(\d+)\s+DT\. NASC:.*?DT\. DIG:\s*(\d{2}/\d{2}/\d{4})\s+STATUS:\s*(\d+)"
                         r"(.*?)(?=NOME:|$)", tx):
        pend = re.search(r"PEND[ÊE]NCIA:\s*(.+?)(?:\s+NOME:|$)", m.group(5))
        pedidos.append({"nome": m.group(1).strip(), "cpf": m.group(2).zfill(11), "digitado": m.group(3),
                        "status": m.group(4), "pendencia": pend.group(1).strip() if pend else None})
    # 11/12/2026 (André, aprendizado da Warmroom): o pedido "1" (pendente) quase nunca traz o motivo na tela Status. O
    # motivo real está em "Movimentações Pendentes" (pr_BaixaPedidoPendente): 373/201/499 = cadastro antigo divergente,
    # 145 = preso à pendência de outra vida do mesmo pedido. Só leitura.
    if any(p["status"] == "1" and not p["pendencia"] for p in pedidos):
        try:
            r = httpx.get(_url_pendentes(menu), timeout=180)
            r.raise_for_status()
            motivos = pendentes_legado(r.content.decode("latin-1"))
        except Exception:                                   # noqa: BLE001 — sem a tela: fica como estava
            motivos = []
        for p in pedidos:
            # mesma pessoa: nome igual E o CPF da tela Status (o do titular, para o dependente) é o da vida ou o do
            # titular do pedido; só com um candidato (homônimo não pega o pedido do outro: dev-senior 11/12)
            cands = [m for m in motivos if m["nome"] == p["nome"] and p["cpf"] in (m["cpf"], m["titular"])]
            m = cands[0] if len(cands) == 1 else None
            if m and p["status"] == "1":
                p.update(pendencia=p["pendencia"] or m["motivo"], controle=m["controle"], inicio=m["inicio"],
                         titular_do_pedido=m["titular"])
    return {"ativos": ativos, "cartoes": cartoes, "pedidos": pedidos}


def _url_pendentes(menu: str) -> str:
    return re.sub(r"webNewCadastroUsuario\.\w+\?", "webNewCadastroUsuario.pr_BaixaPedidoPendente?pTpOperacao=1&", menu)


def pendentes_legado(html: str) -> list[dict]:
    """Tela "Movimentações Pendentes" do Legado -> [{cpf, controle, titular (cpf), inicio, motivo, nome}]."""
    out: list[dict] = []
    for bloco in re.split(r'<input id="_(?=\d+" type="checkbox")', html)[1:]:
        controle = re.match(r"\d+", bloco).group(0)
        tx = _texto(bloco)
        tit_cpf = None
        for m in re.finditer(r"(TITULAR|DEPENDENTE):\s*(.+?)\s+(?:DATA INICIO|Data de in[íi]cio):\s*(\d{2}/\d{2}/\d{4})"
                             r".*?CPF:\s*([\d.\-]+)(.*?)(?=(?:TITULAR|DEPENDENTE):|$)", tx):
            cpf = re.sub(r"\D", "", m.group(4)).zfill(11)
            if m.group(1) == "TITULAR":
                tit_cpf = cpf
            pend = re.search(r"PEND[ÊE]NCIA NA DOCUMENTA[ÇC][ÃA]O:\s*(.+?)(?:\s+Dependentes:|$)", m.group(5))
            out.append({"cpf": cpf, "controle": controle, "titular": tit_cpf, "inicio": m.group(3), "nome": m.group(2).strip(),
                        "motivo": re.split(r"\s+Hapvida Institucional", pend.group(1))[0].strip() if pend else None})
    return out


# ── críticas dos arquivos (10/11/2026, André: "também não tem crítica de fora do portal?") ─────────────────────
# A lista de pedidos só traz vida que VIROU pedido. A crítica (o arquivo subiu e a vida não virou pedido) está na
# movimentação por arquivo: movements-list -> lifes-with-summary?review=true, vida com status "Reviewed". Só leitura.
REVISADO = ("FileProcessedWithReview", "ProcessFileWithPendency")


def criticas_contrato(contrato: str, dias: int = 30) -> list[dict]:
    """-> [{controle, enviado_em, cpf, nome, papel, mensagens}] das vidas criticadas nos arquivos dos últimos `dias`."""
    mov = f"{API}/movements/partner-company"           # o mesmo de saneamento.coleta_portal.MOV
    h = _sessao(contrato)
    limite = (date.today() - timedelta(days=dias)).isoformat()
    out, off = [], 0
    while off < 3000:
        c = _get(h, f"{mov}/{contrato}/movements-list", offset=off, limit=100)
        lote = c.get("movements") or []
        if not lote:
            break
        off += len(lote)
        velhos = 0
        for m in lote:
            criado = str(m.get("createdAt") or "")[:10]
            if criado and criado < limite:
                velhos += 1
                continue
            if m.get("status") not in REVISADO:
                continue
            cc, voff = str(m["controlCode"]), 0
            while True:
                v = _get(h, f"{mov}/{contrato}/control-code/{cc}/lifes-with-summary", review="true", offset=voff, limit=200)
                vidas = v.get("data") or []
                for x in vidas:
                    if x.get("status") != "Reviewed":
                        continue
                    life = x.get("life") or {}
                    out.append({"controle": cc, "enviado_em": criado, "cpf": re.sub(r"\D", "", str(life.get("document") or "")).zfill(11),
                                "nome": life.get("name"), "papel": life.get("beneficiaryType"),
                                "mensagens": [str(r) for r in x.get("reviews") or []][:5]})
                voff += len(vidas)
                if not vidas or voff >= int(v.get("total") or 0):
                    break
        if velhos == len(lote):                  # a lista vem da mais nova para a mais velha
            break
    return out
