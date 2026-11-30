import streamlit as st
import pandas as pd
import datetime
import os
import base64
import time
import requests  
import json
import io
import tempfile
from request_persistence import (
    DATABASE_IO_LOCK, database_fingerprint, verify_database_snapshot, write_database_snapshot,
    capture_database_baseline, database_changes, verify_database_changes, guard_database_rows,
)
from ai_assistant import render_ai_operations_assistant
from request_database_sync import (
    CLEANUP_STATES, PURGED_IDS, next_request_id, read_database_chunks, request_ids,
    snapshot_head, sync_database, verify_purge,
)
from mobile_camera import mobile_camera_input
from request_performance import (
    github_blob_digest, cached_github_blob, remember_github_blob,
    cached_database_frame, LocalSnapshotChanged,
)
from approval_state import (
    normalize_approval_statuses,
    repair_approval_statuses_in_file, validate_approval_batch,
)
from line_notifications import (
    get_line_settings, save_line_settings, send_line_notification,
    deployment_line_credentials, publish_line_state,
)
try:
    import openpyxl
    from openpyxl.styles import Border, Side, Alignment
except ImportError:
    pass 

# --- 1. 系統鎖定與介面設定 ---
st.session_state['sys_choice'] = "請款單系統"
st.set_page_config(page_title="時研-請款單系統", layout="wide", page_icon="🏢")

# ==========================================
# 🎨 核心 CSS 魔法：系統介面純淨美化升級
# ==========================================
st.markdown("""
<style>
/* ★ 正式版專用：將測試區選單變灰色且不可點選 ★ */
[data-testid="stSidebarNav"] ul li:last-child { pointer-events: none !important; opacity: 0.4 !important; filter: grayscale(100%) !important; }

/* 隱藏預設導覽列與防止 x 軸溢出 */
[data-testid="stSidebarNav"] ul li:nth-child(1) { display: none !important; }
.stApp { overflow-x: hidden; }

/* 整體背景漸變 */
.stApp {
    background: linear-gradient(180deg, #F1F5F9 0%, #E2E8F0 100%);
}

/* 側邊欄渐變和文字顏色 */

/* 側邊欄展開區塊 (Expander) 強制透明背景與白字 */
[data-testid="stSidebar"] details,
[data-testid="stSidebar"] details summary,
[data-testid="stSidebar"] div[data-testid="stExpanderDetails"] {
    background-color: transparent !important;
    background: transparent !important;
    border: none !important;
}
/* 確保上傳拖曳區的背景是白色的，文字是黑色的 */
div[data-testid="stFileUploader"] section { background-color: #ffffff !important; border: 2px dashed #cbd5e1 !important; }
div[data-testid="stFileUploader"] label, div[data-testid="stFileUploadDropzone"] p, div[data-testid="stFileUploadDropzone"] span, div[data-testid="stFileUploadDropzone"] small { color: #1E293B !important; }
div[data-testid="stFileUploadDropzone"] > div > svg { fill: #64748B !important; }

/* 1. 殺掉所有深色背景！讓黑黑一坨徹底消失！ */
div[data-testid="stUploadedFile"], 
div[data-testid="stUploadedFile"] * {
    background-color: transparent !important;
    background: transparent !important;
}

/* 2. 隱藏 Streamlit 原廠醜醜的圖示 */
div[data-testid="stUploadedFile"] svg {
    display: none !important;
}

/* 3. 強制將圖示容器替換成微軟 Excel 的彩色 SVG 向量圖形 */
div[data-testid="stUploadedFile"] > div > div:first-child {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E%3Cpath fill='%23185C37' d='M21,14L7,16v15l14,2V14z'/%3E%3Cpath fill='%2321A366' d='M21,14v19l20-2V16L21,14z'/%3E%3Cpath fill='%23107C41' d='M41,48H7c-2.2,0-4-1.8-4-4V4c0-2.2,1.8-4,4-4h34c2.2,0,4,1.8,4,4v40C45,46.2,43.2,48,41,48z'/%3E%3Cpath fill='%2333C481' d='M41,16H21v17h20V16z'/%3E%3Cpath fill='%23FFFFFF' d='M36.2,27.1l-3.3-5.2h-3l2.2,3.8c0.1,0.2,0.2,0.4,0.2,0.6c0,0.1-0.1,0.3-0.2,0.6l-2.4,4.2h3.1l2-3.6 c0.1-0.2,0.2-0.3,0.3-0.5c0.1,0.2,0.2,0.4,0.3,0.5l2.1,3.6h2.9l-3.5-5.3l3.2-4.9h-3L36.2,27.1z'/%3E%3C/svg%3E") !important;
    background-size: contain !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    width: 32px !important;
    height: 32px !important;
    min-width: 32px !important;
}

/* 4. 恢復右邊的刪除按鈕 (X) 的顯示，並變成紅色 */
div[data-testid="stUploadedFile"] button svg {
    display: block !important;
    fill: #ef4444 !important; /* 紅色更顯眼 */
    width: 18px !important;
    height: 18px !important;
}

/* 5. 確保檔名與大小的文字是深色清晰的 */
div[data-testid="stUploadedFile"] div[data-testid="stText"],
div[data-testid="stUploadedFile"] p,
div[data-testid="stUploadedFile"] span,
div[data-testid="stUploadedFile"] small {
    color: #1E293B !important;
}

/* 「目前系統」標籤，直接白字 */
[data-testid="stSidebar"] code {
    background: transparent !important;
    background-color: transparent !important;
    border: none !important;
    color: #3d3934 !important;
    padding: 0 !important;
    font-size: 15px !important;
    box-shadow: none !important;
}

/* 側邊欄按鈕 (如：登出系統)，變成淺綠色，字體黑色 */
/* 側邊欄 Logo 文字 */
[data-testid="stSidebar"] .时研logo {
    color: #3d3934 !important;
    font-size: 20px;
    font-weight: 700;
    text-align: center;
    margin-bottom: 20px;
}
[data-testid="stSidebarNav"] ul li div:hover {
    background-color: rgba(0, 191, 255, 0.2);
}

/* 卡片與主要內容區域 */
[data-testid="stForm"], div.stExpander > div[role="button"], [data-testid="stDataFrame"] {
    background-color: rgba(240, 244, 248, 0.8) !important;
    backdrop-filter: blur(10px);
    border-radius: 16px;
    padding: 20px;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.2);
}
[data-testid="stForm"] *, div.stExpander * {
    color: #1E293B;
}

/* 縮小輸入框、下拉選單與按鈕 */
.stTextInput div[data-baseweb="input"], .stSelectbox div[data-baseweb="select"], .stTextArea textarea, .stNumberInput div[data-baseweb="input"] {
    border-radius: 8px !important;
    border: 1px solid #CBD5E1 !important;
    background-color: rgba(224, 231, 255, 0.5) !important;
    transition: all 0.3s ease;
    overflow: hidden !important;
}
.stTextInput input, .stNumberInput input {
    background-color: transparent !important;
    color: #1E293B !important;
    padding-top: 4px !important;
    padding-bottom: 4px !important;
    min-height: 32px !important;
    height: auto !important;
    border: none !important;
}
.stSelectbox div[data-baseweb="select"], .stTextArea textarea {
    color: #1E293B !important;
    padding-top: 4px !important;
    padding-bottom: 4px !important;
    min-height: 32px !important;
    height: auto !important;
}
.stTextInput div[data-baseweb="input"]:focus-within, .stSelectbox div[data-baseweb="select"]:focus-within, .stTextArea textarea:focus, .stNumberInput div[data-baseweb="input"]:focus-within {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2) !important;
    background-color: #ffffff !important;
}
.stTextInput div[data-baseweb="input"] div {
    background-color: transparent !important;
}

/* 側邊欄輸入框與下拉選單強制黑字與黑色箭頭 */
[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] *,
[data-testid="stSidebar"] .stTextInput input,
[data-testid="stSidebar"] .stSelectbox svg {
    color: #1E293B !important;
    fill: #1E293B !important;
}
div[data-baseweb="popover"] ul[data-testid="stSelectboxVirtualDropdown"] li {
    color: #1E293B !important;
}

.stButton>button, .stFormSubmitButton>button, .stPopover>button {
    border-radius: 8px !important;
    font-weight: 600 !important;
    border: 1px solid #3b82f6 !important;
    background-color: #ffffff !important;
    color: #00BFFF !important; 
    transition: all 0.2s ease !important;
    box-shadow: 0 2px 4px rgba(0,0,0,0.02) !important;
    padding: 4px 12px !important;
    min-height: 32px !important;  
    height: auto !important;
    line-height: 1.4 !important;
}
.stButton>button:hover, .stFormSubmitButton>button:hover, .stPopover>button:hover {
    background-color: rgba(0, 191, 255, 0.1) !important;
    border-color: #3b82f6 !important;
    transform: translateY(-2px);
    box-shadow: 0 4px 10px rgba(0,0,0,0.08) !important;
    color: #00BFFF !important;
}

/* 手機版採用與報價單一致的響應式欄位配置 */
@media screen and (max-width: 768px) {
    .block-container { padding-top: 1.5rem !important; padding-left: 1rem !important; padding-right: 1rem !important; }
    div[data-testid="stHorizontalBlock"] { display: flex !important; flex-wrap: wrap !important; gap: .75rem !important; overflow: visible !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { flex: 1 1 46% !important; width: auto !important; min-width: 46% !important; max-width: 100% !important; padding: 0 !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; }
    div[data-testid="column"] p { font-size: 13px !important; white-space: normal !important; overflow-wrap: anywhere !important; margin-bottom: 0 !important; }
    .stButton > button { padding: 4px 8px !important; font-size: 13px !important; min-height: 32px !important; }
}

.mobile-camera-only, [class*="st-key-mobile-camera-only"] { display: none !important; }
@media screen and (max-width: 768px) {
    .mobile-camera-only, [class*="st-key-mobile-camera-only"] {
        display: flex !important; align-items: center !important; justify-content: center !important; margin-top: 28px !important;
    }
    .mobile-camera-only [data-testid="stPopover"] { display: block !important; }
    .mobile-camera-only [data-testid="stPopover"] > button {
        width: 48px !important; height: 48px !important; border-radius: 12px !important; padding: 0 !important; border: 2px solid #cbd5e1 !important; background-color: #f8fafc !important; display: flex !important; align-items: center !important; justify-content: center !important; box-shadow: 0 2px 5px rgba(0,0,0,0.05) !important;
    }
    .mobile-camera-only [data-testid="stPopover"] > button p { font-size: 24px !important; margin: 0 !important; }
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<style>
:root { --ink: #2b2926; --brown: #8b6a43; --gold: #b9965a; --paper: #fbf8f2; --line: #d8cbbb; }
.stApp { background: #f3f0e9 !important; color: var(--ink) !important; }
[data-testid="stHeader"] { background: transparent !important; }
[data-testid="stSidebar"] { background: #2b2926 !important; color: #f8f3ea !important; border-right: 1px solid #4b4034 !important; }
[data-testid="stSidebar"] * { color: #f8f3ea !important; }
[data-testid="stSidebar"] .stButton > button { background: var(--gold) !important; color: #fffdf8 !important; border: 1px solid var(--gold) !important; border-radius: 3px !important; }
[data-testid="stSidebar"] .stButton > button:hover { background: var(--brown) !important; border-color: var(--brown) !important; }
[data-testid="stSidebar"] [data-testid="stRadio"] label { border-radius: 3px !important; padding: 5px 8px !important; }
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) { background: var(--brown) !important; }
[data-testid="stSidebar"] { background: #f7f5f0 !important; color: #3d3934 !important; border-right: 1px solid #ddd7ce !important; }
[data-testid="stSidebar"] * { color: #3d3934 !important; }
[data-testid="stSidebar"] svg { fill: #817a71 !important; }
[data-testid="stSidebar"] [data-testid="stRadio"] label, [data-testid="stSidebar"] [role="radiogroup"] label { background: transparent !important; border-radius: 4px !important; color: #3d3934 !important; transition: background .15s ease, color .15s ease; }
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover, [data-testid="stSidebar"] [role="radiogroup"] label:hover { background: #ebe6de !important; color: #2b2926 !important; }
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked), [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: #e3d8c8 !important; color: #2b2926 !important; font-weight: 700 !important; }
[data-testid="stSidebar"] .stButton > button { background: transparent !important; color: #3d3934 !important; border: 1px solid transparent !important; box-shadow: none !important; }
[data-testid="stSidebar"] .stButton > button:hover { background: #ebe6de !important; color: #2b2926 !important; border-color: #ebe6de !important; transform: none !important; }
@media screen and (max-width: 600px) {
    .block-container { width: 100% !important; max-width: 100vw !important; padding: 1rem .75rem 2rem !important; overflow-x: hidden !important; }
    div[data-testid="stHorizontalBlock"] { flex-direction: column !important; flex-wrap: nowrap !important; gap: .65rem !important; overflow: visible !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { flex: 1 1 100% !important; width: 100% !important; min-width: 0 !important; max-width: 100% !important; padding: 0 !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; }
    div[data-testid="column"] p { white-space: normal !important; overflow-wrap: anywhere !important; }
    .stButton > button { width: 100% !important; min-height: 40px !important; }
    h1 { font-size: 1.65rem !important; } h2 { font-size: 1.35rem !important; } h3 { font-size: 1.15rem !important; }
    [data-testid="stFileUploader"] section { padding: .75rem !important; }
    [data-testid="stDataFrame"], table { max-width: 100% !important; overflow-x: auto !important; }
}
@media screen and (min-width: 601px) and (max-width: 900px) {
    .block-container { padding-left: 1rem !important; padding-right: 1rem !important; }
    div[data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .75rem !important; overflow: visible !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { min-width: 46% !important; flex: 1 1 46% !important; }
}
.block-container { color: var(--ink) !important; }
h1, h2, h3 { color: var(--ink) !important; font-family: Georgia, "Noto Serif TC", serif !important; letter-spacing: .02em; }
.stButton > button { background: var(--paper) !important; color: #4a3826 !important; border: 1px solid #9b7748 !important; border-radius: 3px !important; }
.stButton > button:hover:not(:disabled) { background: var(--brown) !important; color: #fffdf8 !important; border-color: var(--brown) !important; }
[data-baseweb="input"] > div, [data-baseweb="select"] > div, textarea { background: var(--paper) !important; color: var(--ink) !important; border-color: var(--line) !important; }
input, textarea { color: var(--ink) !important; }
[data-testid="stExpander"], [data-testid="stForm"] { background: rgba(255, 253, 248, .72) !important; border-color: var(--line) !important; }
[data-testid="stFileUploader"] section { background: var(--paper) !important; border: 1px dashed var(--gold) !important; }
[data-testid="stAlert"] { background: #eee7da !important; border-left: 4px solid var(--gold) !important; color: var(--ink) !important; }
@media screen and (max-width: 768px) {
    [data-testid="stAppViewContainer"], [data-testid="stMain"], section.main { max-width: 100vw !important; overflow-x: hidden !important; }
    .block-container { width: 100% !important; max-width: 100vw !important; padding: 1rem .75rem 2rem !important; }
    div[data-testid="stHorizontalBlock"] { display: flex !important; flex-direction: column !important; flex-wrap: nowrap !important; gap: .65rem !important; overflow: visible !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { flex: 1 1 100% !important; width: 100% !important; min-width: 0 !important; max-width: 100% !important; padding: 0 !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; }
    div[data-testid="column"] p { white-space: normal !important; overflow-wrap: anywhere !important; }
    .stButton > button { width: 100% !important; min-height: 40px !important; }
    h1 { font-size: 1.65rem !important; } h2 { font-size: 1.35rem !important; } h3 { font-size: 1.15rem !important; }
    [data-testid="stFileUploader"] section { padding: .75rem !important; }
}
@media screen and (orientation: landscape) and (max-height: 600px) {
    .block-container { padding: .75rem 1rem 1.5rem !important; }
    div[data-testid="stHorizontalBlock"] { display: flex !important; flex-direction: row !important; flex-wrap: wrap !important; gap: .75rem !important; overflow: visible !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { flex: 1 1 46% !important; width: auto !important; min-width: 46% !important; max-width: 100% !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; }
    div[data-testid="column"] p { white-space: normal !important; overflow-wrap: anywhere !important; }
    .stButton > button { width: auto !important; min-height: 32px !important; }
}
@media screen and (orientation: portrait) and (max-width: 768px) {
    .req-mobile-list-marker, .req-mobile-signing-marker { display: none !important; }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"],
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] {
        display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; overflow: hidden !important; gap: 3px !important; padding-bottom: 4px !important; width: 100% !important; max-width: 100% !important;
    }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] > div[data-testid="column"],
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {
        flex: 1 1 0 !important; width: 0 !important; min-width: 0 !important; max-width: none !important; padding: 0 2px !important; overflow: hidden !important;
    }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div,
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; min-width: 0 !important; }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] p,
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] p { white-space: normal !important; overflow-wrap: anywhere !important; word-break: break-word !important; font-size: 10px !important; line-height: 1.15 !important; }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] .stButton > button,
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] .stButton > button { width: 100% !important; min-height: 28px !important; padding: 2px 3px !important; font-size: 10px !important; white-space: normal !important; line-height: 1.1 !important; }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:last-child) > div[data-testid="column"]:last-child,
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:last-child) > div[data-testid="column"]:last-child { flex: 1.8 1 0 !important; }
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-list-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:has(div[data-testid="stHorizontalBlock"]) > div[data-testid="stHorizontalBlock"],
    div[data-testid="stVerticalBlock"] > div[data-testid="element-container"]:has(.req-mobile-signing-marker) ~ div[data-testid="element-container"] div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:has(div[data-testid="stHorizontalBlock"]) > div[data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; overflow: visible !important; gap: 2px !important; }
}
@media screen and (orientation: portrait) and (max-width: 768px) {
    .req-mobile-row-marker { display: none !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) { display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; overflow: hidden !important; width: 100% !important; max-width: 100% !important; gap: 3px !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) > div[data-testid="column"] { flex: 1 1 0 !important; width: 0 !important; min-width: 0 !important; max-width: none !important; padding: 0 2px !important; overflow: hidden !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; min-width: 0 !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) p { white-space: normal !important; overflow-wrap: anywhere !important; word-break: break-word !important; font-size: 10px !important; line-height: 1.15 !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) .stButton > button { width: 100% !important; min-height: 28px !important; padding: 2px 3px !important; font-size: 10px !important; white-space: normal !important; line-height: 1.1 !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) > div[data-testid="column"]:last-child { flex: 1.8 1 0 !important; }
    div[data-testid="stHorizontalBlock"]:has(.req-mobile-row-marker) > div[data-testid="column"]:has(div[data-testid="stHorizontalBlock"]) > div[data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; overflow: visible !important; gap: 2px !important; }
    div[data-testid="stDataEditor"] { width: 100% !important; max-width: 100% !important; overflow: hidden !important; }
    div[data-testid="stDataEditor"] [role="gridcell"], div[data-testid="stDataEditor"] [role="columnheader"] { font-size: 10px !important; white-space: normal !important; overflow-wrap: anywhere !important; }
}
@media screen and (orientation: portrait) and (max-width: 768px) {
    [class*="st-key-req-mobile-signing-header-"] > div[data-testid="stHorizontalBlock"],
    [class*="st-key-req-mobile-signing-row-"] > div[data-testid="stHorizontalBlock"],
    [class*="st-key-req-mobile-tracking-header"] > div[data-testid="stHorizontalBlock"],
    [class*="st-key-req-mobile-tracking-row-"] > div[data-testid="stHorizontalBlock"] {
        display: grid !important; flex-direction: initial !important; flex-wrap: initial !important; overflow: hidden !important; width: 100% !important; max-width: 100% !important; gap: 3px !important; align-items: start !important;
    }
    [class*="st-key-req-mobile-signing-header-"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(6)),
    [class*="st-key-req-mobile-signing-row-"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(6)) { grid-template-columns: .9fr 1.25fr 1fr .9fr 1fr 2.4fr !important; }
    [class*="st-key-req-mobile-signing-header-"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(4)),
    [class*="st-key-req-mobile-signing-row-"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(4)) { grid-template-columns: 1fr 1.45fr 1fr 2fr !important; }
    [class*="st-key-req-mobile-tracking-header"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(7)),
    [class*="st-key-req-mobile-tracking-row-"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(7)) { grid-template-columns: .9fr 1.15fr 1fr .9fr 1fr .9fr 2.3fr !important; }
    [class*="st-key-req-mobile-tracking-header"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(5)),
    [class*="st-key-req-mobile-tracking-row-"] > div[data-testid="stHorizontalBlock"]:has(> div[data-testid="column"]:nth-child(5)) { grid-template-columns: 1fr 1.25fr 1fr .9fr 2fr !important; }
    [class*="st-key-req-mobile-signing-"] > div[data-testid="stHorizontalBlock"] > div[data-testid="column"],
    [class*="st-key-req-mobile-tracking-"] > div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { width: auto !important; min-width: 0 !important; max-width: none !important; flex: none !important; padding: 0 2px !important; overflow: hidden !important; }
    [class*="st-key-req-mobile-signing-"] > div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div,
    [class*="st-key-req-mobile-tracking-"] > div[data-testid="stHorizontalBlock"] > div[data-testid="column"] > div { width: 100% !important; max-width: 100% !important; min-width: 0 !important; }
    [class*="st-key-req-mobile-signing-"] p, [class*="st-key-req-mobile-tracking-"] p { font-size: 10px !important; line-height: 1.15 !important; white-space: normal !important; overflow-wrap: anywhere !important; word-break: break-word !important; }
    [class*="st-key-req-mobile-signing-"] .stButton > button, [class*="st-key-req-mobile-tracking-"] .stButton > button { width: 100% !important; min-height: 28px !important; padding: 2px 3px !important; font-size: 10px !important; line-height: 1.1 !important; white-space: normal !important; }
    [class*="st-key-req-mobile-signing-"] div[data-testid="stHorizontalBlock"] div[data-testid="stHorizontalBlock"],
    [class*="st-key-req-mobile-tracking-"] div[data-testid="stHorizontalBlock"] div[data-testid="stHorizontalBlock"] { display: flex !important; flex-direction: row !important; flex-wrap: wrap !important; overflow: visible !important; gap: 2px !important; }
}
/* 直式手機使用獨立卡片清單；桌機與橫式維持原本欄位版面 */
[class*="st-key-req-mobile-tracking-cards"],
[class*="st-key-req-mobile-signing-cards"] { display: none !important; }
@media screen and (orientation: portrait) and (max-width: 768px) {
    [class*="st-key-req-mobile-tracking-cards"],
    [class*="st-key-req-mobile-signing-cards"] { display: block !important; }
    [class*="st-key-req-mobile-tracking-header"],
    [class*="st-key-req-mobile-tracking-row-"],
    [class*="st-key-req-mobile-signing-header-"],
    [class*="st-key-req-mobile-signing-row-"] { display: none !important; }
    [class*="st-key-req-mobile-tracking-cards"] [data-testid="stVerticalBlockBorderWrapper"],
    [class*="st-key-req-mobile-signing-cards"] [data-testid="stVerticalBlockBorderWrapper"] { background: #fffdf8 !important; border: 1px solid #d8cbbb !important; border-radius: 10px !important; padding: 12px !important; margin: 0 0 12px !important; }
    [class*="st-key-req-mobile-tracking-cards"] .stButton > button,
    [class*="st-key-req-mobile-signing-cards"] .stButton > button { width: 100% !important; min-height: 40px !important; margin: 3px 0 !important; }
    [class*="st-key-req-mobile-tracking-cards"] p,
    [class*="st-key-req-mobile-signing-cards"] p { overflow-wrap: anywhere !important; word-break: break-word !important; }
    /* 待簽核直式版使用卡片操作，不顯示桌機用的寬型資料編輯器 */
    section.main:has([class*="st-key-req-mobile-signing-cards"]) div[data-testid="stDataEditor"] { display: none !important; }
}
</style>
""", unsafe_allow_html=True)

# --- 側邊欄 Logo 文字 ---
st.sidebar.markdown("<h2 class='时研logo'>時研國際設計股份有限公司</h2>", unsafe_allow_html=True)

# --- 2. 路徑定位與 GitHub 金鑰設定 ---
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
B_DIR = os.path.dirname(CURRENT_DIR) 
D_FILE = os.path.join(B_DIR, "database.csv")
S_FILE = os.path.join(B_DIR, "staff_v2.csv")
O_FILE = os.path.join(B_DIR, "online.csv")
L_FILE = os.path.join(B_DIR, "line_credentials.txt") 
G_FILE = os.path.join(B_DIR, "github_credentials.txt") 

P_FILE = os.path.join(B_DIR, "projects.csv")
V_FILE = os.path.join(B_DIR, "vendors.csv")

# =========================================================================
# ★ GitHub 設定：Token 從 Streamlit Secrets／環境變數載入，避免部署重啟遺失 ★
# =========================================================================
# 請勿將 Token 寫入原始碼；Streamlit Cloud 請設定 GITHUB_TOKEN Secret。
DEFAULT_GITHUB_REPO = "anitalintimelab-ops/Procurement-and-Payment-Request-System"
DEFAULT_GITHUB_BRANCH = "main"

def _secret_value(name):
    """Read a Streamlit Secret, returning an empty string when unavailable."""
    try:
        value = st.secrets.get(name, "")
        if value:
            return str(value).strip()
        github_section = st.secrets.get("github", {})
        if hasattr(github_section, "get"):
            return str(github_section.get(name.lower(), "") or "").strip()
    except Exception:
        pass
    return ""

def _decode_saved_credential(value):
    value = "".join(c for c in str(value) if c.isascii()).strip()
    if not value or value.startswith(("ghp_", "gho_", "github_pat_")):
        return value
    try:
        decoded = base64.b64decode(value).decode().strip()
        return decoded or value
    except Exception:
        return value

def get_github_config():
    """Return (token, repo, branch, source), preferring deployment Secrets."""
    token, repo, branch, source = "", "", "", "Not configured"

    # Deployment Secrets must win over stale files left on a reused host.
    token = os.getenv("GITHUB_TOKEN", "").strip() or _secret_value("GITHUB_TOKEN")
    repo = os.getenv("GITHUB_REPO", "").strip() or _secret_value("GITHUB_REPO")
    branch = os.getenv("GITHUB_BRANCH", "").strip() or _secret_value("GITHUB_BRANCH")
    if token:
        source = "environment variable / Streamlit Secrets"

    if os.path.exists(G_FILE):
        try:
            with open(G_FILE, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
            file_token = _decode_saved_credential(lines[0]) if lines else ""
            file_repo = "".join(c for c in lines[1] if c.isascii()).strip() if len(lines) > 1 else ""
            file_branch = "".join(c for c in lines[2] if c.isascii()).strip() if len(lines) > 2 else ""
            if not token:
                token = file_token
            if not repo:
                repo = file_repo
            if not branch:
                branch = file_branch
            if not source and (file_token or file_repo):
                source = "local settings file"
        except Exception:
            pass

    if not repo:
        repo = DEFAULT_GITHUB_REPO
    if not branch:
        branch = DEFAULT_GITHUB_BRANCH
    return token, repo, branch, source
# =========================================================================

ADMINS = ["Anita"]
CFO_NAME = "Charles"
DEFAULT_STAFF = ["Andy", "Charles", "Eason", "Sunglin", "Anita"]

# --- GitHub 自動同步引擎 ---
# 同一個 Streamlit 主機可能同時處理多位使用者；所有 CSV 寫入先合併
# 遠端版本，再以最新 sha 更新，避免短暫主機只剩一筆資料時覆蓋完整資料庫。
GITHUB_SYNC_LOCK = DATABASE_IO_LOCK
CSV_SYNC_KEYS = {
    "database.csv": "單號",
    "staff_v2.csv": "name",
    "projects.csv": "專案名稱",
    "vendors.csv": "請款廠商",
}

def _decode_github_content(payload):
    encoded = "".join(str(payload.get("content", "")).split())
    if not encoded:
        return b""
    return base64.b64decode(encoded)

def _merge_remote_csv(filepath, remote_bytes, prefer_local=False):
    """保留遠端歷史資料，讓本機資料以自然鍵新增或更新。"""
    if not remote_bytes:
        return
    filename = os.path.basename(filepath)
    key = CSV_SYNC_KEYS.get(filename)
    if not key:
        return

    try:
        remote_df = pd.read_csv(io.BytesIO(remote_bytes), dtype=str, encoding="utf-8-sig").fillna("")
        local_df = read_csv_robust(filepath) if os.path.exists(filepath) else None
        if local_df is None or local_df.empty:
            merged = remote_df
        elif key not in remote_df.columns or key not in local_df.columns:
            raise ValueError(f"{filename} 缺少合併欄位 {key}，已停止覆蓋")
        else:
            merged = pd.concat([
                remote_df.assign(_sync_source=0),
                local_df.assign(_sync_source=1),
            ], ignore_index=True, sort=False).fillna("")
            merged[key] = merged[key].astype(str).str.strip()
            merged = merged[merged[key] != ""]
            if filename == "database.csv" and not prefer_local:
                timestamp_columns = ["提交時間", "初審時間", "複審時間", "刪除時間"]
                parsed_times = [
                    pd.to_datetime(merged[column], errors="coerce")
                    for column in timestamp_columns
                    if column in merged.columns
                ]
                merged["_sync_timestamp"] = (
                    pd.concat(parsed_times, axis=1).max(axis=1)
                    if parsed_times else pd.NaT
                )
                merged = merged.sort_values(
                    [key, "_sync_timestamp", "_sync_source"],
                    kind="stable",
                    na_position="first",
                )
            merged = merged.drop_duplicates(subset=[key], keep="last")
            merged = merged.drop(columns=[c for c in ["_sync_source", "_sync_timestamp"] if c in merged.columns])
        merged.to_csv(filepath, index=False, encoding="utf-8-sig")
    except Exception as exc:
        raise ValueError(f"合併 {filename} 失敗：{exc}") from exc

def _fetch_github_file(get_url, headers, branch):
    response = requests.get(f"{get_url}?ref={branch}", headers=headers, timeout=20)
    if response.status_code == 200:
        payload = response.json()
        encoded = "".join(str(payload.get("content", "")).split())
        if encoded:
            return base64.b64decode(encoded), payload.get("sha"), ""
        # 大型 CSV 以不可變的 blob SHA 回讀，不走 main 分支的 raw URL 快取。
        # https://docs.github.com/en/rest/git/blobs#get-a-blob
        sha = payload.get("sha")
        if sha:
            cached = cached_github_blob(get_url, headers, sha)
            if cached is not None:
                return cached, sha, ""
            blob_url = f"{get_url.split('/contents/', 1)[0]}/git/blobs/{sha}"
            blob_headers = dict(headers, Accept="application/vnd.github.raw+json")
            download = requests.get(blob_url, headers=blob_headers, timeout=90)
            if download.status_code == 200:
                remember_github_blob(get_url, headers, sha, download.content)
                return download.content, sha, ""
            return None, None, f"下載 GitHub 大型檔案失敗（錯誤碼：{download.status_code}）：{download.text}"
        return None, None, "GitHub 遠端檔案缺少可驗證的版本，已停止上傳"
    if response.status_code == 404:
        return b"", None, ""
    try:
        detail = response.json().get("message", response.text)
    except Exception:
        detail = response.text
    return None, None, f"讀取 GitHub 遠端檔案失敗（錯誤碼：{response.status_code}）：{detail}"

DATABASE_CHUNK_BYTES = 15 * 1024 * 1024

def _split_database_csv(filepath):
    """將資料庫依完整資料列切成 GitHub Contents API 可接受的小檔案。"""
    if not os.path.exists(filepath):
        return None, None, f"本機找不到 {os.path.basename(filepath)}"
    df = read_csv_robust(filepath)
    key = CSV_SYNC_KEYS.get(os.path.basename(filepath))
    if df is None or not key or key not in df.columns:
        return None, None, f"{os.path.basename(filepath)} 缺少可用的 {key or '單號'} 欄位"
    df = df.copy().fillna("")
    df[key] = df[key].astype(str).str.strip()
    df = df[df[key] != ""].reset_index(drop=True)

    header = df.head(0).to_csv(index=False, header=True).encode("utf-8-sig")
    parts = []
    buffer = io.BytesIO()
    buffer.write(header)
    row_count = 0
    for _, row in df.iterrows():
        row_bytes = pd.DataFrame([row], columns=df.columns).to_csv(index=False, header=False).encode("utf-8")
        if len(header) + len(row_bytes) > DATABASE_CHUNK_BYTES:
            return None, None, f"單號 {row[key]} 單列超過 GitHub 分段上限，未上傳"
        if row_count and buffer.tell() + len(row_bytes) > DATABASE_CHUNK_BYTES:
            parts.append((f"{os.path.basename(filepath)}.part-{len(parts):03d}.csv", buffer.getvalue(), row_count))
            buffer = io.BytesIO()
            buffer.write(header)
            row_count = 0
        buffer.write(row_bytes)
        row_count += 1
    if row_count or not parts:
        parts.append((f"{os.path.basename(filepath)}.part-{len(parts):03d}.csv", buffer.getvalue(), row_count))

    manifest = {
        "format": "timelab-database-chunks-v1",
        "source": os.path.basename(filepath),
        "row_count": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "parts": [{"name": name, "rows": count} for name, _, count in parts],
    }
    return parts, manifest, ""

def _github_file_sha(get_url, headers, branch):
    response = requests.get(f"{get_url}?ref={branch}", headers=headers, timeout=20)
    if response.status_code == 404:
        return None, ""
    if response.status_code == 200:
        return response.json().get("sha"), ""
    try:
        detail = response.json().get("message", response.text)
    except Exception:
        detail = response.text
    return None, f"讀取 GitHub 檔案資訊失敗（錯誤碼：{response.status_code}）：{detail}"

def _put_github_bytes(repo, branch, filename, content, headers, message):
    get_url = f"https://api.github.com/repos/{repo}/contents/{filename}"
    content_sha = github_blob_digest(content)
    for attempt in range(3):
        sha, error = _github_file_sha(get_url, headers, branch)
        if error:
            return False, error
        if sha == content_sha:
            remember_github_blob(get_url, headers, sha, content)
            return True, ""
        data = {
            "message": message,
            "content": base64.b64encode(content).decode("ascii"),
            "branch": branch,
        }
        if sha:
            data["sha"] = sha
        response = requests.put(get_url, headers=headers, json=data, timeout=90)
        if response.status_code in [200, 201]:
            remember_github_blob(get_url, headers, content_sha, content)
            return True, ""
        if response.status_code != 409 or attempt == 2:
            try:
                detail = response.json().get("message", response.text)
            except Exception:
                detail = response.text
            return False, f"上傳 {filename} 被 GitHub 拒絕（錯誤碼：{response.status_code}）：{detail}"
        time.sleep(0.8)
    return False, f"上傳 {filename} 發生版本衝突，已重試仍未成功"

def _read_database_chunks(filepath, headers, repo, branch):
    return read_database_chunks(filepath, _fetch_github_file, headers, repo, branch)

def _restore_database_chunks(filepath, headers, repo, ref):
    """優先從分段資料庫還原；沒有 manifest 時交由舊版 fallback 處理。"""
    remote_df, error = _read_database_chunks(filepath, headers, repo, ref)
    if remote_df is None:
        return False, error
    signature = write_database_snapshot(remote_df, filepath)
    st.session_state[f"_purged_ids:{filepath}"] = remote_df.attrs.get(PURGED_IDS, ())
    st.session_state[f"_github_reconciled_v2:{os.path.abspath(filepath)}"] = signature
    return True, ""

def _sync_database_to_github(filepath, changes=None, purge=None):
    """資料庫不再以單一大型 database.csv 上傳，改用分段檔與 manifest。"""
    token, repo, branch, _ = get_github_config()
    if not token or not repo:
        return False, "缺少 GitHub Token 或 Repository"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "Cache-Control": "no-cache",
    }
    try:
        with GITHUB_SYNC_LOCK:
            message = sync_database(
                filepath, http=requests, fetch=_fetch_github_file, read_chunks=_read_database_chunks,
                read_local=read_csv_robust, split=_split_database_csv,
                repo=repo, branch=branch, headers=headers, changes=changes, purge=purge,
                chunk_bytes=DATABASE_CHUNK_BYTES,
            )
        return True, message
    except Exception as exc:
        return False, f"同步資料庫分段時發生錯誤：{exc}"

def sync_to_github_core(filepath, prefer_local=False, changes=None, purge=None):
    filename = os.path.basename(filepath)

    # 憑證含有 Token，GitHub Secret Push Protection 會以 409 拒絕；
    # 保留在部署環境，不上傳敏感憑證檔案。
    if os.path.abspath(filepath) in {
        os.path.abspath(G_FILE),
        os.path.abspath(L_FILE)
    }:
        return True, "敏感憑證檔案不予上傳"

    token, repo, branch, _ = get_github_config()

    if not token or not repo:
        return False, "缺少 GitHub Token 或 Repository"

    if filename == os.path.basename(D_FILE):
        return _sync_database_to_github(filepath, changes=changes, purge=purge)

    get_url = f"https://api.github.com/repos/{repo}/contents/{filename}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "Cache-Control": "no-cache"
    }

    try:
        with GITHUB_SYNC_LOCK:
            for attempt in range(3):
                remote_bytes, sha, error = _fetch_github_file(get_url, headers, branch)
                if error:
                    return False, error
                if remote_bytes:
                    _merge_remote_csv(filepath, remote_bytes, prefer_local=prefer_local)
                if not os.path.exists(filepath):
                    return False, f"本機與 GitHub 都找不到 {filename}"

                with open(filepath, "rb") as f:
                    content = base64.b64encode(f.read()).decode()
                data = {
                    "message": f"Auto sync {filename} from TimeLab System",
                    "content": content,
                    "branch": branch,
                }
                if sha:
                    data["sha"] = sha

                resp = requests.put(get_url, headers=headers, json=data, timeout=20)
                if resp.status_code in [200, 201]:
                    return True, "同步成功（已保留並合併 GitHub 舊資料）"
                if resp.status_code != 409 or attempt == 2:
                    try:
                        detail = resp.json().get("message", resp.text)
                    except Exception:
                        detail = resp.text
                    return False, f"上傳 {filename} 被 GitHub 拒絕（錯誤碼：{resp.status_code}）：{detail}"
                time.sleep(0.8)
    except Exception as e:
        return False, f"同步 {filename} 時發生錯誤：{e}"

def sync_to_github(filepath):
    # 憑證檔案含有 Token，禁止送往 GitHub，避免 Secret Push Protection 409。
    if os.path.basename(filepath) in {"github_credentials.txt", "line_credentials.txt"}:
        return
    success, msg = sync_to_github_core(filepath)
    if not success:
        st.error(f"⚠️ 雲端備份失敗！請截圖此訊息：{msg}")
    return success, msg

def sync_all_data_to_github():
    with GITHUB_SYNC_LOCK:
        repaired = repair_approval_statuses_in_file(D_FILE)
        results = []
        for filepath in (D_FILE, S_FILE, P_FILE, V_FILE):
            results.append((os.path.basename(filepath), *sync_to_github(filepath)))
        if results[0][1]:
            restore_data_from_github_once(force=True)
    if repaired and results:
        name, ok, message = results[0]
        results[0] = (name, ok, f"{message}；已修正 {repaired} 筆已核准初審的資料為待複審")
    return results

def restore_data_from_github_once(force=False):
    """每個本機快照還原一次；部署或其他工作階段換回舊檔時必須重讀雲端。"""
    state_key = f"_github_reconciled_v2:{os.path.abspath(D_FILE)}"
    with GITHUB_SYNC_LOCK:
        previous = st.session_state.get(state_key)
        current = database_fingerprint(D_FILE)
        if not force and previous is not None and previous == current:
            return current
        token, repo, branch, _ = get_github_config()
        if not token or not repo:
            if previous is not None:
                st.error("⚠️ 本機資料版本已改變，缺少 GitHub 設定，無法確認最新金額與簽核狀態。")
                st.stop()
            return current
        headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
            "Cache-Control": "no-cache",
        }
        try:
            parent, _ = snapshot_head(requests, repo, branch, headers)
            chunk_restored, error = _restore_database_chunks(D_FILE, headers, repo, parent)
            database_restored = chunk_restored
            if error:
                raise ValueError(error)
            for filepath in (D_FILE, S_FILE, P_FILE, V_FILE):
                if filepath == D_FILE and database_restored:
                    continue
                if filepath != D_FILE and previous is not None:
                    continue
                filename = os.path.basename(filepath)
                get_url = f"https://api.github.com/repos/{repo}/contents/{filename}"
                remote_bytes, _, error = _fetch_github_file(get_url, headers, parent if filepath == D_FILE else branch)
                if filepath == D_FILE and error:
                    raise ValueError(error)
                if remote_bytes and not error:
                    _merge_remote_csv(filepath, remote_bytes)
                    if filepath == D_FILE:
                        database_restored = True
            if previous is not None and not database_restored:
                raise ValueError("找不到雲端資料庫，已停止顯示可能過期的金額及狀態")
            if not chunk_restored:
                st.session_state[state_key] = database_fingerprint(D_FILE)
            return st.session_state[state_key]
        except Exception as exc:
            # 不把失敗標記成已還原，也不能靜默顯示部署帶回的舊版資料。
            st.error(f"⚠️ 無法確認最新雲端資料，請重新整理後重試：{exc}")
            st.stop()

def _save_local_and_cloud(df, filepath, label, purge=None):
    """資料庫使用隔離快照送存；以 GitHub 回讀確認結果，不以可變本機檔判定。"""
    with GITHUB_SYNC_LOCK:
        if os.path.abspath(filepath) == os.path.abspath(D_FILE):
            changes = database_changes(df) if purge is None else None
            # GitHub 寫入會觸發部署；不得讓 checkout 換掉正在送存的簽核快照。
            if purge is not None:
                # Cleanup uses only the pinned cloud snapshot, not this local CSV.
                success, message = sync_to_github_core(filepath, purge=purge)
            else:
                with tempfile.TemporaryDirectory(prefix="timelab-request-save-") as staging:
                    upload_path = os.path.join(staging, os.path.basename(filepath))
                    df.reset_index(drop=True).to_csv(upload_path, index=False, encoding="utf-8-sig")
                    success, message = sync_to_github_core(upload_path, prefer_local=True, changes=changes)
            if not success:
                st.error(f"⚠️ {label}尚未寫入 GitHub，畫面不會刷新：{message}")
                st.stop()
            token, repo, branch, _ = get_github_config()
            headers = {
                "Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json",
                "Cache-Control": "no-cache",
            }
            parent, _ = snapshot_head(requests, repo, branch, headers)
            cloud_df, error = _read_database_chunks(filepath, headers, repo, parent)
            if error:
                raise ValueError(f"GitHub 已接受上傳，但尚無法回讀確認：{error}")
            if purge is not None:
                verify_purge(cloud_df, purge)
            elif changes is None:
                verify_database_snapshot(df, cloud_df)
            else:
                verify_database_changes(cloud_df, changes)
            signature = write_database_snapshot(cloud_df, filepath)
            state_key = f"_github_reconciled_v2:{os.path.abspath(D_FILE)}"
            st.session_state[state_key] = signature
            st.session_state[f"_purged_ids:{D_FILE}"] = cloud_df.attrs.get(PURGED_IDS, ())
            return

        # 人員／專案／廠商存檔維持原有流程，此次只修正資料庫存檔核對。
        df.reset_index(drop=True).to_csv(filepath, index=False, encoding="utf-8-sig")
        success, message = sync_to_github_core(filepath, prefer_local=True)
        if not success:
            st.error(f"⚠️ {label}尚未寫入 GitHub，畫面不會刷新：{message}")
            st.stop()

# --- 3. 基礎工具 ---
def get_taiwan_time(): 
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).strftime('%Y-%m-%d %H:%M')

def clean_amount(val):
    if pd.isna(val) or val is None or str(val).strip() == "": return 0
    try: return int(float(str(val).replace(",", "").replace("$", "").replace(" ", "")))
    except: return 0

def clean_name(val): 
    return str(val).strip().split(" ")[0] if pd.notna(val) and str(val).strip() != "" else ""

def safe_str(val): 
    if pd.isna(val) or val is None: return ""
    s = str(val).strip()
    if s.lower() in ["nan", "none", ""]: return ""
    return s

def get_fallback_date(r):
    d = safe_str(r.get("日期")).replace("/", "-")
    if d: return d
    d = safe_str(r.get("單號"))[:8]
    if len(d) == 8 and d.isdigit():
        return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    return "2026-03-18"

def get_online_users(curr_user):
    try:
        now = time.time()
        df = pd.read_csv(O_FILE) if os.path.exists(O_FILE) else pd.DataFrame(columns=["user", "time"])
        df = df[df["user"] != curr_user]
        df = pd.concat([df, pd.DataFrame([{"user": curr_user, "time": now}])], ignore_index=True)
        df = df[now - pd.to_numeric(df["time"], errors='coerce').fillna(0) <= 300]
        df.to_csv(O_FILE, index=False); return len(df["user"].unique())
    except: return 1

def get_line_credentials():
    token, uid = deployment_line_credentials(st.secrets)
    return get_line_settings(L_FILE, token, uid)

def save_line_credentials(token, user_id):
    try:
        return save_line_settings(L_FILE, token, user_id, publish=lambda path:
                                  publish_line_state(path, get_github_config(), requests))
    except Exception as exc:
        st.error(f"⚠️ LINE 設定尚未完整保存，目前已停用推播；請重新儲存：{exc}")
        st.stop()

def send_line_message(msg):
    token, uid = deployment_line_credentials(st.secrets)
    return send_line_notification(L_FILE, msg, requests, token, uid)

def read_csv_robust(filepath):
    if not os.path.exists(filepath): return None
    for enc in ['utf-8-sig', 'utf-8', 'cp950', 'big5']:
        try: return pd.read_csv(filepath, encoding=enc, dtype=str).fillna("")
        except: continue
    return pd.DataFrame()

def _load_data_uncached():
    cols = ["單號", "日期", "類型", "申請人", "代申請人", "專案負責人", "專案名稱", "專案編號", "請款說明", "總金額", "幣別", "付款方式", "請款廠商", "匯款帳戶", "帳戶影像Base64", "狀態", "影像Base64", "提交時間", "申請人信箱", "初審人", "初審時間", "複審人", "複審時間", "刪除人", "刪除時間", "刪除原因", "駁回原因", "匯款狀態", "匯款日期", "支付條件", "支付期數", "請款狀態", "已請款金額", "尚未請款金額", "最後採購金額"]
    df = read_csv_robust(D_FILE)
    if df is None or df.empty: return capture_database_baseline(pd.DataFrame(columns=cols))
    try:
        df.columns = [c.strip() for c in df.columns]
        if "專案執行人" in df.columns: df = df.rename(columns={"專案執行人": "專案負責人"})
        for c in cols:
            if c not in df.columns: df[c] = ""
        source = df[cols].copy()
        for c in ["總金額", "已請款金額", "尚未請款金額"]:
            df[c] = df[c].apply(clean_amount)
            
        if "狀態" in df.columns:
            df = normalize_approval_statuses(df)

        return capture_database_baseline(df[cols], source=source)
    except:
        return pd.DataFrame(columns=cols)

def load_data():
    # Keep content/version checks. Only skip parsing and baseline hashing when
    # the complete on-disk SHA-256 is identical to the verified snapshot.
    for attempt in range(2):
        fingerprint = restore_data_from_github_once(force=bool(attempt))
        try:
            return cached_database_frame(D_FILE, fingerprint, _load_data_uncached)
        except LocalSnapshotChanged:
            continue
    st.error("資料版本正在更新，請重新整理後重試。")
    st.stop()


def save_data(df):
    try:
        _save_local_and_cloud(df, D_FILE, "請款單資料")
    except Exception as e:
        st.error(f"⚠️ 檔案寫入失敗！請重試。錯誤：{e}")
        st.stop()

def submit_request(request_id):
    """Start a new round only from the owner's latest draft/rejected request."""
    if not is_active or not curr_name:
        return False
    with GITHUB_SYNC_LOCK:
        restore_data_from_github_once(force=True)
        fresh_db = load_data()
        matches = fresh_db.index[fresh_db["單號"] == request_id]
        if len(matches) != 1:
            return False
        idx = matches[0]
        row = fresh_db.loc[idx]
        is_own = (curr_name in safe_str(row.get("申請人"))
                  or curr_name in safe_str(row.get("代申請人")) or curr_name == "Anita")
        if not is_own or row["狀態"] not in {"已儲存", "草稿", "已駁回", "已存檔未提交"}:
            return False
        guard_database_rows(fresh_db, [request_id])
        fresh_db.loc[idx, ["狀態", "提交時間"]] = ["待簽核", get_taiwan_time()]
        fresh_db.loc[idx, ["初審人", "初審時間", "複審人", "複審時間"]] = ""
        save_data(fresh_db)
        errors = validate_approval_batch(load_data(), [request_id], "待簽核")
        if errors:
            st.error("提交回讀確認失敗，已停止發送提醒：" + "; ".join(errors[:5]))
            st.stop()
        sys_name = st.session_state.get('sys_choice', '請款單系統')
        send_line_message(f"🔔【待簽核提醒】\n系統：{sys_name}\n單號：{request_id}\n專案名稱：{row['專案名稱']}\n有一筆新的表單需要執行長 ({row['專案負責人']}) 進行簽核！")
        return True


def reject_requests(request_ids, sign_type, reason):
    """Recheck cloud stage/owner and verify every committed rejection."""
    if sign_type not in {"EXE", "CFO"}:
        raise ValueError("不明的簽核階段")
    reason = str(reason).strip()
    if not reason:
        st.error("請輸入駁回原因")
        return 0
    if not is_active or curr_name == "Anita":
        return 0
    with GITHUB_SYNC_LOCK:
        restore_data_from_github_once(force=True)
        fresh_db = load_data()
        eligible = []
        for request_id in dict.fromkeys(request_ids):
            matches = fresh_db.index[fresh_db["單號"] == request_id]
            if len(matches) != 1:
                continue
            row = fresh_db.loc[matches[0]]
            allowed = (
                row["專案負責人"] == curr_name and row["狀態"] in {"待簽核", "待初審"}
                if sign_type == "EXE" else curr_name == CFO_NAME and row["狀態"] == "待複審"
            )
            if allowed:
                eligible.append((request_id, matches[0]))
        if not eligible:
            return 0
        guard_database_rows(fresh_db, [key for key, _ in eligible])
        prefix = "初審" if sign_type == "EXE" else "複審"
        for _, idx in eligible:
            fresh_db.loc[idx, ["狀態", "駁回原因", f"{prefix}人", f"{prefix}時間"]] = [
                "已駁回", reason, curr_name, get_taiwan_time(),
            ]
        save_data(fresh_db)
        errors = validate_approval_batch(load_data(), [key for key, _ in eligible], "已駁回")
        if errors:
            st.error("駁回回讀確認失敗：" + "; ".join(errors[:5]))
            st.stop()
        return len(eligible)


def approve_requests(request_ids, sign_type):
    """簽核只能前進一個階段；雲端確認成功後才發送對應通知。"""
    if sign_type not in {"EXE", "CFO"}:
        raise ValueError("不明的簽核階段")
    if not is_active or curr_name == "Anita":
        return 0
    with GITHUB_SYNC_LOCK:
        # 不能用開啟視窗當時的狀態／權限進行簽核。
        restore_data_from_github_once(force=True)
        fresh_db = load_data()
        committed = []
        for request_id in dict.fromkeys(request_ids):
            matches = fresh_db.index[fresh_db["單號"] == request_id]
            if len(matches) != 1:
                continue
            idx = matches[0]
            row = fresh_db.loc[idx]
            if sign_type == "EXE":
                if row["專案負責人"] != curr_name or row["狀態"] not in {"待簽核", "待初審"}:
                    continue
                fresh_db.loc[idx, ["狀態", "初審人", "初審時間"]] = ["待複審", curr_name, get_taiwan_time()]
            else:
                if curr_name != CFO_NAME or row["狀態"] != "待複審":
                    continue
                fresh_db.loc[idx, ["狀態", "複審人", "複審時間"]] = ["已核准", curr_name, get_taiwan_time()]
            committed.append((request_id, safe_str(row.get("專案名稱"))))
        if not committed:
            return 0
        save_data(fresh_db)
        expected_status = "待複審" if sign_type == "EXE" else "已核准"
        verified_db = load_data()
        consistency_errors = validate_approval_batch(verified_db, [request_id for request_id, _ in committed], expected_status)
        if consistency_errors:
            st.error("⚠️ 批次簽核一致性檢查失敗，已停止發送提醒：" + "; ".join(consistency_errors[:5]))
            st.stop()
        if sign_type == "EXE":
            sys_name = st.session_state.get("sys_choice", "請款單系統")
            for request_id, project in committed:
                send_line_message(
                    f"🔔【待複審提醒】\n系統：{sys_name}\n單號：{request_id}\n專案名稱：{project}\n"
                    f"狀態：待複審\n執行長已核准，請財務長 ({CFO_NAME}) 進行複審！"
                )
        return len(committed)


def load_staff():
    df = read_csv_robust(S_FILE)
    default_roles = {"Andy": "執行長", "Charles": "執行長&財務長", "Eason": "執行長", "Sunglin": "執行長", "Anita": "管理員"}
    
    if df is None or df.empty: 
        return pd.DataFrame({
            "name": DEFAULT_STAFF, 
            "status": ["在職"]*5, 
            "password": ["0000"]*5,
            "role": [default_roles.get(n, "使用者") for n in DEFAULT_STAFF],
            "line_uid": [""]*5
        })
    
    if "role" not in df.columns: df["role"] = df["name"].apply(lambda x: default_roles.get(x, "使用者"))
    else: df["role"] = df.apply(lambda row: default_roles.get(row["name"], "使用者") if pd.isna(row.get("role")) or str(row.get("role")).strip() == "" else row["role"], axis=1)
    
    if "line_uid" not in df.columns: df["line_uid"] = ""
    if "status" not in df.columns: df["status"] = "在職"
    
    return df

def save_staff(df):
    _save_local_and_cloud(df, S_FILE, "人員資料")

def load_projects():
    if not os.path.exists(P_FILE):
        pd.DataFrame(columns=["負責執行長", "專案名稱", "專案編號"]).to_csv(P_FILE, index=False, encoding='utf-8-sig')
    return read_csv_robust(P_FILE)

def save_projects(df):
    _save_local_and_cloud(df, P_FILE, "專案資料")

def load_vendors():
    if not os.path.exists(V_FILE):
        pd.DataFrame(columns=["請款廠商", "匯款帳戶"]).to_csv(V_FILE, index=False, encoding='utf-8-sig')
    return read_csv_robust(V_FILE)

def save_vendors(df):
    _save_local_and_cloud(df, V_FILE, "廠商資料")

# --- 4. 請款單資料打包解析器 ---
def parse_req_json(desc_raw):
    try:
        if "[請款單資料]" in desc_raw:
            return json.loads(desc_raw.split("[請款單資料]")[1].strip())
    except: pass
    return {"desc": desc_raw, "net_amt": 0, "tax_amt": 0, "fee": 0, "inv_no": "", "acc_name": "", "ims_names": []}

# --- 5. HTML 渲染 ---
def render_html(row):
    amt = clean_amount(row['總金額'])
    data = parse_req_json(row.get("請款說明", ""))
    
    app_name = safe_str(row.get('申請人'))
    proxy_name = safe_str(row.get('代申請人'))
    display_app = f"{app_name} ({proxy_name} 代申請)" if proxy_name and proxy_name != app_name else app_name
    if not display_app: display_app = "尚未指定"
        
    legacy_net = amt if data.get("net_amt", 0) == 0 and data.get("tax_amt", 0) == 0 else data.get("net_amt", 0)
    fee = data.get("fee", 0)
    tax = data.get("tax_amt", 0)
    stt = safe_str(row.get("狀態")).strip()

    sub_time = safe_str(row.get("提交時間"))[:16].strip()
    fst_appr = clean_name(row.get("初審人")).strip()
    fst_time = safe_str(row.get("初審時間"))[:16].strip()
    sec_appr = clean_name(row.get("複審人")).strip()
    sec_time = safe_str(row.get("複審時間"))[:16].strip()

    fallback_date = get_fallback_date(row)

    if stt in ["待簽核", "待初審", "待複審", "已核准", "已駁回"]:
        if not sub_time: sub_time = f"{fallback_date} 12:00"
        elif len(sub_time) <= 10: sub_time = f"{sub_time} 12:00"
        s_submit = f"{display_app} {sub_time}".strip()
    else:
        s_submit = "" 

    if stt in ["待複審", "已核准"]:
        if not fst_appr: fst_appr = clean_name(row.get("專案負責人"))
        if not fst_time: fst_time = f"{fallback_date} 13:00"
        elif len(fst_time) <= 10: fst_time = f"{fst_time} 13:00"
        s_first = f"{fst_appr} {fst_time}".strip()
    else:
        s_first = ""

    if stt == "已核准":
        if not sec_appr: sec_appr = CFO_NAME
        if not sec_time: sec_time = f"{fallback_date} 14:00"
        elif len(sec_time) <= 10: sec_time = f"{sec_time} 14:00"
        s_second = f"{sec_appr} {sec_time}".strip()
    else:
        s_second = ""

    h = f'<div style="padding:40px;border:4px solid #000;background:#fff;color:#000;font-family:sans-serif;max-width:900px;margin:auto;">'
    h += f'<div style="text-align:center;"><h1 style="margin-bottom:10px;font-size:32px;letter-spacing:2px;">Time Lab 時研國際設計股份有限公司</h1></div>'
    h += f'<div style="text-align:center;"><h2 style="margin-top:0px;margin-bottom:15px;font-size:24px;letter-spacing:5px;">請款單</h2></div>'
    h += f'<hr style="border-top: 3px solid black; margin-bottom: 3px;">'
    h += f'<hr style="border-top: 1px solid black; margin-top: 0px; margin-bottom: 20px;">'
    
    h += '<table style="width:100%;border-collapse:collapse;font-size:15px;border:2px solid black;" border="1">'
    h += f'<tr><td width="15%" style="padding:8px;">單號</td><td width="35%" style="padding:8px;">{safe_str(row.get("單號"))}</td><td width="15%" style="padding:8px;">負責執行長</td><td width="35%" style="padding:8px;">{safe_str(row.get("專案負責人"))}</td></tr>'
    h += f'<tr><td style="padding:8px;">專案</td><td style="padding:8px;">{safe_str(row.get("專案名稱"))}</td><td style="padding:8px;">編號</td><td style="padding:8px;">{safe_str(row.get("專案編號"))}</td></tr>'
    h += f'<tr><td style="padding:8px;">申請人</td><td style="padding:8px;">{display_app}</td><td style="padding:8px;">廠商</td><td style="padding:8px;">{safe_str(row.get("請款廠商"))}</td></tr>'
    h += f'<tr><td style="padding:8px;">匯款帳戶</td><td colspan="3" style="padding:8px;">{safe_str(row.get("匯款帳戶"))}</td></tr>'
    
    desc_html = data.get("desc","").replace("\n", "<br>")
    inv_str = f"發票/憑證: {safe_str(data.get('inv_no',''))}<br>" if safe_str(data.get('inv_no','')) else ""
    h += f'<tr><td style="padding:8px;">說明</td><td colspan="3" style="padding:8px;">{inv_str}{desc_html}</td></tr>'
    
    cur = safe_str(row.get("幣別")) or "TWD"
    h += f'<tr><td colspan="3" align="right" style="padding:8px;">金額 (未稅)</td><td align="right" style="padding:8px;">{cur} {legacy_net:,}</td></tr>'
    h += f'<tr><td colspan="3" align="right" style="padding:8px;">稅額</td><td align="right" style="padding:8px;">{cur} {tax:,}</td></tr>'
    h += f'<tr><td colspan="3" align="right" style="padding:8px;">手續費</td><td align="right" style="padding:8px;">{cur} {fee:,}</td></tr>'
    h += f'<tr><td colspan="3" align="right" style="padding:8px;"><b>實付 / 請款總額</b></td><td align="right" style="padding:8px;"><b>{cur} {amt:,}</b></td></tr></table>'
    
    h += f'<p style="font-size:15px;margin-top:20px;line-height:1.6;">提交: {s_submit} | 初審: {s_first} | 複審: {s_second}</p></div>'
    return h

def render_inline_preview(r, prefix_key):
    with st.container():
        st.markdown(f"#### 🔍 單號 {r['單號']} 預覽")
        st.markdown(render_html(r), unsafe_allow_html=True)
        all_files = []
        acc_img = safe_str(r.get("帳戶影像Base64"))
        if acc_img: all_files.append(acc_img)

        req_img = safe_str(r.get("影像Base64"))
        if req_img:
            chunks = req_img.split('|') if '|' in req_img else req_img.split(',') if ',' in req_img else [req_img]
            for chunk in chunks:
                c = chunk.strip()
                if c.startswith('data:'): c = c.split('base64,')[-1]
                if c: all_files.append(c)

        if all_files:
            for idx, f_b64 in enumerate(all_files):
                try:
                    pad = f_b64 + "=" * ((4 - len(f_b64) % 4) % 4)
                    raw = base64.b64decode(pad)
                    if raw.startswith(b'PK\x03\x04') or raw.startswith(b'\xd0\xcf\x11\xe0'):
                        try:
                            st.dataframe(pd.read_excel(io.BytesIO(raw)), use_container_width=True)
                        except:
                            st.error("⚠️ 無法預覽此 Excel。請確保 requirements.txt 包含 openpyxl。")
                    else: st.image(raw, use_container_width=True)
                except Exception: pass 
        
        if st.button("❌ 關閉預覽", key=f"close_{prefix_key}"):
            st.session_state.req_view_id = None
            st.rerun()
        st.markdown("---")

def render_html_with_attachments(row):
    h = render_html(row)
    all_files = []
    acc_img = safe_str(row.get("帳戶影像Base64"))
    if acc_img: all_files.append(acc_img)
    req_img = safe_str(row.get("影像Base64"))
    if req_img:
        chunks = req_img.split('|') if '|' in req_img else req_img.split(',') if ',' in req_img else [req_img]
        for chunk in chunks:
            c = chunk.strip()
            if c.startswith('data:'): c = c.split('base64,')[-1]
            if c: all_files.append(c)

    if all_files:
        h += '<div style="max-width:900px;margin:auto;padding-top:30px;page-break-before:always;">'
        for idx, f_b64 in enumerate(all_files):
            try:
                pad = f_b64 + "=" * ((4 - len(f_b64) % 4) % 4)
                raw = base64.b64decode(pad)
                if raw.startswith(b'PK\x03\x04') or raw.startswith(b'\xd0\xcf\x11\xe0'):
                    try:
                        df_ex = pd.read_excel(io.BytesIO(raw))
                        html_table = df_ex.to_html(index=False).replace('\n', '')
                        css_rules = "<style>.xls-tbl { width: 100%; border-collapse: collapse; font-size: 11px; table-layout: fixed; } .xls-tbl th, .xls-tbl td { border: 1px solid #000; padding: 4px; word-wrap: break-word; overflow-wrap: break-word; white-space: normal; word-break: break-all; } .xls-tbl th { background-color: #f0f0f0; } .xls-tbl tr { page-break-inside: avoid !important; }</style>"
                        html_table = html_table.replace('<table', f'{css_rules}<table class="xls-tbl"')
                        h += f"{html_table}<br><br>"
                    except Exception as e:
                        h += f"<div style='color:red;'>⚠️ Excel轉換列印失敗。請確保您的 GitHub `requirements.txt` 中已加入 `openpyxl` 套件。</div><br>"
                else:
                    mime = "image/png" if raw.startswith(b'\x89PNG') else "image/jpeg"
                    h += f'<img src="data:{mime};base64,{pad}" style="max-width:100%; margin-bottom:20px; border:none;"><br><br>'
            except Exception:
                pass
        h += '</div>'
    return h

def clean_for_js(h_str): return h_str.replace('\n', '').replace('\r', '').replace("'", "\\'")

def render_upload_popover(container, r, prefix):
    with container.popover("📎 附件"):
        st.write("**上傳附件 (圖/Excel)**")
        nf_acc = st.file_uploader("存摺", type=["png", "jpg", "xlsx", "xls"], key=f"{prefix}_a")
        nf_ims = st.file_uploader("憑證", type=["png", "jpg", "xlsx", "xls"], accept_multiple_files=True, key=f"{prefix}_i")
        cam_reset_key = f"{prefix}_cam_reset"
        if cam_reset_key not in st.session_state: st.session_state[cam_reset_key] = 0
        with st.container(key=f"mobile-camera-only-{prefix}"):
            st.caption("手機可直接拍攝；若瀏覽器未開放相機，請使用上方檔案上傳。")
            cam_acc = mobile_camera_input("拍攝存摺／帳戶", key=f"{prefix}_cam_a_{st.session_state[cam_reset_key]}")
            if cam_acc and st.button("🔄 重新拍攝存摺／帳戶", key=f"{prefix}_cam_a_retake"):
                st.session_state[cam_reset_key] += 1; st.rerun()
            cam_ims = mobile_camera_input("拍攝憑證", key=f"{prefix}_cam_i_{st.session_state[cam_reset_key]}")
            if cam_ims and st.button("🔄 重新拍攝憑證", key=f"{prefix}_cam_i_retake"):
                st.session_state[cam_reset_key] += 1; st.rerun()
        nf_acc = cam_acc or nf_acc
        nf_ims = list(nf_ims or [])
        if cam_ims: nf_ims.append(cam_ims)
        if st.button("💾 儲存附件", key=f"{prefix}_b"):
            fresh_db = load_data(); idx = fresh_db[fresh_db["單號"]==r["單號"]].index[0]
            jd = parse_req_json(fresh_db.at[idx, "請款說明"])
            
            if nf_acc: 
                fresh_db.at[idx, "帳戶影像Base64"] = base64.b64encode(nf_acc.getvalue()).decode()
                jd["acc_name"] = nf_acc.name
            if nf_ims: 
                fresh_db.at[idx, "影像Base64"] = "|".join([base64.b64encode(f.getvalue()).decode() for f in nf_ims])
                jd["ims_names"] = [f.name for f in nf_ims]
            
            if nf_acc or nf_ims:
                packed_desc = "[請款單資料]\n" + json.dumps(jd, ensure_ascii=False)
                fresh_db.at[idx, "請款說明"] = packed_desc
                save_data(fresh_db); st.rerun()

# --- 6. Session 初始化與防呆重載 ---
if st.session_state.get('user_id') is None: st.switch_page("app.py")

if 'staff_df' not in st.session_state: 
    st.session_state.staff_df = load_staff()
else:
    if "role" not in st.session_state.staff_df.columns:
        st.session_state.staff_df = load_staff()

# 離職防護網
curr_name = st.session_state.user_id
curr_user_info = st.session_state.staff_df[st.session_state.staff_df["name"] == curr_name]
if not curr_user_info.empty and curr_user_info.iloc[0].get("status") == "離職":
    st.error("🚫 您的帳號已被標註為「離職」，無法存取系統。")
    time.sleep(2)
    st.session_state.user_id = None
    st.switch_page("app.py")
    st.stop()

for k in ['req_edit_id', 'req_last_id', 'req_view_id', 'req_print_id', 'req_last_msg', 'req_review_id', 'req_review_type', 'temp_xlsx_data', 'temp_xlsx_name', 'temp_xlsx_selected']: 
    if k not in st.session_state: st.session_state[k] = None

if 'req_uploader_key' not in st.session_state: st.session_state.req_uploader_key = 0

curr_role = "使用者"
if not curr_user_info.empty:
    curr_role = curr_user_info.iloc[0].get("role", "使用者")

is_admin = (curr_role == "管理員") or (curr_name in ADMINS)
is_active = (st.session_state.user_status == "在職")

# --- 7. 左側側邊欄 ---
st.sidebar.markdown(f"**📌 目前系統：** <code>{st.session_state.sys_choice}</code>", unsafe_allow_html=True)
st.sidebar.divider()

role_map_display = {
    "Anita": "使用者、管理者",
    "Andy": "執行長",
    "Charles": "執行長、財務長",
    "Eason": "執行長",
    "Sunglin": "執行長"
}
display_title = role_map_display.get(curr_name, curr_role)
display_name_text = f"{curr_name} - {display_title}"

avatar_b64 = ""
try: avatar_b64 = st.session_state.staff_df[st.session_state.staff_df["name"] == curr_name].iloc[0].get("avatar", "")
except: pass

if avatar_b64: st.sidebar.markdown(f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:15px;"><img src="data:image/jpeg;base64,{avatar_b64}" style="width:60px;height:60px;border-radius:50%;object-fit:cover;border:3px solid #eee;"><span style="font-size:20px;font-weight:bold;color:white;">{display_name_text}</span></div>', unsafe_allow_html=True)
else: st.sidebar.markdown(f"### 👤 <span style='color:white;'>{display_name_text}</span>", unsafe_allow_html=True)

st.sidebar.info(f"🟢 目前在線人數：**{get_online_users(curr_name)}** 人")

with st.sidebar.expander("📸 修改大頭貼"):
    new_avatar = st.file_uploader("上傳圖片", type=["jpg", "png"], key="req_side_avatar")
    if st.button("更新大頭貼", key="req_update_avatar") and new_avatar:
        s_df = load_staff(); idx = s_df[s_df["name"] == curr_name].index[0]
        s_df.at[idx, "avatar"] = base64.b64encode(new_avatar.getvalue()).decode()
        save_staff(s_df); st.session_state.staff_df = s_df; st.rerun()

with st.sidebar.expander("🔐 修改我的密碼"):
    new_pw = st.text_input("新密碼", type="password", key="req_side_pw")
    if st.button("更新密碼", key="req_update_pw") and len(new_pw) >= 4:
        s_df = load_staff(); idx = s_df[s_df["name"] == curr_name].index[0]
        s_df.at[idx, "password"] = str(new_pw); save_staff(s_df); st.success("成功")

if is_admin:
    st.sidebar.markdown("---")
    st.sidebar.success("管理員專屬區塊")
    
    with st.sidebar.expander("🔑 所有人員密碼清單"):
        st.dataframe(st.session_state.staff_df[["name", "password"]], hide_index=True)
        st.write("**恢復預設密碼 (0000)**")
        reset_target = st.selectbox("選擇人員", st.session_state.staff_df["name"].tolist(), key="req_rst_sel")
        if st.button("確認恢復預設", key="req_rst_btn"):
            s_df = load_staff()
            idx = s_df[s_df["name"] == reset_target].index[0]
            s_df.at[idx, "password"] = "0000"
            save_staff(s_df)
            st.session_state.staff_df = s_df
            st.success(f"{reset_target} 密碼已重置")
            
    with st.sidebar.expander("➕ 新增人員"):
        n = st.text_input("姓名", key="req_new_staff_name")
        new_role = st.selectbox("系統層級", ["使用者", "執行長", "執行長&財務長", "管理員"], key="req_new_staff_role")
        if st.button("新增", key="req_add_staff"):
            s_df = load_staff()
            if n and n not in s_df["name"].values:
                new_row = pd.DataFrame([{"name": n, "status": "在職", "password": "0000", "avatar": "", "line_uid": "", "role": new_role}])
                s_df = pd.concat([s_df, new_row], ignore_index=True)
                save_staff(s_df)
                st.session_state.staff_df = s_df
                st.success("人員新增成功")
                st.rerun()
            elif n in s_df["name"].values:
                st.error("人員已存在")

    with st.sidebar.expander("⚙️ 人員設定 (狀態, 層級 & LINE ID)"):
        edited_staff = st.data_editor(
            st.session_state.staff_df[["name", "status", "role", "line_uid"]], 
            column_config={
                "name": st.column_config.TextColumn("姓名", disabled=True),
                "status": st.column_config.SelectboxColumn("狀態", options=["在職", "離職"]),
                "role": st.column_config.SelectboxColumn("系統層級", options=["使用者", "執行長", "執行長&財務長", "管理員"])
            }, 
            hide_index=True, 
            key="req_staff_editor_admin"
        )
        if st.button("💾 儲存人員設定", key="req_save_staff_admin"):
            s_df = load_staff()
            for idx, row in edited_staff.iterrows():
                s_df.at[idx, "status"] = row["status"]
                s_df.at[idx, "role"] = row["role"]
                s_df.at[idx, "line_uid"] = str(row["line_uid"]).strip() if pd.notna(row["line_uid"]) else ""
            save_staff(s_df)
            st.session_state.staff_df = s_df
            st.rerun()

if st.sidebar.button("登出系統", key="req_logout"): st.session_state.user_id = None; st.switch_page("app.py")

# ★ 權限設定與導覽列選單
if is_admin:
    menu_options = ["1. 填寫申請單", "2. 專案執行長簽核", "3. 財務長簽核", "4. 表單狀態總覽", "5. 產出本期支出報表", "6. 請款狀態/系統設定", "7. 專案 / 廠商資料庫", "8. 表單資料庫"]
elif curr_name == CFO_NAME:
    menu_options = ["1. 填寫申請單", "2. 專案執行長簽核", "3. 財務長簽核", "4. 表單狀態總覽", "5. 產出本期支出報表", "6. 請款狀態/系統設定", "8. 表單資料庫"]
else:
    menu_options = ["1. 填寫申請單", "2. 專案執行長簽核", "3. 財務長簽核", "4. 表單狀態總覽"]
    
render_ai_operations_assistant("請款單系統", load_data, curr_name, is_admin, key_prefix="payment")
menu = st.sidebar.radio("工作項目", menu_options, key="req_menu_radio")

if "req_prev_state_menu" not in st.session_state:
    st.session_state.req_prev_state_menu = menu
if "req_prev_state_user" not in st.session_state:
    st.session_state.req_prev_state_user = st.session_state.user_id

if menu != st.session_state.req_prev_state_menu or st.session_state.user_id != st.session_state.req_prev_state_user:
    st.session_state.req_view_id = None
    st.session_state.req_print_id = None
    st.session_state.req_edit_id = None
    st.session_state.req_review_id = None 
    st.session_state.req_prev_state_menu = menu
    st.session_state.req_prev_state_user = st.session_state.user_id
    st.rerun()

# ================= ★ 全域霸氣 Logo (RWD 完美自適應) ★ =================
st.markdown("""
    <style>
    .global-logo-container { 
        width: 100%; 
        text-align: center; 
        margin-bottom: 25px; 
        margin-top: 10px; 
        display: flex; 
        align-items: center; 
        justify-content: center; 
        gap: 15px; 
        flex-wrap: wrap; 
        box-sizing: border-box; 
    }
    .global-logo-en { 
        font-size: clamp(24px, 5vw, 38px); 
        font-weight: 500; 
        font-family: "Times New Roman", Times, serif; 
        color: #3E3024; 
        white-space: nowrap; 
    }
    .global-logo-tw { 
        font-size: clamp(16px, 4vw, 32px); 
        font-weight: 900; 
        color: #2C3E50; 
        letter-spacing: 1px; 
        font-family: "Microsoft JhengHei", "PingFang TC", sans-serif; 
        word-break: break-word; 
        line-height: 1.2;
    }
    @media screen and (max-width: 768px) {
        .global-logo-container { 
            flex-direction: column !important; 
            gap: 5px !important; 
            width: 100% !important;
            max-width: 100vw !important;
        }
        .global-logo-en {
            font-size: 26px !important;
            white-space: normal !important;
        }
        .global-logo-tw { 
            font-size: 18px !important;
            margin-left: 0 !important; 
            display: block !important; 
            text-align: center !important; 
            white-space: normal !important; 
        }
    }
    </style>
    <div class='global-logo-container'>
        <span class='global-logo-en'>T<span style='color: #C19A6B;'>i</span>me Lab</span>
        <span class='global-logo-tw'>時研國際設計股份有限公司</span>
    </div>
""", unsafe_allow_html=True)

# ================= ★ 獨立全螢幕簽核視窗邏輯 ★ =================
if st.session_state.get('req_review_id'):
    st.subheader(f"📝 簽核預覽視窗 - 單號: {st.session_state.req_review_id}")
    r_df = load_data()
    r_df = r_df[r_df["單號"]==st.session_state.req_review_id]
    
    if r_df.empty:
        st.warning("⚠️ 找不到該單號資料，可能已被刪除。")
        if st.button("❌ 關閉視窗"): st.session_state.req_review_id = None; st.rerun()
    else:
        r = r_df.iloc[0]
        sign_type = st.session_state.req_review_type
        
        c_btn1, c_btn2, c_btn3, _ = st.columns([1.5, 1.5, 1.5, 5])
        if c_btn1.button("⬅️ 關閉視窗"): 
            st.session_state.req_review_id = None; st.rerun()
            
        can_sign = (r["專案負責人"] == curr_name if sign_type == "EXE" else curr_name == CFO_NAME) and is_active and curr_name != "Anita"
        
        if c_btn2.button("✅ 確認核准", disabled=not can_sign):
            st.session_state.req_edit_id = None 
            count = approve_requests([r["單號"]], sign_type)
            if count:
                st.success("初審已通過，狀態：待複審" if sign_type == "EXE" else "複審已通過，狀態：已核准")
            else:
                st.info("單據狀態或權限已變更，未重複簽核。")
            st.session_state.req_review_id = None; st.rerun()
            
        if can_sign:
            with c_btn3.popover("❌ 駁回單據"):
                reason = st.text_input("請輸入駁回原因")
                if st.button("確認駁回", key="btn_rej_conf"):
                    st.session_state.req_edit_id = None 
                    count = reject_requests([r["單號"]], sign_type, reason)
                    if count:
                        st.success("已駁回！")
                    else:
                        st.info("未駁回任何單據；請確認原因、最新狀態與簽核權限。")
                    st.session_state.req_review_id = None; st.rerun()
        else:
            c_btn3.button("❌ 駁回單據", disabled=True)

        st.divider()
        st.markdown(render_html(r), unsafe_allow_html=True)
        
        all_files = []
        acc_img = safe_str(r.get("帳戶影像Base64"))
        if acc_img: all_files.append(acc_img)
        req_img = safe_str(r.get("影像Base64"))
        if req_img:
            chunks = req_img.split('|') if '|' in req_img else req_img.split(',') if ',' in req_img else [req_img]
            for chunk in chunks:
                c = chunk.strip()
                if c.startswith('data:'): c = c.split('base64,')[-1]
                if c: all_files.append(c)
        if all_files:
            for f_b64 in all_files:
                try:
                    pad = f_b64 + "=" * ((4 - len(f_b64) % 4) % 4)
                    raw = base64.b64decode(pad)
                    if raw.startswith(b'PK\x03\x04') or raw.startswith(b'\xd0\xcf\x11\xe0'):
                        try:
                            st.dataframe(pd.read_excel(io.BytesIO(raw)), use_container_width=True)
                        except:
                            st.error("⚠️ 無法預覽此 Excel。請確保 requirements.txt 包含 openpyxl。")
                    else: st.image(raw, use_container_width=True)
                except Exception: pass 

# 如果沒有進入簽核視窗，則顯示正常選單頁面
else:
    def render_signing_table(df_list, sign_type, is_history=False):
        if df_list.empty:
            st.info("目前無相關紀錄")
            return
        st.markdown("<span class='req-mobile-signing-marker'></span>", unsafe_allow_html=True)

        # 直式手機：每筆簽核資料集中成卡片，避免原本多欄資料在窄螢幕被拆成長條直欄。
        with st.container(key=f"req-mobile-signing-cards-{sign_type}-{is_history}"):
            for mobile_i, mobile_r in df_list.reset_index(drop=True).iterrows():
                mobile_id = safe_str(mobile_r.get("單號"))
                with st.container(border=True):
                    st.markdown(f"#### 🧾 {mobile_id}")
                    st.write(f"**專案名稱：** {safe_str(mobile_r.get('專案名稱'))}")
                    st.write(f"**負責執行長：** {clean_name(mobile_r.get('專案負責人'))}")
                    st.write(f"**申請人：** {safe_str(mobile_r.get('申請人'))}")
                    st.write(f"**請款金額：** {safe_str(mobile_r.get('幣別', 'TWD'))} ${clean_amount(mobile_r.get('總金額')):,}")
                    st.write(f"**狀態：** {safe_str(mobile_r.get('狀態'))}")

                    if not is_history:
                        mobile_can_sign = (
                            (mobile_r.get("專案負責人") == curr_name if sign_type == "EXE" else curr_name == CFO_NAME)
                            and is_active and curr_name != "Anita"
                        )
                        if st.button("✅ 確認核准", key=f"mobile_sign_ok_{sign_type}_{mobile_id}_{mobile_i}", disabled=not mobile_can_sign, use_container_width=True):
                            count = approve_requests([mobile_id], sign_type)
                            if count:
                                st.success("初審已通過，狀態：待複審" if sign_type == "EXE" else "複審已通過，狀態：已核准")
                            else:
                                st.info("單據狀態或權限已變更，未重複簽核。")
                            st.rerun()

                        if mobile_can_sign:
                            with st.popover("❌ 駁回單據", use_container_width=True):
                                mobile_reason = st.text_input("請輸入駁回原因", key=f"mobile_sign_reason_{sign_type}_{mobile_id}_{mobile_i}")
                                if st.button("確認駁回", key=f"mobile_sign_reject_{sign_type}_{mobile_id}_{mobile_i}", use_container_width=True):
                                    if mobile_reason.strip():
                                        count = reject_requests([mobile_id], sign_type, mobile_reason)
                                        if count:
                                            st.success("已駁回！")
                                        else:
                                            st.info("單據狀態或權限已變更，未駁回任何單據。")
                                        st.rerun()
                                    else:
                                        st.error("請輸入駁回原因")

                    if st.button("📄 預覽 / 開啟簽核", key=f"mobile_sign_preview_{sign_type}_{mobile_id}_{mobile_i}", use_container_width=True):
                        if is_history:
                            st.session_state.req_view_id = None if st.session_state.req_view_id == mobile_id else mobile_id
                        else:
                            st.session_state.req_review_id = mobile_id
                            st.session_state.req_review_type = sign_type
                        st.rerun()
                    if st.session_state.req_view_id == mobile_id:
                        render_inline_preview(mobile_r, f"mobile_sign_preview_inline_{sign_type}_{mobile_id}_{mobile_i}")
        
        chk_disabled = (curr_name == "Anita")
        
        if not is_history:
            col_all, _ = st.columns([1, 9])
            select_all = col_all.checkbox("☑️ 全選", key=f"sel_all_{sign_type}", disabled=chk_disabled)
            
            display_df = df_list[["單號", "專案名稱", "總金額"]].copy()
            display_df["總金額"] = display_df["總金額"].apply(lambda x: f"${clean_amount(x):,}")
            display_df = display_df.rename(columns={"總金額": "金額"})
            display_df.insert(0, "選擇", select_all)
            
            edited_df = st.data_editor(
                display_df,
                column_config={"選擇": st.column_config.CheckboxColumn("選擇", default=False, disabled=chk_disabled)},
                disabled=["單號", "專案名稱", "金額"],
                hide_index=True,
                use_container_width=True,
                key=f"editor_{sign_type}_{select_all}"
            )
            
            selected_ids = edited_df[edited_df["選擇"] == True]["單號"].tolist()

            st.markdown("---")
            batch_c1, batch_c2, _ = st.columns([2.5, 2.5, 5])
            
            is_btn_disabled = (len(selected_ids) == 0) or (curr_name == "Anita")
            
            if batch_c1.button(f"✅ 確認核准 (已選 {len(selected_ids)} 筆)", disabled=is_btn_disabled, key=f"bat_ok_{sign_type}"):
                st.session_state.req_edit_id = None 
                success_count = approve_requests(selected_ids, sign_type)
                if success_count > 0:
                    target_status = "待複審" if sign_type == "EXE" else "已核准"
                    st.success(f"成功核准 {success_count} 筆，狀態已同步為：{target_status}")
                else:
                    st.info("單據狀態或權限已變更，未重複簽核。")
                st.rerun()

            if is_btn_disabled:
                batch_c2.button(f"❌ 駁回單據 (已選 {len(selected_ids)} 筆)", disabled=True, key=f"fake_rej_{sign_type}")
            else:
                with batch_c2.popover(f"❌ 駁回單據 (已選 {len(selected_ids)} 筆)"):
                    reason = st.text_input("請統一輸入駁回原因", key=f"rej_batch_{sign_type}")
                    if st.button("確認批次駁回"):
                        st.session_state.req_edit_id = None 
                        success_count = reject_requests(selected_ids, sign_type, reason)
                        if success_count > 0:
                            st.success(f"成功駁回 {success_count} 筆單據！")
                        else:
                            st.info("未駁回任何單據；請確認原因、最新狀態與簽核權限。")
                        st.rerun()
                        
            st.write("👉 **或選擇單號進入專屬簽核視窗：**")
            col_sel, col_btn_v, _ = st.columns([2.5, 2.5, 5])
            sel_id_view = col_sel.selectbox("選擇預覽單號", df_list["單號"].tolist(), label_visibility="collapsed", key=f"sel_v_{sign_type}")
            if col_btn_v.button("📄 開啟預覽/簽核"):
                st.session_state.req_review_id = sel_id_view
                st.session_state.req_review_type = sign_type
                st.rerun()
                
        else:
            df_list = df_list.sort_values(by="單號", ascending=False).reset_index(drop=True)

            signing_header = st.container(key=f"req-mobile-signing-header-{sign_type}-{is_history}")
            if is_admin:
                cols_header = signing_header.columns([1.2, 2.0, 1.2, 1.2, 1.2, 3.0])
                headers = ["單號", "專案名稱", "負責執行長", "申請人", "請款金額", "操作"]
            else:
                cols_header = signing_header.columns([1.2, 1.8, 1.0, 2.4])
                headers = ["單號", "專案名稱", "金額", "操作"]

            cols_header[0].markdown("<span class='req-mobile-row-marker'></span>", unsafe_allow_html=True)
            for c, h in zip(cols_header, headers): c.write(f"**{h}**")

            for i, r in df_list.iterrows():
                signing_row = st.container(key=f"req-mobile-signing-row-{sign_type}-{is_history}-{i}")
                if is_admin:
                    c = signing_row.columns([1.2, 2.0, 1.2, 1.2, 1.2, 3.0])
                    c[0].write(r["單號"]); c[1].write(r["專案名稱"]); c[2].write(clean_name(r["專案負責人"])); c[3].write(r["申請人"]); c[4].write(f"${clean_amount(r['總金額']):,}")
                    btn_c = c[5]
                else:
                    c = signing_row.columns([1.2, 1.8, 1.0, 2.4])
                    p_name = str(r["專案名稱"])
                    if len(p_name) > 8: p_name = p_name[:7] + "..."
                    c[0].write(r["單號"]); c[1].write(p_name); c[2].write(f"${clean_amount(r['總金額']):,}")
                    btn_c = c[3]

                c[0].markdown("<span class='req-mobile-row-marker'></span>", unsafe_allow_html=True)

                with btn_c:
                    btn_col1, btn_col2, btn_col3 = st.columns(3)
                    if btn_col1.button("預覽", key=f"sv_{sign_type}_{r['單號']}_{is_history}"):
                        if st.session_state.req_view_id == r["單號"]: st.session_state.req_view_id = None
                        else: st.session_state.req_view_id = r["單號"]
                        st.rerun()
                    btn_col2.write(f"[{r['狀態']}]")
                    
                if st.session_state.req_view_id == r["單號"]:
                    render_inline_preview(r, f"in_{sign_type}_{r['單號']}_{is_history}")

    if menu == "1. 填寫申請單":
        if st.session_state.get('req_edit_id'):
            st.subheader(f"📝 目前表單 :red[{st.session_state.req_edit_id}] 號正進行修改")
        else:
            st.subheader("📝 填寫請款申請單")
            
        if st.session_state.get('req_last_msg'): 
            st.success(st.session_state.req_last_msg)
            st.session_state.req_last_msg = None

        p_db = load_projects(); v_db = load_vendors()

        with st.expander("➕ 新增專案 / 廠商至資料庫"):
            tb1, tb2 = st.tabs(["📂 新增專案", "🏢 新增廠商"])
            with tb1:
                pc1, pc2, pc3, pc4 = st.columns([1, 2, 2, 1])
                new_p_exe = pc1.selectbox("所屬執行長", st.session_state.staff_df["name"].apply(clean_name).tolist(), key="new_p_exe")
                new_p_name = pc2.text_input("新專案名稱", key="new_p_name")
                new_p_id = pc3.text_input("新專案編號", key="new_p_id")
                if pc4.button("➕ 儲存專案"):
                    if new_p_name and new_p_id:
                        p_db = load_projects(); p_db = pd.concat([p_db, pd.DataFrame([{"負責執行長": new_p_exe, "專案名稱": new_p_name, "專案編號": new_p_id}])], ignore_index=True)
                        save_projects(p_db); st.success(f"已存入 {new_p_name} 資料庫！"); time.sleep(1); st.rerun()
                    else: st.error("請填寫完整資訊")
            with tb2:
                vc1, vc2, vc3 = st.columns([2, 2, 1])
                new_v_name = vc1.text_input("新廠商名稱", key="new_v_name")
                new_v_acc = vc2.text_input("新匯款帳戶", key="new_v_acc")
                if vc3.button("➕ 儲存廠商"):
                    if new_v_name and new_v_acc:
                        v_db = load_vendors(); v_db = pd.concat([v_db, pd.DataFrame([{"請款廠商": new_v_name, "匯款帳戶": new_v_acc}])], ignore_index=True)
                        save_vendors(v_db); st.success(f"已存入 {new_v_name} 資料庫！"); time.sleep(1); st.rerun()
                    else: st.error("請填寫完整資訊")

        db = load_data()
        
        active_staffs = st.session_state.staff_df[st.session_state.staff_df["status"] == "在職"]["name"].apply(clean_name).tolist()
        
        up_key = st.session_state.req_uploader_key
        net_key = f"n_{up_key}"
        tax_key = f"t_{up_key}"
        
        dv = {"app": curr_name, "pn": "", "pi": "", "exe": active_staffs[0] if active_staffs else "", "net_amt": 0, "tax_amt": 0, "desc": "", "ib64": "", "cur": "TWD", "ab64":"", "vdr":"", "acc":"", "pay":"匯款(扣30手續費)", "inv_no":"", "acc_name": "", "ims_names": []}
        
        if st.session_state.req_edit_id:
            match_r = db[db["單號"]==st.session_state.req_edit_id]
            if not match_r.empty:
                r = match_r.iloc[0]; jd = parse_req_json(r["請款說明"])
                legacy_net = clean_amount(r["總金額"]) if jd.get("net_amt", 0) == 0 and jd.get("tax_amt", 0) == 0 else jd.get("net_amt", 0)
                dv.update({"app": r["申請人"], "pn": r["專案名稱"], "pi": r["專案編號"], "exe": r["專案負責人"], "net_amt": legacy_net, "tax_amt": jd.get("tax_amt", 0), "desc": jd.get("desc", ""), "ib64": r["影像Base64"], "cur": r.get("幣別","TWD"), "ab64": r["帳戶影像Base64"], "vdr": r.get("請款廠商",""), "acc": r.get("匯款帳戶",""), "pay": r.get("付款方式","匯款(扣30手續費)"), "inv_no": jd.get("inv_no", ""), "acc_name": jd.get("acc_name", ""), "ims_names": jd.get("ims_names", [])})

        app_options = active_staffs.copy()
        if dv["app"] and dv["app"] not in app_options: app_options.append(dv["app"])
        exe_options = active_staffs.copy()
        if dv["exe"] and dv["exe"] not in exe_options: exe_options.append(dv["exe"])

        # 初始化 Session State
        if net_key not in st.session_state: st.session_state[net_key] = int(dv["net_amt"])
        if tax_key not in st.session_state: st.session_state[tax_key] = int(dv["tax_amt"])

        def calc_tax():
            st.session_state[tax_key] = int(st.session_state[net_key] * 0.05)

        with st.container():
            c1, c2, c3, c4 = st.columns(4)
            app_val = c1.selectbox("申請人", app_options, index=app_options.index(dv["app"]) if dv["app"] in app_options else 0) if curr_name == "Anita" else curr_name
            if curr_name != "Anita": c1.text_input("申請人", value=app_val, disabled=True)
            exe = c2.selectbox("負責執行長", exe_options, index=exe_options.index(dv["exe"]) if dv["exe"] in exe_options else 0)
            
            filtered_p = p_db[p_db["負責執行長"] == exe]
            p_names = filtered_p["專案名稱"].unique().tolist(); p_options = [""] + p_names + ["➕ 手動輸入"]
            pn_idx = p_options.index("➕ 手動輸入") if dv["pn"] and dv["pn"] not in p_names else p_options.index(dv["pn"]) if dv["pn"] in p_options else 0
                
            pn_sel = c3.selectbox("專案名稱", p_options, index=pn_idx)
            if pn_sel == "➕ 手動輸入": pn = c3.text_input("✍️ 手動輸入專案名稱", value=dv["pn"] if dv["pn"] not in p_names else "")
            else: pn = pn_sel
                
            auto_id = filtered_p[filtered_p["專案名稱"] == pn]["專案編號"].iloc[0] if pn_sel != "➕ 手動輸入" and pn in filtered_p["專案名稱"].values else dv["pi"]
            pi = c4.text_input("專案編號 (可手寫修改)", value=auto_id)
            
            cx1, cx2, cx3, cx4 = st.columns(4)
            curr = cx1.selectbox("幣別", ["TWD", "USD", "EUR"], index=["TWD", "USD", "EUR"].index(dv["cur"]) if dv["cur"] in ["TWD", "USD", "EUR"] else 0)
            
            net_amt = cx2.number_input("金額 (未稅)", min_value=0, key=net_key, on_change=calc_tax)
            tax_amt = cx3.number_input("稅額", min_value=0, key=tax_key)
            cx4.text_input("總計金額 (未稅+稅額)", value=f"{int(net_amt) + int(tax_amt):,}", disabled=True)
            
            v_names = v_db["請款廠商"].unique().tolist(); v_options = [""] + v_names + ["➕ 手動輸入"]
            vdr_idx = v_options.index("➕ 手動輸入") if dv["vdr"] and dv["vdr"] not in v_names else v_options.index(dv["vdr"]) if dv["vdr"] in v_options else 0
                
            cv1, cv2, cv3 = st.columns(3)
            vdr_sel = cv1.selectbox("請款廠商", v_options, index=vdr_idx)
            if vdr_sel == "➕ 手動輸入": vdr = cv1.text_input("✍️ 手動輸入廠商名稱", value=dv["vdr"] if dv["vdr"] not in v_names else "")
            else: vdr = vdr_sel
                
            auto_acc = v_db[v_db["請款廠商"] == vdr]["匯款帳戶"].iloc[0] if vdr_sel != "➕ 手動輸入" and vdr in v_db["請款廠商"].values else dv["acc"]
            acc = cv2.text_input("匯款帳戶 (可手寫修改)", value=auto_acc)
            inv_no = cv3.text_input("發票號碼或憑證 (非必填)", value=dv["inv_no"])
            
            pay_idx = ["零用金", "現金", "匯款(扣30手續費)", "匯款(不扣30手續費)"].index(dv["pay"]) if dv["pay"] in ["零用金", "現金", "匯款(扣30手續費)", "匯款(不扣30手續費)"] else 2
            pay = st.radio("付款方式", ["零用金", "現金", "匯款(扣30手續費)", "匯款(不扣30手續費)"], index=pay_idx, horizontal=True)
            
            desc = st.text_area("請款說明", value=dv["desc"])
            st.info("💡 **提示：系統會自動加總「金額(未稅) + 稅額」，若選擇「扣30手續費」，最終存檔總金額會自動扣除 30 元。**")
            
            f_acc = st.file_uploader("上傳存摺/匯款資料 (圖/Excel)", type=["png", "jpg", "xlsx", "xls"], key=f"req_f_acc_{up_key}")
            f_ims = st.file_uploader("上傳請款憑證 (圖/Excel)", type=["png", "jpg", "xlsx", "xls"], accept_multiple_files=True, key=f"req_f_ims_{up_key}")
            cam_reset_key = f"req_cam_reset_{up_key}"
            if cam_reset_key not in st.session_state: st.session_state[cam_reset_key] = 0
            with st.container(key=f"mobile-camera-only-request-{up_key}"):
                st.caption("手機可直接拍攝；若瀏覽器未開放相機，請使用上方檔案上傳。")
                cam_acc = mobile_camera_input("拍攝存摺／帳戶", key=f"req_cam_acc_{up_key}_{st.session_state[cam_reset_key]}")
                if cam_acc and st.button("🔄 重新拍攝存摺／帳戶", key=f"req_cam_acc_retake_{up_key}"):
                    st.session_state[cam_reset_key] += 1; st.rerun()
                cam_ims = mobile_camera_input("拍攝憑證", key=f"req_cam_ims_{up_key}_{st.session_state[cam_reset_key]}")
                if cam_ims and st.button("🔄 重新拍攝憑證", key=f"req_cam_ims_retake_{up_key}"):
                    st.session_state[cam_reset_key] += 1; st.rerun()
            f_acc = cam_acc or f_acc
            f_ims = list(f_ims or [])
            if cam_ims: f_ims.append(cam_ims)
            
            del_acc = False; del_ims = []; existing_ims = []; existing_ims_names = dv["ims_names"]
            
            if st.session_state.req_edit_id:
                st.markdown("---"); st.markdown("### 📎 現有附件管理 (勾選以刪除)")
                
                acc_img_str = safe_str(dv["ab64"])
                if acc_img_str and len(acc_img_str) > 50:
                    disp_acc = dv["acc_name"] if dv["acc_name"] else "存摺/匯款資料"
                    del_acc = st.checkbox(f"🗑️ 刪除目前已上傳之「{disp_acc}」")
                    
                req_img_str = safe_str(dv["ib64"])
                if req_img_str:
                    chunks = req_img_str.split('|') if '|' in req_img_str else req_img_str.split(',') if ',' in req_img_str else [req_img_str]
                    for chunk in chunks:
                        c = chunk.strip()
                        if c.startswith('data:'): c = c.split('base64,')[-1]
                        if c and len(c) > 50: existing_ims.append(c)
                    
                    if existing_ims:
                        st.write("**已上傳之請款憑證：**")
                        for idx, _ in enumerate(existing_ims):
                            disp_name = existing_ims_names[idx] if idx < len(existing_ims_names) else f"舊版憑證 {idx+1}"
                            if st.checkbox(f"🗑️ 刪除 {disp_name}", key=f"del_im_{idx}"): del_ims.append(idx)
                                
            st.markdown("<br>", unsafe_allow_html=True)
            
            if st.session_state.req_edit_id:
                c_btn1, c_btn3, c_btn4, c_btn5, c_btn6 = st.columns(5)
                btn_save = c_btn1.button("💾 存檔", use_container_width=True)
                btn_preview = c_btn3.button("🔍 預覽", use_container_width=True)
                btn_print = c_btn4.button("🖨️ 列印", use_container_width=True)
                btn_next = c_btn5.button("🆕 下一筆申請", use_container_width=True)
                btn_cancel = c_btn6.button("❌ 不存檔", use_container_width=True)
            else:
                c_btn1, c_btn3, c_btn4, c_btn5 = st.columns(4)
                btn_save = c_btn1.button("💾 存檔", use_container_width=True)
                btn_preview = c_btn3.button("🔍 預覽", use_container_width=True)
                btn_print = c_btn4.button("🖨️ 列印", use_container_width=True)
                btn_next = c_btn5.button("🆕 下一筆申請", use_container_width=True)
                btn_cancel = False

            if btn_cancel:
                st.session_state.req_edit_id = None; st.session_state.req_last_msg = "🚫 已取消修改，未儲存任何變更。"; st.session_state.req_uploader_key += 1; st.rerun()
                
            elif btn_save or btn_preview or btn_print:
                fee = 30 if pay == "匯款(扣30手續費)" else 0
                total_amt = net_amt + tax_amt - fee
                if not pn or (net_amt + tax_amt) <= 0: st.error("⚠️ 請填寫「專案名稱」且金額須大於 0")
                else:
                    if f_acc: b_acc = base64.b64encode(f_acc.getvalue()).decode(); acc_name_save = f_acc.name
                    else: b_acc = "" if del_acc else safe_str(dv["ab64"]); acc_name_save = "" if del_acc else dv["acc_name"]

                    retained_ims = [img for i, img in enumerate(existing_ims) if i not in del_ims]
                    safe_existing_names = dv["ims_names"] + [f"舊版憑證 {i+1}" for i in range(len(existing_ims) - len(dv["ims_names"]))]
                    retained_names = [name for i, name in enumerate(safe_existing_names[:len(existing_ims)]) if i not in del_ims]
                    new_ims_b64 = [base64.b64encode(f.getvalue()).decode() for f in f_ims] if f_ims else []
                    new_ims_names = [f.name for f in f_ims] if f_ims else []
                    final_ims_list = retained_ims + new_ims_b64
                    final_names_list = retained_names + new_ims_names
                    b_ims = "|".join(final_ims_list)
                    packed_desc = "[請款單資料]\n" + json.dumps({"net_amt": net_amt, "tax_amt": tax_amt, "fee": fee, "inv_no": inv_no, "desc": desc, "acc_name": acc_name_save, "ims_names": final_names_list}, ensure_ascii=False)
                    f_db = load_data(); proxy_app = curr_name if (curr_name == "Anita" and app_val != curr_name) else ""
                    
                    if st.session_state.req_edit_id:
                        idx = f_db[f_db["單號"]==st.session_state.req_edit_id].index[0]
                        f_db.loc[idx, ["申請人", "代申請人", "專案名稱", "專案編號", "專案負責人", "總金額", "請款說明", "請款廠商", "匯款帳戶", "付款方式", "影像Base64", "帳戶影像Base64", "幣別", "狀態"]] = [app_val, proxy_app, pn, pi, exe, total_amt, packed_desc, vdr, acc, pay, b_ims, b_acc, curr, "已存檔未提交"]
                        tid = st.session_state.req_edit_id; msg_prefix = "修改完畢並存檔"
                    else:
                        tid = next_request_id(f_db, st.session_state.get(f"_purged_ids:{D_FILE}", ()), datetime.date.today())
                        nr = {"單號":tid, "日期":str(datetime.date.today()), "類型":"請款單", "申請人":app_val, "代申請人":proxy_app, "專案負責人":exe, "專案名稱":pn, "專案編號":pi, "請款說明":packed_desc, "總金額":total_amt, "幣別":curr, "請款廠商":vdr, "匯款帳戶":acc, "付款方式":pay, "狀態":"已存檔未提交", "影像Base64":b_ims, "帳戶影像Base64":b_acc}
                        baseline = f_db.attrs.copy()
                        f_db = pd.concat([f_db, pd.DataFrame([nr])], ignore_index=True)
                        f_db.attrs = baseline
                        msg_prefix = "存檔成功"
                    
                    save_data(f_db)

                    st.toast(f"✅ 單據 {tid} 已存檔並同步 GitHub！", icon="💾")

                    st.session_state.req_edit_id = None
                    if btn_preview: st.session_state.req_view_id = tid; st.session_state.req_last_msg = f"📄 單據 {tid} 已{msg_prefix}，正在產生預覽..."
                    elif btn_print: st.session_state.req_print_id = tid; st.session_state.req_last_msg = f"🖨️ 單據 {tid} 已{msg_prefix}，正在準備列印..."
                    else: st.session_state.req_last_msg = f"✅ 單據 {tid} 已{msg_prefix}，尚未提交簽核。"
                    
                    st.session_state.req_uploader_key += 1; st.rerun()

            if btn_next: st.session_state.req_edit_id = None; st.session_state.req_last_id = None; st.session_state.req_last_msg = None; st.session_state.req_uploader_key += 1; st.rerun()

        st.divider()
        st.markdown("<span class='req-mobile-list-marker'></span>", unsafe_allow_html=True)
        st.subheader("📋 申請追蹤清單")
        f_db = load_data(); my_db = f_db[f_db["類型"]=="請款單"]
        if not is_admin: my_db = my_db[my_db["申請人"] == curr_name]
        
        my_db = my_db.sort_values(by="單號", ascending=False).reset_index(drop=True)

        # 直式手機：申請追蹤清單改為可完整操作的單筆卡片；橫式仍使用下方原有欄位清單。
        with st.container(key="req-mobile-tracking-cards"):
            for mobile_i, mobile_r in my_db.iterrows():
                mobile_id = safe_str(mobile_r.get("單號"))
                mobile_status_raw = safe_str(mobile_r.get("狀態")).strip()
                mobile_status = "已存檔未提交" if mobile_status_raw in ["已儲存", "草稿"] else mobile_status_raw
                mobile_color = "blue" if mobile_status == "已存檔未提交" else "orange" if "待" in mobile_status else "green" if mobile_status == "已核准" else "red" if mobile_status == "已駁回" else "gray"
                mobile_app = safe_str(mobile_r.get("申請人"))
                mobile_proxy = safe_str(mobile_r.get("代申請人"))
                mobile_is_own = (curr_name in mobile_app) or (curr_name in mobile_proxy) or (curr_name == "Anita")
                mobile_can_edit = mobile_status_raw in ["已儲存", "草稿", "已駁回", "已存檔未提交"] and mobile_is_own and is_active

                with st.container(border=True):
                    st.markdown(f"#### 🧾 {mobile_id}")
                    st.write(f"**專案名稱：** {safe_str(mobile_r.get('專案名稱'))}")
                    st.write(f"**負責執行長：** {clean_name(mobile_r.get('專案負責人'))}")
                    st.write(f"**申請人：** {mobile_app}")
                    st.write(f"**請款金額：** {safe_str(mobile_r.get('幣別', 'TWD'))} ${clean_amount(mobile_r.get('總金額')):,}")
                    st.markdown(f"**狀態：** :{mobile_color}[{mobile_status}]")

                    if st.button("📤 提交", key=f"mobile_submit_{mobile_id}_{mobile_i}", disabled=not mobile_can_edit, use_container_width=True):
                        st.session_state.req_edit_id = None
                        st.session_state.req_uploader_key += 1
                        if submit_request(mobile_id):
                            st.toast(f"🚀 單據 {mobile_id} 已成功提交！", icon="✅")
                        else:
                            st.info("單據狀態或權限已變更，未重新提交。")
                        st.rerun()

                    if st.button("📄 預覽", key=f"mobile_track_preview_{mobile_id}_{mobile_i}", use_container_width=True):
                        st.session_state.req_view_id = None if st.session_state.req_view_id == mobile_id else mobile_id
                        st.rerun()

                    if st.button("🖨️ 列印", key=f"mobile_track_print_{mobile_id}_{mobile_i}", use_container_width=True):
                        html_str = clean_for_js(render_html_with_attachments(mobile_r))
                        js_code = f"<script>var w=window.open('');w.document.write('{html_str}');w.document.close();setTimeout(function(){{w.print();w.close();}}, 1000);</script>"
                        st.components.v1.html(js_code, height=0)

                    if st.button("✏️ 修改", key=f"mobile_track_edit_{mobile_id}_{mobile_i}", disabled=not mobile_can_edit, use_container_width=True):
                        st.session_state.req_edit_id = mobile_id
                        st.session_state.req_uploader_key += 1
                        st.rerun()

                    if mobile_can_edit:
                        with st.popover("🗑️ 刪除", use_container_width=True):
                            mobile_delete_reason = st.text_input("刪除原因", key=f"mobile_delete_reason_{mobile_id}_{mobile_i}")
                            if st.button("確認刪除", key=f"mobile_delete_{mobile_id}_{mobile_i}", use_container_width=True):
                                if mobile_delete_reason.strip():
                                    st.session_state.req_edit_id = None
                                    st.session_state.req_uploader_key += 1
                                    fresh_db = load_data()
                                    fresh_db.loc[fresh_db["單號"] == mobile_id, ["狀態", "刪除人", "刪除時間", "刪除原因"]] = ["已刪除", curr_name, get_taiwan_time(), mobile_delete_reason]
                                    save_data(fresh_db)
                                    st.toast(f"🗑️ 單據 {mobile_id} 已成功刪除。", icon="✅")
                                    st.rerun()
                                else:
                                    st.error("請輸入原因")
                    else:
                        st.button("🗑️ 刪除", disabled=True, key=f"mobile_fake_delete_{mobile_id}_{mobile_i}", use_container_width=True)

                    render_upload_popover(st, mobile_r, f"mobile_upload_{mobile_id}_{mobile_i}")
                    if st.session_state.req_view_id == mobile_id:
                        render_inline_preview(mobile_r, f"mobile_track_preview_inline_{mobile_id}_{mobile_i}")
        
        tracking_header = st.container(key="req-mobile-tracking-header")
        if is_admin:
            cols = tracking_header.columns([1.2, 1.8, 1.2, 1, 1.2, 1.5, 3.5])
            headers = ["申請單號", "專案名稱", "負責執行長", "申請人", "請款總金額", "狀態", "操作"]
        else:
            cols = tracking_header.columns([1.2, 1.8, 1.0, 1.5, 2.5])
            headers = ["單號", "專案名稱", "金額", "狀態", "操作"]

        cols[0].markdown("<span class='req-mobile-row-marker'></span>", unsafe_allow_html=True)
        for c, h in zip(cols, headers): c.write(f"**{h}**")
        
        for i, r in my_db.iterrows():
            tracking_row = st.container(key=f"req-mobile-tracking-row-{i}")
            if is_admin:
                c = tracking_row.columns([1.2, 1.8, 1.2, 1, 1.2, 1.5, 3.5])
                c[0].write(r["單號"]); c[1].write(r["專案名稱"]); c[2].write(clean_name(r["專案負責人"])); c[3].write(r["申請人"]); c[4].write(f"{r.get('幣別','TWD')} ${clean_amount(r['總金額']):,}")
                stt_col, btn_col = c[5], c[6]
            else:
                p_name = str(r["專案名稱"])
                if len(p_name) > 8: p_name = p_name[:7] + "..."
                c = tracking_row.columns([1.2, 1.8, 1.0, 1.5, 2.5])
                c[0].write(r["單號"]); c[1].write(p_name); c[2].write(f"${clean_amount(r['總金額']):,}")
                stt_col, btn_col = c[3], c[4]

            c[0].markdown("<span class='req-mobile-row-marker'></span>", unsafe_allow_html=True)
            stt_raw = safe_str(r.get("狀態")).strip()
            stt_display = "已存檔未提交" if stt_raw in ["已儲存", "草稿"] else stt_raw
            color = "blue" if stt_display == "已存檔未提交" else "orange" if "待" in stt_display else "green" if stt_display == "已核准" else "red" if stt_display == "已駁回" else "gray"
            stt_col.markdown(f":{color}[**{stt_display}**]")
            
            with btn_col:
                b1, b2, b3, b4, b5, b6 = st.columns(6)
                app_name = safe_str(r.get("申請人")); proxy_name = safe_str(r.get("代申請人"))
                is_own = (curr_name in app_name) or (curr_name in proxy_name) or (curr_name == "Anita")
                
                can_edit = (stt_raw in ["已儲存", "草稿", "已駁回", "已存檔未提交"]) and is_own and is_active
                
                if b1.button("提交", key=f"s{i}", disabled=not can_edit):
                    st.session_state.req_edit_id = None
                    st.session_state.req_uploader_key += 1
                    
                    if submit_request(r["單號"]):
                        st.toast(f"🚀 單據 {r['單號']} 已成功提交！", icon="✅")
                    else:
                        st.info("單據狀態或權限已變更，未重新提交。")
                    st.rerun()
                    
                if b2.button("預覽", key=f"v{i}"): 
                    if st.session_state.req_view_id == r["單號"]: st.session_state.req_view_id = None
                    else: st.session_state.req_view_id = r["單號"]
                    st.rerun()
                
                if b3.button("列印", key=f"p{i}"): 
                    html_str = clean_for_js(render_html_with_attachments(r))
                    js_code = f"<script>var w=window.open('');w.document.write('{html_str}');w.document.close();setTimeout(function(){{w.print();w.close();}}, 1000);</script>"
                    st.components.v1.html(js_code, height=0)
                    
                if b4.button("修改", key=f"e{i}", disabled=not can_edit): 
                    st.session_state.req_edit_id = r["單號"]
                    st.session_state.req_uploader_key += 1
                    st.rerun()
                if can_edit:
                    with b5.popover("刪除"):
                        reason = st.text_input("刪除原因", key=f"d_res_{i}")
                        if st.button("確認", key=f"d{i}"):
                            if reason: 
                                st.session_state.req_edit_id = None
                                st.session_state.req_uploader_key += 1
                                
                                fresh_db = load_data(); fresh_db.loc[fresh_db["單號"]==r["單號"], ["狀態", "刪除人", "刪除時間", "刪除原因"]] = ["已刪除", curr_name, get_taiwan_time(), reason]; save_data(fresh_db); 
                                st.toast(f"🗑️ 單據 {r['單號']} 已成功刪除。", icon="✅")
                                st.rerun()
                            else: st.error("請輸入原因")
                else: b5.button("刪除", disabled=True, key=f"fake_d_{i}")
                render_upload_popover(b6, r, f"up{i}")

            if st.session_state.req_view_id == r["單號"]:
                render_inline_preview(r, f"in_trk_{r['單號']}_{i}")

    elif menu == "2. 專案執行長簽核":
        st.subheader("👨‍💼 專案執行長簽核管理")
        f_db = load_data(); req_db = f_db[f_db["類型"]=="請款單"]
        t1, t2 = st.tabs(["⏳ 待簽核清單", "📜 歷史紀錄 (已核准/已駁回)"])
        with t1:
            pending = req_db[req_db["狀態"].isin(["待簽核", "待初審"])]
            if not is_admin: pending = pending[pending["專案負責人"] == curr_name]
            pending = pending.sort_values(by="單號", ascending=False).reset_index(drop=True)
            render_signing_table(pending, "EXE")
        with t2:
            history_exe = req_db[req_db["狀態"].isin(["已核准", "已駁回", "待複審"])]
            if not is_admin: history_exe = history_exe[(history_exe["初審人"] == curr_name) | (history_exe["專案負責人"] == curr_name) | (history_exe["申請人"] == curr_name) | (history_exe["代申請人"] == curr_name)]
            history_exe = history_exe.sort_values(by="單號", ascending=False).reset_index(drop=True)
            render_signing_table(history_exe, "EXE", is_history=True)

    elif menu == "3. 財務長簽核":
        st.subheader("💰 財務長簽核管理")
        f_db = load_data(); req_db = f_db[f_db["類型"]=="請款單"]
        t1, t2 = st.tabs(["⏳ 待簽核清單", "📜 歷史紀錄 (已核准/已駁回)"])
        
        is_cfo_role = (curr_name == CFO_NAME) or is_admin
        
        with t1:
            pending = req_db[req_db["狀態"] == "待複審"]
            if not is_cfo_role:
                pending = pending[(pending["申請人"] == curr_name) | (pending["代申請人"] == curr_name) | (pending["專案負責人"] == curr_name)]
                if not pending.empty:
                    pending = pending.sort_values(by="單號", ascending=False).reset_index(drop=True)
                    render_signing_table(pending, "CFO", is_history=True)
                else:
                    st.info("目前無相關紀錄")
            else:
                if not pending.empty:
                    pending = pending.sort_values(by="單號", ascending=False).reset_index(drop=True)
                    render_signing_table(pending, "CFO", is_history=False)
                else:
                    st.info("目前無待簽核單據")
        with t2:
            history_cfo = req_db[req_db["狀態"].isin(["已核准", "已駁回"])]
            if not is_cfo_role: 
                history_cfo = history_cfo[(history_cfo["申請人"] == curr_name) | (history_cfo["代申請人"] == curr_name) | (history_cfo["專案負責人"] == curr_name) | (history_cfo["初審人"] == curr_name)]
            
            if not history_cfo.empty:
                history_cfo = history_cfo.sort_values(by="單號", ascending=False).reset_index(drop=True)
                render_signing_table(history_cfo, "CFO", is_history=True)
            else:
                st.info("目前無相關紀錄")

    elif menu == "4. 表單狀態總覽":
        st.subheader("📊 表單狀態總覽")
        f_db = load_data(); my_db = f_db[f_db["類型"]=="請款單"]
        if not is_admin: my_db = my_db[(my_db["申請人"] == curr_name) | (my_db["專案負責人"] == curr_name)]
        my_db = my_db.sort_values(by="單號", ascending=False).reset_index(drop=True)
        st.dataframe(my_db[["單號", "專案名稱", "請款廠商", "總金額", "申請人", "狀態", "付款方式", "匯款狀態", "匯款日期"]], hide_index=True)

    elif menu == "5. 產出本期支出報表":
        st.subheader("📊 產出本期支出報表")
        st.info("💡 勾選清單中您預計於「本期」支付的單據，系統將自動套用您的 Excel 範本。")
        
        # 定義：防呆寫入 Excel 函數 (極致穿透合併儲存格)
        def safe_write_and_style(ws_obj, r_idx, c_idx, val=None, border=None, alignment=None):
            try:
                cell_obj = ws_obj.cell(row=r_idx, column=c_idx)
                
                if type(cell_obj).__name__ == 'MergedCell':
                    for m_range in ws_obj.merged_cells.ranges:
                        if cell_obj.coordinate in m_range:
                            tl_cell = ws_obj.cell(row=m_range.min_row, column=m_range.min_col)
                            if type(tl_cell).__name__ != 'MergedCell':
                                cell_obj = tl_cell
                            break
                            
                if type(cell_obj).__name__ == 'MergedCell':
                    found = False
                    for sr in range(r_idx, max(0, r_idx - 5), -1):
                        for sc in range(c_idx, max(0, c_idx - 5), -1):
                            tc = ws_obj.cell(row=sr, column=sc)
                            if type(tc).__name__ != 'MergedCell':
                                cell_obj = tc
                                found = True
                                break
                        if found: break

                if type(cell_obj).__name__ != 'MergedCell':
                    if val is not None: cell_obj.value = val
                    if border is not None: cell_obj.border = border
                    if alignment is not None: cell_obj.alignment = alignment
            except Exception:
                pass

        f_db = load_data()
        req_db = f_db[f_db["類型"] == "請款單"]
        
        valid_states = ["待初審", "待複審", "已核准"]
        report_df = req_db[req_db["狀態"].isin(valid_states)].copy()
        
        if report_df.empty:
            st.warning("目前沒有符合條件的請款單。")
        else:
            report_df = report_df.sort_values(by="單號", ascending=False).reset_index(drop=True)
            report_df.insert(0, "勾選加入報表", False)
            
            show_cols = ["勾選加入報表", "單號", "專案名稱", "請款廠商", "總金額", "申請人", "狀態", "付款方式"]
            edited_df = st.data_editor(
                report_df[show_cols],
                hide_index=True,
                use_container_width=True,
                disabled=["單號", "專案名稱", "請款廠商", "總金額", "申請人", "狀態", "付款方式"]
            )
            
            selected_rows = edited_df[edited_df["勾選加入報表"] == True]
            
            st.markdown("### ⚙️ 報表參數設定")
            c1, c2, c3, c4 = st.columns(4)
            tw_year = datetime.date.today().year - 1911
            report_title = c1.text_input("報表標題", value=f"{tw_year}.{datetime.date.today().month:02d}支出單-專案費用")
            pay_date = c2.text_input("預計匯款/取款日", value=f"{tw_year}.{datetime.date.today().month:02d}.{datetime.date.today().day:02d}")
            form_id = c3.text_input("報表單號", value=f"時支{tw_year}{datetime.date.today().month:02d}{datetime.date.today().day:02d}002")
            balance_before = c4.number_input("存摺預計餘額(扣掉固定費用)", value=0, step=1000)
            
            if st.button("🚀 產生 Excel 支出報表"):
                if selected_rows.empty:
                    st.error("請至少勾選一筆單據！")
                else:
                    possible_templates = [f for f in os.listdir(B_DIR) if "支出表" in f and f.endswith(".xlsx")]
                    
                    if not possible_templates:
                        st.error("找不到範本檔案！請確認您的 GitHub 主目錄中是否有包含「支出表」字眼且副檔名為 `.xlsx` 的檔案。")
                    else:
                        TEMPLATE_FILE = os.path.join(B_DIR, possible_templates[0])
                        try:
                            import openpyxl
                            from openpyxl.styles import Border, Side, Alignment
                            
                            wb = openpyxl.load_workbook(TEMPLATE_FILE)
                            ws = wb.active
                            
                            safe_write_and_style(ws, 1, 1, f"時研國際設計股份有限公司\n{report_title}")
                            safe_write_and_style(ws, 2, 4, pay_date)
                            safe_write_and_style(ws, 2, 9, form_id)
                            
                            summary_start_row = 4
                            for r in range(4, 200):
                                try:
                                    val = str(ws.cell(row=r, column=1).value or "").replace(" ", "")
                                    if "匯款(含手續費)" in val:
                                        summary_start_row = r
                                        break
                                except:
                                    pass
                                    
                            available_rows = summary_start_row - 4
                            num_items = len(selected_rows)
                            
                            if num_items > available_rows and available_rows > 0:
                                ws.insert_rows(summary_start_row, amount=(num_items - available_rows))
                                summary_start_row += (num_items - available_rows)
                                
                            current_row = 4
                            sum_transfer = 0.0
                            sum_cash = 0.0
                            
                            thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
                            
                            for idx, row_id in enumerate(selected_rows["單號"], 1):
                                r = req_db[req_db["單號"] == row_id].iloc[0]
                                date_str = str(r.get("日期", ""))
                                proj = str(r.get("專案名稱", ""))
                                vendor = str(r.get("請款廠商", ""))
                                
                                desc_raw = str(r.get("請款說明", ""))
                                jd = parse_req_json(desc_raw)
                                reason = jd.get("desc", desc_raw).replace("\n", " ")
                                
                                amt = float(clean_amount(r.get("總金額", 0)))
                                pay_method_raw = str(r.get("付款方式", ""))
                                
                                if "匯款" in pay_method_raw:
                                    pay_method = "匯款"
                                    fee = float(jd.get("fee", 15.0 if "扣" in pay_method_raw else 0.0))
                                elif "現金" in pay_method_raw or "零用金" in pay_method_raw:
                                    pay_method = "現金"
                                    fee = 0.0
                                else:
                                    pay_method = pay_method_raw
                                    fee = 0.0
                                    
                                total = amt + fee
                                if pay_method == "匯款": sum_transfer += total
                                else: sum_cash += total
                                
                                row_data = [idx, date_str, proj, vendor, reason, amt, fee if fee else "", total, pay_method, r["單號"]]
                                for col_idx, val in enumerate(row_data, 1):
                                    safe_write_and_style(ws, current_row, col_idx, val, thin_border, Alignment(wrap_text=True, vertical='center'))
                                
                                current_row += 1
                                
                            sum_all = sum_transfer + sum_cash
                            balance_after = float(balance_before) - sum_transfer if balance_before else 0.0
                            
                            def get_cell_text(ws_obj, r_idx, c_idx):
                                try:
                                    cell_obj = ws_obj.cell(row=r_idx, column=c_idx)
                                    if type(cell_obj).__name__ == 'MergedCell':
                                        for m_range in ws_obj.merged_cells.ranges:
                                            if cell_obj.coordinate in m_range:
                                                tl_cell = ws_obj.cell(row=m_range.min_row, column=m_range.min_col)
                                                return str(tl_cell.value or "").replace(" ", "")
                                    return str(cell_obj.value or "").replace(" ", "")
                                except: return ""

                            for r in range(summary_start_row, summary_start_row + 30):
                                row_text = ""
                                for c in range(1, 8):
                                    row_text += get_cell_text(ws, r, c)
                                        
                                if "匯款(含手續費)" in row_text:
                                    safe_write_and_style(ws, r, 8, sum_transfer)
                                elif row_text.startswith("支票") and "小計" in row_text:
                                    safe_write_and_style(ws, r, 8, 0.0)
                                elif row_text.startswith("現金") and "小計" in row_text:
                                    safe_write_and_style(ws, r, 8, sum_cash)
                                elif "合計(匯款+現金)" in row_text:
                                    safe_write_and_style(ws, r, 8, sum_all)
                                elif "扣掉固定費用" in row_text:
                                    safe_write_and_style(ws, r, 8, float(balance_before))
                                elif "扣掉此次" in row_text:
                                    safe_write_and_style(ws, r, 8, balance_after)
                                    
                            output = io.BytesIO()
                            wb.save(output)
                            xlsx_data = output.getvalue()
                            
                            st.session_state.temp_xlsx_data = xlsx_data
                            st.session_state.temp_xlsx_name = f"支出報表_{pay_date}.xlsx"
                            st.session_state.temp_xlsx_selected = selected_rows["單號"].tolist()
                            st.success("🎉 Excel 報表產生成功！請點擊下方按鈕下載或標記為已匯款。")
                            
                        except Exception as e:
                            st.error(f"產生 Excel 發生錯誤：{e}")
            
            if st.session_state.get('temp_xlsx_data'):
                col_dl, col_mark = st.columns(2)
                col_dl.download_button(
                    label="📥 下載 Excel 報表", 
                    data=st.session_state.temp_xlsx_data, 
                    file_name=st.session_state.temp_xlsx_name, 
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
                if col_mark.button("🚀 將上述單據標記為「已匯款」"):
                    f_db = load_data()
                    today_str = str(datetime.date.today())
                    for sel_id in st.session_state.temp_xlsx_selected:
                        idx = f_db[f_db["單號"]==sel_id].index[0]
                        f_db.loc[idx, ["匯款狀態", "匯款日期"]] = ["已匯款", today_str]
                    save_data(f_db)
                    st.session_state.temp_xlsx_data = None 
                    st.success("✅ 已成功標記為「已匯款」！")
                    time.sleep(1.5)
                    st.rerun()

    elif menu == "6. 請款狀態/系統設定":
        st.subheader("⚙️ 請款狀態 / 系統設定")
        if is_admin:
            with st.expander("🐙 4. GitHub 自動備份同步設定", expanded=True):
                st.write("設定完成後，每次存檔都會自動覆蓋 GitHub 上的 CSV 檔！(永不遺失)")
                g_token, g_repo, g_branch, g_source = get_github_config()
                st.caption(f"GitHub credential source: {g_source}. Leave the token unchanged if it is already configured.")
                
                i_token = st.text_input("GitHub Token（要更換才輸入）", value="", type="password", placeholder="已設定則留白")
                i_repo = st.text_input("GitHub 倉庫名稱 (格式: 帳號/倉庫名，例如 anitalin/timelab-ops)", value=g_repo)
                c_btn1, c_btn2 = st.columns([1, 1])
                if c_btn1.button("💾 測試連線並儲存設定"):
                    clean_token = "".join(c for c in i_token if c.isascii()).strip() or g_token
                    clean_repo = "".join(c for c in i_repo if c.isascii()).strip()
                    if not clean_token or not clean_repo: st.error("❌ 請輸入有效的 Token 與倉庫名稱。")
                    else:
                        encoded_token = base64.b64encode(clean_token.encode()).decode()
                        with open(G_FILE, "w", encoding="utf-8") as f: f.write(f"{encoded_token}\n{clean_repo}\n{g_branch or DEFAULT_GITHUB_BRANCH}")
                        try:
                            url = f"https://api.github.com/repos/{clean_repo}"; headers = {"Authorization": f"token {clean_token}"}
                            res = requests.get(url, headers=headers, timeout=5)
                            if res.status_code == 200:
                                st.success("🎉 連線測試成功！自動備份引擎已正式啟動。"); sync_to_github(G_FILE); time.sleep(2); st.rerun()
                            else: st.error(f"❌ 連線被 GitHub 拒絕 (錯誤碼 {res.status_code})。請確認倉庫名稱是否有錯字，或 Token 是否有勾選 'repo' 權限。")
                        except Exception as e: st.error(f"❌ 網路連線異常：{e}")
                st.markdown("---"); st.write("💡 **如果您的舊單據或人員密碼還沒上傳到 GitHub，請點擊下方按鈕強制備份：**")
                if c_btn2.button("🚀 一鍵強制同步所有資料至 GitHub"):
                    with st.spinner("正在合併 GitHub 歷史資料與本機最新資料，請稍候..."):
                        results = sync_all_data_to_github()
                    failures = [f"{name}: {msg}" for name, ok, msg in results if not ok]
                    if failures:
                        st.error("❌ 同步未完成，為避免覆蓋資料已停止：\n\n" + "\n".join(failures))
                    else:
                        st.success("✅ 表單、人員、專案與廠商資料已合併並同步至 GitHub；憑證檔案不會上傳。")
                        time.sleep(1)
                        st.rerun()

            with st.expander("🧰 3. 專案與廠商資料庫 (備份、還原與重建)", expanded=False):
                st.write("💡 **資料不見了怎麼辦？** 如果雲端重啟導致您之前建檔的廠商與專案消失，只要點擊下方按鈕，系統就會自動去「歷史表單 (database.csv)」裡面，把您曾經打過的專案跟廠商全部抓出來重建！")
                if st.button("🪄 一鍵從歷史單據找回/重建專案與廠商"):
                    with st.spinner("正在從歷史單據中打撈資料..."):
                        f_db = load_data()
                        if not f_db.empty:
                            p_data = f_db[["專案負責人", "專案名稱", "專案編號"]].drop_duplicates().dropna()
                            p_data = p_data[(p_data["專案名稱"] != "") & (p_data["專案編號"] != "")].rename(columns={"專案負責人": "負責執行長"})
                            save_projects(pd.concat([load_projects(), p_data]).drop_duplicates(subset=["專案名稱"]).reset_index(drop=True))
                            v_data = f_db[["請款廠商", "匯款帳戶"]].drop_duplicates().dropna()
                            v_data = v_data[(v_data["請款廠商"] != "")]
                            save_vendors(pd.concat([load_vendors(), v_data]).drop_duplicates(subset=["請款廠商"]).reset_index(drop=True))
                            st.success("✅ 太棒了！已成功從歷史單據中找回您的專案與廠商名單，並自動備份到 GitHub！"); time.sleep(2); st.rerun()
                        else: st.warning("⚠️ 目前歷史單據沒有資料，無法打撈。")

            st.error("⚠️ **雲端暫存機制提醒：** 免費雲端主機重啟會清空資料。有設定 GitHub 自動備份則無須擔心！")
            with st.expander("💾 1. 表單資料庫備份與還原", expanded=True):
                col_down, col_up = st.columns(2)
                with col_down:
                    st.write("⬇️ **步驟一：下載最新表單資料庫**")
                    if os.path.exists(D_FILE):
                        with open(D_FILE, "rb") as f: st.download_button("下載表單備份檔", f, file_name=f"時研系統表單備份_{datetime.date.today()}.csv", mime="text/csv")
                with col_up:
                    st.write("⬆️ **步驟二：還原表單資料庫**")
                    up_db = st.file_uploader("上傳表單 CSV 檔", type=["csv"], key="up_db", label_visibility="collapsed")
                    if up_db and st.button("確認還原表單"):
                        with open(D_FILE, "wb") as f: f.write(up_db.getbuffer())
                        st.success("表單資料庫已還原！"); time.sleep(1); st.rerun()
                    
            with st.expander("👥 2. 人員與大頭貼資料備份與還原"):
                col_down2, col_up2 = st.columns(2)
                with col_down2:
                    st.write("⬇️ **步驟一：下載最新人員資料 (含大頭貼與LINE ID)**")
                    if os.path.exists(S_FILE):
                        with open(S_FILE, "rb") as f: st.download_button("下載人員備份檔", f, file_name=f"時研系统人員備份_{datetime.date.today()}.csv", mime="text/csv")
                with col_up2:
                    st.write("⬆️ **步驟二：還原人員資料**")
                    uploaded_staff = st.file_uploader("上傳人員 CSV 檔", type=["csv"], key="up_staff", label_visibility="collapsed")
                    if uploaded_staff and st.button("確認還原人員資料"):
                        with open(S_FILE, "wb") as f: f.write(uploaded_staff.getbuffer())
                        st.session_state.staff_df = load_staff(); st.success("人員資料已還原！"); time.sleep(1); st.rerun()

            with st.expander("🔔 3. LINE 官方帳號推播設定 (全域 Token & 行政副本 ID)", expanded=True):
                st.write("請填寫從 LINE Developers 取得的兩組關鍵代碼：")
                ct, cu = get_line_credentials()
                st.caption("目前 LINE 推播：已啟用" if ct else "目前 LINE 推播：已停用")
                st.caption("Token 留白或只有空白並儲存＝停用推播；重新填入 Token 並儲存才啟用。設定不會發送測試訊息。")
                nt = st.text_input("Channel Access Token (長字串)", value=ct, type="password")
                nu = st.text_input("行政專屬 User ID (U開頭，用來接收所有副本)", value=cu)
                if st.button("💾 儲存 LINE 設定"):
                    enabled = save_line_credentials(nt, nu)
                    st.success("LINE 推播已啟用。" if enabled else "LINE 推播已停用，空白設定不會發送訊息。")
                    time.sleep(1); st.rerun()
            st.divider()

        st.subheader("💰 財務匯款註記")
        f_db = load_data(); df_pay = f_db[f_db["類型"]=="請款單"].copy()
        if not is_admin and curr_name != CFO_NAME: df_pay = df_pay[(df_pay["申請人"] == curr_name) | (df_pay["專案負責人"] == curr_name)]
        
        df_pay = df_pay.sort_values(by="單號", ascending=False).reset_index(drop=True)
        
        if not df_pay.empty:
            df_pay["匯款日期"] = pd.to_datetime(df_pay["匯款日期"], errors='coerce').dt.date
            if is_admin:
                ed = st.data_editor(df_pay[["單號", "專案名稱", "請款廠商", "總金額", "匯款狀態", "匯款日期"]], hide_index=True, column_config={"匯款狀態": st.column_config.SelectboxColumn("匯款狀態", options=["尚未匯款", "已匯款"]), "匯款日期": st.column_config.DateColumn("匯款日期", format="YYYY-MM-DD")})
                if st.button("💾 儲存匯款資訊"):
                    for _, row in ed.iterrows(): f_db.loc[f_db["單號"]==row["單號"], ["匯款狀態", "匯款日期"]] = [row["匯款狀態"], str(row["匯款日期"]) if pd.notna(row["匯款日期"]) else ""]
                    save_data(f_db); st.success("已更新"); st.rerun()
            else: st.dataframe(df_pay[["單號", "專案名稱", "請款廠商", "總金額", "匯款狀態", "匯款日期"]], hide_index=True)

    elif menu == "7. 專案 / 廠商資料庫":
        st.subheader("🗂️ 專案 / 廠商資料庫管理")
        st.info("💡 提示：您可以直接在表格中點擊欄位進行修改。若要刪除項目，請勾選該列最左側的方塊，然後點擊表格右上角的「垃圾桶」圖示，最後按下「儲存變更」。")
        
        t1, t2 = st.tabs(["📂 專案資料庫", "🏢 廠商資料庫"])
        
        with t1:
            p_db = load_projects()
            edited_p_db = st.data_editor(
                p_db, 
                num_rows="dynamic", 
                use_container_width=True,
                key="p_db_editor"
            )
            if st.button("💾 儲存專案變更", key="save_p_btn"):
                save_projects(edited_p_db)
                st.success("✅ 專案資料庫已更新！")
                time.sleep(1)
                st.rerun()
                
        with t2:
            v_db = load_vendors()
            edited_v_db = st.data_editor(
                v_db, 
                num_rows="dynamic", 
                use_container_width=True,
                key="v_db_editor"
            )
            if st.button("💾 儲存廠商變更", key="save_v_btn"):
                save_vendors(edited_v_db)
                st.success("✅ 廠商資料庫已更新！")
                time.sleep(1)
                st.rerun()

    elif menu == "8. 表單資料庫":
        if not is_admin and curr_name != CFO_NAME:
            st.error("沒有清理表單資料庫的權限。")
            st.stop()
        st.subheader("🧹 8. 表單資料庫清理 (僅限管理員)")
        st.info("只可清理「已核准、已駁回、已刪除」的單據。勾選後需按下方按鈕；請先下載備份，清理會移除目前資料庫中的單據與內嵌附件。")
        cleanup_notice = st.session_state.pop(f"_cleanup_notice:{D_FILE}", None)
        if cleanup_notice:
            st.success(cleanup_notice)
        f_db = load_data()
        cleanup_db = f_db[f_db["狀態"].isin(CLEANUP_STATES)].copy()
        if cleanup_db.empty:
            st.success("目前沒有可永久清理的單據。")
        else:
            cleanup_db.insert(0, "勾選刪除", False)
            edited_clean = st.data_editor(
                cleanup_db[["勾選刪除", "單號", "專案名稱", "請款廠商", "總金額", "狀態", "申請人", "提交時間"]],
                hide_index=True,
                use_container_width=True,
                disabled=["單號", "專案名稱", "請款廠商", "總金額", "狀態", "申請人", "提交時間"],
                key=f"db_clean_editor:{D_FILE}:{st.session_state.get(f'_github_reconciled_v2:{os.path.abspath(D_FILE)}')}"
            )
            if st.button("🔥 執行永久刪除已勾選的單據"):
                selected = edited_clean.loc[edited_clean["勾選刪除"]]
                if not selected.empty:
                    purge = dict(zip(request_ids(selected), selected["狀態"]))
                    try:
                        _save_local_and_cloud(f_db, D_FILE, "表單清理", purge=purge)
                    except Exception as exc:
                        st.error(f"尚未確認清理成功：{exc}")
                        st.stop()
                    st.session_state[f"_cleanup_notice:{D_FILE}"] = f"✅ 已確認 {len(purge)} 筆單據從目前資料庫移除。"
                    st.rerun()
                else:
                    st.error("請先勾選要永久刪除的單據！")

    if st.session_state.get('req_print_id'):
        r_df = load_data()
        r_df = r_df[r_df["單號"]==st.session_state.req_print_id]
        if not r_df.empty:
            r = r_df.iloc[0]
            html_str = clean_for_js(render_html_with_attachments(r))
            js_code = f"<script>var w=window.open('');w.document.write('{html_str}');w.document.close();setTimeout(function(){{w.print();w.close();}}, 1000);</script>"
            st.components.v1.html(js_code, height=0)
        st.session_state.req_print_id = None
