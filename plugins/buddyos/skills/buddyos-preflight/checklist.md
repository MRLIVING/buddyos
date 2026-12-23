# 建助理前健檢：檢查列表

這份是健檢項目的**唯一來源**。跑法寫在同資料夾的 `SKILL.md`；要加、改、拿掉項目只改這份。

## 目錄

- 必過（沒過就不建助理）：1. Code 分頁 · 2. 助理資料夾的狀態 · 3. Git · 3.5. Python · 4. gh · 5. GitHub 已登入 · 6. Gmail 連接器 · 7. 行事曆連接器
- 建議有（沒有也能建）：8. Obsidian · 9. 垃圾桶工具
- 只提醒（不打勾、不擋）：10. 模型選 Sonnet 就夠

每一項固定 4 欄：

- **查什麼**：這項在確認什麼、為什麼要。
- **怎麼查**：給 AI 的指令。照寫的查，結果照實記。
- **沒過怎麼辦**：誰處理（使用者自己／助理幫忙／找維護者）、怎麼處理。
- **擋不擋**：必過（沒過就不建助理）／建議有（列出來、照樣建）／只提醒。

有些項目另外標「只有 Windows」「Codex」。

**新建和升級擋的不一樣**：
- **新建**（建助理、上次沒建完、使用者單獨說「健檢」）：「必過」每一項都擋。
- **手動升級**（包含 `/buddyos-upgrade`）：第 2 項（資料夾狀態）、第 3 項（Git）和第 3.5 項（Python）都擋；其他「必過」項目照查、照實列出來，旁邊寫「升級不擋」。Python 先過，才跑需要它的升級檢查程式。
- **在 Codex 裡跑**：第 1 項（Code 分頁）、第 6 項（Gmail）、第 7 項（行事曆）不擋，照實列出查到的結果、旁邊寫「Codex 不擋」；其他照上面兩條。

先判斷是 Mac 還是 Windows（不用問使用者）：用 Bash 跑 `pwd`，`/Users/...` 是 Mac，`/c/...` 這種是 Windows 的 Git Bash。下面寫的 `skill 資料夾` 是 `SKILL.md` 給的那個資料夾。要照別份說明（buddyos-create 的 01、05，基本規矩 `safety.md`）做的，路徑和何時讀都在 `SKILL.md`「會用到的別份說明」那張表，回那張表找，不在這裡往下跳。

---

## 必過（沒過就不建助理）

### 1. 在 Claude 桌面 app 的 Code 分頁

- **查什麼**：使用者是在 Claude 桌面 app 的 Code 分頁跟你講話。指令列（CLI）、網頁版跑不了自動排程，選 No folder 讀不到助理資料夾。
- **怎麼查**：用 Bash 跑 `echo "entrypoint=$CLAUDE_CODE_ENTRYPOINT desktop=$CLAUDE_CODE_DESKTOP_APP_VERSION"`。
  - `entrypoint=claude-desktop` → ✓。（來源：2026-10-13 在 Mac 的 Claude 桌面 app Code 分頁實際看到 `CLAUDE_CODE_ENTRYPOINT=claude-desktop`，同時有 `CLAUDE_CODE_DESKTOP_APP_VERSION`。）
  - 是別的值（例如 `cli`）→ ☐。
  - 兩個都是空的 → 查不到，不要猜：問使用者一題「你現在是在 Claude 桌面 app 的 Code 分頁跟我講話嗎？」他說是 → ✓（清單上註明「使用者確認」）；說不是或不確定 → ☐。
  - 待驗：Windows 桌面 app 是不是一樣是 `claude-desktop`；指令列是不是 `cli`；Cowork 會是什麼值。
- **沒過怎麼辦**（使用者自己）：請他打開 Claude 桌面 app → Code 分頁 → 選要放助理的資料夾，在那裡再說一次「健檢」（或打 `/buddyos-create`）。這項在這場對話裡修不好，講完就停。
- **擋不擋**：必過（手動升級只列不擋）。
- **Codex**：不擋（Codex 沒有 Code 分頁）。照實寫「在 Codex 裡」，旁邊寫「Codex 不擋」。

### 2. 助理資料夾的狀態對

- **查什麼**：助理要建在空的資料夾，或這裡已經是助理（升級、上次沒建完）。裡面有別的東西時，不能建在這裡，要先選好位置。
- **怎麼查**：照建助理說明 01「第 0 步」的判斷（見 SKILL.md「會用到的別份說明」）（`pwd`、`ls -A`，`.claude/` 再看一層）：
  - 算空的 → ✓，清單寫「空的，建在這裡」。
  - 有 `000_Agent` → ✓，清單寫「已經是助理」。
  - 其他（有別的東西）→ 先 ☐，照下面處理。
- **沒過怎麼辦**（問使用者一題）：照 01「情況 3」第 1、2 步問他要建在哪、檢查那個位置（不存在或算空的才行）。選到可以用的位置 → ✓，清單寫「建在 <位置>」；**記住這個位置**，回到 buddyos-create 時就用它，不再問一次（01 寫了「使用者一開始就講了位置，就用那個位置，不再問」）。
  - 使用者是單獨說「健檢」、現在還沒要建 → 不用問位置，寫「☑ 這個資料夾有別的東西，建助理時再選位置」。
  - 這裡任何檔都不動、不新增。
- **擋不擋**：必過。

### 3. Git

- **查什麼**：
  - Windows：助理開場、收尾自動跑的小程式，和建助理時放檔案，都要靠 Git for Windows 附的 Git Bash。
  - Mac：存檔點和備份到 GitHub 都要靠 git。Mac 的 git 要先裝 Apple 的「開發者工具」（Command Line Tools）才能用；沒裝時一叫 git 就會跳安裝視窗或失敗，助理的存檔點和備份都接不上。
- **怎麼查**：
  - Windows → 用 Bash 跑 `git --version`。有印出版本號 → ✓（清單上寫實際版本號，不要自己填）。連 Bash 都跑不起來（工具直接報錯）也算 ☐。
  - Mac → **不要直接跑 `git --version`**（沒裝開發者工具時會跳視窗）。先用 Bash 跑 `ls /opt/homebrew/bin/git /usr/local/bin/git 2>/dev/null; xcode-select -p 2>/dev/null`：
    - 有印出 Homebrew 的 git 路徑 → 跑那個路徑加 `--version`，印得出版本號 → ✓。
    - `xcode-select -p` 印出一個路徑 → 跑 `ls -d "<那個路徑>"` 確認資料夾在，再跑 `/usr/bin/git --version`，印得出版本號 → ✓。
    - 都沒有、或版本號印不出來 → ☐。
- **沒過怎麼辦**：
  - Windows（使用者自己；你不代裝、也不給他貼到指令視窗的安裝指令）：
    - 沒裝 → 請他到 Git 官網（https://git-scm.com）下載 Windows 版，每一頁照預設按下一步；裝好後**把 Claude app 整個關掉再打開**，回來說「健檢」。
    - 他說裝了還是找不到 → 請他把 Claude app 整個關掉再打開，再查一次。
  - Mac（使用者照系統視窗自己裝；你不代裝、不代輸電腦密碼）：先說「Mac 要先裝 Apple 的開發者工具，git 才能用。我叫系統跳出安裝視窗，請你按『安裝』、同意條款；要輸入電腦密碼的話你自己輸入。檔案比較大，可能要等十幾分鐘，裝好跟我說『健檢』。」再用 Bash 跑 `xcode-select --install`（只是叫系統跳出視窗）。印出已經裝過（already installed）→ 再查一次。視窗沒跳出來、受管理的電腦不准安裝 → 請他找維護者。（待驗：使用者電腦實際跳不跳視窗、要多久、裝完 Code 分頁要不要重開）
  - 處理 2 次還是 ☐ → 「這項我這邊看不到，請截圖回報維護者」，停。
- **擋不擋**：必過（新建、手動升級都擋；沒有 git，Windows 的助理檔案放不進去，Mac 的存檔點和備份接不上）。

### 3.5. Python（新建、升級都必過）

- **查什麼**：待辦與 Ask_God 的新增、更新、檢查、資料轉換都需要可執行的 Python 與標準函式庫；不是只看版本字串。相容門檻是 Python 3.7（程式使用 `datetime.date.fromisoformat`），新裝請用 Python 官網目前支援的穩定版，不裝過時的 3.7。不需要 pip 套件或虛擬環境。
- **怎麼查**：用 Bash 跑 `bash "<skill 資料夾>/scripts/python.sh" check`。新建與升級一律用這支共用程式，不另外寫探測指令。
  - 結束碼 0、印 `PYTHON=ok|<版本>|<指令>|<執行檔>` → ✓，清單寫實際版本。記下指令，後面執行 Python 都用它（例如 Windows 的 `py -3`，不是不帶參數的 `py`）；也可用 `bash "<skill 資料夾>/scripts/python.sh" run <Python 參數...>`。
  - 程式會實際匯入待辦／Ask_God 所需標準庫並驗證日期、JSON，再對 plugin 範本的 `todo.py`、`ask.py` 跑 `--help`（只讀、不碰真正助理資料）。Windows 依序查 `py -3`、`python`、`python3`；其他系統查 `python3`、`python`、`py -3`。每個候選都要探測和範本程式都過才選，範本程式跑不動就試下一個（`py -3` 跑不動時先改用它找到的真實執行檔再試）；全部跑不動才印 `PYTHON=broken`。Microsoft Store（`WindowsApps`）底下的 `python`／`python3` 是商店捷徑，跳過不執行；同一層的 `py`（照下面裝的 Python Install Manager 就在這裡）照樣探測。Python 2、版本太舊或執行失敗都不算。全部不能用、但看過 `WindowsApps` 底下的捷徑時，會多印一行 `PYTHON_STORE=<路徑>`：意思是這台有商店版捷徑但跑不了助理程式，不用重裝它，照下面處理。
  - macOS 不保證內建可用的 Python。`/usr/bin/python3` 是未啟用的開發者工具殼時跳過，檢查不叫出安裝視窗。Windows 探測關閉 launcher 的自動安裝，不在「先查」階段下載。
  - 失敗 → ☐，寫「Python 還不能執行」，不改用手寫待辦當成通過、不把「沒查到」說成沒有待辦。
- **沒過怎麼辦**（助理帶著使用者，一次一步）：先說「助理管理待辦和問題需要 Python。我帶你裝官方版，裝好重開再幫你檢查。」使用者說好才開始安裝步驟；系統按鈕、條款、電腦密碼由使用者自己操作。已有可用版本就沿用，不重複安裝、不改系統預設、不移除舊版。
  - **Windows**：先查 `pymanager help`；已裝管理器就沿用，不重裝。需要裝管理器時先跑 `winget --version`：有 winget → 用 `winget show --id Python.PythonInstallManager -e --source winget` 查當下選到的版本與官方安裝網址，核對發行者為 Python Software Foundation、下載來源為 python.org；由該網址及回應標頭查實際檔名與大小，先告知使用者並取得下載、安裝及條款同意，才由助理跑 `winget install --id Python.PythonInstallManager -e --source winget --accept-source-agreements --accept-package-agreements --no-upgrade`。沒有 winget → 先請使用者打開 Microsoft Store 搜「應用程式安裝程式」（App Installer）按「更新」（winget 跟著它來），完全重開 Claude／Codex 再跑 `winget --version`；還是沒有才帶使用者到 https://www.python.org/downloads/windows/，同樣先查明並告知官方檔名、來源、大小，同意後由使用者下載 Python Install Manager、打開按 Install；除了更新「應用程式安裝程式」，不為了 Python 另外下載 winget 安裝檔。管理器裝好不代表已有執行環境：用 `pymanager list --online --one --format=json default` 查將安裝的版本及下載網址，核對 runtime 也來自 python.org，再查實際檔名與大小、告知並取得同意，才跑 `pymanager install default`；只接受官方目前支援的穩定版，若 default 被個人設定改成舊版或預覽版就依官方清單選支援的穩定版 tag，不改使用者設定。用明確的 `pymanager` 避免舊 `py` launcher 衝突，不把 `py install` 當成新版管理器。查不到檔名、來源或大小時不猜、不先下載；剛裝好找不到 `pymanager` 時先完全重開 Claude／Codex 再接續，不重複安裝。重開後仍找不到、winget／安裝被擋或失敗、畫面不同或受管理的電腦不准安裝 → 停下回報並請使用者截圖找維護者，不換工具繞過。若使用者已拿到官方傳統 `.exe` 安裝器，才依該畫面勾 Add python.exe to PATH、按 Install Now。指令由助理執行，不叫使用者貼終端機指令。
  - **Mac**：帶使用者到 https://www.python.org/downloads/macos/ 選目前支援這台 macOS 的穩定版 `.pkg`，打開後依安裝器繼續；不要說 Mac 一定內建、也不要為了 Python 一律要求裝開發者工具。Git 所需的開發者工具仍照第 3 項處理。
  - 安裝後完全關掉 Claude／Codex 再打開，在原本資料夾說「健檢」或「升級助理」，先重跑這一項；PATH 還沒更新不能說已通過。管理政策擋安裝、使用者暫時不裝、或處理 2 次還沒過 → ☐，說明卡點並停在這裡，請找維護者；不繞過。
  - 安裝依據：[Python 官方 Windows 說明](https://docs.python.org/3/using/windows.html)、[macOS 說明](https://docs.python.org/3/using/mac.html)、[WinGet show](https://learn.microsoft.com/en-us/windows/package-manager/winget/show)／[install](https://learn.microsoft.com/en-us/windows/package-manager/winget/install)、[Python 管理器的官方 WinGet 清單](https://github.com/microsoft/winget-pkgs/tree/master/manifests/p/Python/PythonInstallManager)。以使用者實際畫面為準；Windows 安裝與重開後端到端仍待實機驗證。
- **擋不擋**：必過（新建、續建、單獨健檢、手動升級、Codex 都必過）。沒有 Python 不開始安裝／升級，也不宣稱健檢通過。

### 4. gh（GitHub 的指令工具）

- **查什麼**：建助理時要用 gh 在使用者自己的 GitHub 帳號建私有 repo，把助理資料夾備份上去，之後每小時自動備份。
- **怎麼查**：用 Bash 跑 `gh --version`。
  - Mac 找不到 → 再試 `~/.local/bin/gh --version`、`/opt/homebrew/bin/gh --version`、`/usr/local/bin/gh --version`，有就 ✓（後面的 gh 都用那個完整路徑）。
  - 有印出版本號 → ✓。
- **沒過怎麼辦**：
  - Mac（助理在背景裝；不用 Homebrew）：照基本規矩 `safety.md`「Mac 裝 gh」那段做（見 SKILL.md「會用到的別份說明」）：查好檔名、來源、大小 → **先跟使用者說、他說好才下載** → 下載 GitHub 官方的 macOS 壓縮檔、驗證、解壓到 `~/.local/bin`、設 PATH。下載指令被自動關卡擋下就停，不換寫法；任何一步不行 → 照那段第 6 點請使用者自己到 https://cli.github.com 選「macOS — Download binary」下載，好了跟我說，我再照那段先驗過（對 GitHub 官方的對照檔驗 SHA-256）再放好；`~/.local/bin/gh` 已經有東西就停下回報、不蓋。（待驗：使用者電腦端到端走一次、自動關卡擋不擋下載指令）
  - Windows（助理幫忙裝）：先說「我幫你裝 GitHub 的指令工具，可能會跳出『是否允許變更』的視窗，請按『是』。」再跑 `winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements`。裝好後再跑一次 `gh --version`；找不到 → 請他把 Claude app 整個關掉再打開，回來說「健檢」。`winget` 不在 → 先請使用者到 Microsoft Store 更新「應用程式安裝程式」（App Installer），完全重開 Claude 再試。下載失敗（例：`504`、連線逾時這類伺服器或網路錯誤）→ 同一個指令重試一次。重試還是失敗、更新後仍沒有 `winget`、受管理的電腦不准安裝 → 請他找維護者。（Windows 整段已實機走過，包括 UAC 視窗（維護者 2026-12-02 確認已驗））
- **擋不擋**：必過。

### 5. GitHub 已登入

- **查什麼**：gh 已經用使用者**自己的個人** GitHub 帳號登入，備份才推得上去。
- **怎麼查**：gh 還沒過（第 4 項 ☐）→ 這項也 ☐，寫「先裝好 gh」。有 gh → 跑 `gh auth status`：顯示已登入 github.com → ✓（清單寫登入的帳號名稱）；沒登入 → ☐。
- **沒過怎麼辦**（助理帶、使用者自己在瀏覽器按）：照基本規矩 `safety.md`「備份到 GitHub」第 4 步的做法（見 SKILL.md「會用到的別份說明」；助理資料夾還沒裝好也讀同一份）：
  1. 先問一題：「你有自己的 GitHub 帳號了嗎？（用你自己的工作信箱申請的那個）」沒有 → 請他自己到 https://github.com/signup 用**自己的工作信箱**申請（免費；不用私人信箱、也不要用共用信箱；你不代辦），好了回來說「健檢」，停。
  2. 有 → 先說：「接下來會打開瀏覽器，請你登入自己的 GitHub 帳號、按授權。帳號密碼你自己在瀏覽器輸入，我不會碰。」再用**背景執行**跑 `gh auth login --web --git-protocol https --hostname github.com`。讀它的輸出裡的一次性代碼（像 `ABCD-1234`），唸給使用者，請他在跳出來的頁面（沒跳出來就自己打開 https://github.com/login/device）貼上、按授權。
  3. 使用者說好了 → 跑 `gh auth status` 確認登入了，再跑 `gh auth setup-git`（讓 git 推的時候用這個登入）。
  4. 等了 10 分鐘還沒好、登入失敗 → ☐，請他再說一次「健檢」重來；處理 2 次還是不行 → 截圖找維護者。
  - **你絕不代輸帳號、密碼、token**，也不請使用者貼給你；他貼了也不用、不寫進任何檔。
  - 待驗：背景執行讀一次性代碼在 Code 分頁可不可行。
- **擋不擋**：必過（手動升級只列不擋）。

### 6. Gmail 連接器

- **查什麼**：使用者的 Claude 帳號接好了 Gmail，早安整理才看得到重要的未讀信。
- **怎麼查**：用 ToolSearch 搜 `gmail`（連接器的工具常常要先搜尋、載入才看得到，所以一定要搜，不要只看手上現有的工具）。搜到說明裡寫 Gmail 的工具（例如搜尋信件、讀信）→ ✓。搜過還是沒有才算 ☐。
- **沒過怎麼辦**（使用者自己授權）：照建助理說明 05「第 2 步」（見 SKILL.md「會用到的別份說明」）：請他到 Claude 的設定裡管連接器（Connectors）的那一頁接上 Gmail，登入、按同意都他自己按；有「只讀」可以選就選只讀。不確定按鈕在哪就請他截圖，照截圖講，不要憑印象寫按鈕名稱。接好後可能要開一個新對話才看得到（待驗），在新對話說「健檢」再查一次。
- **順便提醒（新建時，不算檢查項、不擋）**：這項列完後補一句「另外請你自己到 Gmail『設定 → 查看所有設定 → 一般 → 圖片』選『顯示外部圖片時，必須先詢問我』，再按『儲存變更』：信裡藏的隱藏圖片一載入就可能把資料帶出去，這是你 Gmail 自己的設定，我查不到也改不了。」（Google 官方說明：https://support.google.com/mail/answer/145919 ；為什麼見基本規矩 `safety.md`「寄出關卡」已知限制，路徑在 SKILL.md「會用到的別份說明」。）升級時由 `buddyos-upgrade` 檢查列表第 19 項提醒，這裡不重複講。
- **擋不擋**：必過（手動升級只列不擋）。
- **Codex**：不擋（Codex 可能沒有 Gmail 連接器）。照實寫查到什麼，旁邊寫「Codex 不擋」。

### 7. 行事曆連接器

- **查什麼**：使用者的 Claude 帳號接好了 Google 行事曆，早安整理才列得出今天的行程。
- **怎麼查**：用 ToolSearch 搜 `calendar`（同上，一定要搜）。搜到說明裡寫行事曆（calendar events、Google 行事曆）的工具 → ✓。只搜到名字裡有 events、但說明跟行事曆無關的工具（例如讀對話紀錄的）不算。搜過還是沒有才算 ☐。
- **沒過怎麼辦**：同第 6 項，接的是 Google 行事曆。
- **擋不擋**：必過（手動升級只列不擋）。
- **Codex**：不擋（同第 6 項）。照實寫查到什麼，旁邊寫「Codex 不擋」。

---

## 建議有（沒有也能建，列出來、照樣往下）

### 8. Obsidian

- **查什麼**：用 Obsidian 打開助理資料夾，使用者可以像翻筆記本一樣看助理記了什麼、改了什麼。
- **怎麼查**：
  - Mac：用 Bash 跑 `ls -d /Applications/Obsidian.app "$HOME/Applications/Obsidian.app" 2>/dev/null`，有任一個 → ✓。
  - Windows：用 Bash 跑 `ls -d "$LOCALAPPDATA/Programs/Obsidian" 2>/dev/null`，有 → ✓。（待驗：Windows 安裝位置）
- **沒過怎麼辦**（使用者自己裝）：給 https://obsidian.md 下載連結（免費，Mac、Windows 都有）。不等他裝；建好助理時 buddyos-setup 會再帶他用 Obsidian 打開助理資料夾。
- **擋不擋**：建議有。

### 9. 垃圾桶工具

- **查什麼**：助理刪檔一律搬進垃圾桶（救得回來）。
- **怎麼查**：
  - Mac：用 Bash 跑 `ls /usr/bin/trash`。有 → ✓。
  - Windows：不用查，用 PowerShell 送資源回收筒（基本規矩 `safety.md`「刪檔」，見 SKILL.md「會用到的別份說明」；待驗）→ 寫「☑ 用資源回收筒」。
- **沒過怎麼辦**（不用使用者做）：Mac 沒有（舊版 macOS）→ 寫「☐ 沒有垃圾桶工具 → 改用備案，不影響」：刪檔時照 `safety.md` 用 `mv -n <路徑> ~/.Trash/`。
- **擋不擋**：建議有。

---

## 只提醒（不打勾、不擋）

### 10. 模型選 Sonnet 就夠

- **查什麼**：不查。
- **怎麼查**：不查。清單最後說一句：「提醒：模型不用太聰明，選 Sonnet 就夠。」
- **沒過怎麼辦**：沒有沒過；不等他回答、不替他切換，使用者沒選也沒關係。
- **擋不擋**：只提醒。
