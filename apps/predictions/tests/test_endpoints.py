import json
from datetime import timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from apps.players.models import Player
from apps.matches.models import Match
from apps.predictions.models import MLPrediction, UserPrediction


class PredictionsEndpointsTests(TestCase):
    def setUp(self):
        self.user_password = "testpass123"
        self.user = User.objects.create_user(
            username="tester@example.com",
            email="tester@example.com",
            password=self.user_password
        )

        self.player1 = Player.objects.create(name="Player One", current_atp_rank=10, current_elo=1600, age=25, height_cm=185)
        self.player2 = Player.objects.create(name="Player Two", current_atp_rank=20, current_elo=1550, age=27, height_cm=180)

        self.match = Match.objects.create(
            player_1=self.player1,
            player_2=self.player2,
            tournament_name="ATP Test Open",
            round_name="R1",
            surface=Match.Surface.HARD,
            best_of=3,
            status=Match.Status.SCHEDULED,
            scheduled_date=timezone.now() + timedelta(hours=3)
        )

        self.ml_pred = MLPrediction.objects.create(
            match=self.match,
            predicted_winner=self.player1,
            probability_player_1=0.6,
            probability_player_2=0.4,
            features_snapshot={"AGE_DIFF": -2}
        )

    def test_dashboard_view_anonymous(self):
        resp = self.client.get(reverse("predictions:dashboard"))
        self.assertEqual(resp.status_code, 200)

    def test_matches_list_view(self):
        resp = self.client.get(reverse("predictions:matches_list"))
        self.assertEqual(resp.status_code, 200)

    def test_match_prediction_view_requires_login(self):
        resp = self.client.get(reverse("predictions:match_prediction", args=[self.match.id]))
        self.assertEqual(resp.status_code, 302)

    def test_match_prediction_view_authenticated(self):
        self.client.login(username=self.user.username, password=self.user_password)
        resp = self.client.get(reverse("predictions:match_prediction", args=[self.match.id]))
        self.assertEqual(resp.status_code, 200)

    def test_match_prediction_post(self):
        self.client.login(username=self.user.username, password=self.user_password)
        resp = self.client.post(
            reverse("predictions:match_prediction", args=[self.match.id]),
            data={"winner_id": self.player1.id, "confidence": 0.7}
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(UserPrediction.objects.filter(user=self.user, match=self.match).exists())

    def test_api_save_prediction_requires_login(self):
        resp = self.client.post(
            reverse("predictions:api_save_prediction"),
            data=json.dumps({"match_id": self.match.id, "winner_id": self.player1.id}),
            content_type="application/json"
        )
        self.assertEqual(resp.status_code, 302)

    def test_api_save_prediction_success(self):
        self.client.login(username=self.user.username, password=self.user_password)
        resp = self.client.post(
            reverse("predictions:api_save_prediction"),
            data=json.dumps({"match_id": self.match.id, "winner_id": self.player1.id}),
            content_type="application/json"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json().get("success"), True)
