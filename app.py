import streamlit as st
import os
import shutil
import re
import zipfile
import cv2
import numpy as np
import yt_dlp
import ffmpeg
from io import BytesIO

# --- CONFIGURATION ---
st.set_page_config(page_title="Bitsbuffer Media Toolkit", layout="wide", page_icon="⚡")

MAX_SIZE = 500 * 1024  # 500 KB

# --- UTILS ---
def clean_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip()

def save_jpeg_under_size(image, max_size_bytes):
    quality = 95
    while quality > 10:
        is_success, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if is_success and len(buffer) <= max_size_bytes:
            return buffer.tobytes()
        quality -= 5
    return buffer.tobytes()

def process_smart_image(uploaded_file, target_type, custom_w=0, custom_h=0):
    file_bytes = np.asarray(bytearray(uploaded_file.read()), dtype=np.uint8)
    img = cv2.imdecode(file_bytes, cv2.IMREAD_UNCHANGED)
    
    # Drop Alpha
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    
    # Remove Logo (Top Right)
    h, w = img.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[0:150, w-150:w] = 255
    try:
        img = cv2.inpaint(img, mask, 3, cv2.INPAINT_TELEA)
    except: pass

    # Resize
    if target_type == "Portrait":
        img = cv2.resize(img, (800, 1200))
    elif target_type == "Landscape":
        img = cv2.resize(img, (1920, 1080))
    elif target_type == "Custom":
        img = cv2.resize(img, (custom_w, custom_h))
        
    return save_jpeg_under_size(img, MAX_SIZE)

# --- SIDEBAR ---
with st.sidebar:
    st.title("BITSBUFFER TOOLKIT")
    st.caption("Pro Edition v6.2 (Web)")
    st.markdown("---")
    menu = st.radio("Select Tool", ["Smart Images", "Video Converter", "Transcripts", "Tools/Renamer"])
    st.markdown("---")
    st.write("Made by Zainii 💙")

# --- TAB: SMART IMAGES ---
if menu == "Smart Images":
    st.header("🖼️ Smart Image Processor")
    st.info("Upload images to resize, remove logo, and compress under 500KB.")
    
    col1, col2 = st.columns(2)
    with col1:
        mode = st.selectbox("Output Mode", ["Portrait (800x1200)", "Landscape (1920x1080)", "Custom Size"])
    
    cust_w, cust_h = 0, 0
    if "Custom" in mode:
        with col2:
            cust_w = st.number_input("Width", value=500)
            cust_h = st.number_input("Height", value=500)
            
    uploaded_files = st.file_uploader("Upload Images", type=['jpg', 'png', 'jpeg'], accept_multiple_files=True)
    
    if uploaded_files and st.button("Process Images"):
        progress_bar = st.progress(0)
        zip_buffer = BytesIO()
        
        with zipfile.ZipFile(zip_buffer, "w") as zf:
            for idx, uploaded_file in enumerate(uploaded_files):
                target = mode.split()[0]
                processed_bytes = process_smart_image(uploaded_file, target, cust_w, cust_h)
                
                # Add to ZIP
                name = os.path.splitext(uploaded_file.name)[0] + ".jpg"
                zf.writestr(name, processed_bytes)
                progress_bar.progress((idx + 1) / len(uploaded_files))
                
        st.success(f"Processed {len(uploaded_files)} images!")
        st.download_button("Download All (ZIP)", zip_buffer.getvalue(), "processed_images.zip", "application/zip")

# --- TAB: VIDEO CONVERTER ---
elif menu == "Video Converter":
    st.header("🎥 Video Tools")
    
    option = st.radio("Action", ["Vertical Convert (1080x1920)", "Create Language Copies"])
    
    uploaded_video = st.file_uploader("Upload Video", type=['mp4', 'mov'])
    
    if uploaded_video:
        # Save temp
        tfile = f"temp_{uploaded_video.name}"
        with open(tfile, "wb") as f:
            f.write(uploaded_video.read())
            
        if option == "Vertical Convert (1080x1920)":
            if st.button("Convert to Vertical"):
                with st.spinner("Converting... (This may take time)"):
                    outfile = f"vertical_{uploaded_video.name}"
                    try:
                        (ffmpeg.input(tfile)
                         .output(outfile, vf='scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2', 
                                 vcodec='libx264', preset='fast', crf=24)
                         .overwrite_output()
                         .run(capture_stdout=True, capture_stderr=True))
                        
                        with open(outfile, "rb") as f:
                            st.download_button("Download Vertical Video", f, outfile)
                        os.remove(outfile)
                    except Exception as e:
                        st.error(f"Error: {e}")
                    os.remove(tfile)

        elif option == "Create Language Copies":
            prefixes = ["09_TR_", "08_PT_", "07_PL_", "06_IT_", "05_FR_", "04_ES_", "03_EN_", "02_DE_", "01_AR_"]
            base_name = st.text_input("Enter Base Name (e.g. Julia Roberts)", value="Video")
            
            if st.button("Generate Copies"):
                zip_buffer = BytesIO()
                with zipfile.ZipFile(zip_buffer, "w") as zf:
                    for pre in prefixes:
                        fname = f"{pre}{clean_name(base_name)}.mp4"
                        zf.write(tfile, fname)
                
                st.success("Copies Generated!")
                st.download_button("Download Copies (ZIP)", zip_buffer.getvalue(), "video_copies.zip")
                os.remove(tfile)

# --- TAB: TRANSCRIPTS ---
elif menu == "Transcripts":
    st.header("📜 YouTube Transcript Downloader")
    url = st.text_input("YouTube Video URL")
    
    if url and st.button("Fetch Transcript"):
        with st.spinner("Downloading Metadata & Subs..."):
            ydl_opts = {
                'skip_download': True, 'writesubtitles': True, 'writeautomaticsub': True,
                'writethumbnail': True, 'subtitleslangs': ['en', 'ru', 'ur', 'hi'],
                'outtmpl': 'downloaded_video'
            }
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    title = clean_name(info.get('title', 'transcript'))
                
                # Find files
                zip_buffer = BytesIO()
                with zipfile.ZipFile(zip_buffer, "w") as zf:
                    # Add Thumbnail
                    for f in os.listdir():
                        if f.startswith("downloaded_video") and f.endswith((".jpg", ".webp", ".png")):
                            zf.write(f, "Thumbnail.jpg")
                            os.remove(f)
                        if f.startswith("downloaded_video") and f.endswith(".vtt"):
                            zf.write(f, f"{title}_subs.vtt")
                            os.remove(f)
                            
                    # Add Info Text
                    desc = f"Title: {title}\nChannel: {info.get('uploader')}\n\n{info.get('description')}"
                    zf.writestr("VIDEO_DETAILS.txt", desc)
                
                st.success("Done!")
                st.download_button("Download Bundle", zip_buffer.getvalue(), f"{title}_data.zip")
                
            except Exception as e:
                st.error(f"Error: {e}")

# --- TAB: TOOLS ---
elif menu == "Tools/Renamer":
    st.header("🛠️ Master ID Renamer")
    
    master_id = st.text_input("Paste Master ID (e.g., 20251125-39-91-UK1-6)")
    uploaded_files = st.file_uploader("Upload Videos to Rename", accept_multiple_files=True)
    
    if uploaded_files and master_id and st.button("Rename Files"):
        match = re.search(r"^(.*?)UK(.*?)$", master_id)
        if match:
            id_prefix, id_suffix = match.groups()
            zip_buffer = BytesIO()
            
            with zipfile.ZipFile(zip_buffer, "w") as zf:
                for up_file in uploaded_files:
                    f_upper = up_file.name.upper()
                    new_code = "UK" # Default
                    
                    if "UKVO" in f_upper: new_code = "UKVO"
                    elif "ID" in f_upper: new_code = "INDO"
                    elif "EN" in f_upper: new_code = "UK"
                    elif "TH" in f_upper: new_code = "TH"
                    elif "VI" in f_upper: new_code = "VI"
                    else:
                        for lang in ["AR", "FR", "TR", "IT", "SP", "PL", "PT", "DE", "ES"]:
                            if lang in f_upper:
                                new_code = lang if lang != "ES" else "SP"
                                break
                    
                    ext = os.path.splitext(up_file.name)[1]
                    new_name = f"{id_prefix}{new_code}{id_suffix}{ext}"
                    
                    # Read and write to zip with new name
                    zf.writestr(new_name, up_file.read())
            
            st.success("Renaming Complete!")
            st.download_button("Download Renamed Files (ZIP)", zip_buffer.getvalue(), "renamed_videos.zip")
        else:
            st.error("Invalid Master ID format. Must contain 'UK'.")