# Codex 轉接工具

## 安裝

**Desktop 小白模式**在使用者交代導入後，由總監從規則包執行，使用者不必開終端機或點選：

```text
python -I -B -X utf8 adapters/codex/cdxdw.py --repo PROJECT onboard --execute
```

如需預覽，省略 `--execute`。預設代裝專案 Hook，接著經 Codex App Server 自動信任：只挑本專案 `.codex/hooks.json` 裡本套件自己裝、定義和套件一致、狀態是 `untrusted` 的 Hook。寫入前先把使用者層 `config.toml` 備份成同資料夾的 `config.toml.cdxdw-trust-<時間>.bak`，再寫 `hooks.state` 的 `trusted_hash`，然後開新的 App Server 確認已信任，印 `CDX_HOOK_TRUST: TRUSTED n=<數量> backup=<路徑>`（不用寫時是 `n=0 backup=none`）。使用者自己的、外掛的、`modified` 的 Hook 一律不動，逐筆印 `CDX_HOOK_TRUST: UNTOUCHED`。啟動提示詞裡「同意代理信任本套件自己安裝的 Hook（只限這些，寫前先備份設定）」就是使用者的同意，不再另外問。

自動信任不成時（App Server 起不來、這版 Codex 不支援、寫入被拒、本套件的 Hook 是 `modified`、專案資料夾還沒在 Codex 設為信任所以沒載入專案 Hook），印 `CDX_HOOK_TRUST: FAILED reason=…`，自動改走工具關卡（同 `--hooks off`），看到 `CDX_ONBOARD: READY gate=tools` 就讀 INDEX 接手，不叫使用者去點。專案資料夾的信任不在這句同意內，所以不代設。明確加 `--no-auto-trust` 時不寫信任設定：查到本套件的 Hook 未受信任，就印 `CDX_HOOK_TRUST: FALLBACK hooks=off`，同樣改走工具關卡並印 `CDX_ONBOARD: READY gate=tools`，不叫使用者去確認 Hook。`--wait N` 讓總監在 N 秒內自動重查，預設 0。要直接用 3.0 的零點擊入口，用 `onboard --hooks off --execute`。 [Codex Hooks](https://learn.chatgpt.com/docs/hooks)

舊專案保留初衷、工單、待決、交接紀錄和已設定的語言。除上述 Hook 信任外，更新使用者層級前須另問使用者，預設不裝。Codex 的專案登記綁定這個 checkout 和 DIRECTOR，未提供可安全套用到所有專案的使用者層安裝器。只用工具的路徑保留舊 Hook 登記，更新後的 cdxdw handler 依安裝狀態直接返回。續接技能仍可從 `DIRECTOR/adapters/codex/skills/` 讀取。

**升級和退回（6.0.0，KI-422）** 升級重跑新版的 `install --execute`。基板要問使用者的事會印在 `ASK_USER` 底下，代理一次問完。退回一行，升級時會印出來：`cdxdw.py rollback --to PROJECT/DIRECTOR --version 5.1.0+cdx.19 --execute`（先不加 `--execute` 看會做什麼；備份不在就加 `--rules <那一版的規則包>`）。它換回那一版的轉接檔、`AGENTS.md` 段落和共用工具，再跑那一版的 `doctor`。兩版的 Hook 是同一行，Codex 的信任不受影響。只用基板 `install.py rollback` 會只退工具，轉接檔還是新的。

一般安裝用 `install --mode general --execute`，保留已設定的 Hook 選項。專案使用工作區沙箱且寫入宿主設定被擋時，自動信任失敗，照上面改走工具路徑。

**CLI（`codex exec`）實跑的寫入範圍（5.0.0 實跑發現）** `worktree.py` 預設把隔離工作樹開在專案旁的 `<專案>-wt`，而 workspace-write 沙箱裡專案的 `.git` 是唯讀，兩處都寫不了就派不出工單。用 CLI 跑時先給這兩處寫入權：第一輪 `codex exec -s workspace-write -C <專案> --add-dir <專案>-wt --add-dir <專案>/.git`；`codex exec resume` 不收 `--add-dir`，改帶 `-c 'sandbox_workspace_write.writable_roots=["<專案>-wt","<專案>/.git"]'`。Desktop 用完整存取，或在設定把這兩個路徑加進可寫範圍。這是啟動前的環境設定，不是開工後叫使用者動手。

**核准與開工** PO 在聊天中確認初衷。原話、時間及核准快照是真正的安全關卡，沒有人要手動跑命令。啟用 Hook 時，`UserPromptSubmit` 記下使用者打的字；代理跑 `spec_gate.py approve` 時，Hook 用這個對話 rollout 裡使用者自己的原話代跑基板 `approve --from-chat`，結果寫在回給代理的訊息裡（`CDX_SPEC_APPROVAL: PASS` 或 `FAIL`）。代理自己說的話、子代理的對話、命令事後加進紀錄的行都不算。使用者除了卡上那句還說了別的，或之後又說了話時，會列出全文（`READ_FIRST`），代理讀完確定是核准，再加 `--read N` 跑一次。工具路徑用 `cdxdw.py approve`：從 `CODEX_HOME` 下本專案最新的主對話 rollout 唯讀取使用者原話，也可用 `--transcript`、`--session` 指定。總監照使用者說的話更新初衷卡（版次 +1）時，用基板的 `approve --director --quote "他說的那句"`（工具路徑是 `cdxdw.py approve --quote`），Hook 一樣拿這個對話裡他自己的訊息去核對（6.0.0，KI-406）。讀不到這個對話的回合紀錄時回「未核對」，不算同意（6.0.0；以前只有 Hook 自己的聊天紀錄也算）。總監只讀、派工與審查。取得開工同意後，工作者用 `spec-check` 查規格再施工，總監用 `prepare` 與 `dispatch` 交辦。這兩個入口各自查規格。

`VARIANT.json` 集中登記預設強度 `standard` 和規則來源 `AGENTS.md`。既有專案明寫的強度沿用。Hook 會呼叫基板 `hook_guard.py`，安裝時不要加 `--skip-optional`。既有工具由基板安裝器備份後再換版。

**使用者的要求有沒有進成品（6.0.0，KI-347、KI-374、KI-375）** 安裝會建 `DIRECTOR/REQUESTS.md`（已有的不動）。總監，不是使用者，做兩件事：把還沒做完的要求一個一列記進去；看一次專案的功能開關寫在哪裡，在程式碼或啟動檔裡的填進 `director_work.json` 的 `requests.switch_patterns`，真的沒有就填 `[]`。之後使用者又說的話，Hook 直接從這個對話的 rollout 讀，下一輪開頭列一次給總監；都看過、沒有新要求就跑它印的 `request_ledger.py seen` 那行。

## 4.0 專案轉接

- **P-LANG、P-PLAIN**。專案 `Stop` 接 `lang_check.py --hook stop`。語言檢查只提醒、不擋（6.0.1，KI-514）：回覆整段換成別種文字時提醒一行，用詞和用字對不對由模型照前後文判斷；舊設定寫 `po_error` 照用，效果和 `warn` 一樣。 `UserPromptSubmit` 把宿主的上一則回覆轉成基板能讀的格式，接 `--hook prompt`，只提醒。派工輸出的第一行是 `LANG:`，整段帶給子代理或新對話；`SessionStart`（含壓縮後）和 `SubagentStart` 也帶語言行。工具路徑用 `lang_check.py --config DIRECTOR/director_work.json <回報檔>`，白話用 `--plain`。
- **R-13、N3**。 `quota` 從 App Server 的 `account/rateLimits/read` 讀 `codex` 額度桶，或相容欄位 `rateLimits`。按 `primary/secondary.windowDurationMins` 的 300 或 10080 分成 5 小時與週，`resetsAt` 是 Unix 秒。這是已登入 ChatGPT 的 Codex 額度，API key 模式不當成有同樣視窗。新對話開工與每次醒來用 `quota --write` 重讀。 `PreToolUse` 用基板 `usage_line.py`，80% 提醒，85% 擋設定中的新重工作。缺欄位只報 UNKNOWN。 [Codex App Server](https://learn.chatgpt.com/docs/app-server)
- **N10、N11**。共通規則只放 Codex 原生的 `AGENTS.md`。Codex 提供開始事件，沒有可核對到特定規則檔已載入的事件。開始事件只用 `doctor --rules-load-record` 記 session／子代理識別，不能充當已讀。每個工作線實讀 AGENTS.md 後，由該工作線自己執行 `rules-loaded --session ID [--agent ID]`，再用 `doctor.py --rules-load --config DIRECTOR/director_work.json` 查漏。未取得的子代理 ID 不捏造。
- **KI-161 規則檔改動紀錄**。Codex 也有 `PostToolUse`，安裝時只接會寫檔的工具（`apply_patch`、`Edit`、`Write`、`exec`、`js`）。補丁（含 `exec` 程式碼裡的補丁）改到 `AGENTS.md`、`AGENTS.override.md` 或 config.toml `project_doc_fallback_filenames` 列的檔名時，Hook 用基板 `rule_change.user_rule_edit` 和 `audit_log` 在稽核鏈加一行 `kind=rule_change`（檔名、輸入雜湊，不留內容；新增記 added、刪除記 removed）。讀檔、指令、其他檔案、失敗的補丁不記（和基板一樣，指令不記）；用指令寫規則檔先過 `PreToolUse` 的 `CDX_AGENTS_MD`。
- **KI-190 額度花在哪**。基板 `quota_report.py --transcript ~/.codex/sessions --reader adapters/codex/cdx_usage.py` 讀 Codex 回合紀錄：每個 `token_usage_record` 算一次呼叫，快取 token 從輸入扣出來，子代理的對話算子代理。
- **DW6、N7**。總監使用 Codex 唯讀權限（CLI 可用 `--sandbox read-only`），並以 `DW_SESSION_ROLE=director` 或 `runtime.roles.director_sessions`（總監把自己的 session 寫入）辨識。 `PreToolUse` 接基板 `hook_guard.py --hook pre-tool`，攔 D01–D06 與總監寫入。安裝加上 Codex 使用者設定的路徑規則。 `apply_patch` 沒有路徑欄位，所以 Hook 會拆出補丁裡每個檔案（`Add`／`Update`／`Delete File` 和 `Move to`），各自帶 `path` 交給 `hook_guard`，任一個被擋就整筆擋。總監只能寫 `runtime.roles.director_may_write` 列出的路徑，產品檔照擋。相對路徑以 Hook 輸入的 `cwd` 解析，沒有 `cwd` 才用專案根目錄。工具路徑用 `check-tool` 吃同款 JSON、拒絕時 exit 2。交付再用基板 `gate_check --final` 驗證獨立審查。原生 Hook 不能代替唯讀沙箱。
- **暫停（KI-409，6.0.0）**。`pause_ctl.py on --director DIRECTOR --reason 原因` 之後，`PreToolUse` 擋下新的寫入、執行和派代理；讀檔、查詢、`git add`／`git commit`、寫 `RESUME_STATE.md`、`TASK_REPORT*.md` 照常。放行範圍和訊息都用基板 `pause_ctl.py`／`hook_guard.py` 那一份。使用者說可以繼續後，主對話自己跑 `pause_ctl.py off`（初衷卡核准前不行）；子代理和工作線不能解除。`runtime.roles.director_sessions` 列名的總監對話不受暫停限制（和基板一樣）。已經在跑的程序不會停，要另外用 `pause_ctl.py stop`。Hook 關閉時不會自動擋，只有 `check-tool` 會回答。
- **N1、N18**。Codex 事件沒有安全的整樹停止介面。只登記自己的子程序，使用基板 `pause_ctl.py stop --root PID`，重啟使用 `pause_ctl.py restart` 並查正在執行的工作和輸入狀態；讀不到 Desktop 真實輸入狀態時，總監在對話裡請使用者回一句確認。效能測試用 `dwlock.py run --class PERF`，功能測試用 FUNC，可依基板上限並行。
- **N2、N13、N16、N17**。 `Stop` 接基板 `stop_gate.py`，仍有可做項目或缺下次喚醒的回報擋一次，重新觸發時提醒；改了檔卻沒跑過也沒說明，就說做完，會擋一次（6.0.0，看實際動作，不看字句）；交件時 `gate_check.py --final` 照樣擋。沒有 Hook 時用 `check-stop`，stdin 含 session_id 和 last_assistant_message，拒絕時 exit 2。 `quota --wake` 讀新快照，讓基板寫下一次查核時間。讀不到或時間已過就記 `RESET_AT: UNKNOWN` 並在 30 分鐘後輪詢。Desktop 支援同一聊天的排程任務，但獨立 Hook 沒有能替目前聊天設定一次性排程的介面。經授權，總監自己在 Desktop 內排程續接；排不了才在對話裡請使用者回一句（例如「繼續」）。CLI 用 `quota --wake --resume`：讀到下次重置時間後，起一個脫離目前程序的等待程序，時間到在本專案跑 `codex exec resume --last`（或 `--session` 指定的對話）接著做，印 `CDX_RESUME: SCHEDULED`；新排程取代舊的，使用者不用自己打續接命令。每次續接都重讀並重排。檔案中的 `WAKE_AT` 是查核計畫。 [Desktop 排程文件](https://learn.chatgpt.com/docs/automations)
- **提醒送到模型（KI-359）**。依 [Codex Hooks](https://learn.chatgpt.com/docs/hooks)，`systemMessage` 只是介面上的警告，`additionalContext` 才是模型看得到的內容。`PreToolUse` 的提醒改走 `additionalContext`；Hook 真的把回答寫出去之後，才把提醒記成「已送達」。`Stop` 的提醒（含語言提醒）先放著，下一次叫用工具、使用者送出訊息或開始對話時送達。Hook 自己出錯、紀錄寫不進去、不認得的工具沒記到，也走同一條路；提醒信箱壞掉時直接寫在當次回答裡（6.0.0，KI-405）。背景的自動續接沒有完成時，下一個新對話開始會講一次。`dispatch` 會先跑基板 `dispatch_check.py`，把可能重複的派工和工單沒寫現成方案印給代理看；沒查成就寫 `NOT_CHECKED`。
- **N13 和 Codex 回合紀錄（6.0.0 改寫）**。基板現在看事實：這個對話改了哪個檔、之後有沒有跑過或開起來看過、背景程式有沒有結束。`cdx_talk.py` 把 Codex 的回合紀錄（rollout JSONL）換成基板讀得懂的樣子：一次呼叫一筆、補丁一個檔一筆、`exec`／`js` 裡的呼叫各一筆，連同輸出和結束碼；子代理的紀錄也一起看。舊的轉換只給輸出、不給呼叫，新基板會看到 0 個動作而全部放行，已補上。從檔尾分段往回讀到這一輪開頭（最多 96 MB）。`exec` 裡讀不出來的指令當成「跑了東西」，不擋。沒有回合紀錄時，`stop_gate` 只看訊息本身，並印 `NOT_CHECKED`（改了檔之後有沒有測過沒有核對）。要完整檢查，用 `check-stop`，stdin 帶 `transcript_path`。欄位取自本機紀錄檔和 Codex 原始碼的型別，不是官方介面。
- **動作之後的提醒（KI-405、KI-425、KI-426）**。基板有一批提醒是在「做完一個動作之後」給的，在 Claude Code 由 `PostToolUse` 送。這裡的 `PostToolUse` 只接改檔工具，而且不能放寬：Hook 定義一變，Codex 會把它標成 `modified`、不再執行，升級後整套 Hook 會失效。所以 `cdx_after.py` 在下一個動作前（和停下時）從回合紀錄讀剛做完的動作，交給同一支基板工具（`rule_hints.py`、`poll_hint.py`、`inject_scan.py`），結果放進當次的 `additionalContext`。模型晚一步看到，內容一樣。回答寫出去之後才記「給過」。對照表見〈提醒怎麼送到〉。
- **動作紀錄和繞圈檢查**。`director_work.json` 有填 `audit_log` 時，每個做完的動作寫一行到基板的動作紀錄，`loop_guard.py` 才有東西可比，同樣的呼叫一直失敗會提醒。沒填就只記被擋下的，和以前一樣。基板會把工具輸出裡的密碼遮掉再給模型，Codex 的 Hook 改不了已經給出去的輸出，這一點做不到。
- **開新對話（KI-394、KI-360）**。`SessionStart` 在續接和壓縮後帶上 `resume_inject.py`（進度檔開頭和未完成項目），在新對話帶上 `handoff.py takeover`（換手時紀錄哪裡對不起來）。壓縮太頻繁會提醒；Codex 的門檻是使用者層的 `model_auto_compact_token_limit`，要改先問使用者。
- **Hook 自己壞掉（KI-419）**。守門改由基板 `safe_hook_guard.py` 啟動；本套件的檔案讀不起來時（複製到一半、被改壞），讀檔和 `git add`／`git commit` 照常，其他先停，並印修復方法。檢查的主體在 `cdx_checks.py`；Codex 啟動的 `cdx_hook.py` 只是很小的啟動檔，主體有語法錯誤、是空檔、被截斷或沒給答案時，由它回答擋下。限制：啟動檔自己壞掉時 Codex 會直接放行，這裡擋不到。

## 新增

| 功能 | 操作 | 判定 |
|---|---|---|
| 小白導入 | `cdxdw.py --repo PROJECT onboard --execute` | 代裝並驗證工具、規則與技能，同一輪接手 |
| 開工、派工、驗收、收尾 | `cdxdw.py --repo PROJECT dw start`（`dispatch`、`accept`、`pretest`、`wrap`、`health`） | 基板 `dw.py`。6.0.0 起直接跑 `dw.py` 也認得 Codex 的 Hook（`VARIANT.json` 的 `hook_files`）；這個入口多看有設 `audit_log` 時才跑的兩項 |
| 安裝檢查 | `cdxdw.py --repo PROJECT doctor` | 工具關卡模式只查安裝。啟用 Hook 時可加 `--live` 查信任 |
| 派工 | PO 在對話裡確認後，代理執行 `DIRECTOR/tools/spec_gate.py approve --brief DIRECTOR/BRIEF.md`（Hook 路線）或 `cdxdw.py approve`（工具路線），再用 `cdxdw.py --repo PROJECT prepare --order WO-001 --base HEAD` 及 `dispatch WO-001.md` | 開工作樹和印派工紀錄前都要查到核准快照，採工單已有的基板規則 |
| Desktop 接手 | 在 Desktop 先選隔離工作樹，原總監用共用 `handoff.py export`，接手用 `attach --worktree PATH --candidate FULL_SHA`，加 `--chat UUID` 可由宿主核對對話位置與閒置狀態 | 只登記同專案的乾淨工作樹，先驗交接清單與 SHA，再在 Desktop 開相同工作樹，貼 README 的接手句。工作樹沿用專案的 Hook 選項 |
| 原生盲審 | `native-review --base BASE_SHA --candidate FULL_SHA` 預覽，加 `--run` 才啟動，可用 `--model NAME` 選帳號支援的模型 | 在只含待審程式的獨立 Git 目錄，驗證連線隔離和 sandbox 讀寫，再交 Codex 原生 Review，收據給總監查閱 |
| 用量 | `usage EVENTS.jsonl --format exec`（可改 `app-server`） | 讀 Codex 的原生用量欄位，值不合法時用基板標記 partial |
| 產品資產 | `asset-check --candidate FULL_SHA --root ASSETS --asset FILE_IN_DELIVERY ASSET_NAME` | 用基板核對交付紀錄，再對照要上傳的成品大小與 SHA-256 |
| 發版檢查 | 在規則包 checkout 執行 `cdxdw.py release-check --base FROZEN_CHECKOUT --candidate FULL_SHA` | 核對基板同步、交付 SHA 及隱私掃描。系列 README 由基板檢查。發版由 PO 核准，流程使用基板鎖定的交付 SHA |

各例使用 `python -I -B -X utf8` 執行。安裝後除安裝與規則包發版檢查，其餘動作可由 `DIRECTOR/adapters/codex/cdxdw.py` 執行。交接前如有兩套工作目錄，請核對 Git 共用目錄及當前 SHA。跨獨立 clone 依基板的 `handoff.py verify` 搬移證據與 refs，再開同名工單續作。

R6 核准前可讀與研究，可經明確路徑在 `DIRECTOR/` 寫需求與進度；DW 的訊息自己叫代理跑的檢查和紀錄（`cdx_checks.py` 的 `TOLD_TO_RUN`，例如 `stop_gate.py wake --write`、`have_it.py`，6.0.0 KI-449；`have_it.py told`，6.1.0 KI-536）也照跑，只限這次安裝的程式、這個專案自己的設定檔和列出的選項，而且整行只有這一個指令：前後接別的指令、管線、重新導向、變數或括號都照擋。核准前，Hook 會對收到的產品寫入、開工作樹與派工呼叫查規格。核准後，命令攔截依指定規則，受保護路徑的檢查仍有效。其他 Git 操作由 `AGENTS.md` 把關。放行與拒絕結果用合成事件驗過；推送和刪檔另在真的 Codex 0.180.0 裡試過（2026-12-27，範圍見 `CHANGELOG.md` 的 6.0.1 段）。使用 Hook 路線時，`onboard` 和 `doctor --live` 會核對信任狀態。Hook 無法啟動或逾時時，Codex 0.173.0 起、新裝的 Hook 會停下那個動作（`onFailure`，6.0.0 KI-479）；更早的 Codex，和以前信任過的 Hook，照樣放行：加上這個字 Codex 會先停用它，要使用者重新信任，所以升級不自動加。`install` 和 `doctor` 印 `CDX_HOOK_FAILURE` 說是哪一種。受管派工、工作樹及發版檢查的工具本身取得失敗或缺失的結果時一律拒絕。

Hook 的 `timeout` 是 40 秒，大於內部逾時的最壞加總（`PreToolUse` 30 秒：補丁各路徑的守門合計最多 15 秒，連同用量線最多 16 秒，動作之後的提醒最多 4 秒；`Stop` 28 秒：收工檢查最多 15 秒，KI-630），所以宿主不會在檢查做完前因逾時放行。單位是秒（官方文件）；Codex 到時間會讓動作照跑，所以啟動檔在 20 秒先回答，從系統開這支程式的那一刻算起（6.1.0，KI-556；以前是 Python 開始跑才算 34 秒，電腦忙時 Python 晚到，就超過 Codex 的 40 秒）。到時間時：已經查過、可以做的照做，附一行說提醒沒來得及看；已經判定要停的照原本的理由停；收工也一樣（KI-620）：先定下能不能收工，之後的語言檢查或提醒沒做完，只會寫出是哪一項，不會取消擋；還沒查出結果的，讀檔和存進度照常，其他停下並說「電腦忙，再跑一次」，記成 `HOOK_BUSY`。守門本身更早回答：14 秒沒查完就說 `HOOK_BUSY`（同樣讀檔和存進度照常），每一步給它 15 秒（6.1.0，KI-615；6.0.0 是 4 秒和 5 秒，電腦忙時查到一半就放棄，會把可以做的動作停下）。查完就回答，不忙的時候一樣快。做不到（KI-432）：基板建議的守門 90 秒、其他 60 秒沒有照用，因為秒數是使用者信任過的 Hook 定義的一部分，一改 Codex 就停用 Hook，要使用者重新信任。升級和 5.1.0 一樣寫 40 秒，使用者自己的 Hook 不動。讀取類工具（`Read`、`Glob`、`Grep`、`WebSearch`、`WebFetch`、`web_search`、`view_image`、`update_plan`、`request_user_input`）照跑基板 `hook_guard`，不查用量線和規格關卡。`exec`／`js` 的 JavaScript 會呼叫內層工具：每個寫死的命令當殼層命令查，內含的補丁照路徑查，只讀的照跑，其他等核准。補丁裡的 `*** Delete File` 當成 `rm` 那個檔來判斷（6.1.0）：git 裡沒有的檔，請代理改搬到專案的回收處或先有使用者的同意；git 裡有的、同一個補丁又寫回來的、只是改名的照跑。殼層命令是清單（例如 `["bash","-lc","..."]`）時看真正跑的那段。MCP 工具（`mcp__...`）看名稱的動詞：list、read、search 之類照跑；write、update 之類核准前等規格；send、push、delete、buy 之類收不回來，照下一段要有使用者的話可以對。6.0.0 起基板先問「這個工具會做什麼」，由總監登記一次（`cdx_consent.py tool <工具> 查詢|可還原|花錢|送出|刪除`）：登記過就照登記的，不再看名字；花錢、送出、刪除每次都要有使用者的同意，可還原的等規格核准。開代理或送話給代理的工具（`spawn_agent`、`send_input` 等）核准前等規格。Hook 不認得的工具名照跑，記進 `DIRECTOR/.dw_state/codex-unlisted.jsonl`（`ALLOW_UNLISTED`）給總監查，不擋。

Codex 整理自己的記憶（6.1.0，KI-568）：它另開一段對話在 `<Codex 資料夾>/memories` 裡跑，也會載入專案的 Hook。那段對話不查規格、用量和提醒，不記成使用者說的話；基板守門（推送、救不回來的刪除、危險指令）和密碼檢查照跑，動到別的資料夾就照「不相符」停下。

發布、管理類命令只看命令本身：程式名、git 子命令、`npm run` 之類跑的腳本名和 `--force`／`--hard` 旗標，不看引號內文字，所以 `git commit -m "release notes"` 放行；`git push`、`git -C . tag v1`、`npm publish`、刪檔、刪分支、刪工作樹、`--force` 收不回來，要對得到使用者說過的話才放行（6.0.0，KI-372，見下一段）。複合命令（`;`、`&&`、`|`、重導向、換行）和含 `$` 的 PowerShell 拒絕，因為 Hook 無法可靠拆出每段真正執行的命令，寧可多擋。例外（6.0.0 KI-441）：用 `;`、`&&`、`||`、`|` 串起來的每一段都確定只是讀取（單獨跑就會放行的讀檔、搜尋、唯讀 git，管線後面加 `Select-Object`、`Measure-Object`、`Sort-Object`、`Format-Table`、`Format-List`、`Format-Hex`、`Out-String`、`head`、`tail`、`wc`）就照跑；有一段不確定，或有重導向、`$`、反引號、單一個 `&`、換行，整行照舊拒絕。單獨一條和串起來的用同一套判斷（6.0.0 KI-473）：照 bash 和 PowerShell 各自的引號讀一遍，兩邊看到的要一樣；`Get-Content (Remove-Item x)`、`cat "a\"; rm x; cat \"b"` 這種括號或引號跳脫裡有別的指令的，不算讀取，走一般檢查。括號裡也只是讀取（`Get-Content (Get-ChildItem docs)`）、引號裡的括號（`git log --grep "fix (a)"`）照跑。6.1.0（KI-523）起，下面幾種也看得懂，整行都只是讀取就照跑：`Write-Output`、`echo` 印字（只有這兩個可以帶 `$LASTEXITCODE`、`$?`）；`python -I -c "..."`，程式碼先解析，只用到讀檔、算字和印出，沒寫 `-I`、有寫檔、改名、刪除、啟動程式、匯入 `Path` 和 `json` 以外的東西就照擋；要讀哪個檔也要從程式碼就看得出來，讀 `.env`、金鑰、登入檔的不論核可前後都擋（G50；`cat .env` 這種直接讀的、印出密碼變數或權杖的也一樣，用基板的 G50、G51、G52，6.1.0 起）；PowerShell 自己取名字的寫法（`$files = 'a', 'b'; foreach ($f in $files) { Get-Content $f }`），只限讀取類 cmdlet，名字後面接 `.Delete()`、交給 `git` 或 `rg`、`$env:` 都照擋；DW 工具的 `--help` 可以接在讀取後面。繞法：代理自己拆成單一命令分次執行，不叫使用者開終端機。

**使用者的同意怎麼記** 程式不猜使用者那句話是什麼意思，也沒有「同意」「不要」的詞表。代理（總監）讀懂後，用 `cdx_consent.py` 記下「哪一則訊息同意哪一個動作」，Hook 只查事實：那則真的在 rollout 裡、是使用者送的、文字沒變、動作和資料夾一樣、之後沒有還沒讀的話。被擋時 Hook 會印出完整指令，由代理執行，使用者不用多做一步。

| 動作 | `--` 後面寫什麼 | 涵蓋範圍 |
|---|---|---|
| `git push` | 原指令，照基板的寫法 | 那個遠端和分支，推的內容更新了照樣算 |
| `git branch -d`／`-D`、`git worktree remove` | 原指令，照基板的寫法 | 那個分支或工作樹；主分支不能刪。這個對話自己開的工作樹也一樣要先問 |
| 標籤、部署、刪檔等單一命令 | 原指令，一字不差 | 那一個指令、那一個資料夾；刪除時要刪的每一項都要列在代理問使用者的那則訊息裡（或使用者自己點名），使用者在那之後回覆，多刪一個就停 |
| MCP 的寄送、刪除、付款 | `tool 工具名 input:雜湊`（Hook 印） | 那一次的內容，用過一次就結束 |
| 改 `AGENTS.md` 等規則檔 | `edit 檔案` | 那個檔案，只限總監的對話 |

**同意記在被壓縮或封存的舊對話裡（6.1.0 KI-584）**：Codex 會把七天沒動的對話壓成 `.jsonl.zst`。查同意時由使用者自己裝的 `codex` 在暫存資料夾解開一份副本來核對，用完就刪，`~/.codex` 的檔不動。找不到 `codex`、超過 6 秒或打不開，就當作沒有同意、照舊問使用者。Python 3.14 以上改用內建的解壓縮，這條路**還沒有實際跑過**（測試用的是 3.11）。

由程式送進對話的訊息（`codex exec`、別的代理轉述）沒有 `client_id`，會列出來要代理讀，但不能拿來當同意。工作線和子代理不能記，回報總監記，記了之後它們也適用。核准之後使用者又說話，動作前停一次列出全文，讀完用 `read` 記「仍有效／改了／取消」。強制推送、`git reset --hard`、`git clean` 有同意也不放行。整個資料夾刪除照舊會擋；基板 6.0.0 起，使用者看過內容清單、點名同意、總監也記了那一次，才放行那一個指令。`cdx_consent.py status` 看目前有哪些核准。

`git stash`、`git tag`、`git config`、`git clean` 改照基板 `hook_guard` 的判斷（`git_change`）：基板判定不改動倉庫的寫法放行，例如 `git stash list`、`git tag -l`、`git config --get user.name`、`git clean -n`。寫入的寫法（`git stash push`／`pop`／`drop`、`git tag v1`、`git config KEY VALUE`、`git clean -f`）照樣擋下。`git push --dry-run` 也照樣擋下，因為它還是會用使用者的憑證連到遠端。這些寫入的寫法也照上一段，要有使用者的話可以對。

**提醒怎麼送到** 下表是基板 6.0.0 的全部提醒。「模擬」表示只用做出來的回合紀錄和 Hook 輸入驗過，沒有在真的 Codex 對話裡看過；2026-12-27 用 Codex 0.180.0、模型 gpt-6.1-terra 重測，在對話紀錄裡看到模型收到三種：`HINT H-185`（這個動作已核准、不必重問）、使用者後來又說的話、別的對話裡還能用的同意（`OTHER_YES`，不在下表）。其餘還沒看過。

| 提醒 | 基板在哪裡給 | 這裡怎麼送到模型 | 狀態 |
|---|---|---|---|
| H-181 重建置沒有 GO、H-185／H-185S 停用工具、H-186 背景程式沒看著、H-344 沒有工單、H-178S 誰開口、H-182 語言行、用量線 | 動作前 | 當次 `additionalContext` | 模擬 |
| H-178M 訊息太多、H-179 未來時間、H-180D 沒查重、H-183 自己能決定、H-355 中途語言、H-400 日期沒來源、H-403 沒查外部、H-420 登記的檔讀不出東西 | 動作後 | 下一個動作前的 `additionalContext` | 模擬 |
| 輪詢提醒（`poll_hint.py`）、外來文字像指令（`inject_scan.py`） | 動作後 | 同上，工具名先換成基板的 | 模擬 |
| 繞圈（`loop_guard.py`） | 動作前 | 同上；要在 `director_work.json` 填 `audit_log` | 模擬 |
| H-425 子代理做太久 | 動作前 | 子代理自己收到一次；總監從提醒信箱收到 | 模擬 |
| H-176 複查到期、H-177 被切斷的工作、H-180P 只改檔沒派工、H-386 背景程式還開著、H-405 派工沒檢查、PO 引用沒來源 | 停下時 | 放進提醒信箱，下一個動作或下一則訊息送到 | 模擬 |
| H-343 像以前講過的更正、上一則回覆語言不對 | 使用者送出訊息 | `UserPromptSubmit` 的 `additionalContext` | 模擬 |
| 提醒信箱（到期的事、使用者又說的話、自動續接失敗） | 動作前、開新對話 | `additionalContext`，寫出去之後才記給過 | 使用者又說的話：真的 Codex 看過；其餘模擬 |
| 壓縮太頻繁（KI-360）、換手對不起來（KI-394）、錯過的喚醒 | 開新對話 | `SessionStart` 的 `additionalContext` | 模擬 |
| 遮掉工具輸出裡的密碼 | 動作後 | 做不到：Hook 改不了已經給模型的輸出；寫進紀錄的那份會遮 | 做不到 |

## 沿用上游

`spec_gate`、`worktree`、`gate_check`、`handoff`、`delivery`、`install`、`privacy_scan`、強度、用量數字與結束碼判定沿用共用工具。交付紀錄用 run 的實際候選 SHA、證據指紋，以及逐驗收條件、逐環境的判定。原生 Review 輸出請納入基板裁決流程。

`tools/base_sync_check.py --base PATH` 比對基板原文、覆寫的原始指紋以及新增檔的清單。更新基板時先合併，再逐項審閱覆寫，最後更新 `BASE_SYNC.json` 的提交與檔案指紋。原本 adapter 下的入口轉呼叫這支共用工具。

## 拿掉（NOT_PORTED）

| 做法 | 理由與替代 |
|---|---|
| Claude 的私有頁面、模型設定、Hook 安裝 | 在 Codex 用 `PO_PENDING.md`、聊天、Codex 專案 Hook 與原生 Review |
| cdx.10 的 C1／C2／C3／C4／C7 副本 | 核准、交付、匯出／驗證和工具安裝已由基板提供 |
| cdx.10 的 GitHub CI 綁定收據和多工單整合狀態機 | 基板將 C5／C6 延後。總監可先合併進隔離工作樹，照實際交付組合跑驗收 |
| cdx.10 的 GUI 自動搬移、私有 thread 續接和舊狀態遷移 | Desktop 選擇工作樹後按清單接手。現有資料先備份，總監挑可核對的紀錄帶入 |
| cdx.10 專用 Compact、用量和發版入口 | 交接狀態用 RESUME_STATE；原生日誌用 `usage` 讀取與換算；發版走共用審查及隱私流程 |

## 跨變體借用

這是 3.0 併回共用工具時的對照。4.0 繼續透過基板取用。

| 做法 | 原本出自哪版 | 現在用哪版 | 怎麼處理 |
|---|---|---|---|
| C1 工具 | DW 2.6 | DW 3.0 | 換共用 |
| C2 測試鎖 | cdx.10 | DW 3.0 | 核對候選 |
| C3 交付 | cdx.8–10 | DW 3.0 | 核對資產 |
| C4 發版 | cdx.6–10 | DW 3.0 | 綁實際交付 SHA |
| C5 交接 | cdx.6–10 | DW 3.0 | 留 Desktop |
| C6 安裝 | cdx.8–10 | DW 3.0 | 留技能、Hook |
| C7 用量 | cdx.10 | DW 3.0 | 讀 Codex JSONL |
| C8 文件 | DW 2.6 | DW 3.0 | 留盲審隔離 |
| C9 系列表 | cdx.10 | DW 3.0 | 更新表 |
| C10 工單 | ds.3／.4 | DW 3.0 | 換共用 |
| 終態 | ds.7 | DW 3.0 | 查結束碼 |
| 版本安裝 | agy.4–.6 | DW 3.0 | 保留本機設定 |
| 同步清單 | clddw | cdx.11 | 登記覆寫 |

Credits：DIRECTOR-WORK 系列、Claude 轉接層的覆寫清單，以及 Codex CLI 的 Hook、App Server 和 Review。
