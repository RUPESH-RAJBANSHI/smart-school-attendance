
import ipaddress
import re
import threading
import time
from urllib.parse import urlsplit

import cv2
import streamlit as st

from services.video_face_detection import (
    detect_faces_in_frame,
    detect_faces_in_live_stream,
)

CAMERA_PREVIEW_INTERVAL_SECONDS = 0.15
CAMERA_PREVIEW_JPEG_QUALITY = 65
CAMERA_MAX_FRAME_WIDTH = 480


class CameraStream:

    def __init__(self, stream_url):
        self.frame = None
        self.frame_time = None
        self.frame_count = 0
        self.running = False
        self.lock = threading.Lock()
        self.error = None
        self.thread = None
        self.consecutive_read_failures = 0

        try:
            self.cap = cv2.VideoCapture(
                stream_url,
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    5000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    1500,
                ],
            )
        except cv2.error:
            self.error = (
                "Could not open the camera stream with a supported video "
                "backend. Check the camera address and OpenCV installation."
            )
            return

        if not self.cap.isOpened():
            self.error = (
                "Unable to connect to the Android camera. Confirm the camera "
                "server is running and the phone and computer are on the same Wi-Fi."
            )
            self.cap.release()
            return

        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.running = True

        self.thread = threading.Thread(
            target=self.update,
            daemon=True
        )

        self.thread.start()

    def update(self):

        while self.running:
            try:
                success, frame = self.cap.read()
            except cv2.error:
                self.error = "The camera stream stopped while reading frames."
                self.running = False
                break

            if success:
                self.consecutive_read_failures = 0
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
                self.consecutive_read_failures += 1
                if self.consecutive_read_failures >= 2:
                    self.error = (
                        "The camera stopped sending frames. Check the Android "
                        "camera stream and restart live video."
                    )
                    self.running = False
                    break
                time.sleep(0.1)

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

        self.cap.release()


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

    st.title("Android Camera Monitoring")
    st.caption("Live Camera Feed and Non-Identifying Face Detection")
    st.caption(
        "Replace the example address with the IP and port shown by your Android "
        "camera app. Keep the phone and computer on the same Wi-Fi."
    )

    camera_url = st.text_input(
        "Android Camera Address",
        placeholder="http://192.168.1.3:8080",
        key="android_camera_url"
    )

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
        st.rerun()

    if start:

        if not camera_url.strip():
            st.error("Please enter your Android camera address.")
            return

        try:
            stream_url = build_camera_stream_url(camera_url)
        except ValueError as error:
            st.error(str(error))
            return

        if st.session_state.camera_stream is not None:
            st.session_state.camera_stream.stop()
        st.session_state.camera_stream = None

        camera = CameraStream(stream_url)

        if camera.error:
            st.error(camera.error)
            return

        st.session_state.camera_stream = camera
        st.session_state.camera_last_frame_number = 0
        st.session_state.camera_last_face_count = None
        st.session_state.camera_last_performance_update = 0.0
        st.rerun()

    camera = st.session_state.camera_stream

    if camera is None:
        st.info("Enter your Android camera address and click Start Live Camera.")
        return

    st.success("Android camera connected!")

    frame_placeholder = st.empty()
    status_placeholder = st.empty()
    performance_placeholder = st.empty()

    @st.fragment(run_every=CAMERA_PREVIEW_INTERVAL_SECONDS)
    def display_camera():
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

        frame_placeholder.image(
            encoded.tobytes(),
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
