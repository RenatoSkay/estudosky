import json
import random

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


def extrair_questoes(texto_prova, texto_gabarito, nome_arquivo):
    instrucao = (
        "Abaixo está o texto de uma prova de concurso e, quando houver, o "
        "texto do gabarito. Extraia as questões de múltipla escolha, copiando "
        "o enunciado e as alternativas fielmente, sem inventar nada. Ignore "
        "questões que dependam de texto, tabela ou imagem que não esteja "
        "completo. Para cada questão informe a matéria provável e o número "
        "da alternativa correta (de 0 para a primeira em diante) se o "
        "gabarito permitir; se não permitir, use null. Responda somente com "
        'JSON neste formato: {"questoes": [{"materia": "...", "enunciado": '
        '"...", "alternativas": ["A) ...", "B) ..."], "correta": 0}]}'
        "\n\nPROVA:\n" + texto_prova
        + "\n\nGABARITO:\n" + (texto_gabarito or "não enviado")
    )
    questoes = pedir_json(instrucao)["questoes"]
    for q in questoes:
        q["origem"] = nome_arquivo
    return questoes


if "banco" not in st.session_state:
    st.session_state["banco"] = []

# ---------------- Passo 1: ler o edital ----------------

st.header("1. Edital")
arquivo = st.file_uploader("Edital em PDF", type="pdf", key="edital")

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

    # ---------------- Passo 2: provas reais ----------------

    st.header("2. Provas anteriores")
    st.write(
        "Procure provas de guarda municipal no site da banca ou em sites "
        "como PCI Concursos e QConcursos, baixe os PDFs e envie aqui. "
        "Se tiver o gabarito, envie junto."
    )
    busca = banca + " guarda municipal prova pdf"
    st.link_button(
        "Buscar no PCI Concursos",
        "https://www.pciconcursos.com.br/provas/",
    )
    st.link_button(
        "Buscar no QConcursos",
        "https://www.qconcursos.com/questoes-de-concursos/provas",
    )
    st.link_button(
        "Buscar no Google",
        "https://www.google.com/search?q=" + busca.replace(" ", "+"),
    )
    provas = st.file_uploader(
        "PDFs de provas", type="pdf", accept_multiple_files=True, key="provas"
    )
    gabaritos = st.file_uploader(
        "PDFs de gabaritos (opcional)", type="pdf",
        accept_multiple_files=True, key="gabaritos",
    )

    if provas and st.button("Extrair questões das provas"):
        texto_gabaritos = "\n".join(extrair_texto(g) for g in gabaritos)
        for prova in provas:
            with st.spinner(f"Lendo {prova.name}..."):
                try:
                    texto_prova = extrair_texto(prova)
                    novas = extrair_questoes(
                        texto_prova[:60000], texto_gabaritos[:20000], prova.name
                    )
                    st.session_state["banco"].extend(novas)
                    st.success(f"{prova.name}: {len(novas)} questões.")
                except Exception as erro:
                    st.error(f"{prova.name}: erro completo: {erro}")

    banco = st.session_state["banco"]
    st.caption(f"Banco de questões desta sessão: {len(banco)} questões.")

    # ---------------- Passo 3: simulado ----------------

    st.header("3. Simulado")
    nomes_materias = [m["nome"] for m in cargo["materias"]]
    materia_escolhida = st.selectbox("Matéria do simulado", nomes_materias)
    quantidade = st.slider("Quantidade de questões", 3, 10, 5)
    materia = next(m for m in cargo["materias"] if m["nome"] == materia_escolhida)

    usar_banco = st.checkbox(
        "Usar questões reais do banco quando houver", value=True
    )

    if st.button("Gerar simulado"):
        with st.spinner("Montando o simulado..."):
            try:
                simulado = []
                if usar_banco:
                    palavras = materia_escolhida.lower().split()
                    candidatas = [
                        q for q in banco
                        if q.get("correta") is not None
                        and any(p in q["materia"].lower() for p in palavras if len(p) > 3)
                    ]
                    random.shuffle(candidatas)
                    for q in candidatas[:quantidade]:
                        q = dict(q)
                        q["explicacao"] = "Questão real, de: " + q["origem"]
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
                st.session_state["simulado"] = simulado
            except Exception as erro:
                st.error("Erro completo: " + str(erro))

    simulado = st.session_state.get("simulado")

    if simulado:
        st.caption(
            "Cada questão mostra a origem. As geradas por IA podem conter erros."
        )
        with st.form("form_simulado"):
            respostas = []
            for i, q in enumerate(simulado):
                st.markdown(
                    f"**Questão {i + 1}** ({q['origem']}). {q['enunciado']}"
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
