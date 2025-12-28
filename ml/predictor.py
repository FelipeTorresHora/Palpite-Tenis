"""
Serviço de predição usando o modelo XGBoost treinado.
"""
import json
import numpy as np
from pathlib import Path
from functools import lru_cache
from django.conf import settings

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    xgb = None
    XGB_AVAILABLE = False


class TennisPredictor:
    """Classe para carregar e usar o modelo de predição."""
    
    MODEL_PATH = Path(settings.BASE_DIR) / 'best_final_xgb_model.json'
    
    # Features esperadas pelo modelo (baseado no dataset existente)
    # Estas são as principais features de diferença entre jogadores
    FEATURE_NAMES = [
        'AGE_DIFF',
        'ATP_RANK_DIFF', 
        'BEST_OF',
        'ELO_DIFF',
        'HEIGHT_DIFF',
        'WIN_LAST_10_DIFF',
        'WIN_LAST_25_DIFF',
        'WIN_LAST_50_DIFF',
        'P_ACE_LAST_10_DIFF',
        'P_1ST_WON_LAST_10_DIFF',
        'P_BP_SAVED_LAST_10_DIFF',
        'H2H_DIFF',
    ]
    
    def __init__(self):
        self._model = None
    
    @property
    def model(self):
        """Lazy load do modelo."""
        if self._model is None:
            if not XGB_AVAILABLE:
                raise ImportError("XGBoost não está instalado. Execute: pip install xgboost")
            
            if not self.MODEL_PATH.exists():
                raise FileNotFoundError(f"Modelo não encontrado em: {self.MODEL_PATH}")
            
            self._model = xgb.Booster()
            self._model.load_model(str(self.MODEL_PATH))
        return self._model
    
    def extract_features(self, player_1, player_2, best_of=3):
        """
        Extrai features de diferença entre dois jogadores.
        
        Args:
            player_1: Instância de Player
            player_2: Instância de Player
            best_of: Best of 3 ou 5 sets
        
        Returns:
            dict: Features para o modelo
        """
        features = {
            'AGE_DIFF': (player_1.age or 25) - (player_2.age or 25),
            'ATP_RANK_DIFF': (player_1.current_atp_rank or 100) - (player_2.current_atp_rank or 100),
            'BEST_OF': best_of,
            'ELO_DIFF': (player_1.current_elo or 1500) - (player_2.current_elo or 1500),
            'HEIGHT_DIFF': (player_1.height_cm or 180) - (player_2.height_cm or 180),
            'WIN_LAST_10_DIFF': (player_1.win_rate_last_10 - player_2.win_rate_last_10) * 100,
            'WIN_LAST_25_DIFF': 0,  # Placeholder - pode ser expandido
            'WIN_LAST_50_DIFF': 0,  # Placeholder - pode ser expandido
            'P_ACE_LAST_10_DIFF': (player_1.avg_aces_last_10 - player_2.avg_aces_last_10) * 100,
            'P_1ST_WON_LAST_10_DIFF': (player_1.avg_first_serve_pct - player_2.avg_first_serve_pct) * 100,
            'P_BP_SAVED_LAST_10_DIFF': (player_1.avg_break_points_saved - player_2.avg_break_points_saved) * 100,
            'H2H_DIFF': 0,  # Head-to-head (pode ser calculado se houver histórico)
        }
        return features
    
    def predict(self, player_1, player_2, best_of=3):
        """
        Faz predição para uma partida.
        
        Args:
            player_1: Instância de Player
            player_2: Instância de Player
            best_of: Best of 3 ou 5 sets
        
        Returns:
            dict: {
                'winner': Player,
                'probability_player_1': float,
                'probability_player_2': float,
                'features': dict
            }
        """
        features = self.extract_features(player_1, player_2, best_of)
        
        # Criar array de features na ordem correta
        feature_values = [features.get(f, 0) for f in self.FEATURE_NAMES]
        X = np.array([feature_values])
        
        # Fazer predição
        dmatrix = xgb.DMatrix(X, feature_names=self.FEATURE_NAMES)
        prob_player_1 = float(self.model.predict(dmatrix)[0])
        prob_player_2 = 1 - prob_player_1
        
        # Determinar vencedor previsto
        predicted_winner = player_1 if prob_player_1 > 0.5 else player_2
        
        return {
            'winner': predicted_winner,
            'probability_player_1': prob_player_1,
            'probability_player_2': prob_player_2,
            'features': features
        }
    
    def predict_proba(self, player_1, player_2, best_of=3):
        """
        Retorna apenas as probabilidades (útil para APIs).
        """
        result = self.predict(player_1, player_2, best_of)
        return {
            'player_1_name': player_1.name,
            'player_1_probability': result['probability_player_1'],
            'player_2_name': player_2.name,
            'player_2_probability': result['probability_player_2'],
            'predicted_winner': result['winner'].name
        }


# Singleton para reutilização (cacheado)
@lru_cache(maxsize=1)
def get_predictor():
    """Retorna uma instância única do predictor."""
    return TennisPredictor()


def make_prediction(match):
    """
    Função de conveniência para criar predição ML para uma partida.
    
    Args:
        match: Instância de Match
    
    Returns:
        MLPrediction: Instância salva da predição
    """
    from apps.predictions.models import MLPrediction
    
    # Verificar se já existe predição
    if hasattr(match, 'ml_prediction'):
        return match.ml_prediction
    
    predictor = get_predictor()
    result = predictor.predict(match.player_1, match.player_2, match.best_of)
    
    prediction = MLPrediction.objects.create(
        match=match,
        predicted_winner=result['winner'],
        probability_player_1=result['probability_player_1'],
        probability_player_2=result['probability_player_2'],
        features_snapshot=result['features']
    )
    
    return prediction
