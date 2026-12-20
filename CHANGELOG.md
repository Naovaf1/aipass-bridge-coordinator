# CHANGELOG — aipass-bridge-coordinator

## [Unreleased]

### Fixed
- **1 ใบงาน = 1 worker = 1 แท็บ (single-flight)** — เดิมใบงานเดียวอาจเปิด worker/แท็บซ้ำหลายตัวพร้อมกัน (สลับโมเดลแล้วเริ่มใหม่ซ้ำ) แย่งเขียนไฟล์ขอบเขตเดียวกัน; ตอนนี้ `scripts/single_flight.py` ล็อกต่อรหัสใบงาน (`working/.locks/<ใบงาน>.lock`) ใบงานที่มี worker ยังรันอยู่จะถูกข้าม (`skipped_duplicate_inflight`) และล็อกที่เจ้าของตายแล้วถูกยึดคืนอัตโนมัติ

## [0.8.0] — 2026-12-20

### Added
- **Safe Single-File Status** — เปิด `status.md` เดี่ยวๆ ก่อนเสมอเมื่อเช็กสถานะ/ลิงก์หลักฐาน/เลขคิวก่อนออกใบงาน ไม่เปิดหลายไฟล์พร้อมกันจนชนตัวกรอง
- **Single-Turn Completion** — แนบไฟล์ PDF หรือรูปภาพสั่งแก้ ตรวจ Layout + เนื้อหา เช็กเลขคิว และออกใบงานลง `inbox/` จบครบในเทิร์นเดียว
- **ใบหลักฐาน `00_รอตรวจ/` + Hash URL + Inbox Zero** — PDF หลักฐานเก็บในคลัง Obsidian ลิงก์เดียวแบบ `#obsidian%3A%2F%2Fopen` และย้ายหลักฐานเก่าเข้า `attachments/` อัตโนมัติ (`scripts/proof_queue.py`)
- **แท็บสตรีมอุ่น TTL 2 ชม. + Auto-Compact ~400K** — ต่อแชทสตรีมเดิมอัตโนมัติภายใน 2 ชั่วโมง ซ่อนแท็บคืน RAM เมื่อหมดเวลาหรือปิดสตรีม (`scripts/stream_guard.py`)
- **ซ่อนแท็บ Paseo ปิดสตรีมทันที (T-0308)** — `sweep_closed_stream_tabs()` เก็บกวาดแท็บที่ยังค้างใน Paseo ของสตรีมที่ปิดแล้วแบบ 0 โทเค็น
- **Automated Self-Test Loop** — สำรองไฟล์เดิมไว้ `work/T-XXXX/backup/` และเขียนสคริปต์ตรวจเงื่อนไขความถูกต้อง วนแก้จนเทสต์เขียว 100% ก่อนสร้างใบหลักฐาน
- **งดเปิดไฟล์ PDF/รูปจาก Google Drive เด็ดขาด 100%** — อ่านเฉพาะไฟล์ `.md` บน Drive และดูไฟล์แนบที่ผู้ใช้อัปโหลดในแชทเท่านั้น

### Changed
- ทะเบียนรหัส Drive และพาธใน `SKILL.md` เปลี่ยนเป็น Placeholder (`<BRIDGE_FOLDER_ID>`, `<PROOF_HOST>`, `<VAULT_NAME>`, `<VAULT_PATH>`) สำหรับแจกลูกค้า
- ชูจุดเด่น v0.8 ครบใน `README.md` พร้อมสรุปสกิลรุ่น 0.8
- รันขนานเป็นค่าดีฟอลต์สูงสุด 15 เลน + Git Worktree Isolation

### Fixed
- ป้องกันการชนตัวกรอง/เรียกเปิดหลายไฟล์พร้อมกันตอนสิทธิ์ครบชั่วโมง (เปิด `status.md` เดี่ยวๆ)
- แท็บสตรีมที่ปิดแล้วไม่ค้างในรายการ Paseo (T-0308 sweep + close report)

## [0.2.0] — 2026-12-08

### Added
- Dynamic RAM & quota-aware parallel lanes, auto-renumber, Git Worktree Isolation + merge queue
- Context files `HANDOFF_ROOM1.md`, `VAULT_CATALOG.md`, `VAULT_RESULTS.md`
- Before → After visual proof gate (`proof_url` before `STATUS: DONE`)
- `--doctor` / `--version`

### Changed
- Parallel lanes default; removed blanket `[SERIAL]`

### Fixed
- Head-of-line blocking from `[SERIAL]`; duplicate ticket numbers across sessions
