import requests
from bs4 import BeautifulSoup
import pandas as pd
import time

# URL da página principal do Charting Project
BASE_URL = "https://www.tennisabstract.com/charting/"

def get_match_links(main_url):
    """Raspa a página principal para pegar os links de todas as partidas listadas."""
    print(f"Acessando {main_url}...")
    try:
        response = requests.get(main_url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        
        match_links = []
        # Procura por links que parecem ser de partidas (geralmente dentro de uma lista ou tabela específica)
        # Ajuste o seletor conforme a estrutura exata se necessário. 
        # Baseado no vídeo, os links estão soltos na página após "Charted ATP and WTA Matches"
        
        for link in soup.find_all('a', href=True):
            href = link['href']
            # Filtra links que parecem ser de partidas (contém data e nomes) e evita links internos de navegação
            if 'charting' in href and '.html' in href and href != main_url:
                full_url = href if href.startswith('http') else f"https://www.tennisabstract.com{href}"
                match_links.append(full_url)
        
        # Remove duplicatas
        return list(set(match_links))
    except Exception as e:
        print(f"Erro ao acessar a página principal: {e}")
        return []

def scrape_match_data(match_url):
    """Entra em uma URL de partida e extrai as tabelas de estatísticas."""
    print(f"Raspando partida: {match_url}")
    try:
        response = requests.get(match_url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        
        match_data = []
        
        # Tenta encontrar a tabela de estatísticas. 
        # Baseado na imagem, ela tem classes ou headers específicos.
        # Vamos procurar todas as tabelas e identificar a correta pelos cabeçalhos.
        tables = soup.find_all('table')
        
        target_headers = ["A%", "DF%", "1stIn", "RPW%"] # Colunas chave para identificar a tabela
        
        for table in tables:
            headers = [th.get_text(strip=True) for th in table.find_all('th')]
            
            # Verifica se é a tabela certa
            if any(h in headers for h in target_headers):
                # Extrai o título da partida ou nomes das jogadoras da página
                title = soup.find('h2') or soup.find('h1')
                match_name = title.get_text(strip=True) if title else "Unknown Match"
                
                rows = table.find_all('tr')
                current_section = "Overview" # Default section
                
                # Cabeçalho da tabela para o CSV
                col_names = ["Match", "Section", "Player"] + headers[1:] # Assume que a primeira coluna é Player vazio ou similar
                
                for row in rows[1:]: # Pula o header
                    cells = row.find_all(['td', 'th'])
                    row_data = [cell.get_text(strip=True) for cell in cells]
                    
                    if not row_data: continue
                    
                    # Detecta linhas de separação de Sets (ex: "SET 1")
                    if len(row_data) == 1 or "SET" in row_data[0].upper():
                        current_section = row_data[0]
                        continue
                    
                    # Adiciona os dados se for uma linha de estatística
                    # Ajuste: A primeira célula geralmente é o nome do jogador
                    if len(row_data) >= len(headers): 
                         # Estrutura: [Match URL, Section, Player, Stats...]
                        clean_row = [match_name, current_section] + row_data
                        match_data.append(clean_row)
                        
                # Se achou a tabela e extraiu dados, retorna um DataFrame
                if match_data:
                    return pd.DataFrame(match_data, columns=["Match Title", "Section"] + headers)

        return None
    except Exception as e:
        print(f"Erro ao raspar {match_url}: {e}")
        return None

# --- Fluxo Principal ---
all_matches_df = pd.DataFrame()
links = get_match_links(BASE_URL)

print(f"Encontrados {len(links)} links de partidas.")

# Limite para teste (remova o [:5] para raspar tudo)
for i, link in enumerate(links[:5]): 
    df_match = scrape_match_data(link)
    if df_match is not None:
        all_matches_df = pd.concat([all_matches_df, df_match], ignore_index=True)
    
    # Pausa para não sobrecarregar o servidor (Boa prática de scraping)
    time.sleep(1)

# Salvar
if not all_matches_df.empty:
    all_matches_df.to_csv("tennis_abstract_all_matches.csv", index=False)
    print("Scraping concluído! Arquivo salvo: tennis_abstract_all_matches.csv")
else:
    print("Nenhum dado foi extraído.")