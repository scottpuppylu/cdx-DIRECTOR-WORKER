# Codex 轉接工具

## 安裝

**Desktop 小白模式**在使用者交代導入後，由總監從規則包執行：

```text
python -I -B -X utf8 adapters/codex/cdxdw.py --repo PROJECT onboard --execute
```

如需預覽，總監省略 `--execute`。獲准導入後直接執行。工具裝好並驗證後回傳 `CDX_ONBOARD: READY gate=tools`，總監同一輪談需求或讀 `DIRECTOR/INDEX.md` 接手。使用者只需在聊天交代導入，不用操作信任介面或終端機。

舊專案重新用小白模式導入時，保留初衷、工單、待決和交接紀錄。代裝只更新工作檔，專案原有 Hook 登記保留。更新後的 cdxdw Hook 依小白安裝狀態直接返回，總監仍可用工具關卡續接。小白模式把續接技能裝在 `DIRECTOR/adapters/codex/skills/`。總監照專案規則讀 INDEX 和技能檔，初次導入可在工作區寫入沙箱完成。

**原生 Hook 選項** 由總監用 `install --mode general --execute` 安裝，保留既存專案的 Hook 選項，一般模式的新專案預設開啟。要明確啟用並等待信任，可用 `onboard --hooks on --execute`。這時才依 `REVIEW_REQUIRED` 確認。Desktop 用 **Review hooks**，CLI 用 `/hooks`。程序預設等候 120 秒，可設 `--wait` 為 0 到 300 秒。逾時回傳 `WAITING_FOR_TRUST` 和結束碼 3，總監可再用 `doctor --live` 核對。 [Codex Hooks 官方文件](https://learn.chatgpt.com/docs/hooks)

**核准與開工** PO 在聊天中確認初衷，總監保存原話與時間。小白模式由總監執行 `spec_gate.py approve` 存快照。Hook 啟用時由操作者執行此核准命令。只有在明確取得開工同意後才施工。直接寫產品前用 `spec-check`，開工單工作樹用 `prepare`，開工作者前用 `dispatch`。派工和開工作樹的工具各自查規格。

`VARIANT.json` 集中登記預設強度 `standard` 和規則來源 `AGENTS.md`。既有專案明寫的強度沿用。安裝時由基板跳過標成 Claude 選用的工具。既有工具由基板安裝器備份後再換版。

## 新增

| 功能 | 操作 | 判定 |
|---|---|---|
| 小白導入 | `cdxdw.py --repo PROJECT onboard --execute` | 代裝並驗證工具、規則與技能，同一輪接手 |
| 安裝檢查 | `cdxdw.py --repo PROJECT doctor` | 工具關卡模式只查安裝。啟用 Hook 時可加 `--live` 查信任 |
| 派工 | PO 確認後執行 `DIRECTOR/tools/spec_gate.py approve --brief DIRECTOR/BRIEF.md`，再用 `cdxdw.py --repo PROJECT prepare --order WO-001 --base HEAD` 及 `dispatch WO-001.md` | 開工作樹和印派工紀錄前都要查到核准快照，採工單已有的基板規則 |
| Desktop 接手 | 在 Desktop 先選隔離工作樹，原總監用共用 `handoff.py export`，接手用 `attach --worktree PATH --candidate FULL_SHA`，加 `--chat UUID` 可由宿主核對對話位置與閒置狀態 | 只登記同專案的乾淨工作樹，先驗交接清單與 SHA，再在 Desktop 開相同工作樹，貼 README 的接手句。工作樹沿用專案的 Hook 選項 |
| 原生盲審 | `native-review --base BASE_SHA --candidate FULL_SHA` 預覽，加 `--run` 才啟動，可用 `--model NAME` 選帳號支援的模型 | 在只含待審程式的獨立 Git 目錄，驗證連線隔離和 sandbox 讀寫，再交 Codex 原生 Review，收據給總監查閱 |
| 用量 | `usage EVENTS.jsonl --format exec`（可改 `app-server`） | 讀 Codex 的原生用量欄位，值不合法時用基板標記 partial |
| 產品資產 | `asset-check --candidate FULL_SHA --root ASSETS --asset FILE_IN_DELIVERY ASSET_NAME` | 用基板核對交付紀錄，再對照要上傳的成品大小與 SHA-256 |
| 發版檢查 | 在規則包 checkout 執行 `cdxdw.py release-check --base FROZEN_CHECKOUT --candidate FULL_SHA` | 核對基板同步、交付 SHA 及隱私掃描。系列 README 由基板檢查。發版由 PO 核准，流程使用基板鎖定的交付 SHA |

各例使用 `python -I -B -X utf8` 執行。安裝後除安裝與規則包發版檢查，其餘動作可由 `DIRECTOR/adapters/codex/cdxdw.py` 執行。交接前如有兩套工作目錄，請核對 Git 共用目錄及當前 SHA。跨獨立 clone 依基板的 `handoff.py verify` 搬移證據與 refs，再開同名工單續作。

R6 核准前可讀與研究，可經明確路徑在 `DIRECTOR/` 寫需求與進度。核准前，Hook 會對收到的產品寫入、開工作樹與派工呼叫查規格。核准後，命令攔截依指定規則，受保護路徑的檢查仍有效。其他 Git 操作由 `AGENTS.md` 與操作者把關。放行與拒絕結果用合成事件驗過。使用 Hook 路線時，先核對專案的信任狀態。Codex 宿主可能在 Hook 無法啟動或逾時時放行，見 [Codex Hooks](https://learn.chatgpt.com/docs/hooks)。受管派工、工作樹及發版檢查的工具本身取得失敗或缺失的結果時一律拒絕。

## 沿用上游

`spec_gate`、`worktree`、`gate_check`、`handoff`、`delivery`、`install`、`privacy_scan`、強度、用量數字與結束碼判定沿用共用工具。交付紀錄用 run 的實際候選 SHA、證據指紋，以及逐驗收條件、逐環境的判定。原生 Review 輸出請納入基板裁決流程。

`tools/base_sync_check.py --base PATH` 比對基板原文、覆寫的原始指紋以及新增檔的清單。更新基板時先合併，再逐項審閱覆寫，最後更新 `BASE_SYNC.json` 的提交與檔案指紋。原本 adapter 下的入口轉呼叫這支共用工具。

## 拿掉（NOT_PORTED）

| 做法 | 理由與替代 |
|---|---|
| Claude 的私有頁面、模型設定、Hook 安裝 | 在 Codex 用 `PO_PENDING.md`、聊天、Codex 專案 Hook 與原生 Review |
| cdx.10 的 C1／C2／C3／C4／C7 副本 | 核准、交付、匯出／驗證和工具安裝已由基板提供 |
| cdx.10 的 GitHub CI 綁定收據和多工單整合狀態機 | 基板將 C5／C6 延後。總監可先合併進隔離工作樹，照實際交付組合跑驗收 |
| cdx.10 的 GUI 自動搬移、私有 thread 續接和舊狀態遷移 | Desktop 選擇工作樹後按清單接手。現有資料先備份，手動挑選可核對的紀錄帶入 |
| cdx.10 專用 Compact、用量和發版入口 | 交接狀態用 RESUME_STATE；原生日誌用 `usage` 讀取與換算；發版走共用審查及隱私流程 |

Credits：DIRECTOR-WORK 系列、Claude 轉接層的覆寫清單，以及 Codex CLI 的 Hook、App Server 和 Review。
