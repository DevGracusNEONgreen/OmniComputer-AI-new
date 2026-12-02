/* OmniComputer AI — panel kontrolny (vanilla JS, bez build stepu). */
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const state = {
    token: localStorage.getItem('omni_token') || '',
    ws: null,
    connected: false,
    screenWidth: 1920,
    screenHeight: 1080,
    currentApproval: null,
    moveMode: false,
    activeTab: 'screen',
  };

  async function api(path, options = {}) {
    const response = await fetch('/api' + path, {
      method: options.method || 'GET',
      headers: {
        'X-API-Key': state.token,
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      },
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    let data;
    try { data = await response.json(); } catch { data = { detail: response.statusText }; }
    if (!response.ok) {
      const detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      throw new Error(detail || `HTTP ${response.status}`);
    }
    return data;
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[c]);
  }

  function time(ts) {
    if (!ts) return '';
    const d = new Date(ts);
    return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('pl-PL');
  }

  /* ---------- logowanie ---------- */
  async function login() {
    const token = $('token-input').value.trim();
    if (!token) { $('login-error').textContent = 'Wpisz token API.'; return; }
    state.token = token;
    try {
      const health = await api('/health');
      localStorage.setItem('omni_token', token);
      $('login').classList.add('hidden');
      $('app').classList.remove('hidden');
      $('token-display').value = token;
      consoleLine(`Połączono z OmniComputer AI (${health.binding}), token zweryfikowany.`, 'ok');
      await Promise.all([refreshStatus(), refreshScreen(), refreshTasks(), refreshAudit(), refreshPermissions(), refreshSystem(), refreshFiles(), refreshMemory()]);
      connectWebSocket();
      startPolling();
    } catch (err) {
      $('login-error').textContent = 'Błąd połączenia: ' + err.message;
    }
  }

  /* ---------- WebSocket ---------- */
  function connectWebSocket() {
    if (state.ws) state.ws.close();
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${location.host}/ws?token=${encodeURIComponent(state.token)}`);
    state.ws = ws;
    ws.onopen = () => {
      state.connected = true;
      $('pill-connection').textContent = '● Połączono WS';
      $('pill-connection').className = 'pill on';
    };
    ws.onclose = () => {
      state.connected = false;
      $('pill-connection').textContent = '○ WS rozłączony';
      $('pill-connection').className = 'pill';
      setTimeout(() => { if (!document.hidden) connectWebSocket(); }, 3000);
    };
    ws.onerror = () => consoleLine('Błąd WebSocket.', 'error');
    ws.onmessage = (event) => {
      let msg;
      try { msg = JSON.parse(event.data); } catch { return; }
      handleEvent(msg);
    };
  }

  function handleEvent(event) {
    const data = event.data || {};
    if (event.type === 'connected' || event.type === 'pong') return;
    let line = `[${time(event.timestamp)}] ${event.type}`;
    if (data.action) line += ` · ${typeof data.action === 'string' ? data.action : data.action.type || ''}`;
    if (data.goal) line += ` · ${data.goal}`;
    if (data.error) line += ` · BŁĄD: ${data.error}`;
    consoleLine(line, data.error ? 'error' : 'info');

    if (event.type === 'approval_requested') {
      state.currentApproval = data;
      $('approval-text').textContent = `${data.description} (${data.action}, ryzyko: ${data.risk})`;
      $('approval-banner').classList.remove('hidden');
      refreshPermissions();
    }
    if (event.type === 'approval_resolved') {
      state.currentApproval = null;
      $('approval-banner').classList.add('hidden');
      refreshPermissions();
    }
    if (event.type.startsWith('task_') || event.type.startsWith('step_')) {
      refreshTasks();
      if (event.type === 'task_completed' || event.type === 'task_finished') {
        const msg = document.createElement('div');
        msg.className = 'msg assistant';
        msg.innerHTML = `✔ Zadanie <b>${escapeHtml(data.id)}</b>: ${escapeHtml(data.status)}${data.error ? ' — ' + escapeHtml(data.error) : ''}`;
        $('chat-messages').appendChild(msg);
        $('chat-messages').scrollTop = $('chat-messages').scrollHeight;
        refreshAudit();
      }
    }
    if (event.type === 'agent_state_changed' || event.type === 'emergency_stop' || event.type === 'agent_resumed' || event.type === 'agent_stopped') {
      refreshStatus();
      refreshPermissions();
    }
  }

  function consoleLine(text, kind = 'info') {
    const el = $('console');
    const prefix = kind === 'error' ? '✖ ' : kind === 'ok' ? '✔ ' : '› ';
    el.textContent += `${prefix}${text}\n`;
    el.scrollTop = el.scrollHeight;
    if (el.textContent.length > 100000) el.textContent = el.textContent.slice(-50000);
  }

  /* ---------- odświeżanie danych ---------- */
  async function refreshStatus() {
    try {
      const status = await api('/status');
      const a = status.agent || {};
      setPill('pill-agent', a.agent_running, a.agent_running ? '● Agent działa' : '○ Agent zatrzymany');
      setPill('pill-input', a.input_enabled, a.input_enabled ? '● Mysz/Klawiatura ON' : '○ Mysz/Klawiatura OFF');
      $('pill-emergency').classList.toggle('hidden', !a.emergency_stop);
      $('perm-input').checked = !!a.input_enabled;
      $('perm-browser').checked = !!a.browser_enabled;
      $('perm-agent').checked = !!a.agent_running;
      const monitors = (status.computer?.screen?.monitors || []).filter((m) => m.width);
      if (monitors.length) { state.screenWidth = monitors[0].width; state.screenHeight = monitors[0].height; }
    } catch (err) { consoleLine('Status: ' + err.message, 'error'); }
  }

  function setPill(id, on, text) {
    const el = $(id);
    el.textContent = text;
    el.className = 'pill ' + (on ? 'on' : '');
  }

  async function refreshScreen() {
    try {
      const shot = await api('/computer/screenshot', {
        method: 'POST',
        body: { scale: 0.6, fmt: 'JPEG', quality: 72, save: false, audit_log: false },
      });
      $('screen-image').src = `data:${shot.mime};base64,${shot.image}`;
      $('screen-placeholder').classList.add('hidden');
      $('screen-meta').textContent = `${shot.width}×${shot.height} · ${shot.elapsed_ms} ms · lokalnie`;
    } catch (err) { consoleLine('Screenshot: ' + err.message, 'error'); }
  }

  async function refreshTasks() {
    try {
      const tasks = await api('/agent/tasks?limit=30');
      const box = $('task-list');
      if (!tasks.length) { box.innerHTML = '<p class="muted">Brak zadań.</p>'; return; }
      box.innerHTML = tasks.map((t) => `
        <div class="task-item">
          <div class="goal">${escapeHtml(t.goal)}</div>
          <div class="meta"><span class="status ${escapeHtml(t.status)}">${escapeHtml(t.status)}</span>
          <span>${t.current_step}/${t.total_steps} · ${time(t.created_at * 1000)}</span></div>
          ${t.error ? `<div class="small" style="color:#fca5a5">${escapeHtml(t.error)}</div>` : ''}
        </div>`).join('');
    } catch (err) { consoleLine('Zadania: ' + err.message, 'error'); }
  }

  async function refreshAudit() {
    try {
      const entries = await api('/security/audit?limit=60');
      const box = $('activity-list');
      if (!entries.length) { box.innerHTML = '<p class="muted">Brak wpisów.</p>'; return; }
      box.innerHTML = entries.map((e) => `
        <div class="activity-item ${e.status === 'error' ? 'error' : ''}">
          <span class="t">${time(e.timestamp)}</span> <span class="a">${escapeHtml(e.action)}</span>
          <div class="small muted">${escapeHtml(e.category)} · ${escapeHtml(e.status)} · ${escapeHtml(e.actor || '')}</div>
        </div>`).join('');
    } catch (err) { consoleLine('Audit: ' + err.message, 'error'); }
  }

  async function refreshPermissions() {
    try {
      const p = await api('/security/permissions');
      $('allowlist').innerHTML = Object.keys(p.allowlist || {}).map((n) => `<span class="allowlist-chip">${escapeHtml(n)}</span>`).join('');
      const pending = p.pending_approvals || [];
      $('pending-list').innerHTML = pending.length
        ? pending.map((a) => `<div class="task-item">${escapeHtml(a.description)}<div class="small muted">${escapeHtml(a.id)} · ${escapeHtml(a.risk)}</div></div>`).join('')
        : '<p class="muted">Brak oczekujących.</p>';
    } catch (err) { consoleLine('Uprawnienia: ' + err.message, 'error'); }
  }

  async function refreshSystem() {
    try {
      const info = await api('/system');
      const ram = info.ram || {};
      const rows = [
        ['System', info.os], ['Procesor', info.processor || '—'],
        ['CPU / RAM', `${info.cpu_count} rdzeni / ${ram.total_gb ?? '?'} GB`],
        ['Python', info.python], ['OCR backendy', (info.ocr_backend || []).join(', ') || 'brak'],
        ['Workspace', info.workspace],
      ];
      $('system-info').innerHTML = rows.map(([k, v]) => `<span class="k">${k}</span><span>${escapeHtml(v)}</span>`).join('');
      $('chat-mode').textContent = (info.ocr_backend || []).length ? 'planner + lokalne OCR' : 'planner lokalny';
    } catch (err) { consoleLine('System: ' + err.message, 'error'); }
  }

  async function refreshFiles() {
    try {
      const items = await api('/files?path=' + encodeURIComponent($('file-path').value || '.'));
      $('file-list').innerHTML = items.map((f) => `<div class="file-item" data-path="${escapeHtml(f.path)}" data-type="${escapeHtml(f.type)}">
        <span>${f.type === 'directory' ? '📁' : '📄'} ${escapeHtml(f.name)}</span><span class="muted">${f.size}</span></div>`).join('');
      $('file-list').querySelectorAll('.file-item').forEach((el) => {
        el.onclick = async () => {
          if (el.dataset.type !== 'file') { $('file-path').value = el.dataset.path; refreshFiles(); return; }
          try {
            const file = await api('/files/read?path=' + encodeURIComponent(el.dataset.path));
            $('file-view').textContent = file.content.slice(0, 20000);
          } catch (err) { $('file-view').textContent = 'Błąd: ' + err.message; }
        };
      });
    } catch (err) { $('file-list').innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`; }
  }

  async function refreshMemory() {
    try {
      const items = await api('/memory?limit=30');
      $('memory-list').innerHTML = items.length
        ? items.map((m) => `<div class="task-item"><div class="goal">${escapeHtml(m.goal)}</div>
            <div class="meta"><span class="status ${escapeHtml(m.status)}">${escapeHtml(m.status)}</span><span>${time(m.timestamp)}</span></div></div>`).join('')
        : '<p class="muted">Pamięć jest pusta.</p>';
    } catch (err) { consoleLine('Pamięć: ' + err.message, 'error'); }
  }

  /* ---------- akcje ---------- */
  async function sendChat(message) {
    if (!message.trim()) return;
    const box = $('chat-messages');
    const user = document.createElement('div');
    user.className = 'msg user'; user.textContent = message;
    box.appendChild(user);
    try {
      const reply = await api('/agent/chat', { method: 'POST', body: { message } });
      const assistant = document.createElement('div');
      assistant.className = 'msg assistant'; assistant.textContent = reply.reply;
      box.appendChild(assistant);
      if (reply.task) await refreshTasks();
    } catch (err) {
      const fail = document.createElement('div');
      fail.className = 'msg error'; fail.textContent = 'Błąd: ' + err.message;
      box.appendChild(fail);
    }
    box.scrollTop = box.scrollHeight;
  }

  async function togglePermission(endpoint, enabled) {
    try {
      await api(endpoint, { method: 'POST', body: { enabled } });
      await refreshStatus(); await refreshPermissions();
      consoleLine(`Uprawnienie ${endpoint} = ${enabled}`, 'ok');
    } catch (err) { consoleLine(err.message, 'error'); }
  }

  async function resolveApproval(approved) {
    if (!state.currentApproval) return;
    try {
      await api(`/security/approvals/${state.currentApproval.id}`, { method: 'POST', body: { approved } });
      consoleLine(`Zatwierdzenie ${state.currentApproval.id}: ${approved ? 'zaakceptowane' : 'odrzucone'}`, 'ok');
      state.currentApproval = null;
      $('approval-banner').classList.add('hidden');
      await refreshPermissions();
    } catch (err) { consoleLine(err.message, 'error'); }
  }

  function confirmAction(title, message) {
    return new Promise((resolve) => {
      $('modal-title').textContent = title;
      $('modal-message').textContent = message;
      $('modal').classList.remove('hidden');
      const finish = (value) => { $('modal').classList.add('hidden'); resolve(value); };
      $('modal-ok').onclick = () => finish(true);
      $('modal-cancel').onclick = () => finish(false);
    });
  }

  async function onScreenClick(event) {
    const rect = $('screen-image').getBoundingClientRect();
    const x = Math.round((event.clientX - rect.left) / rect.width * state.screenWidth);
    const y = Math.round((event.clientY - rect.top) / rect.height * state.screenHeight);
    const action = state.moveMode ? 'move' : 'click';
    if (!state.moveMode && $('click-confirm').checked) {
      const ok = await confirmAction('Kliknięcie myszką', `Kliknąć w punkt (${x}, ${y}) na ekranie?`);
      if (!ok) return;
    }
    try {
      const result = await api('/computer/mouse', { method: 'POST', body: { action, x, y } });
      consoleLine(`Mysz ${action} → (${x}, ${y})`, 'ok');
      state.moveMode = false;
      $('btn-move').textContent = '➕ Przesuń mysz';
      if (action === 'click') setTimeout(refreshScreen, 350);
    } catch (err) { consoleLine('Mysz: ' + err.message, 'error'); }
  }

  function startPolling() {
    setInterval(() => { if (!document.hidden) refreshStatus(); }, 5000);
    setInterval(() => { if (!document.hidden) refreshTasks(); }, 3000);
    setInterval(() => { if (!document.hidden) refreshAudit(); }, 6000);
    setInterval(() => {
      if (!document.hidden && state.activeTab === 'screen' && $('modal').classList.contains('hidden')) refreshScreen();
    }, 4000);
  }

  /* ---------- wiązanie zdarzeń ---------- */
  function bind() {
    $('login-btn').onclick = login;
    $('token-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') login(); });

    $('chat-send').onclick = () => { const v = $('chat-input').value; $('chat-input').value = ''; sendChat(v); };
    $('chat-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('chat-send').click(); });

    $('btn-start').onclick = async () => {
      try { await api('/agent/start', { method: 'POST' }); consoleLine('Agent uruchomiony.', 'ok'); await refreshStatus(); }
      catch (err) { consoleLine(err.message, 'error'); }
    };
    $('btn-stop').onclick = async () => {
      const ok = await confirmAction('Stop Agent', 'Zatrzymać agenta (Emergency Stop)? Wszystkie akcje zostaną zablokowane.');
      if (!ok) return;
      try { await api('/agent/stop', { method: 'POST' }); consoleLine('Agent zatrzymany.', 'ok'); await refreshStatus(); }
      catch (err) { consoleLine(err.message, 'error'); }
    };
    $('btn-emergency').onclick = async () => {
      try { await api('/agent/emergency-stop', { method: 'POST' }); consoleLine('🛑 EMERGENCY STOP', 'error'); await refreshStatus(); }
      catch (err) { consoleLine(err.message, 'error'); }
    };

    document.querySelectorAll('.tab').forEach((tab) => {
      tab.onclick = () => {
        document.querySelectorAll('.tab').forEach((t) => t.classList.remove('active'));
        document.querySelectorAll('.tab-content').forEach((c) => c.classList.remove('active'));
        tab.classList.add('active');
        $('tab-' + tab.dataset.tab).classList.add('active');
        state.activeTab = tab.dataset.tab;
        if (state.activeTab === 'files') refreshFiles();
        if (state.activeTab === 'memory') refreshMemory();
        if (state.activeTab === 'settings') refreshSystem();
        if (state.activeTab === 'permissions') refreshPermissions();
      };
    });

    $('btn-refresh-screen').onclick = refreshScreen;
    $('btn-read-screen').onclick = async () => {
      try {
        const result = await api('/vision/text', { method: 'POST', body: {} });
        if (result.available) {
          $('screen-readout-text').textContent = `[${result.engine}] ${result.language}\n\n${result.text || '(brak rozpoznanego tekstu)'}`;
        } else {
          $('screen-readout-text').textContent = `OCR niedostępny: ${result.error}\n\nWykryte obszary tekstu: ${JSON.stringify(result.visual_regions || [], null, 1)}`;
        }
        consoleLine('OCR ekranu zakończone.', 'ok');
      } catch (err) { $('screen-readout-text').textContent = 'Błąd: ' + err.message; }
    };
    $('clear-readout').onclick = () => { $('screen-readout-text').textContent = 'Brak danych.'; };
    $('screen-image').onclick = onScreenClick;
    $('btn-move').onclick = () => {
      state.moveMode = !state.moveMode;
      $('btn-move').textContent = state.moveMode ? '➡️ Kliknij ekran, aby przesunąć' : '➕ Przesuń mysz';
    };

    $('approval-approve').onclick = () => resolveApproval(true);
    $('approval-reject').onclick = () => resolveApproval(false);

    $('perm-input').onchange = (e) => {
      if (!e.target.checked) { togglePermission('/security/input', false); return; }
      e.target.checked = false;
      confirmAction('Aktywacja sterowania', 'Włączyć mysz i klawiaturę? Agent będzie mógł nimi sterować.').then((ok) => {
        if (ok) togglePermission('/security/input', true);
      });
    };
    $('perm-browser').onchange = (e) => togglePermission('/security/browser', e.target.checked);
    $('perm-agent').onchange = (e) => togglePermission(e.target.checked ? '/agent/start' : '/agent/stop', e.target.checked);

    $('tasks-refresh').onclick = refreshTasks;
    $('audit-refresh').onclick = refreshAudit;
    $('console-refresh').onclick = async () => {
      try { const logs = await api('/logs?limit=80'); $('console').textContent = logs.lines.join('\n') + '\n'; }
      catch (err) { consoleLine(err.message, 'error'); }
    };
    $('console-clear').onclick = () => { $('console').textContent = ''; };
    $('verify-audit').onclick = async () => {
      try { const r = await api('/security/audit/verify'); $('audit-verify-result').textContent = r.valid ? `✔ ${r.entries} wpisów, łańcuch poprawny` : '✖ Wykryto modyfikację dziennika!'; }
      catch (err) { $('audit-verify-result').textContent = err.message; }
    };

    $('file-refresh').onclick = refreshFiles;
    $('file-path').addEventListener('keydown', (e) => { if (e.key === 'Enter') refreshFiles(); });
    $('file-new').onclick = async () => {
      const path = prompt('Nazwa nowego folderu (w workspace):');
      if (!path) return;
      try { await api('/files/mkdir', { method: 'POST', body: { path } }); await refreshFiles(); }
      catch (err) { consoleLine(err.message, 'error'); }
    };
    $('write-save').onclick = async () => {
      const path = $('write-path').value.trim(), content = $('write-content').value;
      if (!path) return;
      const ok = await confirmAction('Zapis pliku', `Zapisać plik workspace/${path}?`);
      if (!ok) return;
      try {
        const result = await api('/files/write', { method: 'POST', body: { path, content, overwrite: true, confirm: true } });
        $('file-view').textContent = `Zapisano ${result.path} (${result.bytes} B)`;
        consoleLine(`Zapisano plik ${result.path}`, 'ok');
        await refreshFiles(); await refreshAudit();
      } catch (err) { $('file-view').textContent = 'Błąd: ' + err.message; }
    };

    $('memory-refresh').onclick = refreshMemory;
    $('token-copy').onclick = async () => { try { await navigator.clipboard.writeText(state.token); consoleLine('Token skopiowany do schowka.', 'ok'); } catch { consoleLine('Nie udało się skopiować tokenu.', 'error'); } };
    $('token-toggle').onclick = () => { const el = $('token-display'); el.type = el.type === 'password' ? 'text' : 'password'; };

    document.querySelectorAll('.btn.quick').forEach((btn) => {
      btn.onclick = async () => {
        const cmd = btn.dataset.quick;
        if (cmd === 'przeczytaj ekran') { await api('/vision/text', { method: 'POST', body: {} }).then((r) => { $('screen-readout-text').textContent = r.available ? r.text : r.error; }); return; }
        await sendChat(cmd);
      };
    });
  }

  bind();
  if (state.token) $('token-input').value = state.token;
})();
