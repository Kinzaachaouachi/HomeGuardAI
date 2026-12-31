"""Local fixed-phrase speaker matching using the notebook's MFCC features."""
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
CAPTURE_SECONDS = 1.5
CLIP_SAMPLES = SAMPLE_RATE
FRAME_LENGTH = 400
FRAME_HOP = 160
FFT_SIZE = 512
MFCC_COUNT = 13
MEL_FILTER_COUNT = 40
VOICE_SAMPLE_COUNT = 5
FEATURE_COUNT = MFCC_COUNT * 10
MIN_AUDIO_PEAK = 0.002
MIN_COSINE_SIMILARITY = 0.85
MIN_SCORE_MARGIN = 0.04


def _hz_to_mel(frequencies):
    return 2595 * np.log10(1 + np.asarray(frequencies) / 700)


def _mel_to_hz(mels):
    return 700 * (10 ** (np.asarray(mels) / 2595) - 1)


def _mel_filterbank():
    edges = _mel_to_hz(
        np.linspace(
            _hz_to_mel(20),
            _hz_to_mel(SAMPLE_RATE / 2),
            MEL_FILTER_COUNT + 2,
        )
    )
    frequencies = np.fft.rfftfreq(FFT_SIZE, 1 / SAMPLE_RATE)
    filters = np.zeros((MEL_FILTER_COUNT, len(frequencies)), dtype=np.float64)
    for index in range(MEL_FILTER_COUNT):
        left, center, right = edges[index:index + 3]
        filters[index] = np.maximum(
            0,
            np.minimum(
                (frequencies - left) / (center - left),
                (right - frequencies) / (right - center),
            ),
        )
    return filters


def _dct_matrix():
    coefficients = np.arange(MFCC_COUNT)[:, None]
    filters = np.arange(MEL_FILTER_COUNT)[None, :]
    matrix = np.cos(
        np.pi * coefficients * (2 * filters + 1) / (2 * MEL_FILTER_COUNT)
    ) * np.sqrt(2 / MEL_FILTER_COUNT)
    matrix[0] /= np.sqrt(2)
    return matrix


_MEL_FILTERS = _mel_filterbank()
_DCT = _dct_matrix()
_HANN = np.hanning(FRAME_LENGTH)


def _center_on_speech(audio):
    samples = np.asarray(audio, dtype=np.float32)
    if samples.ndim == 2:
        samples = samples.mean(axis=1)
    if samples.ndim != 1 or not samples.size or not np.isfinite(samples).all():
        raise ValueError("Microphone audio is empty or invalid.")
    if float(np.max(np.abs(samples))) < MIN_AUDIO_PEAK:
        raise ValueError("No speech detected; check the microphone and try again.")

    padded = np.pad(samples, (0, max(0, FRAME_LENGTH - len(samples))))
    frame_count = 1 + (len(padded) - FRAME_LENGTH) // FRAME_HOP
    energies = np.asarray([
        np.mean(padded[start:start + FRAME_LENGTH] ** 2)
        for start in FRAME_HOP * np.arange(frame_count)
    ])
    if not energies.size or float(energies.max()) <= 0:
        raise ValueError("No speech detected; check the microphone and try again.")

    active = np.flatnonzero(energies > 0.1 * energies.max())
    if active.size:
        middle = ((int(active[0]) + int(active[-1])) // 2) * FRAME_HOP
        middle += FRAME_LENGTH // 2
    else:
        middle = len(samples) // 2

    start = middle - CLIP_SAMPLES // 2
    clip = np.zeros(CLIP_SAMPLES, dtype=np.float32)
    source_start = max(0, start)
    source_end = min(len(samples), start + CLIP_SAMPLES)
    clip[source_start - start:source_end - start] = samples[source_start:source_end]
    return clip


def extract_voice_features(audio):
    """Return the notebook's 130 MFCC values for one centered 1-second clip."""
    clip = _center_on_speech(audio)
    emphasized = np.append(clip[0], clip[1:] - 0.97 * clip[:-1])
    frame_count = 1 + (len(emphasized) - FRAME_LENGTH) // FRAME_HOP
    frames = np.stack([
        emphasized[start:start + FRAME_LENGTH]
        for start in FRAME_HOP * np.arange(frame_count)
    ])
    spectrum = np.abs(np.fft.rfft(frames * _HANN, FFT_SIZE, axis=1)) ** 2 / FFT_SIZE
    mfcc = np.log(spectrum @ _MEL_FILTERS.T + 1e-6) @ _DCT.T
    mfcc[:, 0] -= mfcc[:, 0].max()
    blocks = np.array_split(mfcc, 10, axis=0)
    features = np.concatenate([block.mean(axis=0) for block in blocks])
    return features.astype(np.float32)


def load_voice_gallery(data_dir):
    """Load validated 5-sample MFCC profiles from the voices directory."""
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    gallery = {}
    for path in directory.glob("*.npy"):
        samples = np.load(path, allow_pickle=False).astype(np.float32)
        if (
            samples.shape != (VOICE_SAMPLE_COUNT, FEATURE_COUNT)
            or not np.isfinite(samples).all()
            or np.any(np.linalg.norm(samples, axis=1) <= 1e-8)
        ):
            raise ValueError(f"Invalid voice profile: {path}")
        gallery[path.stem] = samples
    return gallery


def save_voice_profile(name, samples, data_dir):
    """Save five finite MFCC templates without replacing an existing profile."""
    profile = np.asarray(samples, dtype=np.float32)
    if (
        profile.shape != (VOICE_SAMPLE_COUNT, FEATURE_COUNT)
        or not np.isfinite(profile).all()
        or np.any(np.linalg.norm(profile, axis=1) <= 1e-8)
    ):
        raise ValueError("Voice enrollment must contain five valid samples.")

    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / f"{name}.npy").open("xb") as output:
        np.save(output, profile)


def match_voice(feature, gallery):
    """Return the best resident only when similarity and separation pass."""
    query = np.asarray(feature, dtype=np.float32).copy()
    if query.shape != (FEATURE_COUNT,) or not np.isfinite(query).all():
        raise ValueError("Invalid voice feature vector.")
    query_norm = float(np.linalg.norm(query))
    if query_norm <= 1e-8:
        raise ValueError("Voice feature vector is empty.")
    query /= query_norm

    scores = []
    for name, samples in gallery.items():
        templates = np.asarray(samples, dtype=np.float32)
        if (
            templates.shape != (VOICE_SAMPLE_COUNT, FEATURE_COUNT)
            or not np.isfinite(templates).all()
        ):
            raise ValueError(f"Invalid voice profile for {name!r}.")
        norms = np.linalg.norm(templates, axis=1, keepdims=True)
        if np.any(norms <= 1e-8):
            raise ValueError(f"Empty voice template for {name!r}.")
        similarities = (templates / norms) @ query
        score = float(np.mean(np.sort(similarities)[-3:]))
        scores.append((score, name))

    if not scores:
        return None, 0.0
    scores.sort(reverse=True)
    best_score, best_name = scores[0]
    if (
        best_score < MIN_COSINE_SIMILARITY
        or (len(scores) > 1 and best_score - scores[1][0] < MIN_SCORE_MARGIN)
    ):
        return None, best_score
    return best_name, best_score
