# ask_god：Ask_God 程式

一句話：助理要你回答、拍板的問題，一題一個檔放在 `100_Todo/ask_god/`，由這裡的程式 `ask.py` 建、答、列；總表 `100_Todo/Ask_God.md` 自動產生、只能看。

- `ask.py`：程式（只用 Python 內建的東西，Mac、Windows 都能跑）。
- `FORMAT.md`：格式規則（程式和助理都照這份；沒有 Python 時助理照它手寫）。

這兩個是官方固定檔，升級助理時整份換新，不要改。要回答問題，跟助理說「Ask_God」「有什麼要問我的」就好，不用自己開檔。

跟待辦的差別：要**你**回答的問題放 Ask_God；你要去問別人、等別人回的，是待辦（`000_Agent/scripts/todo/`）。
