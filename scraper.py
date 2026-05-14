import time
import json
from duckduckgo_search import DDGS

ddgs = DDGS()

def search_places(query, max_results):
    results = []
    print(f"Searching for: {query}")
    try:
        # DDGS maps search can be paginated or we just fetch up to max_results
        res = ddgs.maps(query, place="Brazil", max_results=max_results)
        for r in res:
            results.append({
                "Nome": r.get("title", ""),
                "Endereco": r.get("address", ""),
                "Telefone": r.get("phone", "")
            })
    except Exception as e:
        print(f"Error searching {query}: {e}")
    return results

def main():
    all_data = {
        "Marinas": [],
        "Clinicas_Medicas": [],
        "Dentistas": [],
        "Lojas_Veiculos": []
    }

    # 1. 30 Marinas (various states)
    states = ["SP", "RJ", "ES", "BA", "SC", "PR", "RS"] # Subset to get ~30
    for state in states:
        res = search_places(f"Marina {state}", 5)
        all_data["Marinas"].extend(res)
        if len(all_data["Marinas"]) >= 30:
            break
        time.sleep(2)
    
    # 2. 60 Clinicas medicas (Vale do Paraíba)
    cities_vale = ["São José dos Campos", "Taubaté", "Jacareí", "Guaratinguetá", "Pindamonhangaba", "Lorena", "Cruzeiro", "Caçapava"]
    for city in cities_vale:
        res = search_places(f"Clinica médica {city}", 10)
        all_data["Clinicas_Medicas"].extend(res)
        if len(all_data["Clinicas_Medicas"]) >= 60:
            break
        time.sleep(2)
        
    # 3. 60 Dentistas (Vale do Paraíba)
    for city in cities_vale:
        res = search_places(f"Dentista {city}", 10)
        all_data["Dentistas"].extend(res)
        if len(all_data["Dentistas"]) >= 60:
            break
        time.sleep(2)
        
    # 4. 100 Lojas de veiculos (Vale do Paraíba e Litoral Norte)
    cities_litoral = ["Caraguatatuba", "Ubatuba", "São Sebastião", "Ilhabela"]
    all_cities_veiculos = cities_vale + cities_litoral
    for city in all_cities_veiculos:
        res = search_places(f"Loja de veículos carros {city}", 10)
        all_data["Lojas_Veiculos"].extend(res)
        if len(all_data["Lojas_Veiculos"]) >= 100:
            break
        time.sleep(2)
        
    # Save to JSON
    with open("prospeccao_dados.json", "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)
    print("Scraping finished. Data saved to prospeccao_dados.json")

if __name__ == "__main__":
    main()
