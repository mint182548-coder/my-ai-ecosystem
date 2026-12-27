# My AI Ecosystem (KKUIC Year 3 — Phonphat S.)

ระบบจัดการงานส่วนตัวที่ออกแบบตามแนวคิด **State of AI 2026**:
1. **Token Economics:** ใช้ไฟล์ `.md` และสคริปต์/เทมเพลตมาตรฐานสำหรับงานซ้ำ (PDF, ตาราง, แจ้งเตือน) เพื่อไม่เปลือง Token
2. **Simple Markdown Memory + Pruning:** เก็บความจำจริงไว้ใน `memory/*.md` และตรวจลบข้อมูลเก่าทุก 1–2 สัปดาห์
3. **Graph Engineering (แยกสเตจชัดเจน):** ค้นหา → คัดกรอง/จับคู่ → ปรับแต่ง → **Human Gate** → ส่ง/เผยแพร่ → **RSI (ประเมินผลรายสัปดาห์)**
4. **Strict Guardrails:** ห้าม AI ส่งเมลจริง โพสต์โซเชียลจริง หรือแต่งเติมประวัติส่วนตัวโดยไม่ผ่านการตรวจจากผู้ใช้ 100%

## โครงสร้างโฟลเดอร์
- `memory/` — ไฟล์ความจำกลาง (`.md`) ที่ Dashboard และ Agent อ่าน/เขียนร่วมกัน
- `rules/` — กฎควบคุมความปลอดภัยและความคุ้มค่าของระบบ
- `data/ecosystem.json` — ข้อมูลโครงสร้างสำหรับ Web Dashboard
- `dashboard/` — หน้าเว็บ My AI Ecosystem (`http://localhost:4321`)
- `server.mjs` — Node.js server สำหรับเชื่อม Dashboard กับไฟล์ `.md` บนดิสก์แบบเรียลไทม์

## วิธีเปิดใช้งาน
```bash
cd /home/antigravity/my-ai-ecosystem
node server.mjs
```
จากนั้นเปิด `http://localhost:4321`
