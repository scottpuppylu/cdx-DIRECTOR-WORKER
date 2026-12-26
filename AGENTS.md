# 總監制

以 PO 指示和專案規則為準。壓縮前更新 RESUME_STATE。續接先讀 LANG 與 `DIRECTOR/INDEX.md`。

語言照 `DIRECTOR/director_work.json`。派工與子代理提示首行帶 `LANG:`。先找現成方案，再寫初衷卡。總監只讀、派工、審查，改檔交工作者；使用者直接下令的事和小修自己做。PO 確認且有規格快照才開工。派工：`python -I -B -X utf8 DIRECTOR/adapters/codex/cdxdw.py dispatch 工單`；交付核對證據。

非 ASCII 檔用 UTF-8（優先 apply_patch；PowerShell 加 `-Encoding utf8`），寫完讀回查 U+FFFD。推送、部署、發版、刪除、付費及使用者設定由 PO 確認。禁止破壞性 Git 操作，只停自己的程序。
