
import ipaddress
import re
from urllib.parse import urlsplit

import cv2
import streamlit as st
import threading
import time

from services.video_face_detection import detect_faces_in_live_stream


class CameraStream:

    def __init__(self, stream_url):

        self.cap = cv2.VideoCapture(
            stream_url,
            cv2.CAP_FFMPEG
        )

        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.frame = None
        self.frame_time = None
        self.frame_count = 0
        self.running = False
        self.lock = threading.Lock()
        self.error = None
        self.thread = None

        if not self.cap.isOpened():
            self.error = (
                "Unable to connect to the Android camera. Confirm the camera "
                "server is running and the phone and computer are on the same Wi-Fi."
            )
            self.cap.release()
            return

        self.running = True

        self.thread = threading.Thread(
            target=self.update,
            daemon=True
        )

        self.thread.start()

    def update(self):

        while self.running:

            success, frame = self.cap.read()

            if success:

                with self.lock:
                    self.frame = frame
                    self.frame_time = time.monotonic()
                    self.frame_count += 1

            else:
                time.sleep(0.05)

    def read(self):

        with self.lock:

            if self.frame is None:
                return None, None

            return self.frame.copy(), self.frame_time

    def get_stats(self):

        with self.lock:
            return self.frame_count

    def stop(self):

        self.running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)

        self.cap.release()


def resize_frame(frame, max_width=640, max_height=480):

    height, width = frame.shape[:2]

    scale = min(
        max_width / width,
        max_height / height,
        1.0
    )

    new_width = int(width * scale)
    new_height = int(height * scale)

    return cv2.resize(
        frame,
        (new_width, new_height),
        interpolation=cv2.INTER_AREA
    )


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

    col1, col2 = st.columns(2)

    with col1:
        start = st.button(
            "Start Live Camera",
            use_container_width=True
        )

    with col2:
        stop = st.button(
            "Stop Camera",
            use_container_width=True
        )

    if stop:

        if st.session_state.camera_stream is not None:
            st.session_state.camera_stream.stop()

        st.session_state.camera_stream = None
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

        camera = CameraStream(stream_url)

        if camera.error:
            st.error(camera.error)
            return

        st.session_state.camera_stream = camera
        st.rerun()

    camera = st.session_state.camera_stream

    if camera is None:
        st.info("Enter your Android camera address and click Start Live Camera.")
        return

    st.success("Android camera connected!")

    frame_placeholder = st.empty()
    status_placeholder = st.empty()
    performance_placeholder = st.empty()

    face_detector = cv2.CascadeClassifier(
        cv2.data.haarcascades
        + "haarcascade_frontalface_default.xml"
    )

    @st.fragment(run_every=0.10)
    def display_camera():

        frame, frame_time = camera.read()

        if frame is None:
            st.warning("Waiting for camera frames...")
            return

        original_height, original_width = frame.shape[:2]

        # Preserve the original aspect ratio.
        frame = resize_frame(
            frame,
            max_width=640,
            max_height=640
        )

        face_count = 0
        detection_ms = 0

        if enable_detection:

            # Use a smaller grayscale image for faster detection.
            detection_frame = cv2.resize(
                frame,
                (0, 0),
                fx=0.5,
                fy=0.5,
                interpolation=cv2.INTER_AREA
            )

            gray = cv2.cvtColor(
                detection_frame,
                cv2.COLOR_BGR2GRAY
            )

            detection_start = time.monotonic()

            faces = face_detector.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(30, 30)
            )

            detection_ms = (
                time.monotonic() - detection_start
            ) * 1000

            face_count = len(faces)

            # Convert detection coordinates back to display size.
            for (x, y, w, h) in faces:

                x = int(x * 2)
                y = int(y * 2)
                w = int(w * 2)
                h = int(h * 2)

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x + w, y + h),
                    (0, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    "Face Detected",
                    (x, max(20, y - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2
                )

        rgb_frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        frame_placeholder.image(
            rgb_frame,
            channels="RGB",
            width="stretch"
        )

        status_placeholder.metric(
            "Faces Detected",
            face_count
        )

        frame_age_ms = (
            time.monotonic() - frame_time
        ) * 1000

        performance_placeholder.caption(
            f"Original resolution: {original_width} × {original_height} | "
            f"Frame age: {frame_age_ms:.0f} ms | "
            f"Detection time: {detection_ms:.0f} ms"
        )

    display_camera()
