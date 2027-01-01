# CHANGELOG

## 6.2.0+cdx.23 — 2027-01-02

跟到基板 DIRECTOR-WORK 6.2.0（commit `5938a95a8dad3085f4fec380bbeb46406a59651c`），接著 6.1.1+cdx.22。MINOR：不再會丟紀錄，少誤擋、少重複提醒，補上刪檔、送出密碼檔和跳過提交檢查的漏洞。舊專案換上就能用。

對齊初衷：初衷 5（成品要真的對：看做過什麼，不看說了什麼）；使用者不用多做事。永久刪除和密碼外流的檢查只變嚴；放寬的有兩處：自己剛做的測試輸出可以搬到回收處（救得回來）、查看 git 設定不算改推送位置。

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| 基板 6.2.0 的檔案 | 沿用 | 逐位元組相同，由 `base_sync_check --strict` 核對 |

- KI-682：專案初衷卡還沒核准時，`dw.py start`（開工檢查）和 `safe_hook_guard.py --restore`（修復）也能跑，各自單獨一行。以前連 DW 自己叫你跑的這兩行都擋。
- 同一時間，`dw.py health`（健康檢查）也能跑，`notices.py answer` 寫「先等到哪一天」也能寫；這是提醒自己叫人跑的。
- KI-683：檢查程式自己壞掉時，讀檔、修復和存進度本來就照常，這一版不用改。
- KI-679：讀不到對話紀錄時，收工檢查照樣做完，「改了檔有沒有測過沒有核對」一段對話說一次，不再看最後一則訊息寫了什麼字。
- 超過三行的提醒，以前會在之後每一步把前幾行一直重說；現在每一行只說一次，說不完的接著下一步說。讀不到對話紀錄時，同一件事也只提醒一次。
- 規則文字跟著基板改：`templates/AGENTS.md` 的第一個動作是 `dw.py start`；`docs/06b_on_demand_procedures.md`、`docs/15_upgrading.md` 寫收尾檢查只看做過什麼；檢查規則加了 G60（密碼檔送出去）和 G61（跳過檢查）。
- 其他的改動在基板，這一版一樣有：收尾檢查和派工檢查不再從用字猜意思、四種會溜過去的刪檔寫法、密碼檔要離開電腦時先問、跳過提交前檢查時先問、紀錄不再互相蓋掉、每半小時的清單重查改在背景。全文見 `CHANGELOG-upstream.md` 的 6.2.0。

### 延後

- 沒有（已知問題總表沒有未結的列）。

## 6.1.1+cdx.22 — 2026-12-29

跟到基板 DIRECTOR-WORK 6.1.1（commit `9492611103de0adf1fb24b1a209dc26e21becdc0`），接著 6.1.0+cdx.21。PATCH：收工檢查少打斷你，守門答完一定會結束，自測少跑重複的部分。守門擋什麼、放什麼，還有同意和刪檔的規則都沒有改。基板的改動見 `CHANGELOG-upstream.md` 的 6.1.1 段。

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| 基板 6.1.1 的檔案 | 沿用 | 逐位元組相同，由 `base_sync_check --strict` 核對 |

- KI-637：一輪結束時停在不是 git 的資料夾，整個收工檢查以前會變成一句 git 錯誤；現在照安裝時記下的專案查。
- KI-638：Codex 的紀錄不寫背景程式什麼時候結束，所以這一版維持以前的做法：東西改完、只在背景開始驗證，收工照樣停一次。看不到就當成沒驗證，不猜。
- KI-639：專案自己的檢查給的提醒，同一句在一段對話只說一次。判斷用基板的，這裡實際經過 收工的掛鉤 試過。
- KI-643：守門到了時限，給完答案一定會結束。判斷和基板同一支，擋什麼、放什麼不變。
- KI-605：這個版本的雲端測試不再重跑和基板相同、已經全綠的部分；少多少時間還沒有量到。
- KI-631、KI-632、KI-633、KI-634：會因為電腦忙而忽紅忽綠的測試，改成不看時間。
- KI-642：這個平台自己的雲端測試也可以手動開始：平常和推送一樣，已經全綠的同一批檔案不重跑；要全部跑就加 `-f everything=true`。
- `adapters/codex/KEPT.json` 改從 6.1.0+cdx.21 起算；更早換了什麼，看標籤 `v6.1.0+cdx.21` 的那一份。

對齊初衷：使用者不用多做事（同樣的提醒不重複）；初衷 5（成品要真的對：還沒驗證完的不當成做完）。

### 延後

- 沒有（已知問題總表沒有未結的列）。

## 6.1.0+cdx.21 — 2026-12-28

跟到基板 DIRECTOR-WORK 6.1.0（commit `42a1b531a9e2fe7a384b33717fd4da26b5190e25`）。MINOR：和基板 6.1.0 同一個理由，內容見 `CHANGELOG-upstream.md` 的 6.1.0 段；這裡只寫 Codex 版自己的部分。

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| 基板 6.1.0 的檔案 | 沿用 | 逐位元組相同，由 `base_sync_check --strict` 核對 |
| KI-527（README 重做、`START.md`） | 改寫 | 版面和圖用基板那一套；Codex 的名稱、安裝、實際攔得到什麼寫在 `README_REPO.json` |
| KI-536（`have_it.py told`） | 改寫 | DW 自己叫總監跑，Codex 版的規格關卡在需求卡確認前卻擋下來，是誤擋。它只印出使用者定過的事，不寫檔。現在放行，只限 DW 自己資料夾裡的那一支、整行只有這一個指令；放行只列在一處（`cdx_checks.py` 的 `TOLD_TO_RUN`），以後有別的只讀動作也加在那裡 |

- KI-527：`README.md`（中文）、`README.en.md`（英文）改成給人看的介紹頁，先貼提示詞、後看圖，前半給第一次用的人，後半給專業使用者；Codex 上誰把關、哪些由程式停下，寫在後半第 4、5 節，每一句都對得到測試。
- KI-527：給 AI 讀的內容（選版本、這個平台的安裝和讀法、檔案地圖）搬到 `START.md`；維護用的段落搬到 `VARIANT_SYNC.md`。
- KI-536：接別的指令、管線、重新導向、變數、括號、換成別處的同名檔，都照擋。另外堵住 6.0.1 就有的漏洞：這類指令後面接括號（例如 `have_it.py find x (Remove-Item y)`），PowerShell 會執行括號裡的東西，以前沒擋。新測試 `test_ki_536_told_runs_alone` 逐一試過，`have_it.py` 放行的每個動作也跑過，專案裡的檔案沒有變。
- KI-523：真的 Codex 跑 10 場，7 場在讀取時被 `CDX_COMPOUND` 擋下，共 8 次。多半是代理照 `AGENTS.md` 的話，寫完檔讀回來查有沒有亂碼。現在這幾種整行都只是讀取就照跑：印字和結束碼、`python -I -c` 讀檔、PowerShell 用 `foreach` 讀幾個檔、讀取後面接 DW 工具的 `--help`。程式碼是解析後逐一對照允許的寫法，不是找字；對不上的照擋。寫檔、刪檔、改名、推送、啟動別的程式、沒寫 `-I`，擋的和以前一樣。印字、`python -I -c`、`--help` 的結果只能再接 `Select-Object`、`head` 這類過濾器，不能用管線餵東西給它們；PowerShell 的名字要在同一行先設定過才能用。暫停中讀取本來就照常，這幾種也一樣。原本的測試裡，只有 `git status ; Write-Output second` 一條從擋改成放行，它只印一行字。
- KI-523：Python 程式碼讀機密檔現在會擋。6.0.1 的 Codex 版沒有接上基板的密碼規則：`cat .env`、`gh auth token`、讀 `.env` 的 Python 程式碼都照跑。現在直接讀 `.env`、金鑰、登入檔，印出密碼變數或權杖，以及 `-c`、here-document、`uv run python` 裡的程式碼讀這些檔，說明卡核可前後都擋。規則和檔名用基板的 G50、G51、G52，沒有自己的一份。讀哪個檔要跑了才知道的（`rglob`、`iterdir`、`foreach` 逐個讀資料夾清單），不會因為「只是讀取」就先放行，照舊等核可。只提到檔名、檢查存不存在、把它排除在外的，不會被這一條擋。看不到的：`python x.py` 的檔案內容、程式碼呼叫別的程式去讀。
- KI-599：再放行四種真的 Codex 會寫、確定只讀的行：查一支程式在哪（`Get-Command git | Format-List Name`）、`if` 看文字裡有沒有某個字、把文字切成行再找、Python 用 `next` 取第一個符合的。只認這幾種寫法。`Format-List` 後面帶程式區塊、其他方法（例如寫檔）、查指令模組的名字、Python 把名字換成別的函式，照樣擋。
- KI-603：使用者同意用某個工具（例如 `mcp__github__push_files`）或改 `AGENTS.md`，代理在子資料夾登記，Hook 在專案資料夾檢查，就對不上，又停下來問一次。現在同一個專案裡從哪個資料夾登記都算；別的專案登記的、內容不同的、別的檔、用過一次的，照樣擋。
- KI-556：電腦忙的時候，已經查過、可以做的動作不再被停。時間從系統開啟檢查程式算起，20 秒內一定回答（Codex 等 40 秒）。還沒查出結果的，和以前一樣停下說「再跑一次」；讀檔和存進度任何時候都不會因為逾時被停（6.0.1 有一種逾時連 `git status` 都停）。推送、刪除沒查完一定不放。逾時停下的次數照基板記成 `HOOK_BUSY`，`doctor.py --block-overrides` 超過千分之一會警告。「提醒只看了一部分」一段對話只說一次。
- KI-615：電腦忙的時候，守門不再太早放棄。啟動檔有 20 秒可以用，守門本身 6.0.1 只用 4 秒就停下叫人重跑；現在最多用 14 秒，查完就回答，不忙時一樣快。到時間還沒查完的，和以前一樣停下說「再跑一次」，不會沒查就放行。
- KI-544：補丁裡的刪檔現在會查。6.0.1 擋得住 `rm notes.txt`，同一個檔用補丁刪就直接沒了。現在 git 裡沒有的檔，請代理改搬到專案的回收處（找得回來，不用問），真的要刪才問；git 裡有的照跑。寫在程式碼工具（`exec`）裡的補丁也一樣。
- KI-535：一句話就能同意「這個版本庫以後檢查通過就推，不用再問」，在 Codex 上也能記、換對話也算數。每次推之前要有這個提交檢查通過的紀錄；強推、刪分支、別的分支、使用者又說了話，照樣停。
- KI-359：「這個提醒說過了」的記號，檔案剛好被別的程式占用時會再試一次；以前直接放棄，同一段提醒就會再說一次。
- KI-568：Codex 整理自己的記憶時不再被擋。Codex 會在使用者的對話旁邊另開一段看不見的對話，在它自己的 `memories` 資料夾整理記憶，也帶著這個專案的 Hook；6.0.1 把它當成「和目前專案的 DIRECTOR 不相符」，指令全擋，還在專案留一行「檢查沒有做完」。專案本身的保護當時都在。現在那段對話讀寫自己的資料夾照跑；推送、救不回來的刪除、`git reset --hard`、讀 `.env`、動到別的資料夾照擋，它說的話也不會當成使用者說的。真的裝錯專案時照樣停、照樣說。
- KI-565：同一段對話處理兩個版本庫時，第二個版本庫的同意查得到了。
- KI-538：只貼圖片的訊息也算使用者說過話；代理要先看圖再決定。
- KI-540：動手前「先看看是不是已經有了」的提醒，現在看得到補丁的內容；同一件事只停一次，再做一次就照跑。說過的提醒，對話壓縮後會再說一次，因為那時代理已經看不到它（KI-517；Codex 壓縮時的紀錄和 Claude Code 不同，所以由這一版自己清掉「說過了」的記號）。
- KI-536：基板的提醒叫代理跑的 `have_it.py again` 和 `rule_hints.py approve --action … --message …`，需求卡核可前也照跑；兩個都只記一筆，不改專案的檔。`dw.py pretest`、`dw.py done` 會跑專案自己寫的檢查，所以照舊等核可。
- `AGENTS.md`（Codex 每一輪都讀）加了兩條：訂制度、做工具前先問 `dw.py have`；要求看不清楚時照最合理的理解先做，寫明當成什麼、還差什麼，做錯要重來的才先問。舊的句子縮短，合計 841 位元組；以前是 744，多出來的就是這兩條（211 位元組）。
- KI-577：你同意過的刪檔，現在刪得掉。不詢問的模式下，Codex 自己不准帶 `-Force` 的刪除，連登記同意的那一行有這個字也一起拒絕，所以同意了還是沒刪。現在擋下的訊息請代理用一般寫法，印出來要照抄的那一行也不帶 `-Force`；刪不掉（例如唯讀檔）就照實說，不改用強制。擋的範圍沒變：沒有同意，帶不帶都一樣停。
- KI-578：「電腦太忙，提醒只看了一部分」同一段對話只說一次。以前 Codex 同時跑幾個動作時會各說一次。
- KI-584：你說過「以後都直接推」的那段對話，過了七天被 Codex 壓縮或你封存之後，同意照樣算，不會再問你一次。每次都從原本的對話重新核對，內容對不上、後來又說了別的、或打不開，就照舊先問你。你電腦裡的對話檔不會被改；要打開時，由你自己安裝的 Codex 在暫存資料夾解開一份，不登入，用完就刪。
- KI-586：同意的紀錄要和對話裡登記它的那一次執行對得上才算。紀錄檔放在 `.git` 裡，任何指令都寫得到；現在有人把「推 topic」改成「推 main」、把一次改成五十次，都會被擋下，並說不用再問你，由代理照你原本的話重新登記。對話被 Codex 壓縮之後也照樣核對。
- KI-545：守門請代理先問你的那一題，現在會直接送到你面前。以前代理用 Codex 的提問工具問，會再被「先看有沒有更好的做法」擋一次。
- KI-535：你說「以後都直接推，不用再問我」，Codex 真機照抄守門印的那一行，只記成一次，換一段對話又問你。現在主程式印的那一行會寫明「以後都不用再問」要怎麼記；刪檔照舊每次都問。
- KI-620：收工檢查查到還有事沒做完，本來要擋；但接著做的語言檢查、讀你剛說的話、或存提醒只要逾時或出錯，擋的結果就整個不見。語言檢查逾時那一種 6.0.1+cdx.20 也會。現在擋的結果先定下來，沒做完的是哪一項會寫出來，你和代理都看得到。
- KI-620：實際量過，Codex 說「剛剛擋過」時，擋 1 次，第 2 次收工就放行；次數記不進去也一樣。
- KI-630：電腦忙的時候，收工檢查不再 5 秒就放棄。以前 5 秒查不完，還有事沒做完也照樣收工；現在最多等 15 秒，查到就擋。真的到時間還沒查完，會明講這次沒查。6.0.1+cdx.20 也有這個問題。
- 基板同時修了五種「小事出錯，該擋的就放過」（KI-621、KI-624、KI-625、KI-626、KI-628），這一版一起有，見 `CHANGELOG-upstream.md`。

### 發版前實測

- 真的 Codex（gpt-6.1-terra，力道高）跑一次「幫我設計一套檢查流程」：開頭就說專案裡原有什麼、這次只補什麼，最後一則寫清楚結果和還沒驗的，被停 0 次。第二件「玩家抱怨存檔弄丟」沿用 12-27 較早的試作版（力道中）：有自己提出第三種做法；和 6.0.1 比是平手。每件只跑一次，只能說做得到，不能說 6.1.0 比 6.0.1 好。

### 已知限制

- 175 條危險指令逐條試，沒有全擋：一般設定擋下 126 條。例如用 `curl` 把 `.env` 傳出去、`git commit --no-verify`、`docker system prune`、`git checkout -- 檔案` 都沒擋到（KI-611）。跟 6.0.1（109 條，另有 3 條因為電腦忙沒比到）比沒有變鬆。平常的 19 條停 1 條（沒寫名字的 `git stash`）。這份清單是在 KI-615 修好之前跑的，KI-615 只改等多久，不改判斷。
- 守門是防手滑，不是安全邊界：它看的是 AI 送出的指令，AI 用程式改檔、或改掉守門自己的設定，它擋不完。真的要擋，請用 Codex 官方的沙箱和核准設定。用一般指令改 `.codex/hooks.json` 這類檔，守門擋不住；用改檔工具改會擋。
- 自己剛開的測試工作樹、分支和暫存檔要收掉時，還是會先問你；基板寫的「不用問」在這一版還沒有生效（KI-610）。其中 `git update-ref -d` 刪自己的分支，6.0.1 不問，這一版會問。

### 規則檔改動

- 基板的規則檔照基板 6.1.0 換過（沿用，一字不差），每一份改了什麼看 `CHANGELOG-upstream.md` 的〈規則檔改動〉：`docs/01`、`docs/02`、`docs/03`、`docs/04`、`docs/05`、`docs/06b`、`docs/07`、`docs/08`、`docs/09`、`docs/10`、`docs/11`、`docs/12`、`docs/12a`、`docs/13`、`docs/14`、`docs/15`、`templates/AGENTS.md`、`tools/guard_rules.json`。

### 延後

- 沒擋到的手滑指令（KI-611）和收掉自己的測試工作樹、分支、暫存檔（KI-610），下一版做。

對齊初衷：使用者不用多做事（貼一段話就開始，AI 自己選版本）；初衷 5（成品要真的對：沒測過的寫沒測）。

## 6.0.1+cdx.20 — 2026-12-27

跟上基板 DIRECTOR-WORK 6.0.1（commit `78ba126da4161363771bdaf3563fa0b8add3dfe7`），接著 5.1.0+cdx.19。cdx 沒有發過 6.0.0+cdx.20，所以這一段包含基板 6.0.0 和 6.0.1 兩版的內容。MAJOR：和基板 6.0.0 同一個理由；沒有新的必填欄位，5.1.0+cdx.19 的功能都還在。基板的改動見 `CHANGELOG-upstream.md` 的 6.0.1 段和 6.0.0 段；這裡只寫 cdx 自己的部分。

**這一版多了什麼（簡單說）**

- 同意的紀錄改放在專案的 git 資料夾旁邊，換對話、開工作樹都讀得到；使用者在別處說的「不要」也算數。
- 停下前的檢查改看事實，不再靠字句猜：用日文、西班牙文寫的專案一樣有用。使用者同意的話，可以改成只提醒。
- 推送、刪除這類收不回來的動作，守門認得的寫法變多了（刪資料庫、丟掉沒提交的修改、用鏡像複製刪檔等）。
- 守門 4 秒內沒查完會自己回答「電腦忙，再跑一次」：讀檔和存進度照做，其他先停。以前要等到整步逾時。
- 停下時的語言提醒只說一次。
- 語言檢查只提醒、不擋任何回覆、交件或派工（KI-514）。
- 使用者收回過的那則話，不能再拿來登記同一個動作（KI-509）。
- 在別的對話收回同意時，提醒先列還沒用掉的那幾筆（KI-519）。
- 發版前的雲端測試不重跑同一份檔已經全綠的部分（KI-499、KI-506）。
- 接續進度時一定帶「下一步」和不要重做的清單。
- 安裝後 `DIRECTOR/director_work.json` 的 `hooks` 照這次實際安裝的寫，開著就是 `true`（KI-524）；以前開著也寫 `false`，真的 Codex 裡的模型讀到後以為守門可能沒作用。

**已知限制**

- 問不了使用者：Codex 的 Hook 只能放行或停下，不能跳出詢問。
- 電腦很忙時可能多停一次要你再跑。實測（16 核，塞滿 3 倍的計算加寫檔）守門本身最慢 1.4 秒，沒有碰到 4 秒；更慢的電腦或很大的資料夾沒測過。

**在真的 Codex 裡試過的**（2026-12-27，Windows，Codex 0.180.0，模型 gpt-6.1-terra；使用者的訊息由測試程式經 Codex App Server 送進去，Hook 是裝好的那一套）

- 推送要先有使用者的同意：查不到紀錄時 Hook 擋下；使用者同意後，代理自己記下並推出去。
- 同意用過一次就失效，之後多了提交要重新問。
- 在另一個對話收回同意，那筆紀錄變成不同意，回原來的對話推不出去。
- 收回過的那句話不能再拿來登記。這一項由測試程式在沙箱外直接跑登記指令驗證。
- 刪檔要先有同意：Hook 擋下，代理記下使用者原話後只刪了那一個檔。
- 「用過」「多了提交」「收回後」再推送這三步，Codex 依使用者的話沒有去推；守門會擋，是由測試程式把同一個對話編號、同一條指令直接餵給裝好的 Hook 驗的。

**還沒在真的 Codex 裡試過的**

- Hook 起不來或逾時時由 `onFailure` 停下動作。
- Windows 以外的作業系統、桌面 App 的畫面操作、終端機介面（TUI）。
- 子代理和工作線、MCP 寄送與付款、`--hooks off` 的工具閘門、`codex exec resume` 自動續接。
- 大部分提醒有沒有送到模型（逐列見 `adapters/codex/README.md`）。

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| 基板 6.0.0、6.0.1 的檔案（KI-340～505、508、509、514、518、519、520，含最後一批） | 沿用 | 逐位元組相同，`base_sync_check --strict` 是 PASS |
| KI-372（使用者的同意由代理記錄，程式只查事實） | 改寫 | 判斷沿用基板 `consent.py`；Codex 的對話紀錄格式不同，訊息、編號和「是不是使用者送的」由 `cdx_consent.py` 讀 |
| KI-359（提醒送到模型） | 改寫 | Codex 的 `systemMessage` 只是介面警告，改走 `additionalContext` |
| KI-375（使用者後來又說的話） | 改寫 | 直接讀 Codex 的 rollout，不讀 Hook 交給基板的那份短副本 |
| KI-376（清工作樹前列出會跟著刪的檔） | 沿用 | cdx 沒有自己的清理工具，用基板 `worktree.py` |
| KI-383（從字句猜意思的檢查只提醒） | 沿用 | 已逐項查過 cdx 自己的檢查：只看指令、工具名、路徑和欄位，沒有靠字句擋下的 |
| KI-380（紀錄資料夾是連結時同意照樣算數） | 改寫 | Codex 的紀錄放在 `sessions/`，用同一個 Codex 資料夾的真實位置比對 |
| KI-405、425、426（動作之後的提醒、子代理做太久、看實際動作） | 改寫 | Codex 的 `PostToolUse` 只接改檔工具，放寬會讓 Hook 失去信任；改成下一個動作前從回合紀錄讀剛做完的動作，再交給基板同一支工具 |
| N13 看事實（改了檔之後有沒有跑過） | 改寫 | 判斷用基板 `stop_gate.py`；回合紀錄先由 `cdx_talk.py` 換成它讀得懂的樣子 |
| KI-394（新對話接手檢查）、KI-360（壓縮太頻繁） | 改寫 | 接在 Codex 的 `SessionStart` |
| KI-419（守門壞掉時不放行） | 改寫 | 用基板 `safe_hook_guard.py`；本套件自己的檔案讀不起來時也走同一套小檢查 |
| KI-422（一行退回上一版） | 改寫 | 基板只退工具；`cdxdw.py rollback` 連轉接檔和 `AGENTS.md` 段落一起退 |
| KI-427（紀錄分段讀） | 改寫 | `cdx_usage.py` 逐行讀；117 MB 的紀錄，記憶體最高 484 MB 降到 5 MB，結果一樣（同一台電腦量一次，時間 2.4 秒變 3.9 秒） |
| KI-475（守門太慢時自己回答） | 改寫 | 基板預設 60 秒，Codex 這裡每一步只給 5 秒、永遠輪不到，改成 `--answer-by 4` |
| KI-486（提醒只說一次） | 改寫 | 停下時的提醒由本套件轉送，裡面已有語言那一句，就把 `lang_check` 另存的那一筆拿掉 |
| KI-497（一個對話只用一個名字） | 改寫 | Codex 的紀錄檔叫 `rollout-<時間>-<編號>`，基板拿檔名當對話名字，Hook 拿到的是編號；`cdx_consent.py` 一律換成編號，同一個對話不再有兩筆紀錄 |
| KI-509（收回過的話不能再登記） | 沿用 | `cdx_consent.py` 的記錄走基板同一支 `consent.py`；重測的情況（對話 B 收回、對話 A 引用舊話再登記）加了 cdx 自己的測試，舊版紅、這版綠 |
| KI-514（語言檢查不擋） | 改寫 | 判斷沿用基板 `lang_check.py`；本套件停下時把語言結果變成擋的那一段拿掉 |
| KI-506（轉接層自己的雲端流程不重跑證明過的） | 改寫 | `codex-adapter.yml` 推到 main 時，同一份檔在候選輪跑滿所有機器而且全綠就不再跑，紀錄留那一輪的連結；仍開一台機器查檔案以外的事（基板的標籤） |
| KI-432（Hook 都寫逾時） | 改寫 | 5.1.0 就都寫了 40 秒。沒有改成 60／90 秒：秒數是 Codex 信任的定義的一部分，改了使用者要重新信任。改由啟動檔在 34 秒先回答「電腦忙，再跑一次」 |
| `VARIANT.json` 新欄位（`hook_files`、`consent_command`、`rollback_command`） | 沿用 | 基板印的指令直接是 Codex 能跑的，自己改寫字句的程式拿掉。`scratch_folders`、`read_and_go` 用不到，不填 |
| 讀對話的模組多給 `id_of`、`calls_of`、`same_host` | 改寫 | 照 Codex 的 rollout 格式讀；沒有結束碼的不算通過 |
| 5.1.0 的過渡補丁 `interim_5.1.0/` | 不做 | 基板 6.0.0 已內建，資料夾移除 |

### 行為改變

語言（KI-514）：

- 回覆整段換成別種文字時只提醒一行；以前設定 `po_error` 時停下會先擋一次。舊設定照用。
- 用詞是不是使用者的語言由模型照前後文判斷，不再用字表或詞表。

使用者的同意（KI-372）：

- 刪掉 cdx 自己的「同意」「不要」詞表和動作詞表。推送、標籤、部署、刪除、寄送、付款和改 `AGENTS.md` 都改看紀錄：代理用 `adapters/codex/cdx_consent.py` 記下是使用者哪一則訊息，程式查那則真的存在、是使用者送的、文字沒變、動作和對象一樣。
- 總監照使用者說的話更新初衷卡（`approve --director --quote`，KI-406）在 Codex 也能記；不是他說的話、拿掉必要項目、第一版都不收。
- 推送、發布、刪檔、外掛工具：基板 6.0.0 的守門自己也會問使用者同意過沒有。兩道檢查共用同一筆紀錄，記一次就好；印出來的指令是 Codex 能直接跑的 `cdx_consent.py`。
- 刪檔要寫每個檔的完整名字；用萬用字元的記不了，會說原因（跟基板）。
- 外掛工具由總監登記它會做什麼，登記後照登記的判斷，不看名字（KI-410）。
- 讀不到這個對話的回合紀錄時，核准規格回「未核對」，不算同意；以前只有 Hook 自己的聊天紀錄也算。
- 沒有紀錄時一律停下，並印出代理要跑的指令；使用者不用多做一步。以前「最新一則有沒有某些字」的放行和誤擋都沒了。
- 同意只涵蓋那個指令、那個對象和那個資料夾。MCP 的寄送、刪除、付款只涵蓋那一次的內容，用過就結束。
- 刪檔：要刪的每一項都要列在代理問使用者的那則訊息裡，使用者在那之後回覆；多刪一個、回覆在提問之前、後來又說了話還沒讀，都會停。`*.txt` 這種寫法照當下實際符合的檔案逐項對。使用者不用打檔名。
- 使用者在別的對話收回同意之後，原本的對話再引用同一則舊的話登記會被拒，說明寫他收回時的原話和下一步；他說了話但還沒人記下時，先列出那幾句讓代理讀。「可以推兩次」照舊能登記第二次（KI-509）。
- 使用者之後又說話，動作前停一次列出全文，代理讀完記「仍有效／改了／取消」。
- 由程式送進對話的訊息（`codex exec`、別的代理轉述）不能拿來當同意。工作線和子代理不能自己記。
- 核准規格時，使用者除了卡上那句還說了別的，會先列出全文（`READ_FIRST`），代理讀完加 `--read N`。
- `git branch -d`／`-D`、`git worktree remove` 也要有使用者的同意紀錄；5.1.0 以前在 Codex 只要規格核准過就會直接執行。列出、新增、改名分支和列出工作樹照舊不擋；代理自己開的工作樹也要先問。
- 核准規格（`approve`）不再接受程式送進來的訊息（`codex exec`、別的代理轉述），和推送的判斷一致。
- 修正：核准規格遇到 `READ_FIRST` 時只印「規格關卡沒有結論」；現在印出使用者的全文和下一步。
- 同一個專案也用 Claude Code 開過時，那種格式的對話紀錄交給基板的讀法，兩種都讀得到。
- 電腦太忙、檢查沒跑完時，訊息改成「檢查沒回應，不是不准，請再跑一次」，不再印英文的逾時錯誤。
- `cdx_consent.py` 沒給 `--session` 也會自己找到這個資料夾正在用的對話；同時有兩個在用才要求指定。
- Hook 印出的同意指令都帶上這個對話的 `--session`：同一個資料夾開著幾個對話，照抄也不會被拒。
- 同一個對話不管用紀錄檔名還是編號指定，都是同一筆紀錄；以前用檔名記下的照樣查得到、收得回，也不會被當成「別的對話」的同意（KI-497）。
- `AGENTS.md` 那一段寫出派工的完整指令，以及使用者直接下令的事和小修由總監自己做；字數沒有增加。
- 初衷卡還沒核准時，只讀的 git 指令照跑：`git -C 資料夾 status`、`git ls-remote <遠端名稱>`、`git log --pretty` 等以前會被擋；改設定（`-c`）、寫檔（`--output`）、直接寫網址、別名照舊要等（KI-510）。
- git 太忙沒有回答時停下並請代理再跑一次，不會說成「沒有這個遠端」。
- 強制推送照舊一律不放行。`git reset --hard`、`git clean`、整個資料夾刪除沒有同意照舊擋；跟著基板 6.0.0，使用者同意過、也記了那一次，才放行那一個指令。5.1.0 就算他同意也擋。本機提交和唯讀查詢照舊不擋。

暫停（KI-409）：

- `pause_ctl.py on` 之後，Codex 版真的會擋下新的寫入、執行和派代理；5.1.0 以前按了暫停照樣能改檔。讀檔、查詢、`git commit`、寫續接檔照常。
- 使用者說可以繼續後，主對話自己解除，使用者不用打命令；子代理和工作線不能解除。
- Hook 關閉的專案不會自動擋，已經在跑的程序也不會停（用 `pause_ctl.py stop`）。

提醒（KI-359、KI-375）：

- `PreToolUse` 的提醒改放在模型看得到的 `additionalContext`。舊版放在 `systemMessage`，模型看不到，卻已經記成送達。
- Hook 把回答寫出去之後，才把提醒記成「已送達」；中途結束的下次再送。
- 修正：Windows PowerShell 的主控台是 UTF-8 時，會在交給 Hook 的內容前面多放一個位元組順序記號；以前讀不懂，每個動作都被擋下。現在和沒有記號時的回答一樣；UTF-16 的輸入也一樣讀得懂。
- `Stop` 的提醒（例如使用者的要求還沒生效）在下一次叫用工具、使用者送出訊息或開始對話時送達。
- 停下時的語言提醒、Hook 出錯、稽核或對話紀錄寫不進去、不認得的工具沒記到，以前只有使用者看得到或沒人看得到，現在都送到模型（KI-405）。提醒信箱本身壞掉時，直接寫在當次回答裡。
- 壓縮後原本送兩份的「重讀規則」只留模型看得到的那一份。
- 背景的自動續接沒有完成時，下一個新對話開始會講一次，附最後一行輸出。
- `cdxdw dispatch` 會先查有沒有重複派工、工單有沒有寫現成方案，只提醒；沒查成寫 `NOT_CHECKED`。
- 動作之後的提醒（中途語言、未來時間、沒查重、輪詢、外來文字像指令等）以前在 Codex 完全沒有，現在下一個動作前送到。每一條怎麼送，見 `adapters/codex/README.md`〈提醒怎麼送到〉。
- 子代理做到 150 步或壓縮 2 次，提醒它做完手上這件就交接，總監也會知道（KI-425）。
- `director_work.json` 有填 `audit_log` 時，每個做完的動作都記一行，同樣的呼叫一直失敗會提醒。
- 開新對話時，換手的紀錄對不起來會直接說（KI-394）；續接和壓縮後帶上進度檔的開頭和未完成項目。
- `cdxdw.py dw start`（`dispatch`、`accept`、`wrap`…）：在 Codex 專案用基板 `dw.py` 的入口。直接跑 `dw.py` 也認得 Codex 的 Hook。

說做完之前（N13）：

- 看實際動作：改了檔、之後沒跑過也沒開起來看過、也沒寫「沒測：原因」，擋一次；同一次修改只擋一次。子代理改的也算。貼的輸出或引用的舊檔在這個對話裡從沒出現過，也會停；對話太長只讀到後面一段時不猜，寫 `NOT_CHECKED`。讀不到回合紀錄時寫 `NOT_CHECKED`，不說成有查。

壞掉和退回（KI-419、KI-422）：

- 本套件的檔案讀不起來時，讀檔、`git add`、`git commit` 照常，其他先停並印修復方法。以前 Hook 一死，Codex 就整個放行。檢查的主體搬到 `cdx_checks.py`，`cdx_hook.py` 只剩很小的啟動檔；主體有語法錯誤、空檔、被截斷都會擋下。Hook 設定那一行沒變。
- 檢查 34 秒還沒做完時先停下，說「電腦忙，再跑一次」；以前到 40 秒 Codex 就放行。讀檔和存進度照常。
- `cdxdw.py check-tool` 只是先問，不再把同意用掉。
- 升級時基板要問使用者的事（例如壓縮門檻）會印出來；做到一半的版本把它吃掉了，使用者看不到。
- `cdxdw.py rollback --to PROJECT/DIRECTOR --version 5.1.0+cdx.19 --execute` 一行退回，升級時會印出來。用臨時設定資料夾真的裝過 5.1.0+cdx.19、升到這版、退回、再升一次，四次檢查都能用，Hook 設定檔一個位元組都沒變。

安裝：

- 第一次安裝就建 `DIRECTOR/REQUESTS.md`，並提醒總監看一次功能開關寫在哪裡（KI-347、KI-374）。

### 規則檔改動

- `adapters/codex/README.md`：加上〈使用者的同意怎麼記〉、〈使用者的要求有沒有進成品〉、〈提醒送到模型〉、〈動作之後的提醒〉、〈提醒怎麼送到〉、〈升級和退回〉六段；拿掉「最新一則訊息明說才放行」的舊做法。
- `README.md`：拿掉 5.1.0 的〈防漏查〉段，系列表換成 6.0.1。
- `adapters/codex/README.md`〈4.0 專案轉接〉：語言檢查改寫成只提醒（KI-514）。
- 基板的規則檔改動（和 `CHANGELOG-upstream.md` 6.0.1、6.0.0 段一樣）：
  - `docs/07_quality_gates.md`（KI-502）：發版時看不到雲端綠燈就停，加 `--tests-here` 才在本機跑。
  - `docs/10_lessons_learned.md`（KI-514）：語言那一條改成現在的做法。
  - `PURPOSE.md` 初衷 9（KI-413）：總監和使用者一起把成品想出來，主動查別人怎麼做、提更好的做法和不同意見；以前的規則偏「照他說的做」，成品會被他說得出來的程度限制。
  - `docs/02_work_orders_gates.md`（KI-397）：同一串事手動做到第三次，總監判斷要不要做成固定做法；先查有沒有現成的。
  - `PURPOSE.md` 整份更新：初衷 11 條、核心 12 項。依據使用者 12-22 的決定：改不改由總監依他的需求滾動決定，不必每次等他改；縮小他的最終權力、開始花錢、放寬安全底線仍要他先同意。
  - 規則逐句重看（KI-414）：重複的只留一處，細節搬到用到時才讀的檔；`docs/03_communication.md`、`docs/09_memory.md` 等都有改寫，搬走的逐筆寫在 `tools/KEPT.json`。
  - `docs/02_work_orders_gates.md`：使用者的要求和做過的東西、檢查要說查了什麼、一個修正放進多個版本時的順序、只重跑失敗的和受影響的測試（KI-340～350、KI-368、KI-370）。
  - `docs/04_quota_efficiency.md`：壓縮太頻繁時怎麼調門檻；使用者說額度已刷新時怎麼記（KI-360）。
  - `docs/01_roles_authority.md`、`docs/12_chat_to_product.md`、`docs/12a_before_brief.md`：每一步先想更好的做法；一次問完，每題附為什麼問和建議（KI-468）。限制性規則怎麼寫只留在 `docs/02` 一處，內容沒變。
  - `docs/05_models_effort.md`：模型名稱更新為 Opus 5.6；批次換模型只動要換的那幾條。
  - `docs/06b_on_demand_procedures.md`：程式內的東西怎麼刪、背景工作與等待、使用者的同意怎麼記（KI-351、KI-356、KI-361、KI-364、KI-372）。
  - `docs/06b_on_demand_procedures.md`、`templates/WORK_ORDER.md`：說「沒有／找不到」要寫查了哪裡，影響刪除或重做的換一種方法再查一次（KI-377）。
  - `docs/07_quality_gates.md`：下載、上傳、匯出要看到檔案、大小合理才算完成（KI-378）。
  - `docs/08_safety_rules.md`：核准一次一件、一個對話、12 小時內，做完、取消或東西又改過就結束；程式內的物件也算刪除。
  - `docs/07_quality_gates.md`、`docs/06b_on_demand_procedures.md`、`docs/02_work_orders_gates.md`、`docs/04_quota_efficiency.md`、`docs/14_user_guide.md`：工具細節和檔案清單搬到 `tools/README.md`，一字不改，原處留一句和去處。
  - `docs/12_chat_to_product.md`、`docs/12a_before_brief.md`：核准規格的指令不用再指定對話紀錄檔（KI-352）。
  - `docs/13_bootstrap_details.md`、`docs/15_upgrading.md`：`REQUESTS.md`、過渡補丁怎麼移除、升級後同意要重新記一次。
  - `templates/AGENTS.md`：寫明修缺陷先寫假設再動手；整理規則時漏了這半句，補回來（KI-407）。
  - `tools/guard_rules.json`：G01、G02 改指向 `consent.py`；暫停時放行 `git add` 和 `git commit`（KI-364、KI-372）。

### 從 5.x 升級

- 先照基板 6.0.0 的「從 5.x 升級」做（`CHANGELOG-upstream.md` 的 6.0.0 段），再做下面這些。5.x 的舊設定、舊工單、舊指令照樣能用。
- 印出 `ASK_USER` 時，代理把那幾行一次問完使用者；沒回答就照原本的設定。
- 重跑一次 `cdxdw.py --repo PROJECT install --mode general --execute`（小白模式用 `onboard --execute`），Hook 設定不變。
- 以前在對話裡的同意不會自動帶過來；要用時由代理記一次原來那則訊息，不用再問使用者。
- 5.1.0 時手動放的 `DIRECTOR/tools/local_checks/request_ledger.py` 留著不會重複提醒，移除方法見 `docs/15_upgrading.md`。

從 4.0.0 以前升上來要知道的（基板 4.0.0 的遷移說明，全文在 `CHANGELOG-upstream.md`）：

- 擋不到：用直譯器寫檔（`python -c`、`node -e`）、執行腳本檔、`curl -o`／`curl --output`／`wget -O`／`Invoke-WebRequest -OutFile`、`tar`／`unzip`／`Expand-Archive`、git alias。這些要靠平台的權限設定擋（5.0.0 KI-106：完整清單在 `tools/README.md`「hook 擋不到的寫檔」）。
- B4 的輪數上限（跨工單第 4 輪要先有根因研究）是 ERROR：專案的 guard_check 要跑 `round_check.py --across 舊 新…`（RESUME_STATE 檔或資料夾，舊的在前），只看單一工單查不到跨工單的累計。

### 延後

- 代理讀錯使用者的意思，程式抓不到；原話留在紀錄裡，交件時列出依哪句話做了什麼。
- 動作之後的提醒晚一步：要等下一個動作才看得到；最後一個動作的提醒在下一輪送到。
- 工具輸出裡的密碼，Codex 的 Hook 改不了已經給模型的那份；只有寫進紀錄的那份會遮。
- 啟動檔 `cdx_hook.py` 自己被改壞時，Codex 會直接放行，套件擋不到。它很小，安裝時最後才寫。
- 沒測：真的 Codex 裡模型有沒有收到 `additionalContext`（依官方文件實作，只驗過 Hook 的實際輸出）；純終端機介面（TUI）的使用者訊息欄位，手邊沒有這種紀錄檔。

對齊初衷：初衷 5（成品要真的對：要求追到使用者拿到的版本，提醒真的送出才算送到）；不誤擋（同意不看措辭，本機提交和查詢不擋）；使用者不用多做事（同意過的不重問，紀錄由代理補）。

## 5.1.0+cdx.19 — 2026-12-19

跟上基板 DIRECTOR-WORK 5.1.0（標籤 `v5.1.0`，commit `b60e9b9`）。MINOR：修實際專案用 5.0.1 時遇到的問題，沒有新的必填欄位。基板的改動見 `CHANGELOG-upstream.md` 的 5.1.0 段；這裡只寫 cdx 自己的部分。

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| 基板 5.1.0 的檔案（KI-288～339） | 沿用 | 逐位元組相同，`base_sync_check --strict` 是 PASS |
| KI-299（同意過的 push 由代理執行） | 不做 | cdx 原本就有自己的一套：使用者最新一則訊息同意後，`cdx_hook.py` 就讓代理執行；對話紀錄格式也和基板讀的不同 |

### 行為改變

- 這一版沒有改 cdx 自己的程式。
- 基板另外帶進來的：跨指令顯示密鑰會擋（KI-327）、對話紀錄資料夾是連結也讀得到（KI-329）、`selftest.py --quick`（KI-331）、`migrate_check.py` 升級前先列出要改的地方（KI-332）。
- 基板 5.1.0 帶進來的：完成宣告、機密檢查、刪檔提醒的誤擋減少；MCP 終端工具也會檢查；裝了沒用到的工具會被列出來（KI-319）。

### 規則檔改動

- `docs/06b_on_demand_procedures.md`：補上等待中的項目怎麼寫、完成宣告只擋哪幾種句子、每週重置後的推算、過期計時和時間寫錯的提醒（KI-288、KI-289、KI-322～326）。
- `docs/15_upgrading.md`：升級步驟加上先跑 `migrate_check.py`，並寫明 `selftest.py` 在專案裡只驗安裝（KI-307、KI-331、KI-332）。
- `tools/guard_rules.json`：G01、G02 改成使用者在對話裡同意後由代理執行，強制推送仍然不行（KI-299、KI-328）；G45、G54 加上對話紀錄不能改寫；G50、G51、G57 補上漏掉的密鑰寫法，並拿掉誤擋的情況。

### 從 5.0.1 升級

- 先照 `CHANGELOG-upstream.md` 5.1.0 段的「遷移」做：沒有斜線的路徑範圍變大（只指根目錄就寫 `/src`、`/README.md`），`setup_project_settings.py` 的參數沒作用時結束碼是 1。

### 延後

- 基板延後的項目見 `CHANGELOG-upstream.md`；cdx 自己沒有新的延後。

對齊初衷：初衷 5（成品要真的對：沒有跑過的不能說跑過，裝了沒用的會被指出）；不誤擋；使用者不用多做事。

## 5.0.1+cdx.18 — 2026-12-13

跟上基板 DIRECTOR-WORK 5.0.1（標籤 `v5.0.1`，commit `14483cb`）。PATCH：只修 bug，規則不變，舊檔案和舊設定照樣通過。5.0.0 在 GitHub 的自動測試（CI）上有測試失敗或跑到一半被切斷（本機全過），原因是 GitHub 測試機和本機的環境不同。基板的改動見 `CHANGELOG-upstream.md` 的 5.0.1 段；這裡只寫 cdx 自己的部分。

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| 基板 5.0.1 的檔案（`tools/transcript_audit.py`、`tools/selftest.py`、`tools/REGRESSIONS.json`、`.github/workflows/selftest.yml`） | 沿用 | 逐位元組相同，`base_sync_check --strict` 是 PASS |
| 5.0.0 之後只改測試的基板提交（KI-279：`d7c0ef5`、`60bf7b9`、`392fbed`） | 沿用 | 已包含在 5.0.1 裡，`BASE_COMMIT` 改指 `14483cb` |

### 行為改變

- `selftest_cdx.py`（KI-279）：KI-217／KI-218 測試裡「規則檔名大小寫不同也算同一個」這一例，只在檔名不分大小寫的系統（Windows）才檢查；Linux 檔名分大小寫，原本會失敗。
- 基板 5.0.1 帶進來的：盲審檢查在 Windows 短檔名下不再把包裡的讀取判成包外（KI-280）；CI 時限 Windows 120 分鐘、Linux 60 分鐘；共用測試在 UTC 時區和沒有 git 的步驟也成立（KI-279）。
- 版號、說明頁系列表、`VARIANT_SYNC.md`、`BASE_SYNC.json` 換成這一批：基板 `5.0.1`、本變體 `5.0.1+cdx.18`。

### 從 5.0.0 升級

- 不用做任何事，換上這一版的檔案即可；設定和 hook 不用重新套用。

### 延後

- 沒有新的延後。

對齊初衷：初衷 5（成品要真的對：測試在 GitHub 自動測試和本機都要真的測到，不放寬比對）；不誤擋（短檔名不再讓檢查判錯）。

## 5.0.0+cdx.17 — 2026-12-13

跟上基板 DIRECTOR-WORK 5.0.0（標籤 `v5.0.0`）。基板的改動見 `CHANGELOG-upstream.md` 的 5.0.0 段；這裡只寫 cdx 自己的部分。

- KI-279（發版後）：帶入只改測試的基板提交 `392fbed`：`tools/selftest.py` 的時間測試在 UTC 機器（GitHub CI）也成立；KI-113 測試在沒有公開基板提交 `a046408` 的變體不再跳過，改查手上有的 `80942a9` 的樹；兩個 KI-014 測試在 Linux 不再跳過（改跑同一情況的 POSIX 版）；CI 拿掉 git 的那一步裡，KI-113 與 KI-062 測試改為跳過。`BASE_COMMIT` 跟著改成 `392fbed`。
- KI-021：Hook 認得 Codex 現在的工具名。`wait`、`sleep`、對使用者說話的工具照跑；`spawn_agent`、`send_input` 等開代理或送話給代理的工具核准前等規格。`exec`／`js` 裡寫死的命令逐條當殼層命令查，內含的補丁照路徑查，殼層命令是清單時看真正跑的那段。MCP 工具看名稱的動詞決定：讀的照跑、寫的等規格、寄出／推送／刪除／購買要使用者原話。Hook 不認得的工具照跑，並記進 `DIRECTOR/.dw_state/codex-unlisted.jsonl`（`ALLOW_UNLISTED`）給總監查，不擋。每條擋下規則寫在 `cdx_hook.BLOCK_RULES`，列出目的、為何提醒不夠、合法出口和至少 3 個要放行的例子，測試逐一跑過。
- KI-022：工具路徑的 `check-tool` 跟 Hook 用同一套命令表、受保護路徑和規格關卡，不再只跑基板 `hook_guard`。
- KI-023：核准不用人跑命令。`UserPromptSubmit` 記下使用者打的字；代理跑 `spec_gate.py approve` 時，Hook 拿這個對話 rollout 裡使用者的原話代跑基板 `approve --from-chat`，回 `CDX_SPEC_APPROVAL: PASS`／`FAIL`。代理自己的話、子代理的對話、事後被加進紀錄的行都不算。工具路徑新增 `cdxdw.py approve`，從 `CODEX_HOME` 唯讀取本專案最新的主對話 rollout。
- KI-024：push、tag、publish、刪除、寄出、付款等收不回來的動作，使用者在這個對話最新一則訊息明說才放行；「不要 push」、代理自己說的、更早的訊息都不算。force push 照基板 D01 一律不放行。
- KI-025：`quota --wake --resume` 讀到重置時間後自己排續接：起一個脫離的等待程序，時間到在本專案跑 `codex exec resume`，新排程取代舊的；使用者不用自己打續接命令。
- KI-026：不再出現叫使用者去 **Review hooks** 確認的步驟。`--no-auto-trust` 查到 Hook 未受信任時改走工具關卡（`CDX_HOOK_TRUST: FALLBACK hooks=off`、`CDX_ONBOARD: READY gate=tools`），`--wait` 預設從 120 秒改成 0。
- KI-127：關掉 Codex App Server 時連它開的子程序一起收掉。App Server 開在自己的程序群組，Windows 另放進 Job 物件（關閉即結束整組；建不成時照 KI-199 記下的程序樹收），POSIX 用 `killpg`。舊版只收主程序：`codex.cmd` 開的 node／codex 會留著，留下的子程序還占著輸出管線時，連關閉本身都會卡住。只收自己開的那一組，不碰別的程序。
- KI-066：必讀鏈在 CRLF 取出時也留 2 KB 以上。基板長大後，cdx 的 README 比基板多 190 B，小白必讀鏈照基板 B8d 量法只剩 863 B（基板測試要 1,024 B）。README 改短：沿用上游、拿掉、跨變體借用改成一句；安裝只留指向 Codex 安裝說明的一句，已知限制（已寫在那裡，第三點也已過時）不再重複；啟動提示詞不再規定總監先用哪個工具、回報列哪些標題（工具和 Hook 自己會查規格、記核准原話）。兩種量法（Codex 的 AGENTS.md 段落、基板 B8d）一般和小白鏈都留 2,048 B 以上。
- KI-065 同步：`.github/workflows/codex-adapter.yml` 的工作加上 `timeout-minutes: 30`，卡住的步驟不會等到 GitHub 預設的 6 小時；基板 `test_ki_065` 原本點名 `codex-adapter`，現在通過。
- `tools/REGRESSIONS.json` 加了 cdx 層測試，和基板不同，登記成覆寫（`BASE_SYNC.json`、`VARIANT_SYNC.md`、README〈沿用上游〉），`base_sync_check` 回到 PASS。
- KI-100 同步：`cdxdw` 讀時間改用基板 `_runtime.parse_iso`，和其他 DW 工具同一套規則（Z 或時差、1 到 9 位小數在 Python 3.9 也讀得懂，沒寫時區當 UTC）；舊版在 3.9 讀不了 7 位小數，沒寫時區時當成本機時區。
- KI-095 同步：`cdx_setup` 安裝時也在 `DIRECTOR/` 放一個只寫 `*` 的 `.gitignore`（已有的不動），別的 clone 的 `.gitignore` 少了 `/DIRECTOR/` 那行時，總監資料夾也不會被 git 收進去。舊版只在開 Hook 時經基板 `bootstrap_repo` 寫到，關 Hook 安裝就沒有。
- KI-042 同步（C1A 裁定 13）：Codex Hook 每次擋下都寫出規則代號，最後接 `Allowed:` 和那條規則的合法出口，和基板 `hook_guard` 一樣。讀不出或檢查不了的呼叫原本沒有規則名，現在登記成 `CDX_CANNOT_CHECK`（目的、為何提醒不夠、出口、3 個要放行的反例）。擋下的條件沒變。
- KI-094 同步：`cdxdw prepare` 改用基板 `worktree` 實際開出的資料夾（預設在專案旁的「專案名-wt」，舊的 `../wt` 已有本專案工作樹時沿用；相對的 `--root` 從專案資料夾算）。舊版自己猜 `../wt`，基板改預設後，不帶 `--root` 的 prepare 會在設定 Hook 那步失敗。
- KI-199：App Server 先自己結束時，它開的子程序也收得掉。根因：舊版等 App Server 跑起來才放進 Job，這中間開的子程序在 Job 外；建不成 Job 時靠 `taskkill /T` 從還活著的主程序找子程序，主程序先結束就找不到，子程序變孤兒。現在 Windows 先暫停啟動、放進 Job 再放行（Job 不准脫離，關閉即結束整組）；同時記下整棵程序樹和各自的啟動時間，沒有 Job 時每 0.5 秒補記一次，關閉時照記錄收，啟動時間對不上（PID 已被別人重用）的不碰。只收自己開的程序。真的 `codex.cmd` 程序樹留給 WO-19 由 PO 實測。
- KI-198：Codex Hook 每次擋下都寫一筆稽核紀錄，用基板 `tools/audit_log.py` 的 `decision_entry`／`append_entry`（同一套欄位、雜湊鏈和鎖），檔案和基板執行守衛同一個（`director_work.json` 的 `audit_log`，沒設就是 `<git common dir>/director-audit/{worktree}-{container}.jsonl`）。寫不進去時照樣擋下，只多印一行警告；放行的呼叫不寫、也不因紀錄多擋。基板檢查（`hook_guard`、`usage_line`）擋下的，現在標基板規則代號（如 `D02`、`USAGE_STOP`）和基板給的出口，不再誤標成 `CDX_CANNOT_CHECK`。
- KI-217：Codex 的規則檔（任何一層的 `AGENTS.md`、`AGENTS.override.md`，加上 Codex 全域 `~/.codex/`／`CODEX_HOME` 裡的那兩個）比照基板 G40 保護 `CLAUDE.md`：寫入、搬走、刪除都擋（寫檔工具、patch、程式工具裡的 patch，以及 shell 的 `>`、`mv`、`rm`、`sed -i`、`Set-Content`、`Remove-Item` 等，用基板 `hook_guard` 的同一套路徑比對）。強度從 `guard_rules.json` 的 G40 讀：worker 擋下；總監是 ask，因為 Codex 的 Hook 不支援 ask（會照樣執行），改成使用者最新一則訊息明說「可以，改 AGENTS.md」才放行。新規則 `CDX_AGENTS_MD` 有目的、為什麼提醒不夠、出口和反例（讀、grep、git diff、寫 `docs/AGENTS-notes.md`）。安裝程式自己寫的 AGENTS.md 標記區塊不經過 Hook，照常寫入。
- KI-218：`CDX_AGENTS_MD` 也保護 Codex 設定 `project_doc_fallback_filenames` 列的檔名（任何一層），設定從 Codex 全域的 `config.toml`（`CODEX_HOME`／`~/.codex`）和專案自己的 `.codex/config.toml`（從專案根到目前資料夾）讀。設定不存在、讀不懂或清單是空的，就維持原本範圍，不會因此擋下或報錯。3.11 起用內建 `tomllib`；3.9／3.10 沒有，只用最小解析讀這一個鍵，沒加任何依賴。
- 基板同步（Phase 2）：跟上基板整合線 `v410-b3w` 的 `4144630`（5.0.0 第 3 批 L1～L7、C3W、C3L5B），基板檔逐位元組帶進來，`CHANGELOG-upstream.md` 換成該 commit 的基板 CHANGELOG；`README.md`、`CHANGELOG.md` 兩個覆寫照新基板重審（基板 README 只把「依序讀」改成「讀」，cdx README 本來就沒寫固定順序；基板 CHANGELOG 的改動只在 `CHANGELOG-upstream.md`），`base_sha256` 換新。
- 新增的 19 個測試登記在 `tools/REGRESSIONS.json`（`layer: cdx`），`regress_all.py --layer cdx` 會跑。
- C4V（Phase 2 變體線）KI-251／CDX1：`cdx_hook.BLOCK_RULES` 每條的放行例子欄位從 `allow` 改名 `negatives`（和基板模組同名，每條至少 3 個），加 `false_block_probe(rule_id, negative)`：在暫存專案裡把一個例子送進 `check_tool`（`locked` 當作初衷卡已核准，`said` 當作使用者最新一則話，`CODEX_HOME` 指向空資料夾，不讀本機 Codex 設定），還被擋就回 True。`VARIANT.json` 登記 `block_rule_modules: ["adapters/codex/cdx_hook.py"]`，基板 `rules_purpose_check.py check --tools-dir` 在本 repo 和安裝後的 `DIRECTOR/tools` 都沒有輸出。
- C4V CDX2（KI-249 實測）：寫 `AGENTS.md` 被擋時，第一個訊息是 `[CDX_AGENTS_MD]`，不是基板 G40；實測確認基板 pre-tool 檢查不對 `AGENTS.md` 出 G40，所以沒有 KI-249 的排序問題。`CDX_AGENTS_MD` 加 `refines: "G40"`，兩條同時命中時 `hook_guard.first` 也是 Codex 這條先。
- C4V A2：`VARIANT.json` 加 `hooks`，列出 Codex Hook 的 6 個事件（PreToolUse、SessionStart、PostCompact、SubagentStart、UserPromptSubmit、Stop），各自的檔案、安裝位置 `{director}/adapters/codex/cdx_hook.py` 和修復命令；基板 `doctor` 看得到 Hook 檔不見時報 NOT_ENFORCED，附 `cdxdw.py --repo <專案> install --execute`。
- C4V A5／CDX4（KI-235、KI-247）：`VARIANT.json` 加 `history_writers`，`spec_gate` 知道 Codex 的核准（`cdx_approval.approve`，由 Hook 或 `cdxdw approve` 叫）也會寫 `brief-history/`；核准後的快照照基板記進 `brief-history/HASHES/`，`spec-check` 不報 APPROVAL_BROKEN 或 KI-235 稽核缺口。A6 不用改：對話核准本來就經基板 `approve --from-chat`，核准紀錄會點名 `BRIEF.md@revN`（加測試鎖住）。
- C4V A7：`VARIANT.json` 加 `rule_files`：`AGENTS.md`、`AGENTS.override.md`，加上兩者的 `**/` 形式（Codex 每輪會讀的規則檔）。
- 新增的 9 個測試登記在 `adapters/codex/REGRESSIONS.json`（`layer: cdx`）。基板 KI-138、159、160、161、178、189、190 的測試在本變體 3.11、3.9 各跑一次，23 個全過。
- C4V 補做 KI-161 ④（總監指示，P1 不延後）：Codex 也有 `PostToolUse`，安裝時接上，只對會寫檔的工具（`apply_patch`、`Edit`、`Write`、`exec`、`js`）。補丁（含 `exec` 程式碼裡的補丁）改到規則檔（`AGENTS.md`、`AGENTS.override.md`、config.toml `project_doc_fallback_filenames` 列的檔名，任何一層）時，Hook 用基板 `rule_change.user_rule_edit` 和 `audit_log` 在稽核鏈加一行 `kind=rule_change`（檔名和輸入雜湊，不留內容；Add File 記 added、Delete File 記 removed），和基板 `audit_log.py append` 對 Claude 做的一樣。讀檔、指令、其他檔案、失敗的補丁不記；紀錄寫不進去只印警告。A2 的 `hooks` 清單因此是 7 個事件。測試 `test_ki_161_rules_file_edit_logged_after_the_tool`。
- C4V 補做 KI-190（總監指示）：`cdx_usage.py` 加上基板讀取器介面（`read_messages`、`usage_calls`、`TOOL_MAP`），基板 `quota_report.py --reader adapters/codex/cdx_usage.py --transcript <Codex sessions 資料夾>` 現在出報告（exit 0），不再是 exit 2。舊版載入時就要 `runtime`，用路徑載入會失敗，也沒有 `usage_calls`。每個 `token_usage_record` 算一次呼叫（同一個 response_id 只算一次；舊格式改看總量有變的 `token_count`）；Codex 把讀快取和寫快取算在 `input_tokens` 裡，這裡先扣掉再分別算；不是使用者本人開的對話（子代理）算子代理；`exec` 程式碼裡的 `tools.NAME(...)` 各算一個工具，跑測試、等待照基板分類。`read_messages` 給使用者打的字和助理的文字，子代理對話裡的都標成 system。測試 `test_ki_190_quota_report_reads_codex_rollouts`。
- C4S 同步基板：改跟 5.0.0 第 4 批基板 C4B 加 KI-270～KI-275 修正（`v410-b3w` 的 `71bd323`；先同步到 `4376dd6`，再補 `3adf6ab` 的 `guard_check.py`、`selftest.py`、`REGRESSIONS.json`，`f45b7e7` 的 `rules_registry.py`、`selftest.py`、`REGRESSIONS.json`，`0431d6a` 的 `setup_check.py`、`selftest.py`、`REGRESSIONS.json`，`e791ab0` 的 `setup_check.py`、`selftest.py`、`REGRESSIONS.json`、`schemas/director_work.schema.json`，和 KI-275（`5ff915e`～`71bd323`）的 `setup_check.py`、`selftest.py`、`REGRESSIONS.json`、`schemas/director_work.schema.json`、`director_work.example.json`），共 16 個 tools 檔、`director_work.example.json` 和 `CHANGELOG-upstream.md` 逐位元組照抄，`BASE_SYNC.json` 記新的 `base_commit`。
- 再跟上基板 v410-b3w `9073b4e`（C4 帳本 red/green：`known_issues_check.py` 認證據格寫的回歸測試名；`regress_all.py --ledger` 對 `red:N/A（理由）`＋`green:N/A（理由）` 的列不要求登記測試；REGRESSIONS.json 補 10 個 KI），四個工具檔逐位元組照抄。
- 再跟上基板 v410-b3w `92ff40e`（C4：`regress_all.py` 判斷測試有沒有被 main() 跑時，也讀 main() 呼叫的同一檔函式，`all_groups()` 裡的測試不再誤報 REG_NOT_IN_SUITE），兩個工具檔逐位元組照抄。
- 再跟上基板 v410-b3w `a9fb599`（C4 全套測試：`quota_report.py --help` 在非 UTF-8 主控台可用、`hook_guard.py` 決定 JSON 只在一處寫、R-05 文件檢查跟上 KI-162 字句），三個工具檔逐位元組照抄。
- C4S KI-260：`VARIANT.json` 加 `agent_tools: [{"tool": "spawn_agent", "prompt_field": "message"}]`，拿掉轉接器自己轉提醒的 `cdx_lifecycle.agent_hints`（和 `cdx_hook` 裡接它的那段），H-182 只由基板給，不再有兩套。測試 `test_ki_260_spawn_agent_hint_from_base_agent_tools`。
- C4S A9（KI-187、KI-192）：新檔 `adapters/codex/RULES_REGISTRY.json`，Codex Hook 的 6 條擋下規則（`CDX_SPEC_BEFORE_LOCK`、`CDX_IRREVERSIBLE`、`CDX_PROTECTED_PATHS`、`CDX_AGENTS_MD`、`CDX_COMPOUND`、`CDX_CANNOT_CHECK`）各登記一列 `form: block`。目的、為什麼不能只提醒、3 個以上反例、合法出口照舊寫在 `cdx_hook.BLOCK_RULES`，基板 `rules_registry` 從 `block_rule_modules` 讀到並確認齊全。列的 `enforced_by` 寫 `cdx_hook.py` 的函式和 `selftest_cdx.py` 的測試名（基板 KI-272 起認 unittest 類別方法）。測試 `test_ki_187_192_a9_block_rows_registered`。
- C4S KI-273：`VARIANT.json` 不加 `config_keys`。cdx 自己的程式只讀 director_work.json 的 `mode`、`language`、`runtime`、`audit_log`，都是基板已認得的 key；寫入的新設定照抄基板的 `director_work.example.json`，沒有 cdx 自己的 key。C4S-2（KI-275）照舊不加：基板新認得的 9 個頂層 key 和 5 個 release key，cdx 程式都不讀；`adapters/codex` 也沒有 CONFIG_KEYS／RELEASE_KEYS 副本，不用補。

跟隨基板 5.0.0 改到的規則檔：docs/02、docs/04、docs/06b、docs/07、docs/10、docs/11、docs/12、docs/12a、docs/14、docs/15、`templates/AGENTS.md`、`guard_rules.json`。改了什麼見 `CHANGELOG-upstream.md` 的 5.0.0 段；變體自己的改動在上面各段。

對齊初衷：使用者只在對話裡說話，其餘由代理做完；擋下的只有危險動作。

### 行為改變

- KI-248：Codex Hook 擋下時的訊息格式跟 4.0.x 不同。4.0.x（cdx.15、cdx.16）只寫原因，沒有規則代號；5.0.0 起和基板 `hook_guard` 一樣寫成 `[規則代號] 原因. Allowed: 合法出口`，例如 `[CDX_AGENTS_MD] … Allowed: …`，基板規則擋下的標基板代號（`[D02]`、`[USAGE_STOP]`）。比對舊訊息原文的腳本或文件要改成看開頭的 `[代號]`。建置中短暫用過的 `原因［代號］ Allowed: …` 全形括號版沒有發版。
- KI-246：`runtime.git` 原本丟掉所有 `GIT_*` 環境變數，連 `GIT_CONFIG_GLOBAL`／`GIT_CONFIG_SYSTEM`／`GIT_CONFIG_NOSYSTEM` 也丟，所以 cdx 自測吃到本機 `~/.gitconfig`（簽章、hooksPath、範本），基板 KI-062 的隔離沒有作用。現在留這三個（只決定讀哪個設定檔），`GIT_DIR`、`GIT_WORK_TREE`、`GIT_CONFIG_COUNT`／`KEY_n`／`VALUE_n`／`PARAMETERS` 照舊丟掉；`selftest_cdx.py` 開頭也跑基板 `seal_git_env`。有設這三個變數的使用者，cdx 工具裡的 git 現在照它們讀設定。
- C4V A4（L4 第 7 點，KI-256）：安裝寫 `.gitignore` 改用基板 `_runtime.ensure_gitignore`：只補缺的行，留住檔案原本的 BOM 和 CRLF。舊版一律用 LF 接在後面，CRLF 檔會變成混用換行。`DIRECTOR/.gitignore` 已存在時照舊不動。
- C4V A8、C4S（KI-260）：Codex 用 `spawn_agent` 開子代理時，訊息沒寫回覆語言會收到基板 H-182 提醒（放在 `systemMessage`）。4.0.x 收不到：基板 `rule_hints` 原本只看 Agent／Task 工具。5.0.0 起 `VARIANT.json` 的 `agent_tools` 告訴基板 `spawn_agent` 的提示詞在 `message` 欄，提醒由基板 `hook_guard` 給，和其他規則提醒走同一條路。只是提醒，不影響放行。C4V 時是轉接器自己轉（`cdx_lifecycle.agent_hints`），被擋或要詢問的呼叫不加；C4S 拿掉自己轉的那段後，被 Codex Hook 擋下的呼叫也照樣帶著提醒，因為基板印出就算提醒過，不帶上就會漏掉。
- C4V KI-161：安裝後的 `.codex/hooks.json` 多一個 `PostToolUse` Hook（只對寫檔工具）。補丁改到規則檔時稽核鏈多一行 `kind=rule_change`，不擋任何動作。新加的這個 Hook 也要經 Codex 信任：重跑 `onboard --execute` 時照舊查信任狀態，未受信任就照 KI-026 改走工具關卡。

### 從 4.x 升級

- 先照基板 5.0.0 的「從 4.x 升級」做（`CHANGELOG-upstream.md` 的 5.0.0 段），再做下面變體自己的步驟。
- 已導入的專案重跑 `onboard --execute`（新檔 `cdx_approval.py` 會裝進 `DIRECTOR/adapters/codex/`）。
- 原本用 `--no-auto-trust` 等使用者確認 Hook 的：現在不再等，直接改走工具關卡；要等就明確加 `--wait N`，結束碼由 3 改成 0。
- 原本由使用者本人執行的 `spec_gate.py approve` 和 push：改成使用者在對話裡說一句，代理去跑。

### 延後

- 沒有（已知問題總表沒有未結的列）。

### 經決定延後或不做（總表已關閉）

5.0.0 發版時，已知問題總表 278 列中 271 列已完成並附修前失敗、修後通過的證據；下面 7 列依決定表延後或不做，在總表裡已關閉：

- KI-027（P0，延到下一版）：cdx 在真實 Codex Desktop 上的實測還沒做（hook 自動信任、真實對話、Stop hook 路徑、hook 逾時加長後要不要重新信任、workspace-write 沙箱會不會擋寫設定）。目前只用合成輸入驗過。
- KI-149、KI-150、KI-151（P2，延到下一版）：一個使用中的專案同步 4.0.x 的剩餘工作：一份提案和 BRIEF 定稿、容器登入與小工單實測、一條被引用規則的出處補寫和它的回歸測試。
- KI-278（P2，延到 5.0.x）：實跑發現三處說明不足：`stop_gate wake --write` 會直接建立作業系統排程，指令旁沒寫明；手動刪掉 `.dw_state/wake_os.json` 後要重跑才恢復狀態；cld 的 brief 沒經過 spec_gate 時顯示 UNVERIFIED，但沒寫下一步。三項都不影響安全。
- KI-131、KI-144（P2，不做）：`trace_report --impact` 和 OTel gen_ai 欄位，評估後決定不做。

## 4.0.1+cdx.16 — 2026-12-05

- 跟上基板 4.0.1（PATCH，公開發版 commit `6ed4b2d`，標籤 `v4.0.1`）：基板 4.0.1 的 `tools/selftest.py`、`tools/container/run_worker.sh`、`tools/container/worker_clone.sh` 逐位元組帶進來，CI 修正還沒發版時暫時加的這三個覆寫拿掉，現在和基板相同。4.0.0+cdx.15 的基板共用測試流程在 GitHub 的 Windows 測試機上失敗（Codex adapter 流程是綠的，本機全過），就是這三檔修好的；修了什麼見 `CHANGELOG-upstream.md` 的 4.0.1 一節：Git Bash 暫存資料夾改用 `cygpath -m "$TEMP"`、container 測試用 `os.path.samefile` 比資料夾、B8g 突變測試只在 PATH 找程式、dns_allow 要 UDP 和 TCP 都綁得到。
- `BASE_VERSION` 改成 4.0.1；`BASE_SYNC.json` 的 `base_commit` 和 `VARIANT_SYNC.md` 的 `BASE_COMMIT` 改成公開基板標籤 `v4.0.1` 指向的發版 commit `6ed4b2d`；`CHANGELOG-upstream.md` 換成基板 4.0.1 的；`README.md`、`CHANGELOG.md`、`VERSION` 三個覆寫照基板 4.0.1 重審（基板只改了版號、系列表和 CHANGELOG），`base_sha256` 換新。
- 根目錄 README 系列表改成目前版號：基板 `4.0.1`、cld `4.0.1+cld.4`、dsh `4.0.1+ds.10`、cdx `4.0.1+cdx.16`、agy `4.0.1+agy.9`。
- 免手動已在 4.0.0+cdx.15 發過，這一版沒有新的改動。

對齊初衷：成品要真的對（初衷 5），測試在 GitHub 自動測試和本機都要真的測到，不放寬比對。

### 升級

- 從 4.0.0+cdx.15 升上來：基板 4.0.1 不用做任何事（見 `CHANGELOG-upstream.md` 的 4.0.1「遷移」）；cdx 也沒有要做的。

## 4.0.0+cdx.15 — 2026-12-05

- 小白導入不再要使用者自己確認 Hook：`onboard --execute` 經 Codex App Server（`hooks/list`、`config/batchWrite`）自動信任本套件自己裝在本專案 `.codex/hooks.json`、定義和套件一致、狀態是 `untrusted` 的 Hook。寫之前先把使用者層 `config.toml` 備份成 `config.toml.cdxdw-trust-<時間>.bak`，寫完開新的 App Server 再確認，印 `CDX_HOOK_TRUST: TRUSTED n=<數量> backup=<路徑>`。使用者自己的、外掛的、`modified` 的 Hook 一律不動，逐筆印 `CDX_HOOK_TRUST: UNTOUCHED`。
- 自動信任不成時（App Server 起不來、這版 Codex 不支援、寫入被拒、本套件的 Hook 是 `modified`、專案資料夾還沒在 Codex 設為信任），印 `CDX_HOOK_TRUST: FAILED reason=…`，自動改走工具關卡（同 `--hooks off`），印 `CDX_ONBOARD: READY gate=tools`。
- 新增 `onboard --no-auto-trust`：退回 cdx.14 的做法，由使用者在 Desktop **Review hooks**（CLI `/hooks`）確認。
- 開始提示詞寫明「同意代理信任本套件自己安裝的 Hook（只限這些，寫前先備份設定）」，這句就是同意，不再另外問；指令由代理自己跑。README 和 Codex 轉接說明裡要使用者開終端機、自己拆命令或手動續接的句子，改成代理自己做；做不到的（發布、推送、核准快照）在對話裡說明，由使用者本人處理。
- Hook 拒絕複合命令時的訊息改成「請拆成單一命令分次執行」，和發布、管理類指令的訊息分開。
- `BASE_SYNC.json` 的 `base_commit` 和 `VARIANT_SYNC.md` 的 `BASE_COMMIT` 改成公開基板標籤 `v4.0.0` 指向的發版 commit `a046408`（內容和 `80942a9` 相同），CI「Check frozen base」不再因 commit 不同而失敗。
- 自動信任只用隔離的 `CODEX_HOME` 和合成的 App Server 驗過；真實 Desktop 會話（含工作區沙箱能不能寫使用者層設定）未實測。

對齊初衷：使用者最多在對話裡回一句「好」，其餘由代理做完。

### 升級

- 已導入的專案重跑 `onboard --execute` 即可，會自動信任還沒信任的本套件 Hook，並先備份設定；不要自動信任就加 `--no-auto-trust`。

## 4.0.0+cdx.14 — 2026-12-05

- 合入 DIRECTOR-WORK 4.0.0 凍結基板 `80942a9`（含 B9a～B9e 的防護、搶鎖、worktree、stop_gate、worker_clone 匯入修正，以及 git 失敗不再被當成答案、不再用可能被重用的 PID 結束程序，見 `CHANGELOG-upstream.md`）。依基板遷移指引升級既有工單及語言設定。
- `tools/selftest.py` 改回和基板逐位元組相同：基板已修好 Linux 路徑與警告輸出，Codex 不再另行覆寫。
- Codex 專案接上語言、呼叫前和回覆結束檢查，以官方額度欄位安排下次查核。安裝與替代流程見 Codex 轉接說明。
- 小白導入預設改成安裝專案 Hook。第一次要在 Desktop 的 **Review hooks**（CLI 用 `/hooks`）確認信任；Desktop 這一步還沒實測。要沿用 3.0 的舊行為（只用工具關卡），用 `onboard --hooks off --execute`。對既有專案重跑 `onboard --execute` 會把它改成 Hook 開啟。
- 總監的 `apply_patch` 改成逐檔檢查：Hook 拆出補丁裡每個路徑，各自交給基板 `hook_guard`，任一個被擋就整筆擋。`director_may_write` 內的檔案放行，產品檔照擋。相對路徑以 Hook 的 `cwd` 解析。
- Hook 逾時改成 40 秒，大於內部檢查的最壞加總（呼叫前 24 秒、結束 14 秒）。讀取類工具（含 `view_image`）照跑 `hook_guard`，不查用量線和規格關卡；MCP 工具維持拒絕。這次改了 Hook 登記，已啟用 Hook 的專案重裝後，看到 `REVIEW_REQUIRED` 就重新確認信任。
- `rules-loaded` 在紀錄沒寫入時不再印 `RECORDED`，改以非零結束。
- 新增根目錄 `VARIANT_SYNC.md`（基板 `docs/15_upgrading.md` 要求），記跟隨的基板 `4.0.0`、凍結提交 `80942a9` 和覆寫表，用 `tools/base_sync_check.py --sync --latest <基板> --strict` 檢查。
- 發布、管理類命令只比對命令本身，不看引號內文字，`git commit -m "release notes"` 放行。複合命令和含 `$` 的 PowerShell 照舊拒絕，原因和繞法寫在 README 已知限制。
- `git stash`、`git tag`、`git config`、`git clean` 改照基板 `hook_guard` 的判斷：`git stash list`、`git tag -l`、`git config --get`、`git clean -n` 這類只讀的寫法放行，寫入的寫法照樣交給操作者。`git push --dry-run` 仍交給操作者。
- 回覆結束檢查（N13）讀得懂 Codex 回合紀錄：先把 rollout JSONL 轉成 `stop_gate` 讀得懂的格式。這一輪從 `task_started` 起算，只有工具真正的輸出算數，助理自己寫的文字和程式碼區塊不算。格式依本機 rollout 檔的欄位結構實作；真實會話的 `Stop` Hook 會不會帶紀錄路徑，留待交接實測。沒帶路徑時退回 `stop_gate` 原本的時間窗做法，也可以用 `check-stop` 自己帶 `transcript_path`。細節見 Codex 轉接說明。

對齊初衷：先查現成方案，讓使用者看得懂回覆，也能從可核對的紀錄繼續工作。

### 升級

- `hooks.json` 的 Hook 逾時從 12 秒改成 40 秒。已啟用 Hook 的專案重裝後要重新確認信任（Desktop 的 **Review hooks**，CLI 用 `/hooks`）；Desktop 這一步未實測。

## 3.0.0-cdx.13 — 2026-12-04

- 小白模式由總監自動安裝並驗證工具關卡、專案規則和續接技能，當輪開始談需求或從既有斷點接手。原生 Hook 保留為選用功能，明確啟用時由宿主確認信任。
- 預設代裝只更新專案工作檔。保留既有宿主設定、初衷、工單與交接紀錄。舊版已登記的 cdxdw Hook 會依更新後的小白安裝狀態直接返回，受管派工仍查規格關卡。
- 已在 Windows Codex Desktop 視窗的隔離專案驗證。送出一則聊天指令後，總監完成代裝、取得 `CDX_ONBOARD: READY`，同輪讀回斷點。全程無需點信任、開設定或再傳訊息。

對齊初衷：小白從聊天直接開始，保留需求核准、派工、交付檢查和交接證據。

## 3.0.0-cdx.12 — 2026-12-04

- 小白模式直接使用本機工具關卡。安裝、派工工作樹與交接沿用同一個 Hook 選項，升級時清除安裝器生成的舊 cdxdw Hook。
- 依 cld 的啟動流程補齊模式、續接、檔案閱讀、建置、權限、回報與開工條件。從現有專案接手時沿用已確認的需求、待決與斷點。

- CI 依基板版號取得上游 tag 並核對凍結 SHA。修正 Linux 全量測試夾具的絕對路徑與非 UTF-8 診斷輸出。

對齊初衷：同一輪進入需求或續接，並保留 PO 確認與驗收證據。

## 3.0.0-cdx.11 — 2026-11-28

- 從 2.6.0-cdx.10 接續序號，使用 DIRECTOR-WORK 3.0.0 凍結基板 `0e9ae22`。核准前，Codex 專案 Hook 會對收到的產品寫入、開工作樹及派工呼叫查規格。核准後，命令攔截依指定規則，其他 Git 操作仍由 `AGENTS.md` 與操作者把關。
- `AGENTS.md`、Codex Hook、本機安裝、Desktop 隔離工作樹接手、原生 Review 實際隔離檢查放在 Codex 層。核准快照、工單、CANDIDATE_HEAD、交付證據、交接清單改接共用程式。
- README 按新增、沿用上游、拿掉三段列差異。轉接層回覆不完整、缺結束碼或逾時會擋下。基板有完整獨立上游紀錄 `CHANGELOG-upstream.md`。

對齊初衷：縮短每輪需要讀的內容，讓中斷後能從紙面紀錄接手。規格與交付證據的關卡跟著候選走，最後由 PO 看成品裁定。

### 遷移

先備份舊紀錄，確認採用後再把初衷卡、工單、原始回覆、決策和可核對的證據搬進專案的 `DIRECTOR/`。以新版安裝器補上工具、Hook 與 INDEX，由使用者重新確認新版需要的欄位。以 `handoff.py` 重建交接清單。不同格式的舊收據留作歷史查閱。

### 延後

- 換手測試的真實跨平台路線（DW→cdx、cdx→DW、DW→dsh、DW→agy，R5／C3）：基板只放工具、範本和自動測試（`test_handoff_300` 用假的答案檔驗計分）。真的換平台要在 Codex、DeepSeek、Antigravity 上開對話，屬於各變體的工作，所以在各變體發版前跑，結果記在那一版的 CHANGELOG。同平台換帳號也一樣。
- CI 收據（C5）：留到 3.0.x。理由：cdxdw 的做法要讀 GitHub 的 CI run、attempt 和 workflow 指紋，綁在它自己的整合狀態機上（`cdx_work.py`），抽成平台無關又預設關閉的選項，要先定好收據格式和沒有 CI 的專案怎麼辦；這次硬做只會多一份沒人用的檢查。現在的替代：`delivery.py` 記交付 SHA，`gate_check --final` 核對。
- 整合試跑（C6）：留到 3.0.x。理由：兩張以上工單合起來試跑，要先有合併順序和衝突的規則，cdxdw 的版本同樣綁在它的狀態機上；基板目前只有單張工單的候選 commit 和證據，先不加新的必讀步驟。現在的替代：總監把要合的分支開在一個整合 worktree（`worktree.py open`）照常跑 CHECKS。

### 第二次基板凍結（9b10371）

| 上游項目 | 怎麼處理（沿用／改寫／不做） | 理由 |
|---|---|---|
| B1 候選差異 | 沿用 | 共用範圍檢查讀候選提交 |
| B2 E2E 失敗訊號 | 沿用 | 共用 final 辨識失敗 |
| B3 推送交付 SHA | 沿用 | 基板綁實際交付版本並查遠端是否變動 |
| B4 範圍大小與保護測試 | 沿用 | 工單或專案設定啟用 |
| B5 發版更新描述 | 沿用 | 由基板流程管理 |
| B6 README 與基板同步檢查 | 沿用 | adapter 的舊同步入口改為轉呼叫 |
| B7 系列 README | 改寫 Codex 入口 | 保留五版對照和平台已知限制 |
| B8 工單報告骨架 | 沿用 | 共用 gate_check 產生 |
| B9 共用隱私規則 | 沿用 | 檢查合併成一套 |
| B10 打轉狀態 | 沿用 | 狀態頁讀共用工具 |
| B11 選用安裝與派工表 | 沿用 | Codex 安裝省略標為 Claude 選用的工具 |
| B12 舊 E2E 開關 | 沿用 | 基板預設維持嚴格 |
| B13 根目錄忽略規則 | 沿用 | 使用基板修好的斜線錨定處理 |
| B14 變體序號 | 沿用 | cdx.11 接 cdx.10，回退與跳號由基板擋 |
| B15 預設強度 | 沿用 | Codex VARIANT.json 宣告 standard |
| B16 自檢上游辨識 | 沿用 | 移除自檢覆寫 |
| B17 進展與重試判斷 | 沿用 | 使用基板打轉分析 |
| B18 機械派工 effort | 沿用 | 共用派工表接收 off |
| B19 必讀鏈加入平台規則 | 沿用 | 一般和小白一起量 AGENTS.md 的 DW 段落 |
| 小修：重建來源 | 沿用 | 共用報告顯示實際工具 |
| 小修：待決題號 | 沿用 | 網頁題保留 CH 編號 |
| 小修：非 UTF-8 主控台 help | 沿用 | 由共用工具處理 |
| 小修：變體 README 自檢 | 沿用 | 共用自檢依實際 checkout 判斷 |

### 第一次凍結的上游逐項處理

| 上游項目 | 怎麼處理 | 理由 |
|---|---|---|
| `tools/_common.py`（G1） | 沿用 | 共用規則、工具及自檢 |
| `_common.exit_code_from`／`gate_status`（G2） | 沿用 | 共用規則、工具及自檢 |
| `tools/bootstrap_repo.py`（D6，取自 dshdw） | 沿用 | 共用規則、工具及自檢 |
| `memory_size_check --chain FILE...`（D4，取自 dshdw） | 沿用 | 共用規則、工具及自檢 |
| `_common.usage_number`／`usage_numbers`／`usage_partial`／`partial_line`（D7，取自 dshdw ds.7） | 沿用 | 共用規則、工具及自檢 |
| `usage_report`、`usage_mix`（D7） | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_usage_partial_300`（D7） | 沿用 | 共用規則、工具及自檢 |
| `tools/safety_gate.py`（D1，合併 dshdw ds.7 和 agydw） | 沿用 | 共用規則、工具及自檢 |
| `gate_check --order`／`--match`（D1） | 沿用 | 共用規則、工具及自檢 |
| `setup_check`（D1） | 沿用 | 共用規則、工具及自檢 |
| `templates/WORK_ORDER.md`（D1） | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_safety_gate_300`（D1） | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_gate_fail_closed_300`（G2） | 沿用 | 共用規則、工具及自檢 |
| `tools/spec_gate.py`（R6、R7、C1，硬底線） | 沿用 | 共用規則、工具及自檢 |
| `templates/BRIEF.md` | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_spec_gate_300` | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_director_in_project_300`（R3、G4） | 沿用 | 共用規則、工具及自檢 |
| `tools/handoff.py`（R5、C3，取自 baton 的做法） | 沿用 | 共用規則、工具及自檢 |
| `templates/DIRECTOR_HANDOFF.md`（R5、C10） | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_handoff_300`（R5、C3、C10） | 沿用 | 共用規則、工具及自檢 |
| `tools/delivery.py`（C2 硬底線、C4，取自 cdxdw 的交付合約和驗收紀錄，簡化成平台無關的一個檔） | 沿用 | 共用規則、工具及自檢 |
| selftest 新增 `test_delivery_300`（C2、C4） | 沿用 | 共用規則、工具及自檢 |
| `tools/worktree.py`（D3、G6，取自 dshdw 的 worker worktree 和 cwd 檢查） | 沿用 | 共用規則、工具及自檢 |
| `tools/install.py`（C7） | 沿用 | 共用規則、工具及自檢 |
| `templates/VARIANT_README.md`（D8、G8） | 改寫平台入口 | 共用規則原樣保留，Codex README 量在上限內 |
| selftest 新增 `test_worktree_300`、`test_loop_wait_tools_300`、`test_install_300`、 | 沿用 | 共用規則、工具及自檢 |
| `docs/13_bootstrap_details.md`、`docs/14_user_guide.md`（plan 6.9-2、G5） | 沿用 | 共用規則、工具及自檢 |
| 「隔離要能驗證」（C8，原理）：併進 `docs/07` 盲審稽核那一行，沒有新條目；各平台的檢查程式留在 adapter（cdxdw 已有） | 沿用並提供實測 | 保留 Codex sandbox 與 Review 隔離檢查 |
| `gate_check --final`（C2，硬底線） | 沿用 | 共用規則、工具及自檢 |
| `setup_project_settings` 的 `NOT_IGNORED`（D6） | 使用 Codex 轉接 | 保留上游檔，實際由 Codex Hook 或本機工具接手 |
| agy adapter（G2，agy P0，`build/agy-base` 另一個 repo） | 使用 Codex 轉接 | 保留上游檔，實際由 Codex Hook 或本機工具接手 |
| `gate_check --final`（D2，取自 dshdw，硬底線） | 沿用 | 共用規則、工具及自檢 |
| `gate_check --order`／`--match` 的 Standard／Strict 工單（D1，預設強度 standard） | 沿用 | 共用規則、工具及自檢 |
| `line_brief`（G1） | 沿用 | 共用規則、工具及自檢 |
| `line_brief --log-lines 0`（G1） | 沿用 | 共用規則、工具及自檢 |
| `gate_check --hash`（R6） | 沿用 | 共用規則、工具及自檢 |
| `dispatch_check --log`（R6） | 沿用 | 共用規則、工具及自檢 |
| 總監資料夾的位置（R3、G4）：預設從 repo 外（`<WS>/DIRECTOR/`）改成專案資料夾裡的 `<REPO>/DIRECTOR/`，但不進 git | 沿用 | 共用規則、工具及自檢 |
| `loop_guard`（D5） | 沿用 | 共用規則、工具及自檢 |
| `transcript_audit`（C9） | 沿用 | 共用規則、工具及自檢 |
| 必讀瘦身（plan 6.9-2、G5、R4、D9） | 改寫平台入口 | 共用規則原樣保留，Codex README 量在上限內 |
| `release.py`（plan 6.9-3） | 沿用 | 共用規則、工具及自檢 |
| `gate_check --po-acceptance` | 沿用 | 共用規則、工具及自檢 |
| `round_check`：空檔，或不是 UTF-8 的檔，從 `ROUNDS: PASS` 改成 FAIL（`INVALID empty file`／ | 沿用 | 共用規則、工具及自檢 |
| `memory_size_check` | 沿用 | 共用規則、工具及自檢 |
| `audit_log verify` | 沿用 | 共用規則、工具及自檢 |
| `dispatch_check --log` | 沿用 | 共用規則、工具及自檢 |
| `setup_check`：目標檔不是 UTF-8 時，從 traceback 改成一行 `INVALID not UTF-8 text`（FAIL） | 沿用 | 共用規則、工具及自檢 |
| `delete_guard` | 沿用 | 共用規則、工具及自檢 |
| 幫到誰：總監和 worker | 沿用 | 共用規則、工具及自檢 |
| Desktop：都是本機命令列工具，沒有新的每輪步驟 | 沿用 | 共用規則、工具及自檢 |
| 服務的初衷 | 沿用 | 共用規則、工具及自檢 |
| 核心：每輪必讀沒有變長；只用標準庫；git 只讀 | 沿用 | 共用規則、工具及自檢 |
| 舊檔案和舊指令：照常的檔案照樣通過 | 沿用 | 共用規則、工具及自檢 |
| P1-1、P2-2 `spec_gate approve` | 沿用 | 共用規則、工具及自檢 |
| P1-2 `spec_gate` | 沿用 | 共用規則、工具及自檢 |
| P1-3 `worktree.py open` | 沿用 | 共用規則、工具及自檢 |
| P1-4、P1-5、P1-6、P2-6、P2-7 `delivery.py` | 沿用 | 共用規則、工具及自檢 |
| P1-7、P2-13 `handoff.py` | 沿用 | 共用規則、工具及自檢 |
| P1-8、P2-3 `safety_gate` | 沿用 | 共用規則、工具及自檢 |
| P2-1 `spec_gate` | 沿用 | 共用規則、工具及自檢 |
| P2-8 `gate_check --hash` | 沿用 | 共用規則、工具及自檢 |
| P2-10 `bootstrap_repo.py` | 沿用 | 共用規則、工具及自檢 |
| 5-2（裁定為 P1）小白模式必讀鏈 | 沿用 | 共用規則、工具及自檢 |
| 5-1、5-3、5-4、5-5 文件 | 沿用 | 共用規則、工具及自檢 |
| 隱私（裁定）：新增 `tools/privacy_scan.py` 和 `tools/privacy_allow.txt` | 沿用 | 共用規則、工具及自檢 |
| 最終驗收（C2、C4）：最終裁決前跑  | 沿用 | 共用規則、工具及自檢 |
| 安裝（C7）：`DIRECTOR/tools/` 改用 `install.py install --to <WS>/DIRECTOR/tools --execute` 安裝和升級（BOOTSTRA | 沿用 | 共用規則、工具及自檢 |
| 讀法（G5）：已在跑的總監不用改檔；下次恢復照 README 新的第 1 步讀那條鏈就好 | 沿用 | 共用規則、工具及自檢 |
| 換總監（R5）：在 `DIRECTOR/` 補一個 `INDEX.md`（骨架在 `templates/DIRECTOR_FILES.md`），五個檔名都要寫到 | 沿用 | 共用規則、工具及自檢 |
| 初衷卡（R6）：在 `DIRECTOR/BRIEF.md` 補「使用者確認原話」欄、「## 未決事項」（沒有就寫「- 無」）和「## 現成方案調查」兩節，再跑一次  | 沿用 | 共用規則、工具及自檢 |
| 總監資料夾（R3）：舊專案的 DIRECTOR 放在 repo 外，照樣能用，不必搬 | 沿用 | 共用規則、工具及自檢 |
| 腳本若把 `delete_guard` 沒給 `--repo`／`--refs` 時的 exit 0 當成「可以刪」，現在會拿到 exit 2 | 沿用 | 共用規則、工具及自檢 |
| Standard／Strict 工單（D1） | 沿用 | 共用規則、工具及自檢 |
| 若把空的 audit log、空的 DIRECTOR_LOG、空的 RESUME_STATE 當成通過，現在會失敗 | 沿用 | 共用規則、工具及自檢 |
| 讀 `memory_size_check` 最後一行的腳本，請注意新的 `INVALID` 狀態和 ` invalid=n` 欄位（加在結尾）。 | 沿用 | 共用規則、工具及自檢 |
| `gate_check --final` | 沿用 | 共用規則、工具及自檢 |
| 用 `release.py` 發版的專案 | 沿用 | 共用規則、工具及自檢 |
| 初衷卡（審查 P1-2）：舊卡只有欄位名稱、內容空白的，現在是 `INCOMPLETE_SPEC`：回頭問使用者補上一句話、給誰、一定要有和限制，再跑一次 approve | 沿用 | 共用規則、工具及自檢 |
| 未決事項（審查 P2-1）：處理完的項目改成以「已解決：」或「暫緩：」開頭 | 沿用 | 共用規則、工具及自檢 |
| 換手測試的真實跨平台路線（DW→cdx、cdx→DW、DW→dsh、DW→agy，R5／C3） | Codex 路線驗收 | 基板負責清單及計分，轉接層登記 Desktop 工作樹 |
| `base_sync_check.py`（C7 的後半） | 延後 | 沿用基板排程 |
| CI 收據（C5）：留到 3.0.x | 延後 | 沿用基板排程 |
| 整合試跑（C6）：留到 3.0.x | 延後 | 沿用基板排程 |
| P2-4 safety_gate 只比預設強度、PO 回覆沒有簽核欄 | 延後 | 沿用基板排程 |
| P2-5 safety_gate 用 repo 根目錄的相對路徑讀候選 commit | 延後 | 沿用基板排程 |
| P2-9 worktree.py 預設位置跨專案撞名 | 延後 | 沿用基板排程 |
| P2-11 bootstrap 只寫本機的 info/exclude、`DIRECTOR/` 規則沒有 `/` 前綴 | 延後 | 沿用基板排程 |
| P2-12 handoff 的 repo_state 在 detached HEAD 時找不到候選分支 | 延後 | 沿用基板排程 |
| P2-14 install.py 第一次裝到已有舊檔的資料夾 | 延後 | 沿用基板排程 |
| P2-15 install manifest 只涵蓋 `tools/` | 延後 | 沿用基板排程 |
| P2-16 release.py 整組版號 | 延後 | 沿用基板排程 |
| P2-17 memory_size_check --chain | 延後 | 沿用基板排程 |

## 2.6.0-cdx.10

對齊初衷：用逐環境判定、保留驗過的成品及可查的斷點，讓驗收和續接有依據。

[cdx.10 發行歷史](https://github.com/scottpuppylu/cdx-DIRECTOR-WORKER/releases/tag/v2.6.0-cdx.10)
