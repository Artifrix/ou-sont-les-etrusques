# -*- coding: utf-8 -*-
"""
Chaîne complète : PDF  →  OCR  →  classification  →  CSV (numero ; description).

Usage :
    # traiter automatiquement les couches texte et les pages scannées
    python -m src.pipelineV2

    # un seul fichier, ou forcer l'extraction/OCR :
    python -m src.pipelineV2 --pdf data/mon_catalogue.pdf
    python -m src.pipelineV2 --engine pymupdf
    python -m src.pipelineV2 --engine rapidocr

Sorties : 
    -l'ocr du pdf dans `output/ocr/` (un fichier texte par catalogue),
    -un CSV par catalogue de ce qui a été détécté dans `output/structurize/` (4 colonnes : numero, section, sous_section, description)
    -un CSV étrusque filtré par `filter.py` dans `output/filtered/` (5 colonnes : numero, section, sous_section, description, étrusque ou pas)
et un récapitulatif de couverture à l'écran.
"""
import argparse
import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from filter import filter_entries, write_filtered_csv  # noqa: E402
from ocr import ocr_pdf            # noqa: E402
from structurize import parse_entries, coverage  # noqa: E402     

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config():
    for name in ("config.json", "config.example.json"):
        p = os.path.join(ROOT, name)
        if os.path.exists(p):
            cfg = json.load(open(p, encoding="utf-8"))
            break
    else:
        cfg = {}
    cfg["MISTRAL_API_KEY"] = (os.environ.get("MISTRAL_API_KEY")
                              or cfg.get("MISTRAL_API_KEY", "")).strip()
    cfg.setdefault("model", "mistral-ocr-latest")
    return cfg


def write_csv2(entries, out_path):
    """Écrit le CSV à deux colonnes : numero ; description."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["numero", "section", "sous_section", "description"])
        for e in entries:
            w.writerow([e["numero"], e["section"], e["sous_section"], e["description"]])


def structurize_pdf(pdf_path, engine, cfg, out_dir="output/structurize"):                    # La fonction principale ou tout se passe
    text = ocr_pdf(pdf_path, engine=engine)                                  #1) CA C'est le text brut lu par l'ocr (retrouvable dans output/ocr/nomdupdf.txt)               
    entries = parse_entries(text)                                            #2) ici on utilise structurize pour faire une liste d'entrées
    stem = os.path.splitext(os.path.basename(pdf_path))[0]
    out_csv = os.path.join(ROOT, out_dir, f"{stem}.csv")
    write_csv2(entries, out_csv)
    cov = coverage(entries)
    print(f"  {os.path.basename(pdf_path)[:46]:48} → {cov['entries']:>4} entrées "
          f"(n° {cov['start']}..{cov['max']}, trous {len(cov['missing'])})  ⇒  "
          f"{os.path.relpath(out_csv, ROOT)}")
    return entries, cov


def filter_pdf(pdf_path, entries, out_dir="output/filtered"):
    '''
    Appel filter.py pour trouver les elements étrusques parmi ceux trouvées par structurize
    '''
    stem = os.path.splitext(os.path.basename(pdf_path))[0]
    output_csv = os.path.join(ROOT, out_dir, f"{stem}.csv")
    entries = filter_entries(entries)
    write_filtered_csv(entries, output_csv)
    print(f"  {os.path.basename(pdf_path)[:46]:48} → "
          f"{sum(e['étrusque'] for e in entries):>4} éléments étrusques  ⇒  "
          f"{os.path.relpath(output_csv, ROOT)}")
    return entries


def main():
    ap = argparse.ArgumentParser(description="OCR + classification de catalogues de ventes d'art")
    ap.add_argument("--pdf", help="un PDF précis (par défaut : tous ceux de data/)")
    ap.add_argument("--engine", choices=["auto", "pymupdf", "rapidocr"], default="auto",
                    help="auto : couche texte si disponible, RapidOCR sinon (défaut : auto)")
    ap.add_argument("--data-dir", default="data")
    args = ap.parse_args()

    cfg = load_config()
    pdfs = [args.pdf] if args.pdf else sorted(glob.glob(os.path.join(ROOT, args.data_dir, "*.pdf")))
    if not pdfs:
        sys.exit(f"Aucun PDF trouvé dans {args.data_dir}/.")

    print(f"Moteur OCR : {args.engine} — {len(pdfs)} catalogue(s)")
    for pdf in pdfs:
        entries, _ = structurize_pdf(pdf, args.engine, cfg)
        filter_pdf(pdf, entries)
        


if __name__ == "__main__":
    main()
