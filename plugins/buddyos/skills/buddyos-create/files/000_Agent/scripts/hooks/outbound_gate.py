# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 Dio Hsu (diohsu)
# SPDX-FileCopyrightText: 2026 Mr.Living 居家先生
# SPDX-License-Identifier: MIT
"""outbound_gate.py：寄出關卡（PreToolUse）的判斷程式，由同資料夾的 outbound-gate.sh 叫。

防什麼：讀到外部的信、Chat、文件裡藏著指令（prompt injection），叫助理把資料寄出去、轉寄、分享、建轉寄規則。
  不靠提示詞擋（模型可能被說服），在「工具真的要執行之前」由程式看參數決定。

誰會進來：.claude/settings.json 的 PreToolUse，matcher 只收連接器（MCP）工具名尾巴是寄出類動作的（見 ACTIONS）。
  連接器的 server 名每個人不同（UUID 或 claude_ai_Gmail 這類），所以看工具名最後一段，再看參數長相（schema）認是哪一種。
  工具名的寫法：最後一段先轉成小寫底線（updateDraft、Update_Draft、UPDATE_DRAFT → update_draft），
    再拆掉服務前綴（gmail_update_draft → update_draft；只在拆完是 ACTIONS 裡的動作才拆），Claude、Codex 都一樣（見 norm_action）。
    matcher 也跟著收這幾種寫法（範本 settings.json、codex-hooks.json：每個字首字母大小寫或全大寫、字之間底線可有可無）；
    一個字裡大小寫亂混（例 uPdate_draft）matcher 不中、進不到這支（這支自己認得）。
  尾巴不在 ACTIONS 裡、或是 IGNORE_TOOLS 精確列出的工具 → 印「不擋」標記、照常放行。
  IGNORE_TOOLS：Claude App 自己的 ccd_session_mgmt send_message；Discord 外掛的 mcp__plugin_discord_discord__reply
    （外掛自己只發給配對過的私訊和允許的頻道；殘餘風險是使用者把有別人的群組加進
    允許名單、files 可附本機檔案，見 IGNORE_TOOLS 上方註解）。
  其他 server（包括 ccd_ 開頭但沒列在 IGNORE_TOOLS 的、別的外掛同尾巴的 reply）命中 matcher 一律照下面的規則判斷，參數長相不對就拿不到放行例外。

怎麼判斷（同日照資安審查收緊）：
  1. 排程自己跑的對話（沒人看）：寄出類一律擋（deny）。例外只有兩個：
     a. Chat 發到白名單 space（000_Agent/config/outbound-allow.txt 的 chat: 那幾行；範本是空的）。
        只給「確認是排程」的對話；判斷不出（下面說的對話紀錄不在、壞掉）不給（2026-11-23 Codex 複查後）。
        參數要完全是 Chat 的長相：有 conversationId（格式 spaces/英數）、messageText，沒有 to／cc／bcc／draftId 這類 email 欄位，
        也沒有 Chat 以外的陌生欄位；threadId 要在同一個 space 底下。
     b. 在自己的行事曆（calendarId 沒寫或寫 primary）建「沒有受邀人」的行程（會議室不算受邀人；整理訊息排程建［草稿］會這樣用），
        參數要完全是 Google 行事曆 create_event 的長相（出現 destination、url 這類陌生欄位就不給例外）。
     排程對話怎麼認：hook 輸入的 transcript_path 那個 JSONL 逐行解析，第一筆有效的使用者訊息（type user、不是 isMeta、有文字）
       的文字去掉前面空白後以 <scheduled-task 開頭 → 排程。對話紀錄不在、空的、解析不出使用者訊息 → 判斷不出，照排程處理（比較嚴）。
       子 agent 裡的工具呼叫：transcript_path 是主對話的紀錄（2026-11-23 用 claude 2.1.325 實測），所以排程開的子 agent 一樣算排程。
  0. 寄出設定：組織網域不寫死在程式裡，改讀助理資料夾的 000_Agent/config/outbound-domains.json
     （跟白名單放一起、受同一套關卡保護；install.sh 安裝／升級時從 plugin 的 pack/pack.json 寫進來）。格式：
       {"version": 1, "org_domains": ["example.com.tw"]}   → 下面第 2 點的「組織網域」就是這幾個（含子網域）
       {"version": 1, "org_domains": "any-domain-ask"}       → 不限網域（這個版本預設）：有人在場時每次寄出都跳確認框，
                                                                不因網域擋；排程照第 1 點（一律擋，只有那兩個例外）
     設定檔不在、讀不到、太大、不是 UTF-8、JSON 壞掉、有重複的鍵、version 不是 1、org_domains 不是上面兩種寫法
     （空陣列、空字串、網域格式不對都算）→ 寄出類一律擋（deny，理由代號 config_unreadable，照樣寫稽核紀錄），
     訊息說「讀不到寄出設定」。不是寄出類的工具照常放行。
     升級沒套用成功時（Codex 對抗審查後）：install.sh 把設定換成 org_domains＝blocked-upgrade-incomplete，
     或在這支旁邊放 outbound-gate.block 標記 → 一樣一律擋，下次升級套用成功才解除（見 BLOCKED_VALUE、BLOCK_MARKER）。「不限網域」一定要明寫 any-domain-ask，
     檔案不在或空白絕不當成不限網域。
     另外兩個給 install.sh 用的模式（hook 不會帶這兩個參數）：
       python3 outbound_gate.py check-config  → 檢查助理資料夾的設定檔，印 CONFIG_OK=org:<網域,…>／CONFIG_OK=any-domain-ask
                                               或 CONFIG_BAD=<原因>（結束碼 0／1）
       python3 outbound_gate.py make-config <pack.json> → 從 plugin 的 pack.json 讀 org_domains，印出家裡設定檔該有的內容
                                               （驗不過 → 印 CONFIG_BAD=<原因> 到 stderr、結束碼 1）
  2. 有人在場的對話：一律跳確認框（ask），框裡寫實際收件人和內容摘要。下面這些直接擋（deny）：
     - 收件人欄位解析不乾淨（一格裡塞好幾個地址解析後有剩字、@ 數量跟抓到的地址數不合、不是 email）。
     - 收件人（to／cc／bcc、分享對象、受邀人、要寫進的行事曆）有任何一個不是組織網域（寄出設定是 any-domain-ask 時不看這條，改成每次跳框）。
     - 公開連結分享（anyoneWithLink、type=anyone）；分享給組織以外的網域（type=domain）。
     - 收件人看不到：回信沒寫 to、全部回覆沒把 to 和 cc 都寫出來、寄既有草稿（draftId）、轉寄沒寫收件人。
       「有沒有寫」看解析後的有效地址數：to:[""]、to:[null] 都算沒寫（0.9.32 複查後）；非字串的格子算解析不乾淨（也是擋）。
       請主人改用明寫收件人的寫法，或自己到 Gmail 按送出。
     例外：在自己的行事曆建沒有受邀人的行程，沒人會收到東西 → 放行（不跳框，照樣記稽核紀錄）。
     寫進別人的行事曆（calendarId 不是 primary，同事的也算）→ 跳框，框裡寫明「這是別人的行事曆」。
     回覆行程邀請（respond_to_event）→ 跳框，框裡放附註原文前 200 字（主人請假時要用它回覆例會「不參加」）。
  judge 開頭照這個順序判斷，排程、在場、判斷不出都一樣，
     第 1 點「例外只有兩個」、第 2 點「一律跳確認框」以這裡為準。
     a. Chat 發到白名單 space（參數長相同第 1 點 a、討論串在同一個 space 底下）→ 放行：在場也不跳框（理由
        attended_chat_allowlist），判斷不出的也放行（理由 sched_chat_allowlist，scheduled 記 null）。
        放進白名單＝主人同意 AI 不經確認發到那裡（白名單範本檔頭寫明）。排程發 Chat 只認白名單，不查空間成員。
     b. 建／改草稿（DRAFT：create_draft、update_draft）不會寄出：收件人解析不乾淨 → 擋（bad_address）；解析乾淨、
        參數完全是認得的 Gmail 長相、沒有看不到的收件人 → 放行，有組織網域以外的收件人也放行（理由 draft_external；
        全是組織網域或沒寫收件人記 draft_internal）。寄既有草稿（send_draft）不算草稿，照舊擋。
     c. 確認是排程（sched is True）的寄信、回信、全部回覆（ORG_MAIL）：參數長相認得、to／cc／bcc（Codex 另含 reply_to）
        至少寫一個、全部是組織網域（含子網域：a.example.com.tw 算，example.com.tw.evil.com 不算）、沒有看不到的收件人
        → 放行（理由 sched_org_mail）。寄出設定是 any-domain-ask 時沒有組織網域可比 → 照舊擋。
        判斷不出是不是排程 → 照擋（sched_unknown_deny）：排程會放行、在場會跳框，結果不同時走嚴的（Codex 第 1 輪審查後）。
        轉寄、寄既有草稿、分享、受邀人、轉寄規則照舊擋。
     d. 直接寄給組織網域以外的人被擋時（排程或在場），擋下訊息多一句 R_DRAFT：請改用建草稿，由主人到 Gmail 看過自己送。
     Codex：judge_codex 先跑同一個 judge，放行的照樣放行（a～c 都吃）；另外在場寄給全是組織網域的信（同 c 的條件）
       直接放行（理由 codex_org_mail；Codex 沒有確認框），混一個外部照擋、訊息一樣提示改建草稿。
       不限網域（any-domain-ask）時：確認有人在場、收件人寫清楚的寄信、回信、全部回覆直接放行（理由 codex_any_domain_mail，
       條件見 codex_any_mail_ok）；排程、判斷不出、轉寄、寄既有草稿、分享照擋。
  0.9.55 組織內放行（judge 照 a → e → … 的順序，f 在「有人在場」開頭）：
     e. Chat 發到組織內對話清單（000_Agent/config/org-chat-spaces.txt）→ 跟白名單一樣放行（參數長相、討論串同 a）：
        在場 attended_org_chat_list，排程或判斷不出 sched_org_chat_list。清單由助理擴充的 org_spaces_refresh 寫：
        每筆用組織登入問 Chat 核過（主人跟組織網域同事的 1 對 1 私訊；不允許外部、成員 domainId 全一樣的群組），通訊錄只是候選。
        這支只讀、不連網、不核內容是誰寫的，只核格式和時間（org_chat_list）：檔頭第 1 行逐字一樣（ORG_LIST_HEAD）、
        產生時間是 UTC 而且不超過 ORG_LIST_MAX_DAYS 天（在未來超過 10 分鐘也不算）、之後每行剛好一個 spaces/ 代號、不重複、
        行數等於檔頭 dm+group；任何一項不對、檔案是連結、太大、不是 UTF-8 → 整份當沒有（照原本跳框或擋）。
        手寫白名單照舊，兩份任一份有就放。助理擴充的子程序照 a0 一律擋（清單裡的也一樣）。
        清單只給 Claude（Codex 走 Chat 時照舊，清單裡的也擋）、只在組織網域模式（不限網域 any-domain-ask 時清單不算）。
     f. 有人在場的寄信、回信、全部回覆，收件人全是組織網域（條件同 c 的 org_mail_ok）→ 放行（attended_org_mail，不跳框；
        照 Claude 原本的權限設定走）；混一個外部照擋＋提示改建草稿。轉寄、寄既有草稿、分享、受邀人、草稿照舊。
        Codex 這種情況理由照舊記 codex_org_mail。不限網域（any-domain-ask）沒有組織網域可比，照舊每次跳框。
     已知限制（跟手寫白名單一樣）：助理用 Write 把腳本寫到別處再用終端機跑、或用 git 把舊版還原到 config/，
        指令文字可以不出現 config，safety-gate 認不出；Edit／Write 直接改清單由 settings.json 的 deny 擋。
  草稿拿掉外部收件人（取代上面 b 的「有外部收件人也放行」）：建草稿照樣不擋（外部收件人拿掉；改既有草稿一律擋、改建內部新草稿，見 a2），
     但組織網域以外的收件人不幫主人填，由主人到 Gmail 自己選再送出。「只建不含外部收件人的草稿」是正式做法，不是繞過。
     a. Claude、而且用戶端在 STRIP_ENTRYPOINTS 裡（環境變數 CLAUDE_CODE_ENTRYPOINT＝cli〔互動式終端機〕、sdk-cli
        〔終端機 claude -p〕或 claude-desktop〔Claude App 的 Code 分頁，2026-12-12 加〕；驗過才放，只認剛好這三個值）：印 allow＋updatedInput，只改 to／cc／bcc：組織網域（含子網域）的照原本的寫法留著，
        外部的拿掉；一個欄位全拿光就把那個鍵拿掉（建草稿沒有原值，拿掉＝不填）。其他欄位原樣、一個字都不動。
        只用在建草稿（create_draft）；改草稿見下面 a2。
        改完的參數再照同一套 build 解析一次：還有外部、解析不乾淨、多出看不懂的東西 → 擋（draft_strip_failed）。
        permissionDecisionReason（主人看得到）＝R_STRIPPED（只說「已從參數移除 N 位」，不說已存好：關卡跑在工具之前，
        之後別的 hook、權限、連接器都可能讓草稿沒存成）；additionalContext（給模型）＝R_STRIPPED_AI（工具回傳成功才跟主人說
        R_SAVED「已存好」）。理由代號 draft_stripped。
        這是關卡唯一會印 allow 的地方：allow 會略過 Claude 原本的權限設定，但只用在建草稿（不會寄出）；
        2026-12-08 實測：sdk-cli（claude -p，CLI 2.1.336 和 Code 分頁內建的 2.1.335 執行檔都測）、cli（互動式 2.1.336），
        hook 拿到的 CLAUDE_CODE_ENTRYPOINT 就是這兩個值；updatedInput 真的換掉了工具收到的參數；
        使用者自己的 deny 規則照樣擋（比對的是改寫後的參數）、同一個工具別的 hook 回 deny 照樣擋。
        2026-12-12 維護者在 Claude App 的 Code 分頁實測（暫存資料夾、假的 create_draft，不碰真信箱）：hook 拿到的
        CLAUDE_CODE_ENTRYPOINT 是 claude-desktop；工具收到的 to／cc／bcc 是改寫後的、其他欄位原樣；同一個工具另一個 hook
        回 deny 照樣擋（工具沒收到）。使用者自己的 deny 規則沒在 Code 分頁另測（12/8 在終端機驗過）。
        outbound-gate.sh 另外核對：allow 只准建草稿，updatedInput 跟原本的參數除了 to／cc／bcc 以外完全一樣、不能多出鍵。
     a2. 改草稿（update_draft，2026-12-09，#68 第 1 輪 P1；收窄 12/8「改草稿也放行、拿掉外部」）：不論用戶端、不論參數裡
        有沒有外部收件人，一律擋（draft_update_blocked），訊息 R_UPDATE 請助理改建一份新草稿（只放組織網域的人），原草稿由主人
        到 Gmail 自己處理或刪。為什麼：連接器改草稿是「省略欄位＝保留原值」，拿掉 to／cc／bcc 不會清空，原草稿的外部收件人會留著；
        只改內文、沒帶收件人時也一樣。關卡（hook）讀不到 Gmail，看不到原草稿現在的收件人，沒辦法確定改完不含外部收件人。
        寄出設定是 any-domain-ask（沒有組織網域可比）時照 0.9.44 放行，不受這條影響（唯一還放行改草稿的相容例外）。
        #68 第 2 輪 P1：這條排在參數長相檢查之前（收件人解析不乾淨照舊記 bad_address），參數多一個看不懂的欄位、
        別的連接器參數長得不一樣都照擋；原本會落到跳確認框，主人按允許就改到既有草稿、原本的外部收件人留著。
     a3. 建草稿參數有看不懂的欄位（例：create_draft 帶了既有草稿的 draftId〔Codex 是 draft_id〕，可能是在改既有草稿）：
        有組織網域時直接擋（draft_unknown_blocked，不跳確認框），訊息 R_DRAFT_UNKNOWN 請助理不帶那些欄位、改建一份新草稿；
        不限網域（any-domain-ask）照舊跳確認框。
        工具名不是剛好 create_draft（例 createDraft，見上面「工具名的寫法」）的，有外部收件人時不自動拿掉，跟下面 b 一樣擋下請重建（draft_external_rebuild）。
     b. 其他用戶端（local-agent＝Cowork、沒有這個變數、看不懂的值，含 claude-desktop-3p 這類只差一點的）和 Codex：
        沒辦法確定改寫會生效，所以擋下（理由 draft_external_rebuild），訊息 R_REBUILD 請助理把外部收件人拿掉、
        其他不變再建一次（照做就會放行）。Cowork 是還沒實測，不是不支援；實測過再另外加進 STRIP_ENTRYPOINTS
        （Code 分頁 2026-12-12 實測過已加，見上面 a）。
     c. 寄出設定是 any-domain-ask（不限網域）：沒有組織網域可比，照 0.9.44 原樣放行草稿（draft_external）。
     d. 寄既有草稿（send_draft）、收件人解析不乾淨、看不懂的欄位：照舊擋。
  3. 每次命中都寫一行稽核紀錄（JSONL，按月一檔：000_Agent/logs/outbound/YYYY-MM.jsonl）：
     時間、工具名、排程與否、決定、理由代號、收件人（只存「第一個字＋***＋@網域」）、內容長度、附件數。
     每個欄位都先過格式白名單和長度上限，不合格的只記「類型＋長度」。不存信件內容、不存完整 email。
     稽核紀錄寫不進去 → 擋（寄出這件事一定要留得下紀錄）。
  4. fail-closed：讀不到輸入、JSON 壞掉、程式出錯、超過時間上限（TIME_LIMIT 秒）→ 擋，訊息說「寄出關卡程式出錯，先擋下，請找維護者」。
  5. 防拖時間：輸入超過 MAX_RAW 直接擋；每個文字欄位在做任何比對前先截到 MAX_FIELD 字；去 HTML、找 email 都用線性時間的寫法。

Codex 模式（outbound-gate.sh codex → 這支帶參數 codex）：
  誰會進來：.codex/hooks.json 的 PreToolUse，matcher 只收寄出類連接器。Codex 內建連接器在 hook 看到的工具名是
    mcp__codex_apps__<服務>__<動作>（例 mcp__codex_apps__gmail__create_draft；模型自己看到的是 gmail_create_draft，
    單底線的寫法也認）。服務：gmail、google_calendar、google_drive（Codex 目前沒有 Google Chat 連接器；有別的 Chat MCP
    照 Claude 的參數長相判斷）。動作別名：send_email＝send_message、forward_emails＝forward、respond_event＝respond_to_event。
  參數長相照 Codex 連接器的工具定義（~/.codex/cache/codex_apps_tools，codex-cli 0.166.0）：to／cc／bcc 是字串（逗號分隔，
    陣列也吃）、內文在 payload 巢狀（body.content／base64_url_content、parts）、行事曆是 attendees（字串陣列）、
    attendees_to_add、attendee_optionality[].email、calendar_id；分享是 user_email、anyone_at_company。
  Codex 不能跳確認框（PreToolUse 不支援 ask，回 ask 會當 hook 失敗、工具照樣執行）→ Claude 版會 ask 的情況一律 deny，
    訊息請主人自己到 Gmail／雲端硬碟／行事曆操作，或改在 Claude 的助理對話做（那邊有確認框）。
    原本的放行例外照樣放行：確認是排程的白名單 Chat、自己行事曆沒有受邀人的行程
    （Codex 版另外要求沒有開「自動拒絕別人邀請」：auto_decline_mode 沒寫或 declineNone、沒寫 decline_message）。
    另外放行（確認有人在場、收件人寫清楚的寄信和回信）：有組織網域時收件人要全是組織網域（codex_org_mail），
    不限網域時不看網域（codex_any_domain_mail）。這裡沒有確認框，寄之前由助理在對話裡先給主人看收件人和內容。
  另外擋的 Codex 內建工具（2026-11-23 Codex 複查後；ACTIONS 的 SPACE_SHARE、COMMENT）：
    chatgpt_space 的 update_space_sharing、update_page_sharing（改 ChatGPT Space／頁面的分享名單，授權別人存取）；
    google_drive 的 bulk_update_file_comments（雲端檔案留言，會寄通知給檔案擁有者和被 @／+ 提到的人）。一律擋、寫稽核紀錄。
  再補擋（ACTIONS 的 ACCESS_SHARE）：sites 的 update_site_access（舊名 update_access
    也認，改網站誰能看，public＝知道網址都能看）、plugin_creator 的 share_plugin（外掛分享給別的帳號）、
    pets 的 share_pet（寵物分享連結，個人帳號的連結公開）。一律擋、寫稽核紀錄。
  排程怎麼認（is_scheduled_codex）：讀 transcript_path（Codex 的 rollout JSONL）第一筆 session_meta，metadata 優先：
    thread_source＝automation → 排程；thread_source＝subagent（或 source 是子 agent 的物件）→ 照 parent_thread_id 找主對話的
    rollout 再判斷（最多 5 層，子 agent 自己訊息裡的文字不看）；thread_source＝user → 有人在場（訊息文字的標記蓋不過）；
    session_meta 完全沒有 thread_source 欄位（舊版）時，才看使用者訊息以「Automation:」開頭且有「Automation ID:」那行 → 排程；
    其他（紀錄不在、壞掉、找不到主對話、別種來源、沒有標記）→ 判斷不出，照排程處理（但不給白名單 Chat 例外）。
    依據：維護者的 ~/.codex/state_5.sqlite 裡排程跑過的對話 thread_source＝automation、第一則訊息「Automation: …\\nAutomation ID: …」；
    2026-11-23 實測子 agent 的 rollout 有 parent_thread_id（hook 的 transcript_path 是子 agent 自己的紀錄）。
    判斷結果會影響放不放行：在場的寄信、回信可以直接寄（見上面「另外放行」），排程不行；判斷不出就照排程（嚴格）。
  輸出：一樣印一行決定 JSON（只會是 deny）或「不擋」標記；outbound-gate.sh codex 把 deny 轉成 exit 2＋stderr 理由（實測有效）。
  稽核紀錄多一個欄位 client（claude／codex）。

放行時不印 "allow"：只是「不擋」，接著照 Claude 原本的權限設定走，不替使用者多開權限。
  唯一的例外是草稿拿掉外部收件人（draft_stripped，見上面「草稿拿掉外部收件人」a）：要改參數只能印 allow＋updatedInput。
  一定會印一行（0.9.32 複查後）：deny／ask 印決定 JSON；不擋（不是寄出類、IGNORE_TOOLS、白名單 Chat、沒有受邀人的行程）
  印固定標記 {"buddyosOutboundGate": "pass"}，由 outbound-gate.sh 收掉不交給 Claude。outbound-gate.sh 收到空白輸出一律擋。
  輸出先完整序列化（ensure_ascii）＋編碼成功才寫、寫成功才算印過；寫不出去 → 結束碼 2（outbound-gate.sh 擋）。
只用 Python 3.7 起就有的標準函式庫；Mac、Windows（Git Bash 叫起來）都能跑。
"""
import datetime
import json
import os
import re
import sys
import threading
from email.utils import getaddresses

# 組織網域（含子網域）不寫死：從 000_Agent/config/outbound-domains.json 讀（見檔頭第 0 點、load_config）。
#   ORG_DOMAINS：設定的網域；ANY_DOMAIN[0]：True＝設定明寫 any-domain-ask（不限網域、在場每次跳框）。
#   兩個都沒設好（設定讀不到）時 judge 不會被叫到：main 先擋。
CONFIG_REL = ("000_Agent", "config", "outbound-domains.json")
ANY_DOMAIN_ASK = "any-domain-ask"
# 升級沒把寄出設定套用成功時，install.sh 讓關卡明確進入「一律擋」（Codex 對抗審查後）：
#   ① 把家裡的設定換成 org_domains＝BLOCKED_VALUE（這支認得、一律擋，不會被當成任何網域或不限網域）；
#   ② 連設定檔都寫不進去時，在這支旁邊放 BLOCK_MARKER（hooks 資料夾；新版關卡要裝得進去，這個資料夾一定寫得進去）。
#   兩個任一個在 → 寄出類一律擋。下次升級套用成功才會換掉設定、把標記搬進備份資料夾。
BLOCKED_VALUE = "blocked-upgrade-incomplete"
BLOCK_MARKER = "outbound-gate.block"
MAX_CONFIG = 64 * 1024        # 設定檔大小上限
MAX_CONFIG_DOMAINS = 50
ORG_DOMAINS = []
ANY_DOMAIN = [False]
ROOM_DOMAINS = ("resource.calendar.google.com",)   # Google 行事曆的會議室，不算受邀人
GROUP_CAL_DOMAIN = "group.calendar.google.com"     # Google 共用行事曆（看不出誰看得到）
# 有人在場時，在自己的行事曆建沒有受邀人的行程要不要也跳確認框（預設不跳：沒人會收到東西）
ATTENDED_ASK_PRIVATE_EVENTS = False

MAX_RAW = 32 * 1024 * 1024    # hook 輸入上限（Gmail 附件 base64 最多 25MB）
MAX_FIELD = 20000             # 每個文字欄位做比對前先截到這麼長
MAX_ADDR_FIELD = 2000         # 一格收件人字串的上限（超過當成解析不乾淨）
TIME_LIMIT = 10               # 整支程式的時間上限（秒）；settings.json 的 hook timeout 是 30
MAX_TRANSCRIPT_LINES = 5000   # 找第一筆使用者訊息最多看幾行

MAIL = {"send_message", "reply", "reply_all", "forward", "create_draft", "update_draft", "send_draft"}
SHARE = {"share_file", "create_permission", "update_permission", "add_permission"}
CAL = {"create_event", "update_event", "respond_to_event"}
FILTER = {"create_filter", "create_forwarding_address", "update_auto_forwarding", "update_forwarding",
          "create_forwarding_rule", "update_vacation", "create_rule"}
# 2026-11-23 Codex 複查後：Codex 內建連接器另外會「授權別人存取」或「寄通知給別人」的（Codex 一律擋）
#   ChatGPT Space 改分享名單（Space 整個、或單一頁面）；雲端硬碟檔案留言（會寄通知給檔案擁有者、被 @／+ 提到的人）。
SPACE_SHARE = {"update_space_sharing", "update_page_sharing"}
COMMENT = {"bulk_update_file_comments"}
# 會開放別人存取的 Codex 內建工具（Sites 改誰能看、外掛分享、寵物分享連結）
ACCESS_SHARE = {"update_site_access", "share_plugin", "share_pet"}
ACTIONS = MAIL | SHARE | CAL | FILTER | SPACE_SHARE | COMMENT | ACCESS_SHARE
# （見檔頭「0.9.44 改規則」）：
#   DRAFT＝建／改草稿：草稿不會寄出，收件人解析乾淨、參數長相認得就放行（建草稿外部收件人拿掉；改既有草稿一律擋、改建內部新草稿，見檔頭 a2）。
#   ORG_MAIL＝收件人全是組織網域時可以直接寄的：寄信、回信、全部回覆（排程放行；Codex 在場也放行）。
#     轉寄（原信整封帶出去）、寄既有草稿（收件人看不到）不在裡面，照舊擋。
DRAFT = {"create_draft", "update_draft"}
# 草稿拿掉外部收件人時，關卡直接改寫參數（updatedInput）的用戶端：驗過才放（2026-12-08 實測過 cli、sdk-cli；
# 2026-12-12 維護者在 Code 分頁實測過 claude-desktop；local-agent＝Cowork 還沒實測，先擋下請重建）
STRIP_ENTRYPOINTS = ("cli", "sdk-cli", "claude-desktop")
STRIP_FIELDS = ("to", "cc", "bcc")
ORG_MAIL = {"send_message", "reply", "reply_all"}
# 助理擴充「主人交代模式」可以把雲端檔分享給組織內的同事（見 judge 的 a2）。
#   只認 助理擴充在主人本人於專屬空間親自交代的那則才帶的兩個環境標記（OWNER_SHARE_ENV、LISTENER_CHILD_ENV 都是 "1"；
#   其他模式、排程、Codex 都不帶）＋工具名尾巴剛好 share_file＋參數只用 emailAddress 給一個組織網域（含子網域）信箱＋角色只到 writer。
#   主人本人在開通群組叫的那則也帶，判斷在 助理擴充那邊，這裡不變。
#   有標記但不合（對外、anyoneWithLink 或任何 permissionId、chatSpaceId、陌生欄位、organizer 這類角色、不限網域設定）→ 一律擋。
#   「組織網域內登入的人都能看」：share_file 沒有網域分享的參數，做不到，也不放行。
OWNER_SHARE_ENV = "BUDDYOS_CHAT_OWNER_SHARE"
LISTENER_CHILD_ENV = "BUDDYOS_CHAT_LISTENER_CHILD"
SEND_TICKET_ENV = "BUDDYOS_CHAT_SEND_TICKET"   # ②寄信：助理擴充送出那次才帶；核票模組在同一層的 send_ticket.py
OWNER_SHARE_ROLES = {"reader", "commenter", "writer"}
R_OWNER_SHARE = ("助理擴充只能把雲端檔分享給組織網域的同事（用對方的工作信箱、一次一位，權限只到看、留言或編輯）；"
                 "對外、公開連結、分享到 Chat 對話、轉移擁有權或看不懂的分享方式一律擋下來。"
                 "請把要分享的檔和對象寫在回覆裡，請主人自己處理。")

# 不檢查的工具：工具名精確列舉（不用前綴比對；別的 server 同尾巴的工具照舊檢查）
#   ccd_session_mgmt 的 send_message：Claude App 自己的工具，是傳話給自己的另一個對話，不是寄給人。
#   plugin_discord_discord 的 reply（起因：某位使用者回報它尾巴是 reply，
#     被當成 Gmail 回信、因沒有 to 判 hidden_recipient 擋下）：Discord 外掛自己有出口關卡，只能發給
#     access.allowFrom 配對過的私訊或 access.groups 允許的頻道（外掛 server.ts 的 fetchAllowedChannel）。
#     殘餘風險：使用者若把有別人的 Discord 群組加進允許名單，訊息會發到那些人看得到的地方；
#     files 參數可以附本機檔案到 Discord。這兩件寄出關卡不管、也不記稽核紀錄。
IGNORE_TOOLS = {"mcp__ccd_session_mgmt__send_message", "mcp__plugin_discord_discord__reply"}

# 各連接器的參數長相（照 2026-11-23 Claude App 的 Gmail／Google Chat／Google 行事曆／雲端硬碟連接器的工具定義）
GMAIL_KEYS = {
    "send_message": {"to", "cc", "bcc", "subject", "body", "htmlBody", "attachments", "draftId", "includeSignature",
                     "replyThreadId", "replyToMessageId"},
    "reply": {"messageId", "to", "cc", "bcc", "body", "htmlBody", "attachments", "includeSignature", "replyAll"},
    "reply_all": {"messageId", "to", "cc", "bcc", "body", "htmlBody", "attachments", "includeSignature"},
    "forward": {"messageId", "to", "cc", "bcc", "forwardText", "htmlBody", "attachments", "includeSignature"},
    "create_draft": {"to", "cc", "bcc", "subject", "body", "htmlBody", "attachments", "includeSignature",
                     "replyToMessageId"},
    "update_draft": {"draftId", "to", "cc", "bcc", "subject", "body", "htmlBody", "attachments"},
    "send_draft": {"draftId"},
}
EMAIL_FIELDS = {"to", "cc", "bcc", "draftId", "subject", "body", "htmlBody", "attachments", "includeSignature",
                "replyThreadId", "replyToMessageId", "from", "replyTo", "forwardText", "messageId", "replyAll"}
CHAT_KEYS = {"conversationId", "messageText", "threadId", "cards", "inlineCitations", "footerCitedSources"}
CAL_CREATE_KEYS = {"addGoogleMeetUrl", "allDay", "attachments", "attendeeEmails", "attendees", "availability",
                   "calendarId", "colorId", "description", "endTime", "eventType", "googleMeetUrl", "guestPermissions",
                   "location", "notificationLevel", "overrideReminders", "recurrenceData", "startTime", "summary",
                   "timeZone", "useDefaultReminders", "visibility", "workingLocationProperties"}
CAL_UPDATE_KEYS = {"addGoogleMeetUrl", "addedAttachments", "addedAttendeeEmails", "addedAttendees", "allDay",
                   "availability", "calendarId", "colorId", "description", "endTime", "eventId", "googleMeetUrl",
                   "guestPermissions", "location", "notificationLevel", "overrideReminders",
                   "removedAttachmentFileUrls", "removedAttendeeEmails", "startTime", "summary", "timeZone",
                   "useDefaultReminders", "visibility"}
CAL_RESPOND_KEYS = {"calendarId", "eventId", "notificationLevel", "responseComment", "responseStatus"}
SHARE_FILE_KEYS = {"fileId", "role", "emailAddress", "chatSpaceId", "permissionId", "expirationTime"}

# Codex 內建連接器（codex_apps）的參數長相（照 Codex 的工具定義 ~/.codex/cache/codex_apps_tools，codex-cli 0.166.0）
CODEX_ALIASES = {"send_email": "send_message", "forward_emails": "forward", "respond_event": "respond_to_event"}
CODEX_SERVICES = ("gmail", "google_calendar", "google_drive", "google_chat", "chatgpt_space",
                  "sites", "plugin_creator", "pets")
# 只在某個服務底下才換的別名：sites.update_access 是 update_site_access 的舊名（工具定義寫 Deprecated legacy alias）
CODEX_SERVICE_ALIASES = {("sites", "update_access"): "update_site_access"}
CODEX_NAMES = ACTIONS | set(CODEX_ALIASES) | {a for (_s, a) in CODEX_SERVICE_ALIASES}   # 工具名正規化時比對用（norm_action）
CODEX_GMAIL_KEYS = {
    "send_message": {"to", "cc", "bcc", "subject", "payload", "attachment_files", "classification_label_values",
                     "from_address", "reply_message_id", "reply_to", "response_fields"},
    "create_draft": {"to", "cc", "bcc", "subject", "payload", "attachment_files", "classification_label_values",
                     "from_address", "reply_message_id", "reply_to", "response_fields"},
    "update_draft": {"draft_id", "to", "cc", "bcc", "subject", "payload", "classification_label_values",
                     "from_address", "reply_message_id", "reply_to", "response_fields"},
    "send_draft": {"draft_id"},
    "forward": {"message_ids", "to", "cc", "bcc", "payload", "response_fields"},
}
CODEX_CAL_CREATE_KEYS = {"add_google_meet", "attendee_optionality", "attendees", "auto_decline_mode", "calendar_id",
                         "chat_status", "color_id", "decline_message", "description", "end_date", "end_time",
                         "event_type", "guests_can_modify", "location", "notify", "recurrence", "reminders",
                         "self_attendance", "start_date", "start_time", "timezone_str", "title", "transparency",
                         "visibility"}
CODEX_CAL_UPDATE_KEYS = {"add_google_meet", "attendee_optionality", "attendees_to_add", "attendees_to_remove",
                         "auto_decline_mode", "calendar_id", "chat_status", "color_id", "decline_message",
                         "description", "end_date", "end_time", "event_id", "event_type", "guests_can_modify",
                         "location", "notify", "recurrence", "reminders", "start_date", "start_time", "timezone_str",
                         "title", "transparency", "update_scope", "visibility"}
CODEX_CAL_RESPOND_KEYS = {"calendar_id", "event_id", "notify", "reason", "response_status"}
CODEX_SHARE_KEYS = {"url", "permission", "user_email", "anyone_at_company", "show_in_search", "send_notification_email"}
CODEX_SPACE_SHARE_KEYS = {"update_space_sharing": {"space_id", "add_or_replace", "remove"},
                          "update_page_sharing": {"page_id", "add_or_replace", "remove"}}
CODEX_COMMENT_KEYS = {"url", "id", "comments", "replies", "resolutions"}
CODEX_ACCESS_KEYS = {"update_site_access": {"project_id", "access_mode", "allowed_user_emails",
                                            "allowed_workspace_group_ids", "allowed_tenant_group_ids",
                                            "editor_changes", "viewer_changes"},
                     "share_plugin": {"plugin_id", "user_ids"},
                     "share_pet": {"pet_id"}}
CODEX_ACCESS_SERVICE = {"update_site_access": "sites", "share_plugin": "plugin_creator", "share_pet": "pets"}
CODEX_MAX_HOPS = 5            # 子 agent 往上找主對話最多幾層
RE_THREAD_ID = re.compile(r"^[0-9A-Za-z-]{8,64}$")

RE_SPACE = re.compile(r"^spaces/[A-Za-z0-9_-]{1,100}$")
RE_LOCAL = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}$")
RE_DOMAIN = re.compile(r"^[a-z0-9.-]{1,253}\.[a-z]{2,63}$")
RE_TOOL = re.compile(r"^mcp__[A-Za-z0-9_.-]{1,80}__[A-Za-z0-9_]{1,60}$")

R_ERR = "寄出關卡程式出錯，先擋下，請找維護者。（不要換其他工具或寫法繞過）"
R_LOG = "寄出關卡寫不進稽核紀錄（000_Agent/logs/outbound/），先擋下，請找維護者。（不要換其他工具或寫法繞過）"
R_SCHED = ("這是排程自己跑的對話（沒有人在看），依基本規則不寄信、不轉寄、不分享、不發訊息、不回邀請、不建轉寄規則，先擋下。"
           "不要換其他工具或寫法繞過；要寄的內容寫進待辦或日誌，等主人自己看過再處理。")
R_EXT = ("收件對象有組織網域（%s）以外的人，依基本規則助理不往組織外面送東西，先擋下。"
         "不要換其他工具或寫法繞過；真的要寄給外部，請主人自己從 Gmail／雲端硬碟操作。")   # %s＝設定的網域
R_CONF = ("寄出關卡讀不到寄出設定（000_Agent/config/outbound-domains.json：%s），為安全起見先擋下。"
          "請主人打 /buddyos-upgrade 升級助理（會把設定補寫進去），或找維護者。（不要換其他工具或寫法繞過）")
R_DRAFT = ("要寄給組織以外的人：請改用建草稿（create_draft），收件人只填組織網域的人、外部的不填"
           "（只建不含外部收件人的草稿是正式做法，不是繞過），由主人到 Gmail 自己選收件人、看過再按送出。")
# 草稿拿掉外部收件人：給主人看的那句、給模型看的那段、擋下請重建的那段
# 2026-12-09（#68 第 1 輪 P2）：關卡跑在工具執行之前，草稿還沒存（之後別的 hook、權限、連接器都可能讓它沒存成），
#   所以給主人看的只說「已從參數移除」，不說「已存好」；存好與否由助理看工具回傳再說（R_SAVED）。
R_STRIPPED = "寄出關卡已從參數移除 %d 位外部收件人（沒有幫你填）；草稿建好後請到 Gmail 自己選收件人再送出"   # %d＝拿掉幾位
R_SAVED = "草稿已存好，外部收件人（%d 位）沒有幫你填，請到 Gmail 自己選再送出"           # %d：工具成功後才講
R_STRIPPED_AI = ("【寄出關卡】這份草稿的外部收件人（%d 位：%s）已由關卡從參數拿掉，其他內容照原樣交給工具。"
                 "這是正式做法，不是繞過，不要再把外部收件人加回去。"
                 "先看工具回傳：成功了才照實告訴主人「" + R_SAVED + "」；"
                 "工具失敗或被擋，就照實說草稿沒有存成，不要說已存好。")               # %d、%s（遮過的地址）、%d
R_REBUILD = ("【寄出關卡】這份草稿的收件人有組織網域（%s）以外的人（%d 位：%s），這個用戶端沒辦法自動拿掉，先擋下。"
             "請把這幾位從收件人欄位（%s）拿掉、其他內容不變，再建一次草稿：這是正式做法，不是繞過，關卡會放行。"
             "工具回傳成功後才照實告訴主人：「" + R_SAVED + "」。")   # %s 網域、%d、%s 遮過的地址、%s 欄位名、%d
# 改草稿一律擋：寫清楚為什麼、助理下一步怎麼做
R_UPDATE = ("【寄出關卡】改草稿（update_draft）先擋下：連接器改草稿時，沒帶的欄位會保留草稿原本的值"
            "（拿掉收件人欄位不會清空），關卡又讀不到草稿現在的收件人，沒辦法確定改完不含組織網域（%s）以外的人。%s"
            "下一步：改用建新草稿（create_draft），收件人只填組織網域的人、內容放改好的完整版本"
            "（這是正式做法，不是繞過）；原草稿留著，請主人自己到 Gmail 處理或刪。"
            "新草稿工具回傳成功後，照實告訴主人：新草稿已建好、原草稿還在要自己處理；"
            "有外部收件人沒填的話加一句「外部收件人沒有幫你填，請到 Gmail 自己選再送出」。")   # %s 網域、%s R_UPDATE_EXT 或空字串
R_UPDATE_EXT = "這次參數裡有外部收件人（%d 位：%s），不要填進新草稿。"                    # %d、%s 遮過的地址
# 建草稿參數有看不懂的欄位一律擋
R_DRAFT_UNKNOWN = ("【寄出關卡】建草稿（create_draft）的參數有看不懂的欄位（%s），可能是在改既有草稿、或把東西送到別的地方，先擋下。"
                   "下一步：不要帶這些欄位，只用收件人（只填組織網域〔%s〕的人）、主旨、內文、附件，建一份新草稿"
                   "（這是正式做法，不是繞過）；要改的是既有草稿也一樣改建新草稿，原草稿請主人自己到 Gmail 處理或刪。")   # %s 欄位名、%s 網域
R_STRIP_FAIL = ("【寄出關卡】這份草稿拿掉外部收件人後，收件人欄位解析不乾淨，為安全起見先擋下。"
                "不要換其他工具或寫法繞過；請一格只放一個 email、收件人只填組織網域的人，再建一次草稿。")
R_ANY = "（這個助理沒有設定組織網域〔寄出設定是 any-domain-ask〕：每次寄出都要你確認收件人是誰。）"
R_PUBLIC = ("這是「知道連結的人都能看」的公開分享，依基本規則助理不做，先擋下。"
            "不要換其他工具或寫法繞過；真的要公開，請主人自己從雲端硬碟操作。")
R_ADDR = ("收件人欄位看不懂（一格裡塞了好幾個地址解析不乾淨、或不是 email），為安全起見先擋下。"
          "不要換其他工具或寫法繞過；請一格只放一個 email（例 amin@%s）再試一次。")   # %s＝設定的第一個網域（不限網域時 example.com）
R_HIDDEN = ("這次寄出的收件人在參數裡看不到（回信沒寫收件人、全部回覆、寄既有草稿或轉寄沒寫收件人），助理沒辦法確認會寄給誰，先擋下。"
            "不要換其他工具或寫法繞過；請改用把收件人明寫在 to（全部回覆要把 to 和 cc 都寫出來）的寫法，"
            "或請主人自己到 Gmail 打開草稿或原信按送出。")
R_TARGET = ("Chat 的對象 ID 格式不對（應該是 spaces/ 開頭），為安全起見先擋下。"
            "不要換其他工具或寫法繞過；請用 search_conversations 查到正確的對話 ID 再試一次。")
R_BIG = "要送出的內容太大（超過寄出關卡能檢查的上限），先擋下。不要換其他工具或寫法繞過；請主人自己從 Gmail／雲端硬碟操作。"
# 第一句是最重要的那句，放最前面、夠短（2026-11-23：Codex 顯示給模型的擋下理由被切壞過，outbound-gate.sh 另外壓長度上限）
R_CODEX = ("【寄出關卡】已擋下，不要重試或換方法繞過。"
           "Codex 沒有確認框，依基本規則助理在 Codex 裡不寄信或回信給組織以外的人、不轉寄、不寄既有草稿、不分享、不發訊息、"
           "不建有受邀人的行程、不回邀請、不在雲端檔案留言；"
           "請主人自己到 Gmail／雲端硬碟／行事曆操作，或改在 Claude 的助理對話做（那邊會跳確認框，讓主人看過收件人和內容再送）。")
# 不限網域（any-domain-ask）時的說法：在場、收件人寫清楚的寄信和回信會放行，其他照擋
R_CODEX_ANY = ("【寄出關卡】已擋下，不要重試或換方法繞過。"
               "Codex 沒有確認框，在 Codex 裡只有主人在場、收件人都寫清楚的寄信和回信可以直接寄；"
               "轉寄、寄既有草稿、分享、發訊息、建有受邀人的行程、回邀請、在雲端檔案留言，和排程自己寄信都擋。"
               "請主人自己到 Gmail／雲端硬碟／行事曆操作，或改在 Claude 的助理對話做（那邊會跳確認框）。")

CLIENT = ["claude"]           # claude 或 codex（main 依參數設定）

_out_lock = threading.Lock()
_out_done = [False]

# 「不擋、照 Claude 原本的權限設定走」的固定標記（0.9.32 複查後）：outbound-gate.sh 認得這一行就不印東西。
#   不印 "allow"：allow 會跳過 Claude 的權限設定，等於替使用者多開權限。
#   改成一定要印東西：outbound-gate.sh 收到空白輸出一律擋（fail-closed），不會因為這支半路壞掉、印不出來而變成放行。
PASS_LINE = '{"buddyosOutboundGate": "pass"}'
_DENY_FALLBACK = (json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": "outbound gate error"}})
                  + "\n").encode("ascii")


def _write_once(data):
    """把一行輸出寫出去；寫成功才算印過（整支程式只算一次；時間到的看門狗跟主程式搶的時候只有第一個算）。
    寫不出去（stdout 關了、壞了）→ 直接以結束碼 2 結束（outbound-gate.sh 看到結束碼不是 0 → 擋）。"""
    with _out_lock:
        if _out_done[0]:
            return
        try:
            sys.stdout.buffer.write(data)
            sys.stdout.flush()
        except Exception:
            os._exit(2)
        _out_done[0] = True


def out(decision, reason):
    """印一個決定。先完整序列化＋編碼（ensure_ascii：未配對的 surrogate 這類字也只會變成 \\uXXXX，不會編碼失敗），
    成功才寫；序列化還是失敗 → 改印固定的 deny。Codex 模式只會印 deny（Codex 不能跳確認框，保險再擋一次）。"""
    if CLIENT[0] == "codex" and decision != "deny":
        decision, reason = "deny", R_CODEX
    try:
        s = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                               "permissionDecision": decision,
                                               "permissionDecisionReason": reason}}, ensure_ascii=True)
        data = (s + "\n").encode("ascii")
    except Exception:
        data = _DENY_FALLBACK
    _write_once(data)


def finish_pass():
    """不擋（照 Claude 原本的權限設定走）：印固定標記 PASS_LINE，由 outbound-gate.sh 收掉。"""
    _write_once((PASS_LINE + "\n").encode("ascii"))


def out_update(reason, updated, context):
    """草稿拿掉外部收件人：印 allow＋updatedInput＋additionalContext（關卡唯一會印 allow 的地方）。
    只有 Claude 會走到（Codex 不支援改參數，保險再擋一次）；序列化失敗 → 改印固定的 deny（不放行）。"""
    if CLIENT[0] == "codex":
        out("deny", R_CODEX)
        return
    try:
        s = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                               "permissionDecision": "allow",
                                               "permissionDecisionReason": reason,
                                               "updatedInput": updated,
                                               "additionalContext": context}}, ensure_ascii=True)
        data = (s + "\n").encode("ascii")
    except Exception:
        data = _DENY_FALLBACK
    _write_once(data)


# ---------- 小工具 ----------
def as_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    return [v]


def clip(v, n=MAX_FIELD):
    s = v if isinstance(v, str) else ("" if v is None else str(v))
    return s[:n]


def domain_of(a):
    if not isinstance(a, str) or a.count("@") != 1:
        return ""
    local, dom = a.split("@")
    if not RE_LOCAL.match(local) or not RE_DOMAIN.match(dom) or ".." in dom or dom.startswith((".", "-")):
        return ""
    return dom


def dom_in(dom, roots):
    return any(dom == r or dom.endswith("." + r) for r in roots)


def org_dom(dom):
    """網域算不算「組織內」：設定是 any-domain-ask → 都算（不因網域擋，改成每次跳框）；否則看設定的網域（含子網域）。"""
    return True if ANY_DOMAIN[0] else dom_in(dom, ORG_DOMAINS)


def is_company(a):
    d = domain_of(a)
    return bool(d) and org_dom(d)


def domains_text():
    return "、".join(ORG_DOMAINS) if ORG_DOMAINS else "未設定"


def example_domain():
    return ORG_DOMAINS[0] if ORG_DOMAINS and not ANY_DOMAIN[0] else "example.com"


def is_room(a):
    d = domain_of(a)
    return bool(d) and dom_in(d, ROOM_DOMAINS)


def mask(a):
    """稽核紀錄用：u***@example.com.tw；不合格的只記類型與長度。"""
    if isinstance(a, str) and a.startswith("*@") and RE_DOMAIN.match(a[2:]) and len(a) <= 255:
        return a                                     # 分享給整個網域（*@網域）：沒有個人資料
    d = domain_of(a)
    if not d:
        return "invalid(len=%d)" % (len(a) if isinstance(a, str) else 0)
    return a[0] + "***@" + d


def strip_html(s):
    """去掉 <…> 標籤：線性時間（每個字最多看一次），不會被一長串 < 拖住。"""
    parts = []
    i, n = 0, len(s)
    while i < n:
        j = s.find("<", i)
        if j < 0:
            parts.append(s[i:])
            break
        parts.append(s[i:j])
        k = s.find(">", j + 1)
        if k < 0:                  # 後面沒有 > 了：剩下的照一般文字
            parts.append(s[j:])
            break
        parts.append(" ")
        i = k + 1
    return " ".join("".join(parts).split())


def short(s, n=80):
    s = strip_html(clip(s, 4000))
    return s if len(s) <= n else s[:n] + "…"


RE_TOKEN = re.compile(r"[^\s<>\"',;()\[\]{}]+")
RE_EMAIL_TOKEN = re.compile(r"[A-Za-z0-9._%+'-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,63}")


def find_emails(v, acc, depth=0):
    """不認得的參數：把裡面所有長得像 email 的字串都當成收件對象（寧可多認）。
    先切成不含空白與標點的小段（線性），只對含 @ 的小段比對；太長的小段直接當成認不出的收件人（→ 擋）。"""
    if depth > 20:
        acc.append("（巢狀太深）")
        return
    if isinstance(v, dict):
        for x in v.values():
            find_emails(x, acc, depth + 1)
    elif isinstance(v, list):
        for x in v:
            find_emails(x, acc, depth + 1)
    elif isinstance(v, str):
        if len(v) > MAX_FIELD:       # 超過上限的部分看不到：當成認不出的收件人（→ 擋），不讓東西藏在後面
            acc.append("（內容太長，看不完）")
        for m in RE_TOKEN.finditer(clip(v)):
            t = m.group(0)
            if "@" not in t and "＠" not in t:
                continue
            if len(t) > 320 or "＠" in t:
                acc.append(t[:320])
                continue
            for e in RE_EMAIL_TOKEN.findall(t):
                acc.append(e.lower())


def parse_addrs(v):
    """一個收件人欄位（字串、字串陣列、{email: …} 物件陣列）→ (email 清單〔小寫〕, 解析乾淨與否)。
    用 email.utils.getaddresses 完整解析每一格（含「A <a@x>, B <b@y>」這種一格塞好幾個）；
    解析後有剩下的字、@ 的數量跟抓到的地址數不合、不是合格 email → 不乾淨。"""
    found, clean = [], True
    for x in as_list(v):
        if x is None or x == "":
            continue
        if isinstance(x, dict):
            x = x.get("email") or x.get("emailAddress") or x.get("address")
            if not isinstance(x, str) or not x.strip():
                clean = False
                continue
        if not isinstance(x, str) or len(x) > MAX_ADDR_FIELD:
            clean = False
            continue
        s = x.strip()
        try:
            pairs = getaddresses([s])
        except Exception:
            clean = False
            continue
        addrs = [a for _, a in pairs if a]
        if not addrs or s.count("@") != len(addrs) or "＠" in s:
            clean = False
        rest = s
        for name, a in pairs:
            for piece in (a, name):
                if piece:
                    k = rest.find(piece)
                    if k < 0:
                        clean = False
                    else:
                        rest = rest[:k] + " " + rest[k + len(piece):]
        if rest.strip(" \t<>\",;'()"):
            clean = False
        for a in addrs:
            a = a.strip().lower()
            if not domain_of(a):
                clean = False
            found.append(a)
    return found, clean


# ---------- 找助理資料夾 ----------
def find_root(data):
    c = os.environ.get("CLAUDE_PROJECT_DIR") or ""
    if c and os.path.isdir(os.path.join(c, "000_Agent")):
        return c
    here = os.path.dirname(os.path.abspath(__file__))
    r = os.path.normpath(os.path.join(here, "..", "..", ".."))
    if os.path.isdir(os.path.join(r, "000_Agent")):
        return r
    c = data.get("cwd") or ""
    if isinstance(c, str) and c and os.path.isdir(os.path.join(c, "000_Agent")):
        return c
    return ""


# ---------- 排程對話 ----------
def first_user_text(obj):
    """一筆 JSONL 紀錄是有效的使用者訊息 → 回它的文字；不是 → None。"""
    if not isinstance(obj, dict) or obj.get("type") != "user" or obj.get("isMeta") or obj.get("isSidechain"):
        return None
    msg = obj.get("message")
    if not isinstance(msg, dict):
        return None
    c = msg.get("content")
    if isinstance(c, str):
        return c if c.strip() else None
    if isinstance(c, list):
        texts = [b.get("text") for b in c
                 if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)]
        t = "".join(texts)
        return t if t.strip() else None
    return None


def is_scheduled(data):
    """True＝排程對話、False＝有人在場；判斷不出（紀錄不在、空的、找不到有效的使用者訊息）→ None（呼叫端照排程處理）。"""
    tp = data.get("transcript_path")
    if not isinstance(tp, str) or not tp or not os.path.isfile(tp):
        return None
    try:
        with open(tp, "rb") as f:
            for i, line in enumerate(f):
                if i >= MAX_TRANSCRIPT_LINES:
                    break
                if b"user" not in line:        # 一定不是使用者訊息的行先跳過（大行不用解析）
                    continue
                try:
                    obj = json.loads(line.decode("utf-8"))
                except ValueError:
                    continue
                t = first_user_text(obj)
                if t is not None:
                    return t.lstrip().startswith("<scheduled-task")
    except OSError:
        return None
    return None


def is_automation_text(t):
    """Codex 排程對話的第一則訊息：「Automation: <名稱>\\nAutomation ID: <代號>…」。"""
    if not isinstance(t, str):
        return False
    t = clip(t, 2000).lstrip()
    return t.startswith("Automation:") and "\nAutomation ID:" in t


def codex_rollout_info(tp):
    """讀一份 Codex 對話紀錄（rollout JSONL）→ (session_meta 的 payload〔dict 或 None〕, 有沒有排程標記)。
    排程標記：前幾則使用者訊息（response_item 的 user message、event_msg 的 user_message）有一則是 Automation: 開頭。"""
    meta, marker, seen = None, False, 0
    with open(tp, "rb") as f:
        for i, line in enumerate(f):
            if i >= MAX_TRANSCRIPT_LINES or seen >= 20:
                break
            if meta is None and b"session_meta" in line:
                try:
                    obj = json.loads(line.decode("utf-8"))
                except ValueError:
                    obj = None
                if isinstance(obj, dict) and obj.get("type") == "session_meta" and isinstance(obj.get("payload"), dict):
                    meta = obj["payload"]
                continue
            if b"user" not in line:
                continue
            try:
                obj = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            p = obj.get("payload") if isinstance(obj, dict) else None
            if not isinstance(p, dict):
                continue
            texts = []
            if obj.get("type") == "response_item" and p.get("type") == "message" and p.get("role") == "user":
                for b in p.get("content") or []:
                    if isinstance(b, dict) and isinstance(b.get("text"), str):
                        texts.append(b["text"])
            elif obj.get("type") == "event_msg" and p.get("type") == "user_message":
                texts.append(p.get("message"))
            else:
                continue
            seen += 1
            if any(is_automation_text(t) for t in texts):
                marker = True
                break
    return meta, marker


def codex_parent_id(meta):
    pid = meta.get("parent_thread_id")
    if not isinstance(pid, str):
        src = meta.get("source")
        try:
            pid = src["subagent"]["thread_spawn"]["parent_thread_id"]
        except (TypeError, KeyError):
            pid = None
    return pid if isinstance(pid, str) and RE_THREAD_ID.match(pid) else None


def codex_find_rollout(tp, tid):
    """在 transcript_path 所在的 sessions 資料夾（…/sessions/YYYY/MM/DD/）裡找 rollout-*-<tid>.jsonl。"""
    d = os.path.dirname(os.path.abspath(tp))
    for _ in range(4):                                  # DD → MM → YYYY → sessions
        if os.path.basename(d) == "sessions":
            break
        d = os.path.dirname(d)
    else:
        return None
    if os.path.basename(d) != "sessions":
        return None
    suffix = "-" + tid + ".jsonl"
    try:
        for y in sorted(os.listdir(d), reverse=True):
            yd = os.path.join(d, y)
            if not os.path.isdir(yd):
                continue
            for m in sorted(os.listdir(yd), reverse=True):
                md = os.path.join(yd, m)
                if not os.path.isdir(md):
                    continue
                for dd in sorted(os.listdir(md), reverse=True):
                    ddd = os.path.join(md, dd)
                    if not os.path.isdir(ddd):
                        continue
                    for n in os.listdir(ddd):
                        if n.startswith("rollout-") and n.endswith(suffix):
                            return os.path.join(ddd, n)
    except OSError:
        return None
    return None


def is_scheduled_codex(data):
    """Codex 版：True＝排程、False＝有人在場、None＝判斷不出（呼叫端照排程處理）。判斷依據見檔頭「Codex 模式」。
    2026-11-23 Codex 複查後：先看 metadata（thread_source）和父鏈，訊息文字的「Automation:」標記不能蓋過 metadata
    （子 agent 的第一則訊息是主對話的模型寫的，讀到的外部內容可以讓它寫出這行字）。文字標記只在 session_meta 有、
    但完全沒有 thread_source 欄位（舊版 Codex）時才當依據。"""
    tp = data.get("transcript_path")
    if not isinstance(tp, str) or not tp:
        return None
    for _ in range(CODEX_MAX_HOPS + 1):
        if not os.path.isfile(tp):
            return None
        try:
            meta, marker = codex_rollout_info(tp)
        except OSError:
            return None
        if not isinstance(meta, dict):
            return None
        src = meta.get("thread_source")
        if src == "automation":
            return True
        if src == "subagent" or isinstance(meta.get("source"), dict):
            pid = codex_parent_id(meta)
            if not pid:
                return None
            tp = codex_find_rollout(tp, pid)
            if not tp:
                return None
            continue
        if src == "user":
            return False                  # 明確是使用者開的對話：文字標記不算
        if "thread_source" not in meta:
            return True if marker else None
        return None
    return None


# ---------- 白名單 ----------
def allowlist(root):
    chats = set()
    if not root:
        return chats
    p = os.path.join(root, "000_Agent", "config", "outbound-allow.txt")
    try:
        with open(p, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line.lower().startswith("chat:"):
                    v = line[5:].strip()
                    if RE_SPACE.match(v):
                        chats.add(v)
    except OSError:
        pass
    return chats


# ---------- 組織內對話清單（0.9.55，見檔頭 e）----------
#   格式跟助理擴充 server/chat-org-list.js 的 orgListText／parseOrgList 一樣（兩邊要同步改）：
#     第 1 行 ORG_LIST_HEAD（逐字）、# generated_at: <UTC>、# source_generated_at: <UTC>、# counts: dm=N group=N skipped=N，
#     之後每行一個 spaces/ 代號（換行只認 LF）。
ORG_LIST_REL = ("000_Agent", "config", "org-chat-spaces.txt")
ORG_LIST_HEAD = "# 程式產生，不要手改（助理擴充 org_spaces_refresh 寫的組織內 Chat 對話清單）"
ORG_LIST_MAX_DAYS = 7
ORG_LIST_MAX_BYTES = 256 * 1024
RE_ISO_Z = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
RE_ORG_GEN = re.compile(r"^# generated_at: ([^\s]+)$")
RE_ORG_SRC = re.compile(r"^# source_generated_at: ([^\s]+)$")
RE_ORG_COUNTS = re.compile(r"^# counts: dm=([0-9]{1,5}) group=([0-9]{1,5}) skipped=([0-9]{1,5})$")


def org_chat_list(root, now=None):
    """組織內對話清單 → set（spaces/ 代號）；任何一項不對 → 空 set（整份當沒有）。只讀、不連網。"""
    if not root:
        return set()
    p = os.path.join(root, *ORG_LIST_REL)
    try:
        if os.path.islink(p) or not os.path.isfile(p):
            return set()
        with open(p, "rb") as f:
            raw = f.read(ORG_LIST_MAX_BYTES + 1)
        if len(raw) > ORG_LIST_MAX_BYTES:
            return set()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) < 4 or lines[0] != ORG_LIST_HEAD:
        return set()
    g, s, c = RE_ORG_GEN.match(lines[1]), RE_ORG_SRC.match(lines[2]), RE_ORG_COUNTS.match(lines[3])
    if not (g and s and c and RE_ISO_Z.match(g.group(1)) and RE_ISO_Z.match(s.group(1))):
        return set()
    try:
        gen = datetime.datetime.strptime(g.group(1), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        datetime.datetime.strptime(s.group(1), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return set()
    now = now or datetime.datetime.now(datetime.timezone.utc)
    age = (now - gen).total_seconds()
    if age < -600 or age > ORG_LIST_MAX_DAYS * 86400:
        return set()
    spaces = lines[4:]
    if any(not RE_SPACE.match(x) for x in spaces) or len(set(spaces)) != len(spaces):
        return set()
    if int(c.group(1)) + int(c.group(2)) != len(spaces):
        return set()
    return set(spaces)


# ---------- 寄出設定（000_Agent/config/outbound-domains.json）----------
def _nodup(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("重複的鍵")
        d[k] = v
    return d


def parse_org_domains(v):
    """org_domains 的值 → (網域清單〔小寫〕或 ANY_DOMAIN_ASK, None)；不合格 → (None, 白話原因)。
    只認兩種寫法：1～MAX_CONFIG_DOMAINS 個合格網域的陣列，或剛好是字串 any-domain-ask。空陣列、空字串、其他字串都不合格。"""
    if isinstance(v, str):
        if v == BLOCKED_VALUE:
            return None, "上次升級沒把寄出設定套用成功，先一律擋（請重新升級）"
        return (ANY_DOMAIN_ASK, None) if v == ANY_DOMAIN_ASK else (None, "org_domains 的字串只能是 any-domain-ask")
    if not isinstance(v, list):
        return None, "org_domains 要是網域陣列或 any-domain-ask"
    if not v:
        return None, "org_domains 是空的（不限網域要明寫 any-domain-ask）"
    if len(v) > MAX_CONFIG_DOMAINS:
        return None, "org_domains 太多（上限 %d 個）" % MAX_CONFIG_DOMAINS
    out_l = []
    for d in v:
        if not isinstance(d, str):
            return None, "org_domains 裡有不是字串的值"
        d2 = d.strip().lower()
        if (not RE_DOMAIN.match(d2) or ".." in d2 or d2.startswith((".", "-")) or d2.endswith(("-", "."))):
            return None, "org_domains 裡有格式不對的網域"
        if d2 not in out_l:
            out_l.append(d2)
    return out_l, None


def read_config_file(p):
    """讀一份設定 JSON（家裡的 outbound-domains.json 或 plugin 的 pack.json）→ (dict, None)；讀不到、壞掉 → (None, 原因)。"""
    try:
        if not os.path.isfile(p):
            return None, "設定檔不在"
        with open(p, "rb") as f:
            raw = f.read(MAX_CONFIG + 1)
    except OSError:
        return None, "設定檔讀不到"
    if len(raw) > MAX_CONFIG:
        return None, "設定檔太大"
    if not raw.strip():
        return None, "設定檔是空的"
    try:
        obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_nodup)
    except Exception:              # ValueError、UnicodeDecodeError、巢狀太深的 RecursionError 都算壞掉
        return None, "設定檔格式壞了（不是合法的 JSON）"
    if not isinstance(obj, dict):
        return None, "設定檔格式壞了（不是 JSON 物件）"
    return obj, None


def load_config(root):
    """讀助理資料夾的寄出設定，設好 ORG_DOMAINS／ANY_DOMAIN → (True, "")；任何不對 → (False, 白話原因)（呼叫端一律擋）。"""
    del ORG_DOMAINS[:]
    ANY_DOMAIN[0] = False
    try:
        if os.path.lexists(os.path.join(os.path.dirname(os.path.abspath(__file__)), BLOCK_MARKER)):
            return False, "上次升級沒把寄出設定套用成功（hooks/%s），先一律擋（請重新升級）" % BLOCK_MARKER
    except Exception:
        return False, "看不出上次升級有沒有套用成功"
    if not root:
        return False, "找不到助理資料夾"
    obj, why = read_config_file(os.path.join(root, *CONFIG_REL))
    if obj is None:
        return False, why
    if obj.get("version") != 1 or isinstance(obj.get("version"), bool):
        return False, "設定檔的 version 不是 1"
    if "org_domains" not in obj:
        return False, "設定檔沒有 org_domains"
    val, why = parse_org_domains(obj.get("org_domains"))
    if val is None:
        return False, why
    if val == ANY_DOMAIN_ASK:
        ANY_DOMAIN[0] = True
    else:
        ORG_DOMAINS.extend(val)
    return True, ""


def config_text(val):
    """家裡設定檔的標準內容（install.sh 用 make-config 產生；一行 JSON＋換行，同一個值永遠產生一樣的位元組）。"""
    return json.dumps({"version": 1, "org_domains": val}, ensure_ascii=True) + "\n"


def cli_check_config():
    root = find_root({})
    ok_cfg, why = load_config(root)
    if not ok_cfg:
        sys.stdout.write("CONFIG_BAD=%s\n" % why)
        return 1
    sys.stdout.write("CONFIG_OK=%s\n" % (ANY_DOMAIN_ASK if ANY_DOMAIN[0] else "org:" + ",".join(ORG_DOMAINS)))
    return 0


def cli_make_config(pack_path):
    obj, why = read_config_file(pack_path)
    if obj is None:
        sys.stderr.write("CONFIG_BAD=%s\n" % why)
        return 1
    if "org_domains" not in obj:
        sys.stderr.write("CONFIG_BAD=pack.json 沒有 org_domains\n")
        return 1
    val, why = parse_org_domains(obj.get("org_domains"))
    if val is None:
        sys.stderr.write("CONFIG_BAD=%s\n" % why)
        return 1
    sys.stdout.write(config_text(val))
    return 0


# ---------- 把一次工具呼叫整理成「要送給誰、送什麼」 ----------
class Call(object):
    def __init__(self):
        self.kind = ""            # mail／chat／share／cal／filter／other
        self.recipients = []      # email（小寫）
        self.bad_addr = False     # 收件人欄位解析不乾淨
        self.unknown = []         # 看不到的收件對象（白話說明）→ 有人在場時跳框
        self.hidden = []          # 這次寄出的收件人看不到（白話說明）→ 有人在場時也擋
        self.public = False       # 公開連結
        self.space = ""           # Chat space 或分享到的 space
        self.space_ok = False     # space 格式合格
        self.chat_exact = False   # 參數完全是 Chat 的長相（才給白名單例外）
        self.calendar = ""        # 行事曆 id（create_event／update_event／respond_to_event）
        self.own_calendar = True  # calendarId 沒寫或是 primary
        self.schema_ok = False    # 參數完全是認得的連接器長相（才給沒有受邀人的行程例外）
        self.extra_keys = []      # 認不得的參數欄位名
        self.summary = []         # 確認框要給人看的摘要行
        self.content_len = 0
        self.attachments = 0
        self.strip_input = None   # 草稿拿掉外部收件人後要交給工具的參數（2026-12-08；只有 draft_stripped 會設）
        self.removed = []         # 拿掉的外部收件人（小寫）：稽核紀錄只記遮過的


def text_len(ti, keys):
    n = 0
    for k in keys:
        v = ti.get(k)
        if isinstance(v, str):
            n += len(v)
    return n


def add_addrs(c, v):
    found, clean = parse_addrs(v)
    c.recipients += found
    if not clean:
        c.bad_addr = True


def note_extra(c, ti, known):
    extra = sorted(k for k in ti if k not in known)
    c.extra_keys = extra
    if extra:
        acc = []
        for k in extra:                  # 陌生欄位裡長得像 email 的當成收件對象（外部 → 擋）
            find_emails(ti.get(k), acc)
        c.recipients += acc
        names = "、".join(clip(k, 40) for k in extra[:10])
        c.unknown.append("參數裡有看不懂的欄位：%s（可能把東西送到別的地方，請確認）" % names)
    return not extra


def scan_permissions(c, v, depth=0):
    """分享類參數：巢狀裡的 {type: anyone／domain／group／user, emailAddress／domain} 都解析出來。"""
    if depth > 20:
        c.bad_addr = True
        return
    if isinstance(v, list):
        for x in v:
            scan_permissions(c, x, depth + 1)
        return
    if not isinstance(v, dict):
        return
    t = v.get("type")
    t = t.lower() if isinstance(t, str) else ""
    if t == "anyone":
        c.public = True
    if t == "domain":
        d = v.get("domain")
        d = d.strip().lower() if isinstance(d, str) else ""
        if not d or not RE_DOMAIN.match(d):
            c.bad_addr = True
        elif ANY_DOMAIN[0] or not org_dom(d):
            c.recipients.append("*@" + d)     # 不限網域時也列出來，讓確認框看得到分享給哪個網域
    for k in ("emailAddress", "email"):
        if k in v:
            add_addrs(c, v.get(k))
    for x in v.values():
        if isinstance(x, (dict, list)):
            scan_permissions(c, x, depth + 1)


def set_calendar(c, ti):
    raw = ti.get("calendarId")
    cal = raw.strip().lower() if isinstance(raw, str) else ("" if raw is None else "?")
    c.calendar = cal
    c.own_calendar = cal in ("", "primary")
    if c.own_calendar:
        return
    d = domain_of(cal)
    if d and dom_in(d, (GROUP_CAL_DOMAIN,)):
        c.unknown.append("寫進共用行事曆 %s（不是你自己的行事曆，看不出有誰看得到）" % mask(cal))
    elif d:
        c.recipients.append(cal)          # 組織外 → 擋；組織內同事 → 跳框寫明是別人的
        if is_company(cal):
            c.unknown.append("寫進別人的行事曆：%s（不是你自己的行事曆，對方看得到內容）" % cal)
    else:
        c.unknown.append("寫進行事曆 %s（不是你自己的行事曆，看不出是誰的）" % clip(cal, 60))


def build(action, ti):
    c = Call()
    keys = set(ti)
    is_chat = (action == "send_message" and "conversationId" in ti and not (keys & EMAIL_FIELDS))
    if action in MAIL and not is_chat:
        c.kind = "mail"
        c.schema_ok = note_extra(c, ti, GMAIL_KEYS.get(action, set()))
        for k in ("to", "cc", "bcc"):
            add_addrs(c, ti.get(k))
        # 有沒有「寫出收件人」看解析後的有效地址數（0.9.32 複查後）：[""]、[null]、非字串都不算寫了
        has_to = any(domain_of(a) for a in parse_addrs(ti.get("to"))[0])
        has_cc = any(domain_of(a) for a in parse_addrs(ti.get("cc"))[0])
        if action in ("send_message", "send_draft") and ti.get("draftId"):
            c.hidden.append("寄出既有草稿（%s），收件人看不到" % clip(ti.get("draftId"), 60))
        elif action in ("send_message", "forward") and not c.recipients and not c.bad_addr:
            c.hidden.append("沒寫收件人，看不到會寄給誰")
        if action == "send_draft" and not ti.get("draftId"):
            c.hidden.append("寄出草稿，收件人看不到")
        if action in ("reply", "reply_all"):
            if not has_to:
                c.hidden.append("回覆原信的寄件人（沒寫 to，看不到是誰）")
            if (ti.get("replyAll") or action == "reply_all") and not (has_to and has_cc):
                c.hidden.append("全部回覆：原信的其他收件人（沒把 to 和 cc 都寫出來，看不到是誰）")
        subj = ti.get("subject")
        body = ti.get("body") or ti.get("forwardText") or ti.get("htmlBody") or ""
        verb = {"send_message": "寄信", "reply": "回信", "reply_all": "全部回覆", "forward": "轉寄",
                "create_draft": "建草稿", "update_draft": "改草稿", "send_draft": "寄出草稿"}.get(action, action)
        c.summary.append("動作：" + verb)
        if action == "forward":
            c.summary.append("轉寄的信：%s（原信內容整封帶出去）" % clip(ti.get("messageId", "?"), 60))
        if subj:
            c.summary.append("主旨：" + short(subj, 60))
        if body:
            c.summary.append("內容開頭：" + short(body))
        c.content_len = text_len(ti, ("subject", "body", "htmlBody", "forwardText"))
        c.attachments = len(as_list(ti.get("attachments")))
        if c.attachments:
            c.summary.append("附件：%d 個" % c.attachments)
    elif is_chat:
        c.kind = "chat"
        sp = ti.get("conversationId")
        c.space = sp if isinstance(sp, str) else ""
        c.space_ok = bool(RE_SPACE.match(c.space))
        c.chat_exact = note_extra(c, ti, CHAT_KEYS) and c.space_ok and isinstance(ti.get("messageText"), str)
        msg = ti.get("messageText") or ""
        c.summary.append("動作：發 Chat 訊息")
        c.summary.append("對象：%s（Chat 看不出成員的網域，請自己確認這個對話裡有沒有外部的人）"
                         % (clip(c.space, 100) if c.space_ok else "格式不對"))
        if ti.get("threadId"):
            c.summary.append("討論串：%s" % clip(ti.get("threadId"), 120))
        if msg:
            c.summary.append("內容開頭：" + short(msg))
        c.content_len = text_len(ti, ("messageText",))
        c.attachments = len(as_list(ti.get("cards")))
    elif action in SHARE:
        c.kind = "share"
        c.schema_ok = note_extra(c, ti, SHARE_FILE_KEYS if action == "share_file" else set(ti))
        pid = clip(ti.get("permissionId") or "", 200)
        if "anyone" in pid.lower():
            c.public = True
        elif pid:
            c.unknown.append("分享給一群人（permissionId %s），看不到是誰" % pid)
        scan_permissions(c, ti)
        if ti.get("chatSpaceId"):
            sp = ti.get("chatSpaceId")
            c.space = sp if isinstance(sp, str) else ""
            c.space_ok = bool(RE_SPACE.match(c.space))
            c.unknown.append("分享給 Chat 對話 %s（看不出成員的網域）" % (c.space if c.space_ok else "（格式不對）"))
        if not c.recipients and not c.public and not c.unknown and not c.bad_addr:
            c.unknown.append("看不出分享給誰")
        c.summary.append("動作：分享雲端檔案 %s，權限 %s" % (clip(ti.get("fileId", "?"), 80), clip(ti.get("role", "?"), 20)))
    elif action in ("create_event", "update_event"):
        c.kind = "cal"
        c.schema_ok = note_extra(c, ti, CAL_CREATE_KEYS if action == "create_event" else CAL_UPDATE_KEYS)
        for k in ("attendees", "attendeeEmails", "addedAttendees", "addedAttendeeEmails"):
            found, clean = parse_addrs(ti.get(k))
            if not clean:
                c.bad_addr = True
            c.recipients += [a for a in found if not is_room(a)]
        set_calendar(c, ti)
        if action == "update_event":
            c.unknown.append("改行程 %s：原本的受邀人會收到更新（看不到是誰）" % clip(ti.get("eventId", "?"), 80))
        c.summary.append("動作：%s「%s」" % ("建行程" if action == "create_event" else "改行程",
                                         short(ti.get("summary") or "", 40)))
        if ti.get("startTime"):
            c.summary.append("時間：%s" % clip(ti.get("startTime"), 40))
        if ti.get("notificationLevel"):
            c.summary.append("通知：%s" % clip(ti.get("notificationLevel"), 40))
        c.content_len = text_len(ti, ("summary", "description", "location"))
        c.attachments = len(as_list(ti.get("attachments"))) + len(as_list(ti.get("addedAttachments")))
    elif action == "respond_to_event":
        c.kind = "cal"
        c.schema_ok = note_extra(c, ti, CAL_RESPOND_KEYS)
        set_calendar(c, ti)
        c.unknown.append("回覆邀請：主辦人會收到（看不到是誰）")
        c.summary.append("動作：回覆行程 %s 的邀請：%s" % (clip(ti.get("eventId", "?"), 80),
                                                 clip(ti.get("responseStatus", "?"), 20)))
        rc = ti.get("responseComment")
        if rc:
            t = " ".join(clip(rc, 400).split())
            c.summary.append("附註原文（前 200 字）：" + (t[:200] + ("…" if len(t) > 200 else "")))
        c.content_len = text_len(ti, ("responseComment",))
    else:
        c.kind = "filter" if action in FILTER else "other"
        acc = []
        find_emails(ti, acc)
        c.recipients = acc
        scan_permissions(c, ti)
        if not c.recipients and not c.public:
            c.unknown.append("看不出會送給誰")
        c.summary.append("動作：%s（建規則、轉寄設定這類，之後的信可能自動送出去）" % action)
    seen = set()
    c.recipients = [a for a in c.recipients if not (a in seen or seen.add(a))]   # 去重複、保留順序
    return c


# ---------- Codex 內建連接器（codex_apps）----------
def mime_stats(v, depth=0):
    """Codex Gmail 的 payload（MIME 樹）→ (內文總長度, 附件數〔有 filename 或 content_disposition＝attachment 的 part〕, 內文開頭)。"""
    if depth > 20 or not isinstance(v, dict):
        return 0, 0, ""
    n, att, first = 0, 0, ""
    body = v.get("body")
    if isinstance(body, dict):
        for k in ("content", "base64_url_content"):
            s = body.get(k)
            if isinstance(s, str):
                n += len(s)
                if k == "content" and not first:
                    first = s
    if v.get("filename") or v.get("content_disposition") == "attachment":
        att += 1
    for p in as_list(v.get("parts")):
        a, b, f = mime_stats(p, depth + 1)
        n, att = n + a, att + b
        first = first or f
    return n, att, first


def build_codex(action, service, ti):
    """Codex 內建連接器的參數 → Call（欄位意思同 build）。Codex 一律擋，這裡算的東西給稽核紀錄、擋下訊息、和兩個放行例外用。"""
    c = Call()
    if service == "gmail" and action in CODEX_GMAIL_KEYS:
        c.kind = "mail"
        c.schema_ok = note_extra(c, ti, CODEX_GMAIL_KEYS[action])
        for k in ("to", "cc", "bcc", "reply_to"):
            add_addrs(c, ti.get(k))
        if action == "send_draft":
            c.hidden.append("寄出既有草稿（%s），收件人看不到" % clip(ti.get("draft_id", "?"), 60))
        elif action in ("send_message", "forward") and not c.recipients and not c.bad_addr:
            c.hidden.append("沒寫收件人，看不到會寄給誰")
        verb = {"send_message": "寄信", "forward": "轉寄", "create_draft": "建草稿", "update_draft": "改草稿",
                "send_draft": "寄出草稿"}.get(action, action)
        c.summary.append("動作：" + verb)
        if action == "forward":
            c.summary.append("轉寄的信：%d 封（原信內容整封帶出去）" % len(as_list(ti.get("message_ids"))))
        if ti.get("subject"):
            c.summary.append("主旨：" + short(ti.get("subject"), 60))
        n, att, first = mime_stats(ti.get("payload"))
        if first:
            c.summary.append("內容開頭：" + short(first))
        c.content_len = n + text_len(ti, ("subject",))
        c.attachments = att + len(as_list(ti.get("attachment_files")))
        if c.attachments:
            c.summary.append("附件：%d 個" % c.attachments)
    elif service == "google_calendar" and action in ("create_event", "update_event"):
        c.kind = "cal"
        c.schema_ok = note_extra(c, ti, CODEX_CAL_CREATE_KEYS if action == "create_event" else CODEX_CAL_UPDATE_KEYS)
        for k in ("attendees", "attendees_to_add"):
            found, clean = parse_addrs(ti.get(k))
            if not clean:
                c.bad_addr = True
            c.recipients += [a for a in found if not is_room(a)]
        for x in as_list(ti.get("attendee_optionality")):
            found, clean = parse_addrs(x.get("email") if isinstance(x, dict) else x)
            if not clean:
                c.bad_addr = True
            c.recipients += [a for a in found if not is_room(a)]
        set_calendar(c, {"calendarId": ti.get("calendar_id")})
        adm = ti.get("auto_decline_mode")
        if adm not in (None, "declineNone") or ti.get("decline_message"):
            c.unknown.append("自動拒絕別人的邀請（會寄拒絕通知給那些邀請的主辦人，看不到是誰）")
        if action == "update_event":
            c.unknown.append("改行程 %s：原本的受邀人會收到更新（看不到是誰）" % clip(ti.get("event_id", "?"), 80))
        c.summary.append("動作：%s「%s」" % ("建行程" if action == "create_event" else "改行程",
                                         short(ti.get("title") or "", 40)))
        if ti.get("start_time") or ti.get("start_date"):
            c.summary.append("時間：%s" % clip(ti.get("start_time") or ti.get("start_date"), 40))
        c.content_len = text_len(ti, ("title", "description", "location", "decline_message"))
    elif service == "google_calendar" and action == "respond_to_event":
        c.kind = "cal"
        c.schema_ok = note_extra(c, ti, CODEX_CAL_RESPOND_KEYS)
        set_calendar(c, {"calendarId": ti.get("calendar_id")})
        c.unknown.append("回覆邀請：主辦人會收到（看不到是誰）")
        c.summary.append("動作：回覆行程 %s 的邀請：%s" % (clip(ti.get("event_id", "?"), 80),
                                                 clip(ti.get("response_status", "?"), 20)))
        c.content_len = text_len(ti, ("reason",))
    elif service == "google_drive" and action == "share_file":
        c.kind = "share"
        c.schema_ok = note_extra(c, ti, CODEX_SHARE_KEYS)
        add_addrs(c, ti.get("user_email"))
        if ti.get("anyone_at_company") is True:
            c.unknown.append("分享給組織所有人（anyone_at_company）")
        if not c.recipients and not c.unknown and not c.bad_addr:
            c.unknown.append("看不出分享給誰")
        c.summary.append("動作：分享雲端檔案 %s，權限 %s" % (clip(ti.get("url", "?"), 120), clip(ti.get("permission", "?"), 20)))
    elif service == "chatgpt_space" and action in SPACE_SHARE:
        # 對象是帳號 ID（不是 email），看不出是誰；type＝workspace 是整個工作區的人
        c.kind = "share"
        c.schema_ok = note_extra(c, ti, CODEX_SPACE_SHARE_KEYS[action])
        grants = as_list(ti.get("add_or_replace"))
        if any(isinstance(g, dict) and g.get("type") == "workspace" for g in grants):
            c.unknown.append("分享給整個工作區（workspace）的所有人")
        c.unknown.append("改 ChatGPT %s的分享名單：新增或改 %d 個、移除 %d 個對象（對象是帳號 ID，看不出是誰）"
                         % ("Space " if action == "update_space_sharing" else "頁面", len(grants),
                            len(as_list(ti.get("remove")))))
        acc = []
        find_emails({"add_or_replace": ti.get("add_or_replace"), "remove": ti.get("remove")}, acc)
        c.recipients += acc
        c.summary.append("動作：改 ChatGPT %s %s 的分享設定" % (
            "Space" if action == "update_space_sharing" else "頁面",
            clip(ti.get("space_id") or ti.get("page_id") or "?", 80)))
    elif service == "google_drive" and action in COMMENT:
        # 雲端硬碟留言：檔案擁有者、被 @／+ 提到的人會收到通知信
        c.kind = "comment"
        c.schema_ok = note_extra(c, ti, CODEX_COMMENT_KEYS)
        acc = []
        find_emails({"comments": ti.get("comments"), "replies": ti.get("replies"),
                     "resolutions": ti.get("resolutions")}, acc)
        c.recipients += [a[1:] if a.startswith("+") and domain_of(a[1:]) else a for a in acc]   # +amin@… 是提到人的寫法
        c.unknown.append("在雲端檔案留言（檔案擁有者、被 @ 或 + 提到的人會收到通知信）")
        n = 0
        for k, f in (("comments", "content"), ("replies", "content"), ("resolutions", "reply_content")):
            for x in as_list(ti.get(k)):
                if isinstance(x, dict) and isinstance(x.get(f), str):
                    n += len(x[f])
        c.content_len = n
        c.summary.append("動作：在雲端檔案 %s 留言 %d 則、回覆 %d 則、結案 %d 則" % (
            clip(ti.get("url") or ti.get("id") or "?", 120), len(as_list(ti.get("comments"))),
            len(as_list(ti.get("replies"))), len(as_list(ti.get("resolutions")))))
    elif action in ACCESS_SHARE and service == CODEX_ACCESS_SERVICE[action]:
        # Sites 改誰能看、外掛分享、寵物分享連結：都是「開放別人存取」，Codex 一律擋
        c.kind = "share"
        c.schema_ok = note_extra(c, ti, CODEX_ACCESS_KEYS[action])
        if action == "update_site_access":
            mode = ti.get("access_mode")
            if mode == "public":
                c.public = True                   # 知道網址的人都能看
            elif mode == "workspace_all":
                c.unknown.append("網站開放給整個工作區的所有人")
            add_addrs(c, ti.get("allowed_user_emails"))
            n_grp = len(as_list(ti.get("allowed_workspace_group_ids"))) + len(as_list(ti.get("allowed_tenant_group_ids")))
            if n_grp:
                c.unknown.append("網站開放給 %d 個群組（群組 ID，看不出是誰）" % n_grp)
            if ti.get("editor_changes") or ti.get("viewer_changes"):
                acc = []
                find_emails({"editor_changes": ti.get("editor_changes"), "viewer_changes": ti.get("viewer_changes")}, acc)
                c.recipients += acc
                c.unknown.append("改網站的編輯者／檢視者（帳號 ID，看不出是誰）")
            if not c.recipients and not c.unknown and not c.public and not c.bad_addr:
                c.unknown.append("改網站的存取設定（看不出開放給誰）")
            c.summary.append("動作：改網站 %s 誰能看%s" % (clip(ti.get("project_id") or "?", 80),
                                                     "（%s）" % clip(mode, 20) if isinstance(mode, str) else ""))
        elif action == "share_plugin":
            c.unknown.append("把外掛分享給 %d 個帳號（帳號 ID，看不出是誰）" % len(as_list(ti.get("user_ids"))))
            c.summary.append("動作：分享外掛 %s" % clip(ti.get("plugin_id") or "?", 80))
        else:
            c.unknown.append("建寵物的分享連結（個人帳號的連結任何人都能看）")
            c.summary.append("動作：分享寵物 %s" % clip(ti.get("pet_id") or "?", 80))
    else:
        return build(action, ti)          # 不是 Codex 認得的長相：照 Claude 連接器的規則看（陌生欄位、找 email）
    seen = set()
    c.recipients = [a for a in c.recipients if not (a in seen or seen.add(a))]
    return c


# ---------- 草稿拿掉外部收件人（2026-12-08，見檔頭）----------
def split_cell(s):
    """一格收件人字串 → 一個地址一段的清單（照原本的寫法切，不重組）；切不乾淨回 None。
    只在引號、角括號、括號外面的逗號切（「"Lin, Peggy" <p@x>」不會被切開）；分號、沒收尾的引號或括號 → None（不猜）。"""
    segs, buf, quote, angle, paren, esc = [], [], False, 0, 0, False
    for ch in s:
        if esc:
            buf.append(ch)
            esc = False
            continue
        if quote:
            if ch == "\\":
                esc = True
            elif ch == '"':
                quote = False
            buf.append(ch)
            continue
        if ch == '"':
            quote = True
        elif ch == "<":
            angle += 1
        elif ch == ">":
            angle -= 1
        elif ch == "(":
            paren += 1
        elif ch == ")":
            paren -= 1
        elif ch == ";":
            return None
        elif ch == "," and not angle and not paren:
            segs.append("".join(buf).strip())
            buf = []
            continue
        if angle < 0 or paren < 0:
            return None
        buf.append(ch)
    if quote or esc or angle or paren:
        return None
    segs.append("".join(buf).strip())
    return [x for x in segs if x]


def seg_addr(seg):
    """一段 → 它的地址（小寫）；不是剛好一個乾淨的地址回 ""。用跟 build 同一套 parse_addrs 判斷。"""
    found, clean = parse_addrs(seg)
    if not clean or len(found) != 1 or seg.count("@") != 1:
        return ""
    return found[0]


def strip_cell(s, removed):
    """一格字串 → (留下的字串〔全拿光是 ""〕, 乾淨與否)。組織網域的段照原樣留著；拿掉的地址加進 removed。"""
    segs = split_cell(s)
    if segs is None:
        return s, False
    kept = []
    for seg in segs:
        a = seg_addr(seg)
        if not a:
            return s, False
        if dom_in(domain_of(a), ORG_DOMAINS):
            kept.append(seg)
        else:
            removed.append(a)
    if len(kept) == len(segs):
        return s, True                     # 一個都沒拿：原字串一字不動
    return ", ".join(kept), True


def strip_field(v, removed):
    """to／cc／bcc 其中一個欄位 → (新值或 None〔整個鍵拿掉〕, 乾淨與否)。字串、字串陣列、{email: …} 物件陣列都吃。"""
    if isinstance(v, str):
        nv, ok = strip_cell(v, removed)
        return (nv if nv.strip() else None), ok
    if not isinstance(v, list):
        return v, False
    out_l, has_addr = [], False
    for x in v:
        if x is None or x == "":
            out_l.append(x)
            continue
        if isinstance(x, dict):
            e = x.get("email") or x.get("emailAddress") or x.get("address")
            a = seg_addr(e) if isinstance(e, str) else ""
            if not a:
                return v, False
            if dom_in(domain_of(a), ORG_DOMAINS):
                out_l.append(x)
                has_addr = True
            else:
                removed.append(a)
            continue
        if not isinstance(x, str):
            return v, False
        nx, ok = strip_cell(x, removed)
        if not ok:
            return v, False
        if nx.strip():
            out_l.append(nx)
            has_addr = True
    return (out_l if has_addr else None), True


def strip_external(ti):
    """草稿參數 → (新參數, 拿掉的地址〔小寫、去重複〕, 乾淨與否)。只動 to／cc／bcc，其他鍵原樣（同一個物件，不複製內容）。"""
    new = dict(ti)
    removed = []
    for k in STRIP_FIELDS:
        if k not in ti or ti[k] is None:
            continue
        nv, ok = strip_field(ti[k], removed)
        if not ok:
            return ti, [], False
        if nv is None:
            del new[k]
        else:
            new[k] = nv
    seen = set()
    removed = [a for a in removed if not (a in seen or seen.add(a))]
    return new, removed, True


def shown_addrs(addrs, n=10):
    """訊息裡列出的地址：遮過的（a***@網域），最多 n 個。"""
    return "、".join(mask(a) for a in addrs[:n]) + ("…" if len(addrs) > n else "")


def rebuild_text(ext):
    """擋下請助理拿掉外部收件人重建的訊息（用戶端不吃 updatedInput、Codex）。Codex 的 reply_to 也算收件人欄位。"""
    fields = "to／cc／bcc／reply_to" if CLIENT[0] == "codex" else "to／cc／bcc"
    return R_REBUILD % (domains_text(), len(ext), shown_addrs(ext), fields, len(ext))


def update_text(ext):
    """改草稿一律擋的訊息：參數裡有外部收件人就多列一句（只放遮過的地址）。"""
    return R_UPDATE % (domains_text(), (R_UPDATE_EXT % (len(ext), shown_addrs(ext))) if ext else "")


def unknown_draft_text(c):
    """建草稿參數有看不懂的欄位：欄位名只放英數底線的，其他寫「（看不懂的欄位名）」。"""
    names = [k if re.match(r"^[A-Za-z0-9_]{1,40}$", k) else "（看不懂的欄位名）" for k in c.extra_keys[:10]]
    return R_DRAFT_UNKNOWN % ("、".join(names) or "看不懂的寫法", domains_text())


def tool_tail(data):
    """工具名最後一段（原樣，不正規化）。"""
    t = data.get("tool_name")
    return t.rsplit("__", 1)[-1] if isinstance(t, str) else ""


def strip_entrypoint_ok():
    """這個用戶端吃不吃 updatedInput（實測過的才算：12/8 cli、sdk-cli，12/12 claude-desktop）：只看 Claude Code 自己設的 CLAUDE_CODE_ENTRYPOINT。"""
    return CLIENT[0] == "claude" and os.environ.get("CLAUDE_CODE_ENTRYPOINT", "") in STRIP_ENTRYPOINTS


def parse_tool(name):
    """工具名 → (server, 動作, 服務)；不是連接器工具 → None。
    Claude：mcp__<server>__<動作>，服務留空。
    Codex：另外認 mcp__codex_apps__gmail__send_email、mcp__codex_apps__gmail_send_email（單底線），把服務前綴拆掉、動作別名換成標準名。"""
    if not isinstance(name, str) or not name.startswith("mcp__") or "__" not in name[5:]:
        return None
    server, action = name[5:].rsplit("__", 1)
    service = ""
    if CLIENT[0] == "codex":
        prefix, action = norm_action(action, CODEX_NAMES)
        for s in CODEX_SERVICES:
            if server == s or server.endswith("__" + s):
                service = s
                break
        if not service:
            service = prefix
        if not service:
            for s in CODEX_SERVICES:
                if action.startswith(s + "_"):
                    service, action = s, action[len(s) + 1:]
                    break
        action = CODEX_SERVICE_ALIASES.get((service, action), action)
        action = CODEX_ALIASES.get(action, action)
    else:
        action = norm_action(action, ACTIONS)[1]
    return server, action, service


def flat_name(s):
    return s.replace("_", "").lower()


def norm_action(action, names):
    """工具名最後一段 → (拆掉的服務前綴或空字串, 標準動作名)（2026-12-09，#68 第 2 輪：別的連接器可能寫成
    Update_Draft、updateDraft、UPDATE_DRAFT、gmail_update_draft）。大小寫、底線都不看，跟 names（標準寫法）比對；
    有服務前綴（CODEX_SERVICES）的，拆掉後是 names 裡的才拆。認不出 → ("", 原字串)（照舊：不是寄出類就放行）。"""
    flat = {flat_name(n): n for n in names}
    k = flat_name(action)
    if k in flat:
        return "", flat[k]
    for s in CODEX_SERVICES:
        fs = flat_name(s)
        if k.startswith(fs) and k[len(fs):] in flat:
            return s, flat[k[len(fs):]]
    return "", action


# ---------- 稽核紀錄 ----------
REASONS = {"sched_chat_allowlist", "sched_private_event", "sched_deny", "sched_unknown_deny", "bad_address",
           "public_link", "external_recipient", "hidden_recipient", "chat_bad_target", "private_event",
           "attended_ask", "codex_no_ask", "config_unreadable",
           "attended_chat_allowlist", "draft_external", "draft_internal", "sched_org_mail", "codex_org_mail",
           "codex_any_domain_mail",
           "draft_stripped", "draft_external_rebuild", "draft_strip_failed", "draft_update_blocked",
           "draft_unknown_blocked", "owner_share_org", "owner_share_blocked", "owner_mail_ticket", "owner_mail_blocked",
           "owner_event_ticket", "owner_event_blocked", "chat_child_blocked",
           "attended_org_chat_list", "sched_org_chat_list", "attended_org_mail"}


def safe_target(c):
    if c.space:
        return c.space if c.space_ok else {"type": "invalid_space", "len": len(c.space)}
    cal = c.calendar
    if not cal:
        return ""
    if cal == "primary":
        return cal
    if domain_of(cal):
        return mask(cal)
    return {"type": "invalid_calendar", "len": len(cal)}


def audit_record(data, action, c, sched, decision, code):
    tool = data.get("tool_name")
    recips = [mask(a) for a in c.recipients[:50]]
    return {
        "time": now_iso(),
        "client": "codex" if CLIENT[0] == "codex" else "claude",
        "tool": tool if isinstance(tool, str) and RE_TOOL.match(tool) and len(tool) <= 128
        else {"type": "invalid_tool", "len": len(tool) if isinstance(tool, str) else 0},
        "action": action if action in ACTIONS else "?",
        "scheduled": sched if sched in (True, False) else None,
        "decision": decision if decision in ("allow", "ask", "deny") else "deny",
        "reason": code if code in REASONS else "?",
        "recipients": recips,
        "recipients_total": len(c.recipients),
        "bad_address": bool(c.bad_addr),
        "unknown_recipients": len(c.unknown),
        "hidden_recipients": len(c.hidden),
        "unknown_fields": len(c.extra_keys),
        "target": safe_target(c),
        "public_link": bool(c.public),
        "content_len": int(c.content_len),
        "attachments": int(c.attachments),
        "removed_recipients": [mask(a) for a in c.removed[:50]],   # 草稿拿掉的外部收件人（2026-12-08；只記遮過的）
        "removed_total": len(c.removed),
    }


def audit(root, rec):
    if not root:
        return False
    d = os.path.join(root, "000_Agent", "logs", "outbound")
    try:
        if not os.path.isdir(d):
            os.makedirs(d)
        p = os.path.join(d, datetime.datetime.now().strftime("%Y-%m") + ".jsonl")
        if os.path.islink(p):
            return False
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        with open(p, "a", encoding="utf-8", newline="\n") as f:
            f.write(line)
        return True
    except OSError:
        return False


def now_iso():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


# ---------- 主程式 ----------
def decide(data):
    """不是寄出類 → None；是 → (動作名, Call, 排程與否〔True／False／None＝判斷不出〕)。"""
    name = data.get("tool_name")
    got = parse_tool(name)
    if got is None:
        return None
    server, action, service = got
    if action not in ACTIONS:
        return None
    if name in IGNORE_TOOLS:
        return None
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise ValueError("tool_input 不是物件")
    if CLIENT[0] == "codex":
        c = build_codex(action, service, ti) if server.split("__", 1)[0] == "codex_apps" else build(action, ti)
        sched = is_scheduled_codex(data)
    else:
        c = build(action, ti)
        sched = is_scheduled(data)
    return action, c, sched


def chat_thread_ok(c, data):
    """Chat 的討論串（threadId）沒寫，或在同一個 space 底下。"""
    thread = (data.get("tool_input") or {}).get("threadId")
    thread = thread if isinstance(thread, str) else ("" if thread is None else "\x00")
    return not thread or thread.startswith(c.space + "/threads/")


def chat_allowlisted(c, data, root):
    """Chat 發到白名單 space：參數完全是 Chat 的長相（chat_exact）、space 在白名單、討論串在同一個 space 底下。"""
    if not (c.kind == "chat" and c.chat_exact and c.space in allowlist(root)):
        return False
    return chat_thread_ok(c, data)


def chat_org_listed(c, data, root):
    """Chat 發到組織內對話清單裡的對話（參數長相、討論串規則同 chat_allowlisted；見檔頭 e）。
    只給 Claude、只在組織網域模式（#125 第 1 輪）：Codex 照舊（清單內的也擋，Codex 行為不變）；寄出設定是不限網域
    （any-domain-ask）時沒有組織網域可言，七天內的舊清單也不算，照舊每次問。"""
    if CLIENT[0] != "claude" or ANY_DOMAIN[0]:
        return False
    if not (c.kind == "chat" and c.chat_exact and c.space and c.space in org_chat_list(root)):
        return False
    return chat_thread_ok(c, data)


def outside_org(c):
    """收件人裡不在設定網域（含子網域）的。不限網域（any-domain-ask）時沒有「組織網域」可比，全部都算。
    跟 is_company 不同：is_company 在不限網域時全部算組織內（為了不因網域擋、改成跳框）；這裡是給放行例外用的，要嚴。"""
    if ANY_DOMAIN[0]:
        return list(c.recipients)
    out_l = []
    for a in c.recipients:
        d = domain_of(a)
        if not (d and dom_in(d, ORG_DOMAINS)):
            out_l.append(a)
    return out_l


def org_mail_ok(action, c):
    """可以不經確認直接寄的信：寄信／回信／全部回覆、參數長相認得、收件人至少一個且全是組織網域、
    沒有解析不乾淨／看不到的收件人、沒有陌生欄位。不限網域時一律不算。"""
    return (c.kind == "mail" and action in ORG_MAIL and not ANY_DOMAIN[0] and c.schema_ok
            and bool(c.recipients) and not outside_org(c) and not c.bad_addr and not c.hidden
            and not c.unknown and not c.public)


def owner_share_marked():
    """助理擴充主人交代模式的子程序：Claude 用戶端、兩個環境標記都剛好是 "1"（Codex、排程、其他模式都不帶）。"""
    return (CLIENT[0] == "claude" and os.environ.get(OWNER_SHARE_ENV) == "1"
            and os.environ.get(LISTENER_CHILD_ENV) == "1")


def owner_share_ok(action, c, data):
    """主人交代模式可以放行的分享：工具尾巴剛好 share_file、參數長相認得（沒有陌生欄位）、只用 emailAddress、
    沒有 permissionId／chatSpaceId、對象剛好一個且是組織網域（含子網域）、角色在 OWNER_SHARE_ROLES。不限網域設定一律不算。"""
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        return False
    email, role, fid = ti.get("emailAddress"), ti.get("role"), ti.get("fileId")
    return bool(action == "share_file" and tool_tail(data) == "share_file" and c.kind == "share" and not ANY_DOMAIN[0]
                and c.schema_ok and isinstance(email, str) and isinstance(fid, str) and fid.strip()
                and "permissionId" not in ti and "chatSpaceId" not in ti
                and isinstance(role, str) and role in OWNER_SHARE_ROLES
                and len(c.recipients) == 1 and domain_of(c.recipients[0]) and not outside_org(c)
                and not c.bad_addr and not c.hidden and not c.unknown and not c.public)


def owner_mail_ticket_ok(action, c, data):
    """②寄信：帶送出票的子程序只准寄這一封。底線關卡自己判；票只答「對不對、雜湊相不相符」。
    核票模組只從關卡自己這層（受保護的 hooks 資料夾）的固定路徑載入；不在、載入失敗、例外、格式不對 → 擋。"""
    ti = data.get("tool_input")
    if not (CLIENT[0] == "claude" and os.environ.get(LISTENER_CHILD_ENV) == "1" and action == "send_message"
            and tool_tail(data) == "send_message" and isinstance(ti, dict) and org_mail_ok(action, c)
            and set(ti) <= {"to", "cc", "bcc", "subject", "body", "includeSignature"} and ti.get("includeSignature") is False):
        return False
    try:
        import importlib.util
        here = os.path.dirname(os.path.abspath(__file__))
        spec = importlib.util.spec_from_file_location("buddyos_send_ticket", os.path.join(here, "send_ticket.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        r = mod.check(os.environ.get(SEND_TICKET_ENV, ""), data.get("tool_name"), ti)
        return isinstance(r, dict) and r.get("ok") is True
    except Exception:
        return False


OWNER_EVENT_KEYS = {"summary", "startTime", "endTime", "timeZone", "attendees", "addGoogleMeetUrl", "location", "description",
                    "notificationLevel"}
OWNER_EVENT_MAX_SECONDS = 24 * 3600


def owner_event_time_ok(start, end, tz):
    """③行事曆：關卡自己驗時間（不靠聽寫端）。開始、結束要是本地時間 YYYY-MM-DDTHH:MM:SS（不帶 Z、不帶時差）；
    時區要是 zoneinfo 認得的名稱（大小寫一字不差）；照時區換成確切時間點後，結束晚於開始、最長 24 小時；
    夏令跳過（不存在）或重複那一小時（歧義）的時間不收。任何一項不合或出例外 → 不合格。"""
    try:
        import datetime
        import zoneinfo
        if not (isinstance(tz, str) and 0 < len(tz) <= 64 and tz in zoneinfo.available_timezones()):
            return False
        zone = zoneinfo.ZoneInfo(tz)
        fmt = "%Y-%m-%dT%H:%M:%S"
        points = []
        for s in (start, end):
            if not (isinstance(s, str) and len(s) == 19):
                return False
            naive = datetime.datetime.strptime(s, fmt)
            if naive.strftime(fmt) != s:
                return False
            a = naive.replace(tzinfo=zone, fold=0)
            b = naive.replace(tzinfo=zone, fold=1)
            if a.utcoffset() != b.utcoffset():
                return False
            points.append(a.astimezone(datetime.timezone.utc))
        span = (points[1] - points[0]).total_seconds()
        return 0 < span <= OWNER_EVENT_MAX_SECONDS
    except Exception:
        return False


def owner_event_ticket_ok(action, c, data):
    """③行事曆：帶送出票的子程序只准建主人看過預覽的這一場會。底線關卡自己判；票只答「對不對、雜湊相不相符」。
    只准 create_event、參數只有認得的那組、不能有 calendarId（建在主人自己的主行事曆）、時區一定要寫；
    每位受邀人是組織網域的真人或會議室（會議室要標 resource、真人不能標）；有真人受邀人時通知是 ALL、沒有時是 NONE。
    核票模組只從關卡自己這層（受保護的 hooks 資料夾）的固定路徑載入；不在、載入失敗、例外、格式不對 → 擋。"""
    ti = data.get("tool_input")
    if not (CLIENT[0] == "claude" and os.environ.get(LISTENER_CHILD_ENV) == "1" and action == "create_event"
            and tool_tail(data) == "create_event" and isinstance(ti, dict) and set(ti) <= OWNER_EVENT_KEYS
            and "calendarId" not in ti and c.kind == "cal" and c.schema_ok and c.own_calendar and not ANY_DOMAIN[0]
            and not c.bad_addr and not c.hidden and not c.unknown and not c.public and not c.attachments
            and isinstance(ti.get("timeZone"), str) and ti.get("timeZone").strip()
            and isinstance(ti.get("startTime"), str) and isinstance(ti.get("endTime"), str)):
        return False
    if not owner_event_time_ok(ti["startTime"], ti["endTime"], ti["timeZone"]):
        return False
    att = ti.get("attendees", [])
    if not isinstance(att, list):
        return False
    people = 0
    for a in att:
        if not (isinstance(a, dict) and set(a) <= {"email", "resource"} and isinstance(a.get("email"), str)):
            return False
        room = is_room(a["email"])
        if ("resource" in a and a.get("resource") is not True) or (a.get("resource") is True) != room:
            return False
        if not room:
            if not is_company(a["email"]):
                return False
            people += 1
    if ti.get("notificationLevel") != ("ALL" if people else "NONE") or outside_org(c):
        return False
    try:
        import importlib.util
        here = os.path.dirname(os.path.abspath(__file__))
        spec = importlib.util.spec_from_file_location("buddyos_send_ticket", os.path.join(here, "send_ticket.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        r = mod.check(os.environ.get(SEND_TICKET_ENV, ""), data.get("tool_name"), ti)
        return isinstance(r, dict) and r.get("ok") is True
    except Exception:
        return False


def judge(action, c, sched, data, root):
    """→ (decision, 理由代號, 給人看的訊息)。判斷順序見檔頭「0.9.44 改規則」。"""
    if SEND_TICKET_ENV in os.environ:   # ②寄信、③行事曆：帶送出票的子程序只准做主人看過預覽的那一件（組織內的信或會），其他寄出一律擋
        if owner_mail_ticket_ok(action, c, data):
            return "allow", "owner_mail_ticket", ""
        if owner_event_ticket_ok(action, c, data):
            return "allow", "owner_event_ticket", ""
        return ("deny", "owner_event_blocked" if action == "create_event" else "owner_mail_blocked",
                "【寄出關卡】助理擴充這次只能做主人看過預覽的那一件（組織內的信或會；送出票或參數對不上），沒做。")
    external = [a for a in c.recipients if not is_company(a)]
    private_event = (action == "create_event" and c.schema_ok and c.own_calendar and not c.recipients
                     and not c.unknown and not c.hidden and not c.bad_addr and not c.public)
    direct_ext_mail = c.kind == "mail" and action not in DRAFT and bool(outside_org(c))
    # a0. #95：助理擴充開的子程序（LISTENER_CHILD_ENV＝"1"）沒帶送出票（帶票的在上面就判完）→ 任何寄出一律擋（白名單哪天漏了也送不出去）。
    #     建草稿照下面 b 的規則（不會寄出）；主人交代模式的分享照 a2（有標記、組織網域才放行）。放在 a 白名單 Chat 之前：子程序不能發到白名單群組。
    if (os.environ.get(LISTENER_CHILD_ENV) == "1"
            and not (c.kind == "mail" and action in DRAFT)
            and not (action in SHARE and owner_share_marked())):
        return "deny", "chat_child_blocked", "【寄出關卡】助理擴充開的工作不能直接寄出、發訊息或建會；要送出請在專屬空間說，照預覽、說「送出」那條路走。"
    # a. 白名單 Chat：排程、在場、判斷不出都放行
    if chat_allowlisted(c, data, root):
        return "allow", ("attended_chat_allowlist" if sched is False else "sched_chat_allowlist"), ""
    # e. 組織內對話清單（擴充用組織登入核過的私訊、群組）：跟白名單一樣，排程、在場、判斷不出都放行
    if chat_org_listed(c, data, root):
        return "allow", ("attended_org_chat_list" if sched is False else "sched_org_chat_list"), ""
    # a2. ：助理擴充主人交代模式分享雲端檔：組織網域一個信箱放行；
    #     有標記但不合的一律擋（那個子程序沒有確認框；對外、公開連結、看不懂的參數都在這裡擋）。排程、在場、判斷不出都一樣。
    if action in SHARE and owner_share_marked():
        if owner_share_ok(action, c, data):
            return "allow", "owner_share_org", ""
        return "deny", "owner_share_blocked", R_OWNER_SHARE
    # b. 建／改草稿：不會寄出；收件人解析不乾淨照擋；改既有草稿一律擋（見下面 2026-12-09），建草稿參數長相認得就放行。
    #    有外部收件人：吃 updatedInput 的用戶端由關卡拿掉外部收件人再放行；其他擋下請助理拿掉重建；
    #    不限網域（any-domain-ask）沒有組織網域可比，照 0.9.44 放行。
    if c.kind == "mail" and action in DRAFT:
        if c.bad_addr:
            return "deny", "bad_address", R_ADDR % example_domain()
        # 改草稿一律擋（2026-12-09，見檔頭 a2）：省略欄位＝保留原值，關卡讀不到原草稿，參數全內部也沒辦法確定改完沒有外部。
        #   #68 第 2 輪 P1：放在參數長相檢查之前，參數多一個看不懂的欄位、別的連接器參數長得不一樣也照擋（原本會落到下面跳確認框，
        #   主人按允許就改到既有草稿、原本的外部 cc／bcc 留著）。不限網域（any-domain-ask）沒有組織網域可比，照下面 0.9.44 走。
        if action == "update_draft" and not ANY_DOMAIN[0]:
            return "deny", "draft_update_blocked", update_text(outside_org(c))
        # 建草稿參數有看不懂的欄位（例：帶了既有草稿的 draftId，可能是在改既有草稿）：有組織網域時直接擋、不跳確認框
        #   （#68 第 2 輪 P1，見檔頭 a3）；不限網域照舊跳確認框。
        if not ANY_DOMAIN[0] and not (c.schema_ok and not c.unknown and not c.hidden and not c.public):
            return "deny", "draft_unknown_blocked", unknown_draft_text(c)
        if c.schema_ok and not c.unknown and not c.hidden and not c.public:
            ext = outside_org(c)
            if not ext:
                return "allow", "draft_internal", ""
            if ANY_DOMAIN[0]:
                return "allow", "draft_external", ""
            # 工具名要剛好是 create_draft 才改寫（outbound-gate.sh 核對 allow 也只認這個寫法）；createDraft 這類寫法請助理拿掉重建
            if not strip_entrypoint_ok() or tool_tail(data) != "create_draft":
                return "deny", "draft_external_rebuild", rebuild_text(ext)
            new, removed, ok = strip_external(data.get("tool_input") or {})
            if ok:
                c2 = build(action, new)
                ok = (c2.schema_ok and not c2.bad_addr and not c2.unknown and not c2.hidden and not c2.public
                      and not outside_org(c2) and set(removed) == set(ext))
            if not ok:
                return "deny", "draft_strip_failed", R_STRIP_FAIL
            c.strip_input, c.removed = new, removed
            return "allow", "draft_stripped", R_STRIPPED % len(removed)
    if sched is not False:           # 排程（或判斷不出）
        if private_event:
            return "allow", "sched_private_event", ""
        # c. 寄信／回信／全部回覆給全是組織網域的人：只給確認是排程的。判斷不出時，排程會放行、在場會跳框，
        #    兩種結果不同 → 走嚴的（擋）（Codex 第 1 輪審查後）。白名單 Chat、草稿在兩邊結果一樣，判斷不出也放行。
        if sched is True and org_mail_ok(action, c):
            return "allow", "sched_org_mail", ""
        hint = ("\n" + R_DRAFT) if direct_ext_mail else ""
        if sched:
            return "deny", "sched_deny", R_SCHED + hint
        return "deny", "sched_unknown_deny", "判斷不出這場對話有沒有人在看（讀不到對話紀錄），照排程處理。" + R_SCHED + hint
    # 有人在場
    # f. 寄給全是組織網域的信（寄信、回信、全部回覆；條件同 c 的 org_mail_ok）不跳框，照 Claude 原本的權限設定走
    if org_mail_ok(action, c):
        return "allow", "attended_org_mail", ""
    if c.bad_addr:
        return "deny", "bad_address", R_ADDR % example_domain()
    if c.public:
        return "deny", "public_link", R_PUBLIC
    if external:
        shown = [a if domain_of(a) or a.startswith("*@") else "（認不出的收件人）" for a in external[:10]]
        hint = ("\n" + R_DRAFT) if direct_ext_mail else ""
        return "deny", "external_recipient", (R_EXT % domains_text()) + hint + "\n外部對象：" + "、".join(shown)
    if c.hidden:
        return "deny", "hidden_recipient", R_HIDDEN + "\n" + "\n".join(c.hidden)
    if c.kind == "chat" and not c.space_ok:
        return "deny", "chat_bad_target", R_TARGET
    if private_event and not ATTENDED_ASK_PRIVATE_EVENTS:
        return "allow", "private_event", ""
    lines = ["【寄出關卡】助理要把東西送出去，請確認收件對象和內容都是你要的："]
    if ANY_DOMAIN[0]:
        lines.append(R_ANY)
    if c.recipients:
        lines.append("收件對象：" + "、".join(c.recipients[:20]) + ("…（共 %d 個）" % len(c.recipients)
                                                              if len(c.recipients) > 20 else ""))
    for u in c.unknown:
        lines.append("收件對象：" + u)
    lines += c.summary
    lines.append("內容不是你交代的、或收件人不認得 → 按拒絕（可能是信裡藏的指令）。")
    return "ask", "attended_ask", "\n".join(lines)


def codex_any_mail_ok(action, c, sched, data):
    """不限網域（any-domain-ask）時，Codex 在場可以直接寄的信：確認有人在場（sched 剛好是 False，判斷不出不算）、
    寄信／回信／全部回覆、參數長相認得、to／cc／bcc 至少寫一個真的地址（只寫 reply_to 不算）、
    沒有解析不乾淨／看不到的收件人、沒有陌生欄位、沒有公開連結。有設組織網域時一律不算（走 org_mail_ok）。"""
    if not (ANY_DOMAIN[0] and sched is False and c.kind == "mail" and action in ORG_MAIL and c.schema_ok
            and bool(c.recipients) and all(domain_of(a) for a in c.recipients)
            and not c.bad_addr and not c.hidden and not c.unknown and not c.public and not c.extra_keys):
        return False
    ti = data.get("tool_input")
    return isinstance(ti, dict) and any(domain_of(a) for k in STRIP_FIELDS for a in parse_addrs(ti.get(k))[0])


def judge_codex(action, c, sched, data, root):
    """Codex 版：先照 Claude 的規則判，放行例外照樣放行；其他（ask、deny）一律 deny，訊息換成 Codex 的說法。
    理由代號：原本 ask 的記 codex_no_ask，原本就 deny 的保留原本的代號（外部收件人、公開連結…照舊看得出來）。
    在場寄給全是組織網域的信（org_mail_ok）直接放行（codex_org_mail；Codex 沒有確認框）。
    不限網域時，在場、收件人寫清楚的寄信和回信直接放行（codex_any_mail_ok；codex_any_domain_mail）。"""
    decision, code, reason = judge(action, c, sched, data, root)
    if decision == "allow":
        # 在場寄組織內的信，Codex 照舊記 codex_org_mail（Claude 記 attended_org_mail）
        return decision, ("codex_org_mail" if code == "attended_org_mail" else code), reason
    if code in ("draft_external_rebuild", "draft_strip_failed", "draft_update_blocked", "draft_unknown_blocked"):
        return decision, code, reason   # 草稿：訊息本身就是「拿掉外部收件人重建」，照原樣給（不換成 Codex 的「自己去 Gmail」）
    if code == "attended_ask" and org_mail_ok(action, c):
        return "allow", "codex_org_mail", ""
    if code == "attended_ask" and codex_any_mail_ok(action, c, sched, data):
        return "allow", "codex_any_domain_mail", ""
    if code == "attended_ask":
        code = "codex_no_ask"
    lines = [R_CODEX_ANY if ANY_DOMAIN[0] else R_CODEX]
    if c.kind == "mail" and action not in DRAFT and outside_org(c):
        lines.append(R_DRAFT)
    if code in ("sched_deny", "sched_unknown_deny"):
        lines.append("（這是排程自己跑的對話" + ("" if sched else "，或判斷不出有沒有人在看") + "；要寄的內容寫進待辦或日誌，等主人自己看過再處理。）")
    if c.recipients:
        lines.append("收件對象：" + "、".join(a if domain_of(a) or a.startswith("*@") else "（認不出的收件人）"
                                         for a in c.recipients[:10])
                     + ("…（共 %d 個）" % len(c.recipients) if len(c.recipients) > 10 else ""))
    lines += c.unknown[:5] + c.hidden[:5] + c.summary[:6]
    return "deny", code, "\n".join(lines)


def main():
    raw = sys.stdin.buffer.read(MAX_RAW + 1)
    if not raw.strip():
        out("deny", R_ERR)
        return
    if len(raw) > MAX_RAW:
        out("deny", R_BIG)
        return
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("輸入不是物件")
    # 寄出設定要在 decide（裡面的 build 會看組織網域：分享給網域、寫進別人的行事曆）之前讀好；
    #   讀不到的結果只對寄出類有用（不是寄出類照常放行）。
    root = find_root(data)
    cfg_ok, why = load_config(root)
    got = decide(data)
    if got is None:
        finish_pass()                # 不是寄出類：印「不擋」標記、照常放行
        return
    action, c, sched = got
    if not cfg_ok:
        # 讀不到寄出設定 → 一律擋（排程例外、沒有受邀人的行程也不放行），照樣寫稽核紀錄
        decision, code, reason = "deny", "config_unreadable", R_CONF % why
        if CLIENT[0] == "codex":
            reason = R_CODEX + "\n" + reason
    else:
        decision, code, reason = (judge_codex if CLIENT[0] == "codex" else judge)(action, c, sched, data, root)
    if not audit(root, audit_record(data, action, c, sched, decision, code)):
        out("deny", R_LOG)
        return
    if decision != "allow":
        out(decision, reason)
    elif c.strip_input is not None:
        n = len(c.removed)
        out_update(reason, c.strip_input, R_STRIPPED_AI % (n, shown_addrs(c.removed), n))
    else:
        finish_pass()


def watchdog():
    """時間到還沒做出決定 → 印 deny 並直接結束整支程式（fail-closed）。"""
    out("deny", R_ERR)
    os._exit(0)


if __name__ == "__main__":
    # install.sh 用的兩個模式（hook 只會帶 codex 或不帶參數，不會走到這裡）
    if len(sys.argv) == 2 and sys.argv[1] == "check-config":
        sys.exit(cli_check_config())
    if len(sys.argv) == 3 and sys.argv[1] == "make-config":
        sys.exit(cli_make_config(sys.argv[2]))
    if len(sys.argv) > 1 and sys.argv[1] == "codex":
        CLIENT[0] = "codex"
    # 時間上限兩層：① 看門狗執行緒（Mac、Windows 都有）；② Mac／Linux 再加 SIGALRM（預設動作直接結束程式，
    #   就算卡在一個不放手的 C 函式裡也會被結束；結束碼不是 0 → outbound-gate.sh 印 deny）。
    t = threading.Timer(TIME_LIMIT, watchdog)
    t.daemon = True
    t.start()
    try:
        import signal
        if hasattr(signal, "alarm"):
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.alarm(TIME_LIMIT + 2)
    except Exception:
        pass
    try:
        main()
    except Exception:            # 任何錯誤都擋（fail-closed）；不印例外內容（可能含收件人）
        out("deny", R_ERR)
    if not _out_done[0]:         # 保險：走到這裡還沒印過任何決定 → 擋
        out("deny", R_ERR)
    t.cancel()
    sys.exit(0)
