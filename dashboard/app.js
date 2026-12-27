const STATIC_STORAGE_KEY = 'my_ai_ecosystem_static_v2';
const STATIC_MD_PATHS = [
  'memory/content-tracker.md',
  'memory/learnings-pruned.md',
  'memory/loop1-thailand.md',
  'memory/loop2-overseas-cwie.md',
  'memory/profile.md',
  'memory/wei-yang-mou.md',
  'rules/guardrails.md',
  'rules/token-economics.md'
];

const state = {
  ecosystem: null,
  files: [],
  serverMode: true,
  activeView: 'overview',
  activeMdPath: 'memory/profile.md',
  mdSavedContent: ''
};

const LOOP1_STAGES = ['Scout', 'Tailor CI', 'Review Gate', 'Applied', 'Interview'];
const LOOP2_STAGES = ['Priority Follow-up', 'Scout', 'MOU / Docs', 'Applied', 'Accepted'];
const CONTENT_STAGES = ['Idea', 'Script Ready', 'Human Gate', 'Animating', 'Posted'];

// Polite ARIA live announcer for form errors & status feedback (Modern Web Guidance)
const announcer = document.createElement('div');
announcer.setAttribute('aria-live', 'polite');
announcer.classList.add('visually-hidden');
document.body.append(announcer);

let announceTimer;
function announce(msg) {
  clearTimeout(announceTimer);
  announcer.textContent = '';
  announceTimer = setTimeout(() => {
    announcer.textContent = msg;
  }, 150);
}

// Escape HTML to safely render user-edited data
function esc(val) {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function setSaveStatus(text, isOk = true) {
  const chip = document.getElementById('saveStatusChip');
  chip.textContent = text;
  chip.className = isOk ? 'meta-chip meta-chip-ok' : 'meta-chip';
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `HTTP ${res.status}`);
  }
  return res.json();
}

function buildStaticFileMeta(relPath, content) {
  const [folder, name] = relPath.split('/');
  return {
    path: relPath,
    folder,
    name,
    lines: content.split(/\r?\n/).length,
    sizeBytes: content.length,
    approxTokens: Math.ceil(content.length / 3.5),
    updatedAt: new Date().toISOString(),
    daysOld: 0,
    needsPrune: false,
    content
  };
}

function saveStaticSnapshot() {
  try {
    localStorage.setItem(STATIC_STORAGE_KEY, JSON.stringify({
      ecosystem: state.ecosystem,
      files: state.files
    }));
  } catch {}
}

async function loadState() {
  try {
    const data = await fetchJson('/api/state');
    state.serverMode = true;
    state.ecosystem = data.ecosystem;
    state.files = data.files || [];
    setSaveStatus('Synced to Disk', true);
    renderAll();
    await openMdFile(state.activeMdPath);
    return;
  } catch {
    state.serverMode = false;
  }

  // Static / GitHub Pages mode: load from localStorage or fetch repo files directly
  try {
    const saved = localStorage.getItem(STATIC_STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (parsed?.ecosystem && Array.isArray(parsed?.files)) {
        state.ecosystem = parsed.ecosystem;
        state.files = parsed.files;
        setSaveStatus('Browser Mode (Saved)', true);
        renderAll();
        await openMdFile(state.activeMdPath);
        return;
      }
    }
  } catch {}

  const ecoRes = await fetch('../data/ecosystem.json');
  state.ecosystem = await ecoRes.json();
  const fileResults = await Promise.all(
    STATIC_MD_PATHS.map(async (rel) => {
      const r = await fetch(`../${rel}`);
      const text = r.ok ? await r.text() : '';
      return buildStaticFileMeta(rel, text);
    })
  );
  state.files = fileResults;
  saveStaticSnapshot();
  setSaveStatus('Browser Mode (GitHub Pages)', true);
  renderAll();
  await openMdFile(state.activeMdPath);
}

async function persistEcosystem() {
  if (!state.serverMode) {
    saveStaticSnapshot();
    setSaveStatus('Saved in Browser', true);
    renderAll();
    return;
  }
  setSaveStatus('Saving...', false);
  const res = await fetchJson('/api/state', {
    method: 'PUT',
    body: JSON.stringify(state.ecosystem)
  });
  state.ecosystem = res.ecosystem;
  state.files = res.files || state.files;
  setSaveStatus('Synced to Disk', true);
  renderAll();
}

function switchView(viewName) {
  state.activeView = viewName;
  document.querySelectorAll('.nav-item').forEach((btn) => {
    const isCurrent = btn.dataset.view === viewName;
    if (isCurrent) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  });
  document.querySelectorAll('.view-panel').forEach((panel) => {
    panel.hidden = panel.id !== `view-${viewName}`;
  });
}

function stageBadgeClass(stage) {
  if (/Interview|Accepted|Posted|Script Ready/i.test(stage)) return 'badge-emerald';
  if (/Priority|Review|Human Gate|Tailor/i.test(stage)) return 'badge-amber';
  return 'badge-neutral';
}

function renderOverview() {
  const eco = state.ecosystem;
  if (!eco) return;

  document.getElementById('userName').textContent = eco.user.name;
  document.getElementById('userAffil').textContent = `${eco.user.affiliation} · IE`;

  const totalTokens = state.files.reduce((sum, f) => sum + (f.approxTokens || 0), 0);
  const needsPrune = state.files.filter((f) => f.needsPrune).length;
  document.getElementById('memoryFootprintChip').textContent =
    `Memory: ${state.files.length} files (~${totalTokens.toLocaleString()} tokens)${needsPrune ? ` · ${needsPrune} need prune` : ''}`;

  document.getElementById('orbitMemoryMeta').textContent = `${state.files.length} .md files · Human Gate`;
  document.getElementById('orbitLoop1Meta').textContent = `${eco.loop1.length} targets · CI Tailor`;
  document.getElementById('orbitLoop2Meta').textContent = `${eco.loop2.length} partners · MOU + CIWIE`;
  document.getElementById('orbitContentMeta').textContent = `${eco.content.length} clips · Monetization`;

  document.getElementById('kpiLoop1Total').textContent = eco.loop1.length;
  const tailoredCount = eco.loop1.filter((item) => item.stage !== 'Scout').length;
  document.getElementById('kpiLoop1Tailored').textContent = tailoredCount;

  const chk = eco.weiYang.checklist || [];
  const doneCount = chk.filter((c) => c.done).length;
  const pct = chk.length ? Math.round((doneCount / chk.length) * 100) : 0;
  document.getElementById('kpiCwiePct').textContent = `${pct}%`;
  document.getElementById('kpiCwieBar').style.width = `${pct}%`;
  document.getElementById('overviewWeiYangSummary').textContent =
    `${eco.weiYang.partnerName} — ${eco.weiYang.lastAction}`;

  document.getElementById('kpiContentTotal').textContent = eco.content.length;
  const totalRev = eco.content.reduce((sum, c) => sum + Number(c.revenueThb || 0), 0);
  document.getElementById('kpiContentRevenue').textContent = `฿${totalRev.toLocaleString()}`;
}

function renderLoop1() {
  const eco = state.ecosystem;
  if (!eco) return;
  const filter = document.getElementById('filterLoop1Stage').value;
  const rows = eco.loop1.filter((item) => filter === 'all' || item.stage === filter);
  const tbody = document.getElementById('loop1TableBody');

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="5">ยังไม่มีรายการในสถานะนี้ กด "+ เพิ่มบริษัทฝึกงานไทย" เพื่อเริ่มต้น</td></tr>`;
    return;
  }

  tbody.innerHTML = rows.map((item) => {
    const options = LOOP1_STAGES.map((st) =>
      `<option value="${esc(st)}" ${st === item.stage ? 'selected' : ''}>${esc(st)}</option>`
    ).join('');
    return `
      <tr>
        <th scope="row">${esc(item.company)}<span class="cell-sub">${esc(item.period)}</span></th>
        <td data-label="ตำแหน่ง">${esc(item.role)}<span class="cell-sub">${esc(item.notes || '')}</span></td>
        <td data-label="Brand CI Colors">
          <div class="ci-swatches">
            <span class="swatch" style="background:${esc(item.primaryColor)}" title="Primary ${esc(item.primaryColor)}"></span>
            <span class="swatch" style="background:${esc(item.secondaryColor)}" title="Secondary ${esc(item.secondaryColor)}"></span>
            <code class="mono-code">${esc(item.primaryColor)}</code>
          </div>
        </td>
        <td data-label="สถานะ">
          <select class="input-control input-compact loop1-stage-sel" data-id="${esc(item.id)}" aria-label="สถานะของ ${esc(item.company)}">
            ${options}
          </select>
        </td>
        <td data-label="การทำงาน">
          <button type="button" class="btn btn-secondary btn-sm btn-tailor-preview" data-loop="loop1" data-id="${esc(item.id)}">Preview CI Resume</button>
        </td>
      </tr>
    `;
  }).join('');
}

function renderLoop2() {
  const eco = state.ecosystem;
  if (!eco) return;

  const wy = eco.weiYang;
  document.getElementById('wyStageBadge').textContent = wy.stage;
  document.getElementById('wyEmailDraft').value = wy.emailDraft || '';

  const chkList = document.getElementById('cwieChecklist');
  const doneCount = wy.checklist.filter((c) => c.done).length;
  document.getElementById('cwieBadgeRatio').textContent = `${doneCount}/${wy.checklist.length} ครบแล้ว`;

  chkList.innerHTML = wy.checklist.map((c) => `
    <li>
      <input type="checkbox" id="${esc(c.id)}" data-chk-id="${esc(c.id)}" ${c.done ? 'checked' : ''}>
      <label for="${esc(c.id)}" class="${c.done ? 'is-done' : ''}">${esc(c.label)}</label>
    </li>
  `).join('');

  const tbody = document.getElementById('loop2TableBody');
  tbody.innerHTML = eco.loop2.map((item) => {
    const options = LOOP2_STAGES.map((st) =>
      `<option value="${esc(st)}" ${st === item.stage ? 'selected' : ''}>${esc(st)}</option>`
    ).join('');
    return `
      <tr>
        <th scope="row">${esc(item.organization)}<span class="cell-sub">${esc(item.duration)}</span></th>
        <td data-label="ประเทศ / ทุน">${esc(item.country)}<span class="cell-sub">${esc(item.program)}</span></td>
        <td data-label="ตำแหน่ง">${esc(item.role)}<span class="cell-sub">${esc(item.notes || '')}</span></td>
        <td data-label="สถานะ">
          <select class="input-control input-compact loop2-stage-sel" data-id="${esc(item.id)}" aria-label="สถานะของ ${esc(item.organization)}">
            ${options}
          </select>
        </td>
        <td data-label="การทำงาน">
          <button type="button" class="btn btn-secondary btn-sm btn-tailor-preview" data-loop="loop2" data-id="${esc(item.id)}">Preview CI Resume</button>
        </td>
      </tr>
    `;
  }).join('');
}

function renderContentStudio() {
  const eco = state.ecosystem;
  if (!eco) return;

  const items = eco.content;
  const viewsSum = items.reduce((s, c) => s + Number(c.views || 0), 0);
  const revSum = items.reduce((s, c) => s + Number(c.revenueThb || 0), 0);
  document.getElementById('contentStatCount').textContent = items.length;
  document.getElementById('contentStatViews').textContent = viewsSum.toLocaleString();
  document.getElementById('contentStatRev').textContent = `฿${revSum.toLocaleString()}`;

  const tbody = document.getElementById('contentTableBody');
  tbody.innerHTML = items.map((c) => {
    const options = CONTENT_STAGES.map((st) =>
      `<option value="${esc(st)}" ${st === c.stage ? 'selected' : ''}>${esc(st)}</option>`
    ).join('');
    return `
      <tr>
        <th scope="row">${esc(c.title)}<span class="cell-sub">Hook: "${esc(c.hook)}"</span></th>
        <td data-label="แกนทำเงิน">${esc(c.monetization)}<span class="cell-sub">${esc(c.platform || 'TikTok / Reels / Shorts')}</span></td>
        <td data-label="สถานะในลูป">
          <select class="input-control input-compact content-stage-sel" data-id="${esc(c.id)}" aria-label="สถานะของ ${esc(c.title)}">
            ${options}
          </select>
        </td>
        <td data-label="RSI Metrics">${Number(c.views || 0).toLocaleString()} views · ${Number(c.retention3s || 0)}% · ฿${Number(c.revenueThb || 0).toLocaleString()}</td>
        <td data-label="จัดการ">
          <div style="display:flex; gap:0.4rem; flex-wrap:wrap;">
            ${c.id === 'ep01' ? `<button type="button" class="btn btn-primary btn-sm btn-watch-video" data-src="../studio/output/ep01_minicheese_9x16.mp4" data-title="${esc(c.title)}">ดูคลิป 9:16</button>` : ''}
            <button type="button" class="btn btn-secondary btn-sm btn-edit-content" data-id="${esc(c.id)}">อัปเดต RSI</button>
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

function renderMdFileList() {
  const ul = document.getElementById('mdFileList');
  ul.innerHTML = state.files.map((f) => {
    const current = f.path === state.activeMdPath ? 'aria-current="true"' : '';
    const pruneText = f.needsPrune ? ' · ⚠️ ควร Prune' : '';
    return `
      <li>
        <button type="button" class="md-file-btn" data-md-path="${esc(f.path)}" ${current}>
          <span class="md-file-name">${esc(f.path)}</span>
          <span class="md-file-meta">${f.lines} lines · ~${f.approxTokens} tokens${pruneText}</span>
        </button>
      </li>
    `;
  }).join('');
}

async function openMdFile(relPath) {
  state.activeMdPath = relPath;
  renderMdFileList();
  const cached = state.files.find((f) => f.path === relPath);
  if (cached && typeof cached.content === 'string') {
    state.mdSavedContent = cached.content;
    document.getElementById('activeMdPath').textContent = cached.path;
    document.getElementById('activeMdMeta').textContent =
      `อัปเดตล่าสุด: ${new Date(cached.updatedAt).toLocaleString('th-TH')}`;
    document.getElementById('mdEditorTextarea').value = cached.content;
    updateMdDirtyBadge();
    return;
  }
  try {
    const data = await fetchJson(`/api/file?path=${encodeURIComponent(relPath)}`);
    state.mdSavedContent = data.content;
    document.getElementById('activeMdPath').textContent = data.path;
    document.getElementById('activeMdMeta').textContent =
      `อัปเดตล่าสุด: ${new Date(data.updatedAt).toLocaleString('th-TH')}`;
    document.getElementById('mdEditorTextarea').value = data.content;
    updateMdDirtyBadge();
  } catch (err) {
    announce(`ไม่สามารถเปิดไฟล์ ${relPath}: ${err.message}`);
  }
}

function updateMdDirtyBadge() {
  const current = document.getElementById('mdEditorTextarea').value;
  const badge = document.getElementById('mdDirtyBadge');
  if (current === state.mdSavedContent) {
    badge.textContent = 'Saved';
    badge.className = 'badge badge-emerald';
  } else {
    badge.textContent = 'Unsaved edits';
    badge.className = 'badge badge-amber';
  }
}

function openTailorPreview(loopType, id) {
  const eco = state.ecosystem;
  const list = loopType === 'loop1' ? eco.loop1 : eco.loop2;
  const item = list.find((x) => x.id === id);
  if (!item) return;

  const targetName = item.company || item.organization;
  const keywords = (item.keywords || []).map((k) => k.toLowerCase());

  // Score and sort Phonphat's verified projects based on JD keyword match
  const scoredProjects = [...eco.projects].map((p) => {
    const matches = p.tags.filter((t) => keywords.some((k) => t.includes(k) || k.includes(t)));
    return { ...p, score: matches.length, matches };
  }).sort((a, b) => b.score - a.score);

  const primary = item.primaryColor || '#0F5C78';
  const secondary = item.secondaryColor || '#0F172A';

  const sheet = document.getElementById('tailorPreviewSheet');
  sheet.innerHTML = `
    <div class="resume-banner" style="background: linear-gradient(125deg, ${esc(primary)}, ${esc(secondary)});">
      <div>
        <div style="font-size:0.78rem; opacity:0.9;">Tailored for ${esc(targetName)} · ${esc(item.role)}</div>
        <h3 style="font-size:1.35rem; margin:0.15rem 0 0;">${esc(eco.user.name)}</h3>
        <div style="font-size:0.84rem; opacity:0.92;">${esc(eco.user.affiliation)} · ${esc(eco.user.major)}</div>
      </div>
      <div style="text-align:end; font-size:0.8rem;">
        <div>${esc(eco.user.roleBadge)}</div>
        <div>${esc(eco.user.englishGoal)}</div>
      </div>
    </div>
    <div class="resume-body">
      <p style="margin:0 0 0.85rem; font-size:0.85rem; color:var(--ink-secondary);">
        <strong>JD Keywords Match:</strong> ${keywords.map((k) => `<code class="inline-code">${esc(k)}</code>`).join(' ') || 'general business'}
      </p>
      <h4 style="margin:0 0 0.65rem; font-size:0.95rem;">Selected Verified Projects (จัดลำดับตามความตรง JD)</h4>
      ${scoredProjects.map((p, idx) => `
        <div class="resume-proj-item" style="border-left-color:${idx === 0 ? esc(primary) : esc(secondary)};">
          <div style="display:flex; justify-content:space-between; gap:0.5rem; flex-wrap:wrap;">
            <strong>#${idx + 1} ${esc(p.title)}</strong>
            <span class="badge ${p.score > 0 ? 'badge-teal' : 'badge-neutral'}">${esc(p.category)}${p.score > 0 ? ` · Match ${p.score}` : ''}</span>
          </div>
          <p style="margin:0.25rem 0 0; font-size:0.84rem; color:var(--ink-secondary);">${esc(p.highlight)}</p>
        </div>
      `).join('')}
    </div>
  `;

  document.getElementById('tailorDialog').showModal();
}

function renderAll() {
  renderOverview();
  renderLoop1();
  renderLoop2();
  renderContentStudio();
  renderMdFileList();
}

// Modal light-dismiss fallback (Modern Web Guidance mandatory check)
function initDialogs() {
  document.querySelectorAll('dialog').forEach((dialog) => {
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      dialog.addEventListener('click', (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const inside = (
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width
        );
        if (!inside) dialog.close();
      });
    }
  });

  document.querySelectorAll('[data-close-dialog]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.getElementById(btn.dataset.closeDialog)?.close();
    });
  });
}

// Consistent ARIA validation sync (Modern Web Guidance)
function initFormAriaSync() {
  const linkError = (el, shown) => {
    const errorId = el.dataset.error;
    if (!errorId) return;
    const ids = (el.getAttribute('aria-describedby') || '').split(/\s+/).filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) el.setAttribute('aria-describedby', ids.join(' '));
    else el.removeAttribute('aria-describedby');
  };

  const syncAria = (el, announceErr = false) => {
    if (!el.matches?.('input, select, textarea')) return;
    const invalid = el.matches(':user-invalid') || el.classList.contains('user-invalid-fallback');
    el.setAttribute('aria-invalid', invalid ? 'true' : 'false');
    linkError(el, invalid);
    if (invalid && announceErr && el.dataset.error) {
      const errNode = document.getElementById(el.dataset.error);
      if (errNode) announce(errNode.textContent.trim());
    }
  };

  document.querySelectorAll('input, select, textarea').forEach((el) => {
    if (!el.hasAttribute('aria-invalid')) el.setAttribute('aria-invalid', 'false');
  });

  document.addEventListener('blur', (e) => syncAria(e.target, true), true);
  document.addEventListener('input', (e) => {
    if (e.target.hasAttribute('aria-invalid')) syncAria(e.target, false);
  });
  document.addEventListener('invalid', (e) => {
    e.target.classList.add('user-invalid-fallback');
    syncAria(e.target, false);
  }, true);
}

function bindEvents() {
  // Navigation
  document.querySelectorAll('.nav-item').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });
  document.querySelectorAll('[data-jump]').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.jump));
  });

  // Loop 1 filter & stage updates
  document.getElementById('filterLoop1Stage').addEventListener('change', renderLoop1);

  document.addEventListener('change', async (e) => {
    if (e.target.classList.contains('loop1-stage-sel')) {
      const item = state.ecosystem.loop1.find((x) => x.id === e.target.dataset.id);
      if (item) {
        item.stage = e.target.value;
        await persistEcosystem();
      }
    } else if (e.target.classList.contains('loop2-stage-sel')) {
      const item = state.ecosystem.loop2.find((x) => x.id === e.target.dataset.id);
      if (item) {
        item.stage = e.target.value;
        await persistEcosystem();
      }
    } else if (e.target.classList.contains('content-stage-sel')) {
      const item = state.ecosystem.content.find((x) => x.id === e.target.dataset.id);
      if (item) {
        item.stage = e.target.value;
        await persistEcosystem();
      }
    } else if (e.target.dataset.chkId) {
      const chk = state.ecosystem.weiYang.checklist.find((c) => c.id === e.target.dataset.chkId);
      if (chk) {
        chk.done = e.target.checked;
        await persistEcosystem();
      }
    }
  });

  // Click delegation for dynamic buttons
  document.addEventListener('click', async (e) => {
    const previewBtn = e.target.closest('.btn-tailor-preview');
    if (previewBtn) {
      openTailorPreview(previewBtn.dataset.loop, previewBtn.dataset.id);
      return;
    }
    const mdBtn = e.target.closest('.md-file-btn');
    if (mdBtn) {
      await openMdFile(mdBtn.dataset.mdPath);
      return;
    }
    const watchBtn = e.target.closest('.btn-watch-video');
    if (watchBtn) {
      const dlg = document.getElementById('videoDialog');
      const player = document.getElementById('studioVideoPlayer');
      const dl = document.getElementById('studioVideoDownload');
      document.getElementById('videoDialogTitle').textContent = watchBtn.dataset.title || 'MiniCheese 9:16 Studio Preview';
      player.src = watchBtn.dataset.src;
      dl.href = watchBtn.dataset.src;
      dlg.showModal();
      return;
    }
    const editContentBtn = e.target.closest('.btn-edit-content');
    if (editContentBtn) {
      const item = state.ecosystem.content.find((c) => c.id === editContentBtn.dataset.id);
      if (!item) return;
      document.getElementById('contentDialogTitle').textContent = 'อัปเดตข้อมูลคลิป & RSI Metrics';
      document.getElementById('cntEditId').value = item.id;
      document.getElementById('cntTitle').value = item.title;
      document.getElementById('cntHook').value = item.hook;
      document.getElementById('cntMonetization').value = item.monetization;
      document.getElementById('cntViews').value = item.views || 0;
      document.getElementById('cntRetention').value = item.retention3s || 0;
      document.getElementById('cntRevenue').value = item.revenueThb || 0;
      document.getElementById('contentDialog').showModal();
    }
  });

  document.getElementById('videoDialog')?.addEventListener('close', () => {
    const player = document.getElementById('studioVideoPlayer');
    if (player) player.pause();
  });

  // Add Loop 1 / Loop 2 company modal
  const openCompanyModal = (loopType) => {
    const form = document.getElementById('companyForm');
    form.reset();
    form.querySelectorAll('.user-invalid-fallback').forEach((el) => el.classList.remove('user-invalid-fallback'));
    document.getElementById('cmpLoopType').value = loopType;
    document.getElementById('companyDialogTitle').textContent =
      loopType === 'loop1' ? 'เพิ่มบริษัทฝึกงานไทย (Loop 1 · มิ.ย.)' : 'เพิ่มองค์กร Co-op ต่างประเทศ (Loop 2 · ส.ค.)';
    document.getElementById('cmpPrimaryPicker').value = '#0F5C78';
    document.getElementById('cmpPrimaryColor').value = '#0F5C78';
    document.getElementById('cmpSecondaryPicker').value = '#0F172A';
    document.getElementById('cmpSecondaryColor').value = '#0F172A';
    document.getElementById('companyDialog').showModal();
  };

  document.getElementById('btnAddLoop1').addEventListener('click', () => openCompanyModal('loop1'));
  document.getElementById('btnAddLoop2').addEventListener('click', () => openCompanyModal('loop2'));

  // Sync color pickers <-> hex inputs
  document.getElementById('cmpPrimaryPicker').addEventListener('input', (e) => {
    document.getElementById('cmpPrimaryColor').value = e.target.value.toUpperCase();
  });
  document.getElementById('cmpSecondaryPicker').addEventListener('input', (e) => {
    document.getElementById('cmpSecondaryColor').value = e.target.value.toUpperCase();
  });

  document.getElementById('companyForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    if (!form.checkValidity()) {
      form.querySelector(':invalid')?.focus();
      return;
    }
    const loopType = document.getElementById('cmpLoopType').value;
    const name = document.getElementById('cmpName').value.trim();
    const role = document.getElementById('cmpRole').value.trim();
    const primaryColor = document.getElementById('cmpPrimaryColor').value.trim();
    const secondaryColor = document.getElementById('cmpSecondaryColor').value.trim();
    const extraRaw = document.getElementById('cmpExtra').value.trim();
    const keywords = extraRaw.split(',').map((s) => s.trim()).filter(Boolean);

    if (loopType === 'loop1') {
      state.ecosystem.loop1.unshift({
        id: `l1-${Date.now()}`,
        company: name,
        role,
        period: 'มิ.ย. – ก.ค. (ไม่เก็บเกรด)',
        stage: 'Scout',
        primaryColor,
        secondaryColor,
        keywords,
        notes: 'เพิ่มจาก My AI Ecosystem Dashboard',
        updatedAt: new Date().toISOString().slice(0, 10)
      });
    } else {
      state.ecosystem.loop2.unshift({
        id: `l2-${Date.now()}`,
        organization: name,
        country: extraRaw || 'Overseas',
        program: 'KKUIC CWIE / CIWIE มข.',
        role,
        duration: '4 เดือน (เริ่ม ส.ค.)',
        stage: 'Scout',
        primaryColor,
        secondaryColor,
        keywords: keywords.length ? keywords : ['business', 'entrepreneurship'],
        notes: 'เพิ่มจาก My AI Ecosystem Dashboard'
      });
    }
    await persistEcosystem();
    document.getElementById('companyDialog').close();
    announce(`บันทึก ${name} เรียบร้อยแล้ว`);
  });

  // Wei yang draft save & copy
  document.getElementById('btnSaveWyDraft').addEventListener('click', async () => {
    state.ecosystem.weiYang.emailDraft = document.getElementById('wyEmailDraft').value;
    await persistEcosystem();
    announce('บันทึกร่างอีเมลหา Wei yang แล้ว');
  });

  document.getElementById('btnCopyWyDraft').addEventListener('click', async () => {
    const text = document.getElementById('wyEmailDraft').value;
    await navigator.clipboard.writeText(text);
    setSaveStatus('Copied Draft to Clipboard', true);
    announce('คัดลอกร่างอีเมลแล้ว อย่าลืมตรวจเนื้อหาก่อนกดส่งจริง');
  });

  // Content dialog
  document.getElementById('btnAddContent').addEventListener('click', () => {
    const form = document.getElementById('contentForm');
    form.reset();
    form.querySelectorAll('.user-invalid-fallback').forEach((el) => el.classList.remove('user-invalid-fallback'));
    document.getElementById('contentDialogTitle').textContent = 'เพิ่มไอเดียคลิปสั้น (9:16)';
    document.getElementById('cntEditId').value = '';
    document.getElementById('contentDialog').showModal();
  });

  document.getElementById('contentForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    if (!form.checkValidity()) {
      form.querySelector(':invalid')?.focus();
      return;
    }
    const editId = document.getElementById('cntEditId').value;
    const payload = {
      title: document.getElementById('cntTitle').value.trim(),
      hook: document.getElementById('cntHook').value.trim(),
      monetization: document.getElementById('cntMonetization').value.trim(),
      views: Number(document.getElementById('cntViews').value || 0),
      retention3s: Number(document.getElementById('cntRetention').value || 0),
      revenueThb: Number(document.getElementById('cntRevenue').value || 0)
    };
    if (editId) {
      const existing = state.ecosystem.content.find((c) => c.id === editId);
      if (existing) Object.assign(existing, payload);
    } else {
      state.ecosystem.content.unshift({
        id: `c-${Date.now()}`,
        pillar: 'AI Knowledge & Monetization',
        script: 'Hook (0-3s) -> Value 1-2-3 -> CTA',
        stage: 'Idea',
        platform: 'TikTok / Reels / Shorts',
        clicks: 0,
        ...payload
      });
    }
    await persistEcosystem();
    document.getElementById('contentDialog').close();
  });

  // Markdown editor & Prune button
  document.getElementById('mdEditorTextarea').addEventListener('input', updateMdDirtyBadge);

  document.getElementById('btnSaveMdFile').addEventListener('click', async () => {
    const content = document.getElementById('mdEditorTextarea').value;
    if (!state.serverMode) {
      const idx = state.files.findIndex((f) => f.path === state.activeMdPath);
      const updatedMeta = buildStaticFileMeta(state.activeMdPath, content);
      if (idx >= 0) state.files[idx] = updatedMeta;
      else state.files.push(updatedMeta);
      state.mdSavedContent = content;
      saveStaticSnapshot();
      updateMdDirtyBadge();
      renderMdFileList();
      renderOverview();
      setSaveStatus('Saved .md in Browser', true);
      announce(`บันทึกไฟล์ ${state.activeMdPath} ในเบราว์เซอร์แล้ว`);
      return;
    }
    setSaveStatus('Saving .md...', false);
    const res = await fetchJson('/api/memory/save', {
      method: 'POST',
      body: JSON.stringify({ path: state.activeMdPath, content })
    });
    state.mdSavedContent = content;
    state.files = res.files || state.files;
    updateMdDirtyBadge();
    renderMdFileList();
    renderOverview();
    setSaveStatus('Saved .md to Disk', true);
    announce(`บันทึกไฟล์ ${state.activeMdPath} สำเร็จ`);
  });

  const handlePruneStamp = async () => {
    if (!state.serverMode) {
      const today = new Date().toISOString().slice(0, 10);
      const f = state.files.find((x) => x.path === 'memory/learnings-pruned.md');
      if (f) {
        const next = `${f.content.trimEnd()}\n- \`${today}\`: Pruned outdated items and verified active Loop 1 / Loop 2 / Content memory via Dashboard\n`;
        Object.assign(f, buildStaticFileMeta('memory/learnings-pruned.md', next));
        saveStaticSnapshot();
      }
      if (state.activeMdPath === 'memory/learnings-pruned.md') {
        await openMdFile('memory/learnings-pruned.md');
      } else {
        renderMdFileList();
      }
      renderOverview();
      setSaveStatus('Prune Logged (Browser)', true);
      announce('บันทึกประวัติการ Prune แล้ว');
      return;
    }
    const res = await fetchJson('/api/prune-stamp', {
      method: 'POST',
      body: JSON.stringify({ note: 'Pruned outdated items and verified active Loop 1 / Loop 2 / Content memory via Dashboard' })
    });
    state.files = res.files || state.files;
    if (state.activeMdPath === 'memory/learnings-pruned.md') {
      await openMdFile('memory/learnings-pruned.md');
    } else {
      renderMdFileList();
    }
    renderOverview();
    setSaveStatus('Prune Logged', true);
    announce('บันทึกประวัติการ Prune ลง memory/learnings-pruned.md แล้ว');
  };

  document.getElementById('btnStampPrune').addEventListener('click', handlePruneStamp);
  document.getElementById('btnQuickPrune').addEventListener('click', handlePruneStamp);
  document.getElementById('btnPrintTailor').addEventListener('click', () => window.print());
}

initDialogs();
initFormAriaSync();
bindEvents();
loadState().catch((err) => {
  console.error(err);
  setSaveStatus('Server Offline', false);
});
