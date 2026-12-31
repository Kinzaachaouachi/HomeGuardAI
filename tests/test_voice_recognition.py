import tempfile
import unittest
from pathlib import Path

import numpy as np

from voice_recognition import (
    FEATURE_COUNT,
    VOICE_SAMPLE_COUNT,
    extract_voice_features,
    load_voice_gallery,
    match_voice,
    save_voice_profile,
)


class TestVoiceRecognition(unittest.TestCase):
    def test_notebook_mfcc_pipeline_returns_130_finite_features(self):
        sample_rate = 16_000
        times = np.arange(sample_rate * 1.5) / sample_rate
        audio = 0.25 * np.sin(2 * np.pi * 220 * times)

        features = extract_voice_features(audio)

        self.assertEqual(features.shape, (FEATURE_COUNT,))
        self.assertTrue(np.isfinite(features).all())

    def test_silence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "No speech detected"):
            extract_voice_features(np.zeros(24_000, dtype=np.float32))

    def test_voice_profile_round_trip_and_unknown_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = np.tile(np.eye(1, FEATURE_COUNT, 0), (VOICE_SAMPLE_COUNT, 1))
            save_voice_profile("Anas", profile, root)
            gallery = load_voice_gallery(root)

            name, score = match_voice(profile[0], gallery)
            self.assertEqual(name, "Anas")
            self.assertAlmostEqual(score, 1.0)

            unknown = np.eye(1, FEATURE_COUNT, 1, dtype=np.float32)[0]
            self.assertIsNone(match_voice(unknown, gallery)[0])
            with self.assertRaises(FileExistsError):
                save_voice_profile("Anas", profile, root)

    def test_ambiguous_voice_profiles_are_not_authorized(self):
        profile = np.tile(np.eye(1, FEATURE_COUNT, 0), (VOICE_SAMPLE_COUNT, 1))
        gallery = {"Anas": profile, "Ahmed": profile.copy()}

        self.assertIsNone(match_voice(profile[0], gallery)[0])


if __name__ == "__main__":
    unittest.main()
