
import streamlit as st

st.set_page_config(
    page_title="Vision-Guard",
    page_icon="👁️",
    layout="wide"
)

st.title("👁️ Vision-Guard")
st.subheader("AI-Powered Assistive Technology")

st.info(
    "An experimental AI assistant designed "
    "to help visually impaired people understand "
    "their surroundings."
)

st.warning(
    "Safety Notice: Vision-Guard is experimental. "
    "It is not a replacement for a white cane, "
    "guide dog, or established mobility practices."
)

st.header("📷 Image Understanding")

uploaded_file = st.file_uploader(
    "Upload an image",
    type=["jpg", "jpeg", "png"]
)

if uploaded_file is not None:
    st.image(
        uploaded_file,
        caption="Uploaded Image",
        use_container_width=True
    )

    st.success("Image uploaded successfully!")

    st.info(
        "AI image description functionality "
        "will be added in the next development step."
    )

st.divider()

st.header("🔊 Voice Assistance")
st.write("Voice description and text reading will be added next.")

st.header("📖 Text Recognition (OCR)")
st.write("OCR functionality will be added in a future step.")

st.divider()

st.caption("Vision-Guard | College Project | Prototype v0.1")
