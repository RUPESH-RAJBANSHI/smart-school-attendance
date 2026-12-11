
import cv2
import streamlit as st


def render_camera_page():

    st.title("Android Camera Monitoring")

    camera_url = st.text_input(
        "Enter your Android camera address",
        placeholder="http://192.168.1.100:8080"
    )

    if st.button("Connect Camera"):

        if not camera_url.strip():
            st.error("Please enter your camera address.")
            return

        stream_url = camera_url.rstrip("/") + "/video"

        cap = cv2.VideoCapture(stream_url)

        if not cap.isOpened():
            st.error("Unable to connect. Check your camera address and Wi-Fi.")
            cap.release()
            return

        st.success("Camera connected successfully!")

        frame_placeholder = st.empty()
        stop_camera = st.button("Stop Camera")

        while not stop_camera:
            success, frame = cap.read()

            if not success:
                st.warning("Unable to receive video.")
                break

            frame = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            frame_placeholder.image(
                frame,
                channels="RGB",
                width="stretch"
            )

        cap.release()
        st.info("Camera disconnected.")
