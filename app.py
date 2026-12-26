import json

import streamlit as st
from pypdf import PdfReader
from google import genai
from google.genai import types

MODELO = "gemini-3.5-flash-lite"

st.set_page_config(page_title="Estudo para Concursos", page_icon="📚")
st.title("📚 Estudo para Concursos")


@st.cache_resource
def cliente_gemini():
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])


def extrair_texto(arquivo):
    leitor = PdfReader(arquivo)
    paginas = [pagina.extract_text() or "" for pagina in leitor.pages]
    return "\n".join(paginas)


def pedir_json(instrucao):
    resposta = cliente_gemini().models.generate_content(
        model=MODELO,
        contents=instrucao,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        ),
    )
    return json.loads(resposta.text)


def analisar_edital(texto):
    instrucao = (
        "Você receberá o texto de um edital de concurso público. "
        "Identifique a banca organizadora e todos os cargos. "
        "Para cada cargo, liste as matérias cobradas e, dentro de cada matéria, "
        "os tópicos do conteúdo programático. "
        "Responda somente com JSON neste formato: "
        '{"banca": "...", "cargos": [{"nome": "...", "materias": '
        '[{"nome": "...", "topicos": ["..."]}]}]}'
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


# ---------------- Passo 1: ler o edital ----------------

st.write("Envie o PDF do edital e escolha o cargo que você vai disputar.")
arquivo = st.file_uploader("Edital em PDF", type="pdf")

if arquivo is not None:
    if st.button("Ler edital"):
        with st.spinner("Lendo o edital, pode levar um minuto..."):
            texto = extrair_texto(arquivo)
            try:
                st.session_state["resultado"] = analisar_edital(texto)
                st.session_state.pop("simulado", None)
            except Exception as erro:
                st.error("Erro completo: " + str(erro))

resultado = st.session_state.get("resultado")

if resultado:
    banca = resultado["banca"]
    st.subheader("Banca: " + banca)

    nomes_cargos = [cargo["nome"] for cargo in resultado["cargos"]]
    escolhido = st.selectbox("Qual cargo você vai disputar?", nomes_cargos)
    cargo = next(c for c in resultado["cargos"] if c["nome"] == escolhido)

    st.markdown("### Matérias e tópicos")
    for materia in cargo["materias"]:
        with st.expander(materia["nome"]):
            for topico in materia["topicos"]:
                st.write("- " + topico)

    # ---------------- Passo 2: simulado ----------------

    st.markdown("### Simulado")
    st.caption(
        "As questões são criadas por IA no estilo da banca. "
        "Não são questões reais de provas anteriores e podem conter erros."
    )

    nomes_materias = [m["nome"] for m in cargo["materias"]]
    materia_escolhida = st.selectbox("Matéria do simulado", nomes_materias)
    quantidade = st.slider("Quantidade de questões", 3, 10, 5)
    materia = next(m for m in cargo["materias"] if m["nome"] == materia_escolhida)

    if st.button("Gerar simulado"):
        with st.spinner("Criando as questões..."):
            try:
                st.session_state["simulado"] = gerar_simulado(
                    banca, escolhido, materia_escolhida,
                    materia["topicos"], quantidade,
                )
            except Exception as erro:
                st.error("Erro completo: " + str(erro))

    simulado = st.session_state.get("simulado")

    if simulado:
        with st.form("form_simulado"):
            respostas = []
            for i, q in enumerate(simulado):
                st.markdown(f"**Questão {i + 1}.** {q['enunciado']}")
                escolha = st.radio(
                    "Alternativas",
                    range(len(q["alternativas"])),
                    format_func=lambda n, q=q: q["alternativas"][n],
                    index=None,
                    key=f"questao_{i}",
                    label_visibility="collapsed",
                )
                respostas.append(escolha)
            corrigir = st.form_submit_button("Corrigir simulado")

        if corrigir:
            acertos = 0
            for i, q in enumerate(simulado):
                certa = q["correta"]
                if respostas[i] == certa:
                    acertos += 1
                    st.success(f"Questão {i + 1}: acertou.")
                else:
                    st.error(
                        f"Questão {i + 1}: a certa era "
                        + q["alternativas"][certa]
                    )
                st.caption(q["explicacao"])
            st.subheader(f"Resultado: {acertos} de {len(simulado)}")
