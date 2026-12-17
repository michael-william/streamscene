"""A set-up frame that cannot join its saved WiFi opens its hotspot (1.4.3)."""

import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))

import main


def make_client(recovery, portal, startup_error=None):
    c = main.StreamSceneClient.__new__(main.StreamSceneClient)
    c._stop = threading.Event()
    c._sleep = MagicMock()
    c._mandatory_update_checked = True
    c._refresh_config_if_needed = MagicMock()
    c._check_ota_updates = MagicMock()
    c.state_machine = MagicMock()
    c.config_service = MagicMock()
    c.config_service.get_rotation_settings.return_value = (False, 60, 10)
    c.api_client = MagicMock()
    c.api_client.fetch_content.return_value = None
    c.renderer = MagicMock()
    c.display = MagicMock()
    c.last_displayed_post_id = "old"
    c.rotation_index = 0
    c.last_heartbeat = 0
    c._startup_wifi_error = startup_error
    c._setup_screen = None
    n = c.network = MagicMock()
    n.is_ethernet_up.return_value = False
    n.is_wifi_connected.return_value = False
    n.get_saved_ssid.return_value = "OldHome"
    n.hotspot_ssid, n.hotspot_password = "StreamScene-AB12", "streamscene"
    n.attempt_recovery.side_effect = recovery
    n.run_wifi_setup_flow.side_effect = portal
    return c


NEW = {"ssid": "Parents", "password": "x", "configured": True}


@patch("main.load_api_key", return_value="key")
class TestWifiResetup(unittest.TestCase):
    def test_every_failure_reason_opens_hotspot_and_keeps_state(self, _):
        for reason in ("network_not_found", "wrong_credentials", "timeout", "no_credentials"):
            c = make_client([(False, reason), (True, None)], [NEW])
            c._handle_ready()
            c.network.run_wifi_setup_flow.assert_called_once()
            c.network.clear_saved_credentials.assert_not_called()
            c.state_machine.transition_to.assert_not_called()
            self.assertEqual(c.consecutive_failures, 0)

    def test_startup_failure_is_not_repeated(self, _):
        c = make_client([(True, None)], [NEW], startup_error="network_not_found")
        c._handle_ready()
        self.assertEqual(c.network.attempt_recovery.call_count, 1)  # only the new network

    def test_no_answer_retries_saved_network_without_redraw(self, _):
        c = make_client([(False, "timeout")] * 2 + [(True, None)], [None, None])
        c._handle_ready()
        c._handle_ready()
        self.assertEqual(c.display.show.call_count, 1)
        c._handle_ready()
        self.assertEqual(c.network.run_wifi_setup_flow.call_count, 2)

    def test_mistyped_password_reopens_hotspot(self, _):
        c = make_client([(False, "network_not_found"), (False, "wrong_credentials"), (True, None)], [NEW, NEW])
        c._handle_ready()
        c._handle_ready()
        self.assertEqual(c.network.run_wifi_setup_flow.call_count, 2)
        self.assertEqual(c.network.attempt_recovery.call_count, 3)

    def test_link_up_never_opens_hotspot(self, _):
        c = make_client([], [])
        c.network.is_wifi_connected.return_value = True
        for _i in range(3):
            c._handle_ready()
        c.network.run_wifi_setup_flow.assert_not_called()

    def test_server_outage_keeps_picture(self, _):
        c = make_client([], [])
        c.network.is_wifi_connected.return_value = True
        for _i in range(4):
            c._handle_ready()
        c.display.show.assert_not_called()

    def test_server_outage_without_picture_shows_error_once(self, _):
        c = make_client([], [])
        c.network.is_wifi_connected.return_value = True
        c.last_displayed_post_id = main._NOT_CONTENT
        for _i in range(4):
            c._handle_ready()
        self.assertEqual(c.display.show.call_count, 1)


class TestIsConnected(unittest.TestCase):
    IP = "    inet 172.20.10.2/28 brd 172.20.10.15 scope global dynamic wlan0\n"

    def check(self, wpa_state, ip_out):
        from setup import wifi_client

        def run(cmd, **_kw):
            return MagicMock(returncode=0, stdout=f"wpa_state={wpa_state}\n" if "wpa_cli" in cmd else ip_out)

        with patch.object(wifi_client.subprocess, "run", side_effect=run):
            return wifi_client.is_connected()

    def test_leftover_ip_is_not_a_connection(self):
        self.assertFalse(self.check("SCANNING", self.IP))
        self.assertFalse(self.check("DISCONNECTED", self.IP))

    def test_needs_association_and_ip(self):
        self.assertTrue(self.check("COMPLETED", self.IP))
        self.assertFalse(self.check("COMPLETED", ""))


if __name__ == "__main__":
    unittest.main()
