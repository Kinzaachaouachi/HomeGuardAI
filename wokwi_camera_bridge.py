"""Forward local webcam recognition results to an Arduino over serial."""
import argparse
import os
import time

from main_v6 import DATA, FILES, MODELS, match

ENROLLMENT_SAMPLE_COUNT = 15
ENROLLMENT_SAMPLE_INTERVAL = 0.45
ENROLLMENT_TIMEOUT = 60


def command_for(names):
    if not names:
        return None
    if len(names) == 1:
        return "1" if names[0] is not None else "4"
    if len(names) == 2:
        if all(names) and names[0] != names[1]:
            return "2"
        if sum(name is not None for name in names) == 1:
            return "3"
    return "4"


class StableCommand:
    def __init__(self, required):
        self.required = required
        self.last_sent = None
        self.candidate = None
        self.count = 0

    def reset(self):
        self.last_sent = None
        self.candidate = None
        self.count = 0

    def update(self, command):
        if command is None:
            self.candidate = None
            self.count = 0
            return None
        if command != self.candidate:
            self.candidate = command
            self.count = 1
        else:
            self.count += 1
        if self.count >= self.required and command != self.last_sent:
            self.last_sent = command
            return command
        return None


def load_gallery(np):
    gallery = {}
    for path in DATA.glob("*.npy"):
        try:
            samples = np.load(path, allow_pickle=False).astype(np.float32)
        except (OSError, ValueError) as error:
            print(f"Skipping invalid resident profile {path.name}: {error}")
            continue
        if (
            samples.ndim != 2
            or samples.shape[1] != 128
            or not len(samples)
            or not np.isfinite(samples).all()
        ):
            print(f"Skipping invalid resident profile {path.name}: unexpected data")
            continue
        gallery[path.stem] = samples / np.maximum(
            np.linalg.norm(samples, axis=1, keepdims=True), 1e-8
        )
    if not gallery:
        raise RuntimeError(
            f"No valid resident profiles found in {DATA}. "
            "Enroll a resident with main_v6.py first."
        )
    return gallery


def clean_resident_name(raw_name, existing_names):
    name = "".join(
        character for character in raw_name
        if character.isalnum() or character in " _-"
    ).strip()[:40]
    reserved_names = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{index}" for index in range(1, 10)),
        *(f"LPT{index}" for index in range(1, 10)),
    }
    if not name or name.upper() in reserved_names:
        raise ValueError("Invalid resident name.")
    if name.casefold() in {existing.casefold() for existing in existing_names}:
        raise ValueError(f"{name!r} is already registered.")
    return name


def prompt_for_enrollment_name(gallery):
    try:
        consent = input(
            "Confirm the person consents to local face enrollment (yes/no): "
        ).strip().casefold()
    except EOFError:
        print("Enrollment cancelled: no interactive terminal is available.")
        return None
    if consent not in {"yes", "y"}:
        print("Enrollment cancelled; no profile was saved.")
        return None

    while True:
        try:
            raw_name = input("New resident name (blank cancels): ")
        except EOFError:
            print("Enrollment cancelled: no interactive terminal is available.")
            return None
        if not raw_name.strip():
            print("Enrollment cancelled; no profile was saved.")
            return None
        try:
            return clean_resident_name(raw_name, gallery)
        except ValueError as error:
            print(error)


def collect_enrollment_samples(capture, detector, recognizer, cv2, np):
    samples = []
    started = time.monotonic()
    last_sample = 0.0
    last_reported_count = 0

    while time.monotonic() - started < ENROLLMENT_TIMEOUT:
        ok, frame = capture.read()
        if not ok:
            raise RuntimeError("Camera frame capture failed during enrollment.")

        frame = cv2.resize(frame, (640, 480))
        detector.setInputSize((640, 480))
        try:
            _, detections = detector.detect(frame)
        except cv2.error:
            detections = None

        face_count = 0 if detections is None else len(detections)
        if face_count > 1:
            samples.clear()
            last_reported_count = 0
        elif face_count == 1:
            detection = detections[0]
            _, _, width, height = map(int, detection[:4])
            if width >= 80 and height >= 80:
                try:
                    feature = recognizer.feature(
                        recognizer.alignCrop(frame, detection)
                    ).reshape(-1).astype(np.float32)
                except cv2.error:
                    feature = None

                if feature is not None:
                    norm = float(np.linalg.norm(feature))
                    if norm > 1e-8 and np.isfinite(feature).all():
                        feature /= norm
                        if samples and float(samples[0] @ feature) < 0.50:
                            samples.clear()
                            last_reported_count = 0
                        now = time.monotonic()
                        if now - last_sample >= ENROLLMENT_SAMPLE_INTERVAL:
                            samples.append(feature.copy())
                            last_sample = now

        if len(samples) in (1, 5, 10, ENROLLMENT_SAMPLE_COUNT):
            if len(samples) != last_reported_count:
                print(
                    f"Enrollment samples: {len(samples)}/"
                    f"{ENROLLMENT_SAMPLE_COUNT}"
                )
                last_reported_count = len(samples)

        cv2.putText(
            frame,
            f"Registering {len(samples)}/{ENROLLMENT_SAMPLE_COUNT} - "
            "one face, turn slowly; Q cancels",
            (10, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (60, 220, 100),
            2,
        )
        cv2.imshow("HomeGuard resident enrollment", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            return None
        if len(samples) >= ENROLLMENT_SAMPLE_COUNT:
            return np.asarray(samples, dtype=np.float32)

    return None


def save_resident_profile(name, samples, data_dir, gallery, np):
    profile = np.asarray(samples, dtype=np.float32)
    if (
        profile.ndim != 2
        or profile.shape != (ENROLLMENT_SAMPLE_COUNT, 128)
        or not np.isfinite(profile).all()
    ):
        raise ValueError("Enrollment produced an invalid face profile.")

    norms = np.linalg.norm(profile, axis=1, keepdims=True)
    if np.any(norms <= 1e-8):
        raise ValueError("Enrollment produced an empty face embedding.")
    profile /= norms

    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / f"{name}.npy").open("xb") as output:
        np.save(output, profile)
    gallery[name] = profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument(
        "--serial",
        default="rfc2217://localhost:4000",
        help="Wokwi RFC2217 URL or a serial port such as COM5",
    )
    parser.add_argument("--stable-frames", type=int, default=3)
    args = parser.parse_args()
    if args.stable_frames < 1:
        parser.error("--stable-frames must be at least 1")

    import cv2
    import numpy as np
    import serial

    missing = [name for name in FILES if not (MODELS / name).is_file()]
    if missing:
        raise RuntimeError(
            f"Missing model files: {', '.join(missing)}. "
            "Run `python main_v6.py --download` first."
        )

    gallery = load_gallery(np)
    detector = cv2.FaceDetectorYN.create(
        str(MODELS / next(iter(FILES))), "", (640, 480), 0.9, 0.3, 5000
    )
    recognizer = cv2.FaceRecognizerSF.create(str(MODELS / list(FILES)[1]), "")
    ser = serial.serial_for_url(args.serial, baudrate=9600, timeout=0.01)
    capture = None
    stable = StableCommand(args.stable_frames)
    camera_active = False

    def open_camera():
        device = cv2.VideoCapture(
            args.camera, cv2.CAP_DSHOW if os.name == "nt" else 0
        )
        if not device.isOpened():
            device.release()
            device = cv2.VideoCapture(args.camera)
        if not device.isOpened():
            device.release()
            raise RuntimeError(
                f"Could not open camera index {args.camera}. "
                "Check Windows camera permissions, close other camera apps, "
                "or try --camera 1."
            )
        device.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        device.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        return device

    try:
        print(
            f"Connected to {args.serial}. Waiting for the CAMERA button: "
            "single click starts recognition; double-click enrolls a resident."
        )
        while True:
            status = ser.readline().decode("ascii", errors="replace").strip()
            if status:
                print(f"Arduino: {status}")
                if status == "CAM_ON" and not camera_active:
                    camera_active = True
                    stable.reset()
                    capture = open_camera()
                    print("PC camera active; press Q in its window to stop.")
                elif status == "CAM_OFF":
                    camera_active = False
                    stable.reset()
                    if capture is not None:
                        capture.release()
                        capture = None
                        cv2.destroyAllWindows()
                elif status == "ENROLL_REQUEST":
                    camera_active = False
                    stable.reset()
                    if capture is not None:
                        capture.release()
                        capture = None
                        cv2.destroyAllWindows()
                    try:
                        name = prompt_for_enrollment_name(gallery)
                        if name is not None:
                            enrollment_capture = open_camera()
                            try:
                                print(
                                    "Enrollment started. Keep one face visible, "
                                    "turn slowly, and press Q to cancel."
                                )
                                samples = collect_enrollment_samples(
                                    enrollment_capture,
                                    detector,
                                    recognizer,
                                    cv2,
                                    np,
                                )
                                if samples is None:
                                    print(
                                        "Enrollment cancelled or timed out; "
                                        "no profile was saved."
                                    )
                                else:
                                    try:
                                        save_resident_profile(
                                            name, samples, DATA, gallery, np
                                        )
                                    except OSError as error:
                                        print(
                                            f"Could not save resident profile: "
                                            f"{error}"
                                        )
                                    else:
                                        print(
                                            f"Registered {name!r}; the new "
                                            "profile is active immediately."
                                        )
                            finally:
                                enrollment_capture.release()
                                cv2.destroyAllWindows()
                    finally:
                        ser.write(b"0")
                        ser.flush()

            if capture is None:
                time.sleep(0.02)
                continue
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError("Camera frame capture failed")

            frame = cv2.resize(frame, (640, 480))
            detector.setInputSize((640, 480))
            _, detections = detector.detect(frame)
            names = []
            if detections is not None:
                for detection in detections:
                    x, y, width, height = map(int, detection[:4])
                    name = None
                    if width >= 80 and height >= 80:
                        feature = recognizer.feature(
                            recognizer.alignCrop(frame, detection)
                        ).reshape(-1).astype(np.float32)
                        norm = float(np.linalg.norm(feature))
                        if norm > 1e-8 and np.isfinite(feature).all():
                            feature /= norm
                            name, _ = match(feature, gallery)
                    names.append(name)
                    cv2.rectangle(
                        frame, (x, y), (x + width, y + height),
                        (60, 220, 100) if name else (50, 80, 250), 2
                    )
                    cv2.putText(
                        frame, name or "Unknown", (max(0, x), max(20, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (60, 220, 100) if name else (50, 80, 250), 2
                    )

            command = command_for(names)
            settled = stable.update(command) if camera_active else None
            if settled is not None:
                ser.write(settled.encode("ascii"))
                ser.flush()
                print(f"Sent {settled}: {names or ['no face']}")

            cv2.imshow("HomeGuard webcam -> Arduino", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        if capture is not None:
            capture.release()
        ser.write(b"0")
        ser.flush()
        ser.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
