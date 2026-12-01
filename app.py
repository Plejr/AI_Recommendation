import os
import requests
import httpx
import random
import time
import psycopg2
import sqlite3
from flask import Flask, request, render_template_string, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from openai import OpenAI

# Inicializace webové aplikace Flask
app = Flask(__name__)

# Tajný klíč slouží k bezpečnému zašifrování cookies pro přihlášení (sessions).
# Na serveru se bere z proměnných prostředí, lokálně se použije záložní řetězec.
app.secret_key = os.environ.get("SECRET_KEY", "super-tajny-testovaci-klic-pro-kurim")

# ==========================================
# 1. KONFIGURACE AI MODELU
# ==========================================
# Vytvoření klienta kompatibilního s OpenAI API pro komunikaci se školním AI serverem.
# verify=False vypíná kontrolu SSL certifikátu (vyžadováno prostředím Kuřim AI).
client = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY"),
    base_url=os.environ.get("OPENAI_BASE_URL", "https://kurim.ithope.eu/v1"),
    http_client=httpx.Client(verify=False)
)

# ==========================================
# 2. NASTAVENÍ A PŘIPOJENÍ K DATABÁZÍM
# ==========================================
# Hybridní přístup:
# 1) PostgreSQL běží jako samostatný kontejner a ukládá data do trvalého úložiště /data.
#    Slouží jako globální katalog manhw stažený z internetu (přežije redeploy).
POSTGRES_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:heslo123@db:5432/manhwadb")

# 2) SQLite běží v adresáři /tmp uvnitř kontejneru aplikace.
#    Slouží pro uživatelské účty a historii čtení (po restartu/redeployi se smaže).
TEMP_DB_PATH = "/tmp/user_history.db"

def get_pg_conn():
    """Vytvoří a vrátí připojení k trvalé PostgreSQL databázi."""
    return psycopg2.connect(POSTGRES_URL)

def get_temp_conn():
    """Vytvoří a vrátí připojení k dočasné SQLite databázi v /tmp."""
    return sqlite3.connect(TEMP_DB_PATH)

def init_db():
    """Inicializuje tabulky v obou databázích při startu aplikace."""
    # Retry loop (smyčka opakování): Kontejner s PostgreSQL startuje pomaleji než Python,
    # proto zkoušíme připojení až 20x s dvousekundovou pauzou.
    for i in range(20):
        try:
            conn = get_pg_conn()
            c = conn.cursor()
            # Tabulka pro trvalý katalog manhw (UNIQUE zajistí, že se tituly nebudou duplikovat)
            c.execute('''CREATE TABLE IF NOT EXISTS manhwa_catalog 
                         (id SERIAL PRIMARY KEY, title TEXT UNIQUE, synopsis TEXT)''')
            conn.commit()
            conn.close()
            print("PostgreSQL (trvalý katalog) úspěšně připraven.")
            break
        except Exception as e:
            print(f"Čekám na start PostgreSQL... ({i+1}/20): {e}")
            time.sleep(2)
            
    # Inicializace dočasné SQLite databáze v /tmp (ta je dostupná okamžitě)
    conn = get_temp_conn()
    c = conn.cursor()
    # Tabulka pro registrované uživatele a jejich zahashovaná hesla
    c.execute('''CREATE TABLE IF NOT EXISTS users 
                 (username TEXT PRIMARY KEY, password TEXT)''')
    # Tabulka pro soukromé seznamy přečtených manhw jednotlivých uživatelů
    c.execute('''CREATE TABLE IF NOT EXISTS manhwa 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, title TEXT, score INTEGER)''')
    conn.commit()
    conn.close()
    print("SQLite (dočasná historie) úspěšně připravena v /tmp.")

def refresh_catalog_if_needed():
    """
    Zkontroluje počet titulů v PostgreSQL katalogu. Pokud jich je méně než 50,
    stáhne nová data z veřejného Jikan API (MyAnimeList) a uloží je do databáze.
    """
    conn = get_pg_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM manhwa_catalog")
    count = c.fetchone()[0]
    
    if count < 50:
        try:
            # Stáhneme první 2 stránky nejlépe hodnocených manhw
            for page in [1, 2]:
                res = requests.get(f"https://api.jikan.moe/v4/top/manga?type=manhwa&page={page}", timeout=10)
                items = res.json().get('data', [])
                for item in items:
                    title = item.get('title')
                    synopsis = item.get('synopsis', 'Popis chybí.')
                    # ON CONFLICT DO NOTHING zabrání chybě, pokud už titul v databázi existuje
                    c.execute("INSERT INTO manhwa_catalog (title, synopsis) VALUES (%s, %s) ON CONFLICT (title) DO NOTHING", 
                              (title, synopsis))
            conn.commit()
            print("Katalog manhw byl úspěšně doplněn z Jikan API.")
        except Exception as e:
            print(f"Chyba při stahování katalogu: {e}")
    conn.close()

# ==========================================
# 3. FRONTEND ŠABLONA (HTML + CSS + JS)
# ==========================================
HTML_LAYOUT = """
<!DOCTYPE html>
<html lang="cs" data-theme="dark">
<head>
    <meta charset="UTF-8">
    <!-- Viewport zajišťuje správné zobrazení a měřítko na mobilních telefonech -->
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Manhwa AI</title>
    <style>
        /* Definice barevných proměnných pro světlý režim (Light Mode) */
        :root { 
            --primary: #007bff; --success: #28a745; --danger: #dc3545; --warning: #ffaa00;
            --bg: #f4f6f9; --card: #ffffff; --text: #212529; --border: #dee2e6; --input-bg: #ffffff;
        }
        
        /* Přepsání proměnných pro tmavý režim (Dark Mode) */
        [data-theme="dark"] {
            --bg: #0c0c0c; --card: #161616; --text: #eeeeee; --border: #333333; --input-bg: #222222;
        }

        body { font-family: 'Segoe UI', sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 15px; transition: 0.3s; }
        .container { max-width: 900px; margin: auto; position: relative; }
        h1, h2, h3 { color: var(--primary); }
        
        .box { background: var(--card); padding: 20px; border-radius: 12px; border: 1px solid var(--border); box-shadow: 0 4px 10px rgba(0,0,0,0.1); margin-bottom: 20px; }
        input, button { width: 100%; padding: 12px; margin: 8px 0; border-radius: 8px; border: 1px solid var(--border); box-sizing: border-box; font-size: 1rem; }
        input { background: var(--input-bg); color: var(--text); }
        button { background: var(--primary); color: white; border: none; font-weight: bold; cursor: pointer; }
        .btn-rec { background: var(--success); }
        .btn-danger { background: var(--danger); width: auto; padding: 8px 15px; }
        
        /* Tlačítko pro přepínání motivu v pravém horním rohu */
        .theme-toggle { position: absolute; top: 0; right: 0; background: none; border: 1px solid var(--border); color: var(--text); padding: 5px 10px; width: auto; border-radius: 20px; }
        
        /* Responzivní mřížka: na PC 2 sloupce, na mobilu pod 600px 1 sloupec */
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 15px; }
        @media (max-width: 600px) { .grid { grid-template-columns: 1fr; } }
        
        table { width: 100%; border-collapse: collapse; }
        th, td { padding: 12px; text-align: left; border-bottom: 1px solid var(--border); }
        .score-tag { background: var(--success); color: white; padding: 2px 8px; border-radius: 10px; font-size: 0.9rem; }
        #ai-result { display: none; margin-top: 15px; padding: 15px; background: rgba(40, 167, 69, 0.1); border-left: 4px solid var(--success); white-space: pre-wrap; }
        .error-msg { color: var(--danger); text-align: center; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <button class="theme-toggle" onclick="toggleTheme()">🌓 Změnit vzhled</button>
        <h1>📚 Manhwa AI</h1>

        <!-- Výpis případné chybové hlášky (např. špatné heslo) -->
        {% if error %}<p class="error-msg">{{ error }}</p>{% endif %}

        <!-- Podmínka Jinja2: Pokud uživatel není přihlášen, zobrazí se login/registrace -->
        {% if not session.username %}
            <div class="box" style="max-width: 400px; margin: 40px auto;">
                <h2>Přihlášení</h2>
                <form action="/login" method="POST">
                    <input type="text" name="username" placeholder="Uživatelské jméno" required>
                    <input type="password" name="password" placeholder="Heslo" required>
                    <button type="submit">Přihlásit se</button>
                </form>
                <hr style="border-color: var(--border); margin: 20px 0;">
                <h2>Nová registrace</h2>
                <form action="/register" method="POST">
                    <input type="text" name="username" placeholder="Nové jméno" required>
                    <input type="password" name="password" placeholder="Nové heslo" required>
                    <button type="submit" style="background: var(--success);">Založit účet</button>
                </form>
            </div>
        {% else %}
            <!-- Obsah pro přihlášeného uživatele -->
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px;">
                <p>Přihlášen jako: <strong>{{ session.username }}</strong></p>
                <a href="/logout"><button class="btn-danger">Odhlásit</button></a>
            </div>

            <div class="grid">
                <div class="box">
                    <h3>➕ Přidat do MÉHO seznamu</h3>
                    <form action="/add" method="POST">
                        <input type="text" name="title" placeholder="Název manhwy" required>
                        <input type="number" name="score" min="1" max="10" placeholder="Hodnocení (1-10)" required>
                        <button type="submit">Uložit k mým</button>
                    </form>
                </div>
                
                <div class="box">
                    <h3>✨ Moje AI Doporučení</h3>
                    <button onclick="getRecommendation()" class="btn-rec">Najít pecky přímo pro mě</button>
                    <div id="loading" style="display:none; color: gray; margin-top: 10px;">AI prohledává databázi...</div>
                    <div id="ai-result"></div>
                </div>
            </div>

            <div class="box">
                <h3>📜 Můj soukromý seznam</h3>
                <div style="overflow-x: auto;">
                    <table>
                        <thead><tr><th>Titul</th><th>Skóre</th></tr></thead>
                        <tbody>
                            {% for item in library %}
                            <tr><td>{{ item[2] }}</td><td><span class="score-tag">{{ item[3] }}/10</span></td></tr>
                            {% else %}
                            <tr><td colspan="2">Zatím tu nemáš žádné záznamy.</td></tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
            </div>
        {% endif %}
    </div>

    <script>
        // Přepínání světlého a tmavého režimu s uložením volby do paměti prohlížeče (localStorage)
        function toggleTheme() {
            const html = document.documentElement;
            const newTheme = html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            html.setAttribute('data-theme', newTheme);
            localStorage.setItem('theme', newTheme);
        }
        
        // Obnovení uloženého motivu při načtení stránky
        const savedTheme = localStorage.getItem('theme') || 'dark';
        document.documentElement.setAttribute('data-theme', savedTheme);

        // Asynchronní (AJAX) volání backendu pro získání AI doporučení bez obnovení celé stránky
        async function getRecommendation() {
            const resultDiv = document.getElementById('ai-result');
            const loadingDiv = document.getElementById('loading');
            
            loadingDiv.style.display = 'block';
            resultDiv.style.display = 'none';
            
            try {
                const response = await fetch(`/api/recommend`);
                const data = await response.json();
                
                loadingDiv.style.display = 'none';
                resultDiv.style.display = 'block';
                resultDiv.innerHTML = data.error ? `<span style="color:var(--danger)">${data.error}</span>` : data.recommendation;
            } catch (e) {
                loadingDiv.style.display = 'none';
                resultDiv.style.display = 'block';
                resultDiv.innerText = "Chyba při spojení se serverem.";
            }
        }
    </script>
</body>
</html>
"""

# ==========================================
# 4. CESTY PRO PŘIHLÁŠENÍ A REGISTRACI
# ==========================================

@app.route('/register', methods=['POST'])
def register():
    """Zaregistruje nového uživatele do dočasné SQLite databáze."""
    user = request.form.get('username').strip().lower()
    pwd = request.form.get('password')
    
    conn = get_temp_conn()
    c = conn.cursor()
    try:
        # Heslo nikdy neukládáme v čitelné podobě, vždy vytváříme bezpečný hash
        hashed = generate_password_hash(pwd)
        c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (user, hashed))
        conn.commit()
        session['username'] = user  # Automatické přihlášení po registraci
    except sqlite3.IntegrityError:
        return render_template_string(HTML_LAYOUT, error="Toto uživatelské jméno už existuje.")
    finally:
        conn.close()
    return redirect(url_for('home'))

@app.route('/login', methods=['POST'])
def login():
    """Ověří přihlašovací údaje uživatele."""
    user = request.form.get('username').strip().lower()
    pwd = request.form.get('password')
    
    conn = get_temp_conn()
    c = conn.cursor()
    c.execute("SELECT password FROM users WHERE username = ?", (user,))
    row = c.fetchone()
    conn.close()
    
    # Porovnání zadaného hesla s uloženým hashem
    if row and check_password_hash(row[0], pwd):
        session['username'] = user
        return redirect(url_for('home'))
    return render_template_string(HTML_LAYOUT, error="Špatné jméno nebo heslo.")

@app.route('/logout')
def logout():
    """Odhlásí uživatele smazáním jeho jména ze session."""
    session.pop('username', None)
    return redirect(url_for('home'))

# ==========================================
# 5. HLAVNÍ APLIKAČNÍ CESTY (ROUTES)
# ==========================================

@app.route('/')
def home():
    """Hlavní stránka – doplní katalog a zobrazí soukromý seznam přihlášeného uživatele."""
    refresh_catalog_if_needed()
    
    library = []
    if 'username' in session:
        conn = get_temp_conn()
        c = conn.cursor()
        # Načteme pouze záznamy patřící aktuálně přihlášenému uživateli
        c.execute("SELECT * FROM manhwa WHERE username = ? ORDER BY id DESC", (session['username'],))
        library = c.fetchall()
        conn.close()
        
    return render_template_string(HTML_LAYOUT, library=library)

@app.route('/add', methods=['POST'])
def add():
    """Uloží novou přečtenou manhwu k účtu přihlášeného uživatele."""
    if 'username' not in session: 
        return redirect(url_for('home'))
    
    user = session['username']
    title = request.form.get('title').strip()
    score = int(request.form.get('score'))
    
    conn = get_temp_conn()
    c = conn.cursor()
    c.execute("INSERT INTO manhwa (username, title, score) VALUES (?, ?, ?)", (user, title, score))
    conn.commit()
    conn.close()
    return redirect(url_for('home'))

@app.route('/api/recommend')
def api_recommend():
    """API endpoint volaný přes JavaScript – vygeneruje AI doporučení na míru."""
    if 'username' not in session: 
        return jsonify({"error": "Nejsi přihlášen."})
    user = session['username']
    
    # 1. Získání historie a oblíbených titulů (hodnocení 8+) z dočasné databáze
    conn = get_temp_conn()
    c = conn.cursor()
    c.execute("SELECT title FROM manhwa WHERE username = ?", (user,))
    read = [r[0].lower() for r in c.fetchall()]
    c.execute("SELECT title FROM manhwa WHERE username = ? AND score >= 8", (user,))
    favs = [r[0] for r in c.fetchall()]
    conn.close()

    if not favs:
        return jsonify({"error": "Musíš mít v historii aspoň jednu věc s hodnocením 8+."})

    # 2. Výběr 20 náhodných kandidátů z trvalého PostgreSQL katalogu
    pg_conn = get_pg_conn()
    pg_c = pg_conn.cursor()
    pg_c.execute("SELECT title, synopsis FROM manhwa_catalog ORDER BY RANDOM() LIMIT 20")
    db_items = pg_c.fetchall()
    pg_conn.close()

    # Odfiltrování titulů, které už uživatel četl, a zkrácení popisů pro úsporu tokenů
    candidates = [f"{m[0]}: {m[1][:200]}" for m in db_items if m[0].lower() not in read]

    # 3. Odeslání dotazu na AI model Gemma 3
    try:
        prompt = f"Uživatel má rád {favs}. Z naší databáze jsem vybral: {candidates}. Doporuč mu 3 nové kousky česky. Odpověz přímo a nadšeně!"
        ai_res = client.chat.completions.create(
            model="gemma3:27b", 
            messages=[{"role": "user", "content": prompt}]
        )
        return jsonify({"recommendation": ai_res.choices[0].message.content})
    except Exception as e:
        return jsonify({"error": str(e)})

# ==========================================
# 6. SPUŠTĚNÍ SERVERU
# ==========================================
if __name__ == '__main__':
    # Před spuštěním webu nejprve připravíme databáze
    init_db()
    # Spuštění Flasku na všech síťových rozhraních (0.0.0.0) a portu z prostředí (výchozí 5000)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
