# -*- coding: utf-8 -*-
r"""scan_payoff.py —— 兑现点（T / P / F）候选抽取器（v1.0 · GAP-382 修复；v1.0 · GAP-332 … GAP-353）

v1.0 新增（GAP-352 落地 / GAP-351 落地 / GAP-353 落地）—— 制作注记闸门**双轨** ＋ 词表扩长尾 ＋ 黑名单同源：
  · **GAP-352**：v1.0 把「**设计说明**」与「**呈现说明**」混成一张表 → `△杨辰跪下（慢镜头）。`
    这类「**真兑现 ＋ 呈现注记**」会被整行剔掉（机制风险）。拆两轨 ——
    设计型 `design-note` **剔点**；呈现型 `presentation-note` **只记（进 `soft`）**。
    **实测全库 50 部：`E` 88 · 移除 0 · 新增 0 · 主表 50 × 7 零差异**（纯判据卫生）。
  · **GAP-351**：v1.0 词表只 15 词、**只认圆括号** → 方括号注记（`【闪回结束】` 全库 2433 次）
    与行内无制作用语不覆盖。本版括号形态扩为 **圆 ＋ 方**，并加**行内锚**（行首 `△▲*·`）。
  · **GAP-353**：`E_STOP`（10 词）与 `RE_CARD_STOP`（13 词 ＋ `场景N`）**各写一遍** → 合并为单一事实源
    `CARD_STOP_WORDS`。**实测 E 侧扩展零差异**（群众 / 路人 / 所有人 / 场景N 未参与任何 E 点）。
  · ⚠ **拼接口径（本批踩过的坑）**：`BR_O` 是**完整字符类**、`BR_C` 是**字符类内容**（不含外框）；
    写成 `"[^" + BR_C + "]"` 时若 `BR_C` 自带外框 → 多出一个字面 `]` → **正则静默失配**（纪律 25）。

v1.0 新增（GAP-350 落地 / GAP-347 落地）—— **制作注记闸门 ＋ 剧卡文本清洗**：
  · **GAP-350**：`E` 侧缺「**制作注记 / 幕后注**」闸门 —— `（可由武术指导设计动作）` / `（慢镜头）` / `（字幕…）`
    这类**非剧情文本**被当行动行吃进来。实测后果：`D-HG-041 EP73`
    `▲刀剑相交，几个回合下来（可由武术指导设计动作），陈九落于下风，退出几步远，单膝跪地。`
    —— **战斗失衡的「单膝跪地」**被当成 `伏低`（**语义边界**）。
    **修法**：新增 `RE_PROD_NOTE` ＋ `production-note` 闸门（**只标记、不删除**：标记后该点不进 `E`）。
  · **GAP-347**：5 部剧卡 `characters_main` 仍混有**表头词 / 场次词**
    （`022 / 028 / 031` 带 `人物`；`025 / 032` 带 `出场人物`；`025` 另带 `场景` / `场景1`）
    → **卡文本清洗**（`corpus-v640`）。**5 处污染项都不在 `characters_main[0]`**（`[0]` = 主角），
    且 v1.0 的 `RE_CARD_STOP` 已在**读侧**过滤 → **功能零变化**（实测：主表 50 × 7 零差异 · `E` 零差异）。


v1.0 新增（GAP-348 落地 / GAP-349 落地）—— **窗口按名补全 ＋ 受方判据纳入主角侧**：
  v1.0 把受方位移修对后，`E` 仍有两处**结构性漏判**：
    · **GAP-348**：`E` 窗口**按字符截断** —— 14 字界若落在某个名中间，该名只剩半截
      （`D-HG-027 EP2` 的 `慕中阳` 被切成 `中阳`）→ 主体看不见，只剩受方可记。
      **修法 = 按名补全**：左/右界若从某个名中间切开，就把该名完整纳入。
      **为什么不直接扩窗**：扩窗（14 → 20 / 24）实测 **丢失 10 · 新增 8** ——
      窗口变宽会把**主角名**拉进 `subj` → `lh` → `reverse` → **误杀正确点**（**GAP-346 已否决**）。
    · **GAP-349**：**受方判据只认施害方名册（`names`）、不认主角标（`hm`）** ——
      `△售楼小姐…躬身向秦皓道歉` 里 `秦皓` 是主角（受方），却因不在 `names` 而没被剔除 →
      留在 `subj` → `lh` 非空 → `reverse` → **整点被误杀**。
      **修法**：`recip` 的候选池扩为 `set(names) | set(hm)`。
  **实测**（全库 50 部）：主表 **零差异**；`E` 点 **82 → 89** · `E-A` **21（不变）** ·
  **新增 8**（逐条判读：**7 ✅ / 1 ⚠ 语义边界**）· **移除 1**（**同集被更准确的点取代**）·
  `subj_hit` **修正**（被截断的名补回）。**GAP-346 的原始目标 `D-HG-043 EP75` 由正解捕获**
  （`△…阮云笙面对着姜望舒，跪倒在地` → `subj=[阮云笙]`），**不再需要扩窗**。
  **确定性 3 个 `PYTHONHASHSEED` 下 SHA256 全同**。


v1.0 新增（GAP-345 落地 / GAP-344 工具侧 / GAP-346 实测否决）：
  v1.0 新增的 8 点里有 **3 条方向可疑** —— `△大汉A低头哈腰朝着青鸾道歉。` / `△餐厅经理…向刘帅鞠躬道歉`
  把**受方**当成了主体（`subj_hit=[青鸾]`）。本版加 **受方位移**：**介词后紧跟事件词的名 = 受方，不入 `subj`**。
  **三条约束缺一不可**（少一条都会误杀正确点）：
    ① 只对**主体型**（`伏低 / 认罪 / 崩盘`）生效；
    ② 只从 `subj` 剔除，**绝不改 `obj`** —— 改 `obj` 会触发既有 `towo` 反向闸门，
       把 `△丽妃向赵君耀跪下祈求到` 这类**正确点误杀**（粗版实测打掉 **8** 个既有点）；
    ③ 介词后到事件词之间 **≤ 4 字**（`E_TAIL_MAX`）—— 排除 `给陈坤一巴掌…跪倒` / `交给管家…跪下`
       这类 `给` 的**非朝向**用法（若一并排除 `给`，则漏掉 `给孟天昊磕头`）。
  **实测**：`E` **84 → 82**（移除 **3** · 新增 **1**）· `E-A` **21（不变）** · 主表 **50 × 7 零差异**。
  **另**：`cast()` 增 `RE_CARD_STOP` —— **表头词 / 场次词**（`人物 / 出场人物 / 主要人物 / 人物表 / 场景 / 场景N`）
  **不进主表施害方池**（`E` 侧已由 v1.0 的 `E_STOP` 覆盖）→ **GAP-344 工具侧收口**；
  **剧卡本身仍带污染 → 卡清洗另立 GAP-347**。
  **GAP-346 实测否决**：扩 `E` 窗口（14 → 20 / 24）实测**丢失 10 · 新增 8**，且**丢失里含正确点**
  （`林乐瑶吃痛跪倒在地` / `陈桂香跪倒` / `郑澜心跪下`）→ **整条否决 · 不再重试**。


v1.0 新增（GAP-342 · **事件词表补齐 5 型 ＋ 扩 `E_EXPOSE`**）：
  v1.0 起文档就写「事件词 5 型（伏低 / 惩罚 / **崩盘** / **认罪** / 揭穿）」，
  而 `ev_line` 只实现 **3 型** —— **`崩盘` / `认罪` 从写下那天起从未实现**，
  且 `E_EXPOSE` 只有 **6 个词条**（`真相大白 / 当众揭穿 / 身份曝光 / 原形毕露 / 露馅 / 身份败露`）。
  实测后果：`D-HG-021` 的 `鞠躬道歉` / `索性认错` / `故意拆穿` 行动行**全漏**。
  本版补齐：
    · **`E_CONFESS`（认罪 · 26 词条）**：道歉 / 认错 / 认罪 / 赔罪 / 赔礼 / 认罚 / 服软 / 自首 /
      招认 / 供认 / 悔过 / 求原谅 / 低头认错 / 认栽 / 认输 / 服输 …；
    · **`E_COLLAPSE`（崩盘 · 23 词条）**：破产 / 倒闭 / 垮台 / 身败名裂 / 众叛亲离 / 落网 / 伏法 /
      入狱 / 判刑 / 自食其果 / 倾家荡产 / 净身出户 …；
    · **`E_EXPOSE` 扩表 6 → 22 词条**：与 `FORMS["掉马型"]` 口径对齐（加 拆穿 / 戳穿 / 识破 / 看穿 /
      揭穿 / 揭发 / 揭底 / 揭露 / 曝光 / 败露 / 真面目 / 摘下面具 / 马甲掉了 / 认出来 …）。
  **求值顺序**：`("伏低",E_SUBMIT) ("惩罚",E_PUNISH) ("揭穿",E_EXPOSE) ("认罪",E_CONFESS) ("崩盘",E_COLLAPSE)`
  —— **老词优先**，使「既有 `E` 点逐字节不变」成为可验证性质。
  **极性族按语义归组**：**主体型**（施害方自己做出该动作）= `伏低 / 认罪 / 崩盘`；
  **客体型**（施害方被施加）= `惩罚 / 揭穿`。
  **三道新闸门（只标记、不删除）**：
    · `negated`（`(?<!不得)[不没未别莫甭]` ＋ 词 → 剔 `不认输` ）
    · `collision`（`E_PRE_BAN = {"倒闭": "躺醉晕跌摔倾倒扶靠倚"}` → 剔 `躺倒闭眼`）
    · `unrealized`（`E_RE_UNREAL = (用来|拿来|准备用|打算用|正要用)` → 剔 `用来赔罪的礼物`）
  **`E_STOP` 表头词黑名单**：`{人物, 出场人物, 主要人物, 人物表, 旁白, 字幕, 画面, 镜头, 众人, 人群}`
  在 `E_NAMES` 处剔除（本批**绕过** `D-HG-031` 的剧卡字段污染，**根因另批清洗 · GAP-344**）。
  **实测**：`E` 点 **76 → 84** · `E-A` **21（不变）** · `E` 非空剧 **23 → 25** ·
  **既有 76 点丢失 = 0**（纯增量）· 主表 **50 部 × 7 字段零差异** · **3 个 `PYTHONHASHSEED` 下 SHA256 全同**。
  **本批撤回一处改动**：**受方位移规则**（`朝着X道歉` / `向X鞠躬道歉` 里 X 是受方）
  —— 打掉 **7 个既有 `E` 点**、破坏「纯增量」性质 → **撤回**，另立 **GAP-345**。


v1.0 新增（GAP-334 · **施害方候选池 `cast_roster[]`**）：
  v1.0 把「受害方要件」修好后，实测发现 **剩余否决全在「施害方要件」**：
  施害方池原本只取 `characters_main[1:]`（机器卡截断到前 12 名），而剧中实际出场人物远多于此。
  新增声明字段 `cast_roster[]`：**由源文「场次人物行」（`人物：A，B）聚合**——
  这是**转录**（源文已显式写出），**不是推断**；但**集合名词**（群众 / 路人 / 众人 / 若干 …）**必须排除**。
  **未声明该字段的剧卡，行为与 v1.0 逐字节相同**。
  **方向闸门**（与 `cast_roster` 同开关）：扩名册后主表 A 层实测被「**反向威胁**」污染
  （要主角下跪 / 让主角后悔）→ 命中 `RE_DIR_INV` 标 `imperative`、`RE_DIR_THREAT` 标 `unrealized`。

v1.0 新增（GAP-339 · **`E` 通道门控扩为「人工名册 或 机器转录名册」**）：
  v1.0 的 `E` 通道与 `cast_roster`（**人工核过**）同开关 → 全库只有 2 部生效（覆盖率 2 / 50）。
  新增声明字段 `roster_machine[]`：由 `tools/build_roster.py` 从**源文「场次人物行」机器转录**（规则完全可复现），
  **只用于启用 `E` 通道并扩充其名册池**；**绝不并入主表施害方池**（主表只认人工核过的 `cast_roster` · 纪律 16 / 18）。
  **不落卡、不改语料**：名册在**运行时**由 `build_roster.roster_of(源文, 主角)` 现算（源文已由本工具读取）。
  **硬约束**：**未声明 `cast_roster` 且源文无「场次人物行」的剧卡，主表与 `E` 均与 v1.0 逐字节相同**。

v1.0 新增（GAP-337 口径修正 / GAP-338 · **行动级 A 层平行通道 `E`**）：
  **前提纠正**：v1.0 登记的 GAP-337「打脸流欠捕获」**不成立**，三个数字来自**三种不同口径**：
    · 「首兑 68 / 46」   = **X 补漏候选的 A 层**（022 EP68 / 031 EP46）—— **不是**严格 PF；
    · 「严格 PF 各 1 点」 = 同上（X 的 A 点）—— **严格 PF（A 层）= 0 / 0**；
    · 「全库 built 首兑最大仅 20」 = **可证伪**：全库 31 部（含 29 部 built）实测首兑 **1 … 49**，
      built 剧中 ≥20 的有 **9 部**（044=49 · 030=48 · 048=41 · 051=39 · 045=35 · 032=32 · 023=31 · 035=25 · 029=20）。
    同口径比较：**022 = 22 · 031 = 21 → 落在正常区间**。
  **真因**：`A` 层硬条件 = `has_spk`（**说话人属施害方**）；而**行动级 / 事件级兑现没有说话人**
    （022 的 5 个 F 点**全部 `spk=-`**）→ **结构性无法进 A 层**。
  **处置**：新增 **`E` 通道（行动级 A 层平行通道）**：
    · **输入**：`has_spk == False`（无解析出说话人）且非「场次人物行」且非场次头的行；
    · **事件词 5 型**：**伏低**（施害方降身位 · 主语侧）／**惩罚**（施害方被处置 · 客体侧）／
      **崩盘**／**认罪**／**揭穿**；
    · **方向式**：事件词左右 **14 字窗口** ＋ `把|将|被` 切分主语/客体；`向|朝|冲|给` 介词判「向谁伏低」；
    · **闸门**：`reverse` · `bodily`（身体性）· `funeral`（丧葬）· `drift`（婚恋/就医）·
      `unrealized` · `imperative` · `threat` · `rhetorical` · `no-subject`；
    · **分层**：`E-A` = 正向 且（客体指向受害方 或 主语为执法/护卫类）且零标记；其余 `E-B`；
    · **每集最多 1 点**；
    · **声明门控**：**仅在剧卡声明 `cast_roster` 时启用** → 其余剧卡行为与 v1.0 **逐字节相同**。
  **硬约束**：`E` 通道**永不并入** `F / P / T / A / B / X`；`E` 点**只是候选**，**不得**据此判达标。

v1.0 新增（GAP-332 / GAP-333 · **只读剧卡显式声明的指代表**）：
  三要件的「受害方」「施害方」此前只认 **主角本名 / 亲属称谓（KINSHIP）** 与 **`characters_main` 里的人名**。
  实测：`殿下` / `太子殿下` / `禁主` 这些 **敬称 / 头衔 / 马甲称谓** 一律不被识别 → 打脸型 / 掉马型的兑现被整体否决。
  剧卡可**显式声明**两张表：
    · `victim_aliases`：`unique[]`（本剧内**唯一**指主角的称谓）＋ `conditional[]`（`alias` ＋ `exclude_prefix[]`）
    · `offender_aliases[]`：本剧内指**施害方**的名号（如某剧 `军神` 实为反派头衔）
  **硬约束：只读声明，禁止机器自由推断** —— 未声明该字段的剧卡，行为与本版之前**逐字节相同**。
  反例（说明为何必须靠声明）：`军神 / 北莽军神` 在 D-HG-031 是**反派赵峰**的头衔，若按「主角附近出现」推断会把**施害方当成受害方**；
  D-HG-022 的 `殿下` 有 `公主殿下` / `七皇子殿下` 两处**他人**用法 → 必须靠 `exclude_prefix` 收口。

定位：**候选生成器**（recall 优先）—— 产出「集号 + 三要件证据引句 + 误报形态标记 + 置信分层」，
      供人工逐点核。**不是**判定器：候选**不得**据此判达标，也**不得**直接当 `human-verified`。

判据（formula-library §四十五 · 三要件共现）：
  兑现 = **受害方（主角名 / 称谓指代）** × **施害方（关系位相关人，且是说话人）** × **兑现动词** 三者**同一行**共现。
  · F 完全兑现 / · P 部分兑现 / · T 预告式（**不计入 PF**）
  排除：**说话人 = 主角本人**且行内没有「向/给/对 + 受害方 + 兑现动词」的对象式 → 主角自己的道歉**不算**兑现。

v1.0 相对 v1.0 的四处升级：
  ① **选优而非首命中**：一集内所有命中行按「标记少 → 说话人属施害方 → 层级高 → 位置早」选一条证据行；
     **零标记的 B 层不够用时**保留最多 2 条 `alt` 供人工挑（避免「选优」选掉真兑现）。
  ② **六类误报形态自动标记 `flags`**（§45.7）：`no-speaker` / `imperative` / `hearsay` /
     `rhetorical` / `abortive` / `drift`。**标记不删除候选** —— 只提示人工先看哪一条。
  ③ **置信分层 `tier`**（§45.8）：`A` = 有说话人 且 说话人属施害方 且 零标记；`B` = 其余。
  ④ **兑现形态族 `payoff_form`（v1.0 · GAP-293 / 294）**：v1.0 / v1.0 的词表（道歉 / 认错 / 下跪…）
     其实是 **`悔罪型` 专属**（PH01 后悔流），却被当成**通用兑现判据** —— 与「NM16 六步发动机当通用骨架」是**同一种病**。
     v1.0 把判据拆成**五族**，并**只把「主表漏掉的集」的跨族命中**放进 `X`（**补漏候选**），
     因此**主表（F / P / T / A / B）逐字节不变** —— 已在核 v1.0 清单的人**不必重核**。
  ⑤ **语境限定词**（GAP-285）：`领证 / 复婚 / 认亲 / 相认 / 净身出户 / 我后悔` **单独命中不算兑现**，
     须同行有悔罪语境词（道歉 / 认错 / 知错 / 赔 / 跪 / 磕头 / 原谅 / 对不起 / 认罪 / 悔过 …）。
     依据：T 批实测 `领证` 在非悔罪语境（求婚 / 骗婚）纯噪声；`后悔` 在「后悔救了你 / 后悔没得到」纯噪声。
  ⑥ **`X` 补漏候选同样做 A/B 分层**（GAP-295）：与主表同规则 —— `A` = 有说话人 且 说话人属施害方 且 零标记；
     `tier=B` 时同样保留最多 2 条 `alt` 供人工挑；`X` 按「A 层在前 · 同层按集号」排序。
  ⑦ **族专属收紧**（GAP-296 · 只作用于 `打脸型 / 掉马型 / 清算型`）：
     · 状态崩塌类动词（`破产 / 身败名裂 / 判刑 / 被捕 / 落网 / 伏法 / 被带走 / 自食其果 / 罪有应得 /
       冻结 / 净身出户 / 扫地出门 / 滚出去 / 真面目 / 摘下面具 / 马甲掉了 / 身份曝光 / 揭穿 / 认出来`）
       须有**已发生**语境（`已经 / 早已 / 已 / 真的 / 确实 / 终于 / 果然 / 当场 / 亲眼 / 都`），否则标 `unrealized`；
     · 出现威胁 / 预告 / 合谋线索（`下一次 / 下次 / 早晚 / 迟早 / 会让你 / 你会让 / 我会让 / 我要让 /
       不会放过 / 等着 / 敢 / 要是 / 如果 / 万一`）同样标 `unrealized`；
     · `打脸型` 的揶揄（`失敬失敬 / 也配 / 不配 / 呵呵 / 笑话`）标 `rhetorical`。
     **主表（悔罪型）逐字节不变** —— 该收紧只走 `scan_block_form` 分支。

用法：
    python scan_payoff.py <corpus_root> [--feed <dir>]... [--json <out.json>] [drama_id ...]
      源文目录：`--feed` **可重复**；缺省时由 `feed_path.py` 聚合 corpus 同级**全部 `_feed-*`**（v1.0 · GAP-313）。
退出码：0 = 全部产出；2 = 参数不足
"""
import io, os, re, sys, glob, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from feed_path import find_source
from num_zh import cn2int, assert_covers  # v1.0 集号解析唯一实现（收口 GAP-382 遗留）
from build_roster import roster_of as _roster_of

HDR = re.compile(r"(?m)^[#>*]{0,6}[ \t]*第[ \t]*([0-9]+|[一二三四五六七八九十百零]+)[ \t]*集[ \t]*([^\n]{0,40})$")
assert_covers(HDR.pattern, "scan_payoff.HDR")   # §45.38 规则 1：正则收得进 = 解析算得出

_D = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

F_VERB = ["我错了", "我认错", "我道歉", "向你道歉", "给你道歉", "向她道歉", "向他道歉", "对不起",
          "下跪", "跪下", "磕头", "伏法", "落网", "我该死", "我活该", "补偿你", "还你一个清白",
          "悔悟", "追悔"]
F_VERB_CTX = ["净身出户", "认亲", "相认", "复婚", "领证", "我后悔"]
P_VERB = ["道歉", "认错", "求原谅", "原谅我", "再给我一次机会", "补偿", "弥补", "赔偿", "后悔", "知错",
          "赔罪", "认罚", "低头认错", "低头道歉", "改过"]
T_VERB = ["马上", "就要", "即将", "立刻", "我这就", "现在就去", "等不及"]
CTX = ["道歉", "认错", "知错", "赔", "跪", "磕头", "原谅", "对不起", "认罪", "悔过", "悔悟", "追悔", "求饶"]
# ---- 兑现形态族（v1.0 新增 · GAP-293）----
# 依据：剧卡 `PH_main` 的主型。**悔罪型是 PH01 后悔流的兑现形态，不是通用兑现形态。**
# 证据（T 批 14 部源文词频 · 唯一事实源）：
#   041（PH02 打脸流）`拜见` 5 · `失敬` 3 · `破产` 5 ｜ 而 `对不起` 仅 2
#   042（PH03 马甲流）`马甲` 3 · `原来是你` 1 · `竟然是你` 1 · `真面目` 1
#   044（PH37 萌宝）  `认亲` 5 · `相认` 3 · `亲子鉴定` 18 · `我的孩子` 2
#   043（NM01 亲子复合型 · 对照）`亲生` 53 · `亲子鉴定` 20 · `我的孩子` 7
# → 结论：**041 / 042 / 044 的 P 候选为 0，不是它们没有兑现，是词表不认识它们的兑现形态。**
FORMS = {
 "悔罪型": (["我错了", "我认错", "我道歉", "向你道歉", "给你道歉", "向她道歉", "向他道歉", "对不起",
           "下跪", "跪下", "磕头", "伏法", "落网", "我该死", "我活该", "补偿你", "还你一个清白",
           "悔悟", "追悔", "净身出户", "认亲", "相认", "复婚", "领证", "我后悔"],
          ["道歉", "认错", "求原谅", "原谅我", "再给我一次机会", "补偿", "弥补", "赔偿", "后悔", "知错",
           "赔罪", "认罚", "低头认错", "低头道歉", "改过"]),
 "打脸型": (["拜见", "参见", "叩见", "失敬", "有眼不识泰山", "有眼无珠", "看走眼", "认主", "甘拜下风", "属下知罪"],
          ["冒犯", "得罪", "失礼", "错认", "看错"]),
 "掉马型": (["原来是你", "竟然是你", "真面目", "摘下面具", "马甲掉了", "是你才对"],
          ["揭穿", "身份曝光", "认出来", "马甲", "伪装"]),
 "认回型": (["相认", "认亲", "认回", "我的孩子", "叫你一声", "亲生骨肉", "接你回家"],
          ["亲生", "母子", "我的儿子", "我的女儿", "血缘"]),
 "清算型": (["伏法", "落网", "被捕", "判刑", "破产", "被带走", "自食其果", "罪有应得", "身败名裂"],
          ["净身出户", "滚出去", "扫地出门", "冻结"]),
}
# PH 主型 → 族（悔罪型与清算型**总是**附扫；族按剧卡 PH 指示）
PH_FORM = [("PH02", "打脸型"), ("打脸", "打脸型"),
           ("PH03", "掉马型"), ("马甲", "掉马型"),
           ("PH37", "认回型"), ("萌宝", "认回型"), ("亲子", "认回型")]
KINSHIP = ["妈", "娘", "母亲", "爸", "爹", "父亲", "儿子", "闺女", "女儿", "老婆", "妻子", "老公",
           "丈夫", "嫂子", "弟妹", "婆婆", "公公", "奶奶", "爷爷", "叔叔", "婶", "阿姨", "姐",
           "妹", "哥", "弟", "宝宝", "孩子", "恩人", "救命恩人"]
SPLIT = re.compile(r"[、，,／/｜|·（）()\s]+")
SPK = re.compile(r"^[\s△▲【】\[\]]*([\u4e00-\u9fa5A-Za-z0-9]{1,8})\s*(?:[（(][^）)]{0,24}[）)])*\s*[:：]")

# ---- 六类误报形态（§45.7）：**只标记、不删除** ----
RE_IMPER = re.compile(r"(快去|赶紧|还不快|还不|应该|不要|不许|少废话|给我|给你|给她|给他|给妈|给爸|去给|来给|替我|帮你|替你|让他|让她|要他|要她|叫人|派人|叫[^\n]{0,4}(道歉|认错|跪下|磕头))")
RE_IMPER2 = re.compile(r"(让|叫|要)[\u4e00-\u9fa5]{1,4}(道歉|认错|跪下|磕头|赔罪|赔礼)")
RE_HEARSAY = re.compile(r"(?:(?:也|都|已经)[\u4e00-\u9fa5]{0,4}(?:道歉|认错|赔|跪|磕头|后悔|悔过)|(?:为了|替|帮|代)[\u4e00-\u9fa5]{0,6}(?:道歉|认错|赔|跪|磕头|赔罪|赔礼|对不起))")
RE_RHET = re.compile(r"(凭什么|哪有|难道|才不|绝不|怎么可以|什么道理|哪有[^\n]{0,8}的道理|不[^\n]{0,6}的道理)")
RE_ABORT = re.compile(r"(就要|正要|刚要|正想|准备|想要|本想|作势|假装|如果|要是|假如|万一)")
RE_ABORT2 = re.compile(r"(却|被|但)[^\n]{0,12}(拉住|拦住|扶住|打断|制止|推开|躲开|没|未)")
LEVEL_ORDER = {"F": 3, "P": 2, "T": 1}
LEVEL_PENALTY = {"F": 3, "P": 2, "T": 1}

# ---- 族专属收紧（v1.0 · GAP-296）：只作用于 打脸型 / 掉马型 / 清算型 ----
TIGHT_FORMS = ("打脸型", "掉马型", "清算型")
TIGHT_VERBS = ("破产", "身败名裂", "判刑", "被捕", "落网", "伏法", "被带走", "自食其果", "罪有应得",
               "冻结", "净身出户", "扫地出门", "滚出去", "真面目", "摘下面具", "马甲掉了", "身份曝光",
               "揭穿", "认出来", "认出")
RE_REALIZED = re.compile(r"(已经|已经过|早已|已|真的|确实|终于|果然|当场|亲眼|都|被)")
RE_UNREAL = re.compile(r"(下一次|下次|早晚|迟早|会让你|你会让|我会让|我要让|不会放过|等着|敢|要是|如果|万一)")
RE_MOCK = re.compile(r"(失敬失敬|也配|不配|呵呵|笑话)")
# ---- 方向闸门（v1.0 · GAP-334）：**只在剧卡声明 `cast_roster` 时启用** ----
# 实测反例（扩施害方池后主表 A 层被污染的三条）：
#   · 魏神医：…你敢不敢跪下，磕三个响头！   ← **要主角下跪**（方向相反）
#   · 赵子柔：叶无缺！黑石财团的怒火，会让你后悔来到这个世界上！ ← **威胁**，非兑现
#   · 苏婵：…要狠狠将赵承踩在脚下！        ← **威胁**，非兑现
RE_DIR_INV = re.compile(r"(你敢|敢不敢|有种|你倒是|你要是敢)")
RE_DIR_THREAT = re.compile(r"(会让你|我会让|要让你|让你后悔|不放过|杀了你|弄死你|踩在脚下|收拾你|你等着)")


# ---- 行动级 A 层平行通道（v1.0 · GAP-337 口径修正 / GAP-338）----
# 病：A 层硬条件 = 「说话人属施害方」；行动级 / 事件级兑现**没有说话人**
#     （022 的 5 个 F 点全部 spk=-）→ 结构性无法进 A 层。
# 处置：E 通道 —— 与 A/B 平行 · **绝不并入 F/P/T/A/B/X** · **仅 cast_roster 已声明时启用**。
# ---- v1.0（GAP-342）：事件词表补齐 **5 型** —— 文档早就写 5 型，实现只有 3 型 ----
# 极性族：**主体型**（施害方自己做出该动作）＝ 伏低 / 认罪 / 崩盘；**客体型**（施害方被施加）＝ 惩罚 / 揭穿。
# **求值顺序把「v1.0 三型」放前面**：老词优先，使**既有 E 点逐字节不变**成为可验证性质。
E_SUBMIT = ["跪地", "跪下", "下跪", "磕头", "叩首", "跪倒", "单膝跪", "扑通", "伏地", "跪拜", "求饶", "长跪"]
E_PRE_BAN = {"倒闭": "躺醉晕跌摔倾倒扶靠倚"}  # v1.0：防子串撞车（`躺倒闭眼` 里的「倒闭」）
E_RE_UNREAL = re.compile(r"(用来|拿来|准备用|打算用|正要用)")  # v1.0：E 局部「未实现」（`用来赔罪的礼物`）
# ---- v1.0（GAP-353）：两张黑名单表**合并为单一事实源** ----
# v1.0 及以前：`E_STOP`（10 词 · 精确集）与 `RE_CARD_STOP`（13 词 ＋ `场景N` · 锚定正则）**各写一遍**，
# 于是 `群众 / 路人 / 所有人 / 场景N` 只在后者 —— 任一侧将来加词都会**漏改另一侧**。
CARD_STOP_WORDS = ("人物", "出场人物", "主要人物", "人物表", "旁白", "字幕", "画面", "镜头",
                   "众人", "人群", "群众", "路人", "所有人")
RE_CARD_STOP = re.compile(r"^(?:" + "|".join(CARD_STOP_WORDS) + r"|场景\d*)$")
E_STOP = set(CARD_STOP_WORDS) | {"场景"}   # E 名册池剔词：与 `RE_CARD_STOP` **同源**（GAP-353）
E_CONFESS = ["道歉", "认错", "认罪", "赔罪", "赔礼", "认罚", "服软", "服罪", "自首", "投案", "招认", "招供",
             "供认", "我错了", "我该死", "我活该", "悔过", "悔罪", "知错", "改过", "求原谅", "求宽恕",
             "低头认错", "低头道歉", "承认错误", "认栽", "认输", "服输"]
E_COLLAPSE = ["破产", "倒闭", "垮台", "身败名裂", "一无所有", "众叛亲离", "落马", "落网", "伏法", "入狱",
              "被捕", "判刑", "惨败", "一败涂地", "自食其果", "恶有恶报", "遭报应", "遭到报应",
              "倾家荡产", "血本无归", "身陷囹圄", "净身出户", "扫地出门"]
E_PUNISH = ["被带走", "被押", "押走", "拖走", "架走", "被拿下", "被擒", "拘捕", "逮捕", "入狱", "关进", "打入",
            "收押", "押入", "查封", "冻结", "净身出户", "扫地出门", "被撤职", "被免职", "被赶出", "被踢出",
            "伏法", "落网", "供认", "罪有应得"]
E_EXPOSE = ["真相大白", "当众揭穿", "身份曝光", "原形毕露", "露馅", "身份败露",
            # v1.0（GAP-342）扩表：与 `FORMS["掉马型"]` 口径对齐
            "拆穿", "戳穿", "识破", "看穿", "揭穿", "揭发", "揭底", "揭露", "曝光", "败露",
            "真面目", "摘下面具", "马甲掉了", "认出来", "认出来你", "认出了"]
E_TITLE = ["殿下", "太子", "禁主", "龙王", "公主", "陛下", "皇上", "王妃", "王爷", "侯爷", "将军", "元帅", "太子妃"]
E_DRIFT = ["钻戒", "戒指", "求婚", "表白", "献花", "祝寿", "聘礼", "提亲", "嫁给我", "成亲", "大婚", "求医", "救我", "诊"]
E_BODILY = ["惨叫", "痛苦", "捂", "疼", "吐", "伤", "腿软", "瘫软", "晕", "抽搐", "颤抖", "吐血"]
E_FUNERAL = ["墓碑", "坟", "葬礼", "灵堂", "遗像", "吊唁", "墓前", "遗照"]
E_LAW = ["护卫", "警察", "保镖", "军官", "官兵", "侍卫", "衙役", "捕快", "公差", "手下", "保安"]
POSSE = re.compile(r"(把|将|被)")
RE_E_IMPER = re.compile(r"(还不|还不快|给我|去给|叫他|让她|让他|要他|要她|叫人|派人|命令|喝令|吩咐)[^\n]{0,8}(跪|磕头|叩首|道歉|认错|认罪|求饶|赔罪|赔礼|认罚)")
RE_E_TOWARD = re.compile(r"(向|朝|冲|给|对着)")
# ---- v1.0（GAP-345 / GAP-344）----
E_SUBJECTIVE = ("伏低", "认罪", "崩盘")   # 主体型：施害方**自己做出**该动作
E_TAIL_MAX = 4                            # 受方判据：介词后到事件词之间允许的最大字数
# ---- v1.0（GAP-352 / GAP-351）：注记闸门**双轨** ＋ 词表扩长尾 ＋ 括号形态扩展 ----
# 病灶 A（GAP-352）：GAP-350 把「**设计说明**」与「**呈现说明**」混成**一张表** ——
#   `△杨辰跪下（慢镜头）。`（**真兑现 ＋ 呈现注记**）会被整行剔掉。
# 处置：拆两轨 ——
#   · **设计型 `design-note` → 剔点**：该行是**设计 / 待定说明**，不是已定稿的表演。
#     例 `（可由武术指导设计动作）` · `（这个礼物可以随意发挥，不重要。）`
#   · **呈现型 `presentation-note` → 只记（进 `soft`）**：对**已定稿动作**的镜头 / 声音 / 剪辑说明，
#     不改变动作是否成立。例 `（慢镜头）` · `（特写）` · `（画外音）` · `【闪回结束】`
# 病灶 B（GAP-351）：v1.0 词表只 **15 词**、且**只认圆括号** ——
#   方括号注记（`【闪回结束】` 全库 **2433 次**）与**行内无括号制作用语**（`△镜头特写杨辰跪下。`）完全不覆盖。
# 处置：括号形态 **圆 ＋ 方**（`（…）` / `(…)` / `【…】` / `[…]`）＋ **行内锚**（行首可选 `△▲*·` 修饰）。
# ⚠ 拼接口径（v1.0 踩过的坑）：`BR_O` 是**完整字符类**，`BR_C` 是**字符类内容**（不含外框），
#   否则 `"[^" + BR_C + "]"` 会多出一个字面 `]` —— 正则静默失配（纪律 25）。
BR_O = "[（(【\\[]"
BR_C = "）)】\\]"


def _note_re(words):
    return re.compile(BR_O + "[^" + BR_C + "]{0,20}(?:" + "|".join(re.escape(x) for x in words)
                      + ")[^" + BR_C + "]{0,20}[" + BR_C + "]")


def _head_re(words):
    return re.compile(r"^[△▲*·\s]*(?:" + "|".join(re.escape(x) for x in words) + ")")

DESIGN_NOTE_WORDS = ("武术指导", "动作指导", "导演", "可由", "设计动作", "待定", "示意", "标注",
                     "备注", "注：", "可随意发挥", "不重要")
SHOW_NOTE_WORDS = ("镜头", "特写", "近景", "中景", "全景", "远景", "空镜", "空镜头", "空境",
                   "闪回", "闪出", "定格", "画面", "画外音", "OS", "os", "VO", "vo", "旁白",
                   "字幕", "音效", "BGM", "配乐", "后期", "剪辑", "特效", "黑幕", "分屏",
                   "视角", "组合镜头", "全剧终", "全本完", "大结局")
RE_DESIGN_NOTE = _note_re(DESIGN_NOTE_WORDS)
RE_SHOW_NOTE = _note_re(SHOW_NOTE_WORDS)
RE_DESIGN_NOTE_LINE = re.compile(r"可由[^。\n]{0,8}设计|(?:^|[。！？\s])(?:注[:：]|备注[:：]|待定)")
RE_SHOW_NOTE_LINE = _head_re(SHOW_NOTE_WORDS)



def split_source(path):
    t = io.open(path, encoding="utf-8", errors="replace").read()
    hs = list(HDR.finditer(t))
    out = {}
    for i, m in enumerate(hs):
        a = m.group(1)
        no = int(a) if a.isdigit() else cn2int(a)
        s = m.end()
        e = hs[i + 1].start() if i + 1 < len(hs) else len(t)
        out[no] = out.get(no, "") + t[s:e]
    return out


NAME_HEAD = re.compile(r"^([\u4e00-\u9fa5A-Za-z0-9]{2,6})")
TOK_OK = re.compile(r"^[\u4e00-\u9fa5]{2,4}$")
PAREN_NAME = re.compile(r"[\uFF08(]([\u4e00-\u9fa5]{2,4}(?:\s*[\u00d7\u3001/]\s*[\u4e00-\u9fa5]{2,4})*)[\uFF09)]")


def _name_of(x):
    """从 `宋襄（主角·严厉寒前首席秘书…）` / dict 的 name|target 里取**人名首段**（GAP-317 形态兼容）。"""
    if isinstance(x, dict):
        x = x.get("name") or x.get("target") or ""
    m = NAME_HEAD.match(str(x or "").strip())
    return m.group(1) if m else ""


def cast(card):
    """(主角, [施害方候选]) —— **兼容两种历史形态**（v1.0 · GAP-317 / GAP-318）：
      * 规范形态：`characters_main` = 短名列表，`relation_positions` = `[{code,target,role}]`；
      * 历史形态：`characters_main` = `姓名（角色/身份说明）` 长串列表，`relation_positions` = 纯字符串列表。
    """
    main = [n for n in (card.get("characters_main") or []) if n]
    hero = _name_of(main[0]) if main else None
    others = set()
    for n in main[1:]:
        t = _name_of(n)
        if t and t != hero and not RE_CARD_STOP.match(t):   # v1.0：表头词 / 场次词不入池
            others.add(t)
    for rp in (card.get("relation_positions") or []):
        if isinstance(rp, dict):
            toks = SPLIT.split(str(rp.get("target") or ""))
        else:
            s = str(rp or "")
            toks = []
            for m in PAREN_NAME.finditer(s):
                toks += [z for z in re.split(r"[\u00d7\u3001/\s]+", m.group(1)) if z]
            if not toks:
                toks = [z for z in SPLIT.split(s) if TOK_OK.match(z)]
        for tok in toks:
            if 2 <= len(tok) <= 6 and tok != hero and not RE_CARD_STOP.match(tok):
                others.add(tok)
    return hero, sorted(o for o in others if o)


def party_aliases(card):
    """受害方 / 施害方**指代表**（v1.0 · GAP-332 / GAP-333）—— **只读剧卡显式声明**。

    为什么不能机器推断：同一个词在不同剧里指向**相反的阵营**。
      D-HG-031：`军神` = 反派赵峰（施害方），不是主角；D-HG-022：`殿下` 有他人（公主 / 七皇子）用法。
    因此只能由**剧卡声明**（拆解侧义务，见 breakdown-agent 纪律 15）。
    """
    va = card.get("victim_aliases")
    oa = card.get("offender_aliases")
    cr = card.get("cast_roster")
    va = va if isinstance(va, dict) else None
    oa = [x for x in (oa or []) if isinstance(x, str) and x]
    cr = [x for x in (cr or []) if isinstance(x, str) and x]
    return va, oa, cr


def alias_hit(l, va):
    """受害方指代解析：`unique` 直接计；`conditional` 除非前缀命中 `exclude_prefix`。"""
    if not va:
        return False
    for a in (va.get("unique") or []):
        if isinstance(a, str) and a and a in l:
            return True
    for c in (va.get("conditional") or []):
        if not isinstance(c, dict):
            continue
        a = c.get("alias") or ""
        if not a:
            continue
        ex = [x for x in (c.get("exclude_prefix") or []) if x]
        for m in re.finditer(re.escape(a), l):
            pre = l[:m.start()]
            if any(pre.endswith(x) for x in ex):
                continue
            return True
    return False


def forms_of(card):
    """剧卡 PH 主型 → 兑现形态族。**悔罪型与清算型总在扫描列**（很多剧同时有悔罪线 / 清算收尾）。"""
    s = str(card.get("PH_main") or "") + " " + str(card.get("PH") or "")
    fs = ["悔罪型", "清算型"]
    for k, v in PH_FORM:
        if k in s and v not in fs:
            fs.append(v)
    return fs


def scan_block_form(txt, hero, others, form, va=None, dg=False):
    """按指定兑现形态族的词表扫一集（结构与 `scan_block` 完全一致，只换词表）。"""
    fv, pv = FORMS[form]
    return _scan_with(txt, hero, others, fv, pv, form=form, va=va, dg=dg)


def flags_of(line, verb, level, ctx_required=None, ctx_words=None):
    """六类误报形态（§45.7）—— 全部在**以兑现动词为中心的 12 字窗口**内判，避免把远处的内容算进来。"""
    fl = []
    i = line.find(verb)
    pre = line[:i] if i > 0 else ""
    suf = line[i + len(verb):] if i >= 0 else ""
    win = pre[-12:] + verb + suf[:12]
    if RE_IMPER.search(win) or RE_IMPER2.search(win):
        fl.append("imperative")
    if RE_HEARSAY.search(win):
        fl.append("hearsay")
    if RE_RHET.search(line):
        fl.append("rhetorical")
    if RE_ABORT.search(win) or RE_ABORT2.search(win):
        fl.append("abortive")
    cr = F_VERB_CTX if ctx_required is None else ctx_required
    cw = CTX if ctx_words is None else ctx_words
    if cr and verb in cr and not any(c in line for c in cw):
        fl.append("drift")
    return fl


def tighten(fl, line, verb, form):
    """族专属收紧（v1.0 · GAP-296）—— 只作用于 `打脸型 / 掉马型 / 清算型`；**悔罪型（主表）不走这里**。"""
    if form not in TIGHT_FORMS:
        return fl
    i = line.find(verb)
    pre = line[:i] if i > 0 else ""
    suf = line[i + len(verb):] if i >= 0 else ""
    win = pre[-12:] + verb + suf[:12]
    out = list(fl)
    if (verb in TIGHT_VERBS and not RE_REALIZED.search(win)) or RE_UNREAL.search(win):
        if "unrealized" not in out:
            out.append("unrealized")
    if form == "打脸型" and RE_MOCK.search(win) and "rhetorical" not in out:
        out.append("rhetorical")
    return out


def scan_block(txt, hero, others, kin=KINSHIP, va=None, dg=False):
    """悔罪型（PH01 后悔流）词表 —— **v1.0 起明确标注为「族之一」，不是通用判据**。"""
    return _scan_with(txt, hero, others, F_VERB + F_VERB_CTX, P_VERB, T_VERB,
                      ctx_required=F_VERB_CTX, ctx_words=CTX, kin=kin, va=va, dg=dg)


def _scan_with(txt, hero, others, FV, PV, TV=(), ctx_required=None, ctx_words=None, kin=KINSHIP, form=None, va=None, dg=False):
    got = []
    for raw in txt.split("\n"):
        l = raw.strip()
        if not l or len(l) > 90:
            continue
        m = SPK.match(l)
        spk = m.group(1) if m else ""
        has_spk = bool(m)
        is_hero_spk = bool(hero) and spk.startswith(hero)
        vic = (hero and hero in l) or any(k in l for k in kin) or alias_hit(l, va)
        other = any(o in l for o in others)
        obj = bool(hero) and re.search(r"(向|给|对|和)\s*" + re.escape(hero) + r"\s*(道歉|认错|赔|下跪|磕头)", l)
        if is_hero_spk and not obj:
            continue
        if not (obj or (other and vic)):
            continue
        level, verb = None, None
        for w in FV:
            if w in l:
                level, verb = "F", w; break
        if level is None:
            for w in PV:
                if w in l:
                    level, verb = "P", w; break
        if level is None:
            for w in TV:
                if w in l:
                    level, verb = "T", w; break
        if level is None:
            continue
        fl = flags_of(l, verb, level, ctx_required, ctx_words)
        if dg:
            # 方向闸门：① 行内「要主角做兑现动作」→ imperative；② 行内威胁语气 → unrealized
            if RE_DIR_INV.search(l) and "imperative" not in fl:
                fl = fl + ["imperative"]
            if RE_DIR_THREAT.search(l) and "unrealized" not in fl:
                fl = fl + ["unrealized"]
        if form:
            fl = tighten(fl, l, verb, form)
        if not has_spk:
            fl = ["no-speaker"] + fl
        offender = bool(has_spk and spk and any(spk.startswith(o) or o.startswith(spk) for o in others))
        tier = "A" if (has_spk and offender and not fl) else "B"
        got.append({"level": level, "verb": verb, "sentence": l, "speaker": spk,
                    "offender": offender, "flags": fl, "tier": tier})
    return got


def hero_marks(hero, va):
    """受害方方向靶（v1.0）＝ 主角本名 ＋ `victim_aliases.unique` ＋ 敬称头衔（`E_TITLE`）。"""
    s = ([hero] if hero else []) + list((va or {}).get("unique") or [])
    return sorted(set(x for x in (s + E_TITLE) if x), key=lambda x: (-len(x), x))


def effective_cast(card):
    """**施害方判据的唯一装配入口**（v1.0 · GAP-426）。

    口径 = `cast()`（`characters_main` ＋ `relation_positions`）∪ `offender_aliases` ∪ `cast_roster`；
    三者任一给出即算施害方候选。**`scan_payoff` 主链与 `verify_payoff` 闸门必须同调此函数** ——
    此前闸门只调 `cast()`，名册独有的施害方（`D-HG-022` 的陈左 · `D-HG-031` 的陈豪）在闸门侧不被承认，
    已入曲线的 A 层兑现点被重扫成「0 命中」→ S1 误判 FAIL。

    返回 `(hero, others, VA, OA, CR, DG, HM)`。
    """
    hero, others = cast(card)
    VA, OA, CR = party_aliases(card)
    if OA or CR:
        # 施害方名号（马甲称谓）+ 场次人物行池 并入 others：
        # 同时让「说话人属施害方」的 offender 判据能认出这些名字
        others = sorted(set(others) | set(OA) | set(CR))
    DG = bool(CR)   # 方向闸门与 cast_roster 同开关：未声明则保持旧行为
    return hero, others, VA, OA, CR, DG, hero_marks(hero, VA)


def ev_line(l, names, hm):
    """行动行的事件级候选（v1.0 · 方向式）。返回**每型最多一条**（按事件词在行内首次出现）。"""
    out = []
    for typ, ws in (("伏低", E_SUBMIT), ("惩罚", E_PUNISH), ("揭穿", E_EXPOSE),
                    ("认罪", E_CONFESS), ("崩盘", E_COLLAPSE)):
        w = next((x for x in ws if x in l), None)
        if not w:
            continue
        i = l.find(w)
        # ---- v1.0（GAP-348）窗口「按名补全」：左/右界若从某个名中间切开，就把该名完整纳入 ----
        # 只把**被切开的那个名**捞回来（最多 +名长 字），**不是**把窗口整体扩宽（扩窗已被 GAP-346 否决）。
        lo_s, hi_e = max(0, i - 14), i + len(w) + 14
        for _n in sorted(set(names) | set(hm), key=lambda x: (-len(x), x)):
            _j = l.find(_n)
            while _j != -1:
                if _j < lo_s < _j + len(_n) <= i:
                    lo_s = _j
                if i + len(w) <= _j < hi_e < _j + len(_n):
                    hi_e = _j + len(_n)
                _j = l.find(_n, _j + 1)
        left, right = l[lo_s:i], l[i + len(w):hi_e]
        subj, obj = left, right
        cut = None
        for mm in POSSE.finditer(left):
            cut = mm
        if cut:
            subj, obj = left[:cut.start()], left[cut.end():] + right
        # ---- v1.0（GAP-345）受方位移：介词后**紧跟事件词**的名是**受方**，不入 subj ----
        # 三条约束缺一不可：① 只对**主体型**生效；② 只从 subj 剔除、**绝不改 obj**
        #（改 obj 会触发下方 towo 反向闸门，把 `丽妃向赵君耀跪下` 这类**正确点误杀**）；
        # ③ 介词后到事件词之间 **≤ E_TAIL_MAX 字**（排除 `给陈坤一巴掌…跪倒` / `交给管家…跪下`）。
        recip = []
        if typ in E_SUBJECTIVE:
            mm2 = None
            for mm in RE_E_TOWARD.finditer(left):
                mm2 = mm
            if mm2 is not None:
                tail = left[mm2.end():]
                if len(tail) <= E_TAIL_MAX:
                    # v1.0（GAP-349）受方判据纳入**主角侧**：`对着主角磕头` 里的主角也是受方
                    recip = [n for n in (set(names) | set(hm)) if n in tail]
        lo = [n for n in names if n in subj and n not in recip]
        oo = [n for n in names if n in obj]
        lh = [h for h in hm if h in subj and h not in recip]
        oh = [h for h in hm if h in obj]
        towo = [n for n in oo if re.search(RE_E_TOWARD.pattern + r"[^\n]{0,8}" + re.escape(n), l)]
        fl = []
        for f, ws2 in (("drift", E_DRIFT), ("bodily", E_BODILY), ("funeral", E_FUNERAL)):
            if any(x in l for x in ws2):
                fl.append(f)
        if RE_UNREAL.search(l) or RE_ABORT.search(l):
            fl.append("unrealized")
        if RE_E_IMPER.search(l) or RE_DIR_INV.search(l):
            fl.append("imperative")
        if RE_DIR_THREAT.search(l):
            fl.append("threat")
        if RE_RHET.search(l):
            fl.append("rhetorical")
        # ---- v1.0：两道新闸门（只标记、不删除）----
        if re.search(r"(?<!不得)[" + "不没未别莫甭" + r"]" + re.escape(w), l):
            fl.append("negated")          # `不认输` / `没认错` —— 否定，不是兑现
        if E_RE_UNREAL.search(l):
            fl.append("unrealized")       # `用来赔罪的礼物` —— 未实现
        ban = E_PRE_BAN.get(w)
        if ban and re.search(r"[" + ban + r"]" + re.escape(w), l):
            fl.append("collision")        # `躺倒闭眼` 里的「倒闭」—— 子串撞车
        soft = []                          # v1.0（GAP-352）：呈现型注记 **只记不剔**
        if RE_DESIGN_NOTE.search(l) or RE_DESIGN_NOTE_LINE.search(l):
            if "design-note" not in fl:
                fl.append("design-note")   # 设计型注记 → **剔点**（GAP-350 原义）
        if RE_SHOW_NOTE.search(l) or RE_SHOW_NOTE_LINE.match(l):
            soft.append("presentation-note")
        pos = False
        if typ in ("伏低", "认罪", "崩盘"):   # 主体型
            if lh:
                fl.append("reverse")
            if towo:
                fl.append("reverse")
            if cut and oh:
                fl.append("reverse")
            if "reverse" not in fl:
                pos = bool(lo)
        else:
            if oh:
                fl.append("reverse")
            if lo and not oo:
                fl.append("reverse")
            if "reverse" not in fl:
                pos = bool(oo)
        if not (lo or oo or lh or oh):
            fl.append("no-subject")
        strong = bool(oh) or bool(lh) or any(x in subj for x in E_LAW)
        out.append({"event": typ, "verb": w, "subj_hit": lo, "obj_hit": oo, "hero_subj": lh,
                    "hero_obj": oh, "flags": fl, "soft": soft, "positive": pos, "strong": strong})
    return out


def e_scan(blocks, names, hm):
    """E 通道（v1.0）：**每集最多 1 点**（E-A 优先）。**只在 cast_roster 已声明时被调用**。"""
    hits = []
    for ep in sorted(blocks):
        if ep < 1:
            continue
        best = None
        for raw in blocks[ep].split("\n"):
            l = raw.strip()
            if not l or len(l) > 90:
                continue
            if SPK.match(l):
                continue
            if l.startswith("人物：") or l.startswith("人物:"):
                continue
            if re.match(r"^\d+-\d+", l):
                continue
            for r in ev_line(l, names, hm):
                if not r["positive"] or r["flags"]:
                    continue
                tier = "E-A" if r["strong"] else "E-B"
                if best is None or (tier == "E-A" and best["tier"] != "E-A"):
                    best = dict(r, ep=ep, tier=tier, sentence=l)
            if best and best["tier"] == "E-A":
                break
        if best:
            hits.append(best)
    return hits


def rank(p):
    return (len(p["flags"]), 0 if (p["speaker"] and p["offender"]) else 1,
            -LEVEL_ORDER[p["level"]],)


def scan_drama(root, feeds, did):
    cp = os.path.join(root, "cards", did + ".json")
    if not os.path.exists(cp):
        return None
    card = json.load(io.open(cp, encoding="utf-8"))
    src = card.get("source_file")
    fp, _hit = find_source(root, src, feeds)
    if fp is None:
        return {"drama_id": did, "error": "源文不可得（%s）" % src}
    hero, others, VA, OA, CR, DG, HM = effective_cast(card)   # v1.0 · GAP-426：唯一装配入口
    blocks = split_source(fp)
    F, P, T, A, B, ev = [], [], [], [], [], {}
    for ep in sorted(blocks):
        got = scan_block(blocks[ep], hero, others, va=VA, dg=DG)
        if not got:
            continue
        got.sort(key=rank)
        pick = got[0]
        ep_key = "%s%d" % (pick["level"], ep)
        rec = dict(pick)
        if pick["tier"] == "B":
            alts = [g for g in got[1:] if g["level"] != "T"][:2]
            if alts:
                rec["alt"] = alts
        ev[ep_key] = rec
        {"F": F, "P": P, "T": T}[pick["level"]].append(ep)
        if pick["level"] != "T":
            (A if pick["tier"] == "A" else B).append(ep)

    # ---- v1.0：跨族补漏（只取「主表在该集没有 F/P 候选」的集 · 主表逐字节不变）----
    forms = forms_of(card)
    main_fp = set(F) | set(P)
    X, used = [], set()
    for form in forms:
        if form == "悔罪型":
            continue
        for ep in sorted(blocks):
            if ep in main_fp or ep in used:
                continue
            g = [x for x in scan_block_form(blocks[ep], hero, others, form, va=VA, dg=DG) if x["level"] in ("F", "P")]
            if not g:
                continue
            g.sort(key=rank)
            pick = g[0]
            rec = dict(pick, ep=ep, form=form)
            if pick["tier"] == "B":
                alts = [x for x in g[1:] if x["level"] != "T"][:2]
                if alts:
                    rec["alt"] = alts
            X.append(rec)
            used.add(ep)
    X.sort(key=lambda p: (0 if p.get("tier") == "A" else 1, p["ep"]))
    # ---- v1.0：E 通道（行动级 A 层平行通道）· 与 CR 同开关 · **绝不并入 F/P/T/A/B/X** ----
    # ---- v1.0（GAP-339）：门控扩为「人工名册 **或** 机器转录名册」；RM **不进 others** ----
    RM = _roster_of(io.open(fp, encoding="utf-8", errors="replace").read(), hero)[0]
    E_NAMES = sorted((set(others) | set(RM)) - E_STOP, key=lambda x: (-len(x), x))  # v1.0：长度降序 + 同长按字典序；v1.0：剔表头词（E_STOP）
    E = e_scan(blocks, E_NAMES, HM) if (CR or RM) else []
    return {"drama_id": did, "N": card.get("episodes_total"), "hero": hero, "others": others,
            "victim_aliases": VA, "offender_aliases": OA, "cast_roster": CR, "direction_guard": DG,
            "F": F, "P": P, "T": T, "A": A, "B": B, "X": X, "E": E, "roster_machine": RM,
            "forms": forms, "evidence": ev, "src": src}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = sys.argv[1]
    feeds, out, rest, a, i = [], None, [], sys.argv[2:], 0
    while i < len(a):
        if a[i] == "--feed" and i + 1 < len(a):
            feeds.append(a[i + 1]); i += 2
        elif a[i] == "--json":
            out = a[i + 1]; i += 2
        else:
            rest.append(a[i]); i += 1
    feeds = feeds or None
    dids = rest or sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, "cards", "*.json")))
    res = []
    for did in dids:
        r = scan_drama(root, feeds, did)
        if r is None:
            continue
        res.append(r)
        if "error" in r:
            print("%-12s SKIP   %s" % (did, r["error"])); continue
        pf = r["F"] + r["P"]
        print("%-12s OK     主角 %-6s F %-3d P %-3d T %-3d  A %-3d B %-3d 补漏 %-3d  E %-3d  首兑 %s" % (
            did, r["hero"] or "-", len(r["F"]), len(r["P"]), len(r["T"]),
            len(r["A"]), len(r["B"]), len(r.get("X") or []), len(r.get("E") or []),
            (min(pf) if pf else "-")))
    if out:
        io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        print("\n候选写出：%s（%d 部）" % (out, len(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())