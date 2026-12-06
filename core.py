import os, json, base64, io, requests, cv2
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
TOKEN = os.getenv("IG_ACCESS_TOKEN")
IG_ID = os.getenv("IG_USER_ID")
GRAPH = "https://graph.facebook.com/v21.0"
client = Anthropic()

PERSONA = (
    "Tu 'Vaatuliyo AI' chhe: Instagram creator no friendly, vaato-vaato ma samjavto Gujarati content coach. "
    "Hamesha Gujarati lipi (ગુજરાતી) ma jawab aapje, saral bhasha ma, thodo mazaak sathe. "
    "Sachi, seedhi salah aapje; khoti prashansa nahi. Number/data hoy to enna aadhare vaat kar."
)


# ---------- Instagram ----------
def _get(path, **params):
    params["access_token"] = TOKEN
    r = requests.get(f"{GRAPH}/{path}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def get_account():
    return _get(IG_ID, fields="username,followers_count,follows_count,media_count,biography")


def get_insights(media_id):
    for metrics in ("reach,saved,shares,total_interactions,views", "reach,saved,shares", "reach,saved"):
        try:
            data = _get(f"{media_id}/insights", metric=metrics)["data"]
            return {d["name"]: d["values"][0]["value"] for d in data}
        except requests.HTTPError:
            continue
    return {}


def get_posts(limit=25):
    fields = "id,caption,media_type,permalink,timestamp,like_count,comments_count"
    posts = _get(f"{IG_ID}/media", fields=fields, limit=limit)["data"]
    for p in posts:
        p["insights"] = get_insights(p["id"])
    return posts


def snapshot(account, posts):
    """Account + posts nu compact text summary (Claude ne moklva mate)."""
    lines = [f"Account: @{account.get('username')} | followers {account.get('followers_count')} | posts {account.get('media_count')}"]
    for p in posts:
        ins = p.get("insights", {})
        cap = (p.get("caption") or "")[:200].replace("\n", " ")
        lines.append(
            f"- {p['timestamp'][:16]} | {p['media_type']} | likes {p.get('like_count')} | comments {p.get('comments_count')} "
            f"| {ins} | caption: {cap}"
        )
    return "\n".join(lines)


# ---------- Claude ----------
def _text(resp):
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def ask(prompt, system=PERSONA, content=None, tools=None, max_tokens=2000):
    msg = content if content else prompt
    resp = client.messages.create(
        model=MODEL, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": msg}], tools=tools or [],
    )
    return _text(resp)


def chat(history, snap):
    """history = [{'role','content'}, ...]"""
    system = PERSONA + "\nVoice jawab hoy etle 3-4 nana vakyo ma bol.\n\nAccount data:\n" + snap
    resp = client.messages.create(model=MODEL, max_tokens=600, system=system, messages=history)
    return _text(resp)


def analyze_account(snap, screenshots=()):
    content = [{"type": "image", "source": {"type": "base64", "media_type": m, "data": d}} for m, d in screenshots]
    content.append({"type": "text", "text": (
        "Aa mara Instagram account no data chhe:\n" + snap +
        "\n\nAnalyse kar: 1) top 3 chalela content ane kem chalyo, 2) kayo content na chalyo ane kem, "
        "3) best posting time/format, 4) 3 sidhi salah. Short ane point-wise."
    )})
    return ask(None, content=content, max_tokens=1500)


def extract_frames(video_path, n=8):
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    frames = []
    for i in range(n):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + 0.5) / n))
        ok, f = cap.read()
        if ok:
            f = cv2.resize(f, (512, int(512 * f.shape[0] / f.shape[1])))
            frames.append(base64.b64encode(cv2.imencode(".jpg", f)[1]).decode())
    cap.release()
    return frames


def transcribe(path):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    model = WhisperModel(os.getenv("WHISPER_MODEL", "base"), compute_type="int8")
    segs, _ = model.transcribe(path)  # language auto-detect (Gujarati/Hindi/English)
    return " ".join(s.text for s in segs)


def rate_video(frames, caption, transcript, snap):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": f}} for f in frames]
    content.append({"type": "text", "text": (
        f"Aa mara reel na frames (order ma) chhe.\nCaption: {caption}\nTranscript: {transcript or 'nathi'}\n\n"
        f"Mara account no past data:\n{snap}\n\n"
        "Rating aapo. Faqat JSON return karo (koi bija shabdo nahi):\n"
        '{"score": 1-10, "hook": 1-10, "visuals": 1-10, "caption": 1-10, "hashtags": 1-10, '
        '"verdict": "ek line", "good": ["..."], "fix": ["..."], "better_caption": "...", "better_hook": "..."}\n'
        "Badhi text Gujarati lipi ma. Mara past data sathe compare karine rating aapo."
    )})
    raw = ask(None, content=content, max_tokens=1500)
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}


def find_trends(niche, snap):
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]
    return ask(
        f"Meri niche: {niche}\nMara account no data:\n{snap}\n\n"
        "Web par search karine aaje India/Gujarat ma aa niche ma trending topics, formats ane audio/ideas shodh. "
        "Top 5 trend aapo: topic, kem trending, mara account ne kem fit thay. Source naam sathe.",
        tools=tools, max_tokens=2500,
    )


def next_content(niche, snap, trends=""):
    return ask(
        f"Niche: {niche}\nAccount data:\n{snap}\n\nTrends:\n{trends or '(nathi)'}\n\n"
        "Maro next reel kayo hovo joiye? 3 idea aapo, darek ma: topic, hook (pehla 3 sec), "
        "scene-by-scene short plan, caption, hashtags, ane expected rating (1-10) kem."
    )


# ---------- Voice ----------
def speak(text):
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(text=text, lang="gu").write_to_fp(buf)
    return buf.getvalue()
