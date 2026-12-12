
import cv2
import streamlit as st
import time


def render_camera_page():

    st.title("Android Camera Monitoring")
    st.caption("Live Camera Feed and Face Detection")

    # Camera address
    camera_url = st.text_input(
        "Android Camera Address",
        placeholder="http://192.168.1.3:8080",
        key="android_camera_url"
    )

    # Camera settings
    enable_detection = st.checkbox(
        "Enable Face Detection",
        value=True
    )

    # Initialize session state
    if "camera_running" not in st.session_state:
        st.session_state.camera_running = False

    # Camera controls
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

    # Start camera
    if start:
        if not camera_url.strip():
            st.error("Please enter your Android camera address.")
            return

        st.session_state.camera_running = True

    # Stop camera
    if stop:
        st.session_state.camera_running = False
        st.rerun()

    # Camera display
    if st.session_state.camera_running:

        stream_url = camera_url.rstrip("/") + "/video"

        st.info("Connecting to Android camera...")

        cap = cv2.VideoCapture(
            stream_url,
            cv2.CAP_FFMPEG
        )

        # Request a small buffer where supported
        cap = cv2.VideoCapture(stream_url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not cap.isOpened():
            st.error("Unable to connect to Android camera.")
            st.session_state.camera_running = False
            cap.release()
            return

        st.success("Android camera connected!")

        frame_placeholder = st.empty()
        status_placeholder = st.empty()

        # Load face detector
        face_detector = cv2.CascadeClassifier(
            cv2.data.haarcascades +
            "haarcascade_frontalface_default.xml"
        )

        try:
            while st.session_state.camera_running:

                success, frame = cap.read()

                if not success:
                    status_placeholder.warning(
                        "Unable to receive video from camera."
                    )
                    break

                # Resize video for faster display
                frame = cv2.resize(
                    frame,
                    (640, 480)
                )

                face_count = 0

                # Face detection only (not identity recognition)
                if enable_detection:

                    gray = cv2.cvtColor(
                        frame,
                        cv2.COLOR_BGR2GRAY
                    )

                    faces = face_detector.detectMultiScale(
                        gray,
                        scaleFactor=1.2,
                        minNeighbors=5,
                        minSize=(40, 40)
                    )

                    face_count = len(faces)

                    for (x, y, w, h) in faces:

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
                            (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            (0, 255, 0),
                            2
                        )

                # Convert BGR to RGB
                frame = cv2.cvtColor(
                    frame,
                    cv2.COLOR_BGR2RGB
                )

                # Display live video
                frame_placeholder.image(
                    frame,
                    channels="RGB",
                    width="stretch"
                )

                status_placeholder.metric(
                    "Faces Detected",
                    face_count
                )

                time.sleep(0.01)

        except Exception as error:
            st.error(f"Camera error: {error}")

        finally:
            cap.release()
            st.session_state.camera_running = False

        st.info("Camera stopped.")

