import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from instagrapi import Client
from instagrapi.exceptions import TwoFactorRequired

from main import check, connect
from settings import Settings


def post(pk, liked=False, owner="42"):
    return SimpleNamespace(pk=pk, id=f"{pk}_{owner}", code=str(pk),
                           taken_at=datetime.fromtimestamp(pk, timezone.utc),
                           has_liked=liked, user=SimpleNamespace(pk=owner))


class BotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = Settings("me", "fake", "wife", Path(tmp.name))
        self.client = Mock(spec=Client)
        self.client.user_info_by_username_v1.return_value = SimpleNamespace(username="wife", pk="42")
        self.client.user_medias_v1.return_value = [post(1), post(3), post(4, owner="12")]

    def test_preview(self):
        check(self.client, self.cfg, True)
        self.client.media_like.assert_not_called()
        self.assertFalse(list(self.cfg.directory.iterdir()))

    def test_latest_then_only_new(self):
        check(self.client, self.cfg)
        self.client.media_like.assert_called_once_with("3_42")
        self.client.media_like.reset_mock()
        self.client.user_medias_v1.return_value = [post(2), post(3), post(5, True), post(6)]
        check(self.client, self.cfg)
        check(self.client, self.cfg)
        self.client.media_like.assert_called_once_with("6_42")

    def test_reassigned_username(self):
        check(self.client, self.cfg)
        self.client.user_info_by_username_v1.return_value.pk = "43"
        with self.assertRaises(SystemExit):
            check(self.client, self.cfg)

    def test_failed_like(self):
        self.client.media_like.return_value = False
        with self.assertRaises(SystemExit):
            check(self.client, self.cfg)
        self.assertFalse(list(self.cfg.directory.iterdir()))

    def test_manual_like(self):
        self.client.user_medias_v1.return_value = [post(3, True), post(1)]
        check(self.client, self.cfg)
        self.client.media_like.assert_not_called()

    @patch("main.sys.stdin.isatty", return_value=True)
    @patch("main.getpass", return_value="123456")
    def test_session(self, *_):
        self.client.login.side_effect = [TwoFactorRequired(), True, True]
        self.client.account_info.return_value.username = "me"
        self.client.get_settings.return_value = {}
        with patch("main.Client", return_value=self.client):
            connect(self.cfg)
            self.client.login.assert_called_with("me", "fake", verification_code="123456")
            connect(self.cfg)
            self.client.load_settings.assert_called_once()
