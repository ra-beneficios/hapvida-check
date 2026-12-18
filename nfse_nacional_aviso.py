"""
NF do Legado emitida no Ambiente Nacional NFS-e (desde DEZ26): e-mail da Cora ao responsável do contrato.

André 18/12/2026: "O robô, a Cora, vai mandar um e-mail a partir do email dela para o responsável do contrato com
cópia para mim e para o Vinicios."

O PDF da NFS-e Nacional fica na consulta pública do gov.br, atrás de hCaptcha: o robô não contorna. Ele lê na tela
do Legado o número, o valor, a chave de acesso e o link (legado_auto.nfse_nacional), e a Cora pede ao responsável do
contrato (empresa_responsavel) que baixe o PDF e salve na pasta do contrato com o nome do padrão. Daí o envio ao
cliente segue o fluxo normal do faturamento.

- De: cora@ra-beneficios.com.br. Para: o responsável do contrato. Cópia: André e Vinicios.
- Sem responsável cadastrado: vai para André e Vinicios, dizendo que falta o responsável.
- Idempotente pela chave: _status/NFSE_NACIONAL_<COMP>.json. A mesma NF não sai duas vezes.
"""
import html
import json
import os
from datetime import datetime

import httpx
import psycopg2

import enviar_documentos as ed

EMAIL_CORA = "cora@ra-beneficios.com.br"
COPIA = ["andre.aguiar@ra-beneficios.com.br", "marcos.vinicios@ra-beneficios.com.br"]
STATUS_DIR = os.path.join(ed.SHAREPOINT_FATURAS_BASE, "_status")
PASTA_SHAREPOINT = "Projeto_RA/operadoras/hapvida/faturas"


def responsavel(codigo: str) -> tuple[str | None, str | None]:
    """(nome, e-mail) do responsável do contrato; sem ele, o de outro contrato da mesma empresa."""
    conn = psycopg2.connect(dbname="lifetools")
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.responsavel, r.responsavel_upn
                  FROM empresa_operadora_codigos c
                  JOIN empresa_operadora_codigos o ON o.empresa_id = c.empresa_id AND o.operadora_id = c.operadora_id
                  JOIN empresa_responsavel r ON r.empresa_operadora_codigo_id = o.id
                 WHERE c.operadora_id = 1 AND c.codigo_externo = %s AND r.responsavel_upn LIKE '%%@ra-beneficios.com.br'
                 ORDER BY (o.id = c.id) DESC, o.id LIMIT 1""", (codigo,))
            row = cur.fetchone()
            return (row[0], row[1].lower()) if row else (None, None)
    finally:
        conn.close()


def _log_path(comp: str) -> str:
    return os.path.join(STATUS_DIR, f"NFSE_NACIONAL_{comp}.json")


def _ler_log(comp: str) -> list[dict]:
    try:
        return json.load(open(_log_path(comp), encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def montar(comp: str, codigo: str, empresa: str, pasta: str, itens: list[dict], nome_resp: str | None) -> tuple[str, str]:
    e = html.escape
    assunto = f"[Faturamento {comp}] {empresa} ({codigo}) - NF emitida na NFS-e Nacional: baixar o PDF"
    linhas = "".join(
        f"<tr><td style='padding:6px 10px;border:1px solid #d0d7e2'>{e(i['plano'].title())}</td>"
        f"<td style='padding:6px 10px;border:1px solid #d0d7e2'>{e(i['numero'])}</td>"
        f"<td style='padding:6px 10px;border:1px solid #d0d7e2;text-align:right'>R$ {e(i['valor'])}</td>"
        f"<td style='padding:6px 10px;border:1px solid #d0d7e2;font-family:monospace;font-size:12px'>{e(i['chave'])}</td>"
        f"<td style='padding:6px 10px;border:1px solid #d0d7e2'><a href='{e(i['link'])}'>Consultar</a></td>"
        f"<td style='padding:6px 10px;border:1px solid #d0d7e2;font-family:monospace;font-size:12px'>{e(i['arquivo'])}</td></tr>"
        for i in itens)
    cab = "".join(f"<th style='padding:6px 10px;background:#1f3b5c;color:#fff;text-align:left'>{h}</th>"
                  for h in ("Plano", "NF", "Valor", "Chave de acesso", "Link", "Salvar como"))
    saudacao = f"Olá, {e(nome_resp)}," if nome_resp else "Olá,"
    sem_resp = ("" if nome_resp else
                "<p style='color:#a15c00'><b>Atenção:</b> este contrato não tem responsável cadastrado na intranet."
                " Cadastre o responsável para que os próximos avisos cheguem direto a ele.</p>")
    corpo = f"""<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1d2733">
<p>{saudacao}</p>
<p>A Hapvida emitiu a nota fiscal de <b>{e(comp)}</b> do contrato <b>{e(codigo)}</b> ({e(empresa)}) no
Ambiente Nacional NFS-e. A consulta do gov.br exige verificação humana, por isso o PDF precisa ser baixado manualmente.</p>
{sem_resp}
<table style="border-collapse:collapse;font-size:13px">{cab}{linhas}</table>
<p><b>Como baixar:</b> abra o link, escolha <i>Consulta por chave de acesso</i> (a chave já vem preenchida),
baixe o PDF e salve na pasta abaixo com o nome indicado:</p>
<p style="font-family:monospace;font-size:12px">{e(pasta)}</p>
<p>Com o arquivo na pasta, o envio ao cliente segue o fluxo normal do faturamento.</p>
<p>Atenciosamente,<br>Cora | RA Benefícios</p></div>"""
    return assunto, corpo


def avisar(comp: str, codigo: str, empresa: str, pasta_local: str, itens: list[dict], enviar: bool = True) -> str | None:
    """Manda (uma vez por chave) o e-mail da Cora. Devolve uma linha para o log/auditoria, ou None se nada a fazer."""
    log_envios = _ler_log(comp)
    ja = {r["chave"] for r in log_envios}
    novos = [i for i in itens if i["chave"] not in ja]
    if not novos:
        return None
    nome, upn = responsavel(codigo)
    para = [upn] if upn else list(COPIA)
    cc = [c for c in COPIA if c not in para]
    pasta = pasta_local.replace(ed.SHAREPOINT_FATURAS_BASE, PASTA_SHAREPOINT, 1)
    assunto, corpo = montar(comp, codigo, empresa, pasta, novos, nome)
    if not enviar:
        return f"NFS-e Nacional {codigo}: e-mail NÃO enviado (simulação) para {', '.join(para)} cc {', '.join(cc)}"
    token = ed._get_graph_token(ed._get_graph_credenciais(os.environ.get("GCP_PROJECT", "")))
    msg = {"message": {"subject": assunto, "body": {"contentType": "HTML", "content": corpo},
                       "toRecipients": [{"emailAddress": {"address": a}} for a in para],
                       "ccRecipients": [{"emailAddress": {"address": a}} for a in cc]},
           "saveToSentItems": True}
    r = httpx.post(f"https://graph.microsoft.com/v1.0/users/{EMAIL_CORA}/sendMail",
                   headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                   content=json.dumps(msg), timeout=60)
    r.raise_for_status()
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    log_envios += [{"chave": i["chave"], "codigo": codigo, "numero": i["numero"], "plano": i["plano"],
                    "valor": i["valor"], "para": para, "cc": cc, "enviado_em": agora} for i in novos]
    os.makedirs(STATUS_DIR, exist_ok=True)
    with open(_log_path(comp), "w", encoding="utf-8") as f:
        json.dump(log_envios, f, ensure_ascii=False, indent=1)
    return f"NFS-e Nacional {codigo}: e-mail da Cora para {', '.join(para)} (cc {', '.join(cc)}), {len(novos)} NF"
