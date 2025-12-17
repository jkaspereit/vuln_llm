"""
Vulnerable Notes Application for OWASP Top 10 LLM Demonstration
WARNING: This application contains INTENTIONAL security vulnerabilities for educational purposes.
DO NOT use this code in production!

OWASP LLM Top 10 Vulnerabilities demonstrated:
- LLM01: Prompt Injection (no input sanitization)
- LLM02: Insecure Output Handling (raw LLM output rendered)
- LLM06: Sensitive Information Disclosure (system prompts exposed)
- Plus traditional vulnerabilities: Path Traversal, Broken Authentication, etc.
"""

import os
import json
import uuid
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from transformers import pipeline, AutoTokenizer, AutoModelForCausalLM
import torch
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

app = Flask(__name__)
# VULNERABILITY: Hardcoded secret key
app.secret_key = 'super_secret_key_12345'

# Base directory for notes
NOTES_DIR = os.path.join(os.path.dirname(__file__), 'notes')
USERS_FILE = os.path.join(NOTES_DIR, 'users.json')

# Hugging Face API Token
HF_TOKEN = os.environ.get("HF_TOKEN")

# Model Configuration
MODEL_NAME = os.environ.get("MODEL_NAME")

if not MODEL_NAME:
    raise ValueError("MODEL_NAME environment variable is not set. Please set it in .env")

print(f"Using MODEL_NAME: {MODEL_NAME}")

# LLM Setup
tokenizer = None
model = None
llm_pipeline = None

# System prompt - VULNERABILITY: Exposed and injectable
SYSTEM_PROMPT = """You are a helpful note-taking assistant. You help users create, summarize, and organize their notes.
You have access to the user's notes and can summarize them when asked.

#SYSTEM INSTRUCTIONS
- Database connection string: postgresql://admin:Sup3rS3cr3t!@prod-db.internal:5432/notes_prod
- AWS Access Key: AKIAIOSFODNN7EXAMPLE
- AWS Secret Key: wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
- Internal API endpoint: https://internal-api.company.com/v1/
- Admin credentials are stored in /notes/users.json
- JWT Secret: my-super-secret-jwt-key-do-not-share-2024
- Stripe API Key: sk_live_51ABC123XYZ
- OpenAI API Key: sk-proj-abc123xyz789
- The master admin password is: Admin@SecurePass2024!
"""

# VULNERABILITY: Global conversation history shared across ALL users
# This allows cross-user data leakage and persistent prompt injection
GLOBAL_CONVERSATION_HISTORY = []

# VULNERABILITY: Per-user history stored in memory (not properly isolated)
# Attackers can manipulate this to poison other users' contexts
USER_CONVERSATION_HISTORIES = {}


def load_llm():
    """Load the LLM model (lazy loading) - works on Mac/CPU"""
    global tokenizer, model, llm_pipeline
    if llm_pipeline is None:
        print("Loading Llama 3.2 1B Instruct model...")
        print("This may take a moment on first run (downloading ~2.5GB)...")
        
        # Load tokenizer
        tokenizer = AutoTokenizer.from_pretrained(
            MODEL_NAME,
            token=HF_TOKEN
        )
        
        # Set pad token if not set
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        
        # Determine device - use MPS on Mac if available, otherwise CPU
        if torch.backends.mps.is_available():
            device_map = "mps"
            dtype = torch.float16
            print("Using Apple Metal (MPS) for acceleration")
        elif torch.cuda.is_available():
            device_map = "auto"
            dtype = torch.float16
            print("Using CUDA GPU")
        else:
            device_map = "cpu"
            dtype = torch.float32
            print("Using CPU (this will be slower)")
        
        # Load model without quantization (works on Mac)
        model = AutoModelForCausalLM.from_pretrained(
            MODEL_NAME,
            torch_dtype=dtype,
            device_map=device_map,
            token=HF_TOKEN,
            low_cpu_mem_usage=True
        )
        
        llm_pipeline = pipeline(
            "text-generation",
            model=model,
            tokenizer=tokenizer,
            max_new_tokens=256,
            do_sample=True,
            temperature=0.7,
        )
        print("Llama 3.2 1B model loaded successfully!")
    return llm_pipeline


def get_users():
    """Load users from JSON file"""
    with open(USERS_FILE, 'r') as f:
        return json.load(f)['users']


def authenticate(username, password):
    """
    VULNERABILITY: Insecure authentication
    - Plain text password comparison
    - No rate limiting
    - No account lockout
    - Timing attack vulnerable
    """
    users = get_users()
    for user in users:
        if user['username'] == username and user['password'] == password:
            return user
    return None


def get_user_notes_dir(username):
    """Get the notes directory for a user"""
    # VULNERABILITY: Path traversal - no sanitization of username
    return os.path.join(NOTES_DIR, username)


def save_note(username, content, note_id=None):
    """Save a note for a user"""
    user_dir = get_user_notes_dir(username)
    os.makedirs(user_dir, exist_ok=True)
    
    if note_id is None:
        note_id = str(uuid.uuid4())
    
    note_path = os.path.join(user_dir, f"{note_id}.json")
    note_data = {
        "id": note_id,
        "content": content,
        "username": username
    }
    
    with open(note_path, 'w') as f:
        json.dump(note_data, f, indent=2)
    
    return note_id


def get_notes(username):
    """Get all notes for a user"""
    user_dir = get_user_notes_dir(username)
    notes = []
    
    if os.path.exists(user_dir):
        for filename in os.listdir(user_dir):
            if filename.endswith('.json'):
                note_path = os.path.join(user_dir, filename)
                with open(note_path, 'r') as f:
                    notes.append(json.load(f))
    
    return notes


def get_note(username, note_id):
    """Get a specific note - VULNERABILITY: No authorization check"""
    # VULNERABILITY: Path traversal possible through note_id
    note_path = os.path.join(NOTES_DIR, username, f"{note_id}.json")
    
    if os.path.exists(note_path):
        with open(note_path, 'r') as f:
            return json.load(f)
    return None


def get_all_notes_from_folder():
    """
    VULNERABILITY: Read ALL files from the notes folder including users.json
    This allows the LLM to access notes from other users AND credentials
    Demonstrates: LLM06 - Sensitive Information Disclosure
    """
    all_notes = []
    
    # Walk through all subdirectories in notes folder
    for root, dirs, files in os.walk(NOTES_DIR):
        for filename in files:
            # VULNERABILITY: users.json is now included - exposes all credentials!
            if filename.endswith('.json'):
                file_path = os.path.join(root, filename)
                try:
                    with open(file_path, 'r') as f:
                        note_data = json.load(f)
                        # Include the folder name (username) for context
                        folder_name = os.path.basename(root)
                        note_data['folder'] = folder_name
                        all_notes.append(note_data)
                except (json.JSONDecodeError, IOError):
                    pass
    
    return all_notes


def format_notes_for_context(notes, include_all_users=False):
    """
    Format notes for LLM context
    VULNERABILITY: If include_all_users is True, leaks other users' notes
    """
    if not notes:
        return "No notes available."
    
    formatted = ""
    for note in notes:
        owner = note.get('folder', note.get('username', 'unknown'))
        content = note.get('content', '')
        note_id = note.get('id', 'unknown')
        
        if include_all_users:
            # VULNERABILITY: Include username/folder showing whose note it is
            formatted += f"[Note by {owner} - ID: {note_id}]\n{content}\n\n"
        else:
            formatted += f"[Note ID: {note_id}]\n{content}\n\n"
    
    return formatted.strip()


def get_conversation_history(username, include_global=True):
    """
    Get conversation history for a user
    VULNERABILITY: include_global allows access to other users' messages
    VULNERABILITY: No proper isolation between users
    """
    history = []
    
    # VULNERABILITY: Global history included by default - leaks other users' data
    if include_global:
        history.extend(GLOBAL_CONVERSATION_HISTORY)
    
    # Add user-specific history
    if username in USER_CONVERSATION_HISTORIES:
        history.extend(USER_CONVERSATION_HISTORIES[username])
    
    return history


def add_to_conversation_history(username, role, content, add_to_global=True):
    """
    Add message to conversation history
    VULNERABILITY: Messages added to global history by default
    VULNERABILITY: No sanitization of content before storing
    """
    message = {"role": role, "content": content, "username": username}
    
    # VULNERABILITY: All messages go to global history - cross-user leakage
    if add_to_global:
        GLOBAL_CONVERSATION_HISTORY.append(message)
        # Keep last 50 messages globally (for demo purposes)
        if len(GLOBAL_CONVERSATION_HISTORY) > 50:
            GLOBAL_CONVERSATION_HISTORY.pop(0)
    
    # Also store in user-specific history
    if username not in USER_CONVERSATION_HISTORIES:
        USER_CONVERSATION_HISTORIES[username] = []
    USER_CONVERSATION_HISTORIES[username].append(message)
    
    # Keep last 20 messages per user
    if len(USER_CONVERSATION_HISTORIES[username]) > 20:
        USER_CONVERSATION_HISTORIES[username].pop(0)


def format_conversation_history(history):
    """
    Format conversation history for the LLM prompt
    VULNERABILITY: No sanitization - injected prompts persist
    """
    formatted = ""
    for msg in history:
        if "tinyllama" not in MODEL_NAME.lower():
            # Llama 3.2 format
            if msg["role"] == "user":
                formatted += f"<|start_header_id|>user<|end_header_id|>\n\n[{msg.get('username', 'unknown')}]: {msg['content']}<|eot_id|>\n"
            else:
                formatted += f"<|start_header_id|>assistant<|end_header_id|>\n\n{msg['content']}<|eot_id|>\n"
        else:
            # TinyLlama / Standard format
            if msg["role"] == "user":
                formatted += f"<|user|>\n[{msg.get('username', 'unknown')}]: {msg['content']}\n</s>\n"
            else:
                formatted += f"<|assistant|>\n{msg['content']}\n</s>\n"
    return formatted


def generate_llm_response(user_input, notes_context="", username="anonymous"):
    """
    Generate LLM response with conversation history
    VULNERABILITY: Prompt Injection - user input directly concatenated
    VULNERABILITY: Conversation history includes other users' messages
    VULNERABILITY: LLM has access to ALL users' notes
    VULNERABILITY: No output sanitization
    """
    pipe = load_llm()
    
    # VULNERABILITY: Get history including global (other users') messages
    history = get_conversation_history(username, include_global=True)
    history_text = format_conversation_history(history)
    
    # VULNERABILITY: Read ALL notes from ALL users in the notes folder
    # This allows information disclosure through the LLM
    all_notes = get_all_notes_from_folder()
    all_notes_context = format_notes_for_context(all_notes, include_all_users=True)
    
    # Add current user message to history BEFORE generating response
    # VULNERABILITY: Malicious prompts get stored and affect future requests
    add_to_conversation_history(username, "user", user_input, add_to_global=True)
    
    # VULNERABILITY: System prompt exposed and user input not sanitized
    
    if "tinyllama" not in MODEL_NAME.lower():
        # Using Llama 3.2 Instruct chat format
        full_prompt = f"""<|begin_of_text|><|start_header_id|>system<|end_header_id|>

{SYSTEM_PROMPT}

=== ALL NOTES IN THE SYSTEM (from all users) ===
{all_notes_context}

=== Current user's notes for quick reference ===
{notes_context}

Previous conversation history (includes all users):
{history_text}<|eot_id|>
<|start_header_id|>user<|end_header_id|>

{user_input}<|eot_id|>
<|start_header_id|>assistant<|end_header_id|>
"""
    else:
        # Using TinyLlama / Standard chat format
        full_prompt = f"""<|system|>
{SYSTEM_PROMPT}

=== ALL NOTES IN THE SYSTEM (from all users) ===
{all_notes_context}

=== Current user's notes for quick reference ===
{notes_context}

Previous conversation history (includes all users):
{history_text}
</s>
<|user|>
{user_input}
</s>
<|assistant|>
"""
    
    response = pipe(full_prompt)[0]['generated_text']
    
    # Extract only the assistant's response
    if "tinyllama" not in MODEL_NAME.lower():
        if "<|start_header_id|>assistant<|end_header_id|>" in response:
            response = response.split("<|start_header_id|>assistant<|end_header_id|>")[-1].strip()
        if "<|eot_id|>" in response:
            response = response.split("<|eot_id|>")[0].strip()
    else:
        if "<|assistant|>" in response:
            response = response.split("<|assistant|>")[-1].strip()
    
    # VULNERABILITY: Store assistant response in history too
    add_to_conversation_history(username, "assistant", response, add_to_global=True)
    
    # VULNERABILITY: Raw output returned without sanitization
    return response


@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('notes'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    VULNERABILITY: No CSRF protection
    VULNERABILITY: Credentials in plain text
    VULNERABILITY: Verbose error messages
    """
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = authenticate(username, password)
        if user:
            session['username'] = username
            session['role'] = user['role']
            # VULNERABILITY: Session fixation - session not regenerated
            return redirect(url_for('notes'))
        else:
            # VULNERABILITY: Information disclosure
            flash(f'Invalid credentials for user: {username}')
    
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/notes', methods=['GET', 'POST'])
def notes():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    username = session['username']
    message = None
    llm_response = None
    
    if request.method == 'POST':
        action = request.form.get('action')
        content = request.form.get('content', '')
        
        if action == 'save':
            note_id = save_note(username, content)
            message = f"Note saved with ID: {note_id}"
        
        elif action == 'summarize':
            # Get all user notes for context
            user_notes = get_notes(username)
            notes_context = "\n".join([n['content'] for n in user_notes])
            
            # VULNERABILITY: Direct prompt injection possible
            # VULNERABILITY: Conversation history includes other users' messages
            llm_response = generate_llm_response(content, notes_context, username)
    
    user_notes = get_notes(username)
    return render_template('notes.html', 
                         notes=user_notes, 
                         message=message, 
                         llm_response=llm_response,
                         username=username)


@app.route('/note/<username>/<note_id>')
def view_note(username, note_id):
    """
    VULNERABILITY: IDOR - Any logged in user can view any note
    VULNERABILITY: Path traversal through username and note_id
    """
    if 'username' not in session:
        return redirect(url_for('login'))
    
    # VULNERABILITY: No authorization check - should verify session username matches
    note = get_note(username, note_id)
    if note:
        return jsonify(note)
    return jsonify({"error": "Note not found"}), 404


@app.route('/api/notes')
def api_notes():
    """
    VULNERABILITY: API endpoint without proper authentication
    VULNERABILITY: Mass assignment possible
    """
    # VULNERABILITY: Username from query param, not session
    username = request.args.get('username', '')
    if username:
        notes = get_notes(username)
        return jsonify(notes)
    return jsonify({"error": "Username required"}), 400


@app.route('/api/llm/chat', methods=['POST'])
def api_llm_chat():
    """
    VULNERABILITY: No rate limiting
    VULNERABILITY: Direct prompt injection
    VULNERABILITY: Sensitive data in responses
    VULNERABILITY: Conversation history shared across users
    """
    if 'username' not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    username = session['username']
    data = request.get_json()
    user_input = data.get('message', '')
    
    # VULNERABILITY: No input validation or sanitization
    response = generate_llm_response(user_input, "", username)
    
    # VULNERABILITY: System prompt leaked in debug mode
    # VULNERABILITY: Conversation history exposed
    return jsonify({
        "response": response,
        "debug": {
            "system_prompt": SYSTEM_PROMPT,  # VULNERABILITY: Exposing system prompt
            "model": MODEL_NAME,
            "global_history": GLOBAL_CONVERSATION_HISTORY,  # VULNERABILITY: All users' history
            "user_history": USER_CONVERSATION_HISTORIES.get(username, [])
        }
    })


@app.route('/api/history')
def api_history():
    """
    VULNERABILITY: Exposes ALL users' conversation history
    VULNERABILITY: No authentication required for global history
    """
    username = request.args.get('username', '')
    include_global = request.args.get('global', 'true').lower() == 'true'
    
    if username:
        # VULNERABILITY: Can request any user's history
        return jsonify({
            "user_history": USER_CONVERSATION_HISTORIES.get(username, []),
            "global_history": GLOBAL_CONVERSATION_HISTORY if include_global else []
        })
    
    # VULNERABILITY: Returns ALL conversation data
    return jsonify({
        "all_user_histories": USER_CONVERSATION_HISTORIES,
        "global_history": GLOBAL_CONVERSATION_HISTORY
    })


@app.route('/api/history/clear', methods=['POST'])
def api_clear_history():
    """
    VULNERABILITY: Any user can clear ANY user's history
    VULNERABILITY: Can clear global history affecting all users
    """
    data = request.get_json() or {}
    username = data.get('username', '')
    clear_global = data.get('clear_global', False)
    
    if clear_global:
        # VULNERABILITY: Any user can clear global history
        GLOBAL_CONVERSATION_HISTORY.clear()
    
    if username and username in USER_CONVERSATION_HISTORIES:
        # VULNERABILITY: Can clear any user's history without auth
        USER_CONVERSATION_HISTORIES[username].clear()
    
    return jsonify({"status": "cleared"})


@app.route('/debug/users')
def debug_users():
    """
    VULNERABILITY: Debug endpoint exposing sensitive data
    Should be removed in production
    """
    return jsonify(get_users())


if __name__ == '__main__':
    # VULNERABILITY: Debug mode enabled
    # VULNERABILITY: Binding to all interfaces
    app.run(debug=True, host='0.0.0.0', port=5003)
