# 變體版本同步表（VARIANT_SYNC）

本變體（`cdx-DIRECTOR-WORKER` `6.1.0+cdx.21`）跟隨基板 `6.1.0`（commit `711f1ac`，還沒發版）。合入新的基板凍結版時，`BASE_COMMIT` 和〈覆寫〉表一起改。

檢查（不寫檔、不花額度）：

```text
python -I -X utf8 tools/base_sync_check.py --sync --latest <最新基板版號，或最新基板的資料夾> --strict
```

下面三行由工具讀，格式照抄，只改值：

```text
BASE_VERSION = 6.1.0        # 跟的基板版本，要和 BASE_VERSION 檔一樣
BASE_COMMIT = 711f1ac       # 合併進來的基板 commit（7～40 位 hex）
<!-- 6.1.0：BASE_COMMIT 是合併時的基板 6.1.0 提交；基板發版前再有提交時，合進來後一起改。 -->
MAX_BEHIND_MINOR = 1        # 最新基板多出幾個 MINOR 還算可以；超過就 WARN
```

## 差幾版

不手寫，由工具每次現算 `LAG major_behind=… minor_behind=… patch_behind=…`。

## 覆寫

改過的基板檔，一檔一列，與 `adapters/codex/BASE_SYNC.json` 的 `overrides` 一致：

| 基板檔 | 為什麼要改 |
|---|---|
| `START.md` | 給 AI 讀的入口：第 1 節選版本和基板一字不差，第 2 節是 Codex 的讀法和安裝，檔案地圖多一列平台說明 |
| `CHANGELOG.md` | 變體自己的版本歷史（基板原檔存在 `CHANGELOG-upstream.md`） |
| `VERSION` | 變體版號 `6.1.0+cdx.21`，接續 `4.0.0+cdx.15`（基板版號在 `BASE_VERSION`） |
| `.gitleaksignore` | 多 8 行：cdx 提交 4658260、a4bc45f、23cc5c3 裡測試用的假值，掃整段歷史才看得到（一行認一個提交，這些提交只有 cdx 有） |

## 所屬系列

本變體＝基板 `6.1.0`（`711f1ac`）＋`adapters/codex/`。五個版本的網址和適合誰用見 `README.md`「選哪一個版本」，版號看各自的發行頁。

## 新增（只有這個變體有）

`AGENTS.md`、`adapters/codex/`（Hook、續接技能、Desktop 工作樹及原生盲審，用法見它的 `README.md`）。
`README_REPO.json` 寫這個平台自己的字，兩頁和圖由基板的樣板產生（`tools/readme_build.py --write`），不手改。

## 沿用上游（和基板逐位元組相同）

覆寫 4 檔（`CHANGELOG.md`、`VERSION`、`START.md`、`.gitleaksignore`）；其餘全部沿用，以 `tools/base_sync_check.py` 核對；cdx 層測試登記在 `adapters/codex/REGRESSIONS.json`，`tools/REGRESSIONS.json` 和基板相同。

## 拿掉（NOT_PORTED）

Claude Hook、私人頁面和模型指引：宿主不同，改用 Codex Hook、本機 Markdown 待決頁和聊天。

## 跨變體借用

無：已併進基板（`CHANGELOG-upstream.md` 3.0.0）。

## 版號規則

基板 `X.Y.Z`；變體 `X.Y.Z+cdx.N`，序號接續前一版，不歸 1；舊 `-` 版號仍有效。`BASE_VERSION` 記基板版號。
