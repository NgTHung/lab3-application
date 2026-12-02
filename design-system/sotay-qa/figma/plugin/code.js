// Plugin chạy một lần trên file "Sổ tay SV Hỏi đáp - Hi-fi":
//   1) tạo Variables theo token và gắn vào màu, bo góc
//   2) tạo Component Set từ các ô variant ở trang Components (bản sao, giữ nguyên bảng spec)
//   3) nhân bản các màn cần thiết và nối prototype
// Chạy lại được: variable và component set đã có thì bỏ qua, frame prototype cũ được dựng lại.

const COLORS = {
  primary: '#2563EB', 'on-primary': '#FFFFFF', 'primary-hover': '#1D4ED8',
  'primary-soft': '#DBEAFE', 'on-primary-soft': '#1D4ED8',
  text: '#0F172A', 'text-muted': '#475569', 'text-subtle': '#64748B',
  border: '#E2E8F0', 'border-strong': '#CBD5E1', surface: '#FFFFFF', bg: '#F8FAFC',
  'layer-0': '#475569', 'layer-0-bg': '#F1F5F9', 'layer-1': '#6D28D9', 'layer-1-bg': '#EDE9FE',
  'layer-2': '#0F766E', 'layer-2-bg': '#CCFBF1', 'layer-3': '#BE185D', 'layer-3-bg': '#FCE7F3',
  refusal: '#92400E', 'refusal-bg': '#FFFBEB', 'refusal-border': '#FCD34D',
  danger: '#B91C1C', 'danger-bg': '#FEF2F2', 'danger-border': '#FECACA',
  success: '#15803D', 'success-bg': '#F0FDF4', overlay: '#0F172A66',
};
const NUMBERS = {
  'space-1': 4, 'space-2': 8, 'space-3': 12, 'space-4': 16, 'space-6': 24, 'space-8': 32,
  'space-12': 48, 'space-16': 64, 'radius-sm': 6, 'radius-md': 10, 'radius-lg': 16,
  'radius-full': 9999, 'content-max': 720, 'panel-width': 420, 'sidebar-width': 260, 'header-height': 56,
};
const COLLECTION = 'Sổ tay SV tokens';

// Khi nhiều token trùng mã màu, chọn theo nơi dùng.
const PREFER = {
  text: { '#FFFFFF': 'on-primary', '#1D4ED8': 'on-primary-soft', '#475569': 'text-muted' },
  fill: { '#FFFFFF': 'surface', '#1D4ED8': 'primary-hover', '#475569': 'layer-0' },
  stroke: { '#FFFFFF': 'surface', '#1D4ED8': 'primary-hover', '#475569': 'text-muted' },
};

// [nhãn trên bảng spec, tên variant trong Figma]
const SETS = {
  AppHeader: [['device=mobile', 'device=mobile, data=live'], ['device=mobile · mock', 'device=mobile, data=mock'],
    ['device=desktop', 'device=desktop, data=live'], ['device=desktop · mock', 'device=desktop, data=mock']],
  HealthBadge: [['state=ok', 'state=ok'], ['state=degraded', 'state=degraded'], ['state=offline', 'state=offline'],
    ['state=mock', 'state=mock'], ['state=ok · compact (mobile)', 'state=ok-compact']],
  StatusBanner: [['kind=not-ready (503)', 'kind=not-ready'], ['kind=offline', 'kind=offline']],
  QuestionComposer: ['empty', 'typing', 'near-limit (còn < 50 ký tự)', 'too-long', 'running', 'disabled (503)', 'offline']
    .map((v) => [`state=${v}`, `state=${v.split(' ')[0]}`]),
  SuggestedQuestions: ['default', 'hover', 'pressed', 'focus', 'disabled (503)']
    .map((v) => [`state=${v}`, `state=${v.split(' ')[0]}`]),
  AnswerCard: [['state=searching', 'state=searching'], ['state=streaming', 'state=streaming'], ['state=done', 'state=done'],
    ['state=stopped', 'state=stopped'], ['state=done · desktop 720 · meta nâng cao', 'state=done-desktop']],
  CitationChip: [['state=default', 'state=default'], ['state=hover + tooltip', 'state=hover'], ['state=active', 'state=active'],
    ['type=summary', 'state=summary'], ['state=pending (đang stream)', 'state=pending']],
  CitationList: [['count=1', 'count=1'], ['count=many', 'count=many']],
  RefusalCallout: [['default', 'state=default']],
  ErrorCallout: [['kind=502', 'kind=502'], ['kind=502 · chi tiết mở', 'kind=502-expanded'], ['kind=stream', 'kind=stream'],
    ['kind=network', 'kind=network']],
  SourcePanel: [['device=desktop · tab=sources', 'device=desktop, view=sources'], ['device=desktop · tab=pdf', 'device=desktop, view=pdf'],
    ['device=desktop · empty', 'device=desktop, view=empty'], ['device=desktop · loading', 'device=desktop, view=loading'],
    ['device=mobile · peek', 'device=mobile, view=peek']],
  SourceCard: [['cited · collapsed', 'state=cited'], ['cited · expanded', 'state=expanded'], ['not-cited (muted)', 'state=not-cited'],
    ['highlight (vừa bấm chip)', 'state=highlight'], ['layer=1 (tóm tắt)', 'state=summary']],
  LayerBadge: [['layer=0', 'layer=0'], ['layer=1', 'layer=1'], ['layer=2', 'layer=2'], ['layer=3+', 'layer=3+'],
    ['layer=1 · tooltip', 'layer=1-tooltip']],
  ScoreBar: [['0.82', 'score=0.82'], ['0.58', 'score=0.58'], ['0.21', 'score=0.21']],
  PdfViewer: [['state=loading', 'state=loading'], ['state=shown', 'state=shown'], ['device=mobile (chỉ nút mở tab mới)', 'state=mobile']],
  MetaBar: [['default (người dùng thường)', 'view=default'], ['advanced (Chế độ nâng cao bật)', 'view=advanced'],
    ['advanced · mobile (xuống dòng)', 'view=advanced-mobile']],
  FeedbackBar: [['state=idle', 'state=idle'], ['state=helpful', 'state=helpful'], ['state=not-helpful · ô góp ý', 'state=not-helpful'],
    ['state=sent', 'state=sent']],
  AdvancedOptions: [['state=collapsed', 'state=collapsed'], ['state=open', 'state=open'], ['state=open · dropdown mở', 'state=dropdown']],
  NodeTree: [['state=loading', 'state=loading'], ['state=tree', 'state=tree'], ['state=leaf (đoạn gốc, không có con)', 'state=leaf']],
  CompareView: [['device=desktop · chưa bình chọn', 'view=desktop'], ['device=mobile · 2 tab', 'view=mobile'], ['state=voted', 'view=voted']],
  HistoryList: [['state=empty', 'state=empty'], ['state=data · selected', 'state=selected'], ['device=mobile (drawer)', 'state=mobile-drawer']],
  Toast: ['success', 'warning', 'error'].map((v) => [`kind=${v}`, `kind=${v}`]),
  Button: ['primary', 'outline', 'ghost', 'danger', 'disabled', 'sm', 'focus'].map((v) => [v, `variant=${v}`]),
};

const log = [];
const warn = (m) => log.push('⚠ ' + m);

const hexToRgba = (h) => ({
  r: parseInt(h.slice(1, 3), 16) / 255, g: parseInt(h.slice(3, 5), 16) / 255,
  b: parseInt(h.slice(5, 7), 16) / 255, a: h.length > 7 ? parseInt(h.slice(7, 9), 16) / 255 : 1,
});
const toHex = (c) => '#' + [c.r, c.g, c.b].map((v) => Math.round(v * 255).toString(16).padStart(2, '0')).join('').toUpperCase();

// ---------- 1. Variables ----------
async function makeVariables() {
  let col = (await figma.variables.getLocalVariableCollectionsAsync()).find((c) => c.name === COLLECTION);
  if (!col) col = figma.variables.createVariableCollection(COLLECTION);
  const mode = col.modes[0].modeId;
  const existing = (await figma.variables.getLocalVariablesAsync()).filter((v) => v.variableCollectionId === col.id);
  const vars = {};
  let made = 0;
  const ensure = (name, css, type, value, scopes) => {
    let v = existing.find((x) => x.name === name);
    if (!v) {
      v = figma.variables.createVariable(name, col, type);
      v.setValueForMode(mode, value);
      v.scopes = scopes;
      v.setVariableCodeSyntax('WEB', `var(--${css})`);
      made++;
    }
    vars[css] = v;
  };
  for (const [k, hex] of Object.entries(COLORS)) {
    const scopes = /border/.test(k) ? ['STROKE_COLOR'] : /bg|surface|soft|overlay/.test(k)
      ? ['FRAME_FILL', 'SHAPE_FILL'] : ['FRAME_FILL', 'SHAPE_FILL', 'TEXT_FILL', 'STROKE_COLOR'];
    ensure(`color/${k}`, `color-${k}`, 'COLOR', hexToRgba(hex), scopes);
  }
  for (const [k, n] of Object.entries(NUMBERS)) {
    const [group, ...rest] = k.split('-');
    const name = group === 'space' || group === 'radius' ? `${group}/${rest.join('-')}` : `size/${k}`;
    const scopes = group === 'space' ? ['GAP'] : group === 'radius' ? ['CORNER_RADIUS'] : ['WIDTH_HEIGHT'];
    ensure(name, k, 'FLOAT', n, scopes);
  }
  log.push(`Variables: tạo mới ${made}, tổng ${Object.keys(vars).length}`);
  return vars;
}

function bindPaints(paints, use, vars) {
  let changed = 0;
  const out = paints.map((p) => {
    if (p.type !== 'SOLID' || (p.boundVariables && p.boundVariables.color)) return p;
    const hex = toHex(p.color);
    const opacity = p.opacity === undefined ? 1 : p.opacity;
    let token;
    if (opacity === 1) token = PREFER[use][hex] || Object.keys(COLORS).find((k) => COLORS[k] === hex);
    else if (hex === '#0F172A' && Math.abs(opacity - 0.4) < 0.02) token = 'overlay';
    if (!token) return p;
    changed++;
    const base = token === 'overlay' ? Object.assign({}, p, { opacity: 1 }) : p;
    return figma.variables.setBoundVariableForPaint(base, 'color', vars[`color-${token}`]);
  });
  return changed ? out : null;
}

const loadedFonts = new Set();
async function loadFonts(textNode) {
  if (!textNode.characters.length) return;
  for (const s of textNode.getStyledTextSegments(['fontName'])) {
    const key = s.fontName.family + '|' + s.fontName.style;
    if (loadedFonts.has(key)) continue;
    await figma.loadFontAsync(s.fontName);
    loadedFonts.add(key);
  }
}

async function bindPage(page, vars) {
  let paints = 0, radii = 0, failed = 0;
  const radiusVar = { 6: 'radius-sm', 10: 'radius-md', 16: 'radius-lg', 9999: 'radius-full' };
  for (const n of page.findAll(() => true)) {
    try {
      if (n.type === 'TEXT') {
        if (!n.characters.length) continue;
        await loadFonts(n);
        for (const s of n.getStyledTextSegments(['fills'])) {
          const f = bindPaints(s.fills, 'text', vars);
          if (f) { n.setRangeFills(s.start, s.end, f); paints++; }
        }
        continue;
      }
      if ('fills' in n && Array.isArray(n.fills)) {
        const f = bindPaints(n.fills, 'fill', vars);
        if (f) { n.fills = f; paints++; }
      }
      if ('strokes' in n) {
        const s = bindPaints(n.strokes, 'stroke', vars);
        if (s) { n.strokes = s; paints++; }
      }
      if ('topLeftRadius' in n) {
        for (const corner of ['topLeftRadius', 'topRightRadius', 'bottomLeftRadius', 'bottomRightRadius']) {
          const key = radiusVar[n[corner]];
          if (key) { n.setBoundVariable(corner, vars[key]); radii++; }
        }
      }
    } catch (e) { failed++; }
  }
  log.push(`Gắn biến ở "${page.name}": ${paints} màu, ${radii} góc bo${failed ? `, ${failed} lớp lỗi` : ''}`);
}

// ---------- 2. Component sets ----------
function findBoard(prefix) {
  for (const page of figma.root.children) {
    const node = page.children.find((n) => n.name.startsWith(prefix));
    if (node) return { page, node };
  }
  return null;
}

async function makeComponents() {
  const board = findBoard('02 Components');
  if (!board) return warn('Không tìm thấy khung "02 Components"');
  const { page, node } = board;
  const texts = node.findAllWithCriteria({ types: ['TEXT'] });
  const family = (t) => (t.fontName === figma.mixed ? '' : t.fontName.family);
  const names = Object.keys(SETS);
  const headingAt = {};
  let from = 0;
  for (const name of names) {
    const i = texts.findIndex((t, j) => j >= from && family(t) === 'Be Vietnam Pro' && t.characters.trim().split(/[\s(]/)[0] === name);
    if (i < 0) { warn(`Không thấy tiêu đề ${name}`); continue; }
    headingAt[name] = i;
    from = i + 1;
  }

  const x = node.x + node.width + 200;
  let y = node.y, sets = 0, variants = 0;
  for (const name of names) {
    if (headingAt[name] === undefined) continue;
    const old = page.children.find((n) => n.type === 'COMPONENT_SET' && n.name === name);
    if (old) { y = Math.max(y, old.y + old.height + 80); continue; }
    const next = names.slice(names.indexOf(name) + 1).find((n) => headingAt[n] !== undefined);
    const section = texts.slice(headingAt[name] + 1, next ? headingAt[next] : texts.length);
    const labels = SETS[name].map(([l]) => l);
    const comps = [];
    let pointer = 0;
    for (const [label, props] of SETS[name]) {
      const i = section.findIndex((t, j) => j >= pointer && family(t) === 'JetBrains Mono' && t.characters.trim() === label);
      if (i < 0) { warn(`${name}: không thấy nhãn "${label}"`); continue; }
      pointer = i + 1;
      let branch = section[i];
      while (branch.parent !== node && branch.parent.children.length === 1) branch = branch.parent;
      const cell = branch.parent;
      const content = cell.children.filter((c) => c !== branch && c.visible);
      const strayLabel = content.some((c) => 'findAllWithCriteria' in c &&
        c.findAllWithCriteria({ types: ['TEXT'] }).some((t) => family(t) === 'JetBrains Mono' &&
          t.characters.trim() !== label && labels.includes(t.characters.trim())));
      if (!content.length || strayLabel) { warn(`${name}: ô "${label}" không tách được`); continue; }
      const minX = Math.min(...content.map((c) => c.x));
      const minY = Math.min(...content.map((c) => c.y));
      const comp = figma.createComponent();
      page.appendChild(comp);
      comp.name = props;
      comp.fills = [];
      comp.clipsContent = false;
      comp.resize(Math.max(1, Math.max(...content.map((c) => c.x + c.width)) - minX),
        Math.max(1, Math.max(...content.map((c) => c.y + c.height)) - minY));
      for (const c of content) {
        const copy = c.clone();
        comp.appendChild(copy);
        copy.x = c.x - minX;
        copy.y = c.y - minY;
      }
      comps.push(comp);
    }
    if (!comps.length) continue;
    const set = figma.combineAsVariants(comps, page);
    set.name = name;
    let cy = 24, width = 0;
    for (const c of comps) { c.x = 24; c.y = cy; cy += c.height + 24; width = Math.max(width, c.width); }
    set.resizeWithoutConstraints(width + 48, cy);
    set.x = x;
    set.y = y;
    y += set.height + 80;
    sets++;
    variants += comps.length;
  }
  log.push(`Component Set: ${sets} bộ, ${variants} variant`);
}

// ---------- 3. Prototype ----------
const DISSOLVE = (s) => ({ type: 'DISSOLVE', easing: { type: 'EASE_OUT' }, duration: s });
const SHEET = { type: 'MOVE_IN', direction: 'TOP', matchLayers: false, easing: { type: 'EASE_OUT' }, duration: 0.25 };
const go = (dest, transition) => ({ type: 'NODE', destinationId: dest.id, navigation: 'NAVIGATE', transition, preserveScrollPosition: false });
const click = { type: 'ON_CLICK' };
const after = (s) => ({ type: 'AFTER_TIMEOUT', timeout: s });

async function react(node, trigger, action, what) {
  if (!node) { warn(`Prototype: không thấy "${what}"`); return false; }
  try {
    await node.setReactionsAsync([{ trigger, actions: [action] }]);
    return true;
  } catch (e) { warn(`Prototype "${what}": ${e.message}`); }
}

// Phần tử bấm được = khung bọc dòng chữ (nút, thẻ, tab).
function target(frame, match) {
  if (!frame) return null;
  const t = frame.findAllWithCriteria({ types: ['TEXT'] }).find((n) =>
    typeof match === 'string' ? n.characters.trim() === match : match.test(n.characters.trim()));
  if (!t) return null;
  return t.parent === frame ? t : t.parent;
}

async function makePrototype() {
  const board = findBoard('03 Screens');
  if (!board) return warn('Không tìm thấy khung "03 Screens"');
  const page = board.page;
  for (const n of [...page.children]) if (n.getPluginData('sotay') === 'proto') n.remove();
  const boards = page.children.slice();
  const top = Math.max(...boards.map((n) => n.y + n.height)) + 400;

  const place = (name, x, y, suffix) => {
    for (const b of boards) {
      if (!('findAllWithCriteria' in b)) continue;
      const label = b.findAllWithCriteria({ types: ['TEXT'] }).find((t) => t.characters.trim() === name);
      if (!label) continue;
      let wrap = label.parent;
      const isDevice = (c) => c.type === 'FRAME' && (Math.abs(c.width - 375) < 2 || Math.abs(c.width - 1440) < 2) && c.height > 400;
      while (wrap !== b && !wrap.children.some(isDevice)) wrap = wrap.parent;
      const device = wrap.children.find(isDevice);
      if (!device) break;
      const copy = device.clone();
      page.appendChild(copy);
      copy.name = name + (suffix || '');
      copy.x = x;
      copy.y = y;
      copy.clipsContent = true;
      copy.setPluginData('sotay', 'proto');
      return copy;
    }
    warn(`Prototype: không thấy màn "${name}"`);
    return null;
  };
  const row = (names, y, step, suffix) => names.map((n, i) => place(n, i * step, y, suffix));

  const a = row(['HoiDap / S1-Trong / 375', 'HoiDap / S4-DangTim / 375', 'HoiDap / S5-DangViet / 375',
    'HoiDap / S6-HoanTat / 375', 'NguonSheet / Tab-Nguon-ChipDuocBam / 375', 'NguonSheet / Tab-PDF / 375'], top, 475);
  const mobileH = Math.max(812, ...a.filter(Boolean).map((n) => n.height));
  const b = row(['HoiDap / S1-Trong / 375', 'HoiDap / S2-DangGo / 375', 'HoiDap / S4-DangTim / 375',
    'HoiDap / S7-TuChoi / 375'], top + mobileH + 200, 475, ' (B)');
  const d = row(['HoiDap / S1-Trong / 1440', 'HoiDap / S4-DangTim / 1440', 'HoiDap / S5-DangViet / 1440',
    'HoiDap / S6-HoanTat / 1440', 'NguonPanel / Tab-PDF / 1440', 'CayNguon / Modal / 1440'], top + 2 * (mobileH + 200), 1560);

  let n = 0;
  const link = async (node, trigger, action, what) => { if (await react(node, trigger, action, what)) n++; };
  // Thẻ gợi ý nhập vào có thể gộp nhãn chủ đề và câu hỏi thành một lớp chữ; loại ô nhập "Ví dụ: …".
  const Q = /^(?!Ví dụ)[\s\S]*Điều kiện để được hoãn thi là gì\?$/;

  if (a.every(Boolean)) {
    await link(target(a[0], Q), click, go(a[1], null), 'A1 câu gợi ý');
    await link(a[1], after(0.8), go(a[2], DISSOLVE(0.15)), 'A2');
    await link(a[2], after(1.2), go(a[3], DISSOLVE(0.15)), 'A3');
    // Chip [n] đã gộp vào đoạn chữ, nên cả đoạn trả lời và dòng nguồn [1] đều mở ngăn Nguồn.
    const para = a[3].findAllWithCriteria({ types: ['TEXT'] }).find((t) => t.name === 'Đoạn trả lời (có trích dẫn)');
    await link(para, click, go(a[4], SHEET), 'A4 đoạn trả lời');
    await link(target(a[3], /^Quy chế Đào tạo › Điều 12/), click, go(a[4], SHEET), 'A4 nguồn [1]');
    await link(target(a[4], 'Trang PDF'), click, go(a[5], null), 'A5 tab Trang PDF');
    await link(target(a[5], 'Mở trang 61 trong tab mới'), click,
      { type: 'URL', url: 'http://localhost:8000/static/sotay.pdf#page=62' }, 'A6 mở PDF');
  }
  if (b.every(Boolean)) {
    await link(target(b[0], /^Ví dụ:/), click, go(b[1], null), 'B1 ô hỏi');
    await link(target(b[1], /^Hỏi$/), click, go(b[2], null), 'B2 nút Hỏi');
    await link(b[2], after(0.8), go(b[3], DISSOLVE(0.15)), 'B3');
    await link(target(b[3], 'Hỏi cách khác'), click, go(b[0], DISSOLVE(0.15)), 'B4 Hỏi cách khác');
  }
  if (d.every(Boolean)) {
    await link(target(d[0], Q), click, go(d[1], null), 'D1 câu gợi ý');
    await link(d[1], after(0.8), go(d[2], DISSOLVE(0.15)), 'D2');
    await link(d[2], after(1.2), go(d[3], DISSOLVE(0.15)), 'D3');
    await link(target(d[3], 'Trang PDF'), click, go(d[4], null), 'D4 tab Trang PDF');
    await link(target(d[4], /^Nguồn đã dùng/), click, go(d[5], DISSOLVE(0.25)), 'D5 tab Nguồn đã dùng');
    const closes = d[5].findAll((x) => x.name === 'Button - Đóng');
    await link(closes[closes.length - 1], click, go(d[3], DISSOLVE(0.15)), 'D6 nút X');
    await link(d[5], { type: 'ON_KEY_DOWN', device: 'KEYBOARD', keyCodes: [27] }, go(d[3], DISSOLVE(0.15)), 'D6 phím Esc');
  }
  const starts = [[a[0], 'Luồng A · Hỏi, xem nguồn, mở PDF'], [b[0], 'Luồng B · Câu bị từ chối'], [d[0], 'Luồng A · desktop']]
    .filter(([f]) => f).map(([f, name]) => ({ nodeId: f.id, name }));
  page.flowStartingPoints = starts;
  log.push(`Prototype: ${n} liên kết, ${starts.length} điểm bắt đầu`);
}

async function main() {
  await figma.loadAllPagesAsync();
  const steps = [
    ['Variables', async () => {
      const vars = await makeVariables();
      for (const page of figma.root.children) await bindPage(page, vars);
    }],
    ['Component Set', makeComponents],
    ['Prototype', makePrototype],
  ];
  for (const [name, run] of steps) {
    figma.notify(`Đang làm: ${name}…`);
    try { await run(); } catch (e) { warn(`${name} dừng giữa chừng: ${e.message}`); }
  }
  const report = log.join('\n');
  console.log(report);
  figma.showUI(`<textarea style="width:100%;height:380px;font:12px monospace" readonly>${
    report.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</textarea>`, { width: 520, height: 400, title: 'Kết quả' });
}

main();
