# 變體版本同步表（VARIANT_SYNC）

本變體（`cdx-DIRECTOR-WORKER` `4.0.1+cdx.16`）跟隨基板 `4.0.1`＋5.0.0 第 1 批整合（基板整合分支 `v410-c1int` 的 commit `6d4730d`；5.0.0 發版時改成發版 commit）。基板重新凍結後，合併時一併更新 `BASE_COMMIT`。

檢查（不寫檔、不花額度）：

```text
python -I -X utf8 tools/base_sync_check.py --sync --latest <最新基板版號，或最新基板的資料夾> --strict
```

下面三行由工具讀，格式照抄，只改值：

```text
BASE_VERSION = 4.0.1        # 跟的基板版本，要和 BASE_VERSION 檔一樣
BASE_COMMIT = 6d4730d       # 合併進來的基板 commit（7～40 位 hex）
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
| `VERSION` | 變體版號 `4.0.1+cdx.16`，接續 `4.0.0+cdx.15`（基板版號在 `BASE_VERSION`） |
| `tools/REGRESSIONS.json` | 基板登記表加上本變體 `layer: cdx` 的測試；基板那些項目不改 |

## 從別的變體借的做法

寫在 `README.md` 的〈跨變體借用〉段，這裡不重寫。對齊新基板時順便看那一段：借來的做法如果基板已經有了，改用基板版。
