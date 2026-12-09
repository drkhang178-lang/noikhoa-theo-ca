"""Nội khoa theo ca: app ôn luyện trắc nghiệm nhiều người dùng, có hồ sơ riêng và bảng xếp hạng.

Dữ liệu người dùng lưu trong một kho GitHub riêng tư (khai báo trong Secrets của Streamlit).
Nếu chưa khai báo, app vẫn chạy nhưng chỉ lưu tạm trên máy chủ (mất khi app khởi động lại).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components

APP_DIR = Path(__file__).parent
VN_TZ = timezone(timedelta(hours=7))

CHUYEN_NGANH = [
    "Nội khoa", "Tim mạch", "Hồi sức cấp cứu", "Hô hấp", "Tiêu hóa", "Thận – Tiết niệu",
    "Nội tiết", "Cơ xương khớp", "Huyết học", "Truyền nhiễm", "Thần kinh", "Lão khoa",
    "Bác sĩ đa khoa", "Y học cổ truyền", "Ngoại khoa", "Sản – Nhi", "Điều dưỡng",
    "Bác sĩ nội trú", "Sinh viên Y", "Khác",
]

st.set_page_config(page_title="Nội khoa theo ca", page_icon="🩺", layout="wide",
                   initial_sidebar_state="collapsed")

BASE_CSS = """
<style>
  header[data-testid="stHeader"], footer, #MainMenu, [data-testid="stToolbar"],
  [data-testid="stDecoration"], [data-testid="stStatusWidget"] {display:none !important;}
  .nk-credit{position:fixed;left:0;right:0;bottom:0;height:30px;overflow:hidden;border-top:1px solid #E2E8F0;background:#fff;z-index:5;pointer-events:none}
  .nk-credit span{position:absolute;top:0;left:0;line-height:30px;white-space:nowrap;font-style:italic;font-size:13.5px;color:#475569;padding-left:100%;animation:nkrun 22s linear infinite}
  @keyframes nkrun{from{transform:translateX(0)}to{transform:translateX(-100%)}}
  @media (prefers-reduced-motion:reduce){.nk-credit span{padding-left:0;width:100%;text-align:center;animation:none}}
</style>
"""
APP_CSS = """
<style>
  html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"], [data-testid="stMain"] {overflow:hidden !important;}
  .block-container, [data-testid="stMainBlockContainer"] {padding:0 !important; max-width:100% !important;}
  [data-testid="stVerticalBlock"] {gap:0 !important;}
  [data-testid="stElementContainer"]:has(iframe), .element-container:has(iframe) {
    position:fixed !important; inset:0 !important; margin:0 !important; z-index:1;}
  iframe {display:block; border:0; width:100vw !important; height:100vh !important;}
</style>
"""
LOGIN_CSS = """
<style>
  .block-container, [data-testid="stMainBlockContainer"] {max-width:560px !important; padding-top:2.5rem !important; padding-bottom:4rem !important;}
  h1 {font-size:1.9rem !important;}
</style>
"""


# ---------------------------------------------------------------- lưu trữ
def slugify(name: str) -> str:
    s = unicodedata.normalize("NFD", name.strip().lower()).replace("đ", "d")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]


def hash_pin(pin: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{pin}".encode()).hexdigest()


class LocalStore:
    kind = "tạm thời"

    def __init__(self):
        self.dir = APP_DIR / ".nk_data"
        self.dir.mkdir(exist_ok=True)

    def get(self, uid):
        f = self.dir / f"{uid}.json"
        return (json.loads(f.read_text("utf-8")), None) if f.exists() else (None, None)

    def put(self, uid, data, sha=None):
        (self.dir / f"{uid}.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        return None

    def all(self):
        return [json.loads(f.read_text("utf-8")) for f in self.dir.glob("*.json")]


class GitHubStore:
    kind = "GitHub"

    def __init__(self, token, repo, branch="main", folder="users"):
        self.repo, self.branch, self.folder = repo, branch, folder
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}",
                               "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"})
        self.api = f"https://api.github.com/repos/{repo}/contents/{folder}"

    def get(self, uid):
        r = self.s.get(f"{self.api}/{uid}.json", params={"ref": self.branch}, timeout=20)
        if r.status_code == 404:
            return None, None
        r.raise_for_status()
        j = r.json()
        return json.loads(base64.b64decode(j["content"]).decode("utf-8")), j["sha"]

    def put(self, uid, data, sha=None):
        body = {"message": f"cap nhat {uid}", "branch": self.branch,
                "content": base64.b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode()}
        for _ in range(3):
            if sha:
                body["sha"] = sha
            r = self.s.put(f"{self.api}/{uid}.json", json=body, timeout=30)
            if r.status_code in (200, 201):
                return r.json()["content"]["sha"]
            if r.status_code in (409, 422):  # sha cũ: lấy lại rồi ghi đè
                _, sha = self.get(uid)
                continue
            r.raise_for_status()
        raise RuntimeError("Không ghi được dữ liệu lên GitHub")

    def all(self):
        r = self.s.get(self.api, params={"ref": self.branch}, timeout=20)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        names = [x["name"][:-5] for x in r.json() if x["name"].endswith(".json")]
        with ThreadPoolExecutor(8) as ex:
            return [d for d, _ in ex.map(self.get, names) if d]


@st.cache_resource
def get_store():
    try:
        cfg = st.secrets.get("github")
    except Exception:
        cfg = None
    if cfg and cfg.get("token") and cfg.get("repo"):
        return GitHubStore(cfg["token"], cfg["repo"], cfg.get("branch", "main"))
    return LocalStore()


@st.cache_data(ttl=60, show_spinner=False)
def load_board(_version: int):
    rows = []
    for d in get_store().all():
        sm = d.get("summary") or {}
        rows.append({"id": d["id"], "name": d["name"], "ck": d.get("ck", ""),
                     "ok": sm.get("ok", 0), "done": sm.get("done", 0), "pct": sm.get("pct", 0),
                     "cases": sm.get("cases", 0), "best": sm.get("best")})
    return rows, datetime.now(VN_TZ).strftime("%H:%M %d/%m/%Y")


def credit():
    st.markdown('<div class="nk-credit"><span>Design by Dr Khang</span></div>', unsafe_allow_html=True)


# ---------------------------------------------------------------- đăng nhập
def login_page(store):
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)
    st.title("🩺 Nội khoa theo ca")
    st.caption("Ôn luyện trắc nghiệm theo chuỗi ca lâm sàng · 1000 câu · 200 ca · 10 chuyên khoa")
    st.markdown("Mỗi người dùng một **biệt danh** riêng. Lần sau vào lại, nhập đúng biệt danh và **mã PIN** "
                "để tiếp tục tiến độ của mình, kể cả trên máy khác.")

    with st.form("login", border=True):
        name = st.text_input("Tên hoặc biệt danh", max_chars=40, placeholder="VD: BS Khang, Hà TM, Linh nội trú")
        ck = st.selectbox("Chuyên ngành", CHUYEN_NGANH, index=None, placeholder="Chọn chuyên ngành")
        pin = st.text_input("Mã PIN (4–6 chữ số, tự đặt ở lần đầu)", type="password", max_chars=6)
        ok = st.form_submit_button("Vào làm bài", type="primary", use_container_width=True)

    if ok:
        uid = slugify(name or "")
        if len(uid) < 2:
            st.error("Biệt danh cần ít nhất 2 ký tự chữ hoặc số.")
        elif not ck:
            st.error("Vui lòng chọn chuyên ngành.")
        elif not re.fullmatch(r"\d{4,6}", pin or ""):
            st.error("Mã PIN gồm 4 đến 6 chữ số.")
        else:
            with st.spinner("Đang mở hồ sơ..."):
                data, sha = store.get(uid)
                if data:
                    if hash_pin(pin, data["salt"]) != data["pin"]:
                        st.error(f"Biệt danh “{data['name']}” đã có người dùng. Nếu là bạn, hãy nhập đúng mã PIN; "
                                 "nếu không, hãy chọn biệt danh khác.")
                        return
                    if data.get("ck") != ck:
                        data["ck"] = ck
                        sha = store.put(uid, data, sha)
                else:
                    salt = secrets.token_hex(8)
                    data = {"id": uid, "name": name.strip(), "ck": ck, "salt": salt, "pin": hash_pin(pin, salt),
                            "created": datetime.now(VN_TZ).isoformat(timespec="seconds"),
                            "state": {}, "summary": {}}
                    sha = store.put(uid, data)
                    st.session_state.board_v = st.session_state.get("board_v", 0) + 1
                st.session_state.update(user=data, sha=sha, last_seq=-1)
            st.rerun()

    rows, _ = load_board(st.session_state.get("board_v", 0))
    if rows:
        rows = sorted(rows, key=lambda r: (-r["ok"], -r["pct"], r["name"]))[:5]
        st.markdown("#### Top 5 hiện tại")
        st.dataframe(
            [{"Hạng": i + 1, "Người dùng": r["name"], "Chuyên ngành": r["ck"], "Câu đúng": r["ok"],
              "Tỷ lệ đúng": f"{r['pct']}%" if r["done"] else "–"} for i, r in enumerate(rows)],
            hide_index=True, use_container_width=True)
    if isinstance(store, LocalStore):
        st.caption("⚠️ Chưa kết nối kho lưu trữ lâu dài: hồ sơ chỉ lưu tạm và sẽ mất khi app khởi động lại.")
    credit()


# ---------------------------------------------------------------- màn làm bài
nk_app = components.declare_component("nk_app", path=str(APP_DIR / "nk_component"))


def app_page(store):
    st.markdown(APP_CSS, unsafe_allow_html=True)
    u = st.session_state.user
    rows, at = load_board(st.session_state.get("board_v", 0))
    val = nk_app(user={"id": u["id"], "name": u["name"], "ck": u.get("ck", "")},
                 state=u.get("state") or {}, board=rows, board_at=at, store=store.kind,
                 key="nk", default=None)

    if isinstance(val, dict) and val.get("seq", 0) > st.session_state.get("last_seq", -1):
        st.session_state.last_seq = val["seq"]
        kind = val.get("kind")
        if kind in ("save", "logout") and "state" in val:
            u["state"] = val["state"]
            u["summary"] = val.get("summary") or {}
            u["updated"] = datetime.now(VN_TZ).isoformat(timespec="seconds")
            try:
                st.session_state.sha = store.put(u["id"], u, st.session_state.get("sha"))
            except Exception as e:  # không làm gián đoạn người dùng
                st.toast(f"Chưa lưu được tiến độ: {e}")
        if kind == "refresh":
            load_board.clear()
            st.session_state.board_v = st.session_state.get("board_v", 0) + 1
            st.rerun()
        if kind == "logout":
            load_board.clear()
            for k in ("user", "sha", "last_seq"):
                st.session_state.pop(k, None)
            st.rerun()


store = get_store()
st.markdown(BASE_CSS, unsafe_allow_html=True)
if "user" in st.session_state:
    app_page(store)
else:
    login_page(store)
