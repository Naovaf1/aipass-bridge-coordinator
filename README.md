![AiPASS Bridge Coordinator — ปกโปรเจกต์](assets/media/facebook-cover-banner.png)

# AiPASS Bridge Coordinator

สะพานเชื่อมระหว่าง **โน้ต Obsidian** กับ **AI ฟรีของภาครัฐ (AiPASS)** และสั่งงาน
ตัวทำ (builder) บนคอมพิวเตอร์ของคุณแบบอัตโนมัติ — ตั้งแต่จดโน้ต ดึงสถานะ
คัดกรองความลับ จ่ายงานเข้ารันทันที รันขนานอัตโนมัติสูงสุด 15 เลนตาม RAM ว่างจริง (ดักเฉพาะ HUMAN_AUTH_ONLY) ไปจนถึงเก็บผลกลับ

โปรเจกต์นี้เป็น **ต้นแบบสะอาด** ไม่มีรหัสจริง ไม่มีอีเมล ไม่มีรหัสโฟลเดอร์
Google Drive และไม่มีพาธเครื่องส่วนตัว — ทุกค่าที่เป็นความลับถูกแทนด้วย
ค่าตัวอย่างที่คุณแก้เองใน `config.yaml`

## ใหม่ใน v0.8 — หัวหน้าศูนย์บัญชาการที่ใช้จริงบนมือถือ

- **Safe Single-File Status** — เช็กสถานะ/ลิงก์หลักฐาน/เลขคิวก่อนออกใบงาน ให้เปิด `status.md` **ไฟล์เดี่ยวๆ ก่อนเสมอ** ไม่เปิดหลายไฟล์พร้อมกัน จึงไม่ชนตัวกรองของ AI บนคลาวด์
- **Single-Turn Completion** — เมื่อผู้ใช้แนบไฟล์ PDF หรือรูปภาพสั่งแก้ ตรวจ Layout + เนื้อหา เช็กเลขคิว แล้วออกใบงานลง `inbox/` **จบครบในเทิร์นเดียว** ไม่หยุดรอให้ผู้ใช้ทักซ้ำ
- **ใบหลักฐาน `00_รอตรวจ/` + Hash URL + Inbox Zero** — PDF หลักฐานเก็บในคลัง Obsidian (`00_รอตรวจ/T-XXXX_proof.pdf`) ลิงก์เดียวแบบ `#obsidian%3A%2F%2Fopen` กดเปิดบนมือถือได้จริง และเมื่อออกใบงานรอบใหม่หรือส่ง `[CLOSE_STREAM: ชื่อสตรีม]` ระบบย้ายหลักฐานเก่าเข้า `attachments/` ให้อัตโนมัติ
- **แท็บสตรีมอุ่น TTL 2 ชม. + Auto-Compact ~400K** — ต่อแชทสตรีมเดิมอัตโนมัติภายใน 2 ชั่วโมงพร้อมบีบอัดบริบทอัตโนมัติ เกินเวลาซ่อนแท็บเก่าคืน RAM และเปิดเซสชันใหม่ที่คลีน
- **ซ่อนแท็บ Paseo ปิดสตรีมทันที (T-0308)** — `[CLOSE_STREAM]` และ `sweep_closed_stream_tabs()` เก็บกวาดแท็บที่ยังค้างใน Paseo ของสตรีมที่ปิดแล้วแบบ 0 โทเค็น
- **รันขนานสูงสุด 15 เลน + Git Worktree Isolation** — ขนานเป็นค่าดีฟอลต์ แยก worktree/โฟลเดอร์งานตาม `WRITE_SCOPE` ใช้ `DEPENDS_ON: T-XXXX` เฉพาะเมื่อต้องรอไฟล์ผลจริง
- **Automated Self-Test Loop** — ทุกใบงานสำรองไฟล์เดิมไว้ `work/T-XXXX/backup/` เขียนสคริปต์ตรวจเงื่อนไขความถูกต้อง วนแก้จนเทสต์เขียว 100% ก่อนสร้างใบหลักฐานให้มนุษย์ตรวจความสวยงามขั้นสุดท้าย
- **1 ใบงาน = 1 worker = 1 แท็บ** — `scripts/single_flight.py` ล็อกต่อรหัสใบงาน ไม่เปิด worker ซ้ำ ไม่แย่งเขียนไฟล์เดียวกัน และยึดล็อกคืนเองเมื่อเจ้าของล็อกตายแล้ว

## องค์ประกอบระบบ

ระบบแบ่งเป็นสองฝั่งที่ทำงานคู่กันผ่านคลังโน้ต Obsidian:

เครื่องมือที่ใช้ร่วมกัน: **AiPASS** (สั่งงานบนคลาวด์) · **Google Drive** (ท่อส่งใบงาน) · **OpenCode** (ลงมือที่คอมบ้าน) · **Obsidian** (คลังโน้ต)

![เครื่องมือในระบบ — AiPASS, Google Drive, OpenCode, Obsidian](assets/media/stack-logos.jpg)

- **ฝั่งสั่งงานบนคลาวด์ — AiPASS** อ่านบริบทโน้ต วางแผน และออกใบงาน
- **ฝั่งลงมือที่คอมบ้าน — OpenCode** รับใบงานไปแก้ไฟล์ เขียนโค้ด และรันเทสต์จริง

ภาพรวมการไหลของงานทั้งระบบ:

![AiPASS Bridge ภาพรวมการทำงาน](assets/media/ai-bridge-cartoon-3d.jpg)

## ภาพรวมการทำงาน

```
Obsidian note ──► inbox ──► คัดกรองความลับ ──► จ่ายงานอัตโนมัติ
                                                   │
                          ┌────────────────────────┴───────────────────────┐
                          ▼ (ปกติ)                                          ▼ (ติดรหัสผ่าน/แคปชา)
                    work (รันขนานสูงสุด 15 เลน)                            auth-queue (HUMAN_AUTH_ONLY)
                          │
                          ▼
                    outbox ──► กลับเข้า Obsidian / Google Drive
```

1. **จดโน้ต** — คุณจดงาน/ไอเดียใน Obsidian (หรือจากมือถือ)
2. **ดึงสถานะ** — สคริปต์อ่านสถานะงานจากโฟลเดอร์สะพาน (หรือ Drive ที่คุณตั้งเอง)
3. **คัดกรองงาน** — งานที่เข้ามาจะถูกสแกนหาข้อมูลลับและคำสั่งอันตรายก่อนเสมอ
   ถ้าพบอีเมล โทเค็น รหัสโฟลเดอร์ Drive พาธส่วนตัว รหัสผ่าน/IP ภายใน หรือคำสั่ง
   ทำลายไฟล์ (`rm -rf`, `del /f`, `drop table` ฯลฯ) จะถูกย้ายไป
   `done/*.rejected.md` ทันที
4. **จ่ายงานอัตโนมัติ** — งานที่ผ่านการคัดกรองจะเข้าคิวรันทันที ไม่ต้องรออนุมัติ
   ยกเว้นงานที่ติดรหัสผ่านหรือแคปชา ซึ่งจะถูกดักไว้ในคิว `HUMAN_AUTH_ONLY`
5. **รันขนาน** — งานถูกรันด้วย `worker_command` โดยขยายอัตโนมัติสูงสุด 15 เลน
   ตาม RAM ว่างที่วัดได้จริง (`max_parallel` เป็นจุดเริ่มต้น, `ram_per_lane_mb` เป็นงบต่อเลน)
6. **เก็บผล** — ตรวจว่ามีหลักฐานจริงใน `outbox/` (0 โทเค็น) แล้วจึงย้ายงานไป `done/`

## ตัวอย่างการใช้งานจริง

ภาพจากงานจริง — งานย่อยรันบน Paseo ผ่านสะพาน AiPASS แล้วผลกลับเข้าคลัง
(ภาพต้นฉบับความละเอียดสูง · ไม่มีรหัสผ่าน/คีย์ในภาพ · ชื่อเครื่องและพาธที่ปรากฏถูกตัดให้สั้นโดยระบบ)

### ขั้นตอนตั้งค่าฝั่ง AiPASS (Gemini Enterprise) บนมือถือ

เปิดเมนู **Skills** → กด **+** เพิ่มสกิล `aipass-bridge-coordinator` → เลือกโมเดล → กด **Send** เพื่ออนุมัติให้เขียนไฟล์ใบงานลง Drive
(ภาพไม่มีรหัสผ่าน/คีย์ · รหัสโฟลเดอร์ Drive ถูกเบลอแล้ว)

![ขั้นตอนตั้งค่า AiPASS — Skills, เพิ่มสกิล, เลือกโมเดล, กด Send](assets/media/setup-steps-gemini.jpg)

### ขั้นตอนฝั่ง Paseo + OpenCode บนมือถือ

ดูโควตา (Usage) → เลือกเปิด OpenCode → ดูแท็บงานย่อยหลายเลข → ตั้งโมเดลตัวทำ

![ขั้นตอนฝั่ง Paseo — workspace, usage, launch OpenCode, workspace tabs, agent settings](assets/media/setup-steps-paseo.jpg)

**ตั้งค่าตัวทำบนมือถือ** — Paseo แสดงโมเดล, ระดับThinking, โหมด Build และสวิตช์ Auto Accept

![Paseo agent settings](assets/media/paseo-agent-settings.webp)

**งานย่อยหลายเลน** — แต่ละงานย่อยมี workspace/แท็บของตัวเอง ตรวจสถานะได้จากมือถือ

![Paseo workspace tabs](assets/media/paseo-workspace-tabs.webp)

**ใช้งานจริงบนแท็บเล็ต** — สั่ง AiPASS ทำงานแล้วดูผลผ่านเบราว์เซอร์

![Tablet with AiPASS](assets/media/tablet-aipass-demo.webp)

**พรีวิวการทำงาน — ช่วงกดอนุมัติและยืนยันใบงานจริง (ย่อจากคลิปจริง)**

![AiPASS Bridge demo preview](assets/media/ai-bridge-demo-preview.gif)

▶️ [ดูคลิปเต็มความชัดสูง (MP4)](assets/media/VID_20261203_060914_879.mp4)

## สถาปัตยกรรมดัชนีค้นความเร็วสูง (35–100 มิลลิวินาที)

![SQLite Hybrid Search — แบนเนอร์สถาปัตยกรรมดัชนีค้นความเร็วสูง](assets/media/sqlite-hybrid-search-banner.jpg)

ตัวเลขจริงก่อนและหลังเปลี่ยนมาใช้ SQLite Hybrid RRF:

| ตัวชี้วัด | ก่อนมีดัชนี | หลังมี SQLite Hybrid RRF |
| --- | --- | --- |
| ความเร็วในการค้น | อ่านทุกไฟล์ใหม่ทุกครั้ง | **35–100 มิลลิวินาที** (วัดบนดัชนี 2,000 โน้ต / 84,000 บรรทัด) |
| โทเค็นบริบทของตัวทำ | 190,000 โทเค็น | **1,361 โทเค็น** (ประหยัด 99%) |
| โทเค็นของการค้นด่วน | — | **0 โทเค็น** |
| คิวงาน 4 เลนบน SQLite WAL | — | **นิ่ง 100%** |

คลังโน้ตส่วนตัวที่มีหลักพันบรรทัดถูกค้นเกือบทุกครั้งที่ตัวสั่งงาน (AiPASS)
ต้องหาบริบทก่อนออกใบงาน ความเร็วในการค้นจึงกลายเป็นคอขวดจริง ไม่ใช่ของเล่น
โมดูล `scripts/vault_search.py` จึงเลือก **Local-First: SQLite FTS5 + Trigram +
Reciprocal Rank Fusion (RRF)** ที่ทำงานในเครื่อง ใช้เฉพาะ standard library
(`sqlite3`) ไม่ต้องเรียกเน็ต ไม่ต้องโหลดโมเดล และค้นจบในระดับ 35–100 มิลลิวินาที
(สร้างดัชนีครั้งแรกของ 2,000 โน้ตใช้เวลา ~4.8 วินาที หลังจากนั้นอัปเดตเฉพาะไฟล์ที่
mtime หรือขนาดเปลี่ยน)

### ทำงานอย่างไร — 3 ช่องทางรวมคะแนนด้วย RRF

| ช่อง | กลไก | เก่งเรื่อง |
| --- | --- | --- |
| 1. Exact | FTS5 `unicode61` + `bm25` แล้ว fallback `LIKE` | คำตรงตัว อังกฤษ/ตัวเลข |
| 2. Fuzzy title | `difflib` เทียบชื่อไฟล์/หัวข้อ + bigram/4-gram | สะกดผิดนิดหน่อย พิมพ์ตัดคำ |
| 3. Synonyms | ขยายคำพ้องไทย/อังกฤษ | "พอร์ต" ↔ "portfolio", "ใบงาน" ↔ "aipass" |

ทั้งสามช่องถูกหลอมด้วย RRF: `score = Σ weight / (k + rank)` (`k = 60`,
น้ำหนัก 1.00 / 0.85 / 0.75) จุดแข็งคือ **ไม่ต้องปรับสเกลคะแนนข้ามช่อง** ให้ยุ่งยาก
เพราะ RRF ดูแค่ "อันดับ" ไม่ใช่ค่าดิบ จึงรวมผลจากคนละโมเดลได้อย่างเสถียร

ค้นหลายคำใช้ `AND` **ต่อไฟล์** ไม่ใช่ต่อบรรทัด: คำทุกคำต้องอยู่ในโน้ตเดียวกัน
แต่ไม่ต้องอยู่บรรทัดเดียวกัน `secret rules` จึงยังพบโน้ตที่คำหนึ่งอยู่หัวเรื่อง
อีกคำอยู่ท้ายเรื่องได้ (`_file_and_hits`)

Trigram คือกุญแจของการค้นภาษาไทย: ภาษาไทยไม่มีช่องว่างระหว่างคำ
tokenizer แบบ `unicode61` จึงตัดคำไม่ได้ แต่ trigram index ค้นแบบ substring
3 ตัวอักษรต่อกันได้ ทำให้ "พอร์ตการลงทุน" ถูกพบแม้พิมพ์แค่ "พอร์ต" โดยไม่ต้องมี
dictionary หรือตัวตัดคำไทยเพิ่ม

### ทำไมไม่แบก Vector DB ระดับองค์กร

| เกณฑ์ | SQLite FTS5 + Trigram + RRF (เลือกใช้) | Vector DB ระดับองค์กร |
| --- | --- | --- |
| RAM ตอนค้น | ไม่กี่ MB (in-process) | โมเดล embedding + index หลาย GB |
| ติดตั้ง | 0 dependency (มีใน Python) | ต้องรันเซิร์ฟเวอร์/คอนเทนเนอร์ |
| เวลาสร้างดัชนี | วินาที (incremental ตาม mtime) | ต้อง embed ใหม่ทั้งคลัง |
| ความเป็นส่วนตัว | ข้อมูลอยู่เครื่อง 100% | มักต้องส่งข้อความออกไป embed |
| คำตรงตัว/ภาษาไทย | แม่นและเร็ว | embed อาจพลาดคำเฉพาะ/ศัพท์เทคนิค |
| ค่าดำเนินการ | ฟรี | ค่า inference + ที่เก็บ + RAM |

บทเรียนจริง: โมเดล embedding ขนาดใหญ่ (`bge-m3` ~7.8 GB) เคยทำให้เครื่อง RAM
น้อยล่ม จึงตั้งเพดานว่าระบบเบื้องหลังต้องอยู่ในกรอบ RAM ต่ำ การแบก Vector DB
เพื่อค้นโน้ตส่วนตัวหลักพันบรรทัดจึง "แพงเกินงาน" — FTS5 + trigram + RRF ให้ผล
ที่ต้องการด้วยต้นทุนเกือบศูนย์ และยังคงค้นไทยได้ดีกว่าเวกเตอร์ในงานคำตรงตัว

```bash
# สร้าง/อัปเดตดัชนี (incremental) แล้วค้น
python scripts/vault_search.py --index-only --vault .
python scripts/vault_search.py คำค้น --limit 10 --vault .
```

## ความต้องการของระบบ

- Python 3.9 ขึ้นไป (ใช้เฉพาะ standard library ไม่ต้องติดตั้งแพ็กเกจเพิ่ม)
- ไม่ต้องใช้ Google Drive API สำหรับต้นแบบนี้ — ใช้โฟลเดอร์ในเครื่องก่อนได้

## เริ่มใช้งาน

```bash
git clone https://github.com/Naovaf1/aipass-bridge-coordinator.git
cd aipass-bridge-coordinator
cp config.example.yaml config.yaml
python scripts/ai_bridge_coordinator.py --selftest
python scripts/ai_bridge_coordinator.py --once
```

`--selftest` จะสร้างโฟลเดอร์ชั่วคราว ทดสอบทั้งงานสะอาดและงานที่มีข้อมูลลับ
แล้วยืนยันว่าภาษาไทยและอักขระพิเศษไม่เพี้ยน

## เริ่มจากศูนย์สำหรับมือใหม่ & คนที่ยังไม่มี Obsidian

ไม่ต้องมี Obsidian ก็ใช้สะพานนี้ได้ครบ แบ่งเป็น 2 ระดับ เริ่มจากระดับ 1 แล้วค่อยอัปเกรดเมื่อพร้อม

| ระดับ | เหมาะกับ | ต้องมีอะไร |
| --- | --- | --- |
| **Level 1** — ใช้ได้ครบ 100% โดยไม่ต้องมี Obsidian | เพิ่งเริ่ม ยังไม่มีคลังโน้ต | โฟลเดอร์ธรรมดาบน Windows/Mac + Google Drive for Desktop + OpenCode |
| **Level 2** — อัปเกรดเป็นสมองที่สองด้วย Obsidian | โน้ตและโปรเจกต์เริ่มเยอะ | แอป Obsidian เปิดสวมทับโฟลเดอร์เดิม หรือแยกคลังความรู้หลักมาซิงก์ตรงมือถือ↔คอม |

**Level 1:** สร้างโฟลเดอร์ `AI-Bridge` บน Google Drive for Desktop วางใบงาน `.md` ลงไป
ให้ OpenCode ทำงานแล้วอ่านไฟล์สรุป `.md` ที่ได้กลับมาได้ทันที — ถ้าอยากดูผ่านหน้าเว็บแทน
Terminal ให้รัน `opencode web` เสริมได้

**Level 2:** เมื่อเริ่มมีโน้ตเยอะ เปิดแอป Obsidian ชี้ไปที่โฟลเดอร์เดิมได้เลย (ไฟล์ยังเป็น `.md`
ธรรมดา ไม่ต้องย้าย) หรือแยกคลังความรู้หลักไปซิงก์ตรงระหว่างมือถือกับคอมพิวเตอร์ แยกจากโฟลเดอร์สะพาน

### Prompt ติดตั้งอัตโนมัติสำหรับมือใหม่

คัดลอกข้อความนี้ไปวางใน Claude Code / Cursor / Antigravity ให้ AI ติดตั้งและสร้างปุ่มกดเปิดสะพานให้:

```text
ช่วยติดตั้ง aipass-bridge-coordinator ให้ฉันตั้งแต่ศูนย์ (ฉันไม่ใช่โปรแกรมเมอร์ ตอบภาษาไทยสั้น ๆ):
1) git clone https://github.com/Naovaf1/aipass-bridge-coordinator.git
2) คัดลอก config.example.yaml เป็น config.yaml แล้วช่วยตั้ง inbox/outbox ให้ชี้โฟลเดอร์ AI-Bridge
   บน Google Drive for Desktop ของฉัน
3) รัน python scripts/ai_bridge_coordinator.py --selftest ให้ผ่านก่อน
4) สร้างไฟล์ Start-AI-Bridge.bat (Windows) หรือ Start-AI-Bridge.command (Mac) ที่ดับเบิลคลิกแล้วรัน
   python scripts/ai_bridge_coordinator.py --loop
5) ห้ามใส่คีย์/รหัส/อีเมลลงในไฟล์ที่จะ commit และอย่า commit config.yaml
เสร็จแล้วสรุปว่าฉันต้องกดอะไรต่อ
```

### ปุ่มดับเบิลคลิกเปิดสะพาน (ลดความกลัวหน้าจอ Terminal)

**Windows** — บันทึกเป็น `Start-AI-Bridge.bat` ไว้ในโฟลเดอร์รีโป:

```bat
@echo off
cd /d "%~dp0"
python scripts\ai_bridge_coordinator.py --loop
```

**macOS** — บันทึกเป็น `Start-AI-Bridge.command` แล้วรัน `chmod +x Start-AI-Bridge.command` หนึ่งครั้ง:

```bash
#!/bin/bash
cd "$(dirname "$0")"
python3 scripts/ai_bridge_coordinator.py --loop
```

### เทมเพลตหน้าแรกของคลังโน้ต `00-Home-Dashboard.md`

```markdown
# 🏠 Home Dashboard
- 📥 งานเข้า: ดูในโฟลเดอร์ AI-Bridge/inbox
- 📤 ผลสรุปล่าสุด: ดูในโฟลเดอร์ AI-Bridge/outbox
- ✅ งานที่ทำแล้ว: ดูในโฟลเดอร์ AI-Bridge/done
- 📝 โน้ตวันนี้: (ลิงก์ไปเดลี่โน้ตของวัน)
```

## คำสั่งหลัก

| คำสั่ง | ทำอะไร |
| --- | --- |
| `python scripts/ai_bridge_coordinator.py --selftest` | ทดสอบตัวเองแบบไม่แตะข้อมูลจริง |
| `python scripts/ai_bridge_coordinator.py --once` | วนสแกนหนึ่งรอบแล้วจบ |
| `python scripts/ai_bridge_coordinator.py --loop` | วนสแกนต่อเนื่องตาม `poll_seconds` |
| `python scripts/scan_secrets.py .` | สแกนทั้งโฟลเดอร์ก่อน push ขึ้นสาธารณะ |
| `python scripts/vault_search.py คำค้น --vault .` | ค้นโน้ตด้วย SQLite Hybrid RRF (35–100 ms บนดัชนี 2,000 โน้ต) |
| `python scripts/context_sanitizer.py --selftest` | ทดสอบตัวกรองไฟล์บริบทก่อนอัปขึ้นคลาวด์ |

> `--loop` จะรันค้างจนกว่าคุณจะหยุดเอง ใช้เมื่อตั้งเป็นงานตั้งเวลาเท่านั้น
> ส่วนตัวตรวจงานควรใช้ `--once` หรือ `--selftest` เพื่อไม่ให้มีโปรเซสค้าง

## การตั้งค่า (`config.yaml`)

| คีย์ | ความหมาย | ค่าแนะนำ |
| --- | --- | --- |
| `bridge_root` | โฟลเดอร์รากของสะพาน | `./AI-Bridge` |
| `inbox_dir` | งานใหม่ที่รอคัดกรอง | `inbox` |
| `working_dir` | งานที่กำลังรัน | `working` |
| `approve_dir` | คิว HUMAN_AUTH_ONLY (เฉพาะรหัสผ่าน/แคปชา) | `auth-queue` |
| `outbox_dir` | ผลงานที่จะดึงกลับ | `outbox` |
| `done_dir` | งานจบ/ถูกปฏิเสธ | `done` |
| `poll_seconds` | ระยะห่างการวนสแกน (วินาที) | `20` |
| `round_minutes` | เวลาสูงสุดต่อหนึ่งรอบงาน | `25` |
| `max_wall_minutes` | เวลารวมสูงสุดต่อชุดงาน | `90` |
| `max_parallel` | จำนวนเลนเริ่มต้น (ขยายอัตโนมัติถึง `15` ตาม RAM จริง) | `2` |
| `ram_per_lane_mb` | RAM ว่างต่อ 1 เลน ใช้คำนวณจำนวนเลนอัตโนมัติ | `512` |
| `approve_required` | ดักงานสะอาดไว้รออนุมัติด้วยหรือไม่ (`false` = รันอัตโนมัติสูงสุด 15 เลน; `true` = พักรออนุมัติ; งาน HUMAN_AUTH_ONLY เข้า `auth-queue` เสมอ) | `false` |
| `worker_command` | คำสั่งรันงาน (`{task_file}`, `{outbox_dir}`, `{work_dir}`, `{model}`) | ปรับตามเครื่อง |
| `model` | ชื่อโมเดลที่ใช้เป็นตัวทำ รูปแบบ `provider/model` (ส่งผ่าน `{model}`; ดูรายชื่อด้วย `opencode models`) | ใส่รุ่นที่คุณมีสิทธิ์ |
| `notify_channel` | ช่องทางแจ้งเตือน | `none` |
| `vault_path` | (ไม่บังคับ) คลังโน้ตที่จะเชื่อมลิงก์ `AI-Bridge/vault` | `./<VAULT_FOLDER>` |

## ใช้ OpenCode เป็นตัวทำ (worker ที่ให้มา)

โปรเจกต์มี `scripts/opencode_worker.py` พร้อมใช้ — มันรัน `opencode run` ในโฟลเดอร์งาน
ของแต่ละเลน เก็บ JSON log ไว้ที่ `working/<id>/opencode.log` และเขียน
`outbox/result.md` เป็นหลักฐานให้ด่านตรวจ 0 โทเค็น

1. ติดตั้ง OpenCode และล็อกอินโมเดลที่จะใช้ โดยต้องมีคำสั่ง `opencode` อยู่ใน `PATH`
2. ตั้ง `worker_command` เป็นพาธเต็มของสคริปต์ (coordinator รันด้วย cwd = โฟลเดอร์งาน):

```yaml
worker_command: "python /path/to/aipass-bridge-coordinator/scripts/opencode_worker.py {task_file} {outbox_dir}"
# ระบุโมเดลต่อท้ายได้ (ไม่ใส่ = ใช้ค่าเริ่มต้นของ OpenCode)
# ดูรายชื่อโมเดลที่ติดตั้ง:  opencode models   → เช่น deepseek/deepseek-flash
# worker_command: "python /path/to/aipass-bridge-coordinator/scripts/opencode_worker.py {task_file} {outbox_dir} --model provider/model"
```

3. ทดสอบด้วยงานเดียว: วางไฟล์ `.md` ไว้ใน `AI-Bridge/inbox/` แล้วรัน `--once`
   จากนั้นตรวจ `AI-Bridge/working/<id>/opencode.log` และ `AI-Bridge/outbox/<id>/result.md`

worker จะ exit ไม่เป็น 0 ถ้า OpenCode ล้มเหลวหรือไม่ได้เขียนอะไรลง `outbox/`
coordinator จึงมาร์กงานนั้นเป็น `no-evidence` แทนการรายงานว่าเสร็จ

### ถ้า agent เขียนไฟล์ผิดโฟลเดอร์

`opencode run` หาโฟลเดอร์โปรเจคจากตัวแปรสภาพแวดล้อม `PWD` ไม่ใช่ working directory จริง
ถ้าเริ่ม worker จากโฟลเดอร์รีโป ไฟล์ของ agent จะไปโผล่ที่รีโปนั้นแทน `work_dir`
`opencode_worker.py` จึงตั้ง `PWD` ให้เท่ากับ `work_dir` ทุกครั้ง (พบกับ opencode v2.1.4)

สองเรื่องที่เจอจากการรัน CLI จริง:

- `opencode run` v2.1.4 ไม่มี flag `--archived` (เดิม worker ส่งไป จึงได้ `Unrecognized flag`)
  ถ้าอัปเดต OpenCode แล้วมีปัญหาที่ flag ให้เทียบกับ `opencode run --help`
- `--standalone` แก้อาการโฟลเดอร์ผิดได้ แต่เปิดเซิร์ฟเวอร์ส่วนตัวช้าและค้างเกิน 120 วินาที
  worker จึงไม่ใช้

ผลของแต่ละ model ขึ้นกับเครื่องและโควตาของคุณเอง — ลองงานเดียวด้วย `--once`
แล้วดู `opencode.log` กับ `evidence_source` ใน `result.json` แทนการเชื่อถือตัวเลขจากเครื่องอื่น

### ระดับความน่าเชื่อถือของหลักฐาน

worker เขียน `outbox/provenance.json` กำกับทุกครั้งที่สำเร็จ บอกว่ารายงานมาจากไหน
coordinator อ่านค่านี้แล้วใส่ `evidence_source` / `evidence_confidence` ลง `result.json`
ของแต่ละงาน และพิมพ์งานที่ได้หลักฐานระดับ `weak` ไว้ในคีย์ `weak_evidence` ของสรุปรอบ

| `source` | เกิดเมื่อ | `evidence_confidence` |
|---|---|---|
| `agent-file` | OpenCode เขียน `outbox/result.md` เองในรอบนั้น | `strong` |
| `agent-log` | OpenCode ไม่ได้เขียน ไฟล์จึงถูกดึงจากข้อความสุดท้ายใน event log | `weak` |
| `pre-existing` | ไฟล์มีอยู่ก่อนรันและไม่ถูกแก้ (ของค้างรอบก่อน) | `weak` |
| (ไม่มีไฟล์) | worker อื่นที่ไม่รู้จัก provenance | `unverified` |

นี่คือการ **ติดป้ายที่มา** ไม่ใช่การพิสูจน์เนื้อหา — งานสำคัญควรเปิด `result.md` อ่านเอง
และไฟล์ `provenance.json` ไม่ถูกนับเป็นหลักฐาน (กันการผ่านด่านด้วยไฟล์กำกับเปล่า ๆ)

### `--timeout` และ exit code

ใส่ `--timeout SECONDS` ต่อท้าย `worker_command` เพื่อจำกัดเวลา (0 = ไม่จำกัด ค่าเริ่มต้น)
เมื่อหมดเวลา worker จะฆ่า process tree ของ `opencode` ทั้งหมด, ไม่เขียน `result.md`
และ exit ด้วย `124` — ควรตั้งต่ำกว่า `round_minutes * 60` เล็กน้อย (เช่น `--timeout 3000`)

| exit code | ความหมาย |
|---|---|
| `0` | สำเร็จ (`outbox/` มี `result.md` — ของ agent เองหรือดึงจาก log; ดู `provenance.json` เพื่อรู้ที่มา) |
| `1` | OpenCode จบแต่ไม่ได้ผลิตรายงานเลย (ไม่มี `result.md` และไม่มีข้อความใน log) |
| `2` | ไม่พบไฟล์ task |
| `124` | หมดเวลาตาม `--timeout` (ฆ่า process tree แล้ว ไม่มี result) |
| `126` | เริ่มโปรเซส `opencode` ไม่ได้ (OSError) |
| `127` | ไม่พบคำสั่ง `opencode` ใน `PATH` (หรือใช้ `--opencode PATH`) |
| อื่น ๆ | OpenCode จบด้วยสถานะไม่เป็น 0 — worker ส่งต่อรหัสนั้น (ถ้าอยู่ช่วง 1-255) |

### จำกัดสิทธิ์ของ OpenCode (Restricting OpenCode permissions)

`opencode run` แบบ headless ทำงานด้วยสิทธิ์ของผู้ใช้ปัจจุบัน ถ้าใบงานถูกแทรกคำสั่ง
(prompt injection) มันอาจรันคำสั่งหรืออ่านไฟล์นอกงานได้ จึงควรวาง `opencode.json`
ในโฟลเดอร์งานหรือโปรเจกต์ ตัวอย่าง (ตรวจกับเอกสาร permissions ของ OpenCode v1.19.x แล้ว):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "*": "deny",
    "read": "allow",
    "edit": "allow",
    "bash": {
      "*": "deny",
      "git status*": "allow",
      "python -m pytest*": "allow"
    },
    "webfetch": "deny",
    "external_directory": "deny"
  }
}
```

- กฎแบบ pattern ใช้ "กฎสุดท้ายที่ตรงชนะ" จึงวาง `"*"` ไว้ก่อนแล้วตามด้วยกฎเฉพาะ
- อย่าใช้ `"ask"` กับโหมด headless — ไม่มีคนกดอนุมัติ งานจะค้าง ให้ใช้ `deny`/`allow` ล้วน ๆ
- แนะนำให้รัน coordinator + worker ด้วยผู้ใช้สิทธิ์ต่ำ หรือใน container

### เก็บ `working/` ไว้นอก git

`working/<id>/opencode.log` เก็บ event stream ทั้งหมดของ OpenCode ซึ่งอาจมีความลับ
(คีย์ พาธส่วนตัว เนื้อหางาน) จึงไม่ควร commit ใส่ `.gitignore` ของโปรเจกต์ที่ใช้ coordinator:

```gitignore
AI-Bridge/working/
AI-Bridge/outbox/
AI-Bridge/done/
```

(ถ้าโฟลเดอร์ถูกตั้งชื่ออื่นผ่าน config ให้แก้ตาม) และตรวจก่อนแชร์ด้วย
`python scripts/scan_secrets.py AI-Bridge/working` — ถ้าเจอจะ exit 1

## วิธีปรับจูนตามเครื่องของแต่ละคน

- **เครื่อง RAM น้อย** — ลด `max_parallel` เหลือ `1` และเพิ่ม `round_minutes`
  เพื่อไม่ให้หลายงานแย่งหน่วยความจำพร้อมกัน
- **เครื่องแรง** — ระบบขยายเลนเองได้สูงสุด `15` เลนตาม RAM ว่างที่วัดได้จริง
  แต่ต้องมั่นใจว่าแต่ละงานไม่เขียนไฟล์ทับกัน (แยกโฟลเดอร์งาน)
- **โมเดลฟรีจำกัดโควตา** — เพิ่ม `poll_seconds` และลดจำนวนงานต่อรอบ
  เพื่อเว้นช่วงให้โควตาฟื้น
- **งานยาว** — เพิ่ม `max_wall_minutes` แต่ควรซอยงานย่อยให้จบใน `round_minutes`
- **ความปลอดภัย** — `config.example.yaml` ตั้ง `approve_required: false` (รันอัตโนมัติสูงสุด 15 เลน)
  โดยดักเฉพาะงาน HUMAN_AUTH_ONLY (รหัสผ่าน/แคปชา) ไว้ใน `auth-queue`; ถ้าต้องการดักงานสะอาด
  ทุกงานไว้รออนุมัติให้เปลี่ยนเป็น `true` — และใช้ `scan_secrets.py` ก่อน push ทุกครั้ง

## การเชื่อมโฟลเดอร์สะพาน

`ensure_tree()` สร้างโฟลเดอร์ย่อยทั้งหมดใต้ `bridge_root` และเขียน
`AI-Bridge/bridge.json` เป็นแผนที่พาธจริง ถ้าตั้ง `vault_path` ระบบจะเชื่อม
`AI-Bridge/vault` ไปยังคลังโน้ตให้อัตโนมัติ (ถ้าสร้าง symlink ไม่ได้จะเขียน
`AI-Bridge/vault_link.txt` ให้แทน) — ไม่มีการคัดลอกหรือลบโน้ตต้นทาง

## ความปลอดภัย

- สคริปต์จะ **ปฏิเสธ** งานที่มีอีเมล โทเค็น รหัสโฟลเดอร์ Drive รหัสผ่าน/IP ภายใน
  หรือพาธส่วนตัว และ **ปฏิเสธงานที่ฝังคำสั่งอันตราย** (prompt injection) เช่น
  `rm -rf`, `del /f`, `drop table`, `git push --force`
- `worker_command` ที่มีคำสั่งทำลายไฟล์จะไม่ถูกรันเด็ดขาด และโค้ด **ไม่ลบไฟล์ถาวร**
  ทุกอย่างใช้การย้าย (`shutil.move`) ไป `done/` เท่านั้น
- รัน `python scripts/scan_secrets.py .` ก่อน `git push` ขึ้นคลังสาธารณะ
  ให้ผลเป็น `OK: no secrets found` ทุกครั้ง
- อย่า commit `config.yaml` (มีใน `.gitignore` แล้ว) — ให้ commit เฉพาะ
  `config.example.yaml`
- **กันตัวกรองฝั่งคลาวด์อ่านไฟล์บริบทไม่ได้** (Indirect Prompt Injection / Exfiltration / URL Query Trap):
  ส่งข้อความบริบทผ่าน `scripts/context_sanitizer.py` ก่อนอัปขึ้น Drive — ตัดบล็อกโค้ด Traceback
  `import os, runpy` IP ภายใน พารามิเตอร์ติดตามในลิงก์ (`utm_*`, `fbclid`, `ref`) และไม่นับ `?` ในลิงก์เป็นคำถาม

## การทดสอบ

```bash
python -m pytest tests -q
```

## สกิลประสานงาน (v0.8)

ดู `skills/aipass-bridge-coordinator/SKILL.md` (เวอร์ชัน **0.8**) สำหรับวิธีใช้เป็น
สกิลของ AI — สรุปหลักในรุ่นนี้:

- **Safe Single-File Status** — เปิด `status.md` เดี่ยวๆ ก่อนเสมอเมื่อเช็กสถานะ/ขอลิงก์หลักฐาน/เลขคิว งดเปิด `TURN_BRIEF.md` ในจังหวะนั้นเพื่อไม่ให้ชนตัวกรอง
- **Single-Turn Completion** — แนบ PDF/รูปแล้วตรวจ+ออกใบงานจบในเทิร์นเดียว และงดเปิดไฟล์ PDF/รูปจาก Google Drive 100%
- **ใบหลักฐาน `00_รอตรวจ/` + Hash URL + Inbox Zero** — ลิงก์เดียว `#obsidian%3A%2F%2Fopen` คู่กลไกย้ายหลักฐานเก่าเข้า `attachments/` อัตโนมัติ (`scripts/proof_queue.py`)
- **แท็บสตรีมอุ่น TTL 2 ชม. + Auto-Compact ~400K + Close-on-Done** — ต่อแชทอุ่นอัตโนมัติ ซ่อนแท็บคืน RAM เมื่อหมดเวลา/ปิดสตรีม (`scripts/stream_guard.py` รวม `sweep_closed_stream_tabs()` จาก T-0308)
- **รันขนานสูงสุด 15 เลน + Git Worktree Isolation** — ขนานเป็นค่าดีฟอลต์ ระบุ `WRITE_SCOPE` กันชนไฟล์
- **Automated Self-Test Loop** — สำรองไฟล์ก่อนแก้ เขียนเช็กอัตโนมัติ วนแก้จนเทสต์เขียว 100% ก่อนส่งใบหลักฐาน
- **ด่านตรวจหลักฐานเชิงประจักษ์ 0 โทเค็น** — worker ต้องจบ exit code `0` และ `outbox/` ต้องมีไฟล์ผลจริงในรอบนั้น
- **ย่อรหัสแฮชในรายงานไม่เกิน 8 ตัวอักษร** และ **ไม่ใส่ค่าส่วนตัว** — ใช้ Placeholder เช่น `[YOUR_DRIVE_ID]`, `<BRIDGE_FOLDER_ID>`, `<PROOF_HOST>`, `<VAULT_NAME>`

## สกิลที่เกี่ยวข้อง

ดู `skills/aipass-bridge-coordinator/SKILL.md` สำหรับวิธีใช้เป็นสกิลของ AI
(โครงสร้างงาน คำสั่งตรวจ และเกณฑ์ผ่าน)

## เบื้องหลังเวิร์กโฟลว์จริงของผู้พัฒนา (Daily Timeline & Mobile Tricks)

เส้นไทม์ไลน์สั้น ๆ ของระบบทั้งชุดใน 1 วัน:

1. **เก็บไอเดียนอกบ้าน (3 วินาที)** — เปิดเดลี่โน้ต Obsidian บนมือถือ → แตะปุ่มทางลัด
   "วาร์ปลงล่างสุด" → กดไมค์ของคีย์บอร์ดแอป Dictate พูดภาษาไทยให้ไหลลงโน้ตทันที
   ไม่ต้องพิมพ์เอง → ไฟล์ซิงก์ตรงเข้าคอมที่บ้านผ่าน Syncthing (ไม่ผ่านคลาวด์)
2. **สั่งงานขนานจากมือถือ (Mobile Tab Group Trick)** — จัดกลุ่มแท็บเบราว์เซอร์ (Tab Group)
   บนมือถือแยกเซสชัน AI คลาวด์เรียงไว้ แจกใบงานหลายใบผ่านสะพาน AI-Bridge ไปปลุกตัวทำที่บ้าน
   รันขนานสูงสุด 15 เลนตาม RAM ว่างจริงพร้อมกัน
3. **คุมคุณภาพและประหยัดงบ (AI Optimization)** — แยกบทบาท: ตัววางแผนคิดพิมพ์เขียว +
   ตัวทำโมเดลประหยัดลงมือเขียนและรันเทสต์จริง + ด่านตรวจหลักฐาน 0 โทเค็นก่อนส่งรายงานกลับ

## Simple Brain — อยากได้ระบบสมองที่สองพร้อมใช้แบบผู้พัฒนา?

> สะพาน `aipass-bridge-coordinator` นี้ **ใช้ฟรี 100% ภายใต้ MIT License เสมอ** — ส่วนนี้เป็นแค่ทางเลือกสำหรับคนที่ไม่อยากประกอบระบบเอง

ถ้าเห็นเวิร์กโฟลว์เต็มระบบด้านบนแล้วอยากได้ "คลังโน้ต Obsidian + ระบบซิงก์มือถือ-คอมไร้รายเดือน
+ สมุดงานคุม AI + ปุ่มทางลัดวาร์ปบนมือถือ" แบบพร้อมใช้ทันที ไม่ต้องประกอบเองตั้งแต่ศูนย์:

- ดูแนวคิดและชุดติดตั้งสำเร็จรูปได้ที่ **[Simple Brain](https://naovaf1.github.io/simple-brain/)**
- ชุดเริ่มต้นพร้อมใช้ **79 บาท**
- **Simple Brain Pro 99 บาท** จ่ายครั้งเดียวจบ ไม่มีรายเดือน — รับอัปเดตเวิร์กโฟลว์และเครื่องมือใหม่ที่ผู้พัฒนาทำใช้จริงในอนาคตเพิ่มให้ฟรีตลอด เช่น 01 ปุ่มทางลัดวาร์ปล่างสุด และ 02 Dictate Voice-to-Text บน Android

## FAQ

**Q: จะติดตั้ง SKILL.md ให้ขึ้นในเมนูสกิลได้อย่างไร?**
A: คัดลอกทั้งโฟลเดอร์ `skills/aipass-bridge-coordinator/` (ข้างในมี `SKILL.md`) ไปไว้ใน
โฟลเดอร์สกิลของ Claude Code คือ `%USERPROFILE%\.claude\skills\` (Windows) หรือ
`~/.claude/skills/` (macOS/Linux) แล้วเปิดแชทใหม่ สกิลจะเรียกใช้ด้วยชื่อ
`aipass-bridge-coordinator` ถ้าใช้เครื่องมืออื่นที่ไม่มีเมนูสกิล ให้วาง `SKILL.md`
เป็นคำสั่งระบบ (system prompt) แทน

**Q: SKILL.md ทำงานคู่กับตัวทำ OpenCode บนเครื่องอย่างไร?**
A: `SKILL.md` เป็นกติกาของผู้ประสานงาน (คัดกรอง จ่ายงาน ตรวจหลักฐาน) ส่วน OpenCode
เป็นตัวลงมือรันงานบนคอมของคุณ ตั้งคำสั่งเรียกผ่านคีย์ `worker_command` ใน `config.yaml`
ผู้ประสานงานวางใบงานใน `work/` แล้วแต่ละเลนเรียก `worker_command` ทีละงาน เมื่อเสร็จ
ให้ตรวจหลักฐานใน `outbox/` ก่อนย้ายงานไป `done/` งานติดรหัสผ่าน/แคปชาจะไปคิว
`auth-queue` รอคนยืนยันเสมอ

**Q: รันครั้งแรกแล้ว OpenCode ขึ้น Error ต้องทำอย่างไร?**
A: สร้าง Personal API Key ของ OpenCode ในหน้า Console แล้วตั้งค่า Region ในหน้า Console เป็น
**Global** ก่อนรันครั้งแรก เพื่อกัน Error ตอนเริ่มใช้ (เก็บคีย์ไว้ในเครื่อง ห้ามใส่ลงไฟล์ที่ commit)

**Q: วางโฟลเดอร์โค้ดโปรเจกต์ลงใน `AI-Bridge` บน Google Drive ตรง ๆ ได้ไหม?**
A: ไม่ควร โดยเฉพาะโฟลเดอร์ที่มี `.git` หรือ `node_modules` เพราะไฟล์จำนวนมากจะทำให้ซิงก์ช้า
และอาจชนกัน ให้ใช้ `AI-Bridge` เป็นแค่ตู้รับ-ส่งใบงานและผลสรุป แล้วชี้พาธในใบงานไปยัง
โฟลเดอร์โปรเจกต์ในเครื่องแทน

## พูดคุยและถามตอบ (Community Discussion & Q&A)

มีคำถามหรืออยากแลกเปลี่ยนวิธีใช้ ตามไปอ่านและคอมเมนต์ต่อได้ที่โพสต์บน Facebook:
[Community Discussion & Q&A](https://www.facebook.com/share/p/1GLfJM7xpt/)

## เกี่ยวกับผู้พัฒนา (About the Author)

**Naovaf** — นักศึกษาปริญญาโท สาขาวิชาวิศวกรรมไฟฟ้า (วิศวกรรมควบคุมและระบบวัดคุม · ทุนเพชรพระจอมเกล้า) มจธ. บางมด · **Dual Scholar** — ทุนเพชรพระจอมเกล้า (Petchra Pra Jom Klao Scholar) และทุนปิโตรแคมป์ ปตท.–มจธ. (Petro Camp to Petroleum Champion Scholar, PTT–KMUTT) วศ.บ. วิศวกรรมไฟฟ้า เกียรตินิยมอันดับ 2 GPAX 3.52

สนใจและสร้างระบบใช้งานจริงด้าน Multi-Agent Automation และ AI Optimization — ออกแบบสถาปัตยกรรม
ให้งบประมาณขนาดเล็กทำงานโปรดักชันจริงได้เทียบเท่าระบบราคาแพง โดยวัดผลจากการรันและหลักฐานจริงเท่านั้น

- GitHub: [github.com/Naovaf1](https://github.com/Naovaf1)
- เว็บ Simple Brain: [https://naovaf1.github.io/simple-brain/](https://naovaf1.github.io/simple-brain/)
- พูดคุยแลกเปลี่ยน: [โพสต์ Facebook](https://www.facebook.com/share/p/1GLfJM7xpt/)

## สัญญาอนุญาต

MIT — ดู [LICENSE](LICENSE)
