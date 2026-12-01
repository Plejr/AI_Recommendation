📚 Manhwa AI Manager

Webová aplikace pro správu přečtených korejských komiksů (manhwa) s integrovaným doporučovacím systémem poháněným umělou inteligencí. Projekt byl vytvořen jako kontejnerizovaná aplikace pro platformu Kuřim AI.

✨ Hlavní funkce

Uživatelské účty: Registrace a přihlášení s bezpečným hashováním hesel (werkzeug.security). Každý uživatel má svůj vlastní privátní seznam přečtených titulů.

AI Doporučení na míru: Na základě titulů, které uživatel ohodnotil 8 a více body, vybere AI model (gemma3:27b) 3 nové kousky z lokálního katalogu a česky zdůvodní, proč by se mu mohly líbit.

Hybridní databázová architektura:

PostgreSQL (Trvalá DB): Ukládá lokální katalog manhw stažený z Jikan API do perzistentního úložiště /data, aby se zbytečně nepřetěžovalo externí API.

SQLite (Dočasná DB): Ukládá uživatelské účty a historii čtení do /tmp/user_history.db (data se při restartu/redeployi vymažou pro čisté testování).

Moderní responzivní UI: Podpora přepínání mezi světlým (Light) a tmavým (Dark) režimem s uložením volby v prohlížeči a asynchronním načítáním AI odpovědí (AJAX) bez nutnosti obnovovat stránku.

🛠️ Použité technologie

Backend: Python 3.12, Flask

Databáze: PostgreSQL 16 (psycopg2-binary), SQLite3

AI Integrace: OpenAI Python SDK (napojeno na gemma3:27b)

Frontend: HTML5, CSS3 (CSS Grid, CSS Variables), Vanilla JavaScript (Fetch API)

Infrastruktura: Docker, Docker Compose

📁 Struktura projektu

.
├── app.py              # Hlavní aplikační logika, routy, práce s DB a HTML šablona
├── compose.yml         # Definice služeb (webová aplikace + PostgreSQL databáze)
├── Dockerfile          # Instrukce pro sestavení kontejneru s Python aplikací
├── requirements.txt    # Seznam Python knihoven
└── README.md           # Dokumentace projektu


🚀 Návod ke spuštění

1. Nasazení na server (Kuřim AI)

Server automaticky detekuje soubor compose.yml v kořenovém adresáři a injektuje potřebné proměnné prostředí (OPENAI_API_KEY, OPENAI_BASE_URL, PORT).

Nahrajte všechny soubory do kořene repozitáře.

V dashboardu Kuřim AI klikněte na Nasadit / Spustit.

Aplikace se spustí na přidělené doméně https://<vas-login>.kurim.ithope.eu.

2. Lokální spuštění (na vlastním PC)

Pro spuštění na lokálním počítači je nutné mít nainstalovaný Docker a Docker Compose.

Naklonujte repozitář:

git clone <url-vaseho-repozitare>
cd <nazev-slozky>


Nastavte proměnné prostředí:
Vytvořte v kořenovém adresáři soubor .env (tento soubor je v .gitignore a nesmí se nahrávat na GitHub) a vložte do něj své API údaje:

OPENAI_API_KEY=vas-tajny-api-klic
OPENAI_BASE_URL=https://kurim.ithope.eu/v1
SECRET_KEY=nahodny-tajny-retezec-pro-flask


Spusťte aplikaci přes Docker Compose:
(Poznámka: Pro lokální běh můžete v compose.yml upravit cestu PGDATA nebo namapovat lokální volume, aby Postgres měl kam zapisovat).

docker compose -f compose.yml up --build


Otevřete v prohlížeči:
Přejděte na adresu http://localhost:5000 (případně na port, který Docker přidělil kontejneru app).
