# Agent ZIP Studio

Sistema a più agenti con memoria persistente (`STATE.md` ed `ERRORS.md`), separazione tra cartella `original/` e `modified/`, selezione automatica dei file rilevanti e fallback tra provider AI (Gemini, Groq, OpenRouter).

## Installazione

```bash
pip install -r requirements.txt
cp .env.example .env
# Inserisci almeno una API key dentro .env
# Inizializza da repository GitHub
python cli.py init --github [https://github.com/UTENTE/REPO_APP.git](https://github.com/UTENTE/REPO_APP.git)

# Oppure inizializza da file .zip
python cli.py init --zip ./mia_app.zip

# Esegui una modifica con selezione automatica dei file
python cli.py run --task "Aggiungi gestione errori e valida gli input" --error "Logcat: NullPointerException..."

# Esporta zip finale e patch diff
python cli.py export --out-zip ./app_modificata.zip --out-patch ./changes.patch
