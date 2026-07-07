from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

try:
    import xgboost as xgb
except ImportError:  # pragma: no cover - handled in UI
    xgb = None


REPO_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = REPO_ROOT / "models" / "2best_xgb_model.json"
FEATURES_PATH = REPO_ROOT / "data" / "bk" / "1finalDatasetWithQualifiersWith2025.csv"
MATCHES_PATH = REPO_ROOT / "data" / "bk" / "atp_matches_2025.csv"
RESULT_COL = "RESULT"


def is_lfs_pointer(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8") as f:
            first_line = f.readline().strip()
        return first_line.startswith("version https://git-lfs.github.com/spec/v1")
    except OSError:
        return False


@st.cache_resource
def load_model(path: Path):
    booster = xgb.Booster()
    booster.load_model(str(path))
    return booster


@st.cache_data
def load_features(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


@st.cache_data
def load_matches(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["tourney_date"] = pd.to_datetime(df["tourney_date"], format="%Y%m%d", errors="coerce")
    return df


def safe_div(numerator, denominator):
    return np.where(denominator > 0, numerator / denominator, np.nan)


@st.cache_data
def build_player_matches(matches: pd.DataFrame) -> pd.DataFrame:
    winner_cols = {
        "winner_name": "player",
        "loser_name": "opponent",
        "winner_age": "age",
        "winner_rank": "rank",
        "winner_ht": "height",
        "w_ace": "ace",
        "w_df": "df",
        "w_svpt": "svpt",
        "w_1stIn": "first_in",
        "w_1stWon": "first_won",
        "w_2ndWon": "second_won",
        "w_bpSaved": "bp_saved",
        "w_bpFaced": "bp_faced",
        "l_ace": "opp_ace",
        "l_df": "opp_df",
        "l_svpt": "opp_svpt",
        "l_1stIn": "opp_first_in",
        "l_1stWon": "opp_first_won",
        "l_2ndWon": "opp_second_won",
        "l_bpSaved": "opp_bp_saved",
        "l_bpFaced": "opp_bp_faced",
    }
    loser_cols = {
        "loser_name": "player",
        "winner_name": "opponent",
        "loser_age": "age",
        "loser_rank": "rank",
        "loser_ht": "height",
        "l_ace": "ace",
        "l_df": "df",
        "l_svpt": "svpt",
        "l_1stIn": "first_in",
        "l_1stWon": "first_won",
        "l_2ndWon": "second_won",
        "l_bpSaved": "bp_saved",
        "l_bpFaced": "bp_faced",
        "w_ace": "opp_ace",
        "w_df": "opp_df",
        "w_svpt": "opp_svpt",
        "w_1stIn": "opp_first_in",
        "w_1stWon": "opp_first_won",
        "w_2ndWon": "opp_second_won",
        "w_bpSaved": "opp_bp_saved",
        "w_bpFaced": "opp_bp_faced",
    }

    base_cols = [
        "tourney_date",
        "surface",
        "draw_size",
        "round",
        "best_of",
    ]

    winner_df = matches[base_cols + list(winner_cols.keys())].rename(columns=winner_cols)
    winner_df["is_win"] = 1

    loser_df = matches[base_cols + list(loser_cols.keys())].rename(columns=loser_cols)
    loser_df["is_win"] = 0

    df = pd.concat([winner_df, loser_df], ignore_index=True)

    numeric_cols = [
        "age",
        "rank",
        "height",
        "ace",
        "df",
        "svpt",
        "first_in",
        "first_won",
        "second_won",
        "bp_saved",
        "bp_faced",
        "opp_ace",
        "opp_df",
        "opp_svpt",
        "opp_first_in",
        "opp_first_won",
        "opp_second_won",
        "opp_bp_saved",
        "opp_bp_faced",
        "draw_size",
        "best_of",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["ace_rate"] = safe_div(df["ace"], df["svpt"])
    df["df_rate"] = safe_div(df["df"], df["svpt"])
    df["first_in_rate"] = safe_div(df["first_in"], df["svpt"])
    df["first_won_rate"] = safe_div(df["first_won"], df["first_in"])
    df["second_in"] = df["svpt"] - df["first_in"]
    df["second_won_rate"] = safe_div(df["second_won"], df["second_in"])
    df["bp_saved_rate"] = safe_div(df["bp_saved"], df["bp_faced"])

    df["opp_second_in"] = df["opp_svpt"] - df["opp_first_in"]
    df["ret_1st_won_rate"] = 1 - safe_div(df["opp_first_won"], df["opp_first_in"])
    df["ret_2nd_won_rate"] = 1 - safe_div(df["opp_second_won"], df["opp_second_in"])
    df["ret_ace_against_rate"] = safe_div(df["opp_ace"], df["opp_svpt"])
    df["rpw_rate"] = safe_div(
        df["opp_svpt"] - df["opp_first_won"] - df["opp_second_won"], df["opp_svpt"]
    )

    df["points_won"] = df["first_won"] + df["second_won"] + (
        df["opp_svpt"] - df["opp_first_won"] - df["opp_second_won"]
    )
    df["points_total"] = df["svpt"] + df["opp_svpt"]
    df["total_pts_won_rate"] = safe_div(df["points_won"], df["points_total"])

    df["points_lost"] = df["points_total"] - df["points_won"]
    df["dominance_ratio"] = safe_div(df["points_won"], df["points_lost"])

    df["bp_conv_rate"] = safe_div(
        df["opp_bp_faced"] - df["opp_bp_saved"], df["opp_bp_faced"]
    )

    return df


def latest_value(series: pd.Series):
    series = series.dropna()
    if series.empty:
        return None
    return series.iloc[-1]


def summarize_last_n(df: pd.DataFrame, n: int) -> dict:
    window = df.tail(n)
    if window.empty:
        return {
            "count": 0,
            "win_rate": None,
            "ace_rate": None,
            "df_rate": None,
            "first_in_rate": None,
            "first_won_rate": None,
            "second_won_rate": None,
            "bp_saved_rate": None,
            "bp_conv_rate": None,
            "ret_1st_won_rate": None,
            "ret_2nd_won_rate": None,
            "ret_ace_against_rate": None,
            "rpw_rate": None,
            "total_pts_won_rate": None,
            "dominance_ratio": None,
        }
    return {
        "count": len(window),
        "win_rate": float(window["is_win"].mean()),
        "ace_rate": float(window["ace_rate"].mean()),
        "df_rate": float(window["df_rate"].mean()),
        "first_in_rate": float(window["first_in_rate"].mean()),
        "first_won_rate": float(window["first_won_rate"].mean()),
        "second_won_rate": float(window["second_won_rate"].mean()),
        "bp_saved_rate": float(window["bp_saved_rate"].mean()),
        "bp_conv_rate": float(window["bp_conv_rate"].mean()),
        "ret_1st_won_rate": float(window["ret_1st_won_rate"].mean()),
        "ret_2nd_won_rate": float(window["ret_2nd_won_rate"].mean()),
        "ret_ace_against_rate": float(window["ret_ace_against_rate"].mean()),
        "rpw_rate": float(window["rpw_rate"].mean()),
        "total_pts_won_rate": float(window["total_pts_won_rate"].mean()),
        "dominance_ratio": float(window["dominance_ratio"].mean()),
    }


def build_player_stats(player_matches: pd.DataFrame, player: str, surface: str) -> dict | None:
    df = player_matches[player_matches["player"] == player].copy()
    if surface != "All":
        df = df[df["surface"] == surface]
    df = df.sort_values("tourney_date")
    if df.empty:
        return None

    stats = {
        "age": latest_value(df["age"]),
        "rank": latest_value(df["rank"]),
        "height": latest_value(df["height"]),
        "windows": {},
    }
    for n in [3, 10, 25, 50, 100]:
        stats["windows"][n] = summarize_last_n(df, n)
    return stats


def h2h_diff(matches: pd.DataFrame, player_1: str, player_2: str, surface: str) -> int:
    mask = (
        (matches["winner_name"] == player_1) & (matches["loser_name"] == player_2)
    ) | ((matches["winner_name"] == player_2) & (matches["loser_name"] == player_1))
    subset = matches[mask]
    if surface != "All":
        subset = subset[subset["surface"] == surface]
    if subset.empty:
        return 0
    p1_wins = (subset["winner_name"] == player_1).sum()
    p2_wins = (subset["winner_name"] == player_2).sum()
    return int(p1_wins - p2_wins)


def set_feature(features: dict, name: str, value) -> None:
    if name not in features:
        return
    if value is None:
        return
    try:
        if np.isfinite(value):
            features[name] = float(value)
    except Exception:
        return


def diff_value(a, b):
    if a is None or b is None:
        return None
    if np.isnan(a) or np.isnan(b):
        return None
    return a - b


def main() -> None:
    st.set_page_config(page_title="POC Previsao de Jogadores", layout="centered")
    st.title("POC: Previsao de Jogadores")
    st.caption("Selecione dois jogadores e veja o resultado previsto pelo modelo.")

    if xgb is None:
        st.error("XGBoost nao esta instalado. Instale com: pip install xgboost")
        st.stop()

    if not MODEL_PATH.exists():
        st.error(f"Modelo nao encontrado em: {MODEL_PATH}")
        st.stop()

    if not FEATURES_PATH.exists():
        st.error(f"Dataset de features nao encontrado em: {FEATURES_PATH}")
        st.stop()

    if is_lfs_pointer(FEATURES_PATH):
        st.error(
            "O arquivo CSV de features parece ser um ponteiro do Git LFS. "
            "Baixe o arquivo real antes de rodar o app."
        )
        st.stop()

    if not MATCHES_PATH.exists():
        st.error(f"Dataset de partidas nao encontrado em: {MATCHES_PATH}")
        st.stop()

    if is_lfs_pointer(MATCHES_PATH):
        st.error(
            "O arquivo CSV de partidas parece ser um ponteiro do Git LFS. "
            "Baixe o arquivo real antes de rodar o app."
        )
        st.stop()

    features_df = load_features(FEATURES_PATH)
    if RESULT_COL not in features_df.columns:
        st.error(f"Coluna obrigatoria '{RESULT_COL}' nao encontrada no dataset.")
        st.stop()

    X_df = features_df.drop(columns=[RESULT_COL])
    if X_df.empty:
        st.error("O dataset nao possui colunas de features.")
        st.stop()

    medians = X_df.median(numeric_only=True).fillna(0.0)
    base_features = medians.to_dict()

    matches = load_matches(MATCHES_PATH)
    raw_players = pd.unique(matches[["winner_name", "loser_name"]].values.ravel("K"))
    players = sorted([p for p in raw_players if isinstance(p, str) and p.strip()])
    surfaces = ["All"] + sorted(matches["surface"].dropna().unique().tolist())

    player_1 = st.selectbox("Jogador 1", players, index=0)
    player_2 = st.selectbox("Jogador 2", players, index=1 if len(players) > 1 else 0)
    best_of = st.selectbox("Best of", [3, 5], index=0)
    surface = st.selectbox("Superficie (opcional)", surfaces, index=0)

    if player_1 == player_2:
        st.warning("Selecione dois jogadores diferentes.")
        st.stop()

    player_matches = build_player_matches(matches)
    stats_1 = build_player_stats(player_matches, player_1, surface)
    stats_2 = build_player_stats(player_matches, player_2, surface)

    if stats_1 is None or stats_2 is None:
        st.error("Nao foi possivel calcular estatisticas para um dos jogadores.")
        st.stop()

    features = dict(base_features)
    set_feature(features, "BEST_OF", best_of)
    set_feature(features, "AGE_DIFF", diff_value(stats_1["age"], stats_2["age"]))
    set_feature(features, "ATP_RANK_DIFF", diff_value(stats_1["rank"], stats_2["rank"]))
    set_feature(features, "HEIGHT_DIFF", diff_value(stats_1["height"], stats_2["height"]))

    counts_1 = stats_1["windows"][100]["count"]
    counts_2 = stats_2["windows"][100]["count"]
    set_feature(features, "N_GAMES_DIFF", diff_value(counts_1, counts_2))

    h2h = h2h_diff(matches, player_1, player_2, surface)
    set_feature(features, "H2H_DIFF", h2h)
    set_feature(features, "H2H_SURFACE_DIFF", h2h)

    metrics_map = {
        "win_rate": "WIN_LAST_{n}_DIFF",
        "ace_rate": "P_ACE_LAST_{n}_DIFF",
        "df_rate": "P_DF_LAST_{n}_DIFF",
        "first_in_rate": "P_1ST_IN_LAST_{n}_DIFF",
        "first_won_rate": "P_1ST_WON_LAST_{n}_DIFF",
        "second_won_rate": "P_2ND_WON_LAST_{n}_DIFF",
        "bp_saved_rate": "P_BP_SAVED_LAST_{n}_DIFF",
        "bp_conv_rate": "P_BP_CONV_LAST_{n}_DIFF",
        "ret_1st_won_rate": "P_RET_1ST_WON_LAST_{n}_DIFF",
        "ret_2nd_won_rate": "P_RET_2ND_WON_LAST_{n}_DIFF",
        "ret_ace_against_rate": "P_RET_ACE_AGAINST_LAST_{n}_DIFF",
        "rpw_rate": "P_RPW_LAST_{n}_DIFF",
        "total_pts_won_rate": "P_TOTAL_PTS_WON_LAST_{n}_DIFF",
        "dominance_ratio": "DOMINANCE_RATIO_LAST_{n}_DIFF",
    }

    for n in [3, 10, 25, 50, 100]:
        w1 = stats_1["windows"][n]
        w2 = stats_2["windows"][n]
        for metric, col_tpl in metrics_map.items():
            value = diff_value(w1[metric], w2[metric])
            set_feature(features, col_tpl.format(n=n), value)

    model = load_model(MODEL_PATH)
    feature_names = X_df.columns.tolist()
    X = np.array([[features.get(name, 0.0) for name in feature_names]], dtype=float)
    dmatrix = xgb.DMatrix(X, feature_names=feature_names)

    prob_player_1 = float(model.predict(dmatrix)[0])
    prob_player_2 = 1.0 - prob_player_1
    predicted_winner = player_1 if prob_player_1 >= 0.5 else player_2

    st.subheader("Resultado da Previsao")
    col_a, col_b = st.columns(2)
    col_a.metric(player_1, f"{prob_player_1 * 100:.2f}%")
    col_b.metric(player_2, f"{prob_player_2 * 100:.2f}%")
    st.write(f"Vencedor previsto: **{predicted_winner}**")

    with st.expander("Detalhes (features calculadas)"):
        st.write(
            "Algumas features sao calculadas a partir do historico de partidas de 2025 "
            "e o restante e preenchido com a mediana do dataset de features."
        )
        st.json(
            {
                "player_1": stats_1["windows"][10]["count"],
                "player_2": stats_2["windows"][10]["count"],
                "surface_filter": surface,
            }
        )


if __name__ == "__main__":
    main()
