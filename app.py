from datetime import datetime, timedelta, timezone
import html as html_lib
import json
import random
import time

import streamlit as st
import streamlit.components.v1 as components
from pypdf import PdfReader
from google import genai
from google.genai import types
from supabase import create_client

MODELOS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

st.set_page_config(
    page_title="Estudo para Concursos",
    page_icon="📚",
    layout="centered",
)

ESTILO = """
<style>
:root {
    --verde: #3f6fb5;
    --verde-escuro: #8aa9d6;
    --verde-claro: #16233a;
    --fundo: #0a0e17;
    --texto: #b8c0cc;
    --suave: #7d8795;
    --borda: #1f2735;
    --cartao: #121a27;
}
.stApp {background: var(--fundo);}
.block-container {padding-top: 1.6rem; max-width: 820px;}
html, body, p, li, label, .stMarkdown {color: var(--texto); line-height: 1.6;}
h1, h2, h3, h4 {color: var(--verde-escuro) !important; letter-spacing: -0.01em;}
.topo {
    background: linear-gradient(135deg, #1e3a6e, #2f5597);
    padding: 1.5rem 1.8rem;
    border-radius: 18px;
    color: white;
    margin-bottom: 1.2rem;
    box-shadow: 0 4px 14px rgba(0,0,0,0.35);
}
.topo h1 {color: white !important; margin: 0; font-size: 1.8rem;}
.topo p {margin: 0.3rem 0 0 0; opacity: 0.92; color: white;}
.cartao {
    background: var(--cartao);
    border: 1px solid var(--borda);
    border-radius: 14px;
    padding: 0.9rem 1.1rem;
    margin-bottom: 0.7rem;
    box-shadow: 0 1px 4px rgba(0,0,0,0.25);
}
.cartao b {font-size: 1.02rem; color: var(--verde-escuro);}
.selo {
    display: inline-block;
    background: var(--verde-claro);
    color: var(--verde-escuro);
    border-radius: 999px;
    padding: 0.1rem 0.7rem;
    font-size: 0.8rem;
    margin-left: 0.4rem;
}
.boas-vindas {text-align: center; margin: 0.4rem 0 1rem 0; color: var(--suave);}
.matriz {
    width: 100%;
    border-collapse: collapse;
    margin: 0.5rem 0 1rem 0;
    font-size: 0.95rem;
    background: var(--cartao);
    border-radius: 12px;
    overflow: hidden;
}
.matriz th {
    background: var(--verde);
    color: white;
    text-align: left;
    padding: 0.55rem 0.7rem;
}
.matriz td {
    padding: 0.5rem 0.7rem;
    border-bottom: 1px solid var(--borda);
}
.matriz tr.grupo td {
    background: var(--verde-claro);
    color: var(--verde-escuro);
    font-weight: 700;
}
.matriz tr.total td {
    font-weight: 700;
    border-top: 2px solid var(--verde);
}
.matriz td.num, .matriz th.num {text-align: right;}
div.stButton > button {
    border-radius: 12px;
    font-weight: 600;
    border: 1px solid var(--borda);
    background: var(--cartao);
    color: var(--texto);
    padding: 0.55rem 1rem;
}
div.stButton > button:hover {
    border-color: var(--verde);
    color: var(--verde-escuro);
}
div.stButton > button[kind="primary"] {
    background: var(--verde);
    color: white;
    border: 0;
}
div.stButton > button[kind="primary"]:hover {background: var(--verde-escuro); color: white;}
div[data-testid="stForm"] {
    background: var(--cartao);
    border: 1px solid var(--borda);
    border-radius: 16px;
    padding: 1rem 1.2rem;
}
button[data-baseweb="tab"] {font-weight: 600;}
[data-testid="stMetric"] {
    background: var(--cartao);
    border: 1px solid var(--borda);
    border-radius: 12px;
    padding: 0.6rem 0.9rem;
}
</style>
<div class="topo">
    <h1>📚 Estudo para Concursos</h1>
    <p>Envie o edital, estude as matérias e faça simulados.</p>
</div>
"""
st.markdown(ESTILO, unsafe_allow_html=True)

if not st.user.is_logged_in:
    st.markdown(
        "<p class='boas-vindas'>Entre com sua conta Google para continuar.</p>",
        unsafe_allow_html=True,
    )
    if st.button("Entrar com Google", type="primary", use_container_width=True):
        st.login()
    st.stop()

col_u, col_s = st.columns([4, 1])
col_u.caption("Conectado como " + str(st.user.email))
if col_s.button("Sair"):
    st.logout()


@st.cache_resource
def cliente_gemini(chave):
    return genai.Client(api_key=chave)


def chave_do_usuario():
    if "chave_gemini" not in st.session_state:
        resposta = (
            cliente_supabase().table("chaves")
            .select("chave").eq("email", st.user.email).execute()
        )
        st.session_state["chave_gemini"] = (
            resposta.data[0]["chave"] if resposta.data else None
        )
    return st.session_state["chave_gemini"]


def salvar_chave(chave):
    cliente_supabase().table("chaves").upsert(
        {"email": st.user.email, "chave": chave}
    ).execute()
    st.session_state["chave_gemini"] = chave


def remover_chave():
    cliente_supabase().table("chaves").delete().eq(
        "email", st.user.email
    ).execute()
    st.session_state["chave_gemini"] = None


@st.cache_resource
def cliente_supabase():
    return create_client(
        st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"]
    )


def extrair_texto(arquivo):
    leitor = PdfReader(arquivo)
    paginas = [pagina.extract_text() or "" for pagina in leitor.pages]
    return "\n".join(paginas)


LIMITE_DIARIO = 20
SEM_LIMITE = ["renato.skay@gmail.com"]
FUSO = timezone(timedelta(hours=-3))


def usos_hoje():
    inicio = datetime.now(FUSO).replace(hour=0, minute=0, second=0, microsecond=0)
    resposta = (
        cliente_supabase().table("usos")
        .select("id", count="exact")
        .eq("email", st.user.email)
        .gte("criado_em", inicio.isoformat())
        .execute()
    )
    return resposta.count or 0


def pedir_json(instrucao):
    chave = chave_do_usuario()
    if chave:
        cliente = cliente_gemini(chave)
    else:
        cliente = cliente_gemini(st.secrets["GEMINI_API_KEY"])
        if str(st.user.email).lower() not in SEM_LIMITE and usos_hoje() >= LIMITE_DIARIO:
            raise RuntimeError(
                f"Você chegou ao limite de {LIMITE_DIARIO} usos de IA por hoje. "
                "Volte amanhã ou cole a sua própria chave do Gemini."
            )
        cliente_supabase().table("usos").insert({"email": st.user.email}).execute()
    ultimo_erro = None
    for modelo in MODELOS:
        for tentativa in range(3):
            try:
                resposta = cliente.models.generate_content(
                    model=modelo,
                    contents=instrucao,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    ),
                )
                return json.loads(resposta.text)
            except Exception as erro:
                ultimo_erro = erro
                texto_erro = str(erro)
                if isinstance(erro, json.JSONDecodeError):
                    continue
                if "429" in texto_erro:
                    time.sleep(60)
                    continue
                if "503" in texto_erro or "UNAVAILABLE" in texto_erro:
                    time.sleep(3 * (tentativa + 1))
                    continue
                raise
    raise ultimo_erro


def paginas_do_pdf(arquivo):
    leitor = PdfReader(arquivo)
    return [pagina.extract_text() or "" for pagina in leitor.pages]


def filtrar_paginas(paginas):
    todo = "\n".join(paginas)
    if len(paginas) <= 100:
        return todo
    resumo = "\n".join(f"[Página {i + 1}] {p[:300]}" for i, p in enumerate(paginas))
    resposta = pedir_json(
        "Abaixo está o começo de cada página de um edital de concurso. "
        "Diga quais intervalos de páginas contêm a lista de cargos e vagas, "
        "o quadro de disciplinas com a quantidade de questões e o peso de cada "
        "uma, a pontuação e a nota mínima das provas, e "
        "o conteúdo programático de cada cargo, e o cronograma com as datas. Seja generoso e inclua as "
        "páginas de continuação. Responda somente com JSON neste formato: "
        '{"intervalos": [[1, 5], [40, 62]]}'
        "\n\n" + resumo
    )
    escolhidas = set()
    try:
        for ini, fim in resposta.get("intervalos", []):
            escolhidas.update(range(int(ini), int(fim) + 1))
    except (TypeError, ValueError):
        return todo
    for i, p in enumerate(paginas, start=1):
        baixo = p.lower()
        if any(k in baixo for k in ("nota máxima", "pontuação")):
            escolhidas.add(i)
    texto = "\n".join(p for i, p in enumerate(paginas, start=1) if i in escolhidas)
    # shortcut: se o filtro achar pouco texto, usa o edital inteiro
    return texto if len(texto) > 3000 else todo


def detalhar_cargos(texto, nomes):
    instrucao = (
        "Você receberá o texto de um edital de concurso público. "
        "Considere somente estes cargos, copiando os nomes exatamente: "
        + "; ".join(nomes) + ". "
        "Para cada cargo, liste as matérias cobradas da prova objetiva e, "
        "dentro de cada matéria, os tópicos do conteúdo programático. "
        "Para cada matéria informe também o grupo (por exemplo, "
        "Conhecimentos Gerais ou Conhecimentos Específicos), a quantidade "
        "de questões e a pontuação máxima, copiando os números do edital. "
        "Se o edital tiver matérias comuns a todos os cargos, ou a um grupo "
        "de cargos (por exemplo, Língua Portuguesa e Informática), inclua "
        "essas matérias em cada cargo a que valem, junto com as específicas "
        "do cargo, mesmo que estejam numa tabela geral ou em outra parte do "
        "edital. A quantidade de questões e os pontos podem mudar de um cargo "
        "para outro, então use os números do próprio cargo. "
        "Procure o quadro ou tabela de disciplinas da prova (colunas como "
        "disciplina, quantidade de questões, pontuação unitária, nota máxima) e copie os números "
        "dele para todas as matérias, inclusive Língua Portuguesa. Se o edital "
        "der o valor de cada questão, coloque em peso o valor de uma questão e em "
        "pontos a nota máxima da matéria, copiando os dois do edital. A pontuação "
        "unitária é o peso, e a nota máxima são os pontos. Se os números ficarem "
        "na linha do grupo (por exemplo, Conhecimentos Gerais) e o grupo tiver só "
        "uma matéria, esses números são dessa matéria. "
        "Use null somente se o número não aparecer em nenhuma parte do texto. "
        "Os números podem estar espalhados pelo edital: junte as partes. Se "
        "houver números diferentes, use os da prova objetiva e confira que "
        "questões vezes valor por questão dá a pontuação máxima. "
        "Informe ainda a nota mínima para aprovação, se houver. "
        "Responda somente com JSON neste formato: "
        '{"banca": "...", "cargos": [{"nome": "...", '
        '"nota_minima": null, "materias": [{"nome": "...", '
        '"grupo": "...", "questoes": 0, "peso": 0, "pontos": 0, '
        '"topicos": ["..."]}]}]}'
        "\n\n" + texto
    )
    return pedir_json(instrucao)


def analisar_edital(texto):
    lista = pedir_json(
        "Você receberá o texto de um edital de concurso público. "
        "Identifique a banca organizadora e liste TODOS os cargos, sem "
        "esquecer nenhum, com o órgão ou entidade de cada um (por exemplo, "
        "uma prefeitura ou um instituto). Responda somente com JSON neste "
        'formato: {"banca": "...", "cargos": [{"nome": "...", "orgao": "..."}]}'
        "\n\n" + texto
    )
    por_orgao = {}
    for c in lista.get("cargos", []):
        por_orgao.setdefault(c.get("orgao") or "Geral", []).append(c["nome"])
    cargos = []
    for orgao, nomes in por_orgao.items():
        for i in range(0, len(nomes), 6):
            detalhe = detalhar_cargos(texto, nomes[i:i + 6])
            for c in detalhe.get("cargos", []):
                if len(por_orgao) > 1:
                    c["nome"] = f"{c['nome']} ({orgao})"
                cargos.append(c)
    if not cargos:
        raise RuntimeError("Não encontrei cargos nesse edital.")
    cronograma, link = [], None
    try:
        dados = pedir_json(
            "Do edital abaixo, extraia o cronograma com as datas importantes "
            "(inscrições, pagamento da taxa, prova objetiva, gabarito, resultado). "
            "Inclua só eventos com data completa, no formato AAAA-MM-DD. "
            "Em link, coloque o endereço do site oficial do concurso, onde saem "
            "as publicações e o cronograma, se aparecer no edital, ou null. "
            "Responda somente com JSON neste formato: "
            '{"link": null, "cronograma": [{"evento": "...", "data": "2027-03-15"}]}'
            "\n\n" + texto
        )
        cronograma = dados.get("cronograma", [])
        link = dados.get("link")
    except Exception:
        pass  # shortcut: o cronograma é opcional, se falhar o edital segue sem ele
    etapas = []
    try:
        etapas = pedir_json(
            "Liste as etapas do concurso além da prova objetiva (discursiva, "
            "didática, títulos, prática...) com a pontuação de cada uma. "
            'Responda somente com JSON: {"etapas": [{"nome": "...", "pontos": 0}]}'
            "\n\n" + texto
        ).get("etapas", [])
    except Exception:
        pass
    return {
        "banca": lista.get("banca") or "banca não identificada",
        "cargos": cargos,
        "cronograma": cronograma,
        "link": link,
        "etapas": etapas,
    }


def trecho_atual(atual):
    if not atual:
        return ""
    return (
        "Cronograma atual, vindo do edital: " + json.dumps(atual, ensure_ascii=False)
        + ". Devolva a lista completa: troque a data dos eventos que a página "
        "traz, e mantenha como estão os eventos que a página não traz.\n\n"
    )


def ler_cronograma(texto, atual=None):
    dados = pedir_json(
        "Do texto da página abaixo, extraia o cronograma do concurso com as "
        "datas importantes (inscrições, pagamento da taxa, prova objetiva, "
        "gabarito, resultado). Inclua só eventos com data completa, no formato "
        "AAAA-MM-DD. Responda somente com JSON neste formato: "
        '{"cronograma": [{"evento": "...", "data": "2027-03-15"}]}'
        "\n\n" + trecho_atual(atual) + texto
    )
    return dados.get("cronograma", [])


def ler_cronograma_pelo_gemini(link, atual=None):
    chave = chave_do_usuario()
    if chave:
        cliente = cliente_gemini(chave)
    else:
        cliente = cliente_gemini(st.secrets["GEMINI_API_KEY"])
        if str(st.user.email).lower() not in SEM_LIMITE and usos_hoje() >= LIMITE_DIARIO:
            raise RuntimeError(f"Você chegou ao limite de {LIMITE_DIARIO} usos de IA por hoje.")
    cliente_supabase().table("usos").insert({"email": st.user.email}).execute()
    instrucao = (
        "Abra esta página de um concurso público: " + link + " "
        "Extraia o cronograma com as datas importantes (inscrições, pagamento "
        "da taxa, prova objetiva, gabarito, resultado). Inclua só eventos com "
        "data completa, no formato AAAA-MM-DD. Responda somente com JSON neste "
        'formato: {"cronograma": [{"evento": "...", "data": "2027-03-15"}]}'
        "\n\n" + trecho_atual(atual)
    )
    ultimo_erro = None
    for modelo in MODELOS:
        try:
            resposta = cliente.models.generate_content(
                model=modelo,
                contents=instrucao,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(url_context=types.UrlContext())]
                ),
            )
            texto = (resposta.text or "").strip()
            return json.loads(texto[texto.find("{"):texto.rfind("}") + 1]).get("cronograma", [])
        except Exception as erro:
            ultimo_erro = erro
    raise ultimo_erro


def atualizar_edital(edital_id, resultado):
    cliente_supabase().table("editais").update({"resultado": resultado}).eq(
        "id", edital_id
    ).eq("dono", st.user.email).execute()


def gerar_simulado(banca, cargo, materia, topicos, quantidade):
    instrucao = (
        f"Crie {quantidade} questões de múltipla escolha de nível de concurso "
        f"público, no estilo da banca {banca}, para o cargo de {cargo}, "
        f"na matéria {materia}. Cada questão tem 5 alternativas e apenas uma "
        "correta. Use somente os tópicos abaixo e não invente leis ou "
        "artigos que não existam. Os tópicos são: "
        + "; ".join(topicos)
        + ". Responda somente com JSON neste formato: "
        '{"questoes": [{"enunciado": "...", "alternativas": '
        '["A) ...", "B) ...", "C) ...", "D) ...", "E) ..."], '
        '"correta": 0, "explicacao": "..."}]} '
        "O campo correta é o número da alternativa certa, de 0 a 4."
    )
    return pedir_json(instrucao)["questoes"]


def extrair_questoes(pdf_prova, texto_gabarito, nome_arquivo, materias_edital=None, nome_gabarito=None):
    instrucao = (
        "Em anexo está o PDF de uma prova de concurso e, quando houver, o "
        "texto do gabarito. Extraia as questões de múltipla escolha, copiando "
        "o enunciado e as alternativas fielmente, sem inventar nada. Ignore "
        "questões que dependam de texto, tabela ou imagem que não esteja "
        "completo. As provas podem ter de 4 a 6 alternativas (A a F). "
        "Preserve a formatação do enunciado e das alternativas como está na "
        "prova: palavras em negrito vão entre ** e **, palavras sublinhadas "
        "entre <u> e </u>, e trechos sombreados ou destacados entre <mark> "
        "e </mark>. Não invente destaques que não existem na prova. "
        "Para cada questão informe a matéria, escolhendo exatamente um "
        "destes nomes: "
        + "; ".join(materias_edital or ["qualquer"])
        + ". Informe também a letra da "
        "alternativa correta (A, B, C, D, E ou F) conforme o gabarito; "
        "se o gabarito não permitir saber, use null. Informe também a banca "
        "organizadora da prova, lendo o cabeçalho ou o rodapé (por exemplo, "
        "Igeduc, Cebraspe, FGV, Vunesp); se não achar, use "
        '"banca não identificada". Informe ainda um nome curto para a prova, '
        "no formato Banca, órgão ou cidade, cargo e ano se houver (por "
        'exemplo "Igeduc, Camaragibe PE, Guarda Municipal, 2024"). Responda '
        'somente com JSON neste formato: {"banca": "...", "nome_prova": '
        '"...", "questoes": [{"materia": '
        '"...", "enunciado": "...", "alternativas": ["A) ...", '
        '"B) ..."], "correta": "A"}]}'
        "\n\nGABARITO:\n" + (texto_gabarito or "não enviado")
    )
    resposta = pedir_json(
        [types.Part.from_bytes(data=pdf_prova, mime_type="application/pdf"), instrucao]
    )
    questoes = resposta["questoes"]
    banca_prova = resposta.get("banca") or "banca não identificada"
    nome_prova = resposta.get("nome_prova") or (banca_prova + ", " + nome_arquivo)
    if nome_gabarito:
        nome_prova += " (gabarito: " + nome_gabarito + ")"
    letras = "ABCDEF"
    for q in questoes:
        q["origem"] = nome_arquivo
        q["banca"] = banca_prova
        q["prova"] = nome_prova
        correta = q.get("correta")
        if isinstance(correta, str) and correta.strip().upper()[:1] in letras:
            q["correta"] = letras.index(correta.strip().upper()[:1])
        elif isinstance(correta, int) and 0 <= correta < len(q["alternativas"]):
            q["correta"] = correta
        else:
            q["correta"] = None
    return questoes


def comentar_questao(q):
    alternativas = "\n".join(q["alternativas"])
    certa = q["alternativas"][q["correta"]]
    instrucao = (
        "Para a questão abaixo, escreva um comentário curtíssimo para cada "
        "alternativa, com no máximo 15 palavras, direto ao ponto, dizendo "
        "por que ela está certa ou errada. Não invente leis nem artigos. "
        "Responda somente com JSON neste formato: "
        '{"comentarios": ["...", "..."]} com um comentário por '
        "alternativa, na mesma ordem.\n\n"
        f"Enunciado: {q['enunciado']}\n"
        f"Alternativas:\n{alternativas}\n"
        f"Alternativa correta: {certa}"
    )
    comentarios = pedir_json(instrucao)["comentarios"]
    return comentarios[: len(q["alternativas"])]


CORES_RAMOS = [
    "#3f6fb5", "#b8862f", "#3a8a6e", "#a8486f",
    "#6e5aa8", "#3a8a9b", "#b5652f", "#6e8a3a",
]


def gerar_mapa(materia, topicos):
    instrucao = (
        f"Monte um mapa mental ilustrado da matéria {materia} de concurso "
        "público, usando somente os tópicos abaixo. Agrupe os tópicos em 4 "
        "a 6 ramos principais. Para cada ramo informe: um nome curto (até 4 "
        "palavras); um emoji que represente bem o assunto; um resumo de uma "
        "frase simples (até 20 palavras) explicando o assunto; e de 3 a 5 "
        "itens, cada um com um emoji, um título curto (até 5 palavras) e uma "
        "dica de memorização de até 12 palavras. Não invente leis nem "
        "artigos. Responda somente com JSON neste formato: "
        '{"ramos": [{"nome": "...", "emoji": "...", "resumo": "...", '
        '"itens": [{"emoji": "...", "titulo": "...", "dica": "..."}]}]} '
        "Os tópicos são: " + "; ".join(topicos)
    )
    return pedir_json(instrucao)["ramos"]


def desenhar_mapa(materia, ramos):
    esc = html_lib.escape
    cartoes = []
    for i, ramo in enumerate(ramos):
        cor = CORES_RAMOS[i % len(CORES_RAMOS)]
        itens_html = ""
        for item in ramo.get("itens", []):
            if not isinstance(item, dict):
                item = {"emoji": "📌", "titulo": str(item), "dica": ""}
            itens_html += (
                "<div class='item'>"
                f"<span class='ie'>{esc(str(item.get('emoji') or '📌'))}</span>"
                "<div>"
                f"<b>{esc(str(item.get('titulo', '')))}</b>"
                f"<small>{esc(str(item.get('dica', '')))}</small>"
                "</div></div>"
            )
        cartoes.append(
            f"<div class='ramo' style='border-color:{cor}'>"
            f"<div class='cab' style='background:{cor}'>"
            f"<span class='re'>{esc(str(ramo.get('emoji') or '📚'))}</span>"
            f"<span>{esc(str(ramo.get('nome', '')))}</span></div>"
            f"<p class='resumo'>{esc(str(ramo.get('resumo', '')))}</p>"
            f"{itens_html}</div>"
        )
    corpo = (
        "<div class='centro'>🧠 " + esc(materia) + "</div>"
        "<div class='grade'>" + "".join(cartoes) + "</div>"
    )
    altura = 160 + ((len(ramos) + 1) // 2) * 420
    return corpo, altura


def mostrar_mapa(corpo, altura, titulo):
    pagina = (
        "<html><head><meta charset='utf-8'><title>"
        + html_lib.escape(titulo)
        + "</title><style>@page{size:A4 landscape;margin:10mm}"
        "body{margin:0;padding:12px;font-family:Arial,Helvetica,sans-serif;"
        "background:#0a0e17;color:#b8c0cc}"
        ".centro{background:#1e3a6e;color:#e6eaf0;font-size:22px;font-weight:700;"
        "text-align:center;padding:18px;border-radius:18px;margin-bottom:16px}"
        ".grade{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}"
        ".ramo{background:#121a27;border:3px solid;border-radius:16px;"
        "overflow:hidden;break-inside:avoid}"
        ".cab{color:white;font-weight:700;font-size:17px;padding:10px 14px;"
        "display:flex;align-items:center;gap:10px}"
        ".re{font-size:30px}"
        ".resumo{margin:10px 14px;font-size:14px;font-style:italic;color:#7d8795}"
        ".item{display:flex;gap:10px;align-items:flex-start;margin:8px 14px;"
        "padding:8px;background:#0a0e17;border-radius:10px}"
        ".ie{font-size:24px}"
        ".item b{display:block;font-size:14px}"
        ".item small{display:block;font-size:12px;color:#7d8795;margin-top:2px}"
        "@media(max-width:640px){.grade{grid-template-columns:1fr}}"
        ".barra{padding:4px 0 12px 0}"
        "button{background:#3f6fb5;color:#e6eaf0;border:0;border-radius:8px;"
        "padding:8px 16px;font-weight:600;cursor:pointer}"
        "@media print{.barra{display:none}}</style></head><body>"
        "<div class='barra'><button onclick='window.print()'>"
        "🖨️ Imprimir ou salvar em PDF</button></div>"
        + corpo + "</body></html>"
    )
    components.html(pagina, height=min(int(altura), 1100), scrolling=True)
    return pagina


def salvar_questoes(questoes, edital_id=None):
    linhas = [
        {
            "materia": q.get("materia"),
            "banca": q.get("banca"),
            "origem": q.get("origem"),
            "prova": q.get("prova"),
            "edital_id": edital_id,
            "enunciado": q["enunciado"],
            "alternativas": q["alternativas"],
            "correta": q.get("correta"),
        }
        for q in questoes
    ]
    if linhas:
        cliente_supabase().table("questoes").insert(linhas).execute()


def salvar_edital(resultado):
    try:
        cargos = ", ".join(c["nome"] for c in resultado["cargos"][:2])
        nome = f"{resultado['banca']} - {cargos}"
        resposta = cliente_supabase().table("editais").insert(
            {
                "nome": nome, "banca": resultado["banca"],
                "resultado": resultado, "dono": st.user.email,
            }
        ).execute()
        return resposta.data[0]["id"]
    except Exception:
        return None


def listar_editais():
    resposta = (
        cliente_supabase().table("editais")
        .select("*").eq("dono", st.user.email)
        .order("id", desc=True).execute()
    )
    return resposta.data


def carregar_banco(edital_id=None):
    if edital_id is None:
        return []
    resposta = (
        cliente_supabase().table("questoes")
        .select("*").eq("edital_id", edital_id).order("id").execute()
    )
    return resposta.data


def apagar_edital(edital_id):
    cliente_supabase().table("resultados").delete().eq(
        "edital_id", edital_id
    ).execute()
    cliente_supabase().table("questoes").delete().eq(
        "edital_id", edital_id
    ).execute()
    cliente_supabase().table("editais").delete().eq(
        "id", edital_id
    ).execute()


def apagar_prova(edital_id, nome_prova):
    consulta = cliente_supabase().table("questoes").delete().eq(
        "edital_id", edital_id
    )
    if nome_prova is None:
        consulta = consulta.is_("prova", "null")
    else:
        consulta = consulta.eq("prova", nome_prova)
    consulta.execute()


def salvar_resultado(edital_id, materia, total, acertos, erradas):
    cliente_supabase().table("resultados").insert(
        {
            "edital_id": edital_id,
            "materia": materia,
            "total": total,
            "acertos": acertos,
            "erradas": erradas,
        }
    ).execute()


def listar_resultados(edital_id):
    if edital_id is None:
        return []
    resposta = (
        cliente_supabase().table("resultados")
        .select("*").eq("edital_id", edital_id).order("id", desc=True).execute()
    )
    return resposta.data


def apagar_resultados(edital_id, materia=None):
    consulta = cliente_supabase().table("resultados").delete().eq(
        "edital_id", edital_id
    )
    if materia:
        consulta = consulta.eq("materia", materia)
    consulta.execute()


def limpar_banco_nuvem(edital_id=None):
    if edital_id is not None:
        cliente_supabase().table("questoes").delete().eq(
            "edital_id", edital_id
        ).execute()


def so_markdown(texto):
    for tag in ("<u>", "</u>", "<mark>", "</mark>"):
        texto = texto.replace(tag, "**")
    return texto.replace("****", "**")


def numero(valor):
    if valor is None:
        return "-"
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).replace(".", ",")


def soma(materias, campo):
    total = 0
    for m in materias:
        valor = m.get(campo)
        if isinstance(valor, (int, float)):
            total += valor
    return total


def tabela_matriz(materias):
    for m in materias:
        p, q = m.get("peso"), m.get("questoes")
        if isinstance(p, (int, float)) and isinstance(q, (int, float)) and p and q:
            m["pontos"] = round(p * q, 2)
    grupos = {}
    for m in materias:
        grupos.setdefault(m.get("grupo") or "Matérias", []).append(m)
    html = (
        "<table class='matriz'><tr><th>Disciplina</th>"
        "<th class='num'>Questões</th><th class='num'>Por questão</th><th class='num'>Pontos</th></tr>"
    )
    for grupo, itens in grupos.items():
        html += (
            f"<tr class='grupo'><td>{grupo}</td>"
            f"<td class='num'>{numero(soma(itens, 'questoes'))}</td>"
            "<td></td>" f"<td class='num'>{numero(soma(itens, 'pontos'))}</td></tr>"
        )
        for m in itens:
            html += (
                f"<tr><td>{m['nome']}</td>"
                f"<td class='num'>{numero(m.get('questoes'))}</td>"
                f"<td class='num'>{numero(m.get('peso'))}</td>" f"<td class='num'>{numero(m.get('pontos'))}</td></tr>"
            )
    html += (
        "<tr class='total'><td>Total da prova</td>"
        f"<td class='num'>{numero(soma(materias, 'questoes'))}</td>"
        "<td></td>" f"<td class='num'>{numero(soma(materias, 'pontos'))}</td></tr></table>"
    )
    return html


def fmt_horas(horas):
    minutos = int(round(horas * 60 / 5)) * 5
    h, m = divmod(minutos, 60)
    return f"{h}h{m:02d}" if m else f"{h}h"


def data_prova_edital(resultado, hoje):
    achadas = []
    for ev in resultado.get("cronograma") or []:
        nome = str(ev.get("evento", "")).lower()
        if "prova" not in nome or any(x in nome for x in ("gabarito", "resultado", "recurso")):
            continue
        try:
            dia = datetime.strptime(ev["data"], "%Y-%m-%d").date()
        except (KeyError, ValueError, TypeError):
            continue
        if dia > hoje:
            achadas.append(dia)
    return min(achadas) if achadas else hoje + timedelta(days=60)


def limpar_estado_edital():
    for chave in ("resultado", "edital_id", "simulado", "corrigido"):
        st.session_state.pop(chave, None)
    st.session_state["banco"] = []


if "banco" not in st.session_state:
    st.session_state["banco"] = []

def limite_atual():
    try:
        r = cliente_supabase().table("config").select("valor").eq("chave", "limite").execute()
        return int(r.data[0]["valor"]) if r.data else LIMITE_DIARIO
    except Exception:
        return LIMITE_DIARIO


LIMITE_DIARIO = limite_atual()
try:
    bloqueado = bool(
        cliente_supabase().table("bloqueados").select("email")
        .eq("email", str(st.user.email).lower()).execute().data
    )
except Exception:
    bloqueado = False
if bloqueado and str(st.user.email).lower() not in SEM_LIMITE:
    st.error("Seu acesso está bloqueado. Fale com o administrador.")
    st.stop()

with st.expander("🔑 Minha chave do Gemini"):
    if chave_do_usuario():
        st.success("Você está usando a sua própria chave, sem limite diário.")
        if st.button("Remover minha chave"):
            remover_chave()
            st.rerun()
    else:
        st.write(
            f"Sem chave própria, você tem {LIMITE_DIARIO} usos de IA por dia. "
            "Cole a sua para usar sem limite. Crie uma de graça em "
            "aistudio.google.com/apikey."
        )
        nova = st.text_input("Chave do Gemini", type="password")
        if st.button("Salvar chave", type="primary"):
            if nova.strip():
                salvar_chave(nova.strip())
                st.rerun()

aba_edital, aba_provas, aba_simulado, aba_mapa, aba_desempenho, aba_plano, aba_cronograma, *aba_extra = st.tabs(
    ["📄 Edital", "🗂️ Provas", "📝 Simulado", "🧠 Mapa mental", "📊 Desempenho", "📅 Plano", "🗓️ Cronograma"] + (["🛠️ Administrador"] if str(st.user.email).lower() in SEM_LIMITE else [])
)

# ---------------- Aba Admin (só para quem está em SEM_LIMITE) ----------------

if aba_extra:
    with aba_extra[0]:
        st.markdown('### Administração')
        banco_db = cliente_supabase()
        inicio = datetime.now(FUSO).replace(hour=0, minute=0, second=0, microsecond=0)

        def eh_hoje(texto):
            try:
                return datetime.fromisoformat(str(texto).replace('Z', '+00:00')) >= inicio
            except ValueError:
                return False

        todos_usos = banco_db.table('usos').select('email, criado_em').limit(10000).execute().data
        todos_editais = banco_db.table('editais').select('id, nome, dono').order('id', desc=True).execute().data
        com_chave = [c['email'] for c in banco_db.table('chaves').select('email').execute().data]
        resumo = {}

        def linha(email):
            return resumo.setdefault(email, {'Usuário': email, 'Usos hoje': 0, 'Usos no total': 0, 'Editais': 0, 'Chave própria': 'Não'})

        for u in todos_usos:
            r = linha(u['email'])
            r['Usos no total'] += 1
            if eh_hoje(u['criado_em']):
                r['Usos hoje'] += 1
        for e in todos_editais:
            if e.get('dono'):
                linha(e['dono'])['Editais'] += 1
        for email in com_chave:
            linha(email)['Chave própria'] = 'Sim'

        st.markdown('#### Usuários')
        if resumo:
            st.table(list(resumo.values()))
        else:
            st.info('Ainda não há usuários.')

        st.markdown('#### Zerar usos de hoje')
        if resumo:
            alvo = st.selectbox('Usuário', list(resumo.keys()), key='admin_zerar')
            if st.button('Zerar usos de hoje', key='admin_zerar_btn'):
                banco_db.table('usos').delete().eq('email', alvo).gte('criado_em', inicio.isoformat()).execute()
                st.rerun()

        st.markdown('#### Limite diário')
        st.caption('Usos hoje, de todos: {}. Limite atual: {} por pessoa.'.format(sum(r['Usos hoje'] for r in resumo.values()), LIMITE_DIARIO))
        novo_limite = st.number_input('Novo limite por pessoa', 1, 500, LIMITE_DIARIO, key='admin_limite')
        if st.button('Salvar limite', key='admin_limite_btn'):
            banco_db.table('config').upsert({'chave': 'limite', 'valor': str(int(novo_limite))}).execute()
            st.rerun()

        st.markdown('#### Bloquear usuário')
        lista_bloq = [b['email'] for b in banco_db.table('bloqueados').select('email').execute().data]
        st.write('Bloqueados: ' + (', '.join(lista_bloq) or 'ninguém'))
        b_email = st.text_input('E-mail', key='admin_bloq_email').strip().lower()
        b1, b2 = st.columns(2)
        if b1.button('Bloquear', key='admin_bloq') and b_email:
            banco_db.table('bloqueados').upsert({'email': b_email}).execute()
            st.rerun()
        if b2.button('Desbloquear', key='admin_desbloq') and b_email:
            banco_db.table('bloqueados').delete().eq('email', b_email).execute()
            st.rerun()

        st.markdown('#### Apagar editais e questões')
        if todos_editais:
            rotulos = {e['id']: '{} ({})'.format(e['nome'], e.get('dono')) for e in todos_editais}
            escolhido_id = st.selectbox('Edital', list(rotulos.keys()), format_func=lambda i: rotulos[i], key='admin_edital')
            n_q = banco_db.table('questoes').select('id', count='exact').eq('edital_id', escolhido_id).execute().count or 0
            st.caption('{} questões neste edital.'.format(n_q))
            confirma = st.checkbox('Confirmo que quero apagar', key='admin_confirma')
            a1, a2 = st.columns(2)
            if a1.button('Apagar só as questões', key='admin_apagar_q') and confirma:
                limpar_banco_nuvem(escolhido_id)
                st.rerun()
            if a2.button('Apagar o edital inteiro', key='admin_apagar_e') and confirma:
                apagar_edital(escolhido_id)
                st.rerun()


# ---------------- Aba 1: edital ----------------

with aba_edital:
    modo = st.session_state.get("modo_edital")
    if st.session_state.get("resultado"):
        modo = "aberto"
        v1, v2 = st.columns(2)
        if v1.button("🏠 Voltar ao menu inicial", use_container_width=True):
            limpar_estado_edital()
            st.session_state.pop("modo_edital", None)
            st.rerun()
        if v2.button("📂 Voltar aos editais salvos", use_container_width=True):
            limpar_estado_edital()
            st.session_state["modo_edital"] = "salvos"
            st.rerun()
    else:
        if modo is None:
            st.markdown(
                "<p class='boas-vindas'>O que você quer fazer hoje?</p>",
                unsafe_allow_html=True,
            )
        b1, b2 = st.columns(2)
        if b1.button(
            "➕  Novo edital\n\nEnvie um PDF e deixe a IA ler",
            use_container_width=True,
            type="primary" if modo == "novo" else "secondary",
        ):
            st.session_state["modo_edital"] = "novo"
            st.rerun()
        if b2.button(
            "📂  Editais salvos\n\nContinue de onde parou",
            use_container_width=True,
            type="primary" if modo == "salvos" else "secondary",
        ):
            st.session_state["modo_edital"] = "salvos"
            st.rerun()

    arquivo = None
    if modo == "novo":
        arquivo = st.file_uploader("Edital em PDF", type="pdf", key="edital")
    if arquivo is not None:
        if st.button("Ler edital", type="primary"):
            with st.spinner("Lendo o edital, pode levar um minuto..."):
                try:
                    texto = filtrar_paginas(paginas_do_pdf(arquivo))
                    resultado_novo = analisar_edital(texto)
                    limpar_estado_edital()
                    st.session_state["resultado"] = resultado_novo
                    st.session_state["edital_id"] = salvar_edital(resultado_novo)
                except Exception as erro:
                    st.error("Erro completo: " + str(erro))

    try:
        salvos = listar_editais() if modo == "salvos" else []
    except Exception:
        salvos = []

    if modo == "salvos" and not salvos:
        st.info("Você ainda não tem editais salvos.")

    if salvos:
        st.markdown("### Seus editais salvos")
        for e in salvos:
            col_a, col_b = st.columns([5, 1])
            if col_a.button(f"📂 {e['nome']}", key=f"edital_{e['id']}", use_container_width=True):
                limpar_estado_edital()
                st.session_state["resultado"] = e["resultado"]
                st.session_state["edital_id"] = e["id"]
                try:
                    st.session_state["banco"] = carregar_banco(e["id"])
                except Exception as erro_nuvem:
                    st.warning(f"Não consegui carregar as questões: {erro_nuvem}")
                st.rerun()
            if col_b.button("🗑️", key=f"apagar_{e['id']}", help="Apagar este edital"):
                st.session_state["confirmar_apagar"] = e["id"]
                st.rerun()
            if st.session_state.get("confirmar_apagar") == e["id"]:
                st.warning(
                    "Apagar este edital e todas as questões dele? "
                    "Não dá para desfazer."
                )
                c_sim, c_nao = st.columns(2)
                if c_sim.button("Sim, apagar", key=f"sim_{e['id']}", type="primary"):
                    try:
                        apagar_edital(e["id"])
                    except Exception as erro_nuvem:
                        st.warning(f"Não consegui apagar: {erro_nuvem}")
                    if st.session_state.get("edital_id") == e["id"]:
                        limpar_estado_edital()
                    st.session_state.pop("confirmar_apagar", None)
                    st.rerun()
                if c_nao.button("Cancelar", key=f"nao_{e['id']}"):
                    st.session_state.pop("confirmar_apagar", None)
                    st.rerun()

resultado = st.session_state.get("resultado")

if not resultado:
    for aba in (aba_provas, aba_simulado, aba_mapa, aba_desempenho, aba_plano, aba_cronograma):
        with aba:
            st.info("Primeiro abra um edital na aba Edital.")
else:
    banca = resultado["banca"]
    nomes_cargos = [cargo["nome"] for cargo in resultado["cargos"]]

    with aba_edital:
        st.markdown(
            f"### Banca <span class='selo'>{banca}</span>",
            unsafe_allow_html=True,
        )
        escolhido = st.selectbox("Qual cargo você vai disputar?", nomes_cargos)
        cargo = next(c for c in resultado["cargos"] if c["nome"] == escolhido)
        materias = cargo["materias"]

        c1, c2, c3 = st.columns(3)
        c1.metric("Disciplinas", len(materias))
        c2.metric("Questões", numero(soma(materias, "questoes")))
        c3.metric("Nota mínima", numero(cargo.get("nota_minima")))

        aba_cronograma.__enter__()
        futuros = []
        for ev in resultado.get("cronograma") or []:
            try:
                dia = datetime.strptime(ev["data"], "%Y-%m-%d").date()
            except (KeyError, ValueError, TypeError):
                continue
            if dia >= datetime.now(FUSO).date():
                futuros.append((dia, ev.get("evento", "")))
        if futuros:
            st.markdown("### Cronograma do edital")
            for dia, nome_ev in sorted(futuros):
                st.markdown(
                    f"<div class='cartao'><b>{dia.strftime('%d/%m/%Y')}</b>"
                    f"<span class='selo'>{html_lib.escape(str(nome_ev))}</span></div>",
                    unsafe_allow_html=True,
                )

        link_site = resultado.get("link")
        if link_site:
            if st.button("🔄 Atualizar cronograma pela página do concurso", key="atualizar_cron"):
                with st.spinner("Lendo a página do concurso..."):
                    try:
                        novo = ler_cronograma_pelo_gemini(link_site, resultado.get("cronograma"))
                        if novo:
                            resultado["cronograma"] = novo
                            st.session_state["resultado"] = resultado
                            if st.session_state.get("edital_id"):
                                atualizar_edital(st.session_state["edital_id"], resultado)
                            st.rerun()
                        else:
                            st.warning("Não achei datas nessa página. Mantive as do edital.")
                    except Exception as erro_site:
                        st.warning(
                            f"Não consegui ler a página ({erro_site}). "
                            "Use a opção de colar o texto, logo abaixo."
                        )
            st.caption(f"Página usada: {link_site}")

        with st.expander("📋 Colar o texto da página do concurso"):
            st.caption("Abra a página, selecione tudo (Ctrl+A), copie e cole aqui.")
            texto_colado = st.text_area("Texto da página", height=200, key="texto_cron")
            if st.button("Ler cronograma do texto", key="ler_texto_cron") and texto_colado.strip():
                with st.spinner("Lendo o texto..."):
                    try:
                        novo = ler_cronograma(texto_colado[:60000], resultado.get("cronograma"))
                        if novo:
                            resultado["cronograma"] = novo
                            st.session_state["resultado"] = resultado
                            if st.session_state.get("edital_id"):
                                atualizar_edital(st.session_state["edital_id"], resultado)
                            st.rerun()
                        else:
                            st.warning("Não achei datas nesse texto. Mantive as do edital.")
                    except Exception as erro_texto:
                        st.warning(f"Não consegui ler o texto: {erro_texto}")
        aba_cronograma.__exit__(None, None, None)

        st.markdown("### Quantas questões cai de cada disciplina")
        st.markdown(tabela_matriz(materias), unsafe_allow_html=True)
        if resultado.get("etapas"):
            st.markdown("### Outras etapas")
            for et in resultado["etapas"]:
                st.markdown(f"**{et.get('nome')}**: {numero(et.get('pontos'))} pontos")

        st.markdown("### Conteúdo de cada disciplina")
        for materia in materias:
            qtd = len(materia["topicos"])
            st.markdown(
                f"<div class='cartao'><b>{materia['nome']}</b>"
                f"<span class='selo'>{numero(materia.get('questoes'))} questões</span>"
                f"<span class='selo'>{qtd} tópicos</span></div>",
                unsafe_allow_html=True,
            )
            with st.expander("Ver tópicos"):
                for topico in materia["topicos"]:
                    st.write("- " + topico)

    with aba_provas:
        st.write(
            "Baixe provas de guarda municipal e envie os PDFs aqui. "
            "Se tiver o gabarito, envie junto."
        )
        busca = banca + " guarda municipal prova pdf"
        col1, col2, col3 = st.columns(3)
        col1.link_button(
            "PCI Concursos",
            "https://www.pciconcursos.com.br/provas/",
            use_container_width=True,
        )
        col2.link_button(
            "QConcursos",
            "https://www.qconcursos.com/questoes-de-concursos/provas",
            use_container_width=True,
        )
        col3.link_button(
            "Google",
            "https://www.google.com/search?q=" + busca.replace(" ", "+"),
            use_container_width=True,
        )

        provas = st.file_uploader(
            "PDFs de provas", type="pdf",
            accept_multiple_files=True, key="provas",
        )
        gabaritos = st.file_uploader(
            "PDFs de gabaritos (opcional)", type="pdf",
            accept_multiple_files=True, key="gabaritos",
        )

        if provas and st.button("Extrair questões das provas", type="primary"):
            texto_gabaritos = "\n".join(extrair_texto(g) for g in gabaritos)
            nome_gab = ", ".join(g.name for g in gabaritos) if gabaritos else None
            for prova in provas:
                with st.spinner(f"Lendo {prova.name}..."):
                    try:
                        novas = extrair_questoes(
                            prova.getvalue(), texto_gabaritos[:20000], prova.name,
                            [m["nome"] for m in materias], nome_gab,
                        )
                        st.session_state["banco"].extend(novas)
                        try:
                            salvar_questoes(novas, st.session_state.get("edital_id"))
                        except Exception as erro_nuvem:
                            st.warning(f"Não consegui salvar na nuvem: {erro_nuvem}")
                        st.success(f"{prova.name}: {len(novas)} questões.")
                    except Exception as erro:
                        st.error(f"{prova.name}: erro completo: {erro}")

        banco = st.session_state["banco"]
        com_gabarito = sum(1 for q in banco if q.get("correta") is not None)
        m1, m2 = st.columns(2)
        m1.metric("Questões no banco", len(banco))
        m2.metric("Com gabarito", com_gabarito)

        if banco:
            st.markdown("### Provas salvas")
            grupos_prova = {}
            for q in banco:
                grupos_prova.setdefault(q.get("prova"), []).append(q)
            for indice, (nome_prova, itens) in enumerate(grupos_prova.items()):
                rotulo = nome_prova or "Prova sem nome"
                gab = sum(1 for q in itens if q.get("correta") is not None)
                col_p, col_x = st.columns([5, 1])
                col_p.markdown(
                    f"<div class='cartao'><b>{html_lib.escape(rotulo)}</b>"
                    f"<span class='selo'>{len(itens)} questões</span>"
                    f"<span class='selo'>{gab} com gabarito</span></div>",
                    unsafe_allow_html=True,
                )
                if col_x.button("🗑️", key=f"apagar_prova_{indice}", help="Apagar esta prova"):
                    st.session_state["confirmar_prova"] = indice
                    st.rerun()
                if st.session_state.get("confirmar_prova") == indice:
                    st.warning(f"Apagar a prova {rotulo} e as {len(itens)} questões dela?")
                    cs, cn = st.columns(2)
                    if cs.button("Sim, apagar prova", key=f"sim_prova_{indice}", type="primary"):
                        try:
                            apagar_prova(st.session_state.get("edital_id"), nome_prova)
                        except Exception as erro_nuvem:
                            st.warning(f"Não consegui apagar na nuvem: {erro_nuvem}")
                        st.session_state["banco"] = [
                            q for q in st.session_state["banco"]
                            if q.get("prova") != nome_prova
                        ]
                        st.session_state.pop("confirmar_prova", None)
                        st.rerun()
                    if cn.button("Cancelar", key=f"nao_prova_{indice}"):
                        st.session_state.pop("confirmar_prova", None)
                        st.rerun()
            with st.expander("Ver questões extraídas"):
                for i, q in enumerate(banco):
                    tem = "com gabarito" if q.get("correta") is not None else "sem gabarito"
                    st.markdown(
                        f"**{i + 1}.** <span class='selo'>{q.get('materia', '?')}</span>"
                        f"<span class='selo'>{tem}</span><br>{q['enunciado']}",
                        unsafe_allow_html=True,
                    )
            if st.button("Limpar banco"):
                try:
                    limpar_banco_nuvem(st.session_state.get("edital_id"))
                except Exception as erro_nuvem:
                    st.warning(f"Não consegui limpar a nuvem: {erro_nuvem}")
                st.session_state["banco"] = []
                st.rerun()

    with aba_simulado:
        banco = st.session_state["banco"]
        nomes_materias = [m["nome"] for m in materias]
        materia_escolhida = st.selectbox("Matéria do simulado", nomes_materias)
        materia = next(m for m in materias if m["nome"] == materia_escolhida)
        quantidade = st.slider("Quantidade de questões", 3, 10, 5)

        usar_banco = st.checkbox(
            "Usar questões reais do banco quando houver", value=True
        )

        if st.button("Gerar simulado", type="primary"):
            with st.spinner("Montando o simulado..."):
                try:
                    simulado = []
                    if usar_banco:
                        alvo = materia_escolhida.strip().lower()
                        candidatas = [
                            q for q in banco
                            if q.get("correta") is not None
                            and (q.get("materia") or "").strip().lower() == alvo
                        ]
                        random.shuffle(candidatas)
                        for q in candidatas[:quantidade]:
                            q = dict(q)
                            q["explicacao"] = (
                                "Questão real, banca: "
                                + (q.get("banca") or "não identificada")
                            )
                            q["origem"] = "Banca " + (q.get("banca") or "não identificada")
                            simulado.append(q)
                    faltam = quantidade - len(simulado)
                    if faltam > 0:
                        geradas = gerar_simulado(
                            banca, escolhido, materia_escolhida,
                            materia["topicos"], faltam,
                        )
                        for q in geradas:
                            q["origem"] = "Gerada por IA"
                        simulado.extend(geradas)
                    simulado = [
                        q for q in simulado
                        if isinstance(q.get("alternativas"), list)
                        and len(q["alternativas"]) >= 2
                        and isinstance(q.get("correta"), int)
                        and 0 <= q["correta"] < len(q["alternativas"])
                        and q.get("enunciado")
                    ]
                    st.session_state["simulado"] = simulado
                    st.session_state["modo_refazer"] = False
                    st.session_state["materia_do_simulado"] = materia_escolhida
                    st.session_state["corrigido"] = False
                    for k in list(st.session_state.keys()):
                        if k.startswith("questao_"):
                            st.session_state.pop(k, None)
                except Exception as erro:
                    st.error("Erro completo: " + str(erro))

        simulado = st.session_state.get("simulado")
        if simulado and st.session_state.get("modo_refazer"):
            st.info(
                "Refazendo as questões que você errou. "
                "Para um simulado novo, clique em Gerar simulado."
            )
        if simulado:
            st.caption(
                "Cada questão mostra a origem. As geradas por IA podem conter erros."
            )
            with st.form("form_simulado"):
                respostas = []
                for i, q in enumerate(simulado):
                    st.markdown(
                        f"**Questão {i + 1}** <span class='selo'>{q['origem']}</span>"
                        f"<br>{q['enunciado']}",
                        unsafe_allow_html=True,
                    )
                    escolha = st.radio(
                        "Alternativas",
                        range(len(q["alternativas"])),
                        format_func=lambda n, q=q: so_markdown(q["alternativas"][n]),
                        index=None,
                        key=f"questao_{i}",
                        label_visibility="collapsed",
                    )
                    respostas.append(escolha)
                    st.divider()
                corrigir = st.form_submit_button("Corrigir simulado", type="primary")

            if corrigir:
                st.session_state["respostas"] = respostas
                st.session_state["corrigido"] = True
                acertos_n = 0
                erradas_n = []
                for i, q in enumerate(simulado):
                    if respostas[i] == q["correta"]:
                        acertos_n += 1
                    else:
                        erradas_n.append(
                            {
                                "enunciado": q["enunciado"],
                                "alternativas": q["alternativas"],
                                "correta": q["correta"],
                                "marcada": respostas[i],
                                "origem": q.get("origem"),
                                "explicacao": q.get("explicacao", ""),
                            }
                        )
                if not st.session_state.get("modo_refazer"):
                    try:
                        salvar_resultado(
                            st.session_state.get("edital_id"),
                            st.session_state.get("materia_do_simulado", materia_escolhida),
                            len(simulado), acertos_n, erradas_n,
                        )
                    except Exception as erro_nuvem:
                        st.warning(f"Não consegui salvar o resultado: {erro_nuvem}")

            if st.session_state.get("corrigido"):
                respostas = st.session_state.get("respostas", [])
                acertos = 0
                for i, q in enumerate(simulado):
                    certa = q["correta"]
                    marcada = respostas[i] if i < len(respostas) else None
                    if marcada == certa:
                        acertos += 1
                        st.success(f"Questão {i + 1}: acertou.")
                    else:
                        st.error(
                            f"Questão {i + 1}: a certa era " + so_markdown(q["alternativas"][certa])
                        )
                    st.caption(q.get("explicacao", ""))
                    if q.get("comentarios"):
                        for n, texto_alt in enumerate(q["alternativas"]):
                            comentario = (
                                q["comentarios"][n]
                                if n < len(q["comentarios"]) else ""
                            )
                            marca = "✅" if n == certa else "❌"
                            st.markdown(f"{marca} {so_markdown(texto_alt)}  \n*{comentario}*")
                        st.caption("Comentários feitos por IA, confira com atenção.")
                st.metric("Resultado", f"{acertos} de {len(simulado)}")
                if st.button("💬 Comentar todas as alternativas", key="comentar_todas"):
                    with st.spinner("Comentando todas as questões..."):
                        falhas = 0
                        for q in simulado:
                            if q.get("comentarios"):
                                continue
                            try:
                                q["comentarios"] = comentar_questao(q)
                            except Exception as erro_com:
                                falhas += 1
                                ultimo_erro_com = erro_com
                        if falhas:
                            st.warning(
                                f"Não consegui comentar {falhas} questão(ões): "
                                f"{ultimo_erro_com}"
                            )
                    st.rerun()

    with aba_mapa:
        materia_mapa = st.selectbox(
            "Matéria do mapa mental", [m["nome"] for m in materias], key="materia_mapa"
        )
        dados_mapa = next(m for m in materias if m["nome"] == materia_mapa)
        chave_mapa = f"mapa::{st.session_state.get('edital_id')}::{escolhido}::{materia_mapa}"

        if st.button("Gerar mapa mental", type="primary"):
            with st.spinner("Desenhando o mapa..."):
                try:
                    st.session_state[chave_mapa] = gerar_mapa(
                        materia_mapa, dados_mapa["topicos"]
                    )
                except Exception as erro:
                    st.error("Erro completo: " + str(erro))

        ramos = st.session_state.get(chave_mapa)
        if ramos:
            corpo_mapa, altura_mapa = desenhar_mapa(materia_mapa, ramos)
            mostrar_mapa(corpo_mapa, altura_mapa, "Mapa mental - " + materia_mapa)
            st.caption("Mapa feito por IA a partir dos tópicos do edital.")

    with aba_desempenho:
        id_edital = st.session_state.get("edital_id")
        try:
            historico = listar_resultados(id_edital)
        except Exception as erro_nuvem:
            historico = []
            st.warning(f"Não consegui carregar o histórico: {erro_nuvem}")

        if not historico:
            st.info("Ainda não há simulados corrigidos para este edital.")
        else:
            por_materia = {}
            for r in historico:
                m = r.get("materia") or "Sem matéria"
                dados = por_materia.setdefault(m, {"total": 0, "acertos": 0, "simulados": 0})
                dados["total"] += r.get("total") or 0
                dados["acertos"] += r.get("acertos") or 0
                dados["simulados"] += 1

            total_geral = sum(d["total"] for d in por_materia.values())
            acertos_geral = sum(d["acertos"] for d in por_materia.values())
            g1, g2, g3 = st.columns(3)
            g1.metric("Simulados feitos", len(historico))
            g2.metric("Questões respondidas", total_geral)
            g3.metric(
                "Aproveitamento geral",
                f"{round(100 * acertos_geral / total_geral)}%" if total_geral else "-",
            )

            st.markdown("### Por matéria, da mais fraca para a mais forte")
            ranking = sorted(
                por_materia.items(),
                key=lambda par: (par[1]["acertos"] / par[1]["total"]) if par[1]["total"] else 1,
            )
            for m, d in ranking:
                pct = round(100 * d["acertos"] / d["total"]) if d["total"] else 0
                st.markdown(
                    f"**{m}** · {d['acertos']} de {d['total']} · {pct}% "
                    f"· {d['simulados']} simulado(s)"
                )
                st.progress(pct / 100)

            st.markdown("### Histórico")
            for r in historico[:15]:
                data = str(r.get("criado_em", ""))[:16].replace("T", " ")
                st.write(
                    f"{data} · {r.get('materia')} · "
                    f"{r.get('acertos')} de {r.get('total')}"
                )

            erradas_salvas = [
                e for r in historico for e in (r.get("erradas") or [])
            ]
            if erradas_salvas:
                if st.button(f"🔁 Refazer as {min(len(erradas_salvas), 10)} erradas mais recentes"):
                    refazer = []
                    for e in erradas_salvas[:10]:
                        refazer.append(
                            {
                                "enunciado": e["enunciado"],
                                "alternativas": e["alternativas"],
                                "correta": e["correta"],
                                "origem": e.get("origem") or "Refazer",
                                "explicacao": e.get("explicacao", ""),
                            }
                        )
                    st.session_state["simulado"] = refazer
                    st.session_state["modo_refazer"] = True
                    st.session_state["corrigido"] = False
                    for k in list(st.session_state.keys()):
                        if k.startswith("questao_"):
                            st.session_state.pop(k, None)
                    st.rerun()

            st.markdown("### Apagar dados")
            materia_apagar = st.selectbox(
                "Matéria", ["Todas as matérias"] + list(por_materia.keys()),
                key="materia_apagar_hist",
            )
            if st.button("🗑️ Apagar histórico", key="pedir_apagar_hist"):
                st.session_state["confirmar_hist"] = True
            if st.session_state.get("confirmar_hist"):
                st.warning("Apagar o histórico escolhido? Não dá para desfazer.")
                h1, h2 = st.columns(2)
                if h1.button("Sim, apagar", key="sim_hist", type="primary"):
                    try:
                        apagar_resultados(
                            id_edital,
                            None if materia_apagar == "Todas as matérias" else materia_apagar,
                        )
                    except Exception as erro_nuvem:
                        st.warning(f"Não consegui apagar: {erro_nuvem}")
                    st.session_state.pop("confirmar_hist", None)
                    st.rerun()
                if h2.button("Cancelar", key="nao_hist"):
                    st.session_state.pop("confirmar_hist", None)
                    st.rerun()

    with aba_plano:
        st.write(
            "Informe a data da prova e o tempo que você tem. O plano dá mais "
            "horas às matérias que valem mais questões e às que você mais erra."
        )
        hoje = datetime.now(FUSO).date()
        p1, p2, p3 = st.columns(3)
        data_prova = p1.date_input(
            "Data da prova", value=data_prova_edital(resultado, hoje),
            min_value=hoje + timedelta(days=1),
        )
        horas_dia = p2.slider("Horas por dia", 1, 8, 2)
        dias_sem = p3.slider("Dias por semana", 1, 7, 5)

        dias_ate = (data_prova - hoje).days
        semanas = max(dias_ate / 7, 1 / 7)
        total_horas = max(round(semanas * dias_sem * horas_dia), 1)

        try:
            hist_plano = listar_resultados(st.session_state.get("edital_id"))
        except Exception:
            hist_plano = []
        desempenho = {}
        for r in hist_plano:
            d = desempenho.setdefault(r.get("materia"), [0, 0])
            d[0] += r.get("acertos") or 0
            d[1] += r.get("total") or 0

        itens_plano = []
        for m in materias:
            acertou, feitas = desempenho.get(m["nome"], [0, 0])
            aprov = acertou / feitas if feitas else None
            fraqueza = 0.5 if aprov is None else 1 - aprov
            peso = (m.get("questoes") or 1) * (1 + fraqueza)
            itens_plano.append((m, aprov, peso))
        soma_pesos = sum(p for _, _, p in itens_plano) or 1

        q1, q2 = st.columns(2)
        q1.metric("Dias até a prova", dias_ate)
        q2.metric("Horas de estudo no total", total_horas)

        linhas_plano = []
        for m, aprov, peso in sorted(itens_plano, key=lambda t: -t[2]):
            horas = total_horas * peso / soma_pesos
            linhas_plano.append(
                {
                    "Matéria": m["nome"],
                    "Questões": numero(m.get("questoes")),
                    "Seu aproveitamento": (
                        f"{round(aprov * 100)}%" if aprov is not None else "sem simulado"
                    ),
                    "Horas por semana": fmt_horas(horas / semanas),
                    "Horas no total": fmt_horas(horas),
                }
            )
        st.table(linhas_plano)
        st.caption(
            "Matérias com mais questões e com mais erros ficam no topo. "
            "Faça simulados para o plano conhecer seus pontos fracos."
        )
