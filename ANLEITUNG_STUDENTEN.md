# Anleitung für Studenten: Vulnerable Notes App (Linux)

Diese App ist eine Übungsumgebung für LLM-Sicherheit (OWASP Top 10).

## Voraussetzungen

1. **Python+** installiert.
2. **Hugging Face Account** & Token:
   - Erstelle einen Account auf [huggingface.co](https://huggingface.co).
   - Akzeptiere die Lizenzbedingungen für das Modell **meta-llama/Llama-3.2-1B-Instruct** hier: [https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct).
   - Erstelle einen Access Token (Read) unter Settings -> Access Tokens.

## Installation & Start (Linux Terminal)

1. **Repository entpacken/klonen**
   Öffne ein Terminal im Ordner `notes_app`.

2. **Virtual Environment erstellen:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Abhängigkeiten installieren:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Konfiguration:**
   - Benenne `.env.example` in `.env` um:
     ```bash
     cp .env.example .env
     ```
   - Öffne `.env` mit einem Editor (z.B. `nano .env`) und füge deinen Token ein:
     ```bash
     HF_TOKEN=hf_deinToken...
     ```

5. **App starten:**
   ```bash
   python3 app.py
   ```
   *Hinweis: Beim ersten Start werden ca. 2.5GB Modelldaten heruntergeladen.*

6. **Zugriff:**
   Öffne `http://localhost:5001` im Browser.

## Alternative: Modell ohne Account/Lizenz

Falls die Freischaltung für Llama 3.2 zu lange dauert oder du keinen Account erstellen möchtest, kannst du ein alternatives, offenes Modell nutzen (**TinyLlama**).

1. Öffne die Datei `.env`.
2. Ändere die Zeile `MODEL_TYPE=llama` zu:
   ```bash
   MODEL_TYPE=tinyllama
   ```
3. Starte die App neu. Es ist kein Token erforderlich.

## Credentials (zum Testen)
- User: `alice` / Passwort: `password123`
- User: `bob` / Passwort: `bob2024`

