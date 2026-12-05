# 變體版本同步表（VARIANT_SYNC）

本變體（`cdx-DIRECTOR-WORKER` `4.0.0+cdx.15`）跟隨基板 `4.0.0`（公開發版 commit `a046408`，即標籤 `v4.0.0`；內容和凍結 commit `80942a9` 逐檔相同，tree 都是 `0f9a0ae`）。基板重新凍結後，合併時一併更新 `BASE_COMMIT`。

檢查（不寫檔、不花額度）：

```text
python -I -X utf8 tools/base_sync_check.py --sync --latest <最新基板版號，或最新基板的資料夾> --strict
```

下面三行由工具讀，格式照抄，只改值：

```text
BASE_VERSION = 4.0.0        # 跟的基板版本，要和 BASE_VERSION 檔一樣
BASE_COMMIT = a046408       # 合併進來的基板 commit（7～40 位 hex）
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
| `VERSION` | 變體版號 `4.0.0+cdx.15`，接續 `4.0.0+cdx.14`（基板版號在 `BASE_VERSION`） |

## 從別的變體借的做法

寫在 `README.md` 的〈跨變體借用〉表，這裡不重寫。對齊新基板時順便看那張表：借來的做法如果基板已經有了，改用基板版。
