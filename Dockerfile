# Základní odlehčený obraz s Pythonem 3.12
FROM python:3.12-slim

# Nastavení pracovní složky uvnitř kontejneru
WORKDIR /app

# Zkopírování seznamu knihoven a jejich instalace bez ukládání cache (šetří místo)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Zkopírování zdrojového kódu aplikace do kontejneru
COPY . .

# Informace o portu, na kterém aplikace naslouchá
EXPOSE 5000

# Příkaz pro spuštění aplikace po startu kontejneru
CMD ["python", "app.py"]
