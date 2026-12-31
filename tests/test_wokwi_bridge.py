import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from wokwi_camera_bridge import (
    StableCommand,
    clean_resident_name,
    command_for,
    load_gallery,
    prompt_for_enrollment_name,
    prompt_for_voice_enrollment_name,
    save_resident_profile,
)


class TestWokwiBridge(unittest.TestCase):
    def test_command_mapping(self):
        self.assertIsNone(command_for([]))
        self.assertEqual(command_for(["Ahmed"]), "1")
        self.assertEqual(command_for([None]), "4")
        self.assertEqual(command_for(["Ahmed", "Anas"]), "2")
        self.assertEqual(command_for(["Ahmed", None]), "3")
        self.assertEqual(command_for([None, None]), "4")
        self.assertEqual(command_for(["Ahmed", "Ahmed"]), "4")

    def test_command_requires_stable_frames_and_sends_only_changes(self):
        stable = StableCommand(required=2)
        self.assertIsNone(stable.update("1"))
        self.assertEqual(stable.update("1"), "1")
        self.assertIsNone(stable.update("1"))
        self.assertIsNone(stable.update(None))
        self.assertIsNone(stable.update("3"))
        self.assertEqual(stable.update("3"), "3")
        stable.reset()
        self.assertIsNone(stable.update("1"))
        self.assertEqual(stable.update("1"), "1")

    def test_resident_names_are_safe_and_unique(self):
        self.assertEqual(clean_resident_name(" New Resident! ", []), "New Resident")
        with self.assertRaises(ValueError):
            clean_resident_name("anas", ["Anas"])
        with self.assertRaises(ValueError):
            clean_resident_name("CON", [])

    def test_empty_face_gallery_does_not_block_voice_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("wokwi_camera_bridge.DATA", Path(directory)):
                self.assertEqual(load_gallery(np), {})

    def test_enrollment_requires_explicit_consent(self):
        with patch("builtins.input", return_value="no"):
            self.assertIsNone(prompt_for_enrollment_name({}))
        with patch("builtins.input", side_effect=["yes", "New Resident"]):
            self.assertEqual(prompt_for_enrollment_name({}), "New Resident")

    def test_voice_enrollment_allows_existing_face_but_requires_consent(self):
        face_gallery = {"Anas": object()}
        with patch("builtins.input", return_value="no"):
            self.assertIsNone(
                prompt_for_voice_enrollment_name(face_gallery, {})
            )
        with patch("builtins.input", side_effect=["yes", "anas"]):
            self.assertEqual(
                prompt_for_voice_enrollment_name(face_gallery, {}), "Anas"
            )
        with patch("builtins.input", side_effect=["yes", "Anas", ""]):
            self.assertIsNone(
                prompt_for_voice_enrollment_name(
                    face_gallery, {"Anas": object()}
                )
            )

    def test_saved_profile_uses_existing_gallery_shape_and_wont_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory)
            gallery = {}
            samples = np.eye(128, dtype=np.float32)[:15]

            save_resident_profile("New Resident", samples, data_dir, gallery, np)

            stored = np.load(data_dir / "New Resident.npy", allow_pickle=False)
            self.assertEqual(stored.shape, (15, 128))
            self.assertIn("New Resident", gallery)
            with self.assertRaises(FileExistsError):
                save_resident_profile(
                    "New Resident", samples, data_dir, gallery, np
                )


if __name__ == "__main__":
    unittest.main()
