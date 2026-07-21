# 搬機備份 — 新機還原步驟

這個資料夾裝的是**搬去 Mac mini 會弄丟的東西**。
`migrate_new_mac.sh` 是用 `git clone` 拉引擎的，clone 只拿得到已 commit 的內容，
所以工作區裡沒 commit 的改動必須靠這裡的 patch 帶過去。

**整個資料夾要 AirDrop 到新機**，跟 `羽球館CRM/`、`groupbuy_CRM/` 一起。

---

## lineCRM_catcher_WIP_86c2bff.patch

引擎 `lineCRM_catcher` 的未 commit 改動。**裡面混了兩批來源不同的東西**，還原後要分清楚：

| 檔案 | 改動 | 來源 | 內容 |
|---|---|---|---|
| `friend_listener.py` | +103 | 🟡 **別的 session，半成品** | OCR 降級守門（截圖過暗／有綠點但掃不出字，連 3 輪通知 admin）、Ollama 降級守門、1對1私訊靠視窗標題認發話人以支援接龍、`_backup_db_if_needed()` 自動備份 groupbuy.db 保留 30 天 |
| `friend_listener.py` | +6 / -5 | ✅ **已驗證** | `_DEFAULT_GREETINGS` 中性化——原本寫死咖啡話術，害羽球館 pack 會回「想來杯只屬於你的咖啡」 |
| `watchdog.py` | +181 / -23 | 🟡 **別的 session，半成品** | 擴成三項健康檢查：主loop存活 / Ollama服務 / 磁碟空間 |
| `migrate_new_mac.sh` | 小改 | ✅ 已驗證 | 手動清單補上 `groupbuy_CRM/` 和 `_搬機備份/`（原本會漏拷） |

> 兩個 🟡 的部分**沒跑過功能測試**，只確認語法過。✅ 的部分跑過回歸測試（見下）。

### ⚠️ patch 帶不到的檔案：test_engine_neutral.py

`git diff` **不包含未追蹤的新檔**，所以引擎中性檢查測試沒進 patch。
本資料夾裡有一份副本，還原時要手動放回去：

```bash
cp ~/Desktop/projects/code/_搬機備份/test_engine_neutral.py \
   ~/Desktop/projects/code/lineCRM_catcher/
```

- base commit：`86c2bff`（feat(engine): comms log 增記 reply_source + intent_id）
- 這個 base **已推上 GitHub**，所以新機 clone 後直接 checkout 得到

### 還原

```bash
cd ~/Desktop/projects/code/lineCRM_catcher
git checkout 86c2bff                      # 先回到 patch 的 base
git apply ~/Desktop/projects/code/_搬機備份/lineCRM_catcher_WIP_86c2bff.patch
git status                                # 應顯示 friend_listener.py / watchdog.py 已修改
```

若引擎後來又有新 commit、想套在新 base 上，改用三方合併：

```bash
git apply -3 ~/Desktop/projects/code/_搬機備份/lineCRM_catcher_WIP_86c2bff.patch
```

有衝突就手動解，或直接 `git checkout 86c2bff` 用原 base 看內容再自己搬。

### 注意

- 🟡 標記的是**半成品**，不是可上線的狀態。還原後先確認要不要繼續做完，別直接拿去跑正式監聽。
- `watchdog.py` 新版的告警走 `resolve_notify_targets_for(cfg, "tech")`，
  但 `羽球館CRM/config.json` **沒有 `tech_notify_targets` 這個 key**（groupbuy_CRM 有）。
  要用新 watchdog 的話羽球館這邊要補，否則告警可能發不出去。

### 驗證紀錄

**patch 本身**：沙盒實測乾淨 clone 到 `86c2bff` → `git apply` → 還原結果與舊機工作區
**逐位元組一致**（`diff` 無差異），`py_compile` 通過。

**中性化那筆改動**：
- 各 pack 實跑 `_polite_greetings()`：羽球館→中性文案（已修好）；光碼／brow／團購→各自 config，**未受影響**
- 羽球館 `test_rag_audit.py`：**121/121** 全過
- 引擎 `test_relationship_core.py`：**12 個失敗，與 HANDOFF 記錄的基準一致**，未新增
- `test_engine_neutral.py`：綠燈；且實測「故意加一條咖啡文案 → 退出碼 1 擋下」，確認 lint 真的會抓

---

## 其他搬機會漏的東西（不在這個資料夾，要另外拷）

| 項目 | 為什麼會漏 |
|---|---|
| `groupbuy_CRM/` 整包 | **沒有 GitHub remote**，且有一堆未 commit 的改動（`CLAUDE.md`、`member_insight.py`、`data/` 等）。原本的搬機腳本從頭到尾沒提過這個 pack |
| `羽球館CRM/` 整包 | 沒有 GitHub remote |
| `光碼CRM/members.db` | gitignore（含好友名單） |
| `*/data/*.db` | gitignore（會員快照、團購報名） |

`.venv/` **不要拷**——裡面是寫死的絕對路徑，搬過去會壞，新機用 `setup_venv.sh` 重建。
