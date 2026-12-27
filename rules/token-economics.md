# Token Economics & Model Routing

## หลักการ (จาก State of AI 2026)
- **Token คือสกุลเงินหลัก:** ไม่ต้องสร้าง Multi-Agent Swarm หลายสิบตัวมาคุยกันเอง
- ใช้ **1 Orchestrator + Deterministic Code** เป็นแกนหลัก:
  - งานตาราง / กรองสถานะ / เปลี่ยนสี CI บน Resume Template → ใช้โค้ด (0 Token)
  - งานคัดกรองประกาศฝึกงาน / สรุป JD / รวบรวมไอเดีย → ใช้โมเดลเร็ว/ประหยัด
  - งานคิด Hook คลิปสั้น / ร่างเมลเจรจา MOU / วางกลยุทธ์ → ใช้โมเดลระดับสูง
- **Context Discipline:** อัปเดตผลสรุปลง `memory/*.md` แล้วเริ่ม Session ใหม่เมื่อบริบทเริ่มยาว แทนการปล่อยให้เกิด lossy compaction
