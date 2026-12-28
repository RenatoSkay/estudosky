import json
import time
from urllib.parse import quote_plus

import random
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from supabase import create_client

MODELOS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
BLOCO, SOBRA = 50000, 4000

st.set_page_config(page_title="Estudo para Concursos", page_icon="📚")
st.title("📚 Estudo para Concursos")
st.caption("Envie o edital, estude as matérias e faça simulados.")


@st.cache_resource
def cliente_gemini():
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])


@st.cache_resource
def cliente_supabase():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


# Senha opcional: defina SENHA_APP nos Secrets para restringir o acesso
if "SENHA_APP" in st.secrets:
    if st.text_input("Senha", type="password") != st.secrets["SENHA_APP"]:
        st.stop()


# ---------- Banco na nuvem ----------
def carregar_banco():
    questoes, inicio = [], 0
    while True:
        parte = (cliente_supabase().table("questoes").select("*")
                 .order("id").range(inicio, inicio + 999).execute().data)
        questoes += parte
        if len(parte) < 1000:
            return questoes
        inicio += 1000


def salvar_questoes(novas, existentes):
    vistos = {q["enunciado"].strip() for q in existentes}
    linhas = []
    for q in novas:
        if q["enunciado"].strip() not in vistos:
            vistos.add(q["enunciado"].strip())
            linhas.append(q)
    if linhas:
        cliente_supabase().table("questoes").insert(linhas).execute()
    return len(linhas)


# ---------- PDF e IA ----------
def extrair_texto(arquivo):
    arquivo.seek(0)
    texto = "\n".join(p.extract_text() or "" for p in PdfReader(arquivo).pages)
    if not texto.strip():
        raise ValueError("o PDF não tem texto (provavelmente é escaneado).")
    return texto


def pedir_json(instrucao):
    ultimo_erro = None
    for modelo in MODELOS:
        for tentativa in range(3):
            try:
                resposta = cliente_gemini().models.generate_content(
                    model=modelo,
                    contents=instrucao,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"),
                )
                return json.loads(resposta.text)
            except Exception as erro:
                ultimo_erro = erro
                if any(c in str(erro) for c in ("503", "429", "UNAVAILABLE")):
                    time.sleep(3 * (tentativa + 1))
                    continue
                break  # tenta o próximo modelo
    raise ultimo_erro


def analisar_edital(texto):
    return pedir_json(
        "Este é o edital de um concurso. Identifique a banca e todos os cargos. "
        "Para cada cargo, liste as matérias da prova objetiva, com grupo, número "
        "de questões, pontos e tópicos, além da nota mínima. Copie os números do "
        "edital e use null quando não houver. Responda somente com JSON: "
        '{"banca": "...", "cargos": [{"nome": "...", "nota_minima": null, '
        '"materias": [{"nome": "...", "grupo": "...", "questoes": null, '
        '"pontos": null, "topicos": ["..."]}]}]}\n\n' + texto)


def indice_correto(valor, total):
    letra = str(valor or "").strip().upper()[:1]
    indice = "ABCDEF".find(letra) if letra else -1
    return indice if 0 <= indice < total else None


def extrair_questoes(prova, gabarito, nome, materias):
    questoes = {}
    for inicio in range(0, len(prova), BLOCO - SOBRA):
        resposta = pedir_json(
            "Extraia as questões de múltipla escolha deste trecho de prova, "
            "copiando fielmente, sem inventar. Ignore questões incompletas ou que "
            "dependam de texto, tabela ou imagem ausente. Em materia, use um "
            f"destes nomes quando corresponder: {json.dumps(materias, ensure_ascii=False)}; "
            'caso contrário, "Outra". Em correta, a letra do gabarito (A a F) ou '
            "null; não adivinhe. Se o gabarito tiver vários cargos ou tipos, use "
            "só o que corresponder a esta prova; na dúvida, null. Responda "
            'somente com JSON: {"banca": "...", "questoes": [{"numero": 1, '
            '"materia": "...", "enunciado": "...", "alternativas": ["A) ..."], '
            '"correta": "A"}]}'
            f"\n\nARQUIVO: {nome}\nPROVA:\n{prova[inicio:inicio + BLOCO]}"
            f"\n\nGABARITO:\n{gabarito or 'não enviado'}")
        for q in resposta["questoes"]:
            alternativas = q.get("alternativas") or []
            if not q.get("enunciado") or len(alternativas) < 2:
                continue
            chave = q.get("numero") or q["enunciado"]
            questoes[chave] = {
                "materia": q.get("materia") or "Outra",
                "banca": resposta.get("banca") or "não identificada",
                "origem": nome,
                "enunciado": q["enunciado"],
                "alternativas": alternativas,
                "correta": indice_correto(q.get("correta"), len(alternativas)),
            }
        if inicio + BLOCO >= len(prova):
            break
    return list(questoes.values())


def gerar_simulado(banca, cargo, materia, topicos, quantidade):
    questoes = pedir_json(
        f"Crie {quantidade} questões de concurso no estilo da banca {banca}, "
        f"cargo {cargo}, matéria {materia}, com 5 alternativas e uma só correta. "
        "Não invente leis nem artigos. Tópicos: " + "; ".join(topicos) +
        '. Responda somente com JSON: {"questoes": [{"enunciado": "...", '
        '"alternativas": ["A) ...", "B) ...", "C) ...", "D) ...", "E) ..."], '
        '"correta": 0, "explicacao": "..."}]} (correta vai de 0 a 4).')["questoes"]
    return [dict(q, origem="Gerada por IA") for q in questoes
            if q.get("correta") in range(len(q.get("alternativas", [])))]


def comentar_questao(q):
    return pedir_json(
        "Comente cada alternativa em até 15 palavras, explicando por que está "
        "certa ou errada. Não invente leis. Responda somente com JSON: "
        '{"comentarios": ["..."]}, na mesma ordem.\n'
        f"{q['enunciado']}\n" + "\n".join(q["alternativas"]) +
        f"\nCorreta: {q['alternativas'][q['correta']]}")["comentarios"]


try:
    banco = carregar_banco()
except Exception as erro:
    st.error(f"Não consegui acessar o Supabase: {erro}")
    st.stop()

aba_edital, aba_provas, aba_simulado = st.tabs(
    ["📄 Edital", "🗂️ Provas anteriores", "📝 Simulado"])

with aba_edital:
    arquivo = st.file_uploader("Edital em PDF", type="pdf")
    if arquivo and st.button("Ler edital", type="primary"):
        with st.spinner("Lendo o edital..."):
            try:
                st.session_state["edital"] = analisar_edital(extrair_texto(arquivo))
                st.session_state.pop("simulado", None)
            except Exception as erro:
                st.error(f"Erro: {erro}")

edital = st.session_state.get("edital")
if not edital:
    for aba in (aba_provas, aba_simulado):
        aba.info("Primeiro leia um edital na aba Edital.")
    st.stop()

with aba_edital:
    st.subheader(f"Banca: {edital['banca']}")
    nome_cargo = st.selectbox("Qual cargo você vai disputar?",
                              [c["nome"] for c in edital["cargos"]])
    cargo = next(c for c in edital["cargos"] if c["nome"] == nome_cargo)
    materias = cargo["materias"]
    st.metric("Nota mínima", cargo.get("nota_minima") or "-")
    st.table([{"Grupo": m.get("grupo") or "-", "Disciplina": m["nome"],
               "Questões": str(m.get("questoes") or "-"),
               "Pontos": str(m.get("pontos") or "-")} for m in materias])
    for m in materias:
        with st.expander(f"{m['nome']} ({len(m['topicos'])} tópicos)"):
            for topico in m["topicos"]:
                st.write("- " + topico)

nomes = [m["nome"] for m in materias]

with aba_provas:
    busca = f"{edital['banca']} {nome_cargo} prova pdf"
    st.link_button("Procurar provas no Google",
                   "https://www.google.com/search?q=" + quote_plus(busca))
    st.link_button("PCI Concursos", "https://www.pciconcursos.com.br/provas/")
    provas = st.file_uploader("PDFs de provas", type="pdf",
                              accept_multiple_files=True)
    gabaritos = st.file_uploader("PDFs de gabaritos (opcional)", type="pdf",
                                 accept_multiple_files=True)
    opcoes = [None] + list(range(len(gabaritos)))
    pares = [st.selectbox(
        f"Gabarito de {p.name}", opcoes, key=f"gab_{p.file_id}",
        format_func=lambda i: "Sem gabarito" if i is None else gabaritos[i].name)
        for p in provas]
    if provas and st.button("Extrair questões", type="primary"):
        for prova, par in zip(provas, pares):
            with st.spinner(f"Lendo {prova.name}..."):
                try:
                    gabarito = "" if par is None else extrair_texto(gabaritos[par])
                    novas = extrair_questoes(extrair_texto(prova), gabarito,
                                             prova.name, nomes)
                    salvas = salvar_questoes(novas, banco)
                    banco = carregar_banco()
                    st.success(f"{prova.name}: {salvas} questões novas salvas.")
                except Exception as erro:
                    st.error(f"{prova.name}: {erro}")
    st.metric("Questões no banco", len(banco))
    st.metric("Com gabarito", sum(q["correta"] is not None for q in banco))
    with st.expander("Ver questões"):
        for q in banco:
            st.caption(f"{q['materia']} · {q['origem']}")
            st.write(q["enunciado"])
    if st.checkbox("Quero apagar TODAS as questões salvas"):
        if st.button("Apagar banco"):
            cliente_supabase().table("questoes").delete().gt("id", 0).execute()
            st.rerun()

with aba_simulado:
    nome_materia = st.selectbox("Matéria do simulado", nomes)
    materia = next(m for m in materias if m["nome"] == nome_materia)
    outras = st.multiselect(
        "Incluir também questões reais marcadas como",
        sorted({q["materia"] for q in banco} - {nome_materia}))
    quantidade = st.slider("Quantidade de questões", 3, 10, 5)
    usar_banco = st.checkbox("Usar questões reais do banco", value=True)

    if st.button("Gerar simulado", type="primary"):
        with st.spinner("Montando o simulado..."):
            try:
                aceitas = {nome_materia, *outras}
                reais = [q for q in banco if usar_banco
                         and q["correta"] is not None and q["materia"] in aceitas]
                simulado = [dict(q, origem=f"Questão real · {q['banca']}")
                            for q in random.sample(reais, min(quantidade, len(reais)))]
                if len(simulado) < quantidade:
                    simulado += gerar_simulado(
                        edital["banca"], nome_cargo, nome_materia,
                        materia["topicos"], quantidade - len(simulado))
                st.session_state.update(simulado=simulado, respostas=None,
                                        rodada=time.time())
            except Exception as erro:
                st.error(f"Erro: {erro}")

    simulado = st.session_state.get("simulado")
    if simulado:
        rodada = st.session_state["rodada"]
        st.caption("Questões geradas por IA podem conter erros.")
        with st.form(f"form_{rodada}"):
            marcadas = []
            for i, q in enumerate(simulado):
                st.markdown(f"**Questão {i + 1}** · {q['origem']}")
                st.write(q["enunciado"])
                marcadas.append(st.radio(
                    "Alternativas", range(len(q["alternativas"])), index=None,
                    format_func=lambda n, q=q: q["alternativas"][n],
                    key=f"q_{rodada}_{i}", label_visibility="collapsed"))
            if st.form_submit_button("Corrigir simulado", type="primary"):
                st.session_state["respostas"] = marcadas

        respostas = st.session_state.get("respostas")
        if respostas:
            acertos = 0
            for i, (q, marcada) in enumerate(zip(simulado, respostas)):
                if marcada == q["correta"]:
                    acertos += 1
                    st.success(f"Questão {i + 1}: acertou.")
                else:
                    st.error(f"Questão {i + 1}: a certa era "
                             + q["alternativas"][q["correta"]])
                if q.get("explicacao"):
                    st.caption(q["explicacao"])
                if st.button("Comentar as alternativas", key=f"c_{rodada}_{i}"):
                    try:
                        q["comentarios"] = comentar_questao(q)
                    except Exception as erro:
                        st.error(f"Erro: {erro}")
                for n, texto in enumerate(q.get("comentarios", [])[:len(q["alternativas"])]):
                    marca = "✅" if n == q["correta"] else "❌"
                    st.write(f"{marca} {q['alternativas'][n]} — {texto}")
            st.metric("Resultado", f"{acertos} de {len(simulado)}")
