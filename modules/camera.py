
import ipaddress
import os
import re
import threading
import time
from urllib.parse import urlsplit

import cv2
import numpy as np
import streamlit as st

from services.video_face_detection import (
    detect_faces_in_frame,
    detect_faces_in_live_stream,
)

CAMERA_PROCESSING_INTERVAL_SECONDS = 0.1
CAMERA_PREVIEW_REFRESH_INTERVAL_SECONDS = 0.1
CAMERA_READ_FAILURE_TIMEOUT_SECONDS = 2.0
CAMERA_OPEN_TIMEOUT_SECONDS = 4.0
CAMERA_FFMPEG_OPEN_TIMEOUT_MILLISECONDS = 2500
CAMERA_PREVIEW_JPEG_QUALITY = 65
CAMERA_MAX_FRAME_WIDTH = 640
_PC_CAMERA_OWNER_LOCK = threading.Lock()
_PC_CAMERA_OWNER = None


def _reserve_pc_camera(stream):
    global _PC_CAMERA_OWNER
    with _PC_CAMERA_OWNER_LOCK:
        if _PC_CAMERA_OWNER is not None:
            return False
        _PC_CAMERA_OWNER = stream
        return True


def _release_pc_camera(stream):
    global _PC_CAMERA_OWNER
    with _PC_CAMERA_OWNER_LOCK:
        if _PC_CAMERA_OWNER is stream:
            _PC_CAMERA_OWNER = None


def _open_camera_capture(source):
    if isinstance(source, int):
        if os.name == "nt":
            capture = None
            try:
                capture = cv2.VideoCapture(source, cv2.CAP_DSHOW)
                if capture.isOpened():
                    return capture
            except cv2.error:
                pass

            if capture is not None:
                capture.release()

        return cv2.VideoCapture(source)

    return cv2.VideoCapture(
        source,
        cv2.CAP_FFMPEG,
        [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
            CAMERA_FFMPEG_OPEN_TIMEOUT_MILLISECONDS,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC,
            1500,
        ],
    )


def _prepare_camera_frame(frame):
    if (
        not isinstance(frame, np.ndarray)
        or frame.size == 0
        or frame.dtype != np.uint8
    ):
        return None

    if frame.ndim == 2:
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)

    if frame.ndim != 3:
        return None

    if frame.shape[2] == 3:
        return np.ascontiguousarray(frame)

    if frame.shape[2] == 4:
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

    return None


class CameraStream:

    def __init__(self, source):
        self.source = source
        self.frame = None
        self.frame_time = None
        self.frame_count = 0
        self.running = True
        self.lock = threading.Lock()
        self.error = None
        self.thread = None
        self.cap = None
        self.first_read_failure_time = None
        self.read_failure_error = None
        self.ready_event = threading.Event()
        self.owns_pc_camera = False

        if isinstance(source, int):
            if not _reserve_pc_camera(self):
                self.error = (
                    "The PC webcam is already in use by another live camera "
                    "view. Stop the camera in the other tab or page, then retry."
                )
                self.running = False
                self.ready_event.set()
                return
            self.owns_pc_camera = True

        self.thread = threading.Thread(
            target=self.update,
            daemon=True
        )
        self.thread.start()
        if not self.ready_event.wait(CAMERA_OPEN_TIMEOUT_SECONDS):
            self.error = self.error or (
                "Timed out while opening the camera. Check camera permissions "
                "and ensure no other app is using it."
            )
            self.running = False

    def update(self):
        try:
            try:
                self.cap = _open_camera_capture(self.source)
            except cv2.error:
                if isinstance(self.source, int):
                    self.error = (
                        "Could not open the PC webcam. Check Windows camera "
                        "permissions and the OpenCV backend."
                    )
                else:
                    self.error = (
                        "Unable to initialize the Android camera stream. "
                        "Confirm its server is running and both devices are "
                        "on the same Wi-Fi."
                    )
                return

            if not self.cap.isOpened():
                if isinstance(self.source, int):
                    self.error = (
                        "Could not open the PC webcam using DirectShow or the "
                        "default backend. Check Windows camera access and close "
                        "other apps using the camera."
                    )
                else:
                    self.error = (
                        "Unable to connect to the Android camera. Confirm its "
                        "server is running and both devices are on the same Wi-Fi."
                    )
                return

            if isinstance(self.source, int):
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.ready_event.set()

            while self.running:
                try:
                    success, raw_frame = self.cap.read()
                except cv2.error:
                    self.error = "The camera stopped while reading frames."
                    self.running = False
                    break

                frame = _prepare_camera_frame(raw_frame) if success else None
                if frame is not None:
                    self.first_read_failure_time = None
                    self.read_failure_error = None
                    frame_height, frame_width = frame.shape[:2]
                    if frame_width > CAMERA_MAX_FRAME_WIDTH:
                        scale = CAMERA_MAX_FRAME_WIDTH / frame_width
                        frame = cv2.resize(
                            frame,
                            (
                                CAMERA_MAX_FRAME_WIDTH,
                                max(1, int(frame_height * scale)),
                            ),
                            interpolation=cv2.INTER_AREA,
                        )
                    with self.lock:
                        self.frame = frame
                        self.frame_time = time.monotonic()
                        self.frame_count += 1
                else:
                    now = time.monotonic()
                    if self.first_read_failure_time is None:
                        self.first_read_failure_time = now
                        self.read_failure_error = (
                            "The camera returned an empty or unsupported image frame."
                            if success
                            else "The camera stopped sending frames."
                        )
                    elif (
                        now - self.first_read_failure_time
                        >= CAMERA_READ_FAILURE_TIMEOUT_SECONDS
                    ):
                        self.error = (
                            f"{self.read_failure_error} Check the camera and "
                            "restart live video."
                        )
                        self.running = False
                        break
                    time.sleep(0.1)
        except cv2.error:
            self.error = (
                "Could not initialize the camera capture. Check the camera "
                "backend and requested resolution."
            )
            self.running = False
        finally:
            self.ready_event.set()
            if self.cap is not None:
                self.cap.release()
                self.cap = None
            self.running = False
            if self.owns_pc_camera:
                _release_pc_camera(self)

    def read(self):

        with self.lock:

            if self.frame is None:
                return None, None

            return self.frame.copy(), self.frame_time

    def read_latest(self):
        with self.lock:
            if self.frame is None:
                return None, None, self.frame_count
            return self.frame.copy(), self.frame_time, self.frame_count

    def get_stats(self):

        with self.lock:
            return self.frame_count

    def stop(self):

        self.running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)


def build_camera_stream_url(camera_url):
    address = camera_url.strip()

    try:
        parsed_url = urlsplit(address)
        port = parsed_url.port
    except ValueError as error:
        raise ValueError(
            "Enter a valid camera address, such as http://192.168.1.3:8080."
        ) from error

    if port == 0:
        raise ValueError("Use a camera port between 1 and 65535.")

    if parsed_url.scheme not in ("http", "https") or not parsed_url.hostname:
        raise ValueError(
            "Include http:// or https:// in the camera address, "
            "for example http://192.168.1.3:8080."
        )

    if parsed_url.username or parsed_url.password:
        raise ValueError("Enter the camera address without a username or password.")

    if parsed_url.path not in ("", "/") or parsed_url.query or parsed_url.fragment:
        raise ValueError(
            "Enter only the camera's base address; the app adds /video."
        )

    if re.fullmatch(r"[0-9.]+", parsed_url.hostname):
        try:
            ipaddress.ip_address(parsed_url.hostname)
        except ValueError as error:
            raise ValueError(
                "The camera IP address looks malformed. Put a colon before the "
                "port, for example http://192.168.1.3:8080."
            ) from error

    return address.rstrip("/") + "/video"


def _resolve_camera_source(camera_source, camera_url):
    if camera_source == "PC webcam":
        return 0

    if camera_source == "Android IP camera":
        if not camera_url.strip():
            raise ValueError("Enter your Android camera address.")
        return build_camera_stream_url(camera_url)

    raise ValueError("Select a supported camera source.")


def create_camera_stream(camera_source, camera_url="", existing_stream=None):
    source = _resolve_camera_source(camera_source, camera_url)
    if (
        existing_stream is not None
        and existing_stream.source == source
        and existing_stream.running
        and existing_stream.error is None
    ):
        return existing_stream
    return CameraStream(source)


def replace_camera_stream(existing_stream, camera_source, camera_url=""):
    candidate = create_camera_stream(
        camera_source,
        camera_url,
        existing_stream=existing_stream,
    )
    if candidate is existing_stream:
        return candidate, None

    if candidate.error:
        candidate.stop()
        return existing_stream, candidate.error

    if existing_stream is not None:
        existing_stream.stop()
    return candidate, None


def should_refresh_camera_preview(last_refresh_time, current_time):
    return (
        current_time - last_refresh_time
        >= CAMERA_PREVIEW_REFRESH_INTERVAL_SECONDS
    )


def capture_live_camera_sample(camera_url, on_sample=None):
    stream_url = build_camera_stream_url(camera_url)
    camera = CameraStream(stream_url)

    if camera.error:
        raise ValueError(camera.error)

    try:
        return detect_faces_in_live_stream(
            camera.read,
            on_sample=on_sample,
        )
    finally:
        camera.stop()


def render_camera_page():

    st.title("Camera Monitoring")
    st.caption("Live Camera Feed and Non-Identifying Face Detection")
    camera_source = st.selectbox(
        "Camera source",
        ["PC webcam", "Android IP camera"],
        key="camera_monitoring_source",
    )
    camera_url = ""
    if camera_source == "PC webcam":
        st.caption(
            "Uses the default camera on the computer running this app. "
            "For a remote deployment, this is the server's camera."
        )
    else:
        camera_url = st.text_input(
            "Android camera address",
            placeholder="http://192.168.1.3:8080",
            key="android_camera_url",
        )
        st.caption("Keep the phone and computer on the same Wi-Fi.")

    enable_detection = st.checkbox(
        "Enable Face Detection",
        value=True
    )

    if "camera_stream" not in st.session_state:
        st.session_state.camera_stream = None
    st.session_state.setdefault("camera_last_frame_number", 0)
    st.session_state.setdefault("camera_last_face_count", None)
    st.session_state.setdefault("camera_last_performance_update", 0.0)

    col1, col2 = st.columns(2)

    with col1:
        start = st.button(
            "Start Live Camera",
            width="stretch"
        )

    with col2:
        stop = st.button(
            "Stop Camera",
            width="stretch"
        )

    if stop:

        if st.session_state.camera_stream is not None:
            st.session_state.camera_stream.stop()

        st.session_state.camera_stream = None
        st.session_state.camera_last_frame_number = 0
        st.session_state.camera_last_face_count = None
        st.session_state.camera_last_performance_update = 0.0

    if start:
        old_camera = st.session_state.camera_stream
        try:
            camera, camera_error = replace_camera_stream(
                old_camera,
                camera_source,
                camera_url,
            )
        except ValueError as error:
            st.error(str(error))
        else:
            if camera_error:
                st.error(camera_error)
            else:
                st.session_state.camera_stream = camera
                st.session_state.camera_last_frame_number = 0
                st.session_state.camera_last_face_count = None
                st.session_state.camera_last_performance_update = 0.0

    camera = st.session_state.camera_stream

    if camera is None:
        st.info("Select a camera source and click Start Live Camera.")
        return

    st.success("Camera connected!")

    frame_placeholder = st.empty()
    st.session_state["camera_preview_reserved"] = False

    @st.fragment(run_every=CAMERA_PREVIEW_REFRESH_INTERVAL_SECONDS)
    def display_camera():
        if not st.session_state.camera_preview_reserved:
            frame_placeholder.empty()
            st.session_state.camera_preview_reserved = True

        status_placeholder = st.empty()
        performance_placeholder = st.empty()

        frame, frame_time, frame_number = camera.read_latest()
        if camera.error:
            status_placeholder.error(camera.error)
            return

        if frame is None:
            status_placeholder.warning("Waiting for camera frames...")
            return

        if frame_time is not None and time.monotonic() - frame_time > 2:
            status_placeholder.warning("Waiting for fresh live camera frames...")
            return

        if frame_number == st.session_state.camera_last_frame_number:
            status_placeholder.info("Waiting for the next live camera frame...")
            return
        st.session_state.camera_last_frame_number = frame_number

        original_height, original_width = frame.shape[:2]

        face_count = 0
        detection_ms = 0

        if enable_detection:
            detection_start = time.monotonic()
            face_count, display_frame = detect_faces_in_frame(frame)
            detection_ms = (time.monotonic() - detection_start) * 1000
        else:
            display_frame = frame

        success, encoded = cv2.imencode(
            ".jpg",
            display_frame,
            [cv2.IMWRITE_JPEG_QUALITY, CAMERA_PREVIEW_JPEG_QUALITY],
        )
        if not success:
            status_placeholder.error("Could not render the current camera frame.")
            return

        preview_bytes = encoded.tobytes()
        frame_placeholder.image(
            preview_bytes,
            alt="Live camera preview with face detection status",
            width="stretch",
        )

        if st.session_state.camera_last_face_count != face_count:
            st.session_state.camera_last_face_count = face_count
            status_placeholder.metric(
                "Faces Detected",
                face_count
            )

        frame_age_ms = (
            time.monotonic() - frame_time
        ) * 1000

        now = time.monotonic()
        if (
            now - st.session_state.camera_last_performance_update
            >= 1.0
        ):
            st.session_state.camera_last_performance_update = now
            performance_placeholder.caption(
                f"Camera frame: {original_width} × {original_height} | "
                f"Frame age: {frame_age_ms:.0f} ms | "
                f"Detection time: {detection_ms:.0f} ms"
            )

    display_camera()
