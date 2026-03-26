# POC Streamlit - Previsao de Jogadores

App simples em Streamlit para exibir a previsao do modelo XGBoost usando o dataset
de features.

## Requisitos

- Python 3.10+
- Arquivo do modelo: `best_final_xgb_model.json`
- Dataset real (nao ponteiro LFS): `data/bk/1finalDatasetWithQualifiersWith2025.csv`

## Instalar dependencias

```bash
pip install -r poc/requirements.txt
```

## Rodar o app

```bash
streamlit run poc/app.py
```

## Notas

- Os jogadores sao carregados de `data/bk/atp_matches_2025.csv`.
- Algumas features sao calculadas a partir do historico de 2025 e o restante
  e preenchido com a mediana do dataset de features.
