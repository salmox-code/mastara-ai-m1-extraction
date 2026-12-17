
import json
import requests
import streamlit as st
from datetime import datetime

# ============================================================
# CONFIGURATION
# ============================================================

API_URL = "http://127.0.0.1:8000"
REQUEST_TIMEOUT = 600

st.set_page_config(
    page_title="MASTARA AI | Module M1",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================
# DESIGN
# ============================================================

st.markdown("""
<style>
    .stApp {
        background-color: #f5f7fb;
    }

    [data-testid="stSidebar"] {
        background-color: #172b4d;
    }

    [data-testid="stSidebar"] * {
        color: white !important;
    }

    .main-title {
        color: #17365d;
        font-size: 2.2rem;
        font-weight: 750;
        margin-bottom: 0;
    }

    .subtitle {
        color: #64748b;
        font-size: 1rem;
        margin-top: 5px;
        margin-bottom: 25px;
    }

    .section-title {
        color: #17365d;
        font-weight: 700;
        font-size: 1.15rem;
        margin-top: 12px;
    }

    div[data-testid="stMetric"] {
        background: white;
        border: 1px solid #e5eaf2;
        padding: 15px;
        border-radius: 12px;
    }

    div[data-testid="stFileUploader"] {
        background: white;
        border: 1px dashed #9aabc3;
        border-radius: 12px;
        padding: 15px;
    }

    div.stButton > button[kind="primary"] {
        background-color: #17365d;
        border: none;
        border-radius: 8px;
        min-height: 45px;
        font-weight: 600;
    }

    div.stButton > button[kind="primary"]:hover {
        background-color: #244c7a;
    }

    .info-card {
        background: white;
        border: 1px solid #e5eaf2;
        border-radius: 10px;
        padding: 15px;
        margin-bottom: 10px;
    }

    .muted {
        color: #64748b;
        font-size: 0.9rem;
    }

    hr {
        border-color: #e5eaf2;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================
# GENERAL HELPERS
# ============================================================

def safe_text(value, default="Non renseigné"):
    if value is None or value == "":
        return default
    return str(value)


def format_source(source):
    if not isinstance(source, dict):
        return

    filename = source.get("filename")
    pages = source.get("pages", [])
    excerpt = source.get("excerpt")

    if filename:
        st.caption(f"📄 Source : {filename}")

    if pages:
        st.caption("Page(s) : " + ", ".join(map(str, pages)))

    if excerpt:
        st.info(f"Extrait : {excerpt}")


def find_procedures(value):
    """
    Recherche les procédures dans différentes structures JSON.
    Ne suppose pas que les procédures sont toujours à la racine.
    """
    found = []

    def visit(obj):
        if isinstance(obj, list):
            for item in obj:
                visit(item)

        elif isinstance(obj, dict):
            if (
                "name" in obj
                and any(
                    key in obj
                    for key in (
                        "required_documents",
                        "conditions",
                        "prerequisites",
                        "processing_days",
                        "deadline_days"
                    )
                )
            ):
                found.append(obj)
                return

            for key, item in obj.items():
                if key not in ("source",):
                    visit(item)

    visit(value)
    return found


# ============================================================
# DISPLAY PROCEDURE
# ============================================================

def display_procedure(procedure, index=1):

    st.markdown(
        f'<div class="section-title">Procédure {index}</div>',
        unsafe_allow_html=True
    )

    st.subheader(safe_text(procedure.get("name")))

    if procedure.get("description"):
        st.write(procedure["description"])

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Organisme",
            safe_text(procedure.get("organism"), "Non identifié")
        )

    with col2:
        st.metric(
            "Délai de traitement",
            (
                f"{procedure['processing_days']} jours"
                if procedure.get("processing_days") is not None
                else "Non indiqué"
            )
        )

    with col3:
        st.metric(
            "Statut",
            safe_text(procedure.get("status"), "Non renseigné")
        )

    # Prerequisites
    prerequisites = procedure.get("prerequisites", [])

    st.markdown("#### 📋 Prérequis")

    if prerequisites:
        for item in prerequisites:
            st.markdown(f"- {item}")
    else:
        st.caption("Aucun prérequis identifié.")

    # Required documents
    documents = procedure.get("required_documents", [])

    st.markdown("#### 📁 Documents requis")

    if documents:
        for i, doc in enumerate(documents, 1):

            if not isinstance(doc, dict):
                st.write(doc)
                continue

            name = safe_text(doc.get("name"))
            mandatory = doc.get("mandatory")

            if mandatory is True:
                status = "Obligatoire"
            elif mandatory is False:
                status = "Conditionnel / non obligatoire"
            else:
                status = "Statut non précisé"

            with st.expander(f"{i}. {name} — {status}"):

                st.write(f"**Identifiant :** {safe_text(doc.get('id'))}")

                st.write(f"**Statut :** {status}")

                if doc.get("validity_days") is not None:
                    st.write(
                        f"**Validité :** {doc['validity_days']} jours"
                    )

                if doc.get("issuing_authority"):
                    st.write(
                        f"**Autorité émettrice :** "
                        f"{doc['issuing_authority']}"
                    )

                if doc.get("issued_by_procedure_id"):
                    st.write(
                        f"**Procédure émettrice :** "
                        f"{doc['issued_by_procedure_id']}"
                    )

                format_source(doc.get("source"))

    else:
        st.caption("Aucun document requis identifié.")

    # Conditions
    conditions = procedure.get("conditions", [])

    st.markdown("#### ⚙️ Conditions")

    if conditions:
        for i, condition in enumerate(conditions, 1):

            if not isinstance(condition, dict):
                st.write(condition)
                continue

            with st.expander(f"Condition {i}"):

                st.write(
                    f"**Champ :** {safe_text(condition.get('field'))}"
                )

                st.write(
                    f"**Opérateur :** "
                    f"{safe_text(condition.get('operator'))}"
                )

                st.write(
                    f"**Valeur :** {safe_text(condition.get('value'))}"
                )

                if condition.get("explanation"):
                    st.write(
                        f"**Explication :** {condition['explanation']}"
                    )

                format_source(condition.get("source"))

    else:
        st.caption("Aucune condition identifiée.")

    # Deadline
    if procedure.get("deadline_days") is not None:
        st.write(
            f"**Date limite :** {procedure['deadline_days']} jours"
        )

    # Main source
    st.markdown("#### 🔎 Source de la procédure")
    format_source(procedure.get("source"))


# ============================================================
# DISPLAY VALIDATION
# ============================================================

def display_validation(validation):

    st.markdown("### ✅ Validation des données")

    if not isinstance(validation, dict):
        st.info("Aucune information de validation disponible.")
        return

    col1, col2, col3 = st.columns(3)

    total = validation.get("total", validation.get("total_procedures"))
    valid = validation.get("valid", validation.get("valid_count"))
    invalid = validation.get("invalid", validation.get("invalid_count"))

    with col1:
        st.metric("Total", total if total is not None else "—")

    with col2:
        st.metric("Valides", valid if valid is not None else "—")

    with col3:
        st.metric("Invalides", invalid if invalid is not None else "—")

    if "valid" in validation and isinstance(validation["valid"], bool):
        if validation["valid"]:
            st.success("La validation structurelle a réussi.")
        else:
            st.warning("La validation a signalé des problèmes.")

    warnings = validation.get("warnings", [])

    if warnings:
        st.warning("Points à vérifier")
        for warning in warnings:
            st.write(f"- {warning}")

    errors = validation.get("errors", [])

    if errors:
        st.error("Erreurs de validation")
        for error in errors:
            st.write(f"- {error}")

    with st.expander("Détails de validation"):
        st.json(validation)


# ============================================================
# DISPLAY EXTRACTION RESULT
# ============================================================

def display_extraction_result(data):

    extraction = data.get("extraction", {})

    if not isinstance(extraction, (dict, list)):
        st.error("Format de réponse inattendu.")
        st.json(data)
        return

    # Extraction metrics
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Pages traitées",
            data.get("pages_processed", "—")
        )

    with col2:
        st.metric(
            "Pages OCR",
            data.get("pages_ocr", 0)
        )

    with col3:
        st.metric(
            "Caractères extraits",
            f"{data.get('character_count', 0):,}"
        )

    with col4:
        st.metric(
            "Méthode",
            safe_text(data.get("extraction_method"), "Non précisée")
        )

    st.divider()

    # Extraction methods by page
    page_methods = data.get("page_methods", [])

    if page_methods:
        with st.expander("Détails de traitement par page"):
            for i, method in enumerate(page_methods, 1):
                st.write(f"Page {i} : {method}")

    # Procedures
    procedures = find_procedures(extraction)

    if procedures:
        st.markdown("## 📑 Procédures extraites")

        st.success(
            f"{len(procedures)} procédure(s) identifiée(s)."
        )

        for i, procedure in enumerate(procedures, 1):
            with st.container(border=True):
                display_procedure(procedure, i)

    else:
        st.warning(
            "Aucune procédure n'a été détectée avec la structure attendue. "
            "Consulte le JSON brut pour vérifier la réponse de l'API."
        )

    # Validation
    validation = data.get("validation")

    if validation is not None:
        st.divider()
        display_validation(validation)

    # Raw JSON
    st.divider()

    with st.expander("🔍 Consulter le JSON complet"):
        st.json(data)

    # Download
    filename = data.get("filename", "document.pdf")
    safe_filename = filename.rsplit(".", 1)[0]

    st.download_button(
        label="⬇️ Télécharger le résultat JSON",
        data=json.dumps(data, ensure_ascii=False, indent=2),
        file_name=f"{safe_filename}_result.json",
        mime="application/json",
        use_container_width=True,
        key=f"download_{safe_filename}"
    )


# ============================================================
# SIDEBAR - SYSTEM STATUS
# ============================================================

with st.sidebar:

    st.markdown("## MASTARA AI")
    st.caption("Module M1 — Extraction intelligente")

    st.divider()

    st.markdown("### 🖥️ État du système")

    api_online = False
    batch_supported = False

    try:
        health_response = requests.get(
            f"{API_URL}/health",
            timeout=5
        )

        if health_response.status_code == 200:

            api_online = True
            info = health_response.json()

            st.success("API Online")

            st.write(f"**Modèle :** {info.get('model', 'Non précisé')}")
            st.write(
                f"**Déploiement :** "
                f"{info.get('deployment', 'Non précisé')}"
            )

            st.write(
                f"**OCR :** "
                f"{'Disponible' if info.get('ocr_support') else 'Non disponible'}"
            )

            batch_supported = bool(info.get("batch_support"))

            st.write(
                f"**Traitement par lots :** "
                f"{'Disponible' if batch_supported else 'Non disponible'}"
            )

            st.write(
                f"**Version :** {info.get('version', '1.0.0')}"
            )

        else:
            st.error(f"API Error : {health_response.status_code}")

    except requests.exceptions.RequestException:
        st.error("API Offline")
        st.caption(
            "Démarre le backend dans un autre terminal :"
        )
        st.code("python -m backend.main")

    st.divider()

    st.markdown("### 🔧 Technologies")

    st.markdown("""
    - FastAPI
    - Ollama / Llama 3.2
    - PyMuPDF
    - Tesseract OCR
    - Python
    """)

    st.divider()

    st.caption("MASTARA AI — Prototype local M1")


# ============================================================
# MAIN INTERFACE
# ============================================================

st.markdown(
    '<div class="main-title">Extraction des procédures administratives</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="subtitle">'
    'Analyse intelligente des documents PDF et structuration '
    'des informations administratives.'
    '</div>',
    unsafe_allow_html=True
)

if not api_online:
    st.warning(
        "Le backend FastAPI n'est pas accessible. "
        "Démarre-le avant de lancer une extraction."
    )

# ============================================================
# TABS
# ============================================================

tab_single, tab_batch = st.tabs([
    "📄 Document unique",
    "📚 Traitement par lots"
])


# ============================================================
# SINGLE DOCUMENT
# ============================================================

with tab_single:

    st.markdown("### Importer un document")

    uploaded_file = st.file_uploader(
        "Sélectionner un document PDF",
        type=["pdf"],
        key="single_upload",
        help="Formats PDF textuels et documents scannés."
    )

    if uploaded_file:

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Document", uploaded_file.name)

        with col2:
            st.metric(
                "Taille",
                f"{uploaded_file.size / 1024:.1f} KB"
            )

        with col3:
            st.metric("Format", "PDF")

        st.divider()

        if st.button(
            "🚀 Lancer l'extraction",
            type="primary",
            use_container_width=True,
            disabled=not api_online
        ):

            try:
                with st.spinner(
                    "Analyse du document en cours avec le modèle IA local..."
                ):

                    response = requests.post(
                        f"{API_URL}/extract",
                        files={
                            "file": (
                                uploaded_file.name,
                                uploaded_file.getvalue(),
                                "application/pdf"
                            )
                        },
                        timeout=REQUEST_TIMEOUT
                    )

                if response.status_code == 200:

                    result = response.json()

                    st.success("Extraction terminée avec succès.")

                    display_extraction_result(result)

                else:

                    try:
                        detail = response.json().get(
                            "detail",
                            response.text
                        )
                    except ValueError:
                        detail = response.text

                    st.error(
                        f"Erreur API {response.status_code} : {detail}"
                    )

            except requests.exceptions.Timeout:

                st.error(
                    "Le traitement a dépassé le délai de 10 minutes. "
                    "Vérifie le terminal FastAPI et Ollama."
                )

            except requests.exceptions.ConnectionError:

                st.error(
                    "Impossible de communiquer avec FastAPI. "
                    "Vérifie que le backend est toujours démarré."
                )

            except requests.exceptions.RequestException as error:

                st.error(f"Erreur de communication : {error}")

            except Exception as error:

                st.error(f"Erreur inattendue : {error}")


# ============================================================
# BATCH PROCESSING
# ============================================================

with tab_batch:

    st.markdown("### Traitement de plusieurs documents")

    if not batch_supported:

        st.info(
            "Le traitement par lots n'est pas activé dans la configuration "
            "actuelle du backend. Utilise l'onglet Document unique."
        )

    else:

        st.caption(
            "Sélectionne plusieurs fichiers PDF pour les traiter "
            "avec le backend."
        )

        uploaded_files = st.file_uploader(
            "Sélectionner plusieurs PDF",
            type=["pdf"],
            accept_multiple_files=True,
            key="batch_upload"
        )

        if uploaded_files:

            st.write(f"**{len(uploaded_files)} document(s) sélectionné(s)**")

            for file in uploaded_files:
                st.write(
                    f"📄 {file.name} — {file.size / 1024:.1f} KB"
                )

            if len(uploaded_files) > 20:

                st.error("Maximum 20 fichiers par traitement.")

            elif st.button(
                "🚀 Lancer le traitement par lots",
                type="primary",
                use_container_width=True
            ):

                progress = st.progress(0)
                status = st.empty()

                try:

                    status.info("Envoi des documents au backend...")

                    files_payload = [
                        (
                            "files",
                            (
                                file.name,
                                file.getvalue(),
                                "application/pdf"
                            )
                        )
                        for file in uploaded_files
                    ]

                    response = requests.post(
                        f"{API_URL}/extract-batch",
                        files=files_payload,
                        timeout=REQUEST_TIMEOUT
                    )

                    progress.progress(100)

                    if response.status_code == 200:

                        batch_data = response.json()

                        total = batch_data.get("total_files", 0)
                        successful = batch_data.get("successful", 0)
                        failed = batch_data.get("failed", 0)

                        if failed == 0:
                            st.success(
                                f"{successful}/{total} documents traités."
                            )
                        else:
                            st.warning(
                                f"{successful} réussis, {failed} échoués."
                            )

                        c1, c2, c3 = st.columns(3)

                        c1.metric("Total", total)
                        c2.metric("Réussis", successful)
                        c3.metric("Échoués", failed)

                        results = batch_data.get("results", [])

                        successful_results = [
                            item for item in results
                            if item.get("success")
                        ]

                        if successful_results:

                            combined = {
                                item.get("filename", f"document_{i}.pdf"):
                                item.get("extraction", {})
                                for i, item in enumerate(
                                    successful_results, 1
                                )
                            }

                            st.download_button(
                                "⬇️ Télécharger les résultats JSON",
                                data=json.dumps(
                                    combined,
                                    ensure_ascii=False,
                                    indent=2
                                ),
                                file_name="batch_results.json",
                                mime="application/json",
                                use_container_width=True
                            )

                        for item in results:

                            filename = item.get(
                                "filename",
                                "Document sans nom"
                            )

                            with st.expander(filename):

                                if item.get("success"):
                                    display_extraction_result(item)
                                else:
                                    st.error(
                                        item.get("error", "Erreur inconnue")
                                    )

                        status.success("Traitement terminé.")

                    else:

                        st.error(
                            f"Erreur API {response.status_code} : "
                            f"{response.text}"
                        )

                except requests.exceptions.Timeout:

                    st.error(
                        "Le traitement par lots a dépassé le délai autorisé."
                    )

                except requests.exceptions.RequestException as error:

                    st.error(f"Erreur de communication : {error}")

                except Exception as error:

                    st.error(f"Erreur inattendue : {error}")
