import os

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel

import base64
import tempfile

import boletos_saude
import cadastro
import censo_legado
import censo_saude
import ciclo_criticas
import copart_saude
import documentos_legado
import documentos_saude
import enviar_documentos
import exclusao_api
import movimentacao_saude
import portal_vez
import scraper

app = FastAPI()

# 17/10/2026 (obra 1, publicação segura): quantos pedidos e tarefas em segundo plano estão rodando agora. O
# publicar_hapvida_check.sh só troca o container quando chega a zero (reiniciar no meio derrubava upload em andamento).
import threading  # noqa: E402

_OCUPADO = {"n": 0}
_TRAVA_OCUPADO = threading.Lock()


def _ocupar(delta: int) -> None:
    with _TRAVA_OCUPADO:
        _OCUPADO["n"] += delta


@app.middleware("http")
async def _conta_ocupado(request, call_next):
    if request.url.path in ("/health", "/saude/ocupado"):
        return await call_next(request)
    _ocupar(1)
    try:
        return await call_next(request)
    finally:
        _ocupar(-1)


def em_segundo_plano(fn):
    """Tarefa de segundo plano que conta como ocupado enquanto roda."""
    def rodar(*a, **k):
        _ocupar(1)
        try:
            return fn(*a, **k)
        finally:
            _ocupar(-1)
    return rodar


@app.get("/saude/ocupado")
def saude_ocupado():
    return {"ocupado": _OCUPADO["n"]}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/run")
def run():
    return scraper.run_all()


@app.post("/run-censo-legado")
def run_censo_legado():
    """Grupo legado (portal = LEGADO no cadastro). Roda em
    dry-run - nao commita nada (ver auto_commit.py, ainda nao ativado)."""
    project = os.environ["GCP_PROJECT"]
    return censo_legado.run_censo_legado(project, sorted(cadastro.contratos_legado()))


@app.post("/run-censo-saude")
def run_censo_saude():
    """Grupo saude (0KFXW/WARQU + coligadas), via API moderna. Roda em
    dry-run - nao commita nada (ver auto_commit.py, ainda nao ativado)."""
    project = os.environ["GCP_PROJECT"]
    creds = scraper.get_credentials(project, "hapvida-portal-saude")
    bruto = censo_saude.run_censo_saude(creds["usuario"], creds["senha"])

    resultados = []
    for r in bruto["resultados"]:
        if r["status"] != "ok":
            resultados.append(r)
            continue
        dry_run = censo_legado._rodar_loader_dry_run(r["csv_bytes"])
        resultados.append({
            "codigo": r["codigo"],
            "status": "ok",
            "csv_len": r["csv_len"],
            "dry_run": dry_run,
        })
    return {"resultados": resultados}


@app.post("/run-copart-saude")
@portal_vez.na_vez   # 01/11/2026 (inspeção MOV, A6): uma rotina por vez na conta Cora
def run_copart_saude():
    """Grupo saude (0KFXW/WARQU + coligadas) - detalhe por procedimento do Copart, ciclo
    aberto (#106). Grava de verdade em copart_saude_detalhe (banco lifetools) - nao e dry-run,
    o dado some do endpoint da Hapvida depois que fatura, entao precisa persistir aqui."""
    project = os.environ["GCP_PROJECT"]
    creds = scraper.get_credentials(project, "hapvida-portal-saude")
    return copart_saude.run_copart_saude(creds["usuario"], creds["senha"])


@app.post("/run-boletos-saude")
@portal_vez.na_vez   # 01/11/2026 (inspeção MOV, A6): uma rotina por vez na conta Cora
def run_boletos_saude():
    """Grupo saude (0KFXW/WARQU + coligadas) - faturas/boletos via
    billings/partner-company/{codigo}/bills/search (#84). Grava de verdade
    (upsert por billing_number+numero, idempotente) - nao e dry-run."""
    project = os.environ["GCP_PROJECT"]
    creds = scraper.get_credentials(project, "hapvida-portal-saude")
    return boletos_saude.run_boletos_saude(creds["usuario"], creds["senha"])


@app.post("/run-mapear-documentos-saude")
@portal_vez.na_vez   # 01/11/2026 (inspeção MOV, A6): uma rotina por vez na conta Cora
def run_mapear_documentos_saude():
    """Grupo saude - checa disponibilidade de Nota Fiscal e Relatorio Analitico
    (PDF) na fatura mais recente de cada contrato, grava em `faturas`
    (nfe_disponivel, relatorio_analitico_disponivel). So mapeia/registra
    disponibilidade - nao baixa nem envia nada."""
    project = os.environ["GCP_PROJECT"]
    creds = scraper.get_credentials(project, "hapvida-portal-saude")
    return documentos_saude.run_mapear_documentos(creds["usuario"], creds["senha"])


@app.post("/run-davjv-marco")
@portal_vez.na_vez   # 01/11/2026 (inspeção MOV, A6): uma rotina por vez na conta Cora
def run_davjv_marco():
    """DAVJV (#147) - a conta da Carol (hapvida-portal-saude) NAO tem acesso
    a esse contrato (create-session dava 400 Bad Request desde 31/07). A
    conta nova do Marcos (hapvida-portal-saude-marco) tem. Como essa conta
    so' enxerga 12 contratos (11 ja cobertos pela Carol + DAVJV/B6PJX),
    rodar so' DAVJV aqui evita trabalho duplicado com os crons normais.
    Boletos + coparticipacao (B6PJX e' Odonto Puro, sempre 0 faturas - nao
    precisa rodar boletos nele, so' existe pra registro)."""
    import boletos_saude as bs
    import copart_saude as cs
    from playwright.sync_api import sync_playwright
    from censo_saude import login_saude
    from datetime import date

    project = os.environ["GCP_PROJECT"]
    creds = scraper.get_credentials(project, "hapvida-portal-saude")  # 15/10/2026: Cora (backup: hapvida-portal-saude-marco)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        try:
            auth = login_saude(page, creds["usuario"], creds["senha"])
        finally:
            browser.close()

    resultado = {}
    try:
        linhas = bs.capturar_boletos_contrato(auth, "DAVJV", "2025-01-01", date.today().replace(year=date.today().year + 1).isoformat())
        resultado["boletos"] = {"faturas": len(linhas), **bs.upsert_faturas(linhas, fonte=f"davjv_marco_{date.today().isoformat()}")}
    except Exception as e:
        resultado["boletos"] = {"erro": str(e)}

    try:
        linhas_copart = cs.capturar_copart_contrato(auth, "DAVJV")
        resultado["copart"] = {"linhas": len(linhas_copart), "gravadas": cs.upsert_copart(linhas_copart)}
    except Exception as e:
        resultado["copart"] = {"erro": str(e)}

    return resultado


class Inclusao(BaseModel):
    codigo_contrato: str
    arquivo_txt_base64: str
    nome_arquivo: str = "movimentacao.txt"


@app.post("/run-inclusao")
def run_inclusao(payload: Inclusao):
    """#150 - Sobe um arquivo de movimentacao (.txt, 829 chars/linha, ja gerado por
    /converter no service lifetools-api) no portal-empresa moderno da Hapvida, contrato
    identificado por codigo_contrato (campo 132a do arquivo). Pensado pra Cora chamar depois
    de POST /converter, com o mesmo arquivo que ele devolveu.

    PARA no 200 OK do upload - nao checa status de processamento (ver notas detalhadas em
    movimentacao_saude.py sobre por que checar logo depois e' enganoso). O resultado real
    (processado / com criticas) so' se sabe horas depois - checar separado, ver
    scripts_cowork/patch2_modalidade/150_checar_status_inclusoes_24h.py no repo lifetools."""
    project = os.environ["GCP_PROJECT"]
    conteudo = base64.b64decode(payload.arquivo_txt_base64)
    # 17/10/2026: portão do layout — o que derruba o arquivo inteiro na Hapvida não sobe (vira erro técnico pro André)
    ruins = ciclo_criticas.linhas_que_derrubam(conteudo)
    if ruins:
        return {"status": 422, "erro": "arquivo barrado no portão do layout (derrubaria o arquivo inteiro na Hapvida): "
                                       + "; ".join(ruins[:5])}

    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
        tmp.write(conteudo)
        caminho_tmp = tmp.name

    import portal_envio
    try:
        resultado = movimentacao_saude.run_inclusao(project, payload.codigo_contrato.upper(), caminho_tmp)
    except portal_envio.Duplicado as e:
        # 01/11/2026 (inspeção MOV, decisão 1): o mesmo arquivo já foi entregue neste contrato nos últimos 7 dias —
        # não sobe; quem chamou recebe o envio anterior (com a movimentação, se já achada) para conferir, não repetir
        d = e.envio
        return {"status": 409, "duplicado": True, "erro": str(e), "envio_anterior": d["id"],
                "protocolo_portal": d.get("protocolo"), "estado_anterior": d.get("estado")}
    finally:
        os.unlink(caminho_tmp)
    # 17/10/2026 (André: "ter certeza que 'vidas enviadas à Hapvida' é verdade"): o 200 do upload não prova que a
    # movimentação existe. Procura o arquivo na lista de movimentações do contrato e devolve o número dela.
    if resultado.get("status") == 200:
        try:
            resultado["protocolo_portal"] = ciclo_criticas._achar_protocolo(
                payload.codigo_contrato.upper(), os.path.basename(caminho_tmp), tentativas=2)
            portal_envio.conferido(os.path.basename(caminho_tmp), resultado["protocolo_portal"])
        except Exception as e:
            print(f"[run-inclusao] não consegui conferir na lista do portal: {type(e).__name__}: {e}")
            resultado["protocolo_portal"] = None
    return resultado


class SessaoLegado(BaseModel):
    url_nota_fiscal: str | None = None
    url_coparticipacao: str | None = None
    url_status_boleto: str | None = None
    contrato_codigo: str | None = None
    fonte: str = "manual"


class EnvioDocumentos(BaseModel):
    codigo: str
    destinatario: str = "andre.aguiar@ra-beneficios.com.br"
    cc: str = ""
    bcc: str = ""
    enviar_email: bool = True


@app.post("/enviar-documentos-contrato")
def enviar_documentos_contrato(payload: EnvioDocumentos):
    """Grupo Saude - baixa Boleto/Nota Fiscal/Relatorio Analitico da fatura
    mais recente (saude + coparticipacao, se existir) + coparticipacao
    analitico do nosso banco, monta e-mail com tabela de anexos, envia via
    Graph (noreply@ra-beneficios.com.br). Pensado pra Cora chamar.

    DAVJV/B6PJX (#147) NAO usam a conta da Carol - create-session da 400
    Bad Request desde 31/07 (ver /run-davjv-marco). Usam a conta do Marcos
    (hapvida-portal-saude-marco), a unica com acesso a esse contrato -
    achado real 31/08/2026 (#152), so' descoberto de novo na hora de ligar
    o envio de documentos pra esse codigo. Se aparecer 400/erro de sessao
    pra outro codigo novo, o mesmo problema pode se repetir - conferir
    qual conta realmente enxerga o contrato antes de assumir Carol."""
    project = os.environ["GCP_PROJECT"]
    secret_id = "hapvida-portal-saude"  # 15/10/2026: tudo na Cora (DAVJV/B6PJX testados); backup: hapvida-portal-saude-marco
    creds = scraper.get_credentials(project, secret_id)
    return enviar_documentos.montar_e_enviar(
        payload.codigo.upper(), payload.destinatario, project, creds["usuario"], creds["senha"],
        payload.enviar_email, payload.cc, payload.bcc
    )


@app.post("/processar-sessao-legado")
def processar_sessao_legado(payload: SessaoLegado):
    """Grupo Legado - Andre passa URL(s) de sessao ja autenticada manualmente
    (login bloqueado por captcha, #77 - nunca automatizado aqui). So faz GET
    direto nas URLs recebidas, parseia e grava em faturas_legado /
    copart_legado_detalhe. Nao tenta logar - sessao expirada = erro no resultado.

    url_status_boleto (#146): pagina Bemobi (webNewBoletoEmpresa.obrigacaoListaBemobi)
    - iframe presente = Em Aberto, ausente = Liquidado. Precisa vir com
    contrato_codigo (ex: 'S7HNK') pra saber em qual fatura gravar o status."""
    return documentos_legado.processar_sessao_legado(
        payload.url_nota_fiscal,
        payload.url_coparticipacao,
        payload.url_status_boleto,
        payload.contrato_codigo,
        payload.fonte,
    )


# ── Motor de Exclusao (Cora: menu Operadoras -> Hapvida -> Realizar Procedimento de Exclusao) ──────────────
# 3 passos separados, cada um disparado por um clique do solicitante. Nada e' enviado sem o clique em
# "enviar"; a onda dos dependentes so' depois da dos titulares processada. Ver exclusao_api.py.

class ExclusaoAnalisar(BaseModel):
    planilha_base64: str
    nome_arquivo: str
    solicitante_upn: str


class ExclusaoAprovar(BaseModel):
    lote: str
    aprovador_upn: str
    checklist_ok: bool = False
    decisoes: dict = {}
    checklist_nao_se_aplica: str | None = None   # 02/11/2026 (A15): transferência no grupo — art. 30/31 não se aplica


class ExclusaoEnviar(BaseModel):
    lote: str
    onda: str
    hash: str
    solicitante_upn: str


def _exclusao(fn, *args):
    try:
        return fn(*args)
    except exclusao_api.PendenciaAprovacao as e:
        # regra de negocio (falta decisao, onda fora de ordem, hash diferente...) - 409 com texto pra Cora mostrar
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/exclusao/analisar")
def exclusao_analisar(p: ExclusaoAnalisar):
    return _exclusao(exclusao_api.analisar, p.planilha_base64, p.nome_arquivo, p.solicitante_upn)


@app.post("/exclusao/aprovar")
def exclusao_aprovar(p: ExclusaoAprovar):
    return _exclusao(exclusao_api.aprovar, p.lote, p.aprovador_upn, p.checklist_ok, p.decisoes, p.checklist_nao_se_aplica)


@app.post("/exclusao/enviar")
def exclusao_enviar(p: ExclusaoEnviar):
    return _exclusao(exclusao_api.enviar, p.lote, p.onda, p.hash, p.solicitante_upn)


# ── Ciclo de críticas (08/10/2026) — menu "Analisar críticas" e cartão de aprovação da Cora ──────────────────
class CicloMovimentacoes(BaseModel):
    contrato: str
    data: str  # AAAA-MM-DD


class CicloRodar(BaseModel):
    contrato: str
    controles: list[str]
    solicitante_upn: str


class CicloAprovar(BaseModel):
    execucao_id: int
    escopo: str  # AUTOMATICO | COM_SUGERIDAS
    aprovado_por: str


class CicloDescartar(BaseModel):
    execucao_id: int
    por: str


def _ciclo(fn, *args):
    try:
        return fn(*args)
    except ciclo_criticas.Recusa as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/ciclo/movimentacoes")
def ciclo_movimentacoes(p: CicloMovimentacoes):
    return {"movimentacoes": _ciclo(ciclo_criticas.movimentacoes_do_dia, p.contrato.upper(), p.data)}


def _ciclo_em_segundo_plano(p: CicloRodar) -> None:
    try:
        ciclo_criticas.rodar(p.contrato, p.controles, {"origem": "MENU", "solicitante": p.solicitante_upn, "rodada": 1})
    except ciclo_criticas.Recusa as e:
        ciclo_criticas._cora("/notificar", {"upn": p.solicitante_upn, "texto": f"⚠️ Não analisei: {e}"})
    except Exception as e:
        print(f"[ciclo] erro na análise {p.contrato} {p.controles}: {type(e).__name__}: {e}")
        ciclo_criticas._cora("/notificar", {"upn": p.solicitante_upn,
                                            "texto": "⚠️ A análise de críticas deu erro técnico — avisei o André."})
        ciclo_criticas._cora("/notificar", {"upn": ciclo_criticas.ciclo.ADMIN,
                                            "texto": f"🛠️ Ciclo de críticas falhou ({p.contrato} {p.controles}): {type(e).__name__}"})


@app.post("/ciclo/rodar", status_code=202)
def ciclo_rodar(p: CicloRodar, tarefas: BackgroundTasks):
    if not p.controles:
        raise HTTPException(status_code=409, detail="escolha ao menos uma movimentação")
    tarefas.add_task(em_segundo_plano(_ciclo_em_segundo_plano), p)
    return {"aceito": True}


class CicloCorrecao(BaseModel):
    arquivo_base64: str
    nome_arquivo: str
    solicitante_upn: str
    solicitante_nome: str | None = None


def _correcao_em_segundo_plano(rec: dict, p: CicloCorrecao) -> None:
    try:
        ciclo_criticas.processar_correcao(rec, p.nome_arquivo, p.solicitante_upn, p.solicitante_nome)
    except Exception as e:
        print(f"[correcao] erro na solicitação {rec.get('solicitacao_id')}: {type(e).__name__}: {e}")
        ciclo_criticas._cora("/notificar", {"upn": p.solicitante_upn,
                                            "texto": "⚠️ A correção deu erro técnico no motor — avisei o André. Não precisa reenviar."})
        ciclo_criticas._cora("/notificar", {"upn": ciclo_criticas.ciclo.ADMIN,
                                            "texto": f"🛠️ Correção {rec.get('solicitacao_id')} ({p.nome_arquivo}) falhou: "
                                                     f"{type(e).__name__}: {str(e)[:200]}"})


@app.post("/ciclo/correcao")
def ciclo_correcao(p: CicloCorrecao, tarefas: BackgroundTasks):
    """17/10/2026: volta da planilha de correção do pós-vendas. Responde na hora; o motor roda em segundo plano e a
    Cora avisa o resultado (uma mensagem, com a planilha só do que ainda trava)."""
    rec = ciclo_criticas.receber_correcao(base64.b64decode(p.arquivo_base64), p.nome_arquivo, p.solicitante_upn)
    if rec.get("ok"):
        tarefas.add_task(em_segundo_plano(_correcao_em_segundo_plano), rec, p)
    return {"ok": rec["ok"], "mensagem": rec["mensagem"], "linhas": rec.get("linhas", 0)}


@app.post("/ciclo/aprovar")
def ciclo_aprovar(p: CicloAprovar):
    if p.escopo not in ("AUTOMATICO", "COM_SUGERIDAS"):
        raise HTTPException(status_code=409, detail="escopo inválido")
    return _ciclo(ciclo_criticas.aprovar, p.execucao_id, p.escopo, p.aprovado_por)


class InclusaoDecisao(BaseModel):
    inclusao_id: int
    acao: str
    por: str


@app.post("/inclusao/decisao")
def inclusao_decisao(p: InclusaoDecisao):
    """PROCESSO_INCLUSAO_HAPVIDA.md (15/10/2026), passo 17: Continuar incluindo / Finalizar / Quero o arquivo."""
    import ciclo_inclusao
    try:
        return ciclo_inclusao.decidir(p.inclusao_id, p.acao, p.por)
    except ciclo_inclusao.Recusa as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/ciclo/descartar")
def ciclo_descartar(p: CicloDescartar):
    return _ciclo(ciclo_criticas.descartar, p.execucao_id, p.por)


# ── Porta de entrada da inclusão (13/10/2026): quem do arquivo já está ativo na Hapvida (consulta ao vivo) ──
class PremiumIncluir(BaseModel):
    codigo: str
    familias: list[dict]
    sessao: dict | None = None      # 04/11/2026: {pPessoa, pIdSessao} colada pelo André (captcha no login do robô)
    saude: str | None = None        # 06/11/2026: contrato de Saúde — o Premium vai com o cadastro ativo lá


class PremiumPreCancelar(BaseModel):
    codigo: str
    acoes: list[list]
    sessao: dict | None = None


class SessaoLegadoIn(BaseModel):
    pPessoa: str
    pIdSessao: str


@app.post("/legado/sessao/conferir")
def legado_sessao_conferir(p: SessaoLegadoIn):
    """Só leitura: a sessão do Legado colada na tela está viva? -> {"codigo": "S7HNK"}; 409 se vencida."""
    import odonto_premium
    try:
        return {"codigo": odonto_premium.conferir_sessao(p.model_dump())}
    except odonto_premium.SessaoLegado as e:
        raise HTTPException(status_code=409, detail=str(e))


def _codigo_legado(codigo: str) -> str:
    import re as _re
    cod = codigo.strip().upper()
    if not _re.fullmatch(r"[0-9A-Z]{5}", cod):
        raise HTTPException(status_code=400, detail="código de contrato inválido")
    return cod


@app.post("/odonto-premium/incluir")
def odonto_premium_incluir(p: PremiumIncluir):
    """Portal de Movimentações (28/10/2026): famílias no formulário do Odonto Premium do Legado, junto com a Saúde.
    -> {"resultado": {cpf_titular: {titular, deps: {cpf: msg}}}}. Envia de verdade: só o portal chama, pela fila."""
    import odonto_premium
    if not p.familias or len(p.familias) > 300:
        raise HTTPException(status_code=400, detail="lista de famílias vazia ou grande demais")
    try:
        return {"resultado": odonto_premium.incluir(_codigo_legado(p.codigo), p.familias, p.sessao,
                                                    (p.saude or "").strip().upper() or None)}
    except odonto_premium.SessaoLegado as e:      # nada foi enviado: o portal espera a sessão
        raise HTTPException(status_code=428, detail=str(e))


@app.post("/odonto-premium/pre-cancelar")
def odonto_premium_pre_cancelar(p: PremiumPreCancelar):
    """Portal de Movimentações (28/10/2026): Saúde que não entrou -> pré-cancela o Odonto Premium já cadastrado.
    -> {"resultado": {cpf: "OK ..." | "SEM_CODIGO" | "FALHA: ..."}}"""
    import odonto_premium
    if not p.acoes or len(p.acoes) > 300:
        raise HTTPException(status_code=400, detail="lista de ações vazia ou grande demais")
    try:
        return {"resultado": odonto_premium.pre_cancelar(_codigo_legado(p.codigo), p.acoes, p.sessao)}
    except odonto_premium.SessaoLegado as e:
        raise HTTPException(status_code=428, detail=str(e))


class EmailCora(BaseModel):
    para: list[str]
    assunto: str
    html: str
    # 07/11/2026 (MOV-000004): documento que a Hapvida pede sem espaço no portal (ex.: vínculo eSocial/CTPS) vai anexado
    anexos: list[dict] = []        # [{"nome", "mime", "conteudo_b64"}], até 3 MB no total (limite do sendMail simples)
    # 23/11/2026 (André, REGRA): todo e-mail à Hapvida vai com cópia ao gestor do chamado (o solicitante)
    cc: list[str] = []


# Portal de Movimentações (28/10/2026, decisão 5 do André): interno/operadora sai da cora@. Só aqui há Mail.Send
# (graph-noreply-app-only); a API da intranet não tem. Só para a Hapvida e a própria RA.
EMAIL_CORA = "cora@ra-beneficios.com.br"
EMAIL_CORA_DOMINIOS = ("@hapvida.com.br", "@ra-beneficios.com.br")


@app.post("/email/cora")
def email_cora(p: EmailCora):
    import json as _json
    import httpx as _httpx
    para = [e.strip().lower() for e in p.para if e and e.strip()]
    if not para or len(para) > 10 or not all(e.endswith(EMAIL_CORA_DOMINIOS) for e in para):
        raise HTTPException(status_code=400, detail="destinatário fora da Hapvida/RA")
    cc = [e.strip().lower() for e in p.cc if e and e.strip()]
    if len(cc) > 10 or not all(e.endswith("@ra-beneficios.com.br") for e in cc):
        raise HTTPException(status_code=400, detail="cópia só para a RA")
    if any(e.endswith("@hapvida.com.br") for e in para) and not cc:
        raise HTTPException(status_code=400, detail="e-mail à Hapvida sem cópia ao solicitante do chamado")
    if not p.assunto.strip() or len(p.assunto) > 250:
        raise HTTPException(status_code=400, detail="assunto vazio ou grande demais")
    token = enviar_documentos._get_graph_token(enviar_documentos._get_graph_credenciais(os.environ.get("GCP_PROJECT", "")))
    if sum(len(a.get("conteudo_b64") or "") for a in p.anexos) * 3 // 4 > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="anexos acima de 3 MB")
    msg = {"message": {"subject": p.assunto, "body": {"contentType": "HTML", "content": p.html},
                       "toRecipients": [{"emailAddress": {"address": e}} for e in para],
                       **({"ccRecipients": [{"emailAddress": {"address": e}} for e in cc]} if cc else {}),
                       **({"attachments": [{"@odata.type": "#microsoft.graph.fileAttachment", "name": a["nome"],
                                            "contentType": a.get("mime") or "application/octet-stream",
                                            "contentBytes": a["conteudo_b64"]} for a in p.anexos]} if p.anexos else {})},
           "saveToSentItems": True}
    r = _httpx.post(f"https://graph.microsoft.com/v1.0/users/{EMAIL_CORA}/sendMail",
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                    content=_json.dumps(msg), timeout=60)
    if r.status_code >= 300:
        raise HTTPException(status_code=502, detail=f"Graph {r.status_code}: {r.text[:300]}")
    return {"ok": True, "de": EMAIL_CORA, "para": para, "cc": cc}


class SituacaoPedidos(BaseModel):
    contrato: str
    cpfs: list[str]
    saida: bool = False          # 25/11/2026: /mov/cadastro-contrato com a data de saída gravada na ficha


@app.post("/mov/situacao-pedidos")
def mov_situacao_pedidos(p: SituacaoPedidos):
    """07/11/2026 (MOV-000004): só leitura — status, pendência, observação, críticas e documentos do pedido de inclusão
    de cada CPF. Quem chama segura a vez no portal (lifetools movimentacoes.operadora)."""
    import pedidos_situacao
    if not p.cpfs or len(p.cpfs) > 300:
        raise HTTPException(status_code=400, detail="de 1 a 300 CPFs")
    try:
        return {"contrato": p.contrato, "vidas": pedidos_situacao.situacao(p.contrato, p.cpfs)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


@app.post("/mov/cadastro-contrato")
def mov_cadastro_contrato(p: SituacaoPedidos):
    """19/11/2026 (André: "a validação tem que estar no robô"): só leitura — o cadastro de cada CPF no contrato, como a
    tela Beneficiários do portal mostra (status Ativo/Cancelado..., carteirinha). Quem chama segura a vez no portal."""
    import re as _re
    import pedidos_situacao
    contrato = p.contrato.strip().upper()
    if not _re.fullmatch(r"[0-9A-Z]{5}", contrato) or not p.cpfs or len(p.cpfs) > 300:
        raise HTTPException(status_code=400, detail="contrato inválido ou de 1 a 300 CPFs")
    try:
        return {"contrato": contrato, **pedidos_situacao.cadastro(contrato, p.cpfs, p.saida)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class PedidosContrato(BaseModel):
    contrato: str
    dias: int = 540          # 22/11/2026: pedaços de 179 dias até 18 meses (pedidos_situacao.HORIZONTE)


class CriticasContrato(BaseModel):
    contrato: str
    dias: int = 30


@app.post("/mov/criticas-contrato")
def mov_criticas_contrato(p: CriticasContrato):
    """10/11/2026 (André: "também não tem crítica de fora do portal?"): só leitura — as vidas criticadas nos arquivos do
    contrato nos últimos `dias` (o arquivo subiu e a vida não virou pedido). Quem chama segura a vez no portal."""
    import re as _re
    import pedidos_situacao
    contrato = p.contrato.strip().upper()
    if not _re.fullmatch(r"[0-9A-Z]{5}", contrato):
        raise HTTPException(status_code=400, detail="contrato inválido")
    try:
        return {"contrato": contrato, "criticas": pedidos_situacao.criticas_contrato(contrato, max(1, min(p.dias, 90)))}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


@app.post("/mov/pedidos-contrato")
def mov_pedidos_contrato(p: PedidosContrato):
    """08/11/2026 (auditoria MOV, André: "garanta que estamos olhando tudo"): só leitura — TODOS os pedidos do contrato
    nos últimos `dias` (todos os tipos: inclusão, inclusão de dependente, transferência, alteração, exclusão...), como
    a tela "Acompanhar movimentações" mostra. Quem chama (lifetools, movimentacoes.varredura) segura a vez no portal."""
    import re as _re
    import pedidos_situacao
    contrato = p.contrato.strip().upper()
    if not _re.fullmatch(r"[0-9A-Z]{5}", contrato):
        raise HTTPException(status_code=400, detail="contrato inválido")
    try:
        h = pedidos_situacao._sessao(contrato)
        return {"contrato": contrato, "movimentos": pedidos_situacao._pedidos(h, contrato, max(1, min(p.dias, pedidos_situacao.HORIZONTE)))}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class LegadoSituacao(BaseModel):
    codigo: str


@app.post("/mov/legado-situacao")
def mov_legado_situacao(p: LegadoSituacao):
    """07/11/2026: só leitura no Legado (Status Movimentação + Usuários Ativos) do contrato Odonto Premium."""
    import odonto_premium
    import pedidos_situacao
    try:
        return pedidos_situacao.legado_situacao(_codigo_legado(p.codigo))
    except odonto_premium.SessaoLegado as e:
        raise HTTPException(status_code=428, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class CadastroCertificado(BaseModel):
    cpfs: list[str]


@app.post("/legado/cadastro-certificado")
def legado_cadastro_certificado(p: CadastroCertificado):
    """17/11/2026 (André, MOV-15): nome, nascimento e mãe que a Hapvida tem certificados para o CPF (o que o Legado
    preenche ao digitar o CPF). Só leitura. -> {"cadastro": {cpf: {...} | null}}"""
    import legado_cadastro
    import odonto_premium
    try:
        return {"cadastro": legado_cadastro.consultar(p.cpfs)}
    except odonto_premium.SessaoLegado as e:
        raise HTTPException(status_code=428, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class CepsLegado(BaseModel):
    ceps: list[str]


class LegadoAutorizar(BaseModel):
    codigo: str
    controle: str
    inicio: str
    nome: str
    email: str
    executar: bool = False


@app.post("/legado/autorizar")
def legado_autorizar(p: LegadoAutorizar):
    """11/12/2026: autorizar o processamento de um pedido pendente do Odonto Premium (aprovado pelo pós-vendas, caso a
    caso, na tela do motor novo). Sem executar: só confere que o pedido está nas pendências."""
    import odonto_premium
    try:
        return odonto_premium.autorizar(_codigo_legado(p.codigo), p.controle, p.inicio, p.nome, p.email, p.executar)
    except odonto_premium.SessaoLegado as e:
        raise HTTPException(status_code=428, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


@app.post("/legado/cep")
def legado_cep(p: CepsLegado):
    """17/11/2026 (André, MOV-36): cidade e UF de cada CEP pela base da Hapvida (a que valida a ficha do Legado). Só
    leitura. -> {"cep": {cep: {cidade, uf, bairro, logradouro} | null}}"""
    import legado_cadastro
    import odonto_premium
    try:
        return {"cep": legado_cadastro.ceps(p.ceps)}
    except odonto_premium.SessaoLegado as e:
        raise HTTPException(status_code=428, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class AnexarDocumento(BaseModel):
    contrato: str
    pedido: str
    cpf: str
    tipo: str
    nome: str
    mime: str
    conteudo_b64: str


@app.post("/mov/anexar-documento")
def mov_anexar_documento(p: AnexarDocumento):
    """07/11/2026 (item 4 do André): documento anexado no chamado sobe no espaço que a Hapvida abriu no pedido e é
    confirmado. Quem chama segura a vez no portal."""
    import pedidos_situacao
    try:
        return pedidos_situacao.anexar(p.contrato, p.pedido, p.cpf, p.tipo, p.nome, p.mime, base64.b64decode(p.conteudo_b64))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class CancelarPedido(BaseModel):
    contrato: str
    cpf: str
    pedido: str | None = None
    pode_cancelar: list[str] = []      # CPFs que podem cair junto (titular leva os dependentes do mesmo pedido)
    executar: bool = False


@app.post("/mov/cancelar-pedido")
def mov_cancelar_pedido(p: CancelarPedido):
    """09/11/2026 (André: "e por que você não cancela?"): cancela o pedido de inclusão da vida que não vai entrar, como
    o "Cancelar Pedido" da tela. Quem chama segura a vez no portal."""
    import pedido_cancelar
    try:
        r = pedido_cancelar.cancelar(p.contrato.strip().upper(), p.cpf, p.pedido, p.pode_cancelar, p.executar)
        r.pop("corpo", None) if p.executar else None
        return r
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class CaixaMov(BaseModel):
    desde: str                        # ISO 8601 UTC (ex.: 2026-12-14T00:00:00Z)
    com_anexos: bool = True
    limite: int = 100


@app.post("/mov/caixa")
def mov_caixa(p: CaixaMov):
    """14/12/2026: o que chegou na caixa movimentacao@ (todas as pastas), só leitura. Quem trata é o motor (lifetools
    inclusao/caixa.py). Não usa a conta Cora do portal: não pede a vez."""
    import caixa_mov
    try:
        return {"mensagens": caixa_mov.mensagens(p.desde, p.com_anexos, max(1, min(p.limite, 200)))}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class ReenviarPedido(BaseModel):
    contrato: str
    pedido: str
    executar: bool = False


@app.post("/mov/reenviar-pedido")
def mov_reenviar_pedido(p: ReenviarPedido):
    """14/12/2026: "Enviar" do pedido Pendente cuja trava (vida ativa na origem) já saiu. Quem chama segura a vez."""
    import pedido_pendencia
    try:
        return pedido_pendencia.reenviar(p.contrato.strip().upper(), p.pedido.strip(), p.executar)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class CorrigirNascimento(BaseModel):
    contrato: str
    pedido: str
    cpf: str
    nascimento: str | None = None       # digitada no chamado; sem ela decide pela data da Hapvida / Receita
    data_hapvida: str | None = None     # do cadastro da Hapvida (censo no banco)
    executar: bool = False


@app.post("/mov/corrigir-nascimento")
def mov_corrigir_nascimento(p: CorrigirNascimento):
    """09/11/2026 (André, MOV-14 Angelo/Helloá): troca a data de nascimento no pedido Pendente ("Tratar pendência" da
    tela) e devolve à validação. Quem chama segura a vez no portal."""
    import pedido_pendencia
    try:
        r = pedido_pendencia.corrigir_nascimento(p.contrato.strip().upper(), p.pedido, p.cpf, p.nascimento, p.executar,
                                                 p.data_hapvida)
        r.pop("payload", None)
        return r
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class CorrigirDados(BaseModel):
    contrato: str
    pedido: str
    cpf: str
    certificado: dict                  # {nome, nascimento dd/mm/aaaa, mae} do cadastro certificado da Hapvida
    executar: bool = False


@app.post("/mov/corrigir-dados")
def mov_corrigir_dados(p: CorrigirDados):
    """26/11/2026 (André, pendência 346 "Divergências de dados cadastrais"): troca no pedido Pendente o nome, o
    nascimento e a mãe pelo cadastro certificado da Hapvida e devolve à validação. Quem chama segura a vez no portal."""
    import pedido_pendencia
    try:
        r = pedido_pendencia.corrigir_dados(p.contrato.strip().upper(), p.pedido, p.cpf, p.certificado, p.executar)
        r.pop("payload", None)
        return r
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class PerguntasDeclaracao(BaseModel):
    contrato: str
    cpf_titular: str


@app.post("/mov/dependente/perguntas")
def mov_dependente_perguntas(p: PerguntasDeclaracao):
    """10/11/2026 (André, MOV-4 Magnolia): as perguntas da declaração de saúde da tela da Hapvida — o pós-vendas responde
    no chamado, copiando da declaração assinada. Só leitura."""
    import pedido_dependente
    try:
        return {"perguntas": pedido_dependente.perguntas(p.contrato.strip().upper(), p.cpf_titular)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class IncluirDependente(BaseModel):
    contrato: str
    pedido: str
    novo: dict
    executar: bool = False


@app.post("/mov/dependente/incluir")
def mov_dependente_incluir(p: IncluirDependente):
    """10/11/2026: inclui o dependente no pedido Pendente do titular ("Inclusão de dependentes" da tela). Quem chama
    segura a vez no portal. Sem `executar`, só monta e confere o que falta."""
    import pedido_dependente
    try:
        r = pedido_dependente.incluir(p.contrato.strip().upper(), p.pedido, p.novo, p.executar)
        r.pop("payload", None)
        return r
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{type(e).__name__}: {e}"[:300])


class DependenteTela(BaseModel):
    contrato: str
    cpf_titular: str
    novo: dict
    executar: bool = False


@app.post("/mov/dependente/tela")
def mov_dependente_tela(p: DependenteTela):
    """09/12/2026 (motor novo, etapa 6 — roteiro 01 passo 6): dependente novo de titular ATIVO pela tela "Inclusão de
    dependentes" (inclusao_tela.py, o caminho da Solange/Magnolia, feito à mão em 08/12). Quem chama segura a vez no
    portal. Sem `executar`, só monta e confere. Uma tentativa: quem chama relê antes de repetir (um 500 pode ter dado
    certo)."""
    import re as _re
    import inclusao_tela
    contrato = p.contrato.strip().upper()
    if not _re.fullmatch(r"[0-9A-Z]{5}", contrato):
        raise HTTPException(status_code=400, detail="contrato inválido")
    try:
        r = inclusao_tela.incluir_dependente(contrato, p.cpf_titular, p.novo, p.executar)
        r.pop("payload", None)
        return r
    except Exception as e:
        # sem CPF no log nem na resposta (dev-senior 09/12, I5): a mensagem do conector pode trazer o do titular
        msg = _re.sub(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", "***", f"{type(e).__name__}: {e}")[:300]
        print(f"[dependente/tela] {contrato}: {msg}")
        raise HTTPException(status_code=502, detail=msg)


class ConsultarCpfs(BaseModel):
    contrato: str
    cpfs: list[str]
    enderecos: list[dict] = []   # 14/10: com endereços, devolve também life-data e CEPs conferidos (enriquecer)
    cpfs_invalidos: list[str] = []   # 15/10: CPF digitado errado -> life-data das variações válidas
    grupo: dict[str, list[str]] = {}  # 15/10: {outro_contrato: [cpf]} -> situação lá (ativo/cancelamento) = transferência?


@app.post("/inclusao/consultar-cpfs")
def inclusao_consultar_cpfs(p: ConsultarCpfs):
    """Só leitura (GET na API do portal moderno). -> {"certificados": {cpf: [detalhe]}, "consultados": [cpf],
    "life_data": {cpf: {...}}, "enderecos": {chave: {"hapvida": ..., "candidatos": [...]}}}.
    409 quando não há acesso ao contrato pela API (sem credencial/sessão) — quem chama usa a base de vidas."""
    import re as _re
    contrato = p.contrato.strip().upper()
    cpfs = {c for c in p.cpfs if _re.fullmatch(r"\d{11}", c or "")}
    if not _re.fullmatch(r"[0-9A-Z]{5}", contrato) or not cpfs or len(cpfs) > 3000:
        raise HTTPException(status_code=409, detail="contrato ou lista de CPFs inválida")
    try:
        with ciclo_criticas.coleta_portal.sessao(contrato) as (page, headers):
            r = ciclo_criticas.coleta_portal.enriquecer(page, headers, contrato, cpfs, p.enderecos[:500], p.cpfs_invalidos[:200])
        # outro contrato = outra sessão, depois de fechar a principal (uma sessão por vez na mesma conta)
        r["grupo"] = ciclo_criticas.coleta_portal.situacoes_no_grupo(
            {c.strip().upper(): set(v) for c, v in list(p.grupo.items())[:10] if _re.fullmatch(r"[0-9A-Za-z]{5}", c.strip())}) \
            if p.grupo else {}
        return r
    except Exception as e:
        print(f"[inclusao/consultar-cpfs] {contrato}: sem consulta ao vivo: {type(e).__name__}: {e}")
        # 18/11/2026 (MOV-24: um Timeout de 20 s aparecia como "sem acesso ao contrato 8DAC9" e parecia perda de acesso)
        motivo = ("o portal não respondeu a tempo" if "Timeout" in type(e).__name__ else f"{type(e).__name__}: {e}"[:200])
        raise HTTPException(status_code=409, detail=f"sem consulta ao vivo do contrato {contrato}: {motivo}")

