import time

import streamlit as st

from services.authentication import (
    AuthenticatedUser,
    authenticate_user,
    create_initial_admin,
    get_active_user,
    staff_user_count,
)


def _show_initial_setup() -> AuthenticatedUser | None:
    st.title("Create the first administrator")
    st.info(
        "Create a strong administrator password. Staff accounts can be added "
        "after signing in."
    )
    with st.form("initial_admin_setup"):
        username = st.text_input("Administrator username")
        password = st.text_input("Password", type="password")
        confirm_password = st.text_input(
            "Confirm password",
            type="password",
        )
        submitted = st.form_submit_button(
            "Create administrator",
            type="primary",
        )

    if not submitted:
        return None
    if password != confirm_password:
        st.error("The passwords do not match.")
        return None

    try:
        user = create_initial_admin(username, password)
    except ValueError as error:
        st.error(str(error))
        return None

    st.session_state.authenticated_user = {
        "id": user.id,
        "username": user.username,
        "role": user.role,
    }
    st.rerun()
    return None


def render_auth_gate() -> AuthenticatedUser | None:
    saved_user = st.session_state.get("authenticated_user")
    if isinstance(saved_user, dict) and isinstance(saved_user.get("id"), int):
        user = get_active_user(saved_user["id"])
        if user is not None:
            return user
        st.session_state.pop("authenticated_user", None)
        st.session_state.pop("student_face_templates", None)

    if staff_user_count() == 0:
        return _show_initial_setup()

    lock_until = st.session_state.get("login_lock_until", 0.0)
    if time.monotonic() < lock_until:
        st.error("Sign-in is temporarily locked after repeated failed attempts.")
        return None

    st.title("Staff sign in")
    with st.form("staff_login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")

    if submitted:
        user = authenticate_user(username, password)
        if user is None:
            attempts = st.session_state.get("login_failed_attempts", 0) + 1
            st.session_state.login_failed_attempts = attempts
            if attempts >= 5:
                st.session_state.login_lock_until = time.monotonic() + 30
                st.session_state.login_failed_attempts = 0
            st.error("The username or password is incorrect.")
            return None
        st.session_state.pop("login_failed_attempts", None)
        st.session_state.pop("login_lock_until", None)
        st.session_state.authenticated_user = {
            "id": user.id,
            "username": user.username,
            "role": user.role,
        }
        st.rerun()
    return None


def clear_authenticated_session() -> None:
    for key in (
        "camera_stream",
        "continuous_attendance_stream",
        "registration_camera_stream",
    ):
        stream = st.session_state.get(key)
        if stream is not None:
            stream.stop()
    st.session_state.clear()
