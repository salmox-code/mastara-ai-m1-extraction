
from typing import List
from shared.models import Procedure


def validate_procedure(procedure: dict) -> dict:
    errors = []
    warnings = []

    if not isinstance(procedure, dict):
        return {
            "valid": False,
            "errors": ["La procédure doit être un objet JSON."],
            "warnings": []
        }

    # Identité de la procédure
    if not procedure.get("id"):
        errors.append("Identifiant de procédure manquant.")

    if not procedure.get("name"):
        errors.append("Nom de procédure manquant.")

    # Source générale
    source = procedure.get("source") or {}

    if not isinstance(source, dict):
        errors.append("Source de procédure invalide.")
    else:
        if not source.get("filename"):
            errors.append("Nom du fichier source manquant.")

        if not source.get("pages") or not isinstance(source.get("pages"), list):
            warnings.append("Pages de la source générale non précisées.")

        if not source.get("excerpt"):
            warnings.append("Extrait de la source générale non vérifiable.")

    # Documents requis
    documents = procedure.get("required_documents", [])

    if not isinstance(documents, list):
        errors.append("required_documents doit être une liste.")
        documents = []

    for index, document in enumerate(documents):
        if not isinstance(document, dict):
            errors.append(f"Document {index + 1}: format invalide.")
            continue

        if not document.get("id") or document.get("id") == "unknown":
            warnings.append(
                f"Document {index + 1}: identifiant non reconnu."
            )

        if not document.get("name"):
            errors.append(f"Document {index + 1}: nom manquant.")

        mandatory = document.get("mandatory")

        if not isinstance(mandatory, bool):
            errors.append(
                f"Document {index + 1}: mandatory doit être un booléen."
            )

        validity = document.get("validity_days")

        if validity is not None:
            if not isinstance(validity, int) or isinstance(validity, bool):
                errors.append(
                    f"Document {index + 1}: durée de validité invalide."
                )
            elif validity <= 0:
                errors.append(
                    f"Document {index + 1}: durée de validité invalide."
                )

        document_source = document.get("source") or {}

        if not isinstance(document_source, dict):
            warnings.append(
                f"Document {index + 1}: source invalide."
            )
        elif (
            not document_source.get("filename")
            or not document_source.get("excerpt")
            or not document_source.get("pages")
        ):
            warnings.append(
                f"Document {index + 1}: source non vérifiable."
            )

    # Conditions
    conditions = procedure.get("conditions", [])

    if not isinstance(conditions, list):
        errors.append("conditions doit être une liste.")
        conditions = []

    for index, condition in enumerate(conditions):
        if not isinstance(condition, dict):
            errors.append(f"Condition {index + 1}: format invalide.")
            continue

        if not condition.get("field"):
            errors.append(f"Condition {index + 1}: champ manquant.")

        if not condition.get("operator"):
            errors.append(f"Condition {index + 1}: opérateur manquant.")

        value = condition.get("value")

        if not isinstance(value, str) or not value.strip():
            errors.append(
                f"Condition {index + 1}: valeur manquante."
            )

        condition_source = condition.get("source") or {}

        if not isinstance(condition_source, dict):
            warnings.append(
                f"Condition {index + 1}: source invalide."
            )
        elif (
            not condition_source.get("filename")
            or not condition_source.get("excerpt")
            or not condition_source.get("pages")
        ):
            warnings.append(
                f"Condition {index + 1}: source non vérifiable."
            )

    # Délais
    for field in ["processing_days", "deadline_days"]:
        value = procedure.get(field)

        if value is not None:
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"{field}: valeur entière attendue.")
            elif value < 0:
                errors.append(f"{field}: valeur négative interdite.")

    # Statut
    if procedure.get("status") not in ["draft", "validated"]:
        errors.append("Statut invalide.")

    # Validation du modèle partagé
    if not errors:
        try:
            Procedure.model_validate(procedure)
        except Exception as exception:
            errors.append(
                f"Erreur de structure : {str(exception)}"
            )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }


def validate_procedures(procedures: List[dict]) -> dict:
    if not isinstance(procedures, list):
        return {
            "total": 0,
            "valid": 0,
            "invalid": 0,
            "results": [],
            "error": "procedures doit être une liste."
        }

    results = []
    valid_count = 0

    for procedure in procedures:
        result = validate_procedure(procedure)

        results.append({
            "procedure_id": (
                procedure.get("id")
                if isinstance(procedure, dict)
                else None
            ),
            "name": (
                procedure.get("name")
                if isinstance(procedure, dict)
                else None
            ),
            **result
        })

        if result["valid"]:
            valid_count += 1

    return {
        "total": len(procedures),
        "valid": valid_count,
        "invalid": len(procedures) - valid_count,
        "results": results
    }
