import logging
import os
import numpy as np
from pathlib import Path
from functools import lru_cache
from django.conf import settings

logger = logging.getLogger(__name__)

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    xgb = None
    XGB_AVAILABLE = False

try:
    from ml.poc_features import get_poc_feature_builder
    POC_AVAILABLE = True
except Exception:
    get_poc_feature_builder = None
    POC_AVAILABLE = False


class TennisPredictor:
    """Classe para carregar e usar o modelo de predição."""

    MODEL_PATH = Path(
        os.environ.get("MODEL_DIR", str(settings.BASE_DIR))
    ) / 'best_final_xgb_model.json'
    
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
    
    def predict(self, player_1, player_2, best_of=3, surface=None):
        """
        Faz predição para uma partida.
        """
        if not POC_AVAILABLE:
            raise RuntimeError("POC_AVAILABLE is false. Nao foi possivel carregar poc_features.py.")
            
        builder = get_poc_feature_builder()
        # O construtor do poc_features agora sempre retorna um tuple válido e nunca "None".
        features, feature_names = builder.build_features(
            player_1.name, player_2.name, best_of, surface
        )

        # Sobrescreve com os dados atualizados das instâncias no banco de dados, caso existam.
        # Assim garantimos que novatos tenham no minimo o modelo pautado no Rank (ATP/WTA), Idade e ELO atual.
        if player_1.age and player_2.age:
            features['AGE_DIFF'] = float(player_1.age - player_2.age)
        if player_1.current_atp_rank and player_2.current_atp_rank:
            features['ATP_RANK_DIFF'] = float(player_1.current_atp_rank - player_2.current_atp_rank)
        if player_1.height_cm and player_2.height_cm:
            features['HEIGHT_DIFF'] = float(player_1.height_cm - player_2.height_cm)
            
        # Para jogadores novatos na base, ELO pode ser um bom baseline se ambos tiverem
        if player_1.current_elo and player_2.current_elo:
            features['ELO_DIFF'] = float(player_1.current_elo - player_2.current_elo)

        # Criar array de features na ordem correta
        feature_values = [features.get(f, 0) for f in feature_names]
        X = np.array([feature_values])
        
        # Fazer predição
        dmatrix = xgb.DMatrix(X, feature_names=feature_names)
        prob_player_1 = float(self.model.predict(dmatrix)[0])
        prob_player_2 = 1.0 - prob_player_1
        
        # Determinar vencedor previsto
        predicted_winner = player_1 if prob_player_1 > 0.5 else player_2
        
        return {
            'winner': predicted_winner,
            'probability_player_1': prob_player_1,
            'probability_player_2': prob_player_2,
            'features': features
        }
    
    def predict_proba(self, player_1, player_2, best_of=3, surface=None):
        """
        Retorna apenas as probabilidades (útil para APIs).
        """
        result = self.predict(player_1, player_2, best_of, surface)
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
    result = predictor.predict(match.player_1, match.player_2, match.best_of, match.surface)
    
    prediction = MLPrediction.objects.create(
        match=match,
        predicted_winner=result['winner'],
        probability_player_1=result['probability_player_1'],
        probability_player_2=result['probability_player_2'],
        features_snapshot=result['features']
    )
    
    return prediction
