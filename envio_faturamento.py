"""
Motor de envio mensal de faturamento Hapvida (Andre, 30/09/2026) - generaliza
o primeiro lote real (OUT26, 26 clientes, envio_lote_out26.py).

Le SO' a pasta da competencia (faturas/{EMPRESA}/{CODIGO}/{MESAno}/), monta 1
e-mail por empresa+localidade (Saude + Odonto Premium SEMPRE juntos) e envia
via Graph como noreply@. NUNCA envia grupo com arquivo faltando - bloqueia e
lista no relatorio. Log anti-duplicidade em _status/ENVIOS_{COMP}.json: grupo
ja enviado nunca e' reenviado.

Agenda (cron no host; procedimento completo em operadoras/hapvida/PROCEDIMENTO_MENSAL.md):
  dia 27 00:01  1o envio (tudo o que estiver completo)
  dia 01 00:01  2o envio (o que completou depois)
  dia 05 00:01  envio final (--final): grupo que so' esta' sem NF vai assim
                mesmo e a NF entra como pendencia no relatorio
Relatorio de Envios sai ao final de TODO envio, com ou sem envio novo.
Competencia = mes do vencimento (mesma regra do faturamento_mensal: do dia 20
em diante e' o mes seguinte).

Pausar tudo: criar o arquivo _status/ENVIO_PAUSADO (qualquer conteudo).

LINHA DE BASE (27/10/2026): formato do Relatorio de Envios (layout OUT26), zip unico e teto de 10MB sao
travados por tests/teste_faturamento_linha_base.py - rodar antes de publicar; mudar so com o Andre.

Uso: python3 envio_faturamento.py [--enviar] [--final] [--competencia=NOV26] [--codigos=AT2BC] [--liberar=4DFEV,FHMWR]
Sem --enviar e' so' previa (nada sai).
"""
import base64
import csv
import html
import io
import json
import os
import re
import shutil
import sys
import time
import zipfile
from datetime import date, datetime

import httpx
import psycopg2

import cadastro
import enviar_documentos as ed
import faturamento_mensal as fm
import padrao_faturamento as pf

BASE = ed.SHAREPOINT_FATURAS_BASE
STATUS_DIR = os.path.join(BASE, "_status")
RELATORIO_PARA = ["C-level@ra-beneficios.com.br", "financeiro@ra-beneficios.com.br", "relacionamento@ra-beneficios.com.br"]
MODALIDADE = {"SAUDE": "Saúde", "ODONTO_PREMIUM": "Odonto Premium"}
# Zip continua acima de 3MB (preparar_anexos). O teto de 3,3MB nunca foi limite do Graph: 27/10/2026 sendMail
# aceitou 4,9MB e 8MB (UTC NOV26 = 4,8MB zipado ficou bloqueada a toa). 10MB = margem pro servidor do cliente.
LIMITE_ENVIO_BYTES = 10 * 1024 * 1024
LISTA_ATIVOS_IDADE_MAX_DIAS = 10

# Padrao NOV26 (Andre, 05/10/2026): so' estes arquivos vao pro cliente - lista
# fechada em padrao_faturamento / PROCEDIMENTO_MENSAL.md "Padrao de arquivos".
DESCR = [
    ("BOLETO_COPARTICIPACAO", "Boleto de cobrança — coparticipação"),
    ("BOLETO_SAUDE", "Boleto de cobrança — mensalidade saúde"),
    ("BOLETO_ODONTO", "Boleto de cobrança — mensalidade odonto"),
    ("NFE_COPARTICIPACAO", "Nota fiscal eletrônica de serviços — coparticipação"),
    ("NFE_SAUDE", "Nota fiscal eletrônica de serviços — mensalidade saúde"),
    ("NFE_ODONTO", "Nota fiscal eletrônica de serviços — mensalidade odonto"),
    ("RELATORIO_ANALITICO_COPARTICIPACAO", "Relatório analítico da coparticipação do mês, por beneficiário e procedimento"),
    ("RELATORIO_ANALITICO", "Relatório analítico da fatura mensal"),
    ("LISTA_ATIVOS", "Lista de beneficiários ativos do contrato"),
]
IGNORAR = ("BENEFICIARIOS_ATIVOS",)
_RE_FALTA_NF = re.compile(r": (NFE_|NF( \(|$))")
# Grupo liberado incompleto (André/Vinicios 27/11/2026: HC2 e HC4 saem no dia 27 com o que já tem). Só o que
# falta de NF, relatório ou lista vira pendência; boleto, valor que não bate, e-mail ou tamanho continuam bloqueando.
_RE_FALTA_LIBERAVEL = re.compile(r"(NFE_|NF( \(|$)|RELATORIO_ANALITICO_|LISTA_ATIVOS_)")


def _pend_cliente(pendencias):
    """Pendência como o cliente vê: o CSV é só fonte e nunca vai ao cliente (André 27/11/2026)."""
    return [p for p in pendencias if not re.search(r"\.csv\b", p, re.I)] or pendencias


def _motivo_pend(pendencias):
    """REGRA (André 27/11/2026): "NF não emitida até o dia 04" só quando o que falta é NF; o resto (grupo liberado
    incompleto, ex. HC2/HC4 sem o relatório do Odonto) "segue em complemento". Travado em tests/teste_relatorio_pendencias.py."""
    if all(_RE_FALTA_NF.search(p) for p in _pend_cliente(pendencias)):
        return "nota fiscal não emitida até o dia 04"
    return "ainda não disponível na Hapvida; segue em complemento"


def _liberavel(faltas):
    return bool(faltas) and all(_RE_FALTA_LIBERAVEL.search(f) and "≠" not in f and "BOLETO_" not in f
                                and "desconhecido" not in f for f in faltas)


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def descricao(nome, modal):
    for p, d in DESCR:
        if nome.upper().startswith(p):
            return f"{d} ({modal}, formato {nome.rsplit('.', 1)[-1].upper()})."
    return None


def status_legado_linhas(comp):
    """Linhas do CSV de status do Cowork com vencimento na competencia e numero emitido."""
    mes, ano = fm.competencia_para_mes(comp)
    arqs = sorted((os.path.join(STATUS_DIR, n) for n in os.listdir(STATUS_DIR)
                   if n.startswith("STATUS_FATURAS_") and n.endswith(".csv")), key=os.path.getmtime)
    res = {}
    if not arqs:
        return res
    with open(arqs[-1], encoding="utf-8-sig") as f:
        for l in csv.DictReader(f, delimiter=";"):
            try:
                d, m, a = l["Vencimento"].split("/")
                venc = date(2000 + int(a[-2:]), int(m), int(d))
            except (ValueError, KeyError, AttributeError):
                continue
            if (venc.month, venc.year) != (mes, ano) or not (l.get("NumeroDocumento") or "").strip():
                continue
            r = res.setdefault(l["Codigo"].strip(), {"BOLETO": set(), "NFE": set(), "venc": venc, "valores": set()})
            tipo = (l.get("TipoDocumento") or "").strip().upper()
            if tipo in r:
                r[tipo].add(l["NumeroDocumento"].strip())
            if tipo == "BOLETO" and pf._float_br(l.get("Valor") or "") is not None:
                r["valores"].add(pf._float_br(l["Valor"]))
            r["venc"] = min(r["venc"], venc)
    return res


def montar_grupos(conn, comp):
    saude = fm.contratos_saude(comp)            # codigo -> {SAUDE, COPARTICIPACAO}
    legado = fm.contratos_legado()              # codigo -> empresa (cadastro: Legado ativo com faturamento)
    escopo = (set(saude) | set(legado)) - cadastro.sem_faturamento()   # envia_faturamento = false no cadastro
    with conn.cursor() as cur:
        cur.execute("""
            SELECT eoc.codigo_externo, eoc.modalidade, coalesce(eoc.unidade, ''), e.id, e.nome
            FROM empresa_operadora_codigos eoc JOIN empresas e ON e.id = eoc.empresa_id
            WHERE eoc.operadora_id = 1 AND eoc.codigo_externo = ANY(%s)
              AND eoc.modalidade IN ('SAUDE', 'ODONTO_PREMIUM')""", (list(escopo),))
        rows = cur.fetchall()
    grupos = {}
    for cod, modal, unidade, emp_id, emp_nome in rows:
        g = grupos.setdefault((emp_id, unidade), {"cliente": emp_nome, "unidade": unidade or None, "codigos": []})
        g["codigos"].append({"codigo": cod, "modalidade": modal, "portal": "saude" if cod in saude else "legado",
                             "tipos": saude.get(cod, set())})
    # So' faz grupo se tiver cobranca na competencia: Saude via banco, Legado via status do Cowork ou pasta.
    st = status_legado_linhas(comp)
    finais = []
    for g in grupos.values():
        g["codigos"].sort(key=lambda c: (c["modalidade"] != "SAUDE", c["codigo"]))
        ativos = [c for c in g["codigos"] if c["portal"] == "saude" or c["codigo"] in st
                  or fm.arquivos(fm.pasta_contrato(c["codigo"], comp))]
        if ativos:
            g["codigos"] = ativos
            g["chave"] = "+".join(c["codigo"] for c in ativos)
            finais.append(g)
    return sorted(finais, key=lambda g: g["cliente"]), st


def parte_enviada(g, enviados):
    """Códigos do grupo já enviados nesta competência. Parte enviada e parte não = exceção pedida pelo André
    (21/12/2026: Saúde de 6731T/F5T8L sem o Odonto em JAN27). O automático não manda o resto sozinho nem
    reenvia o pacote: bloqueia e o resto sai só quando o André pedir (--codigos)."""
    return sorted(c["codigo"] for c in g["codigos"] if c["codigo"] in enviados)


def copart_do_mes(caminho, comp):
    """O analitico de copart traz o vencimento da fatura (dd/mm/aaaa) no
    cabecalho; confere que e' o mes da competencia. Sem texto legivel, aceita."""
    import pypdf
    mes, ano = fm.competencia_para_mes(comp)
    try:
        texto = "".join(p.extract_text() or "" for p in pypdf.PdfReader(caminho).pages[:1])
    except Exception:
        return True
    # cabecalho com o numero da fatura e o vencimento:
    #   portal novo:   "300076020767 10/10/2026 673,20"
    #   portal antigo: "1010722558670  5.198,9315/09/2026" (valor grudado na data)
    venc = re.findall(r"\b\d{10,13}\s+(?:[\d.]+,\d{2}\s*)?\d{2}/(\d{2})/(\d{4})", texto)
    if not venc:
        return True
    return any(int(m) == mes and int(a) == ano for m, a in venc)


def lista_ativos_fallback(cod, comp, plano):
    """Legado: o job semanal do Cowork pode ter gravado a lista na pasta do mes
    anterior (feito a mao em 30/09 pro OUT26). Copia o CSV se for recente, com o
    nome do padrao; XLSX e PDF saem dele (fm.gerar_xlsx_pasta / gerar_pdf_listas)."""
    ant = fm.pasta_contrato(cod, fm.competencia_anterior(comp))
    for n in fm.arquivos(ant):
        if n.upper().startswith("LISTA_ATIVOS") and n.lower().endswith(".csv"):
            orig = os.path.join(ant, n)
            if (time.time() - os.path.getmtime(orig)) / 86400 <= LISTA_ATIVOS_IDADE_MAX_DIAS:
                destino_dir = fm.pasta_contrato(cod, comp)
                os.makedirs(destino_dir, exist_ok=True)
                shutil.copy2(orig, os.path.join(destino_dir, pf.nome("LISTA_ATIVOS", plano, cod, comp, "csv")))
                return True
    return False


def checar_grupo(conn, g, comp, st):
    """Padrao NOV26: anexa SO' os arquivos da lista fechada (pf.esperados) e
    bloqueia o grupo se faltar algum, se o relatorio for de outro mes ou se o
    total do relatorio nao bater com o boleto da competencia."""
    anexos, meta, faltas, venc = [], [], [], None
    mes, ano = fm.competencia_para_mes(comp)
    for c in g["codigos"]:
        cod, modal = c["codigo"], MODALIDADE[c["modalidade"]]
        plano = pf.PLANO_DA_MODALIDADE[c["modalidade"]]
        pasta = fm.pasta_contrato(cod, comp)
        nomes = [n for n in fm.arquivos(pasta) if not n.upper().startswith(IGNORAR)]
        if c["portal"] == "legado" and nomes and not any(n.upper().startswith("LISTA_ATIVOS") for n in nomes):
            if lista_ativos_fallback(cod, comp, plano):
                log(f"{cod}: lista de ativos copiada do mês anterior")
                fm.gerar_xlsx_pasta(pasta)
                fm.gerar_pdf_listas([pasta])
                nomes = [n for n in fm.arquivos(pasta) if not n.upper().startswith(IGNORAR)]
        if not nomes:
            faltas.append(f"{cod}: pasta {comp} vazia")
            continue
        if c["portal"] == "saude":
            copart = "COPARTICIPACAO" in c["tipos"]
            valores = fm.valores_saude(cod, comp)
            with conn.cursor() as cur:
                cur.execute("""SELECT min(f.vencimento) FROM faturas f JOIN empresa_operadora_codigos e
                               ON e.id = f.empresa_operadora_codigo_id WHERE e.codigo_externo = %s
                               AND f.bill_type = 'MENSALIDADE PLANO SAUDE'
                               AND extract(month FROM f.vencimento) = %s AND extract(year FROM f.vencimento) = %s""",
                            (cod, mes, ano))
                v = cur.fetchone()[0]
            venc = min(venc, v) if venc and v else (venc or v)
        else:
            s = st.get(cod)
            copart = plano == "SAUDE" and bool(s) and len(s["BOLETO"]) >= 2
            valores = s["valores"] if s else set()
            if s and c["modalidade"] == "SAUDE" or (s and venc is None):
                venc = min(venc, s["venc"]) if venc else s["venc"]
        faltas += [f"{cod}: {n}" for n in pf.faltando(nomes, cod, comp, plano, copart)]
        faltas += [f"{cod}: {n}" for n in pf.faltando_fontes(nomes, cod, comp, plano, copart)
                   if n.startswith("RELATORIO_ANALITICO")]
        faltas += [f"{cod}: {p}" for p in pf.conferir_valores(pasta, cod, comp, plano, copart, valores)]
        nfs = [n for n in nomes if n.upper().startswith("NFE_")]
        faltas += [f"{cod}: NF de outro mês ({n})" for n in fm.nfs_do_mes(pasta, nfs, comp)[1]]
        for n in pf.anexaveis(nomes, cod, comp, plano, copart):
            if n.upper().startswith("RELATORIO_ANALITICO_COPARTICIPACAO") and n.lower().endswith(".pdf") \
                    and not copart_do_mes(os.path.join(pasta, n), comp):
                faltas.append(f"{cod}: relatório de coparticipação PDF é de outro mês ({n})")
                continue
            with open(os.path.join(pasta, n), "rb") as f:
                anexos.append((n, ed.mimetypes.guess_type(n)[0] or "application/octet-stream", f.read()))
            meta.append({"nome": n, "descricao": descricao(n, modal)})
    emails = []
    with conn.cursor() as cur:
        for c in g["codigos"]:
            cur.execute("SELECT emails FROM contatos_faturamento WHERE codigo_externo = %s", (c["codigo"],))
            for (es,) in cur.fetchall():
                for e in es or []:
                    if e.lower() not in emails:
                        emails.append(e.lower())
    if not emails:
        faltas.append("sem e-mail cadastrado")
    if venc is None:
        faltas.append("vencimento não encontrado")
    return anexos, meta, faltas, emails, venc


def preparar_anexos(anexos, chave, comp):
    total = sum(len(c) for _, _, c in anexos)
    if total <= ed.LIMITE_ANEXOS_BYTES:
        return anexos, "", None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for n, _, c in anexos:
            zf.writestr(n, c)
    nz = f"Documentos_{chave.replace('+', '_')}_{comp}.zip"
    aviso = (f"<p style='color:#666;font-size:12px'>Os {len(anexos)} arquivos abaixo somam {total/1024/1024:.1f}MB "
             f"e foram compactados num único arquivo (<b>{nz}</b>) por conta do limite de tamanho de anexo do e-mail.</p>")
    return [(nz, "application/zip", buf.getvalue())], aviso, nz


def graph_send(token, msg):
    return httpx.post(f"https://graph.microsoft.com/v1.0/users/{ed.SENDER}/sendMail",
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                      content=json.dumps(msg), timeout=180)


_DOC = {"BOLETO": "Boleto", "NFE": "Nota fiscal", "RELATORIO_ANALITICO": "Relatório analítico", "LISTA_ATIVOS": "Lista de ativos"}
_PLANO = {"SAUDE": "Saúde", "ODONTO": "Odonto", "COPARTICIPACAO": "Coparticipação"}
_RE_ARQ = re.compile(r"^(BOLETO|NFE|RELATORIO_ANALITICO|LISTA_ATIVOS)_(SAUDE|ODONTO|COPARTICIPACAO)_\w+?\.(\w+)(?::\s*(.*))?$")


def faltas_legiveis(faltas):
    """'4DFEV: RELATORIO_ANALITICO_SAUDE_4DFEV_NOV26.pdf' -> {'4DFEV': ['Relatório analítico Saúde', ...]}.
    Documento por tipo+plano (PDF/XLSX/CSV do mesmo relatório viram um item so'); CSV e' fonte interna e
    nunca aparece sozinho. O que nao for arquivo (vencimento, e-mail, tamanho) vai em 'outros'."""
    por_cod, outros = {}, []
    for f in faltas:
        cod, _, resto = f.partition(": ")
        m = _RE_ARQ.match(resto.strip()) if resto else None
        if not m:
            outros.append(f[:1].upper() + f[1:])
            continue
        item = f"{_DOC[m.group(1)]} {_PLANO[m.group(2)]}"
        if m.group(4):
            item += " (sem boleto do mês para conferir o total)" if "desconhecido" in m.group(4) else f" ({m.group(4)})"
        lst = por_cod.setdefault(cod, [])
        if not any(x.startswith(f"{_DOC[m.group(1)]} {_PLANO[m.group(2)]}") for x in lst):
            lst.append(item)
    return por_cod, outros


def montar_relatorio(comp, enviados_rodada, bloqueados, venc_ref, ja_enviados=0):
    mes_ano = ed._mes_referencia(venc_ref) if venc_ref else comp
    titulo = f"Relatório de Envios — Faturamento {mes_ano} ({len(enviados_rodada)} clientes)"
    td = 'style="padding:6px 10px;border:1px solid #d0d0d0;font-family:sans-serif;font-size:12px;vertical-align:top"'
    th = ('style="padding:6px 10px;border:1px solid #d0d0d0;background:#1f3b5c;color:#fff;'
          'font-family:sans-serif;font-size:12px;text-align:left"')
    h3 = 'style="font-size:15px;color:#1f3b5c;margin:22px 0 8px"'
    linhas = ""
    for r in enviados_rodada:
        arqs = "<br>".join(html.escape(a) for a in r["arquivos"])
        if r.get("zip"):
            arqs = f"<i>(compactados em {html.escape(r['zip'])})</i><br>" + arqs
        if r.get("pendencias"):
            # 27/11/2026 (André): o texto era sempre "NF não emitida até o dia 04" - errado para o grupo liberado
            # incompleto (HC2/HC4 sem o relatório do Odonto) - e mostrava o CSV, que nunca vai ao cliente.
            arqs += ("<br><span style='color:#b00020'><b>Pendente:</b> "
                     + html.escape("; ".join(_pend_cliente(r["pendencias"]))) + f" ({_motivo_pend(r['pendencias'])})</span>")
        linhas += (f"<tr><td {td}>{html.escape(r['cliente'])}</td><td {td}>{r['codigos'].replace('+', '<br>')}</td>"
                   f"<td {td}>{r['data_envio']}</td><td {td}>{len(r['arquivos'])} arquivos:<br>{arqs}</td>"
                   f"<td {td}>{'<br>'.join(html.escape(e) for e in r['emails'])}</td></tr>")
    enviados_html = (f"<table style='border-collapse:collapse;width:100%'><thead><tr><th {th}>Cliente</th><th {th}>Código</th>"
                     f"<th {th}>Data de Envio</th><th {th}>Arquivos Enviados</th><th {th}>E-mails enviados</th></tr></thead>"
                     f"<tbody>{linhas}</tbody></table>") if linhas else \
        "<p style='font-size:13px'>Nenhum cliente completou a documentação desde a rodada anterior.</p>"
    pend = ""
    for b in bloqueados:
        por_cod, outros = faltas_legiveis(b["faltas"])
        itens = "".join(f"<b>{html.escape(c)}</b>: {html.escape(', '.join(v))}<br>" for c, v in por_cod.items())
        itens += "".join(f"{html.escape(o)}<br>" for o in outros)
        pend += (f"<tr><td {td}>{html.escape(b['cliente'])}</td><td {td}>{b['codigos'].replace('+', '<br>')}</td>"
                 f"<td {td}>{b.get('prontos', '')}</td><td {td}>{itens}</td></tr>")
    pend_html = (f"<table style='border-collapse:collapse;width:100%'><thead><tr><th {th}>Cliente</th><th {th}>Código</th>"
                 f"<th {th}>Arquivos prontos</th><th {th}>Aguardando</th></tr></thead><tbody>{pend}</tbody></table>"
                 ) if pend else "<p style='font-size:13px'>Nenhum cliente pendente.</p>"
    com_pend = "".join(f"<li><b>{html.escape(r['cliente'])}</b> ({r['codigos']}): {html.escape('; '.join(_pend_cliente(r['pendencias'])))}"
                       f" ({_motivo_pend(r['pendencias'])})</li>" for r in enviados_rodada if r.get("pendencias"))
    resumo = (f"<b>{len(enviados_rodada)}</b> enviado(s) nesta rodada · <b>{len(bloqueados)}</b> aguardando documento"
              + (f" · <b>{ja_enviados}</b> já enviado(s) em rodadas anteriores" if ja_enviados else ""))
    corpo = (f"<div style='font-family:sans-serif;color:#222'><h2 style='font-size:18px'>{titulo}</h2>"
             f"<p>Envio dos documentos de faturamento Hapvida (competência {mes_ano}"
             + (f", vencimento {venc_ref:%d/%m/%Y}" if venc_ref else "") + f"), rodada de {datetime.now():%d/%m/%Y %H:%M}. "
             "Cada e-mail só é enviado com todos os documentos completos (boleto e nota fiscal pareados, relatório "
             "analítico e lista de ativos); no envio final (dia 05), nota fiscal ainda não emitida não segura o envio "
             "e fica listada como pendência. Grupo liberado para sair incompleto (ex.: HC 2 e HC 4 no dia 27) vai com o "
             f"boleto e o que já saiu; o que falta fica em \"Enviados com pendência\" e segue em complemento.</p><p style='font-size:13px'>{resumo}</p>"
             f"<h3 {h3}>Enviados</h3>{enviados_html}"
             + (f"<h3 {h3}>Enviados com pendência</h3><ul>{com_pend}</ul>" if com_pend else "")
             + f"<h3 {h3}>Não enviados — aguardando documento da Hapvida ou cadastro</h3>{pend_html}"
             "<p style='color:#666;font-size:12px;margin-top:16px'>Enviado por Cora - Assistente Digital - RA Benefícios</p></div>")
    return titulo, corpo


def enviar_relatorio(token, comp, enviados_rodada, bloqueados, venc_ref, ja_enviados=0):
    titulo, corpo = montar_relatorio(comp, enviados_rodada, bloqueados, venc_ref, ja_enviados)
    msg = {"message": {"subject": titulo, "body": {"contentType": "HTML", "content": corpo},
                       "toRecipients": [{"emailAddress": {"address": e}} for e in RELATORIO_PARA]},
           "saveToSentItems": True}
    r = graph_send(token, msg)
    log(f"relatório: HTTP {r.status_code} | {titulo}")


def escrever_resumo(comp, log_envios, bloqueados):
    md = [f"# Envios de faturamento — {comp}", "", f"Atualizado em {datetime.now():%d/%m/%Y %H:%M}.", "",
          "## Enviados", "", "| Cliente | Códigos | Data | Arquivos | E-mails |", "|---|---|---|---|---|"]
    md += [f"| {r['cliente']} | {r['codigos']} | {r['data_envio']} | {len(r['arquivos'])} | {len(r['emails'])} |"
           for r in log_envios if r["status"] == "enviado"]
    md += ["", "## Enviados com pendência", ""] + ([f"- {r['cliente']} ({r['codigos']}): {'; '.join(r['pendencias'])}"
                                                   for r in log_envios if r.get("pendencias")] or ["Nenhum."])
    md += ["", "## Pendentes", ""] + ([f"- {b['cliente']} ({b['codigos']}): {'; '.join(b['faltas'])}" for b in bloqueados]
                                       or ["Nenhum."])
    with open(os.path.join(STATUS_DIR, f"ENVIOS_{comp}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")


def main():
    args = dict(a.lstrip("-").split("=", 1) for a in sys.argv[1:] if "=" in a)
    comp = args.get("competencia") or fm.competencia_padrao(date.today())
    enviar, final = "--enviar" in sys.argv, "--final" in sys.argv
    liberar = set(args.get("liberar", "").upper().replace("+", ",").split(",")) - {""}
    if enviar and os.path.exists(os.path.join(STATUS_DIR, "ENVIO_PAUSADO")):
        log("ENVIO_PAUSADO presente em _status/ - nada enviado.")
        return
    log(f"início - competência {comp}, {'ENVIO REAL' if enviar else 'prévia'}{' (final)' if final else ''}")
    log(f"xlsx gerados: {fm.gerar_xlsx_relatorios(comp)}")
    caminho_log = os.path.join(STATUS_DIR, f"ENVIOS_{comp}.json")
    log_envios = json.load(open(caminho_log, encoding="utf-8")) if os.path.exists(caminho_log) else []
    ja = {frozenset(r["codigos"].split("+")) for r in log_envios if r["status"] == "enviado"}

    # E-mails: contatos_faturamento, editado na tela Empresas da intranet (23/10/2026). A planilha
    # empresas_contato_email.xlsx deixou de ser fonte (era copiada por cima do banco antes de cada envio).
    conn = psycopg2.connect(dbname="lifetools")
    grupos, st = montar_grupos(conn, comp)
    # envio avulso de um grupo so' (ex: --codigos=AT2BC). Os outros grupos sao conferidos mas nunca enviados: o
    # Relatorio de Envios do avulso traz as pendencias do mes inteiro (André 27/11/2026, envio da M&G sem pendencias).
    so = set(args["codigos"].upper().split(",")) if args.get("codigos") else set()
    token, enviados_rodada, bloqueados, venc_ref = None, [], [], None
    enviados_cod = set().union(*ja) if ja else set()
    for g in grupos:
        parte = parte_enviada(g, enviados_cod)
        if len(parte) == len(g["codigos"]):
            log(f"JÁ ENVIADO  {g['cliente'][:40]:40} {g['chave']}")
            continue
        if parte and not (so and so & set(g["chave"].split("+"))):
            falta = f"parte já enviada nesta competência ({'+'.join(parte)}): o resto sai só a pedido do André"
            bloqueados.append({"cliente": g["cliente"] + (f" - {g['unidade']}" if g["unidade"] else ""),
                               "codigos": g["chave"], "faltas": [falta], "prontos": 0})
            log(f"BLOQUEADO   {g['cliente'][:40]:40} {g['chave']} | {falta}")
            continue
        anexos, meta, faltas, emails, venc = checar_grupo(conn, g, comp, st)
        envio, zip_aviso, nz = preparar_anexos(anexos, g["chave"], comp) if anexos else ([], "", None)
        tam = sum(len(c) for _, _, c in envio)
        if tam > LIMITE_ENVIO_BYTES:
            faltas.append(f"anexos somam {tam/1024/1024:.1f}MB mesmo compactados (acima de 10MB)")
        venc_ref = venc_ref or venc
        linha = f"{g['cliente'][:40]:40} {g['chave']:12} {len(anexos):2} arq {tam/1024/1024:5.2f}MB {len(emails)} e-mail(s)"
        pendencias = []
        if final and faltas and all(_RE_FALTA_NF.search(f) for f in faltas):
            # Andre, 01/10/2026: NF que nao saiu ate' o dia 04 nao segura o
            # faturamento - vai no envio final e a pendencia sai no relatorio.
            pendencias, faltas = faltas, []
        if liberar & set(g["chave"].split("+")) and _liberavel(faltas):
            log(f"LIBERADO INCOMPLETO {g['chave']}: {'; '.join(faltas)}")
            pendencias, faltas = pendencias + faltas, []
        if faltas:
            bloqueados.append({"cliente": g["cliente"] + (f" - {g['unidade']}" if g["unidade"] else ""),
                               "codigos": g["chave"], "faltas": faltas, "prontos": len(anexos)})
            log(f"BLOQUEADO   {linha} | {'; '.join(faltas)}")
            continue
        if so and not so & set(g["chave"].split("+")):
            continue  # avulso: grupo completo que nao foi pedido fica para o envio dele
        if not enviar:
            log(f"OK (prévia) {linha} venc={venc}" + (f" | sem: {'; '.join(pendencias)}" if pendencias else ""))
            continue
        token = token or ed._get_graph_token(ed._get_graph_credenciais(os.environ["GCP_PROJECT"]))
        partes = [f"{MODALIDADE[c['modalidade']]} (contrato {c['codigo']})" for c in g["codigos"]]
        corpo = ed.montar_corpo_html(empresa_nome=g["cliente"], contratos_desc=" e ".join(partes),
                                     mes_referencia=ed._mes_referencia(venc), vencimento=venc.strftime("%d/%m/%Y"),
                                     tabela=ed.montar_tabela_html(meta), zip_aviso=zip_aviso)
        assunto = ed.montar_assunto(g["cliente"], venc.strftime("%d/%m/%Y"), g["unidade"])
        msg = {"message": {"subject": assunto, "body": {"contentType": "HTML", "content": corpo},
                           "toRecipients": [{"emailAddress": {"address": e}} for e in emails],
                           "attachments": [{"@odata.type": "#microsoft.graph.fileAttachment", "name": n,
                                            "contentType": ct, "contentBytes": base64.b64encode(c).decode()}
                                           for n, ct, c in envio]},
               "saveToSentItems": True}
        r = graph_send(token, msg)
        status = "enviado" if r.status_code == 202 else f"erro HTTP {r.status_code}"
        log(f"{status.upper():11} {linha}" + ("" if r.status_code == 202 else f" | {r.text[:200]}"))
        reg = {"cliente": g["cliente"], "codigos": g["chave"], "data_envio": datetime.now().strftime("%d/%m/%Y %H:%M"),
               "arquivos": [a[0] for a in anexos], "zip": nz, "emails": emails, "assunto": assunto, "status": status,
               "pendencias": pendencias}
        log_envios.append(reg)
        with open(caminho_log, "w", encoding="utf-8") as f:
            json.dump(log_envios, f, ensure_ascii=False, indent=1)
        if status == "enviado":
            enviados_rodada.append(reg)
        else:
            bloqueados.append({"cliente": g["cliente"], "codigos": g["chave"], "faltas": [status]})
    conn.close()
    escrever_resumo(comp, log_envios, bloqueados)
    if enviar:  # relatorio ao final de todo envio, com ou sem envio novo (Andre, 01/10/2026)
        token = token or ed._get_graph_token(ed._get_graph_credenciais(os.environ["GCP_PROJECT"]))
        enviar_relatorio(token, comp, enviados_rodada, bloqueados, venc_ref, len(ja))
    log(f"fim - {len(enviados_rodada)} enviado(s) nesta rodada, {len(bloqueados)} bloqueado(s)")


if __name__ == "__main__":
    main()
