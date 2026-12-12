# 變體版本同步表（VARIANT_SYNC）

本變體（`cdx-DIRECTOR-WORKER` `4.0.1+cdx.16`）跟隨基板 `4.0.1`＋5.0.0 第 3 批整合與第 4 批基板 C4B（基板整合分支 `v410-b3w` 的 commit `3adf6ab`；5.0.0 發版時改成發版 commit）。基板重新凍結後，合併時一併更新 `BASE_COMMIT`。

檢查（不寫檔、不花額度）：

```text
python -I -X utf8 tools/base_sync_check.py --sync --latest <最新基板版號，或最新基板的資料夾> --strict
```

下面三行由工具讀，格式照抄，只改值：

```text
BASE_VERSION = 4.0.1        # 跟的基板版本，要和 BASE_VERSION 檔一樣
BASE_COMMIT = 3adf6ab8606ad38dde23b968f450012afd898fba       # 合併進來的基板 commit（7～40 位 hex）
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

## 從別的變體借的做法

寫在 `README.md` 的〈跨變體借用〉段，這裡不重寫。對齊新基板時順便看那一段：借來的做法如果基板已經有了，改用基板版。
