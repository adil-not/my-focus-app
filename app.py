import streamlit as st
import json
import os
import re
from github import Github

# Setup layout and styling
st.set_page_config(page_title="Cloud Focus Tracker", layout="wide")

# --- GITHUB CLOUD STORAGE SETUP ---
GITHUB_TOKEN = st.secrets.get("GITHUB_TOKEN", "")
REPO_NAME = st.secrets.get("REPO_NAME", "")

def get_video_id(url):
    match = re.search(r'(?:v=|\/embed\/|\/1\/|\/v\/|youtu\.be\/)([a-zA-Z0-9_-]{11})', url)
    return match.group(1) if match else None

def load_data_from_cloud():
    raw_data = {}
    if not GITHUB_TOKEN or not REPO_NAME:
        if os.path.exists("progress.json"):
            with open("progress.json", "r") as f:
                raw_data = json.load(f)
    else:
        try:
            g = Github(GITHUB_TOKEN)
            repo = g.get_repo(REPO_NAME)
            file_content = repo.get_contents("progress.json", ref="main")
            raw_data = json.loads(file_content.decoded_content.decode())
        except:
            raw_data = {}

    if "playlists" not in raw_data or not raw_data["playlists"]:
        default_urls = []
        if os.path.exists("playlist.txt"):
            with open("playlist.txt", "r") as f:
                default_urls = [line.strip() for line in f if get_video_id(line.strip())]
        if not default_urls:
            default_urls = ["https://youtube.com"]
            
        old_progress = {k: v for k, v in raw_data.items() if isinstance(v, dict)}
        raw_data = {
            "playlists": {
                "Course 1": default_urls
            },
            "progress": old_progress
        }
    return raw_data

def save_data_to_cloud(data):
    with open("progress.json", "w") as f:
        json.dump(data, f, indent=4)
        
    if GITHUB_TOKEN and REPO_NAME:
        try:
            g = Github(GITHUB_TOKEN)
            repo = g.get_repo(REPO_NAME)
            json_string = json.dumps(data, indent=4)
            try:
                contents = repo.get_contents("progress.json", ref="main")
                repo.update_file(
                    path=contents.path, 
                    message="Sync multi-playlist data", 
                    content=json_string, 
                    sha=contents.sha, 
                    branch="main"
                )
            except Exception:
                repo.create_file(
                    path="progress.json", 
                    message="Initialize multi-playlist data", 
                    content=json_string, 
                    branch="main"
                )
            return True
        except Exception as e:
            st.error(f"❌ Cloud Sync Error: {e}")
            return False
    return True

# Load all playlists and progress
app_data = load_data_from_cloud()
playlists = app_data["playlists"]
progress_data = app_data["progress"]

# --- SIDEBAR: COURSE SWITCHER & MANAGER ---
st.sidebar.header("📚 Select Your Course")
playlist_names = list(playlists.keys())

if "selected_playlist" not in st.session_state or st.session_state.selected_playlist not in playlist_names:
    st.session_state.selected_playlist = playlist_names[0]

selected_playlist = st.sidebar.selectbox(
    "Active Playlist", 
    playlist_names, 
    index=playlist_names.index(st.session_state.selected_playlist)
)

if selected_playlist != st.session_state.selected_playlist:
    st.session_state.selected_playlist = selected_playlist
    st.session_state.current_index = 0
    st.rerun()

# Create New Playlist
with st.sidebar.expander("➕ Create New Playlist"):
    new_name = st.text_input("Course Name (e.g., Chemistry)")
    new_links = st.text_area("YouTube Links (one per line)")
    if st.button("Save New Course"):
        if new_name and new_links:
            urls = [line.strip() for line in new_links.split("\n") if get_video_id(line.strip())]
            if urls:
                app_data["playlists"][new_name] = urls
                if save_data_to_cloud(app_data):
                    st.session_state.selected_playlist = new_name
                    st.session_state.current_index = 0
                    st.rerun()
            else:
                st.error("No valid YouTube links found.")
        else:
            st.warning("Enter both a name and at least one link.")

# Add Videos to Current Course
with st.sidebar.expander("📝 Add Videos to Current Course"):
    more_links = st.text_area("Paste extra links (one per line)", key="add_more")
    if st.button("Add Videos"):
        urls = [line.strip() for line in more_links.split("\n") if get_video_id(line.strip())]
        if urls:
            app_data["playlists"][selected_playlist].extend(urls)
            if save_data_to_cloud(app_data):
                st.rerun()

# Delete Current Course (only shown if you have more than 1 playlist)
if len(playlist_names) > 1:
    with st.sidebar.expander("🗑️ Delete Current Course"):
        st.warning(f"Delete **{selected_playlist}** permanently?")
        if st.button("Confirm Delete Course", type="primary"):
            del app_data["playlists"][selected_playlist]
            if save_data_to_cloud(app_data):
                st.session_state.selected_playlist = list(app_data["playlists"].keys())[0]
                st.session_state.current_index = 0
                st.rerun()

st.sidebar.write("---")

# --- PROCESS CURRENT PLAYLIST VIDEOS ---
current_urls = playlists[selected_playlist]
videos = []
for idx, url in enumerate(current_urls):
    v_id = get_video_id(url)
    if v_id:
        videos.append({"url": url, "id": v_id, "orig_idx": idx})
        if v_id not in progress_data:
            progress_data[v_id] = {"completed": False, "saved_seconds": 0}

st.title(f"🎯 {selected_playlist}")

if not videos:
    st.info("This course has no valid videos yet. Add some links using **📝 Add Videos to Current Course** in the sidebar!")
    st.stop()

# --- SIDEBAR VIDEO LIST & PROGRESS ---
st.sidebar.header("📋 Video List")
total_videos = len(videos)
completed_videos = sum(1 for v in videos if progress_data[v["id"]]["completed"])
completion_rate = completed_videos / total_videos if total_videos > 0 else 0

st.sidebar.write(f"**Course Progress: {completed_videos}/{total_videos}**")
st.sidebar.progress(completion_rate)
st.sidebar.write("---")

if "current_index" not in st.session_state or st.session_state.current_index >= len(videos):
    st.session_state.current_index = 0

for i, video in enumerate(videos):
    status = "✅" if progress_data[video["id"]]["completed"] else "⬜"
    button_label = f"▶️ {status} Video {i+1}" if i == st.session_state.current_index else f"{status} Video {i+1}"
    if st.sidebar.button(button_label, key=f"btn_{selected_playlist}_{i}_{video['id']}"):
        st.session_state.current_index = i

# --- MAIN FOCUS SCREEN ---
active_video = videos[st.session_state.current_index]
video_state = progress_data[active_video["id"]]
current_start_time = video_state.get("saved_seconds", 0)

minutes = current_start_time // 60
seconds = current_start_time % 60
if current_start_time > 0:
    st.info(f"⏳ Resuming video from **{minutes}m {seconds}s**")

# FIXED: Standard YouTube watch URL format so the video always loads
clean_youtube_url = f"https://www.youtube.com/watch?v={active_video['id']}"
st.video(clean_youtube_url, start_time=current_start_time)

st.write("---")

# --- SAVE CONTROLS ---
st.subheader("⏱️ Save Your Playback Position")
col1, col2, col3 = st.columns(3)
with col1:
    input_minutes = st.number_input("Minutes", min_value=0, max_value=600, value=int(minutes), step=1)
with col2:
    input_seconds = st.number_input("Seconds", min_value=0, max_value=59, value=int(seconds), step=1)
with col3:
    st.write(" ")
    st.write(" ")
    if st.button("💾 Lock current time position", use_container_width=True):
        total_seconds = (input_minutes * 60) + input_seconds
        app_data["progress"][active_video["id"]]["saved_seconds"] = total_seconds
        if save_data_to_cloud(app_data):
            st.toast("✅ Time saved directly to the cloud tracker!", icon="💾")
            st.rerun()

st.write("---")

# --- COMPLETE & DELETE VIDEO BUTTONS ---
action_col1, action_col2 = st.columns([3, 1])

with action_col1:
    is_done = video_state["completed"]
    if st.button("🎉 Mark Video as Completely Finished" if not is_done else "🔄 Reset Video to Uncompleted", type="primary", use_container_width=True):
        app_data["progress"][active_video["id"]]["completed"] = not is_done
        if not is_done:
            app_data["progress"][active_video["id"]]["saved_seconds"] = 0
        if save_data_to_cloud(app_data):
            st.rerun()

with action_col2:
    if st.button("🗑️ Remove Video", use_container_width=True):
        app_data["playlists"][selected_playlist].pop(active_video["orig_idx"])
        if save_data_to_cloud(app_data):
            st.session_state.current_index = max(0, st.session_state.current_index - 1)
            st.rerun()
