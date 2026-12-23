import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from updater import INSTALLER, REPO, Updater, newer_release


CONTENT = b"fixture installer bytes"


def release_payload(digest=None, **fields):
    tag = fields.get("tag_name", "v99.10.0")
    asset = {
        "name": INSTALLER,
        "state": "uploaded",
        "browser_download_url": f"https://github.com/{REPO}/releases/download/{tag}/{INSTALLER}",
        "size": len(CONTENT),
        "digest": digest,
    }
    return {"tag_name": tag, "body": "Release notes", "assets": [asset], **fields}


class UpdaterTests(unittest.TestCase):
    def test_only_newer_stable_versions_are_offered(self):
        with patch("updater.APP_VERSION", "1.9"):
            self.assertIsNone(newer_release(release_payload(tag_name="v1.9.0")))
            self.assertIsNone(newer_release(release_payload(tag_name="v1.10-rc1")))
            self.assertIsNone(newer_release(release_payload(tag_name="v1.10", prerelease=True)))
            self.assertEqual(newer_release(release_payload(tag_name="v1.10")).version, "v1.10")

    def test_invalid_metadata_blocks_installation(self):
        updater = Updater(can_install=True)
        with patch("updater.requests.get") as get, patch("updater.subprocess.Popen") as launch:
            response = get.return_value.__enter__.return_value
            response.status_code = 200
            response.json.return_value = release_payload(digest="sha256:invalid")
            result = updater.check()
            self.assertEqual(result["status"], "available")
            self.assertFalse(result["installable"])
            self.assertEqual(updater.install(result["version"], "en")["status"], "unavailable")
            launch.assert_not_called()

    def test_changed_bytes_never_reach_installer(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "download"
            folder.mkdir()
            updater = Updater(can_install=True)
            digest = "sha256:" + hashlib.sha256(CONTENT).hexdigest()
            updater._release = newer_release(release_payload(digest))
            with (
                patch("updater.tempfile.mkdtemp", return_value=folder),
                patch("updater.requests.Session") as session,
                patch("updater.subprocess.Popen") as launch,
            ):
                response = session.return_value.__enter__.return_value.get.return_value.__enter__.return_value
                response.is_redirect = False
                response.status_code = 200
                response.iter_content.return_value = [b"x" * len(CONTENT)]
                result = updater.install(updater._release.version, "en")
            self.assertEqual(result["status"], "integrity_failed")
            self.assertFalse(folder.exists())
            launch.assert_not_called()

    def test_verified_installer_starts_only_after_install_request(self):
        digest = "sha256:" + hashlib.sha256(CONTENT).hexdigest()
        updater = Updater(can_install=True)
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("updater.requests.get") as get,
            patch("updater.requests.Session") as session,
            patch("updater.subprocess.Popen") as launch,
            patch("updater.threading.Thread"),
            patch("updater.tempfile.mkdtemp", return_value=temp),
        ):
            metadata = get.return_value.__enter__.return_value
            metadata.status_code = 200
            metadata.json.return_value = release_payload(digest)
            response = session.return_value.__enter__.return_value.get.return_value.__enter__.return_value
            response.is_redirect = False
            response.status_code = 200
            response.iter_content.return_value = [CONTENT]

            result = updater.check()
            self.assertTrue(result["installable"])
            launch.assert_not_called()
            self.assertEqual(updater.install(result["version"], "en")["status"], "launched")

            path = Path(temp) / INSTALLER
            self.assertEqual(path.read_bytes(), CONTENT)
            self.assertEqual(launch.call_args.args[0], [str(path), "/LANG=en"])
