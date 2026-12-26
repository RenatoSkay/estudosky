import json

import streamlit as st
from pypdf import PdfReader
from google import genai
from google.genai import types

st.set_page_config(page_title="Estudo para Concursos", page_icon="📚")
st.title("📚 Estudo para Concursos")
st.write("Envie o PDF do edital e escolha o cargo que você vai disputar.")


def extrair_texto(arquivo):
    leitor = PdfReader(arquivo)
    paginas = [pagina.extract_text() or "" for pagina in leitor.pages]
    return "\n".join(paginas)


def analisar_edital(texto):
    cliente = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

    instrucao = (
        "Você receberá o texto de um edital de concurso público. "
        "Identifique a banca organizadora e todos os cargos. "
        "Para cada cargo, liste as matérias cobradas e, dentro de cada matéria, "
        "os tópicos do conteúdo programático. "
        "Responda somente com JSON neste formato: "
        '{"banca": "...", "cargos": [{"nome": "...", "materias": '
        '[{"nome": "...", "topicos": ["..."]}]}]}'
    )

    resposta = cliente.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=instrucao + "\n\n" + texto,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        ),
    )
    return json.loads(resposta.text)


arquivo = st.file_uploader("Edital em PDF", type="pdf")

if arquivo is not None:
    if st.button("Ler edital"):
        with st.spinner("Lendo o edital, pode levar um minuto..."):
            texto = extrair_texto(arquivo)
            st.write("Tamanho do texto extraído:", len(texto), "caracteres")
            try:
                st.session_state["resultado"] = analisar_edital(texto)
            except Exception as erro:
                st.error("Erro completo: " + str(erro))

resultado = st.session_state.get("resultado")

if resultado:
    st.subheader("Banca: " + resultado["banca"])

    nomes_cargos = [cargo["nome"] for cargo in resultado["cargos"]]
    escolhido = st.selectbox("Qual cargo você vai disputar?", nomes_cargos)

    cargo = next(c for c in resultado["cargos"] if c["nome"] == escolhido)
    for materia in cargo["materias"]:
        with st.expander(materia["nome"]):
            for topico in materia["topicos"]:
                st.write("- " + topico)
