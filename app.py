import base64, tempfile, os
import streamlit as st
import core

st.set_page_config(page_title="Vaatuliyo AI", page_icon="🗣️", layout="centered")

# ---- Password gate (online app ma tamaro data bachavva) ----
_pw = os.getenv("APP_PASSWORD")
if _pw and st.session_state.get("ok") != True:
    entered = st.text_input("Password", type="password")
    if entered == _pw:
        st.session_state.ok = True
        st.rerun()
    st.stop()

st.title("🗣️ Vaatuliyo AI")
st.caption("Tamaro Gujarati Instagram content coach")

ss = st.session_state
ss.setdefault("snap", "")
ss.setdefault("trends", "")
ss.setdefault("history", [])

with st.sidebar:
    niche = st.text_input("Tamari niche", placeholder="jem ke: Gujarati food, fitness, comedy")
    if st.button("🔄 Instagram data lavo", use_container_width=True):
        with st.spinner("Instagram mathi data kheenchu chhu..."):
            try:
                acc = core.get_account()
                posts = core.get_posts(25)
                ss.snap = core.snapshot(acc, posts)
                st.success(f"@{acc['username']} - {len(posts)} posts mila")
            except Exception as e:
                st.error(f"Instagram error: {e}")
    if ss.snap:
        st.caption("✅ Data ready")

t1, t2, t3, t4 = st.tabs(["📊 Account", "🎬 Rating", "🔥 Trend & Next", "🎙️ Vaat karo"])

# ---- Account analysis ----
with t1:
    shots = st.file_uploader("Insights na screenshot (optional)", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
    if st.button("Account analyse karo"):
        if not ss.snap:
            st.warning("Pehla sidebar ma 'Instagram data lavo' dabavo.")
        else:
            imgs = [(f.type, base64.b64encode(f.read()).decode()) for f in shots]
            with st.spinner("Vichari rahyo chhu..."):
                st.markdown(core.analyze_account(ss.snap, imgs))

# ---- Video rating ----
with t2:
    video = st.file_uploader("Reel video", type=["mp4", "mov"])
    caption = st.text_area("Caption + hashtags")
    if st.button("Rating aapo") and video:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
            tmp.write(video.read())
            path = tmp.name
        with st.spinner("Video jovu chhu..."):
            frames = core.extract_frames(path)
            transcript = core.transcribe(path)
            r = core.rate_video(frames, caption, transcript, ss.snap)
        os.unlink(path)
        if "raw" in r:
            st.markdown(r["raw"])
        else:
            st.metric("Overall rating", f"{r['score']}/10")
            c = st.columns(4)
            for col, k in zip(c, ["hook", "visuals", "caption", "hashtags"]):
                col.metric(k.capitalize(), f"{r[k]}/10")
            st.info(r["verdict"])
            st.markdown("**✅ Saru chhe**\n" + "\n".join(f"- {x}" for x in r["good"]))
            st.markdown("**🛠️ Sudharo**\n" + "\n".join(f"- {x}" for x in r["fix"]))
            st.markdown(f"**Better hook:** {r['better_hook']}")
            st.markdown(f"**Better caption:** {r['better_caption']}")

# ---- Trends + next content ----
with t3:
    if st.button("🔥 Aaje shu trend ma chhe?"):
        with st.spinner("Web par shodhu chhu..."):
            ss.trends = core.find_trends(niche or "general", ss.snap)
    if ss.trends:
        st.markdown(ss.trends)
    if st.button("💡 Maro next content kayo?"):
        with st.spinner("Idea banavu chhu..."):
            st.markdown(core.next_content(niche or "general", ss.snap, ss.trends))

# ---- Voice assistant ----
with t4:
    st.write("Mic dabavi ne Gujarati ma poochho.")
    audio = st.audio_input("Bolo")
    typed = st.chat_input("Athva ahi lakho")
    question = typed
    if audio and not typed:
        key = hash(audio.getvalue())
        if ss.get("last_audio") != key:
            ss.last_audio = key
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                tmp.write(audio.getvalue())
            question = core.transcribe(tmp.name)
            os.unlink(tmp.name)
        else:
            question = None
    if question:
        ss.history.append({"role": "user", "content": question})
        reply = core.chat(ss.history[-10:], ss.snap)
        ss.history.append({"role": "assistant", "content": reply})
        ss.speak = core.speak(reply)
    for m in ss.history:
        st.chat_message(m["role"]).write(m["content"])
    if ss.get("speak"):
        st.audio(ss.speak, format="audio/mp3", autoplay=True)
