# 變體版本同步表（VARIANT_SYNC）

本變體（`cdx-DIRECTOR-WORKER` `5.0.2+cdx.19`）跟隨基板 `5.0.2`（公開發版標籤 `v5.0.2`，commit `ad8ebdd`）。合入新的基板凍結版時，`BASE_COMMIT` 和〈覆寫〉表一起改。

檢查（不寫檔、不花額度）：

```text
python -I -X utf8 tools/base_sync_check.py --sync --latest <最新基板版號，或最新基板的資料夾> --strict
```

下面三行由工具讀，格式照抄，只改值：

```text
BASE_VERSION = 5.0.2        # 跟的基板版本，要和 BASE_VERSION 檔一樣
BASE_COMMIT = ad8ebdd       # 合併進來的基板 commit（7～40 位 hex）
<!-- 5.0.2：BASE_COMMIT 是基板 5.0.2 的發版提交（標籤 v5.0.2）。 -->
MAX_BEHIND_MINOR = 1        # 最新基板多出幾個 MINOR 還算可以；超過就 WARN
```

## 差幾版

不手寫，由工具每次現算 `LAG major_behind=… minor_behind=… patch_behind=…`。

## 覆寫

改過的基板檔，一檔一列，與 `adapters/codex/BASE_SYNC.json` 的 `overrides` 一致：

| 基板檔 | 為什麼要改 |
|---|---|
| `README.md` | Codex 變體說明頁：啟動、安裝、系列表和平台選擇 |
| `CHANGELOG.md` | 變體自己的版本歷史（基板原檔存在 `CHANGELOG-upstream.md`） |
| `VERSION` | 變體版號 `5.0.2+cdx.19`，接續 `4.0.0+cdx.15`（基板版號在 `BASE_VERSION`） |

## 從別的變體借的做法

寫在 `README.md` 的〈跨變體借用〉段，這裡不重寫。對齊新基板時順便看那一段：借來的做法如果基板已經有了，改用基板版。
