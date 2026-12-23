# ou-sont-les-etrusques
Projet de détection d'éléments étrusques dans des catalogues de ventes, inspiré et construit sur la base de ce repository https://github.com/andresecha/Maelle_Classificateur

# Sommaire
- [1. Installation](#1-installation)
- [2. Guide d'utilisation](#2-guide-dutilisation)
- [3. Détail du fonctionnement](#3-détail-du-fonctionnement)

# 1. Installation

## 1.1. Prérequis

- [Python](https://www.python.org/downloads/) (version récente, Python 3 recommandé).
- [Git](https://git-scm.com/downloads/) uniquement si vous souhaitez cloner le dépôt.

Lors de l'installation de Python sous Windows, cochez **Add Python to PATH**. Vous pouvez vérifier l'installation dans un terminal :

```powershell
python --version
```

Sous macOS ou Linux, utilisez `python3 --version`.

## 1.2. Télécharger le projet

### Option A — depuis GitHub, sans Git

1. Ouvrez la page [GitHub du projet](https://github.com/Artifrix/ou-sont-les-etrusques).
2. Cliquez sur le bouton vert **Code**.
3. Cliquez sur **Download ZIP**.
4. Extrayez l'archive dans le dossier de votre choix.
5. Ouvrez un terminal dans le dossier extrait, puis vérifiez que le fichier `requirements.txt` s'y trouve.

### Option B — avec Git

Dans un terminal :

```powershell
git clone https://github.com/Artifrix/ou-sont-les-etrusques.git
cd ou-sont-les-etrusques
```

## 1.3. Créer un environnement virtuel

Un environnement virtuel isole les dépendances du projet. Depuis le dossier `ou-sont-les-etrusques` :

### Windows (PowerShell)

```powershell
python -3 -m venv .venv
.venv\Scripts\Activate.ps1
```

Si PowerShell bloque l'activation, utilisez plutôt :

```powershell
.venv\Scripts\python.exe -m pip install --upgrade pip
```

### macOS ou Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 1.4. Installer les dépendances

Après avoir activé l'environnement virtuel :

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Sous macOS ou Linux, utilisez `python` après activation de l'environnement virtuel.

## 1.5. Vérifier l'installation

```powershell
python -c "import pymupdf, rapidocr, onnxruntime; print('Installation OK')"
```

Si la commande affiche `Installation OK`, le projet est prêt.


# 2. Guide d'utilisation

1) Dans le dossier `data` du projet, déposez tout les pdfs que vous souhaitez analyser, les pdfs peuvent avoir une couche de texte ou être simplement composé d'images.
2) Lancer l'analyse de tout les pdfs ou un seul

*2.1) Tout les pdfs du dossier `data`*
```powershell
python -m src.pipeline    
```
*2.2) Un pdf en particulier*
```powershell
python -m src.pipeline --pdf "data/nom_du_catalogue.pdf"
```

3) Verifier que le terminal affiche quelque chose de similaire à ca:
```powershell
Moteur OCR : auto — 8 catalogue(s)                                                                           
  1845 Vente Canino.pdf                            →   89 entrées (n° 3..127, trous 36)  ⇒  output\structurize\1845 Vente Canino.csv
  1845 Vente Canino.pdf                            →    5 éléments étrusques  ⇒  output\filtered\1845 Vente Canino.csv
  ```

4) Les résultats de l'analyse se retrouvent dans le dossier `output`. Les fichiers sont répartis dans trois dossiers :

| Dossier | Contenu |
| --- | --- |
| `output/ocr/` | Texte extrait de chaque PDF par l'OCR, enregistré dans un fichier texte par catalogue. |
| `output/structurize/` | CSV structurés contenant les entrées détectées : `numero`, `section`, `sous_section` et `description`. |
| `output/filtered/` | CSV filtrés indiquant, pour chaque entrée, si elle est étrusque ou non. |


# 3. Détail du fonctionnement
