import sys
from playwright.sync_api import sync_playwright
import json
import time

def scrape_gmaps(query, max_results):
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="pt-BR")
        page = context.new_page()
        
        try:
            print(f"Navigating to Google Maps for query: {query}")
            page.goto(f"https://www.google.com/maps/search/{query.replace(' ', '+')}")
            page.wait_for_selector('div[role="feed"]', timeout=10000)
            
            # Scroll to load more
            for _ in range(5):
                page.mouse.wheel(0, 10000)
                time.sleep(2)
                
            # Get elements
            items = page.query_selector_all('div[role="feed"] > div > div[jsaction]')
            
            for item in items:
                if len(results) >= max_results:
                    break
                try:
                    # Very basic extraction. Google Maps DOM changes often.
                    # Getting the text and trying to parse it
                    text = item.inner_text()
                    if text and len(text.strip()) > 10:
                        lines = text.split('\n')
                        name = lines[0] if len(lines) > 0 else ""
                        # Phone usually has format like (XX) XXXX-XXXX
                        phone = ""
                        address = ""
                        for line in lines:
                            if '(' in line and ')' in line and '-' in line:
                                phone = line
                            elif 'R.' in line or 'Av.' in line or 'Rua' in line or '-' in line:
                                address = line
                        if name and phone:
                            results.append({"Nome": name, "Endereco": address, "Telefone": phone})
                except:
                    pass
        except Exception as e:
            print(f"Error scraping {query}: {e}")
        finally:
            browser.close()
            
    return results

def main():
    queries = {
        "Marinas": [("Marina litoral de Sao Paulo", 10), ("Marina litoral Rio de Janeiro", 10), ("Marina litoral Santa Catarina", 10)],
        "Clinicas_Medicas": [("Clinica medica Sao Jose dos Campos", 20), ("Clinica medica Taubate", 20), ("Clinica medica Jacarei", 20)],
        "Dentistas": [("Dentista Sao Jose dos Campos", 20), ("Dentista Taubate", 20), ("Dentista Jacarei", 20)],
        "Lojas_Veiculos": [("Loja de veiculos Sao Jose dos Campos", 25), ("Loja de veiculos Taubate", 25), ("Loja de veiculos Caraguatatuba", 25), ("Loja de veiculos Ubatuba", 25)]
    }
    
    all_data = {k: [] for k in queries.keys()}
    
    for category, cat_queries in queries.items():
        for query, count in cat_queries:
            print(f"Scraping category {category}, query: {query}")
            res = scrape_gmaps(query, count)
            all_data[category].extend(res)
            
    with open("prospeccao_dados_gmaps.json", "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)
    print("Scraping finished. Data saved to prospeccao_dados_gmaps.json")

if __name__ == "__main__":
    main()
