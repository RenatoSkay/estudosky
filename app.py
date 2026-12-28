from __future__ import annotations

import random
import streamlit as st

from services.config import setting, validate_settings
from services.pdf_service import extract_pdf_text, PDFValidationError
from services.ai_service import (
    analyze_notice,
    generate_quiz,
    generate_mind_map,
    extract_exam_questions,
)
from database import supabase_client as db


# ============================================================
# CONFIGURAÇÕES E VISUAL
# ============================================================

st.set_page_config(
    page_title="Estuda Concurso",
    page_icon="📚",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container {
        max-width: 1180px;
        padding-top: 1.5rem;
    }
    .hero {
        padding: 1.4rem 1.6rem;
        border-radius: 16px;
        background: linear-gradient(120deg,#172554,#2563eb);
        color: #fff;
        margin-bottom: 1rem;
    }
    .hero h1 {
        color: #fff;
        margin: 0;
    }
    .hero p {
        margin: .35rem 0 0;
        opacity: .9;
    }
    .small-muted {
        color: #64748b;
        font-size: .9rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
        <h1>📚 Estuda Concurso</h1>
        <p>Seu edital organizado, seu estudo direcionado.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# LOGIN, CADASTRO E RECUPERAÇÃO DE SENHA
# ============================================================

def login_screen():
    st.subheader("Acesse sua conta")

    login_tab, register_tab = st.tabs(
        ["Entrar", "Criar conta"]
    )

    # --------------------------------------------------------
    # LOGIN
    # --------------------------------------------------------

    with login_tab:

        with st.form("login_form"):

            email = st.text_input(
                "E-mail",
                key="login_email",
            )

            password = st.text_input(
                "Senha",
                type="password",
                key="login_password",
            )

            submitted = st.form_submit_button(
                "Entrar",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            try:
                response = db.sign_in(
                    email.strip(),
                    password,
                )

                if not getattr(response, "user", None):
                    st.error(
                        "Não foi possível autenticar. "
                        "Confira seus dados."
                    )
                else:
                    st.session_state["auth_user"] = response.user
                    st.rerun()

            except Exception as exc:
                st.error(f"Falha no login: {exc}")

        # ----------------------------------------------------
        # RECUPERAÇÃO DE SENHA
        # ----------------------------------------------------

        with st.expander("Esqueci minha senha"):

            st.write(
                "Informe o e-mail cadastrado para receber "
                "o link de recuperação."
            )

            recovery_email = st.text_input(
                "E-mail da sua conta",
                key="recovery_email",
            )

            if st.button(
                "Enviar link de recuperação",
                use_container_width=True,
            ):

                if not recovery_email.strip():

                    st.warning(
                        "Informe seu endereço de e-mail."
                    )

                else:

                    try:
                        db.client().auth.reset_password_for_email(
                            recovery_email.strip()
                        )

                        st.success(
                            "Se o endereço estiver cadastrado, "
                            "você receberá um e-mail com as "
                            "instruções para redefinir sua senha."
                        )

                    except Exception:

                        st.error(
                            "Não foi possível solicitar a recuperação "
                            "agora. Confira a configuração de e-mail "
                            "do Supabase e tente novamente."
                        )

    # --------------------------------------------------------
    # CADASTRO
    # --------------------------------------------------------

    with register_tab:

        with st.form("register_form"):

            new_email = st.text_input(
                "E-mail",
                key="register_email",
            )

            new_password = st.text_input(
                "Senha (mínimo de 8 caracteres)",
                type="password",
                key="register_password",
            )

            confirm = st.text_input(
                "Repita a senha",
                type="password",
            )

            submitted = st.form_submit_button(
                "Criar minha conta",
                type="primary",
                use_container_width=True,
            )

        if submitted:

            if len(new_password) < 8:

                st.error(
                    "Use uma senha com pelo menos 8 caracteres."
                )

            elif new_password != confirm:

                st.error(
                    "As senhas não coincidem."
                )

            else:

                try:
                    response = db.sign_up(
                        new_email.strip(),
                        new_password,
                    )

                    if (
                        getattr(response, "session", None)
                        and getattr(response, "user", None)
                    ):

                        st.session_state["auth_user"] = response.user

                        st.success("Conta criada!")

                        st.rerun()

                    else:

                        st.success(
                            "Cadastro recebido. Verifique seu e-mail "
                            "para confirmar a conta e depois faça login."
                        )

                except Exception as exc:

                    st.error(
                        f"Não foi possível criar a conta: {exc}"
                    )



# ============================================================
# TELA PARA CADASTRAR A NOVA SENHA
# ============================================================

def password_recovery_screen():
    st.subheader("🔐 Criar nova senha")

    st.write(
        "O link de recuperação foi validado. "
        "Cadastre sua nova senha abaixo."
    )

    with st.form("password_recovery_form"):
        new_password = st.text_input(
            "Nova senha",
            type="password",
            help="Use pelo menos 8 caracteres.",
        )

        confirm_password = st.text_input(
            "Confirme a nova senha",
            type="password",
        )

        submitted = st.form_submit_button(
            "Salvar nova senha",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if len(new_password) < 8:
            st.error("A senha precisa ter pelo menos 8 caracteres.")

        elif new_password != confirm_password:
            st.error("As senhas não coincidem.")

        else:
            try:
                # O verify_otp realizado anteriormente criou a sessão
                # temporária de recuperação no cliente Supabase.
                db.client().auth.update_user({
                    "password": new_password
                })

                # Encerra a sessão de recuperação após a troca.
                try:
                    db.sign_out()
                except Exception:
                    pass

                for key in (
                    "auth_user",
                    "password_recovery_verified",
                    "password_recovery_error",
                    "_supabase_client",
                ):
                    st.session_state.pop(key, None)

                st.session_state["password_updated"] = True
                st.query_params.clear()
                st.rerun()

            except Exception as exc:
                st.error(
                    "Não foi possível atualizar a senha. "
                    "O link pode ter expirado. Solicite outro e-mail "
                    "de recuperação. Detalhe: " + str(exc)
                )


# ============================================================
# VERIFICAÇÃO DAS CONFIGURAÇÕES
# ============================================================

missing = validate_settings(require_db=True)

if missing:

    st.error(
        "Configure os Secrets antes de iniciar: "
        + ", ".join(missing)
    )

    st.stop()


# ============================================================
# PROCESSAR LINK DE RECUPERAÇÃO DE SENHA
# ============================================================

# O modelo de e-mail do Supabase deve enviar o token_hash e
# type=recovery na query string do endereço do Streamlit.
recovery_type = st.query_params.get("type")
recovery_token = st.query_params.get("token_hash")

if recovery_type == "recovery" and recovery_token:
    try:
        db.client().auth.verify_otp({
            "token_hash": recovery_token,
            "type": "recovery",
        })

        st.session_state["password_recovery_verified"] = True
        st.query_params.clear()
        st.rerun()

    except Exception:
        st.session_state["password_recovery_error"] = True
        st.query_params.clear()
        st.rerun()


# Mostra uma mensagem de sucesso após o usuário salvar a nova senha.
if st.session_state.pop("password_updated", False):
    st.success(
        "Senha alterada com sucesso! Entre na sua conta usando a nova senha."
    )


# Se o token for inválido ou tiver expirado, não exibe a tela de login
# como se nada tivesse acontecido.
if st.session_state.pop("password_recovery_error", False):
    st.error(
        "Este link de recuperação é inválido, já foi utilizado ou expirou. "
        "Volte à tela de login e solicite um novo link."
    )


# Enquanto estiver na etapa de recuperação, exibe somente o formulário
# de criação da nova senha.
if st.session_state.get("password_recovery_verified"):
    password_recovery_screen()
    st.stop()


# ============================================================
# AUTENTICAÇÃO DO USUÁRIO
# ============================================================

user = db.restore_session()

if not user:

    login_screen()

    st.stop()


user_id = user.id


# ============================================================
# MENU LATERAL
# ============================================================

with st.sidebar:

    st.write("**Conta conectada**")

    st.caption(
        getattr(user, "email", "Usuário")
    )

    if st.button(
        "Sair",
        use_container_width=True,
    ):

        try:
            db.sign_out()

        finally:

            st.session_state.pop(
                "auth_user",
                None,
            )

            st.session_state.pop(
                "_supabase_client",
                None,
            )

            for key in (
                "active_notice",
                "active_notice_id",
                "quiz",
                "quiz_result",
                "mindmap",
            ):

                st.session_state.pop(
                    key,
                    None,
                )

            st.rerun()


# ============================================================
# CARREGAR EDITAIS DO USUÁRIO
# ============================================================

try:

    saved_notices = db.list_notices()

except Exception as exc:

    st.error(
        "Não consegui carregar seus editais. "
        "Verifique a migração de segurança do Supabase: "
        f"{exc}"
    )

    st.stop()


# ============================================================
# ABAS PRINCIPAIS
# ============================================================

notice_tab, exam_tab, quiz_tab, map_tab, progress_tab = st.tabs(
    [
        "📄 Editais",
        "🗂️ Provas",
        "📝 Simulados",
        "🧠 Mapas mentais",
        "📊 Desempenho",
    ]
)


# ============================================================
# ABA EDITAIS
# ============================================================

with notice_tab:

    st.subheader("Adicionar edital")

    uploaded = st.file_uploader(
        "Envie o edital em PDF",
        type=["pdf"],
        key="notice_pdf",
    )

    if uploaded and st.button(
        "Analisar edital",
        type="primary",
    ):

        missing_ai = validate_settings(
            require_ai=True
        )

        if missing_ai:

            st.error(
                "Configure GEMINI_API_KEY nos Secrets."
            )

        else:

            with st.spinner(
                "Lendo o PDF e identificando cargos e disciplinas..."
            ):

                try:

                    text, warnings = extract_pdf_text(
                        uploaded
                    )

                    for warning in warnings[:8]:
                        st.warning(warning)

                    analysis = analyze_notice(text)

                    notice_id = db.save_notice(
                        user_id,
                        analysis,
                    )

                    st.session_state["active_notice"] = analysis

                    st.session_state["active_notice_id"] = notice_id

                    st.session_state["quiz"] = []

                    st.session_state.pop(
                        "quiz_result",
                        None,
                    )

                    st.success(
                        "Edital analisado e salvo na sua conta."
                    )

                except (
                    PDFValidationError,
                    ValueError,
                    RuntimeError,
                ) as exc:

                    st.error(str(exc))

                except Exception as exc:

                    st.error(
                        f"Erro ao processar o edital: {exc}"
                    )

    # --------------------------------------------------------
    # EDITAIS SALVOS
    # --------------------------------------------------------

    if saved_notices:

        st.divider()

        st.subheader("Meus editais")

        options = {
            f"{item.get('nome') or 'Edital'} (#{item['id']})": item
            for item in saved_notices
        }

        labels = list(options)

        selected_label = st.selectbox(
            "Selecione um edital",
            labels,
            key="notice_selector",
        )

        selected = options[selected_label]

        if st.button("Abrir edital selecionado"):

            st.session_state["active_notice"] = selected[
                "resultado"
            ]

            st.session_state["active_notice_id"] = selected[
                "id"
            ]

            st.session_state["quiz"] = []

            st.session_state.pop(
                "quiz_result",
                None,
            )

            st.rerun()

    # --------------------------------------------------------
    # EXIBIÇÃO DO EDITAL ATIVO
    # --------------------------------------------------------

    active = st.session_state.get(
        "active_notice"
    )

    if active:

        st.divider()

        st.subheader(
            f"{active.get('banca', 'Banca não identificada')}"
        )

        roles = active.get(
            "cargos",
            [],
        )

        role_names = [
            r.get("nome", "Cargo")
            for r in roles
        ]

        if role_names:

            role_name = st.selectbox(
                "Cargo",
                role_names,
                key="active_role",
            )

            role = next(
                r for r in roles
                if r.get("nome") == role_name
            )

            subjects = role.get(
                "materias",
                [],
            )

            st.caption(
                f"{len(subjects)} disciplinas identificadas"
            )

            for subject in subjects:

                with st.expander(
                    f"{subject.get('nome', 'Matéria')} · "
                    f"{len(subject.get('topicos', []))} tópicos"
                ):

                    st.write(
                        "**Grupo:**",
                        subject.get("grupo") or "Não informado",
                    )

                    st.write(
                        "**Questões:**",
                        subject.get("questoes")
                        if subject.get("questoes") is not None
                        else "Não informado",
                    )

                    st.write(
                        "**Pontos:**",
                        subject.get("pontos")
                        if subject.get("pontos") is not None
                        else "Não informado",
                    )

                    for topic in subject.get(
                        "topicos",
                        [],
                    ):

                        st.write(
                            f"• {topic}"
                        )


# ============================================================
# ABA PROVAS
# ============================================================

with exam_tab:

    active = st.session_state.get(
        "active_notice"
    )

    notice_id = st.session_state.get(
        "active_notice_id"
    )

    if not active or not notice_id:

        st.info(
            "Abra um edital salvo para adicionar provas ao banco de questões."
        )

    else:

        st.subheader("Adicionar prova anterior")

        roles = active.get(
            "cargos",
            [],
        )

        role_names = [
            r.get("nome", "Cargo")
            for r in roles
        ]

        if role_names:

            role_name = st.selectbox(
                "Cargo relacionado à prova",
                role_names,
                key="exam_role",
            )

            role = next(
                r for r in roles
                if r.get("nome") == role_name
            )

            subjects = [
                s.get("nome")
                for s in role.get("materias", [])
                if s.get("nome")
            ]

            proof_file = st.file_uploader(
                "PDF da prova",
                type=["pdf"],
                key="proof_pdf",
            )

            key_file = st.file_uploader(
                "PDF do gabarito correspondente (opcional)",
                type=["pdf"],
                key="answer_pdf",
            )

            if proof_file and st.button(
                "Extrair questões",
                type="primary",
            ):

                try:

                    proof_text, proof_warnings = extract_pdf_text(
                        proof_file
                    )

                    key_text = ""

                    if key_file:

                        key_text, key_warnings = extract_pdf_text(
                            key_file
                        )

                        for warning in key_warnings[:4]:

                            st.warning(
                                "Gabarito: " + warning
                            )

                    for warning in proof_warnings[:4]:

                        st.warning(
                            "Prova: " + warning
                        )

                    with st.spinner(
                        "Extraindo questões e conferindo a estrutura..."
                    ):

                        extracted = extract_exam_questions(
                            proof_text,
                            key_text,
                            proof_file.name,
                            subjects,
                        )

                        db.save_questions(
                            user_id,
                            notice_id,
                            extracted,
                        )

                    st.success(
                        f"{len(extracted)} questões extraídas e salvas no seu banco."
                    )

                    with_gabarito = sum(
                        q.get("correta") is not None
                        for q in extracted
                    )

                    st.info(
                        f"{with_gabarito} questões vieram com alternativa indicada. "
                        "Confira o gabarito antes de usar em simulados."
                    )

                except Exception as exc:

                    st.error(
                        f"Não foi possível extrair as questões: {exc}"
                    )

        # ----------------------------------------------------
        # QUESTÕES SALVAS
        # ----------------------------------------------------

        try:

            saved_questions = db.list_questions(
                notice_id
            )

            st.metric(
                "Questões armazenadas neste edital",
                len(saved_questions),
            )

            if saved_questions:

                st.caption(
                    "O gabarito extraído por IA deve ser conferido com o documento oficial."
                )

                with st.expander(
                    "Visualizar questões do banco"
                ):

                    for index, q in enumerate(
                        saved_questions,
                        start=1,
                    ):

                        st.markdown(
                            f"**{index}. "
                            f"{q.get('materia') or 'Matéria não identificada'}** · "
                            f"{'Com resposta indicada' if q.get('correta') is not None else 'Sem resposta indicada'}"
                        )

                        st.write(
                            q.get("enunciado", "")
                        )

        except Exception as exc:

            st.warning(
                f"Não foi possível carregar o banco de questões: {exc}"
            )


# ============================================================
# ABA SIMULADOS
# ============================================================

with quiz_tab:

    active = st.session_state.get(
        "active_notice"
    )

    if not active:

        st.info(
            "Analise ou abra um edital na aba Editais primeiro."
        )

    else:

        roles = active.get(
            "cargos",
            [],
        )

        role_names = [
            r.get("nome", "Cargo")
            for r in roles
        ]

        if role_names:

            role_name = st.selectbox(
                "Cargo do simulado",
                role_names,
                key="quiz_role",
            )

            role = next(
                r for r in roles
                if r.get("nome") == role_name
            )

            subjects = role.get(
                "materias",
                [],
            )

            subject_names = [
                s.get("nome", "Matéria")
                for s in subjects
            ]

            if subject_names:

                subject_name = st.selectbox(
                    "Disciplina",
                    subject_names,
                    key="quiz_subject",
                )

                subject = next(
                    s for s in subjects
                    if s.get("nome") == subject_name
                )

                amount = st.slider(
                    "Quantidade de questões",
                    3,
                    10,
                    5,
                )

                if st.button(
                    "Gerar simulado",
                    type="primary",
                ):

                    with st.spinner(
                        "Criando questões..."
                    ):

                        try:

                            real_questions = []

                            notice_id = st.session_state.get(
                                "active_notice_id"
                            )

                            if notice_id:

                                real_questions = [
                                    q
                                    for q in db.list_questions(notice_id)
                                    if q.get("materia", "").strip().lower()
                                    == subject_name.strip().lower()
                                    and isinstance(q.get("correta"), int)
                                ]

                            random.shuffle(
                                real_questions
                            )

                            selected_real = real_questions[
                                :amount
                            ]

                            for q in selected_real:

                                q["origem"] = (
                                    "Questão extraída de prova — conferir fonte"
                                )

                            remaining = amount - len(
                                selected_real
                            )

                            generated = (
                                generate_quiz(
                                    active.get(
                                        "banca",
                                        "Banca não identificada",
                                    ),
                                    role_name,
                                    subject_name,
                                    subject.get("topicos", []),
                                    remaining,
                                )
                                if remaining
                                else []
                            )

                            quiz = (
                                selected_real + generated
                            )

                            st.session_state["quiz"] = quiz

                            st.session_state["quiz_meta"] = {
                                "role": role_name,
                                "subject": subject_name,
                            }

                            st.session_state.pop(
                                "quiz_result",
                                None,
                            )

                        except Exception as exc:

                            st.error(
                                f"Não foi possível gerar o simulado: {exc}"
                            )

        # ----------------------------------------------------
        # RESPONDER SIMULADO
        # ----------------------------------------------------

        quiz = st.session_state.get(
            "quiz",
            [],
        )

        if quiz:

            st.caption(
                "Questões geradas por IA. Confira o conteúdo e o gabarito "
                "antes de usar como referência definitiva."
            )

            with st.form("answer_quiz"):

                answers = []

                for index, question in enumerate(quiz):

                    st.markdown(
                        f"**Questão {index + 1}.** "
                        f"{question['enunciado']}"
                    )

                    choices = question[
                        "alternativas"
                    ]

                    answer = st.radio(
                        "Alternativas",
                        range(len(choices)),
                        format_func=lambda i, c=choices: c[i],
                        index=None,
                        key=f"answer_{index}",
                        label_visibility="collapsed",
                    )

                    answers.append(answer)

                submitted = st.form_submit_button(
                    "Corrigir simulado",
                    type="primary",
                )

            if submitted:

                wrong = []
                correct = 0

                for q, answer in zip(
                    quiz,
                    answers,
                ):

                    if answer == q["correta"]:

                        correct += 1

                    else:

                        wrong.append(
                            {
                                "enunciado": q["enunciado"],
                                "alternativas": q["alternativas"],
                                "correta": q["correta"],
                                "marcada": answer,
                            }
                        )

                st.session_state["quiz_result"] = {
                    "correct": correct,
                    "wrong": wrong,
                    "answers": answers,
                }

                meta = st.session_state.get(
                    "quiz_meta",
                    {},
                )

                try:

                    db.save_result(
                        user_id,
                        st.session_state["active_notice_id"],
                        meta.get("subject", "Não informada"),
                        len(quiz),
                        correct,
                        wrong,
                    )

                except Exception as exc:

                    st.warning(
                        f"Resultado calculado, mas não salvo: {exc}"
                    )

            # ------------------------------------------------
            # RESULTADO DO SIMULADO
            # ------------------------------------------------

            result = st.session_state.get(
                "quiz_result"
            )

            if result:

                st.metric(
                    "Seu resultado",
                    f"{result['correct']} de {len(quiz)}",
                    f"{result['correct'] / len(quiz) * 100:.0f}% de aproveitamento",
                )

                for index, (q, answer) in enumerate(
                    zip(
                        quiz,
                        result["answers"],
                    )
                ):

                    right = q["correta"]

                    if answer == right:

                        st.success(
                            f"Questão {index + 1}: correta"
                        )

                    else:

                        st.error(
                            f"Questão {index + 1}: resposta correta — "
                            f"{q['alternativas'][right]}"
                        )

                    st.caption(
                        q.get(
                            "explicacao",
                            "Sem explicação adicional.",
                        )
                    )


# ============================================================
# ABA MAPAS MENTAIS
# ============================================================

with map_tab:

    active = st.session_state.get(
        "active_notice"
    )

    if not active:

        st.info(
            "Analise ou abra um edital primeiro."
        )

    else:

        roles = active.get(
            "cargos",
            [],
        )

        role_names = [
            r.get("nome", "Cargo")
            for r in roles
        ]

        if role_names:

            role_name = st.selectbox(
                "Cargo",
                role_names,
                key="map_role",
            )

            role = next(
                r for r in roles
                if r.get("nome") == role_name
            )

            subjects = role.get(
                "materias",
                [],
            )

            names = [
                s.get("nome", "Matéria")
                for s in subjects
            ]

            if names:

                name = st.selectbox(
                    "Disciplina",
                    names,
                    key="map_subject",
                )

                subject = next(
                    s for s in subjects
                    if s.get("nome") == name
                )

                if st.button(
                    "Gerar mapa mental",
                    type="primary",
                ):

                    with st.spinner(
                        "Organizando os tópicos..."
                    ):

                        try:

                            st.session_state["mindmap"] = generate_mind_map(
                                name,
                                subject.get("topicos", []),
                            )

                            st.session_state["mindmap_title"] = name

                        except Exception as exc:

                            st.error(
                                f"Não foi possível gerar o mapa: {exc}"
                            )

        # ----------------------------------------------------
        # EXIBIÇÃO DO MAPA MENTAL
        # ----------------------------------------------------

        branches = st.session_state.get(
            "mindmap"
        )

        if branches:

            st.subheader(
                st.session_state.get(
                    "mindmap_title",
                    "Mapa mental",
                )
            )

            for branch in branches:

                st.markdown(
                    f"### {branch.get('emoji', '📌')} "
                    f"{branch.get('nome', 'Tópico')}"
                )

                st.write(
                    branch.get("resumo", "")
                )

                for item in branch.get(
                    "itens",
                    [],
                ):

                    st.write(
                        f"{item.get('emoji', '•')} "
                        f"**{item.get('titulo', '')}** — "
                        f"{item.get('dica', '')}"
                    )


# ============================================================
# ABA DESEMPENHO
# ============================================================

with progress_tab:

    active_id = st.session_state.get(
        "active_notice_id"
    )

    if not active_id:

        st.info(
            "Abra um edital para consultar seu desempenho."
        )

    else:

        try:

            history = db.list_results(
                active_id
            )

            if not history:

                st.info(
                    "Você ainda não concluiu simulados deste edital."
                )

            else:

                total_questions = sum(
                    row.get("total", 0) or 0
                    for row in history
                )

                total_correct = sum(
                    row.get("acertos", 0) or 0
                    for row in history
                )

                a, b, c = st.columns(3)

                a.metric(
                    "Simulados",
                    len(history),
                )

                b.metric(
                    "Questões respondidas",
                    total_questions,
                )

                c.metric(
                    "Aproveitamento",
                    f"{(total_correct / total_questions * 100) if total_questions else 0:.1f}%",
                )

                st.dataframe(
                    [
                        {
                            "Disciplina": r.get("materia"),
                            "Questões": r.get("total"),
                            "Acertos": r.get("acertos"),
                            "Data": r.get("criado_em"),
                        }
                        for r in history
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

        except Exception as exc:

            st.error(
                f"Não foi possível consultar o histórico: {exc}"
            )


# ============================================================
# RODAPÉ
# ============================================================

st.divider()

st.caption(
    "Versão inicial em desenvolvimento. Questões geradas por IA "
    "exigem conferência. Recursos de OCR, revisão automática "
    "e planos pagos serão adicionados nas próximas etapas."
)
