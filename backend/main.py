
import json
from typing import List
import os
import uvicorn

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.pdf_parser import extract_text_from_pdf
from backend.extractor import extract_information
from modules.m1_extraction.validator import validate_procedures

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

app = FastAPI(
    title="MASTARA AI - Module M1",
    description="Extraction intelligente des procédures administratives marocaines depuis des PDF.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "module": "M1 - PDF Procedure Extraction",
        "model": "llama3.2",
        "deployment": "local",
        "ocr_support": True
    }


def process_single_file(file_bytes: bytes, filename: str) -> dict:

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail=f"{filename}: only PDF files are supported"
        )

    doc = extract_text_from_pdf(file_bytes)

    if not doc["text"].strip():
        raise HTTPException(
            status_code=400,
            detail=f"{filename}: no text could be extracted"
        )

    # 1. Extraction des procédures
    result = extract_information(
        text=doc["text"],
        filename=filename
    )

    # 2. Validation automatique des procédures
    procedures = result.get("procedures", [])
    validation = validate_procedures(procedures)

    # 3. Retourner extraction et validation
    return {
        "success": True,
        "filename": filename,
        "pages_processed": doc["pages_processed"],
        "pages_ocr": doc["pages_ocr"],
        "character_count": doc["character_count"],
        "extraction_method": doc["extraction_method"],
        "page_methods": doc["page_methods"],
        "extraction": result,
        "validation": validation
    }


@app.post("/extract")
async def extract_from_pdf(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        return process_single_file(file_bytes, file.filename)

    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=500,
            detail="LLM returned malformed JSON."
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Extraction failed: {str(e)}"
        )


@app.post("/extract-batch")
async def extract_batch(files: List[UploadFile] = File(...)):

    if not files:
        raise HTTPException(
            status_code=400,
            detail="No files provided"
        )

    if len(files) > 20:
        raise HTTPException(
            status_code=400,
            detail="Maximum 20 files per batch"
        )

    results = []
    successful = 0
    failed = 0

    for file in files:
        try:
            file_bytes = await file.read()
            result = process_single_file(file_bytes, file.filename)
            results.append(result)
            successful += 1

        except Exception as e:
            results.append({
                "success": False,
                "filename": file.filename,
                "error": str(e)
            })
            failed += 1

    return {
        "batch_complete": True,
        "total_files": len(files),
        "successful": successful,
        "failed": failed,
        "results": results
    }


@app.post("/extract-text")
async def extract_text_only(file: UploadFile = File(...)):

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported"
        )

    file_bytes = await file.read()
    doc = extract_text_from_pdf(file_bytes)

    return {
        "filename": file.filename,
        "text": doc["text"],
        "pages_processed": doc["pages_processed"],
        "pages_ocr": doc["pages_ocr"],
        "character_count": doc["character_count"],
        "extraction_method": doc["extraction_method"],
        "page_methods": doc["page_methods"]
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
