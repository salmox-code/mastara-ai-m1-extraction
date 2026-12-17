
import os
import re
import json
import ollama
import unicodedata
from bisect import bisect_left

from shared.models import Procedure


OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

REFERENCE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "shared",
    "pieces_reference.json"
)


# --------------------------------------------------
# 1. NORMALISATION DU TEXTE
# --------------------------------------------------

def normalize_text(text):
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"[‐‑‒–—-]", " ", text)

    return " ".join(text.split()).casefold()


def normalize_with_offsets(text):
    """
    Normalise le texte tout en conservant la position
    de chaque caractère normalisé dans le texte original.
    """

    normalized_chars = []
    offsets = []
    previous_was_space = True

    for index, original_char in enumerate(text):
        decomposed = unicodedata.normalize("NFKD", original_char)

        for char in decomposed:
            if unicodedata.combining(char):
                continue

            if char in "’‘":
                char = "'"

            if char in "‐‑‒–—-":
                char = " "

            for output_char in char.casefold():
                if output_char.isspace():
                    if not previous_was_space:
                        normalized_chars.append(" ")
                        offsets.append(index)
                    previous_was_space = True
                else:
                    normalized_chars.append(output_char)
                    offsets.append(index)
                    previous_was_space = False

    while normalized_chars and normalized_chars[-1] == " ":
        normalized_chars.pop()
        offsets.pop()

    return "".join(normalized_chars), offsets


# --------------------------------------------------
# 2. RÉFÉRENTIEL DES DOCUMENTS
# --------------------------------------------------

def load_document_reference():
    with open(REFERENCE_PATH, "r", encoding="utf-8") as file:
        return json.load(file).get("documents", [])


def identify_document(document_name, reference):
    name = normalize_text(document_name)

    if not name:
        return "unknown"

    for item in reference:
        names = [item.get("name", "")] + item.get("aliases", [])

        for ref_name in names:
            normalized = normalize_text(ref_name)

            if normalized and (
                normalized == name
                or (
                    len(normalized) > 8
                    and normalized in name
                )
                or (
                    len(name) > 8
                    and name in normalized
                )
            ):
                return item["id"]

    return "unknown"


# --------------------------------------------------
# 3. DÉCOUPAGE DU PDF
# --------------------------------------------------

def split_pages(text):
    matches = list(re.finditer(
        r"---\s*Page\s+(\d+)\s*---",
        text,
        re.IGNORECASE
    ))

    if not matches:
        return {1: text.strip()}

    pages = {}

    for index, match in enumerate(matches):
        start = match.end()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )

        pages[int(match.group(1))] = text[start:end].strip()

    return pages


def split_sentences(text):
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    sentences = []

    for line in lines:
        parts = re.split(r"(?<=[.!?؟؛])\s+", line)

        for part in parts:
            cleaned = part.strip(" -•▪\t")

            if cleaned:
                sentences.append(cleaned)

    return sentences


# --------------------------------------------------
# 4. RECHERCHE D'EXTRAITS FIABLES
# --------------------------------------------------

def find_evidence(page_text, keywords, max_span=500):
    """
    Recherche les mots-clés dans une zone rapprochée.

    Utilise une recherche par fenêtres au lieu de tester
    toutes les combinaisons possibles de positions.

    L'extrait retourné provient toujours du texte original.
    """

    if not keywords:
        return None

    normalized, offsets = normalize_with_offsets(page_text)

    positions_by_keyword = []

    for keyword in keywords:
        normalized_keyword = normalize_text(keyword)

        if not normalized_keyword:
            return None

        positions = []
        start = 0

        while True:
            position = normalized.find(normalized_keyword, start)

            if position == -1:
                break

            positions.append(position)
            start = position + 1

        if not positions:
            return None

        positions_by_keyword.append(positions)

    # Tous les débuts possibles d'une fenêtre sont examinés.
    # Le début optimal correspond nécessairement à l'une
    # des positions trouvées pour un mot-clé.
    candidate_starts = sorted({
        position
        for positions in positions_by_keyword
        for position in positions
    })

    best_combination = None
    best_span = None

    keyword_lengths = [
        len(normalize_text(keyword))
        for keyword in keywords
    ]

    for window_start in candidate_starts:
        window_end = window_start
        valid = True

        for positions, keyword_length in zip(
            positions_by_keyword,
            keyword_lengths
        ):
            position_index = bisect_left(positions, window_start)

            if position_index >= len(positions):
                valid = False
                break

            occurrence = positions[position_index]
            window_end = max(
                window_end,
                occurrence + keyword_length
            )

        if not valid:
            continue

        span = window_end - window_start

        if span <= max_span and (
            best_span is None or span < best_span
        ):
            best_span = span
            best_combination = (window_start, window_end)

    if best_combination is None:
        return None

    normalized_start, normalized_end = best_combination

    original_start = offsets[normalized_start]
    original_end = offsets[normalized_end - 1] + 1

    # Ajouter un contexte autour de la preuve.
    original_start = max(0, original_start - 40)
    original_end = min(len(page_text), original_end + 40)

    excerpt = page_text[original_start:original_end]
    excerpt = " ".join(excerpt.split())

    return excerpt if excerpt else None


def find_source(excerpt, filename, pages, search_terms=None):
    # 1. Vérifier si l'extrait du modèle existe réellement.
    if isinstance(excerpt, str) and excerpt.strip():
        target = normalize_text(excerpt)

        for page_number, page_text in pages.items():
            normalized_page = normalize_text(page_text)

            if target and target in normalized_page:
                return {
                    "filename": filename,
                    "pages": [page_number],
                    "excerpt": " ".join(excerpt.split())
                }

    # 2. Rechercher une preuve avec des mots-clés précis.
    if search_terms:
        for page_number, page_text in pages.items():
            evidence = find_evidence(page_text, search_terms)

            if evidence:
                return {
                    "filename": filename,
                    "pages": [page_number],
                    "excerpt": evidence
                }

    # 3. Ne jamais inventer une source.
    return {
        "filename": filename,
        "pages": [],
        "excerpt": None
    }


# --------------------------------------------------
# 5. NETTOYAGE DES VALEURS
# --------------------------------------------------

def clean_optional_values(procedure):
    for field in [
        "description",
        "organism",
        "processing_days",
        "deadline_days"
    ]:
        value = procedure.get(field)

        if isinstance(value, str) and value.strip().lower() in [
            "null", "none", "n/a", ""
        ]:
            procedure[field] = None

    for document in procedure.get("required_documents", []):
        for field in [
            "validity_days",
            "issued_by_procedure_id",
            "issuing_authority"
        ]:
            value = document.get(field)

            if isinstance(value, str) and value.strip().lower() in [
                "null", "none", "n/a", ""
            ]:
                document[field] = None

    return procedure


# --------------------------------------------------
# 6. EXTRACTION DÉTERMINISTE DES DOCUMENTS
# --------------------------------------------------

def detect_documents(text, filename, pages, reference):
    found = {}

    identity_patterns = [
        {
            "id": "carte_identite",
            "name": "Copie de la CNI pour les demandeurs marocains",
            "keywords": [
                "copie de la cni",
                "marocains"
            ],
            "mandatory": True
        },
        {
            "id": "carte_sejour",
            "name": "Copie de la carte de séjour pour les demandeurs étrangers",
            "keywords": [
                "copie de la carte de sejour",
                "etrangers"
            ],
            "mandatory": True
        }
    ]

    conditional_patterns = [
        {
            "id": "justificatif_domicile",
            "name": "Certificat de résidence",
            "keywords": [
                "certificat de residence",
                "adresse d'habitation est differente"
            ],
            "mandatory": False
        },
        {
            "id": "contrat_vente",
            "name": "Contrat de vente",
            "keywords": [
                "copie du contrat de vente",
                "ayant cede le bien"
            ],
            "mandatory": False
        }
    ]

    for page_number, page_text in pages.items():

        for pattern in identity_patterns + conditional_patterns:
            evidence = find_evidence(
                page_text,
                pattern["keywords"]
            )

            if not evidence:
                continue

            found[pattern["id"]] = {
                "id": pattern["id"],
                "name": pattern["name"],
                "mandatory": pattern["mandatory"],
                "validity_days": None,
                "issued_by_procedure_id": None,
                "issuing_authority": None,
                "source": {
                    "filename": filename,
                    "pages": [page_number],
                    "excerpt": evidence
                }
            }

        excluded_ids = {
            "carte_identite",
            "carte_sejour",
            "justificatif_domicile",
            "contrat_vente"
        }

        for item in reference:
            if item["id"] in excluded_ids:
                continue

            aliases = (
                [item.get("name", "")]
                + item.get("aliases", [])
            )

            for alias in aliases:
                if not alias:
                    continue

                evidence = find_evidence(page_text, [alias])

                if evidence:
                    if item["id"] not in found:
                        found[item["id"]] = {
                            "id": item["id"],
                            "name": item["name"],
                            "mandatory": True,
                            "validity_days": None,
                            "issued_by_procedure_id": None,
                            "issuing_authority": None,
                            "source": {
                                "filename": filename,
                                "pages": [page_number],
                                "excerpt": evidence
                            }
                        }

                    break

    return list(found.values())


# --------------------------------------------------
# 7. EXTRACTION DES CONDITIONS
# --------------------------------------------------

def detect_conditions(text, filename, pages):
    conditions = []

    patterns = [
        {
            "keywords": [
                "certificat de residence",
                "adresse d'habitation est differente"
            ],
            "field": "Adresse du demandeur",
            "operator": "different_from",
            "value": (
                "L'adresse d'habitation est différente "
                "de celle figurant sur la CNI."
            ),
            "explanation": (
                "Le certificat de résidence est demandé si "
                "l'adresse d'habitation diffère de celle de la CNI."
            )
        },
        {
            "keywords": [
                "copie du contrat de vente",
                "ayant cede le bien"
            ],
            "field": "Cession du bien",
            "operator": "equals",
            "value": (
                "Le contribuable a cédé le bien "
                "pendant l'année."
            ),
            "explanation": (
                "Le contrat de vente est demandé lorsque "
                "le contribuable a cédé le bien pendant l'année."
            )
        }
    ]

    for page_number, page_text in pages.items():
        for pattern in patterns:
            evidence = find_evidence(
                page_text,
                pattern["keywords"]
            )

            if not evidence:
                continue

            conditions.append({
                "field": pattern["field"],
                "operator": pattern["operator"],
                "value": pattern["value"],
                "explanation": pattern["explanation"],
                "source": {
                    "filename": filename,
                    "pages": [page_number],
                    "excerpt": evidence
                }
            })

    return conditions


# --------------------------------------------------
# 8. EXTRACTION DE LA PROCÉDURE AVEC OLLAMA
# --------------------------------------------------

def extract_information(
    text: str,
    filename: str = "unknown.pdf",
    model: str = "llama3.2"
) -> dict:

    pages = split_pages(text)
    reference = load_document_reference()

    reference_text = json.dumps(
        reference,
        ensure_ascii=False,
        indent=2
    )

    prompt = f"""
Tu es un expert en extraction de procédures administratives marocaines.

Analyse le document en français et en arabe.

Retourne uniquement un JSON valide avec cette structure :
{{
  "procedures": [
    {{
      "id": "PROC_001",
      "name": "Nom exact de la procédure",
      "description": null,
      "organism": null,
      "prerequisites": [],
      "required_documents": [],
      "conditions": [],
      "processing_days": null,
      "deadline_days": null,
      "status": "draft",
      "source": {{
        "filename": "{filename}",
        "pages": [],
        "excerpt": null
      }}
    }}
  ]
}}

RÈGLES :
- Analyse tout le document.
- Extrais les documents obligatoires et conditionnels.
- Distingue les documents alternatifs selon le profil du demandeur.
- Extrais les conditions explicites.
- N'invente aucun organisme, délai ou document.
- Chaque information doit être appuyée par une citation du document.
- Utilise les identifiants du référentiel lorsqu'ils existent.
- Le statut initial est draft.
- Les informations absentes sont null ou [].
- Si aucune procédure n'existe, retourne procedures vide.

RÉFÉRENTIEL :
{reference_text}

DOCUMENT COMPLET :
{text}
"""

    client = ollama.Client(host=OLLAMA_HOST)

    response = client.chat(
        model=model,
        messages=[
            {"role": "user", "content": prompt}
        ],
        format="json",
        options={
            "temperature": 0,
            "num_predict": 5000
        }
    )

    raw = response["message"]["content"]

    if not raw or not raw.strip():
        raise ValueError("LLM returned an empty response")

    result = json.loads(raw)

    if not isinstance(result.get("procedures"), list):
        raise ValueError("procedures must be a list")

    detected_documents = detect_documents(
        text,
        filename,
        pages,
        reference
    )

    detected_conditions = detect_conditions(
        text,
        filename,
        pages
    )

    verified_procedures = []

    for procedure in result["procedures"]:
        procedure = clean_optional_values(procedure)

        # Source générale de la procédure
        procedure["source"] = find_source(
            procedure.get("source", {}).get("excerpt"),
            filename,
            pages,
            ["attestation", "non imposition"]
        )

        # Vérification de l'organisme
        organism = procedure.get("organism")

        if organism:
            normalized_document = normalize_text(text)
            normalized_organism = normalize_text(organism)

            if (
                not normalized_organism
                or normalized_organism not in normalized_document
            ):
                procedure["organism"] = None

        # Fusion des documents
        documents_by_id = {}

        for document in procedure.get("required_documents", []):
            source_data = document.get("source") or {}

            document_id = identify_document(
                document.get("name", ""),
                reference
            )

            if document_id == "unknown":
                continue

            document_source = find_source(
                source_data.get("excerpt"),
                filename,
                pages,
                [document.get("name", "")]
            )

            if document_source["excerpt"]:
                document["id"] = document_id
                document["source"] = document_source
                documents_by_id[document_id] = document

        # Les documents détectés par les règles locales
        # sont prioritaires.
        for document in detected_documents:
            documents_by_id[document["id"]] = document

        procedure["required_documents"] = list(
            documents_by_id.values()
        )

        # Fusion des conditions
        conditions_by_key = {}

        for condition in procedure.get("conditions", []):
            source_data = condition.get("source") or {}

            condition_source = find_source(
                source_data.get("excerpt"),
                filename,
                pages
            )

            if condition_source["excerpt"]:
                condition["source"] = condition_source

                key = normalize_text(
                    condition.get("field", "")
                    + condition.get("value", "")
                )

                conditions_by_key[key] = condition

        for condition in detected_conditions:
            key = normalize_text(
                condition["field"] + condition["value"]
            )

            conditions_by_key[key] = condition

        procedure["conditions"] = list(
            conditions_by_key.values()
        )

        # Validation du modèle partagé
        validated = Procedure.model_validate(procedure)

        verified_procedures.append(
            validated.model_dump()
        )

    result["procedures"] = verified_procedures

    return result
