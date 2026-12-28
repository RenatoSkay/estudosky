import html as html_lib
import json
import math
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

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; max-width: 860px;}
    .topo {
        background: linear-gradient(135deg, #1e3a8a, #2563eb);
        padding: 1.6rem 1.8rem;
        border-radius: 16px;
        color: white;
        margin-bottom: 1.2rem;
    }
    .topo h1 {color: white; margin: 0; font-size: 1.9rem;}
    .topo p {margin: 0.3rem 0 0 0; opacity: 0.9;}
    .cartao {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 12px;
        padding: 0.9rem 1.1rem;
        margin-bottom: 0.7rem;
    }
    .cartao b {font-size: 1.02rem;}
    .selo {
        display: inline-block;
        background: #dbeafe;
        color: #1e3a8a;
        border-radius: 999px;
        padding: 0.1rem 0.7rem;
        font-size: 0.8rem;
        margin-left: 0.4rem;
    }
    .matriz {
        width: 100%;
        border-collapse: collapse;
        margin: 0.5rem 0 1rem 0;
        font-size: 0.95rem;
    }
    .matriz th {
        background: #1e3a8a;
        color: white;
        text-align: left;
        padding: 0.55rem 0.7rem;
    }
    .matriz td {
        padding: 0.5rem 0.7rem;
        border-bottom: 1px solid rgba(128,128,128,0.25);
    }
    .matriz tr.grupo td {
        background: #dbeafe;
        color: #1e3a8a;
        font-weight: 700;
    }
    .matriz tr.total td {
        font-weight: 700;
        border-top: 2px solid #1e3a8a;
    }
    .matriz td.num, .matriz th.num {text-align: right;}
    div.stButton > button {
        border-radius: 10px;
        font-weight: 600;
    }
    </style>
    <div class="topo">
        <h1>📚 Estudo para Concursos</h1>
        <p>Envie o edital, estude as matérias e faça simulados.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def cliente_gemini():
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])


@st.cache_resource
def cliente_supabase():
    return create_client(
        st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"]
    )


def extrair_texto(arquivo):
    leitor = PdfReader(arquivo)
    paginas = [pagina.extract_text() or "" for pagina in leitor.pages]
    return "\n".join(paginas)


def pedir_json(instrucao):
    ultimo_erro = None
    for modelo in MODELOS:
        for tentativa in range(3):
            try:
                resposta = cliente_gemini().models.generate_content(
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
                if "503" in texto_erro or "429" in texto_erro or "UNAVAILABLE" in texto_erro:
                    time.sleep(3 * (tentativa + 1))
                    continue
                raise
    raise ultimo_erro


def analisar_edital(texto):
    instrucao = (
        "Você receberá o texto de um edital de concurso público. "
        "Identifique a banca organizadora e todos os cargos. "
        "Para cada cargo, liste as matérias cobradas da prova objetiva e, "
        "dentro de cada matéria, os tópicos do conteúdo programático. "
        "Para cada matéria informe também o grupo (por exemplo, "
        "Conhecimentos Gerais ou Conhecimentos Específicos), a quantidade "
        "de questões e a pontuação máxima, copiando os números do edital. "
        "Se o edital não informar um número, use null. "
        "Informe ainda a nota mínima para aprovação, se houver. "
        "Responda somente com JSON neste formato: "
        '{"banca": "...", "cargos": [{"nome": "...", '
        '"nota_minima": null, "materias": [{"nome": "...", '
        '"grupo": "...", "questoes": 0, "pontos": 0, '
        '"topicos": ["..."]}]}]}'
        "\n\n" + texto
    )
    return pedir_json(instrucao)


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


def extrair_questoes(texto_prova, texto_gabarito, nome_arquivo, materias_edital=None, nome_gabarito=None):
    instrucao = (
        "Abaixo está o texto de uma prova de concurso e, quando houver, o "
        "texto do gabarito. Extraia as questões de múltipla escolha, copiando "
        "o enunciado e as alternativas fielmente, sem inventar nada. Ignore "
        "questões que dependam de texto, tabela ou imagem que não esteja "
        "completo. As provas podem ter de 4 a 6 alternativas (A a F). "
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
        "\n\nPROVA:\n" + texto_prova
        + "\n\nGABARITO:\n" + (texto_gabarito or "não enviado")
    )
    resposta = pedir_json(instrucao)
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


# ---------------- Mapa mental ----------------

CORES_RAMOS = [
    "#2563eb", "#16a34a", "#dc2626", "#d97706",
    "#7c3aed", "#0891b2", "#be185d", "#4d7c0f",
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


def quebrar_texto(texto, limite):
    palavras = str(texto).split()
    linhas, atual = [], ""
    for p in palavras:
        if len(atual) + len(p) + 1 > limite and atual:
            linhas.append(atual)
            atual = p
        else:
            atual = (atual + " " + p).strip()
    if atual:
        linhas.append(atual)
    return linhas or [""]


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


def desenhar_mapa_antigo(materia, ramos):
    largura, altura = 1100, 100 + max(len(ramos), 1) * 0
    total_itens = sum(len(r.get("itens", [])) for r in ramos)
    altura = max(700, 90 * max(total_itens, len(ramos)) // 1 + 120)
    cx, cy = largura / 2, altura / 2
    raio_ramo, raio_item = 190, 430

    partes = [
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {largura} {altura}' "
        "width='100%' style='font-family:Arial,Helvetica,sans-serif'>",
        f"<rect width='{largura}' height='{altura}' fill='white'/>",
    ]

    n = max(len(ramos), 1)
    for i, ramo in enumerate(ramos):
        cor = CORES_RAMOS[i % len(CORES_RAMOS)]
        ang = -math.pi / 2 + 2 * math.pi * i / n
        bx = cx + raio_ramo * math.cos(ang)
        by = cy + raio_ramo * math.sin(ang) * (altura / largura) * 1.6
        partes.append(
            f"<line x1='{cx}' y1='{cy}' x2='{bx}' y2='{by}' "
            f"stroke='{cor}' stroke-width='4'/>"
        )

        itens = ramo.get("itens", [])
        m = max(len(itens), 1)
        abertura = min(math.pi / 2.2, 0.5 * m)
        for j, item in enumerate(itens):
            desvio = 0 if m == 1 else -abertura / 2 + abertura * j / (m - 1)
            a2 = ang + desvio
            ix = cx + raio_item * math.cos(a2) * 1.15
            iy = cy + raio_item * math.sin(a2) * (altura / largura) * 1.7
            ix = min(max(ix, 90), largura - 90)
            iy = min(max(iy, 30), altura - 30)
            partes.append(
                f"<line x1='{bx}' y1='{by}' x2='{ix}' y2='{iy}' "
                f"stroke='{cor}' stroke-width='2'/>"
            )
            linhas = quebrar_texto(item, 24)
            h = 18 * len(linhas) + 12
            partes.append(
                f"<rect x='{ix - 84}' y='{iy - h / 2}' width='168' height='{h}' "
                f"rx='8' fill='white' stroke='{cor}' stroke-width='1.5'/>"
            )
            for k, linha in enumerate(linhas):
                ty = iy - h / 2 + 18 + 18 * k
                partes.append(
                    f"<text x='{ix}' y='{ty}' font-size='13' fill='#1f2937' "
                    f"text-anchor='middle'>{html_lib.escape(linha)}</text>"
                )

        linhas_r = quebrar_texto(ramo.get("nome", ""), 18)
        hr = 20 * len(linhas_r) + 14
        partes.append(
            f"<rect x='{bx - 80}' y='{by - hr / 2}' width='160' height='{hr}' "
            f"rx='12' fill='{cor}'/>"
        )
        for k, linha in enumerate(linhas_r):
            ty = by - hr / 2 + 22 + 20 * k
            partes.append(
                f"<text x='{bx}' y='{ty}' font-size='15' font-weight='bold' "
                f"fill='white' text-anchor='middle'>{html_lib.escape(linha)}</text>"
            )

    linhas_c = quebrar_texto(materia, 16)
    hc = 24 * len(linhas_c) + 24
    partes.append(
        f"<rect x='{cx - 100}' y='{cy - hc / 2}' width='200' height='{hc}' "
        "rx='20' fill='#1e3a8a'/>"
    )
    for k, linha in enumerate(linhas_c):
        ty = cy - hc / 2 + 30 + 24 * k
        partes.append(
            f"<text x='{cx}' y='{ty}' font-size='19' font-weight='bold' "
            f"fill='white' text-anchor='middle'>{html_lib.escape(linha)}</text>"
        )

    partes.append("</svg>")
    return "".join(partes), altura


def mostrar_mapa(corpo, altura, titulo):
    pagina = (
        "<html><head><meta charset='utf-8'><title>"
        + html_lib.escape(titulo)
        + "</title><style>@page{size:A4 landscape;margin:10mm}"
        "body{margin:0;padding:12px;font-family:Arial,Helvetica,sans-serif;"
        "background:#f8fafc;color:#1f2937}"
        ".centro{background:#1e3a8a;color:white;font-size:22px;font-weight:700;"
        "text-align:center;padding:18px;border-radius:18px;margin-bottom:16px}"
        ".grade{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}"
        ".ramo{background:white;border:3px solid;border-radius:16px;"
        "overflow:hidden;break-inside:avoid}"
        ".cab{color:white;font-weight:700;font-size:17px;padding:10px 14px;"
        "display:flex;align-items:center;gap:10px}"
        ".re{font-size:30px}"
        ".resumo{margin:10px 14px;font-size:14px;font-style:italic;color:#475569}"
        ".item{display:flex;gap:10px;align-items:flex-start;margin:8px 14px;"
        "padding:8px;background:#f1f5f9;border-radius:10px}"
        ".ie{font-size:24px}"
        ".item b{display:block;font-size:14px}"
        ".item small{display:block;font-size:12px;color:#64748b;margin-top:2px}"
        "@media(max-width:640px){.grade{grid-template-columns:1fr}}"
        ".barra{padding:4px 0 12px 0}"
        "button{background:#2563eb;color:white;border:0;border-radius:8px;"
        "padding:8px 16px;font-weight:600;cursor:pointer}"
        "@media print{.barra{display:none}}</style></head><body>"
        "<div class='barra'><button onclick='window.print()'>"
        "🖨️ Imprimir ou salvar em PDF</button></div>"
        + corpo + "</body></html>"
    )
    components.html(pagina, height=min(int(altura), 1100), scrolling=True)
    return pagina


# ---------------- Banco de questões na nuvem (Supabase) ----------------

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
            {"nome": nome, "banca": resultado["banca"], "resultado": resultado}
        ).execute()
        return resposta.data[0]["id"]
    except Exception:
        return None


def listar_editais():
    resposta = (
        cliente_supabase().table("editais")
        .select("*").order("id", desc=True).execute()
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


# ---------------- Funções da tela ----------------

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
    grupos = {}
    for m in materias:
        grupos.setdefault(m.get("grupo") or "Matérias", []).append(m)
    html = (
        "<table class='matriz'><tr><th>Disciplina</th>"
        "<th class='num'>Questões</th><th class='num'>Pontos</th></tr>"
    )
    for grupo, itens in grupos.items():
        html += (
            f"<tr class='grupo'><td>{grupo}</td>"
            f"<td class='num'>{numero(soma(itens, 'questoes'))}</td>"
            f"<td class='num'>{numero(soma(itens, 'pontos'))}</td></tr>"
        )
        for m in itens:
            html += (
                f"<tr><td>{m['nome']}</td>"
                f"<td class='num'>{numero(m.get('questoes'))}</td>"
                f"<td class='num'>{numero(m.get('pontos'))}</td></tr>"
            )
    html += (
        "<tr class='total'><td>Total da prova</td>"
        f"<td class='num'>{numero(soma(materias, 'questoes'))}</td>"
        f"<td class='num'>{numero(soma(materias, 'pontos'))}</td></tr></table>"
    )
    return html


def limpar_estado_edital():
    for chave in ("resultado", "edital_id", "simulado", "corrigido"):
        st.session_state.pop(chave, None)
    st.session_state["banco"] = []


if "banco" not in st.session_state:
    st.session_state["banco"] = []

aba_edital, aba_provas, aba_simulado, aba_mapa, aba_desempenho = st.tabs(
    ["📄 Edital", "🗂️ Provas anteriores", "📝 Simulado", "🧠 Mapa mental", "📊 Desempenho"]
)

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
        b1, b2 = st.columns(2)
        if b1.button(
            "➕ Novo edital", use_container_width=True,
            type="primary" if modo == "novo" else "secondary",
        ):
            st.session_state["modo_edital"] = "novo"
            st.rerun()
        if b2.button(
            "📂 Editais salvos", use_container_width=True,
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
                texto = extrair_texto(arquivo)
                try:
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
            if col_a.button(f"📂 {e['nome']}", key=f"edital_{e['id']}"):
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
    with aba_provas:
        st.info("Primeiro leia ou abra um edital na aba Edital.")
    with aba_simulado:
        st.info("Primeiro leia ou abra um edital na aba Edital.")
    with aba_mapa:
        st.info("Primeiro leia ou abra um edital na aba Edital.")
    with aba_desempenho:
        st.info("Primeiro leia ou abra um edital na aba Edital.")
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

        st.markdown("### Quantas questões cai de cada disciplina")
        st.markdown(tabela_matriz(materias), unsafe_allow_html=True)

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

    # ---------------- Aba 2: provas ----------------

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
                        texto_prova = extrair_texto(prova)
                        novas = extrair_questoes(
                            texto_prova[:60000], texto_gabaritos[:20000], prova.name,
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

    # ---------------- Aba 3: simulado ----------------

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
                        format_func=lambda n, q=q: q["alternativas"][n],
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
                st.session_state["erradas_ultimo"] = erradas_n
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
                            f"Questão {i + 1}: a certa era " + q["alternativas"][certa]
                        )
                    st.caption(q.get("explicacao", ""))
                    if q.get("comentarios"):
                        for n, texto_alt in enumerate(q["alternativas"]):
                            comentario = (
                                q["comentarios"][n]
                                if n < len(q["comentarios"]) else ""
                            )
                            marca = "✅" if n == certa else "❌"
                            st.markdown(f"{marca} {texto_alt}  \n*{comentario}*")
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
                            except Exception:
                                falhas += 1
                        if falhas:
                            st.warning(
                                f"Não consegui comentar {falhas} questão(ões). "
                                "Clique de novo para tentar outra vez."
                            )
                    st.rerun()

    # ---------------- Aba 4: mapa mental ----------------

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
            pagina_mapa = mostrar_mapa(corpo_mapa, altura_mapa, "Mapa mental - " + materia_mapa)
            st.caption("Mapa feito por IA a partir dos tópicos do edital.")

    # ---------------- Aba 5: desempenho ----------------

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
