// =============================================================================
// TechToYou Admin — Quản lý hệ thống & CSDL (yêu cầu đăng nhập nhân viên)
// =============================================================================

// Immediately remove any sensitive data stored by older versions in localStorage
(function scrubLegacySensitiveLocalStorage() {
  try {
    localStorage.removeItem('techcore_staff_accounts');
    localStorage.removeItem('techtoyou_accounts');
    const raw = localStorage.getItem('techcore_web_bridge_v1');
    if (raw) {
      const br = JSON.parse(raw);
      if (br && typeof br === 'object') {
        const sensitiveKeys = [
          'customers', 'staff', 'staffRoles', 'orders', 'webOrders',
          'suppliers', 'transfers', 'purchaseOrders', 'serials',
          'warranties', 'orderBuildPhotos', 'rbacPerms', 'activeRole'
        ];
        let changed = false;
        sensitiveKeys.forEach(k => {
          if (k in br) { delete br[k]; changed = true; }
        });
        if (changed) localStorage.setItem('techcore_web_bridge_v1', JSON.stringify(br));
      }
    }
  } catch (_) {}
})();

const ADMIN_TOKEN_KEY = 'techtoyou_admin_token_v1';

const BRANCHES = [
  { id: 'HCM01', code: 'CN-HCM01', name: 'Quận 1, TP.HCM', address: '128 Nguyễn Thị Minh Khai, Q.1, TP.HCM', manager: '', staffCount: 0, target: 4200, status: 'Hoạt động' },
  { id: 'HN01',  code: 'CN-HN01',  name: 'Cầu Giấy, Hà Nội', address: '215 Xuân Thủy, Cầu Giấy, Hà Nội', manager: '', staffCount: 0, target: 3600, status: 'Hoạt động' }
];

const STAFF = [];
const CUSTOMERS = [];
const SUPPLIERS = [];
const PRODUCTS = [];
const INVENTORY = {};
const PURCHASE_ORDERS = [];
const ORDERS = [];
const SERIALS = [];
const TRANSFERS = [];
const WARRANTIES = [];

const REVENUE_SERIES = {
  ALL:   [600, 720, 685, 840, 790, 1000, 1135],
  HCM01: [340, 410, 390, 480, 450, 560, 640],
  HN01:  [260, 310, 295, 360, 340, 440, 495]
};
const DAYS_LABELS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const SEED_ORDER_IDS = new Set(['DH-2611-084', 'DH-2611-083', 'DH-2611-082', 'DH-2611-081', 'DH-2611-080']);

function getLiveRevenueSeries(branchId) {
  const base = [...(REVENUE_SERIES[branchId] || REVENUE_SERIES.ALL)];
  const scoped = branchId === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === branchId);
  let deltaVnd = 0;
  scoped.forEach(o => {
    const isSeed = SEED_ORDER_IDS.has(o.id);
    if (!isSeed && o.status !== 'Đã hủy') deltaVnd += orderTotal(o);
    if (isSeed && o.status === 'Đã hủy') deltaVnd -= orderTotal(o);
  });
  base[6] = Math.max(0, base[6] + Math.round(deltaVnd / 1000000));
  return { series: base, totalTr: base.reduce((a, b) => a + b, 0), deltaVnd };
}

const CATEGORY_REVENUE = [
  { label: 'PC Gaming & Build PC', amount: 1320000000, pct: 46, color: 'var(--brand-crimson)' },
  { label: 'Laptop Gaming & Văn phòng', amount: 795000000, pct: 28, color: 'var(--brand-navy)' },
  { label: 'VGA & Linh kiện rời', amount: 485500000, pct: 17, color: 'var(--tertiary)' },
  { label: 'Màn hình & Gaming Gear', amount: 240000000, pct: 9, color: 'var(--success)' }
];

const ROLE_LABELS = {
  admin: 'Quản trị viên',
  sales: 'Nhân viên bán hàng',
  tech: 'Kỹ thuật viên PC'
};

const RBAC_PERMS = [
  { id: 'overview', tab: 'overview', title: 'Xem báo cáo doanh thu & thống kê', desc: 'Truy cập KPI doanh thu, biểu đồ và chỉ số tài chính', admin: true, sales: false, tech: false },
  { id: 'inventory', tab: 'inventory', title: 'Quản lý CSDL sản phẩm & tồn kho', desc: 'Xem tồn kho linh kiện, cập nhật giá và thêm SKU mới', admin: true, sales: true, tech: true },
  { id: 'orders', tab: 'orders', title: 'Xác nhận & Tạo đơn hàng tại quầy', desc: 'Duyệt đơn đặt hàng online và lập hóa đơn POS trực tiếp', admin: true, sales: true, tech: false },
  { id: 'pc-templates', tab: 'pc-templates', title: 'Dựng & Đăng cấu hình PC mẫu', desc: 'Lắp sẵn bộ PC mẫu và xuất bản lên Trang chủ bán hàng', admin: true, sales: false, tech: true },
  { id: 'partners', tab: 'partners', title: 'Quản lý Khách hàng & Nhà cung cấp', desc: 'Tra cứu khách hàng, tạo phiếu nhập kho từ NCC', admin: true, sales: true, tech: false },
  { id: 'branches', tab: 'branches', title: 'Quản lý Chi nhánh & Nhân sự', desc: 'Theo dõi hiệu suất 2 Showroom và danh sách nhân sự', admin: true, sales: false, tech: false },
  { id: 'warranty', tab: 'warranty', title: 'Bảo hành, Serial & Tra cứu triệu chứng RMA', desc: 'Tra cứu Serial, triệu chứng lỗi & ảnh đính kèm', admin: true, sales: true, tech: true },
  { id: 'rbac', tab: 'rbac', title: 'Quản lý nhân sự & Phân quyền', desc: 'Chỉnh sửa ma trận quyền hạn và gán vai trò tài khoản', admin: true, sales: false, tech: false },
  { id: 'cluster', tab: 'cluster', title: 'Giám sát Cụm CSDL Phân tán (3 Nodes)', desc: 'Theo dõi PostgreSQL 19, MongoDB Replica Set rs0, Outbox & Reconcile', admin: true, sales: false, tech: false }
];

const state = {
  signedIn: false,
  loginBusy: false,
  adminToken: '',
  sessionStaff: null,
  serverPermissions: {},
  tab: 'overview',
  branch: 'ALL',
  activeRole: 'sales',
  searchProduct: '',
  categoryFilter: 'ALL',
  stockStatusFilter: 'ALL',
  orderStatusFilter: 'ALL',
  searchOrder: '',
  partnerSubTab: 'customers',
  searchPartner: '',
  searchWarranty: '',
  warrantyLogQuery: '',
  warrantyLogResults: null,
  warrantyLogLoading: false,
  queuedWarrantyPhotos: [],
  warrantyPhotoSyncBusy: false,
  warrantyPhotoModalId: null,
  warrantyPhotoBlobUrls: [],
  orderLogQuery: '',
  orderLogResults: null,
  orderLogLoading: false,
  unifiedQuery: '',
  unifiedEntityType: 'ALL',
  unifiedResults: null,
  unifiedLoading: false,
  backendOnline: false,
  clusterStatus: null,
  clusterDemoResult: null,
  clusterDemoBranchId: 2,
  clusterRoutines: null,
  clusterRoutineResult: null,
  clusterReconcileResult: null,
  editingTplSku: null,
  tplDraft: {
    name: 'PC TechToYou White Ryzen 7 7800X3D / RTX 5070',
    segment: 'PC Gaming',
    cpu: 'R7 7800X3D',
    vga: 'RTX 5070',
    ram: '32GB DDR5',
    ssd: '1TB Gen4',
    oldPrice: 53990000,
    price: 48680000,
    image: 'assets/products/PC-WHITE.jpg',
    images: ['assets/products/PC-WHITE.jpg'],
    branch: 'HCM01',
    buildQty: 1,
    bom: [
      { sku: 'CPU-AMD7800X3D', qty: 1 },
      { sku: 'GPU-NV4070S', qty: 1 },
      { sku: 'RAM-COR32D5', qty: 1 },
      { sku: 'SSD-SAM990P1T', qty: 1 }
    ]
  }
};

// --- Helpers ---
const fmtVND = (n) => new Intl.NumberFormat('vi-VN').format(Math.round(n || 0)) + '₫';
const fmtTrieu = (m) => new Intl.NumberFormat('vi-VN').format(m) + ' Tr';
const branchCode = (id) => BRANCHES.find(b => b.id === id)?.code || id;
const branchName = (id) => id === 'ALL' ? `Toàn chuỗi (${BRANCHES.length} CN)` : `${branchCode(id)} · ${BRANCHES.find(b => b.id === id)?.name || ''}`;
const findProduct = (sku) => PRODUCTS.find(p => p.sku === sku);
const findCustomer = (id) => CUSTOMERS.find(c => c.id === id);
const findSupplier = (id) => SUPPLIERS.find(s => s.id === id);
const findStaff = (id) => STAFF.find(s => s.id === id);

function getStock(sku, branchId) {
  const row = INVENTORY[sku] || {};
  return branchId === 'ALL' ? Object.values(row).reduce((a, b) => a + b, 0) : (row[branchId] || 0);
}

function getMinThreshold(p, branchId) {
  return branchId === 'ALL' ? (p.minStock || 4) * 3 : (p.minStock || 4);
}

function getStockBadge(qty, min) {
  if (qty === 0) return { label: 'Hết hàng', cls: 'badge-crimson' };
  if (qty <= min) return { label: 'Sắp hết', cls: 'badge-warning' };
  return { label: 'Còn hàng', cls: 'badge-success' };
}

function getOrderBadge(status) {
  if (status === 'Hoàn thành') return 'badge-success';
  if (status === 'Đang lắp ráp' || status === 'Đang giao 2h') return 'badge-info';
  if (status === 'Chờ thanh toán' || status === 'Chờ xác nhận') return 'badge-warning';
  return 'badge-crimson';
}

function orderTotal(order) {
  return order.items.reduce((s, it) => s + it.price * it.qty, 0);
}

function lookupSerialInfo(serialCode) {
  const s = SERIALS.find(x => x.serial.toUpperCase() === serialCode.trim().toUpperCase());
  if (!s) return null;
  const prod = findProduct(s.sku);
  const order = s.orderId ? ORDERS.find(o => o.id === s.orderId) : null;
  const cust = order ? findCustomer(order.customerId) : null;
  return { ...s, product: prod, order, customer: cust };
}

function showToast(msg, type = 'success') {
  const el = document.getElementById('toast');
  const txt = document.getElementById('toast-msg');
  if (!el) return;
  const icon = el.querySelector('.material-symbols-outlined');
  if (icon) {
    if (type === 'error') { icon.textContent = 'error'; icon.style.color = '#FCA5A5'; }
    else if (type === 'warning') { icon.textContent = 'warning'; icon.style.color = '#FCD34D'; }
    else { icon.textContent = 'check_circle'; icon.style.color = '#86EFAC'; }
  }
  if (txt) txt.textContent = msg;
  else el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add('hidden'), 3200);
}

function openModal(title, html) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').innerHTML = html;
  document.getElementById('modal-root').classList.remove('hidden');
}

function revokeAdminPhotoBlobUrls() {
  if (!Array.isArray(state.warrantyPhotoBlobUrls) || !state.warrantyPhotoBlobUrls.length) return;
  state.warrantyPhotoBlobUrls.forEach(u => { try { URL.revokeObjectURL(u); } catch (_) {} });
  state.warrantyPhotoBlobUrls = [];
}

function makeAdminPhotoBlobUrl(blob) {
  if (!blob || !(blob instanceof Blob)) return '';
  try {
    const u = URL.createObjectURL(blob);
    state.warrantyPhotoBlobUrls.push(u);
    return u;
  } catch (_) {
    return '';
  }
}

async function refreshAdminWarrantyPhotoQueue() {
  const oq = window.TechToYouOfflineQueue;
  if (!oq || !state.signedIn) {
    state.queuedWarrantyPhotos = [];
    return [];
  }
  const branchScope = state.branch === 'ALL' ? '' : state.branch;
  try {
    let items = await oq.listWarrantyPhotos({ branch: branchScope, order: 'desc' });
    if (!state.warrantyPhotoSyncBusy) {
      let recovered = false;
      for (const it of (items || [])) {
        if (it.status === 'syncing') {
          await oq.updateWarrantyPhoto(it.id, { status: 'pending' });
          recovered = true;
        }
      }
      if (recovered) {
        items = await oq.listWarrantyPhotos({ branch: branchScope, order: 'desc' });
      }
    }
    state.queuedWarrantyPhotos = Array.isArray(items) ? items : [];
  } catch (_) {
    state.queuedWarrantyPhotos = [];
  }
  return state.queuedWarrantyPhotos;
}

async function uploadQueuedWarrantyPhotoAdmin(item) {
  if (!item || !(item.blob instanceof Blob)) {
    return { ok: false, status: 400, error: 'Không tìm thấy tệp ảnh lưu trên máy.' };
  }
  const fd = new FormData();
  fd.append('file', item.blob, item.filename || 'anh-bao-hanh.jpg');
  fd.append('entityType', 'warranty');
  fd.append('entityId', item.warrantyId);
  fd.append('branch', item.branch);
  fd.append('caption', item.caption || '');
  fd.append('tags', Array.isArray(item.tags) ? item.tags.join(',') : 'bao-hanh');
  if (item.contentHash) fd.append('contentHash', item.contentHash);

  try {
    const res = await fetch('/api/media/upload-file', {
      method: 'POST',
      headers: adminAuthHeaders(),
      body: fd
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) {
      handleAdminUnauthorized(data.detail || '');
      return { ok: false, status: 401, unauthorized: true, error: 'Phiên đăng nhập đã hết hạn.' };
    }
    if (res.status >= 502 && res.status <= 504) {
      state.backendOnline = false;
      return { ok: false, status: res.status, networkError: true, error: 'Mất kết nối máy chủ.' };
    }
    state.backendOnline = true;
    if (!res.ok) {
      return {
        ok: false,
        status: res.status,
        error: sanitizeAdminError(data.detail || data.message, 'Kho lưu trữ ảnh hiện không khả dụng. Ảnh bảo hành chưa được lưu.')
      };
    }
    return { ok: true, data };
  } catch (_) {
    state.backendOnline = false;
    return { ok: false, status: 0, networkError: true, error: 'Mất kết nối máy chủ.' };
  }
}

async function syncAdminWarrantyPhotoQueue(options = {}) {
  const manual = Boolean(options.manual);
  const oq = window.TechToYouOfflineQueue;
  if (!oq || state.warrantyPhotoSyncBusy || !state.signedIn || !canPerform('manage-warranty')) return;

  state.warrantyPhotoSyncBusy = true;
  let synced = 0;
  let rejected = 0;
  let networkFailed = false;
  const branchScope = state.branch === 'ALL' ? '' : state.branch;

  try {
    const allAsc = await oq.listWarrantyPhotos({ branch: branchScope, order: 'asc' });
    const pending = allAsc.filter(it => it.status === 'pending');

    for (const item of pending) {
      await oq.updateWarrantyPhoto(item.id, { status: 'syncing' });
      await refreshAdminWarrantyPhotoQueue();
      if (state.tab === 'warranty') render();

      const res = await uploadQueuedWarrantyPhotoAdmin(item);
      if (res.unauthorized) {
        await oq.updateWarrantyPhoto(item.id, { status: 'pending' });
        return;
      }
      if (res.networkError) {
        await oq.updateWarrantyPhoto(item.id, { status: 'pending' });
        networkFailed = true;
        break;
      }
      if (res.ok) {
        await oq.updateWarrantyPhoto(item.id, {
          status: 'synced',
          attempts: (Number(item.attempts) || 0) + 1,
          lastError: '',
          serverUrl: res.data.url || '',
          hqSynced: res.data.hqSynced !== false,
          blob: null
        });
        synced += 1;
      } else {
        await oq.updateWarrantyPhoto(item.id, {
          status: 'rejected',
          attempts: (Number(item.attempts) || 0) + 1,
          lastError: res.error || 'Ảnh bảo hành bị từ chối khi gửi.'
        });
        rejected += 1;
      }
    }

    await refreshAdminWarrantyPhotoQueue();
    if (synced > 0) {
      state.warrantyLogResults = null;
      await refreshAdminStateFromBackend();
    }
    if (state.tab === 'warranty') render();
    if (state.warrantyPhotoModalId && !document.getElementById('modal-root')?.classList.contains('hidden')) {
      openWarrantyPhotosModal(state.warrantyPhotoModalId);
    }

    if (rejected > 0) {
      showToast(`Có ${rejected} ảnh bảo hành bị từ chối — vui lòng kiểm tra danh sách ảnh chờ.`, 'warning');
    } else if (synced > 0) {
      showToast(`Đã gửi thành công ${synced} ảnh bảo hành.`);
    } else if (manual && networkFailed) {
      showToast('Đang mất kết nối — ảnh vẫn được giữ an toàn trên máy để gửi lại sau.', 'warning');
    } else if (manual) {
      showToast('Tất cả ảnh bảo hành đều đã đồng bộ.');
    }
  } finally {
    state.warrantyPhotoSyncBusy = false;
  }
}

function adminQueueStatusBadge(status, hqSynced) {
  if (status === 'syncing') return '<span class="badge badge-info">Đang gửi...</span>';
  if (status === 'rejected') return '<span class="badge badge-crimson">Bị từ chối</span>';
  if (status === 'synced') {
    return hqSynced === false
      ? '<span class="badge badge-warning">Lưu tại chi nhánh</span>'
      : '<span class="badge badge-success">Đã gửi xong</span>';
  }
  return '<span class="badge badge-warning">Chờ gửi</span>';
}

function closeModal() {
  state.warrantyPhotoModalId = null;
  document.getElementById('modal-root').classList.add('hidden');
}

function getStoredAdminToken() {
  try { return sessionStorage.getItem(ADMIN_TOKEN_KEY) || ''; } catch (_) { return ''; }
}

function setStoredAdminToken(tok) {
  state.adminToken = String(tok || '');
  try {
    if (state.adminToken) sessionStorage.setItem(ADMIN_TOKEN_KEY, state.adminToken);
    else sessionStorage.removeItem(ADMIN_TOKEN_KEY);
  } catch (_) {}
}

function adminAuthHeaders(extra = {}) {
  const headers = { ...extra };
  if (state.adminToken) headers['X-Admin-Token'] = state.adminToken;
  return headers;
}

function isSystemAdmin() {
  return Boolean(
    state.sessionStaff &&
    String(state.sessionStaff.rbacRole || '').toLowerCase() === 'admin' &&
    String(state.sessionStaff.branch || '').toUpperCase() === 'ALL'
  );
}

function sanitizeAdminError(raw, fallback) {
  const s = String(raw || '').trim();
  if (!s) return fallback;
  if (/(postgres|pg-hq|pg-cn|mongo|minio|sql|traceback|http\s*5\d\d|failed to fetch|networkerror|\/api\/|token)/i.test(s)) {
    return fallback;
  }
  return s;
}

function setAdminLoginError(msg) {
  const box = document.getElementById('admin-login-error-box');
  const txt = document.getElementById('admin-login-error-text');
  if (!box || !txt) return;
  if (!msg) { box.classList.add('hidden'); txt.textContent = ''; }
  else { txt.textContent = msg; box.classList.remove('hidden'); }
}

function setAdminLoginNotice(msg) {
  const box = document.getElementById('admin-login-notice-banner');
  const txt = document.getElementById('admin-login-notice-text');
  if (!box || !txt) return;
  if (!msg) { box.classList.add('hidden'); txt.textContent = ''; }
  else { txt.textContent = msg; box.classList.remove('hidden'); }
}

function setAdminLoginChecking(isChecking) {
  const box = document.getElementById('admin-login-checking-banner');
  if (box) box.classList.toggle('hidden', !isChecking);
  const disabled = Boolean(isChecking || state.loginBusy);
  ['admin-login-identifier', 'admin-login-password', 'toggle-admin-login-password', 'admin-login-submit-btn'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = disabled;
  });
}

function setAdminLoginLoading(isLoading) {
  state.loginBusy = Boolean(isLoading);
  ['admin-login-identifier', 'admin-login-password', 'toggle-admin-login-password', 'admin-login-submit-btn'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = state.loginBusy;
  });
  const spinner = document.getElementById('admin-login-spinner');
  const icon = document.getElementById('admin-login-submit-icon');
  const label = document.getElementById('admin-login-submit-label');
  if (spinner) spinner.classList.toggle('hidden', !state.loginBusy);
  if (icon) icon.classList.toggle('hidden', state.loginBusy);
  if (label) label.textContent = state.loginBusy ? 'Đang đăng nhập...' : 'Đăng nhập';
}

function setAdminLoginConn(online) {
  const pill = document.getElementById('admin-login-conn-pill');
  const lbl = document.getElementById('admin-login-conn-label');
  const off = document.getElementById('admin-login-offline-banner');
  if (pill && lbl) {
    pill.className = 'admin-conn-pill ' + (online ? 'online' : 'offline');
    lbl.textContent = online ? 'Đang kết nối' : 'Mất kết nối';
  }
  if (off) off.classList.toggle('hidden', online);
}

function resetAdminRuntimeData() {
  state.signedIn = false;
  state.sessionStaff = null;
  state.serverPermissions = {};
  state.activeRole = 'sales';
  state.branch = 'ALL';
  state.clusterStatus = null;
  state.clusterRoutines = null;
  state.clusterDemoResult = null;
  state.clusterRoutineResult = null;
  state.clusterReconcileResult = null;
  state.unifiedResults = null;
  state.warrantyLogResults = null;
  state.orderLogResults = null;
  replaceArray(STAFF, []);
  replaceArray(CUSTOMERS, []);
  replaceArray(SUPPLIERS, []);
  replaceArray(PRODUCTS, []);
  replaceArray(PURCHASE_ORDERS, []);
  replaceArray(ORDERS, []);
  replaceArray(SERIALS, []);
  replaceArray(TRANSFERS, []);
  replaceArray(WARRANTIES, []);
  Object.keys(INVENTORY).forEach(k => { delete INVENTORY[k]; });
  closeModal();
}

function showAdminLoginScreen(noticeMsg = '') {
  resetAdminRuntimeData();
  const appEl = document.getElementById('app');
  const loginEl = document.getElementById('admin-login-screen');
  if (appEl) appEl.classList.add('hidden');
  if (loginEl) loginEl.classList.remove('hidden');
  const pwInp = document.getElementById('admin-login-password');
  if (pwInp) { pwInp.value = ''; pwInp.type = 'password'; }
  const toggleIcon = document.getElementById('toggle-admin-login-password-icon');
  if (toggleIcon) toggleIcon.textContent = 'visibility';
  setAdminLoginChecking(false);
  setAdminLoginLoading(false);
  setAdminLoginError('');
  setAdminLoginNotice(noticeMsg);
  const idInp = document.getElementById('admin-login-identifier');
  if (idInp) setTimeout(() => idInp.focus(), 40);
}

function showAdminWorkspace() {
  const loginEl = document.getElementById('admin-login-screen');
  const appEl = document.getElementById('app');
  if (loginEl) loginEl.classList.add('hidden');
  if (appEl) appEl.classList.remove('hidden');
  setAdminLoginChecking(false);
  setAdminLoginLoading(false);
  setAdminLoginError('');
  setAdminLoginNotice('');
}

function handleAdminUnauthorized(serverMsg) {
  setStoredAdminToken('');
  const msg = sanitizeAdminError(serverMsg, 'Phiên làm việc đã hết hạn. Vui lòng đăng nhập lại.');
  showAdminLoginScreen(msg);
}

function isTabAllowed(tab, role) {
  if (tab === 'cluster') return isSystemAdmin();
  if (role === 'admin') return true;
  if (state.serverPermissions && Object.prototype.hasOwnProperty.call(state.serverPermissions, tab)) {
    return !!state.serverPermissions[tab];
  }
  const perm = RBAC_PERMS.find(p => p.tab === tab);
  return perm ? !!perm[role] : false;
}

function canPerform(action, role = state.activeRole) {
  if (role === 'admin') return true;
  if (action === 'create-pos' || action === 'cancel-order') return isTabAllowed('orders', role) && role !== 'tech';
  if (action === 'manage-orders' || action === 'upload-build-photos') return isTabAllowed('orders', role);
  if (action === 'manage-pc-templates') return isTabAllowed('pc-templates', role);
  if (action === 'manage-customers') return isTabAllowed('partners', role);
  if (action === 'manage-warranty') return isTabAllowed('warranty', role);
  if (action === 'manage-serials') return isTabAllowed('inventory', role) && role === 'tech';
  if (['manage-inventory', 'transfer-stock', 'import-stock', 'delete-customers', 'manage-suppliers', 'manage-branches', 'delete-warranty', 'manage-rbac'].includes(action)) {
    return false;
  }
  return false;
}

function getProductRefs(sku) {
  const refs = [];
  if (ORDERS.some(o => o.items.some(i => i.sku === sku))) refs.push('Đơn hàng');
  if (TRANSFERS.some(t => t.sku === sku)) refs.push('Điều chuyển kho');
  if (PURCHASE_ORDERS.some(po => po.items.some(i => i.sku === sku))) refs.push('Phiếu nhập NCC');
  if (SERIALS.some(s => s.sku === sku && (s.status !== 'TrongKho' || WARRANTIES.some(w => w.serial === s.serial)))) refs.push('Serial / Bảo hành');
  return refs;
}

function getCustomerRefs(cid) {
  const refs = [];
  if (ORDERS.some(o => o.customerId === cid)) refs.push('Đơn hàng');
  if (WARRANTIES.some(w => w.customerId === cid)) refs.push('Bảo hành RMA');
  return refs;
}

function getSupplierRefs(sid) {
  return PURCHASE_ORDERS.some(po => po.supplierId === sid) ? ['Phiếu nhập kho'] : [];
}

function applySidebarPermissions() {
  const staff = state.sessionStaff || {};
  const tag = document.getElementById('sidebar-role-tag');
  if (tag) {
    tag.textContent = state.activeRole === 'admin' ? 'ADMIN & CSDL' : (ROLE_LABELS[state.activeRole] || 'NHÂN VIÊN').toUpperCase();
  }
  document.querySelectorAll('.nav-btn').forEach(btn => {
    const allowed = isTabAllowed(btn.dataset.tab, state.activeRole);
    btn.classList.toggle('locked', !allowed);
    const lock = btn.querySelector('.nav-lock');
    if (lock) lock.classList.toggle('hidden', allowed);
  });
  const avatarEl = document.querySelector('.admin-profile .avatar');
  const roleDesc = document.querySelector('.admin-profile .user-name');
  const roleMail = document.querySelector('.admin-profile .user-role');
  if (avatarEl && staff.name) {
    const parts = String(staff.name).trim().split(/\s+/);
    avatarEl.textContent = parts.slice(-2).map(w => w[0] || '').join('').toUpperCase() || 'NV';
  }
  if (roleDesc && roleMail) {
    roleDesc.textContent = staff.name || ROLE_LABELS[state.activeRole] || 'Nhân viên';
    const brTag = staff.branch && staff.branch !== 'ALL' ? ` · ${branchCode(staff.branch)}` : '';
    roleMail.textContent = `${staff.email || ''}${brTag}`;
  }

  // Lock branch selector for branch-scoped staff
  const branchSel = document.getElementById('branch-select');
  if (branchSel && staff.branch) {
    if (staff.branch !== 'ALL') {
      state.branch = staff.branch;
      branchSel.value = staff.branch;
      branchSel.disabled = true;
    } else {
      branchSel.disabled = false;
      branchSel.value = state.branch;
    }
  }

  const setHidden = (id, hide) => {
    const el = document.getElementById(id);
    if (el) el.classList.toggle('hidden', hide);
  };
  setHidden('open-transfer-btn', !canPerform('transfer-stock'));
  setHidden('open-pos-btn', !canPerform('create-pos'));
  setHidden('mobile-pos-btn', !canPerform('create-pos'));
  setHidden('open-add-sku-btn', !canPerform('manage-inventory'));

  const banner = document.getElementById('role-preview-banner');
  const bannerTxt = document.getElementById('role-preview-text');
  if (banner) {
    banner.classList.toggle('hidden', state.activeRole === 'admin');
    if (bannerTxt && state.activeRole !== 'admin') {
      const brLabel = staff.branch && staff.branch !== 'ALL' ? ` · ${branchCode(staff.branch)}` : '';
      bannerTxt.textContent = `Đang đăng nhập: ${staff.name || ''} (${ROLE_LABELS[state.activeRole] || ''}${brLabel})`;
    }
  }
}

function genClientRequestId(prefix = 'pos') {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function trackPendingOp(promise) {
  const prev = window.__techcorePendingSync || Promise.resolve();
  window.__techcorePendingSync = Promise.allSettled([prev, promise]);
  return promise;
}

async function refreshAdminStateFromBackend() {
  if (!window.location || !window.location.protocol.startsWith('http')) return false;
  try {
    const res = await fetch('/api/bridge/state', {
      cache: 'no-store',
      headers: adminAuthHeaders()
    });
    if (res.status === 401) {
      const errData = await res.json().catch(() => ({}));
      handleAdminUnauthorized(errData.detail || '');
      return false;
    }
    if (!res.ok) return false;
    const remote = await res.json();
    if (remote && remote.clusterMode === 'postgres_distributed') {
      state.backendOnline = true;
      applyBridgeObject(remote, { preserveActiveRole: false });
      updateDbStatusPill();
      return true;
    }
  } catch (_) {}
  return false;
}

async function callBackendApi(url, options = {}) {
  if (!window.location || !window.location.protocol.startsWith('http')) {
    return { offline: true };
  }
  try {
    const res = await fetch(url, {
      ...options,
      headers: adminAuthHeaders({ 'Content-Type': 'application/json', ...(options.headers || {}) })
    });
    state.backendOnline = true;
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) {
      handleAdminUnauthorized(data.detail || '');
      return { ok: false, status: 401, error: 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.' };
    }
    if (!res.ok) {
      return {
        ok: false,
        status: res.status,
        error: (Array.isArray(data.detail) ? 'Dữ liệu gửi lên không hợp lệ.' : data.detail) || data.message || `Lỗi máy chủ (HTTP ${res.status})`
      };
    }
    return { ok: true, data };
  } catch (_) {
    if (!state.backendOnline) {
      return { offline: true };
    }
    return { ok: false, status: 0, error: 'Không kết nối được tới máy chủ. Thao tác chưa được thực hiện!' };
  }
}

async function advanceOrderStatus(oid, nextStatus) {
  const o = ORDERS.find(x => x.id === oid);
  if (!o) return false;
  const run = async () => {
    const res = await callBackendApi(`/api/orders/${encodeURIComponent(oid)}/status`, {
      method: 'POST',
      body: JSON.stringify({ status: nextStatus, staffId: o.staffId || 'NV-02', branch: o.branch })
    });
    if (res.offline) {
      o.items.forEach(it => {
        const prod = findProduct(it.sku);
        const warrantyEnd = `29/11/${2026 + Math.floor((prod?.warranty || 36) / 12)}`;
        const already = SERIALS.filter(s => s.orderId === o.id && s.sku === it.sku && s.status !== 'TrongKho').length;
        let assigned = already;
        for (const s of SERIALS) {
          if (s.sku === it.sku && s.branch === o.branch && s.status === 'TrongKho' && assigned < it.qty) {
            s.status = 'DaBan'; s.orderId = o.id; s.soldDate = '29/11/2026'; s.warrantyEnd = warrantyEnd; assigned++;
          }
        }
        while (assigned < it.qty) {
          SERIALS.unshift({ serial: 'SN-' + it.sku.slice(0, 6) + '-' + Math.floor(1000 + Math.random() * 9000), sku: it.sku, branch: o.branch, status: 'DaBan', purchaseId: null, orderId: o.id, soldDate: '29/11/2026', warrantyEnd });
          assigned++;
        }
      });
      o.status = nextStatus;
      if (!o.staffId) o.staffId = 'NV-02';
      pushToBridge();
      return true;
    }
    if (!res.ok) {
      showToast(res.error || 'Không thể cập nhật trạng thái đơn hàng!', 'error');
      await refreshAdminStateFromBackend();
      render();
      return false;
    }
    await refreshAdminStateFromBackend();
    return true;
  };
  return trackPendingOp(run());
}

async function cancelOrder(oid) {
  if (!canPerform('cancel-order')) {
    showToast('Vai trò hiện tại không có quyền hủy đơn hàng!', 'error');
    return false;
  }
  const o = ORDERS.find(x => x.id === oid);
  if (!o || o.status === 'Đã hủy' || o.status === 'Hoàn thành') return false;
  const run = async () => {
    const res = await callBackendApi(`/api/orders/${encodeURIComponent(oid)}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ branch: o.branch })
    });
    if (res.offline) {
      o.items.forEach(it => {
        if (!INVENTORY[it.sku]) INVENTORY[it.sku] = { HCM01: 0, HN01: 0 };
        INVENTORY[it.sku][o.branch] = (INVENTORY[it.sku][o.branch] || 0) + it.qty;
        SERIALS.forEach(s => {
          if (s.orderId === o.id && s.sku === it.sku && s.status === 'DaBan') {
            s.status = 'TrongKho';
            s.orderId = null;
            s.soldDate = null;
            s.warrantyEnd = null;
          }
        });
      });
      o.status = 'Đã hủy';
      pushToBridge();
      return true;
    }
    if (!res.ok) {
      showToast(res.error || 'Không thể hủy đơn hàng!', 'error');
      await refreshAdminStateFromBackend();
      render();
      return false;
    }
    await refreshAdminStateFromBackend();
    return true;
  };
  return trackPendingOp(run());
}

function compressImageFiles(fileList, maxCount = 6) {
  const files = Array.from(fileList || []).filter(f => f && f.type && f.type.startsWith('image/')).slice(0, maxCount);
  return Promise.all(files.map(file => new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => {
      const rawUrl = reader.result;
      const img = new Image();
      img.onload = () => {
        try {
          const maxDim = 720;
          let w = img.width || maxDim;
          let h = img.height || maxDim;
          if (w > maxDim || h > maxDim) {
            if (w >= h) { h = Math.round((h * maxDim) / w); w = maxDim; }
            else { w = Math.round((w * maxDim) / h); h = maxDim; }
          }
          const canvas = document.createElement('canvas');
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext('2d');
          ctx.drawImage(img, 0, 0, w, h);
          resolve(canvas.toDataURL('image/jpeg', 0.82));
        } catch (_) {
          resolve(rawUrl);
        }
      };
      img.onerror = () => resolve(rawUrl);
      img.src = rawUrl;
    };
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(file);
  }))).then(arr => arr.filter(Boolean));
}

async function uploadMediaToMinio(fileList, meta = {}) {
  const files = Array.from(fileList || []).filter(f => f && f.type && f.type.startsWith('image/')).slice(0, 6);
  const dataUrls = await compressImageFiles(files, 6);
  if (!dataUrls.length) return { urls: [], items: [], dedupCount: 0, failedCount: 0, storageUnavailable: false };

  if (!state.backendOnline || !window.location || !window.location.protocol.startsWith('http')) {
    if (meta.entityType === 'warranty') {
      if (!meta.silentToast) {
        showToast('Kho lưu trữ ảnh hiện không khả dụng. Ảnh bảo hành chưa được lưu.', 'error');
      }
      return { urls: [], items: [], dedupCount: 0, failedCount: dataUrls.length, storageUnavailable: true };
    }
    return { urls: dataUrls, items: [], dedupCount: 0, failedCount: 0, storageUnavailable: false };
  }

  const urls = [];
  const items = [];
  let dedupCount = 0;
  let failedCount = 0;
  let storageUnavailable = false;
  for (let i = 0; i < dataUrls.length; i++) {
    const dataUrl = dataUrls[i];
    const fname = (files[i] && files[i].name) || `upload-${Date.now()}-${i}.jpg`;
    try {
      const res = await fetch('/api/media/upload', {
        method: 'POST',
        headers: adminAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          dataUrl,
          filename: fname,
          entityType: meta.entityType || 'general',
          entityId: meta.entityId || 'UNASSIGNED',
          branch: meta.branch || (state.sessionStaff?.branch && state.sessionStaff.branch !== 'ALL' ? state.sessionStaff.branch : 'HCM01'),
          tags: Array.isArray(meta.tags) ? meta.tags : [],
          caption: meta.caption || fname
        })
      });
      if (res.status === 401) {
        handleAdminUnauthorized('');
        return { urls: [], items: [], dedupCount: 0, failedCount: dataUrls.length, storageUnavailable: false };
      }
      if (res.ok) {
        const d = await res.json();
        urls.push(d.url);
        items.push(d);
        if (d.deduplicated) dedupCount++;
      } else {
        failedCount++;
        if (res.status >= 500 || res.status === 503) storageUnavailable = true;
        const errD = await res.json().catch(() => ({}));
        if (!meta.silentToast) {
          showToast(sanitizeAdminError(errD.detail, 'Kho lưu trữ ảnh hiện không khả dụng. Ảnh chưa được lưu.'), 'error');
        }
      }
    } catch (_) {
      failedCount++;
      storageUnavailable = true;
      if (!meta.silentToast) {
        showToast('Không thể kết nối kho lưu trữ. Ảnh chưa được lưu.', 'error');
      }
    }
  }
  state.unifiedResults = null;
  state.warrantyLogResults = null;
  state.orderLogResults = null;
  return { urls, items, dedupCount, failedCount, storageUnavailable };
}

let _unifiedSearchAbort = null;
const _scopedSearchAborts = {};

async function runScopedUnifiedSearch(scope) {
  if (!window.location || !window.location.protocol.startsWith('http')) return;
  const isWarranty = scope === 'warranty';
  const entityType = isWarranty ? 'warranty' : 'order';
  const zoneId = isWarranty ? 'warranty-unified-results-zone' : 'order-unified-results-zone';
  const inputId = isWarranty ? 'warranty-unified-input' : 'order-unified-input';
  const queryKey = isWarranty ? 'warrantyLogQuery' : 'orderLogQuery';
  const resKey = isWarranty ? 'warrantyLogResults' : 'orderLogResults';
  const loadKey = isWarranty ? 'warrantyLogLoading' : 'orderLogLoading';

  if (_scopedSearchAborts[scope]) {
    try { _scopedSearchAborts[scope].abort(); } catch (_) {}
  }
  _scopedSearchAborts[scope] = new AbortController();
  const signal = _scopedSearchAborts[scope].signal;

  state[loadKey] = true;
  const inp = document.getElementById(inputId);
  if (inp && inp.value !== (state[queryKey] || '')) inp.value = state[queryKey] || '';
  const zone = document.getElementById(zoneId);
  if (zone) {
    zone.innerHTML = renderFederatedCardsMarkup(state[resKey], true, state[queryKey], isWarranty ? 'hồ sơ bảo hành' : 'nhật ký lắp ráp Build PC');
  }
  try {
    const params = new URLSearchParams({
      q: state[queryKey] || '',
      branch: state.branch || 'ALL',
      entity_type: entityType
    });
    const res = await fetch('/api/unified/search?' + params.toString(), {
      cache: 'no-store',
      headers: adminAuthHeaders(),
      signal
    });
    if (res.status === 401) { handleAdminUnauthorized(''); return; }
    if (res.ok) {
      state[resKey] = await res.json();
    }
  } catch (err) {
    if (err && err.name === 'AbortError') return;
  }
  state[loadKey] = false;
  const zoneAfter = document.getElementById(zoneId);
  if (zoneAfter) {
    zoneAfter.innerHTML = renderFederatedCardsMarkup(state[resKey], false, state[queryKey], isWarranty ? 'hồ sơ bảo hành' : 'nhật ký lắp ráp Build PC');
  }
}

async function runUnifiedSearch() {
  if (!window.location || !window.location.protocol.startsWith('http')) return;
  if (_unifiedSearchAbort) {
    try { _unifiedSearchAbort.abort(); } catch (_) {}
  }
  _unifiedSearchAbort = new AbortController();
  const signal = _unifiedSearchAbort.signal;

  state.unifiedLoading = true;
  const zone = document.getElementById('unified-results-zone');
  const inp = document.getElementById('unified-search-input');
  if (inp && inp.value !== (state.unifiedQuery || '')) inp.value = state.unifiedQuery || '';
  if (zone) {
    zone.innerHTML = renderUnifiedResultsMarkup();
  }
  try {
    const params = new URLSearchParams({
      q: state.unifiedQuery || '',
      branch: state.branch || 'ALL',
      entity_type: state.unifiedEntityType || 'ALL'
    });
    const res = await fetch('/api/unified/search?' + params.toString(), {
      cache: 'no-store',
      headers: adminAuthHeaders(),
      signal
    });
    if (res.status === 401) { handleAdminUnauthorized(''); return; }
    if (res.ok) {
      state.unifiedResults = await res.json();
    }
  } catch (err) {
    if (err && err.name === 'AbortError') return;
  }
  state.unifiedLoading = false;
  const zoneAfter = document.getElementById('unified-results-zone');
  if (zoneAfter) {
    zoneAfter.innerHTML = renderUnifiedResultsMarkup();
  }
}

function replaceArray(target, next) {
  target.splice(0, target.length, ...next);
}

const DEFAULT_PRODUCTS_SNAPSHOT = PRODUCTS.map(p => ({ ...p }));
const BRIDGE_KEY = 'techcore_web_bridge_v1';
let _erpSyncChain = Promise.resolve();

function updateDbStatusPill() {
  const txt = document.getElementById('db-status-text');
  const dot = document.getElementById('db-status-dot');
  const pill = document.getElementById('db-status-pill');
  if (!txt || !dot) return;
  if (state.backendOnline && state.clusterStatus) {
    const on = state.clusterStatus.onlineNodes || 0;
    const tot = state.clusterStatus.totalNodes || 3;
    txt.textContent = `Hệ thống hoạt động · ${on}/${tot} máy chủ`;
    dot.style.background = on === tot ? '#22C55E' : '#F59E0B';
    if (pill) pill.title = `Hệ thống đang hoạt động (${on}/${tot} máy chủ trực tuyến).`;
  } else if (state.backendOnline) {
    const brLabel = state.sessionStaff && state.sessionStaff.branch && state.sessionStaff.branch !== 'ALL'
      ? `Chi nhánh ${branchCode(state.sessionStaff.branch)}`
      : 'Đã kết nối máy chủ';
    txt.textContent = `Đã kết nối · ${brLabel}`;
    dot.style.background = '#22C55E';
    if (pill) pill.title = 'Hệ thống đang đồng bộ trực tiếp với máy chủ.';
  } else {
    txt.textContent = 'Mất kết nối máy chủ';
    dot.style.background = '#94A3B8';
    if (pill) pill.title = 'Không kết nối được tới máy chủ.';
  }
}

function syncAdminToBackend(payload) {
  if (typeof window === 'undefined' || !window.location || !window.location.protocol.startsWith('http')) {
    return Promise.resolve(null);
  }
  if (!state.signedIn) {
    return Promise.resolve(null);
  }
  _erpSyncChain = _erpSyncChain.then(() =>
    fetch('/api/bridge/sync', {
      method: 'POST',
      headers: adminAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    }).then(async r => {
      if (r.status === 401) {
        const d = await r.json().catch(() => ({}));
        handleAdminUnauthorized(d.detail || '');
        return null;
      }
      if (r.status === 403) {
        const d = await r.json().catch(() => ({}));
        showToast(sanitizeAdminError(d.detail, 'Bạn không có quyền thực hiện thao tác này.'), 'error');
        return null;
      }
      if (r.ok) {
        state.backendOnline = true;
        return r.json();
      }
      return null;
    }).catch(() => null)
  );
  window.__techcorePendingSync = _erpSyncChain;
  return _erpSyncChain;
}

function buildProductSyncSnapshot(customProduct, deletedSku) {
  const productMedia = {};
  const productEdits = {};
  const customProducts = [];
  PRODUCTS.forEach(p => {
    const hasGallery = Array.isArray(p.gallery) && p.gallery.length > 0;
    const isMediaHash = typeof p.image === 'string' && p.image.startsWith('/api/media/hash/');
    if (hasGallery || isMediaHash) {
      productMedia[p.sku] = {
        image: p.image,
        gallery: hasGallery ? [...p.gallery] : []
      };
    }
    productEdits[p.sku] = {
      name: p.name, category: p.category, brand: p.brand, price: p.price,
      oldPrice: p.oldPrice || null, warranty: p.warranty, minStock: p.minStock || 4,
      image: p.image,
      segment: p.segment || p.category, chipSpecs: Array.isArray(p.chipSpecs) ? [...p.chipSpecs] : undefined,
      bom: Array.isArray(p.bom) ? p.bom : undefined,
      assemblyBranch: p.assemblyBranch || undefined
    };
  });
  if (customProduct) {
    customProducts.push({ ...customProduct });
  }
  const out = {
    inventory: structuredClone(INVENTORY),
    productMedia,
    productEdits,
    customProducts,
    deletedSkus: deletedSku ? [deletedSku] : []
  };
  return out;
}

function pushToBridge(customProduct, deletedSku, options = {}) {
  try {
    if (options.skipRemote) return Promise.resolve(null);
    const scope = options.scope || (customProduct || deletedSku ? 'products' : 'all');
    const payload = {};

    if (scope === 'customers') {
      payload.customers = CUSTOMERS.map(c => ({ ...c }));
      if (options.allowCustomerDelete) payload.allowCustomerDelete = true;
    } else if (scope === 'suppliers') {
      payload.suppliers = SUPPLIERS.map(s => ({ ...s }));
    } else if (scope === 'branches') {
      payload.branches = BRANCHES.map(b => ({ ...b }));
    } else if (scope === 'staff') {
      payload.staff = STAFF.map(s => ({ ...s }));
      payload.staffRoles = STAFF.reduce((acc, s) => { acc[s.id] = s.rbacRole; return acc; }, {});
    } else if (scope === 'rbac') {
      payload.rbacPerms = RBAC_PERMS.map(p => ({ id: p.id, sales: p.sales, tech: p.tech }));
      payload.staffRoles = STAFF.reduce((acc, s) => { acc[s.id] = s.rbacRole; return acc; }, {});
    } else if (scope === 'warranties') {
      payload.warranties = WARRANTIES.map(w => ({ ...w }));
    } else if (scope === 'productMedia') {
      const snap = buildProductSyncSnapshot(null, null);
      payload.productMedia = snap.productMedia;
    } else if (scope === 'products') {
      Object.assign(payload, buildProductSyncSnapshot(customProduct, deletedSku));
    } else {
      Object.assign(payload, buildProductSyncSnapshot(customProduct, deletedSku));
      if (state.activeRole === 'admin') {
        payload.customers = CUSTOMERS.map(c => ({ ...c }));
        payload.suppliers = SUPPLIERS.map(s => ({ ...s }));
        payload.branches = BRANCHES.map(b => ({ ...b }));
        payload.staff = STAFF.map(s => ({ ...s }));
        payload.warranties = WARRANTIES.map(w => ({ ...w }));
        payload.rbacPerms = RBAC_PERMS.map(p => ({ id: p.id, sales: p.sales, tech: p.tech }));
        payload.staffRoles = STAFF.reduce((acc, s) => { acc[s.id] = s.rbacRole; return acc; }, {});
      }
    }
    return syncAdminToBackend(payload);
  } catch (_) {
    return Promise.resolve(null);
  }
}

function applyBranchSelectorScope() {
  const sel = document.getElementById('branch-select');
  if (!sel) return;
  const staffBranch = String(state.sessionStaff?.branch || 'ALL').toUpperCase();
  if (staffBranch && staffBranch !== 'ALL') {
    state.branch = staffBranch;
    sel.value = staffBranch;
    sel.disabled = true;
    sel.title = `Tài khoản của bạn làm việc tại chi nhánh ${branchCode(staffBranch)}`;
  } else {
    sel.disabled = false;
    sel.title = 'Chọn chi nhánh xem dữ liệu';
    if (sel.value !== state.branch) sel.value = state.branch;
  }
}

function applyBridgeObject(br) {
  if (!br || typeof br !== 'object') return;
  if (br.sessionStaff && typeof br.sessionStaff === 'object') {
    state.sessionStaff = br.sessionStaff;
    state.activeRole = br.sessionStaff.rbacRole || 'sales';
    state.signedIn = true;
  }
  if (br.permissions && typeof br.permissions === 'object') {
    state.serverPermissions = br.permissions;
  }
  if (Array.isArray(br.branches) && br.branches.length) {
    replaceArray(BRANCHES, br.branches);
  }
  if (Array.isArray(br.products)) {
    replaceArray(PRODUCTS, br.products.map(p => ({ ...p })));
  } else if (Array.isArray(br.customProducts)) {
    replaceArray(PRODUCTS, br.customProducts.map(p => ({ ...p })));
  }
  const deletedSet = new Set(Array.isArray(br.deletedSkus) ? br.deletedSkus : []);
  if (deletedSet.size > 0) {
    for (let i = PRODUCTS.length - 1; i >= 0; i--) {
      if (deletedSet.has(PRODUCTS[i].sku)) PRODUCTS.splice(i, 1);
    }
  }
  if (br.inventory && typeof br.inventory === 'object') {
    Object.keys(INVENTORY).forEach(k => { delete INVENTORY[k]; });
    Object.keys(br.inventory).forEach(sku => {
      if (!deletedSet.has(sku)) INVENTORY[sku] = { ...br.inventory[sku] };
    });
  }
  if (br.productEdits && typeof br.productEdits === 'object') {
    PRODUCTS.forEach(p => {
      const ed = br.productEdits[p.sku];
      if (ed) Object.assign(p, ed);
    });
  }
  if (br.productMedia && typeof br.productMedia === 'object') {
    PRODUCTS.forEach(p => {
      const m = br.productMedia[p.sku];
      if (m) {
        if (m.image) p.image = m.image;
        if (Array.isArray(m.gallery) && m.gallery.length) p.gallery = m.gallery;
      }
    });
  }
  if (Array.isArray(br.customers)) replaceArray(CUSTOMERS, br.customers);
  if (Array.isArray(br.suppliers)) replaceArray(SUPPLIERS, br.suppliers);
  if (Array.isArray(br.staff)) replaceArray(STAFF, br.staff);
  if (Array.isArray(br.orders)) replaceArray(ORDERS, br.orders);
  if (Array.isArray(br.transfers)) replaceArray(TRANSFERS, br.transfers);
  if (Array.isArray(br.purchaseOrders)) replaceArray(PURCHASE_ORDERS, br.purchaseOrders);
  if (Array.isArray(br.serials)) replaceArray(SERIALS, br.serials);
  if (Array.isArray(br.warranties)) replaceArray(WARRANTIES, br.warranties);

  if (br.orderBuildPhotos && typeof br.orderBuildPhotos === 'object') {
    ORDERS.forEach(o => {
      if (Array.isArray(br.orderBuildPhotos[o.id]) && br.orderBuildPhotos[o.id].length) {
        o.buildPhotos = br.orderBuildPhotos[o.id];
      }
    });
  }
  if (Array.isArray(br.rbacPerms)) {
    br.rbacPerms.forEach(saved => {
      const perm = RBAC_PERMS.find(p => p.id === saved.id);
      if (perm) { perm.sales = !!saved.sales; perm.tech = !!saved.tech; }
    });
  }
  if (br.staffRoles) {
    STAFF.forEach(s => { if (br.staffRoles[s.id]) s.rbacRole = br.staffRoles[s.id]; });
  }
  applyBranchSelectorScope();
}

async function refreshClusterStatus() {
  if (!window.location || !window.location.protocol.startsWith('http')) return null;
  if (!isSystemAdmin()) return null;
  try {
    const [res, rtRes] = await Promise.all([
      fetch('/api/cluster/status', { cache: 'no-store', headers: adminAuthHeaders() }),
      fetch('/api/cluster/routines', { cache: 'no-store', headers: adminAuthHeaders() }).catch(() => null)
    ]);
    if (res.status === 401) { handleAdminUnauthorized(''); return null; }
    if (!res.ok) return null;
    state.clusterStatus = await res.json();
    if (rtRes && rtRes.ok) state.clusterRoutines = await rtRes.json();
    state.backendOnline = true;
    updateDbStatusPill();
    if (state.tab === 'cluster') render();
    return state.clusterStatus;
  } catch (_) {
    return null;
  }
}

async function hydrateAdminFromBackend() {
  if (!window.location || !window.location.protocol.startsWith('http')) return false;
  try {
    const bridgeRes = await fetch('/api/bridge/state', {
      cache: 'no-store',
      headers: adminAuthHeaders()
    });
    if (bridgeRes.status === 401) {
      const d = await bridgeRes.json().catch(() => ({}));
      handleAdminUnauthorized(d.detail || '');
      return false;
    }
    if (!bridgeRes.ok) {
      updateDbStatusPill();
      return false;
    }
    const remote = await bridgeRes.json();
    if (remote && remote.clusterMode === 'postgres_distributed') {
      state.backendOnline = true;
      applyBridgeObject(remote);
    }
    if (isSystemAdmin()) {
      await refreshClusterStatus();
    } else {
      state.clusterStatus = null;
      state.clusterRoutines = null;
    }
    updateDbStatusPill();
    await refreshAdminWarrantyPhotoQueue();
    render();
    syncAdminWarrantyPhotoQueue({ manual: false });
    return true;
  } catch (_) {
    updateDbStatusPill();
    return false;
  }
}

// =============================================================================
// Render Views
// =============================================================================

function render() {
  if (!isTabAllowed(state.tab, state.activeRole)) {
    const firstAllowed = RBAC_PERMS.find(p => isTabAllowed(p.tab, state.activeRole))?.tab || 'inventory';
    state.tab = firstAllowed;
  }

  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === state.tab);
  });
  applySidebarPermissions();

  const titles = {
    overview: ['Tổng quan & Thống kê hệ thống', `Đồng bộ dữ liệu thời gian thực tại ${branchName(state.branch)} · 29/11/2026`],
    inventory: ['Quản lý Sản phẩm & Tồn kho linh kiện', `Danh mục sản phẩm, tồn kho và số Serial tại ${branchName(state.branch)}`],
    orders: ['Quản lý Đơn hàng & Tạo đơn trực tiếp', `Xác nhận đơn online, tạo đơn POS tại quầy & cấp Serial tại ${branchName(state.branch)}`],
    'pc-templates': ['Xây dựng Cấu hình PC Mẫu đăng trang bán hàng', 'Nhân viên kỹ thuật lắp sẵn cấu hình, định giá combo và xuất bản trực tiếp lên Trang Chủ TechToYou'],
    partners: ['Khách hàng & Nhà cung cấp', 'Danh sách khách hàng, nhà cung cấp và lịch sử nhập kho toàn chuỗi'],
    branches: ['Quản lý Chi nhánh & Nhân sự', 'Hiệu suất 2 Showroom và đội ngũ nhân sự'],
    warranty: ['Bảo hành & Tra cứu Serial', 'Tiếp nhận, tra cứu số Serial, hạn bảo hành và ảnh tình trạng thiết bị'],
    unified: ['Tra cứu hồ sơ tổng hợp', 'Tìm kiếm đơn hàng, phiếu bảo hành, sản phẩm, ghi chú kỹ thuật và ảnh đính kèm'],
    rbac: ['Phân quyền & Quản lý Vai trò', 'Thiết lập quyền truy cập theo vai trò và quản lý tài khoản nhân sự'],
    cluster: ['Giám sát Cụm CSDL Phân tán (3 Nodes + Mongo + MinIO)', 'Kiểm chứng PostgreSQL 19 Logical Replication, Horizontal Sharding, postgres_fdw, MongoDB & MinIO SHA-256']
  };
  document.getElementById('page-title').textContent = titles[state.tab][0];
  document.getElementById('page-subtitle').textContent = titles[state.tab][1];

  const container = document.getElementById('view-container');
  if (state.tab === 'overview') container.innerHTML = renderOverview();
  else if (state.tab === 'inventory') container.innerHTML = renderInventory();
  else if (state.tab === 'orders') container.innerHTML = renderOrders();
  else if (state.tab === 'pc-templates') container.innerHTML = renderPCTemplates();
  else if (state.tab === 'partners') container.innerHTML = renderPartners();
  else if (state.tab === 'branches') container.innerHTML = renderBranches();
  else if (state.tab === 'warranty') container.innerHTML = renderWarranty();
  else if (state.tab === 'unified') container.innerHTML = renderUnified();
  else if (state.tab === 'rbac') container.innerHTML = renderRBAC();
  else if (state.tab === 'cluster') container.innerHTML = renderCluster();

  bindViewEvents();
}

function renderOverview() {
  const scopedOrders = state.branch === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === state.branch);
  const completedOrders = scopedOrders.filter(o => o.status !== 'Đã hủy');
  const pendingWeb = scopedOrders.filter(o => o.status === 'Chờ xác nhận').length;
  const totalUnits = PRODUCTS.reduce((s, p) => s + getStock(p.sku, state.branch), 0);
  const lowStockProducts = PRODUCTS.filter(p => getStock(p.sku, state.branch) <= getMinThreshold(p, state.branch));
  const liveRev = getLiveRevenueSeries(state.branch);
  const series = liveRev.series;
  const weekRevenue = liveRev.totalTr;
  const deltaTr = Math.round(liveRev.deltaVnd / 1000000);
  const deltaBadge = deltaTr !== 0
    ? ` · Đơn mới: ${deltaTr > 0 ? '+' : ''}${fmtTrieu(deltaTr)}`
    : '';

  const maxVal = Math.max(...series) * 1.15;
  const barsSvg = series.map((val, idx) => {
    const barH = Math.round((val / maxVal) * 124);
    const x = 36 + idx * 62;
    const y = 146 - barH;
    return `
      <g>
        <rect x="${x}" y="${y}" width="34" height="${barH}" rx="6" fill="var(--brand-crimson)" opacity="0.92"></rect>
        <text x="${x + 17}" y="${y - 6}" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text-muted)">${val}</text>
        <text x="${x + 17}" y="168" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text-muted)">${DAYS_LABELS[idx]}</text>
      </g>
    `;
  }).join('');

  return `
    <!-- 4 KPI Cards -->
    <div class="kpi-grid">
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Doanh thu tuần này</span>
          <span class="material-symbols-outlined" style="color:var(--primary);" aria-hidden="true">payments</span>
        </div>
        <p class="kpi-value">${fmtTrieu(weekRevenue)} VNĐ</p>
        <span class="kpi-meta" style="color:var(--success);">+18.4% so với tuần trước · ${branchName(state.branch)}${deltaBadge}</span>
      </article>

      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Đơn hàng hoạt động</span>
          <span class="material-symbols-outlined" style="color:var(--tertiary);" aria-hidden="true">shopping_bag</span>
        </div>
        <p class="kpi-value">${completedOrders.length} đơn</p>
        <span class="kpi-meta" style="color:var(--text-muted);">${pendingWeb > 0 ? pendingWeb + ' đơn Website chờ duyệt' : 'Đồng bộ POS & Website'}</span>
      </article>

      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Tổng sản phẩm tồn kho</span>
          <span class="material-symbols-outlined" style="color:var(--text);" aria-hidden="true">inventory</span>
        </div>
        <p class="kpi-value">${totalUnits} SP</p>
        <span class="kpi-meta" style="color:var(--warning);">${lowStockProducts.length} mã SKU dưới mức tối thiểu</span>
      </article>

      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Khách hàng thành viên</span>
          <span class="material-symbols-outlined" style="color:var(--success);" aria-hidden="true">group</span>
        </div>
        <p class="kpi-value">${CUSTOMERS.length}</p>
        <span class="kpi-meta" style="color:var(--success);">${SERIALS.filter(s => s.status === 'TrongKho').length} Serial sẵn sàng xuất kho</span>
      </article>
    </div>

    <!-- Category Revenue Breakdown + Low Stock Alerts -->
    <div class="grid-12">
      <div class="card" style="display:flex;flex-direction:column;gap:16px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Tỷ trọng doanh thu theo nhóm hàng</h2>
          <span class="mono muted">Tháng 11/2026</span>
        </div>
        <div class="progress-list">
          ${CATEGORY_REVENUE.map(cat => `
            <div>
              <div class="progress-row-head">
                <span class="fw-600">${cat.label}</span>
                <span class="fw-600 tabular" style="color:${cat.color};">${fmtVND(cat.amount)} (${cat.pct}%)</span>
              </div>
              <div class="progress-track">
                <div class="progress-fill" style="width:${cat.pct}%;background:${cat.color};"></div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>

      <div class="card" style="display:flex;flex-direction:column;gap:12px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Cảnh báo tồn kho thấp</h2>
          <span class="badge badge-warning">Cần nhập thêm</span>
        </div>
        <div class="list-divide">
          ${lowStockProducts.length === 0 ? `<div class="muted">Tất cả linh kiện đều đạt định mức an toàn.</div>` : lowStockProducts.slice(0, 4).map(p => {
            const qty = getStock(p.sku, state.branch);
            const min = getMinThreshold(p, state.branch);
            const b = getStockBadge(qty, min);
            return `
              <div>
                <div>
                  <div class="fw-600" style="font-size:13.5px;">${p.name}</div>
                  <div class="mono muted">${p.sku} · Tối thiểu: ${min}</div>
                </div>
                <span class="badge badge-sq ${b.cls} tabular">Còn ${qty}</span>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    </div>

    <!-- 7-Day Revenue Chart + Recent Transfers -->
    <div class="grid-2">
      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
          <div>
            <h2 style="margin:0;font-size:16px;font-weight:600;">Biểu đồ doanh thu 7 ngày (Triệu VNĐ)</h2>
            <div class="muted">Tổng hợp đơn hàng · ${branchName(state.branch)}</div>
          </div>
          <span class="badge badge-neutral">Tuần 4 · T11/2026</span>
        </div>
        <div style="width:100%;">
          <svg viewBox="0 0 490 180" style="width:100%;height:auto;max-height:190px;display:block;">
            <line x1="20" y1="146" x2="470" y2="146" stroke="var(--border)" stroke-width="1"/>
            <line x1="20" y1="84" x2="470" y2="84" stroke="var(--border)" stroke-dasharray="4 4" stroke-width="1"/>
            <line x1="20" y1="22" x2="470" y2="22" stroke="var(--border)" stroke-dasharray="4 4" stroke-width="1"/>
            ${barsSvg}
          </svg>
        </div>
      </div>

      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;gap:8px;flex-wrap:wrap;">
          <h2 style="margin:0;font-size:16px;font-weight:600;">Phiếu điều chuyển kho gần đây</h2>
          ${canPerform('transfer-stock') ? `<button id="overview-transfer-btn" type="button" class="btn btn-outline btn-sm">+ Tạo phiếu mới</button>` : ''}
        </div>
        ${(() => {
          const isStuckTr = (t) => Boolean(t.isStuck) || ['Đang xuất kho', 'Đang nhập kho', 'Đang hủy'].includes(t.status);
          const sortedTransfers = [...TRANSFERS].sort((a, b) => (isStuckTr(b) ? 1 : 0) - (isStuckTr(a) ? 1 : 0));
          const stuckTransfers = sortedTransfers.filter(isStuckTr);
          const stuckNotice = stuckTransfers.length > 0 ? `
            <div class="admin-alert admin-alert-warning" role="status" style="margin-bottom:10px;">
              <span class="material-symbols-outlined" aria-hidden="true">sync_problem</span>
              <span><strong>Có ${stuckTransfers.length} phiếu điều chuyển đang bị gián đoạn giữa chừng.</strong> Bấm <strong>Thử lại</strong> khi chi nhánh có mạng để hoàn tất an toàn, không mất hay trùng hàng.</span>
            </div>
          ` : '';
          const rowsHtml = sortedTransfers.map(t => {
            const prod = findProduct(t.sku);
            const stuck = isStuckTr(t);
            const badgeCls = t.status === 'Đã nhập kho'
              ? 'badge-success'
              : (t.status === 'Đã hủy'
                  ? 'badge-crimson'
                  : (t.status === 'Chờ duyệt'
                      ? 'badge-warning'
                      : (stuck ? 'badge-crimson' : 'badge-info')));
            const statusLabel = t.status === 'Đang xuất kho'
              ? 'Gián đoạn khi gửi'
              : (t.status === 'Đang nhập kho'
                  ? 'Gián đoạn khi nhận'
                  : (t.status === 'Đang hủy' ? 'Gián đoạn khi hủy' : t.status));
            const reasonTxt = stuck
              ? (t.stuckReason || (t.status === 'Đang xuất kho'
                  ? 'Chi nhánh gửi tạm mất kết nối khi xuất kho. Bấm thử lại khi có mạng.'
                  : t.status === 'Đang nhập kho'
                    ? (t.destCredited
                        ? 'Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu.'
                        : 'Chi nhánh nhận tạm mất kết nối khi nhập kho. Bấm thử lại khi có mạng.')
                    : 'Chi nhánh gửi tạm mất kết nối khi hủy phiếu. Bấm thử lại khi có mạng.'))
              : '';
            let btnsHtml = '';
            if (canPerform('transfer-stock')) {
              if (t.status === 'Chờ duyệt') {
                btnsHtml = `
                  <button type="button" data-tid="${t.id}" class="btn btn-primary btn-sm dispatch-transfer-btn">Xác nhận gửi</button>
                  <button type="button" data-tid="${t.id}" class="btn btn-outline btn-sm cancel-transfer-btn" style="color:var(--primary);">Hủy</button>
                `;
              } else if (t.status === 'Đang vận chuyển') {
                btnsHtml = `
                  <button type="button" data-tid="${t.id}" class="btn btn-primary btn-sm complete-transfer-btn">Nhận hàng</button>
                  <button type="button" data-tid="${t.id}" class="btn btn-outline btn-sm cancel-transfer-btn" style="color:var(--primary);">Hủy</button>
                `;
              } else if (t.status === 'Đang xuất kho') {
                btnsHtml = `
                  <button type="button" data-tid="${t.id}" class="btn btn-primary btn-sm retry-transfer-btn">Thử lại</button>
                  <button type="button" data-tid="${t.id}" class="btn btn-outline btn-sm cancel-transfer-btn" style="color:var(--primary);">Hủy</button>
                `;
              } else if (t.status === 'Đang nhập kho') {
                btnsHtml = `<button type="button" data-tid="${t.id}" class="btn btn-primary btn-sm retry-transfer-btn">${t.destCredited ? 'Hoàn tất phiếu' : 'Thử lại'}</button>`;
              } else if (t.status === 'Đang hủy') {
                btnsHtml = `<button type="button" data-tid="${t.id}" class="btn btn-outline btn-sm retry-transfer-btn" style="color:var(--primary);">Thử lại hủy</button>`;
              }
            }
            return `
              <div data-transfer-id="${escHtml(t.id)}" data-stuck="${stuck ? '1' : '0'}" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;${stuck ? 'padding:10px;border-radius:8px;background:var(--warning-container);border-left:4px solid var(--warning);' : ''}">
                <div style="min-width:0;flex:1;">
                  <div class="fw-600" style="font-size:13.5px;">${prod ? prod.name : t.sku} (SL: ${t.qty})</div>
                  <div class="muted">${t.id} · ${branchCode(t.from)} → ${branchCode(t.to)} · ${t.time}</div>
                  ${reasonTxt ? `<div style="font-size:12px;color:var(--on-warning-container);margin-top:3px;">${escHtml(reasonTxt)}</div>` : ''}
                </div>
                <div style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <span class="badge ${badgeCls}">${escHtml(statusLabel)}</span>
                  ${btnsHtml}
                </div>
              </div>
            `;
          }).join('');
          return `${stuckNotice}<div class="list-divide">${rowsHtml}</div>`;
        })()}
      </div>
    </div>

    <!-- Database Preview Table -->
    <div class="card card-flush">
      <div class="card-head-subtle">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Bảng dữ liệu Sản phẩm &amp; Tồn kho mới nhất</h2>
        <button type="button" data-goto="inventory" class="link-btn quick-nav">Mở danh mục sản phẩm →</button>
      </div>
      <div class="table-wrap" style="border:none;border-radius:0;">
        <table>
          <thead>
            <tr>
              <th>Mã SKU</th>
              <th>Tên sản phẩm</th>
              <th>Danh mục</th>
              <th>Giá niêm yết</th>
              <th>Kho HCM (Q1)</th>
              <th>Kho HN (CG)</th>
              <th>Trạng thái</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${PRODUCTS.slice(0, 5).map(p => {
              const total = getStock(p.sku, state.branch);
              const badge = getStockBadge(total, getMinThreshold(p, state.branch));
              return `
                <tr>
                  <td class="mono muted">${p.sku}</td>
                  <td class="fw-600">${p.name}</td>
                  <td>${p.category}</td>
                  <td class="fw-600" style="color:var(--primary);">${fmtVND(p.price)}</td>
                  <td>${getStock(p.sku, 'HCM01')}</td>
                  <td>${getStock(p.sku, 'HN01')}</td>
                  <td><span class="badge ${badge.cls}">${badge.label}</span></td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderInventory() {
  const categories = ['ALL', ...new Set(PRODUCTS.map(p => p.category))];
  const canInvCrud = canPerform('manage-inventory');
  const filtered = PRODUCTS.filter(p => {
    const q = state.searchProduct.trim().toLowerCase();
    const matchSearch = !q || p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.brand.toLowerCase().includes(q);
    const matchCat = state.categoryFilter === 'ALL' || p.category === state.categoryFilter;
    const qty = getStock(p.sku, state.branch);
    const min = getMinThreshold(p, state.branch);
    let matchStatus = true;
    if (state.stockStatusFilter === 'LOW') matchStatus = qty > 0 && qty <= min;
    else if (state.stockStatusFilter === 'OUT') matchStatus = qty === 0;
    else if (state.stockStatusFilter === 'OK') matchStatus = qty > min;
    return matchSearch && matchCat && matchStatus;
  });

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <input id="inv-search" type="search" class="text-input" style="max-width:260px;" value="${escHtml(state.searchProduct)}" placeholder="Tìm mã SKU hoặc tên linh kiện..." />
          <select id="inv-category" class="select-input" style="width:auto;">
            ${categories.map(c => `<option value="${c}" ${state.categoryFilter === c ? 'selected' : ''}>${c === 'ALL' ? 'Tất cả danh mục' : c}</option>`).join('')}
          </select>
          <select id="inv-status" class="select-input" style="width:auto;">
            <option value="ALL" ${state.stockStatusFilter === 'ALL' ? 'selected' : ''}>Tất cả trạng thái tồn</option>
            <option value="OK" ${state.stockStatusFilter === 'OK' ? 'selected' : ''}>Còn hàng</option>
            <option value="LOW" ${state.stockStatusFilter === 'LOW' ? 'selected' : ''}>Sắp hết</option>
            <option value="OUT" ${state.stockStatusFilter === 'OUT' ? 'selected' : ''}>Hết hàng</option>
          </select>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="muted tabular fw-600">${filtered.length} sản phẩm</span>
          ${canPerform('import-stock') ? `<button id="inv-import-btn" type="button" class="btn btn-outline btn-sm">+ Nhập kho NCC</button>` : ''}
          ${canInvCrud ? `<button id="add-product-btn" type="button" class="btn btn-primary btn-sm">+ Thêm sản phẩm</button>` : ''}
        </div>
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã SKU</th>
              <th>Tên sản phẩm</th>
              <th>Danh mục</th>
              <th class="text-right">Giá bán</th>
              <th class="text-center">Bảo hành</th>
              <th class="text-right">Tồn (${state.branch === 'ALL' ? 'Tổng' : branchCode(state.branch)})</th>
              <th>Trạng thái</th>
              <th class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="8" class="text-center muted" style="padding:28px;">Không tìm thấy sản phẩm phù hợp.</td></tr>` : filtered.map(p => {
              const qty = getStock(p.sku, state.branch);
              const min = getMinThreshold(p, state.branch);
              const badge = getStockBadge(qty, min);
              const imgSrc = p.image || 'assets/products/PC-BLACK.jpg';
              return `
                <tr>
                  <td class="mono muted">${p.sku}</td>
                  <td>
                    <div style="display:flex;align-items:center;gap:10px;">
                      <img src="${imgSrc}" alt="${escHtml(p.name)}" onerror="this.style.display='none'" style="width:40px;height:40px;object-fit:contain;background:#fff;border:1px solid var(--border);border-radius:6px;padding:3px;flex-shrink:0;" />
                      <div><div class="fw-600">${p.name}</div><div class="muted">Hãng: ${p.brand}</div></div>
                    </div>
                  </td>
                  <td>${p.category}</td>
                  <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(p.price)}</td>
                  <td class="text-center">${p.warranty} tháng</td>
                  <td class="text-right fw-600">${qty}</td>
                  <td><span class="badge ${badge.cls}">${badge.label}</span></td>
                  <td class="text-right">
                    <div style="display:inline-flex;align-items:center;gap:6px;">
                      <button data-sku="${p.sku}" type="button" class="btn btn-outline btn-sm view-stock-btn">Kho &amp; Serial</button>
                      ${canInvCrud ? `
                        <button data-edit-sku="${p.sku}" type="button" class="icon-btn edit-sku-btn" title="Sửa sản phẩm" aria-label="Sửa sản phẩm">
                          <span class="material-symbols-outlined" style="font-size:17px;">edit</span>
                        </button>
                        <button data-del-sku="${p.sku}" type="button" class="icon-btn del-sku-btn" title="Xóa bản ghi" aria-label="Xóa bản ghi" style="border-color:transparent;color:var(--outline);">
                          <span class="material-symbols-outlined" style="font-size:18px;">delete</span>
                        </button>
                      ` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

const escHtml = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

function foldSearchText(s) {
  return String(s ?? '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

function isDigitGroupToken(tok) {
  return /^[\d.\-]+$/.test(tok) && /\d/.test(tok);
}

function tokenizeSearchQuery(query) {
  const rawTokens = String(query ?? '').trim().split(/\s+/).filter(Boolean);
  const terms = [];
  for (let i = 0; i < rawTokens.length; i++) {
    const tok = rawTokens[i];
    if (isDigitGroupToken(tok)) {
      const digits = [tok.replace(/\D+/g, '')];
      let j = i + 1;
      while (j < rawTokens.length && isDigitGroupToken(rawTokens[j])) {
        digits.push(rawTokens[j].replace(/\D+/g, ''));
        j++;
      }
      const merged = digits.join('');
      if (merged) terms.push({ kind: 'digits', folded: merged, compact: merged });
      i = j - 1;
      continue;
    }
    const clean = tok.replace(/^#+/, '');
    const folded = foldSearchText(clean);
    const compact = folded.replace(/[\s\-.]+/g, '');
    if (folded || compact) terms.push({ kind: 'text', folded, compact });
  }
  return terms;
}

function matchesMultiWordQuery(query, fields) {
  const trimmed = String(query ?? '').trim();
  if (!trimmed) return true;
  const terms = tokenizeSearchQuery(trimmed);
  if (terms.length === 0) return false;
  const foldedParts = fields
    .filter(f => f !== null && f !== undefined && String(f).trim() !== '')
    .map(foldSearchText);
  const hayFolded = foldedParts.join('\n');
  const hayCompact = foldedParts.map(p => p.replace(/[\s\-.]+/g, '')).join('\n');
  return terms.every(t => {
    if (t.kind === 'digits') return Boolean(t.compact) && hayCompact.includes(t.compact);
    return (Boolean(t.folded) && hayFolded.includes(t.folded)) || (Boolean(t.compact) && hayCompact.includes(t.compact));
  });
}

function renderOrders() {
  const statuses = ['ALL', 'Chờ xác nhận', 'Đang lắp ráp', 'Đang giao 2h', 'Hoàn thành', 'Đã hủy'];
  const scoped = state.branch === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === state.branch);
  const cntPending = scoped.filter(o => o.status === 'Chờ xác nhận').length;
  const cntAssembling = scoped.filter(o => o.status === 'Đang lắp ráp').length;
  const cntShipping = scoped.filter(o => o.status === 'Đang giao 2h').length;
  const doneOrders = scoped.filter(o => o.status === 'Hoàn thành');
  const doneRev = doneOrders.reduce((s, o) => s + orderTotal(o), 0);

  const filtered = ORDERS.filter(o => {
    const cust = findCustomer(o.customerId);
    const matchBranch = state.branch === 'ALL' || o.branch === state.branch;
    const matchStatus = state.orderStatusFilter === 'ALL' || o.status === state.orderStatusFilter;
    const orderSerials = SERIALS.filter(s => s.orderId === o.id);
    const fields = [
      o.id, o.orderType, o.status, o.channel, o.paymentMethod, o.branch,
      o.customerId, o.customerName, o.phone,
      cust?.name, cust?.phone, cust?.email
    ];
    (o.items || []).forEach(it => {
      const prod = findProduct(it.sku);
      fields.push(it.sku, it.name, prod?.name, prod?.brand, prod?.category);
    });
    orderSerials.forEach(s => {
      const prod = findProduct(s.sku);
      fields.push(s.serial, s.sku, prod?.name);
    });
    const matchSearch = matchesMultiWordQuery(state.searchOrder, fields);
    return matchBranch && matchStatus && matchSearch;
  });

  return `
    <div class="kpi-grid">
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Chờ xác nhận</span>
          <span class="material-symbols-outlined" style="color:var(--warning);" aria-hidden="true">pending_actions</span>
        </div>
        <p class="kpi-value">${cntPending} đơn</p>
        <span class="kpi-meta" style="color:var(--warning);">Cần duyệt &amp; cấp Serial xuất kho</span>
      </article>
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Đang lắp ráp PC</span>
          <span class="material-symbols-outlined" style="color:var(--tertiary);" aria-hidden="true">build</span>
        </div>
        <p class="kpi-value">${cntAssembling} đơn</p>
        <span class="kpi-meta" style="color:var(--text-muted);">Kỹ thuật viên đang test stress</span>
      </article>
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Đang giao 2h</span>
          <span class="material-symbols-outlined" style="color:var(--tertiary);" aria-hidden="true">local_shipping</span>
        </div>
        <p class="kpi-value">${cntShipping} đơn</p>
        <span class="kpi-meta" style="color:var(--tertiary);">Vận chuyển hỏa tốc nội thành</span>
      </article>
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Hoàn thành</span>
          <span class="material-symbols-outlined" style="color:var(--success);" aria-hidden="true">check_circle</span>
        </div>
        <p class="kpi-value">${doneOrders.length} đơn</p>
        <span class="kpi-meta" style="color:var(--success);">Doanh thu ${fmtVND(doneRev)}</span>
      </article>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          ${statuses.map(st => `
            <button data-ostatus="${st}" type="button" class="btn btn-sm order-filter-btn ${state.orderStatusFilter === st ? 'btn-primary' : 'btn-outline'}">
              ${st === 'ALL' ? 'Tất cả' : st}
            </button>
          `).join('')}
        </div>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
          <input id="order-search" type="search" class="text-input" style="max-width:260px;" value="${escHtml(state.searchOrder)}" placeholder="Tìm mã đơn, khách, SĐT, Serial, SP..." />
          ${canPerform('create-pos') ? `<button id="orders-create-btn" type="button" class="btn btn-primary btn-sm">+ Tạo đơn hàng trực tiếp</button>` : ''}
        </div>
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã đơn</th>
              <th>Khách hàng</th>
              <th>Kênh / Loại</th>
              <th>Chi nhánh</th>
              <th>Số lượng</th>
              <th class="text-right">Tổng tiền</th>
              <th>Trạng thái</th>
              <th class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="8" class="text-center muted" style="padding:28px;">Không có đơn hàng nào khớp bộ lọc.</td></tr>` : filtered.map(o => {
              const cust = findCustomer(o.customerId);
              const canManageOrd = canPerform('cancel-order');
              const actionBtn = !canManageOrd ? '' : (o.status === 'Chờ xác nhận'
                ? `<button data-oid="${o.id}" type="button" class="btn btn-primary btn-sm quick-confirm-btn">Xác nhận đơn</button>`
                : (o.status === 'Đang lắp ráp' || o.status === 'Đang giao 2h')
                  ? `<button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm quick-complete-btn" style="border-color:var(--success);color:var(--success);">Hoàn tất</button>`
                  : '');
              const cancelBtn = (canManageOrd && o.status !== 'Hoàn thành' && o.status !== 'Đã hủy')
                ? `<button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm cancel-order-btn" style="color:var(--primary);">Hủy đơn</button>`
                : '';
              const photoBadge = Array.isArray(o.buildPhotos) && o.buildPhotos.length
                ? `<span class="badge badge-info" style="margin-left:4px;">📷 ${o.buildPhotos.length} ảnh</span>`
                : '';
              return `
                <tr>
                  <td><div class="mono fw-600" style="color:var(--tertiary);">${o.id}</div><div class="muted">${o.date}</div></td>
                  <td><div class="fw-600">${cust ? cust.name : o.customerId}</div><div class="muted">${cust ? cust.phone : ''}</div></td>
                  <td><div>${o.channel || 'POS'} · ${o.orderType}</div><div class="muted">${o.paymentMethod}</div></td>
                  <td>${branchCode(o.branch)}</td>
                  <td>${o.items.reduce((s, i) => s + i.qty, 0)} SP</td>
                  <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(orderTotal(o))}</td>
                  <td><span class="badge ${getOrderBadge(o.status)}">${o.status}</span>${photoBadge}</td>
                  <td class="text-right">
                    <div style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;justify-content:flex-end;">
                      ${actionBtn}
                      ${cancelBtn}
                      <button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm view-order-btn">Chi tiết</button>
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:12px;margin-top:14px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
        <div style="min-width:0;">
          <h3 style="margin:0 0 4px;font-size:15.5px;">Tra cứu Nhật ký Kỹ thuật &amp; Lắp ráp Build PC</h3>
          <div class="muted" style="font-size:12.5px;">
            Tìm theo mã đơn, khách hàng, sản phẩm, ghi chú lắp ráp hoặc thẻ kỹ thuật kèm ảnh bàn giao.
          </div>
        </div>
        <span class="badge badge-navy">Hồ sơ đơn hàng</span>
      </div>

      <form id="order-unified-form" style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="order-unified-input" type="search" class="text-input" style="flex:1 1 200px;min-width:0;" value="${escHtml(state.orderLogQuery)}" placeholder="VD: FurMark, di-day-trang, RTX 5080, aio-360, DH-2611-083..." />
        <button id="order-unified-btn" type="submit" class="btn btn-primary btn-sm">Tra cứu nhật ký Build PC</button>
      </form>

      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
        <span class="muted" style="font-size:12px;">Gợi ý nhanh:</span>
        ${['FurMark', 'di-day-trang', 'RTX 5080', 'aio-360', 'blender'].map(c => `<button type="button" data-oq="${escHtml(c)}" class="btn btn-outline btn-sm order-unified-chip" style="padding:3px 10px;font-size:12px;">${escHtml(c)}</button>`).join('')}
        <button type="button" data-oq="" class="btn btn-outline btn-sm order-unified-chip" style="padding:3px 10px;font-size:12px;">Tất cả nhật ký</button>
      </div>

      <div id="order-unified-results-zone">
        ${renderFederatedCardsMarkup(state.orderLogResults, state.orderLogLoading, state.orderLogQuery, 'nhật ký lắp ráp Build PC')}
      </div>
    </div>
  `;
}

function renderPCTemplates() {
  const d = state.tplDraft;
  const oldP = Number(d.oldPrice) || 0;
  const curP = Number(d.price) || 0;
  const discountPct = oldP > curP && oldP > 0 ? Math.round(((oldP - curP) / oldP) * 100) : 0;
  const pcList = PRODUCTS.filter(p => p.section === 'pc');
  const imgs = Array.isArray(d.images) && d.images.length ? d.images : [d.image];
  const isEditing = Boolean(state.editingTplSku);

  return `
    <div class="grid-12">
      <div class="card" style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">${isEditing ? `Chỉnh sửa PC mẫu (${escHtml(state.editingTplSku)})` : 'Thông số cấu hình PC mẫu'}</h2>
          <span class="badge ${isEditing ? 'badge-warning' : 'badge-info'}">${isEditing ? 'Đang chỉnh sửa' : 'Đồng bộ trực tiếp Storefront'}</span>
        </div>
        <form id="pc-tpl-form" style="display:flex;flex-direction:column;gap:12px;">
          <div class="field">
            <label for="tpl-name">Tên bộ PC hiển thị</label>
            <input id="tpl-name" name="name" class="text-input" value="${escHtml(d.name)}" required />
          </div>
          <div class="form-grid-2">
            <div class="field">
              <label for="tpl-cat">Phân khúc khách hàng</label>
              <select id="tpl-cat" name="segment" class="select-input">
                <option value="PC Gaming" ${d.segment === 'PC Gaming' ? 'selected' : ''}>PC Gaming</option>
                <option value="PC Đồ họa / AI" ${d.segment === 'PC Đồ họa / AI' ? 'selected' : ''}>PC Đồ họa / AI</option>
                <option value="PC Văn phòng" ${d.segment === 'PC Văn phòng' ? 'selected' : ''}>PC Văn phòng</option>
              </select>
            </div>
            <div class="field">
              <label for="tpl-img">Mẫu vỏ Case mặc định</label>
              <select id="tpl-img" name="image" class="select-input">
                ${(d.image && d.image !== 'assets/products/PC-WHITE.jpg' && d.image !== 'assets/products/PC-BLACK.jpg')
                  ? `<option value="${escHtml(d.image)}" selected>Ảnh hiện tại của cấu hình</option>`
                  : ''}
                <option value="assets/products/PC-WHITE.jpg" ${d.image === 'assets/products/PC-WHITE.jpg' ? 'selected' : ''}>Case Trắng Full ARGB (PC-WHITE)</option>
                <option value="assets/products/PC-BLACK.jpg" ${d.image === 'assets/products/PC-BLACK.jpg' ? 'selected' : ''}>Case Đen Gaming TUF (PC-BLACK)</option>
              </select>
            </div>
          </div>

          <div class="field">
            <label>Hình ảnh thực tế PC vừa lắp (Tải lên nhiều ảnh để khách xem trên Storefront)</label>
            <label id="tpl-upload-zone" class="img-upload-zone" for="tpl-upload-input">
              <span class="material-symbols-outlined" style="font-size:22px;color:var(--primary);" aria-hidden="true">add_a_photo</span>
              <span><strong>Nhấn chọn ảnh</strong> hoặc kéo thả ảnh PC, nội thất đi dây, test RGB (JPG/PNG/WebP)</span>
              <input id="tpl-upload-input" type="file" accept="image/*" multiple class="hidden" />
            </label>
            <div id="tpl-gallery-strip" class="img-thumb-grid" style="margin-top:6px;">
              ${imgs.map((src, idx) => `
                <div class="img-thumb-item ${src === d.image ? 'is-cover' : ''}" data-tpl-thumb="${idx}" title="Nhấn để đặt làm ảnh đại diện">
                  <img src="${escHtml(src)}" alt="Ảnh PC ${idx + 1}" />
                  ${imgs.length > 1 ? `<button type="button" class="img-thumb-remove" data-tpl-del-img="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
                </div>
              `).join('')}
            </div>
          </div>

          <div class="form-grid-2">
            <div class="field">
              <label for="tpl-cpu">CPU (Chip xử lý)</label>
              <input id="tpl-cpu" name="cpu" class="text-input" value="${escHtml(d.cpu)}" required />
            </div>
            <div class="field">
              <label for="tpl-vga">VGA (Card đồ họa)</label>
              <input id="tpl-vga" name="vga" class="text-input" value="${escHtml(d.vga)}" required />
            </div>
            <div class="field">
              <label for="tpl-ram">RAM (Bộ nhớ trong)</label>
              <input id="tpl-ram" name="ram" class="text-input" value="${escHtml(d.ram)}" required />
            </div>
            <div class="field">
              <label for="tpl-ssd">SSD (Ổ cứng NVMe)</label>
              <input id="tpl-ssd" name="ssd" class="text-input" value="${escHtml(d.ssd)}" required />
            </div>
            <div class="field">
              <label for="tpl-old-price">Giá niêm yết (VNĐ)</label>
              <input id="tpl-old-price" name="oldPrice" type="number" min="0" step="10000" class="text-input tabular" value="${oldP}" />
            </div>
            <div class="field">
              <label for="tpl-price">Giá bán thực tế (VNĐ)</label>
              <input id="tpl-price" name="price" type="number" min="1000000" step="10000" class="text-input tabular" value="${curP}" required />
            </div>
          </div>

          <!-- BOM: Xuất linh kiện từ kho để lắp ráp khi đăng lên Storefront -->
          ${(() => {
            const compList = PRODUCTS.filter(p => p.section !== 'pc' && p.category !== 'Laptop' && p.category !== 'PC Gaming');
            const brId = d.branch || (state.branch === 'ALL' ? 'HCM01' : state.branch);
            const qtyToBuild = isEditing ? (Number(d.extraQty) || 0) : Math.max(1, Number(d.buildQty) || 1);
            const bom = Array.isArray(d.bom) && d.bom.length ? d.bom : [{ sku: compList[0]?.sku || 'CPU-AMD7800X3D', qty: 1 }];
            const needMap = {};
            bom.forEach(item => { if (item.sku) needMap[item.sku] = (needMap[item.sku] || 0) + Math.max(1, Number(item.qty) || 1) * qtyToBuild; });
            const missing = Object.entries(needMap).filter(([s, need]) => need > getStock(s, brId));
            return `
              <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);display:flex;flex-direction:column;gap:10px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                  <span class="fw-600" style="font-size:13.5px;">Xuất linh kiện từ kho để lắp PC (Trừ kho khi đăng Storefront)</span>
                  <span id="tpl-bom-status" class="badge ${missing.length ? 'badge-error' : 'badge-success'}">${qtyToBuild === 0 ? 'Chỉ sửa thông tin (không trừ kho)' : (missing.length ? `Thiếu tồn kho ${missing.map(([s]) => s).join(', ')}` : `Đủ linh kiện lắp ${qtyToBuild} bộ tại ${branchCode(brId)}`)}</span>
                </div>
                <div class="form-grid-2">
                  <div class="field">
                    <label for="tpl-branch">Chi nhánh xuất linh kiện &amp; lưu PC</label>
                    <select id="tpl-branch" name="branch" class="select-input">
                      ${BRANCHES.map(b => `<option value="${b.id}" ${b.id === brId ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}
                    </select>
                  </div>
                  <div class="field">
                    <label for="tpl-build-qty">${isEditing ? 'Lắp thêm số bộ từ kho (0 = giữ nguyên)' : 'Số bộ PC lắp mở bán'}</label>
                    <input id="tpl-build-qty" name="buildQty" type="number" min="${isEditing ? 0 : 1}" max="20" class="text-input tabular" value="${qtyToBuild}" />
                  </div>
                </div>
                <div id="tpl-bom-rows" style="display:flex;flex-direction:column;gap:8px;">
                  ${bom.map((item, idx) => {
                    const avail = getStock(item.sku, brId);
                    const need = Math.max(1, Number(item.qty) || 1) * qtyToBuild;
                    const ok = avail >= need;
                    return `
                      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                        <select data-bom-idx="${idx}" class="select-input tpl-bom-sku" data-search="Gõ SKU hoặc tên linh kiện để tìm..." style="flex:1 1 220px;">
                          ${compList.map(p => `<option value="${p.sku}" ${p.sku === item.sku ? 'selected' : ''}>${p.sku} — ${p.name} (Tồn ${getStock(p.sku, brId)})</option>`).join('')}
                        </select>
                        <input data-bom-qty="${idx}" type="number" min="1" max="10" value="${Math.max(1, Number(item.qty) || 1)}" class="text-input tabular tpl-bom-qty" style="width:68px;" title="Số lượng/bộ" />
                        <span class="mono" style="font-size:11.5px;white-space:nowrap;color:${ok ? 'var(--success)' : 'var(--primary)'};">Tồn ${avail}${qtyToBuild > 0 ? ` / Cần ${need}` : ''}</span>
                        ${bom.length > 1 ? `<button type="button" data-bom-rm="${idx}" class="icon-btn tpl-bom-rm" aria-label="Xóa linh kiện" style="color:var(--primary);">&times;</button>` : ''}
                      </div>`;
                  }).join('')}
                </div>
                <div>
                  <button type="button" id="tpl-add-bom-btn" class="btn btn-outline btn-sm">+ Thêm linh kiện xuất kho</button>
                </div>
              </div>
            `;
          })()}

          <div class="modal-actions" style="justify-content:flex-start;">
            <button id="tpl-publish-btn" type="submit" class="btn btn-primary">
              <span class="material-symbols-outlined" aria-hidden="true">${isEditing ? 'save' : 'publish'}</span>
              ${isEditing ? 'Cập nhật cấu hình PC mẫu' : 'Đăng bán lên Trang chủ Storefront'}
            </button>
            ${isEditing ? `<button id="tpl-cancel-edit-btn" type="button" class="btn btn-outline">Hủy sửa</button>` : ''}
          </div>
        </form>
      </div>

      <div class="card" style="display:flex;flex-direction:column;gap:14px;align-items:center;">
        <div style="width:100%;display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Xem trước thẻ hiển thị (Live)</h2>
          <div style="display:flex;align-items:center;gap:6px;">
            <span id="prev-photo-badge" class="badge badge-info">${imgs.length} ảnh</span>
            <span id="prev-segment" class="badge badge-crimson">${escHtml(d.segment)}</span>
          </div>
        </div>
        <article class="preview-pc-card">
          <div class="preview-pc-thumb">
            <img id="prev-img" src="${escHtml(d.image)}" alt="Xem trước cấu hình PC" />
          </div>
          <h3 id="prev-name" style="margin:0;font-size:14.5px;font-weight:700;line-height:1.35;">${escHtml(d.name)}</h3>
          <div class="preview-chip-grid">
            <span id="prev-cpu">${escHtml(d.cpu)}</span>
            <span id="prev-vga">${escHtml(d.vga)}</span>
            <span id="prev-ram">${escHtml(d.ram)}</span>
            <span id="prev-ssd">${escHtml(d.ssd)}</span>
          </div>
          <div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-top:auto;">
            <div>
              <div id="prev-old" class="muted tabular" style="font-size:12px;text-decoration:line-through;${discountPct > 0 ? '' : 'display:none;'}">${fmtVND(oldP)}</div>
              <div id="prev-price" class="fw-600 tabular" style="font-size:19px;color:var(--primary);">${fmtVND(curP)}</div>
            </div>
            <span id="prev-discount" class="badge badge-crimson" style="${discountPct > 0 ? '' : 'display:none;'}">-${discountPct}%</span>
          </div>
        </article>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Danh sách cấu hình PC mẫu đang mở bán (${pcList.length})</h2>
        <a href="shop.html#pc-grid" target="_blank" class="btn btn-outline btn-sm">Mở Storefront kiểm tra</a>
      </div>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã SKU</th>
              <th>Tên cấu hình PC</th>
              <th>Phân khúc</th>
              <th>Thông số tóm tắt</th>
              <th class="text-right">Giá niêm yết</th>
              <th class="text-right">Giá đăng bán</th>
              <th class="text-right">Tồn kho</th>
              <th class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${pcList.map(p => {
              const qty = getStock(p.sku, state.branch);
              const chips = Array.isArray(p.chipSpecs) ? p.chipSpecs.join(' · ') : (p.category || 'PC Gaming');
              return `
                <tr>
                  <td class="mono fw-600" style="color:var(--tertiary);">${p.sku}</td>
                  <td><div class="fw-600">${p.name}</div></td>
                  <td><span class="badge badge-info">${p.segment || p.category}</span></td>
                  <td class="muted">${chips}</td>
                  <td class="text-right muted">${p.oldPrice ? fmtVND(p.oldPrice) : '—'}</td>
                  <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(p.price)}</td>
                  <td class="text-right fw-600">${qty} bộ</td>
                  <td class="text-right">
                    <div style="display:inline-flex;gap:6px;">
                      <button data-sku="${p.sku}" type="button" class="btn btn-outline btn-sm view-stock-btn">Kho</button>
                      <button data-edit-tpl="${p.sku}" type="button" class="btn btn-outline btn-sm edit-tpl-btn">Sửa</button>
                      <button data-del-tpl="${p.sku}" type="button" class="btn btn-outline btn-sm del-tpl-btn" style="color:var(--primary);">Gỡ bán</button>
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderRBAC() {
  const isAdmin = state.activeRole === 'admin';
  const roleMeta = {
    admin: { badge: 'badge-crimson', tag: 'Toàn quyền CSDL', desc: 'Quản trị toàn bộ 2 chi nhánh, cấu hình phân quyền RBAC và báo cáo tài chính.' },
    sales: { badge: 'badge-info', tag: 'Bán hàng & POS', desc: 'Tạo đơn POS tại quầy, xác nhận đơn online, CSKH và tra cứu bảo hành.' },
    tech: { badge: 'badge-warning', tag: 'Kỹ thuật & Build PC', desc: 'Dựng cấu hình PC mẫu, xem tồn linh kiện và tiếp nhận kiểm tra RMA.' }
  };

  const curStaff = state.sessionStaff || {};
  const curBranchLabel = curStaff.branch && curStaff.branch !== 'ALL' ? branchCode(curStaff.branch) : 'Toàn hệ thống';

  return `
    <div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <div>
        <div class="fw-600" style="font-size:15px;">Phiên làm việc hiện tại</div>
        <div class="muted" style="font-size:12.5px;">Đang đăng nhập: <strong>${escHtml(curStaff.name || ROLE_LABELS[state.activeRole])}</strong> · Vai trò: <strong>${escHtml(ROLE_LABELS[state.activeRole] || state.activeRole)}</strong> · Phạm vi: <strong>${escHtml(curBranchLabel)}</strong>. Để chuyển sang vai trò khác, vui lòng đăng nhập bằng tài khoản tương ứng.</div>
      </div>
      <button id="rbac-switch-account-btn" type="button" class="btn btn-outline btn-sm">
        <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">switch_account</span>
        Đổi tài khoản
      </button>
    </div>

    <div class="role-cards-grid">
      ${['admin', 'sales', 'tech'].map(r => {
        const meta = roleMeta[r];
        const allowedCnt = r === 'admin' ? RBAC_PERMS.length : RBAC_PERMS.filter(p => p[r]).length;
        const staffCnt = STAFF.filter(s => s.rbacRole === r).length;
        return `
          <article class="card role-card ${state.activeRole === r ? 'active' : ''}" style="cursor:default;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <h3 style="margin:0;font-size:16px;font-weight:700;">${ROLE_LABELS[r]}</h3>
              <span class="badge ${meta.badge}">${meta.tag}</span>
            </div>
            <p class="muted" style="margin:8px 0 12px;font-size:12.5px;line-height:1.45;">${meta.desc}</p>
            <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:600;border-top:1px solid var(--border);padding-top:10px;">
              <span style="color:var(--primary);">${allowedCnt}/${RBAC_PERMS.length} mục được phép</span>
              <span class="muted">${staffCnt} nhân sự</span>
            </div>
          </article>
        `;
      }).join('')}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Ma trận phân quyền hệ thống</h2>
        <span class="muted">${isAdmin ? 'Áp dụng trực tiếp trên máy chủ' : 'Chỉ đọc (Chỉ Quản trị viên được sửa)'}</span>
      </div>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Chức năng / Module ERP</th>
              <th class="text-center">Quản trị viên</th>
              <th class="text-center">Nhân viên bán hàng</th>
              <th class="text-center">Kỹ thuật viên PC</th>
            </tr>
          </thead>
          <tbody>
            ${RBAC_PERMS.map(p => `
              <tr>
                <td>
                  <div class="fw-600">${p.title}</div>
                  <div class="muted" style="font-size:12px;">${p.desc}</div>
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check" checked disabled aria-label="Admin ${p.title}" />
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check perm-toggle" data-pid="${p.id}" data-role="sales" ${p.sales ? 'checked' : ''} ${!isAdmin ? 'disabled' : ''} aria-label="Sales ${p.title}" />
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check perm-toggle" data-pid="${p.id}" data-role="tech" ${p.tech ? 'checked' : ''} ${!isAdmin ? 'disabled' : ''} aria-label="Tech ${p.title}" />
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <h2 style="margin:0;font-size:17px;font-weight:600;">Phân công vai trò nhân sự chi nhánh (${STAFF.length})</h2>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã NV</th>
              <th>Họ tên &amp; Email</th>
              <th>Chi nhánh</th>
              <th>Chức danh</th>
              <th>Vai trò RBAC</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${STAFF.map(s => `
              <tr>
                <td class="mono fw-600" style="color:var(--tertiary);">${s.id}</td>
                <td><div class="fw-600">${s.name}</div><div class="muted">${s.email}</div></td>
                <td>${branchCode(s.branch)}</td>
                <td>${s.role}</td>
                <td>
                  <select data-sid="${s.id}" class="select-input staff-role-sel" style="min-width:165px;" ${!isAdmin ? 'disabled' : ''}>
                    <option value="admin" ${s.rbacRole === 'admin' ? 'selected' : ''}>Quản trị viên</option>
                    <option value="sales" ${s.rbacRole === 'sales' ? 'selected' : ''}>Nhân viên bán hàng</option>
                    <option value="tech" ${s.rbacRole === 'tech' ? 'selected' : ''}>Kỹ thuật viên PC</option>
                  </select>
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderCluster() {
  const cs = state.clusterStatus;
  if (!cs) {
    return `
      <div class="card" style="padding:24px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div>
          <h2 style="margin:0 0 6px;font-size:17px;">Chế độ ngoại tuyến (Chưa kết nối API cụm PostgreSQL)</h2>
          <p class="muted" style="margin:0;">Hãy khởi động cụm bằng <code>docker compose up -d</code> hoặc chạy Backend FastAPI tại cổng 8080 để xem trạng thái 3 node PostgreSQL 19.</p>
        </div>
        <button id="cluster-refresh-btn" type="button" class="btn btn-primary btn-sm">Thử kết nối lại</button>
      </div>
    `;
  }

  const demo = state.clusterDemoResult;
  const nodesHtml = (cs.nodes || []).map(n => {
    const isHQ = n.branchId === 0;
    const isRemote = n.host && !['127.0.0.1', 'localhost', n.node].includes(n.host);
    const endpointLabel = isRemote ? `${escHtml(n.host)}:${n.port}` : `:${n.port}`;
    const badge = n.online
      ? `<span class="badge badge-success">ONLINE · ${endpointLabel}</span>`
      : `<span class="badge badge-crimson">OFFLINE · ${endpointLabel}</span>`;
    const c = n.counts || {};
    return `
      <article class="card cluster-node-card" data-node="${escHtml(n.node)}" style="display:flex;flex-direction:column;gap:8px;border-left:4px solid ${n.online ? (isHQ ? 'var(--brand-navy)' : 'var(--success)') : 'var(--error)'};">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="mono fw-700" style="font-size:14px;">${escHtml(n.node)}</span>
          ${badge}
        </div>
        <div class="fw-600" style="font-size:13px;">${escHtml(n.role)}${isRemote ? ` <span class="badge badge-info" style="font-size:10.5px;">Tailscale / Remote</span>` : ''}</div>
        ${n.online ? (
          isHQ
            ? `<div class="muted" style="font-size:12px;">Master Catalog: <strong>${c.products ?? 0}</strong> SKU · <strong>${c.customers ?? 0}</strong> KH · <strong>${c.transfers ?? 0}</strong> Điều chuyển</div>
               <div class="mono muted" style="font-size:11.5px;">Publication: pub_global_catalog · FDW Partitions: ${cs.fdwPartitionsCount || 0}</div>`
            : `<div class="muted" style="font-size:12px;">Orders: <strong>${c.orders ?? 0}</strong> · Tồn kho: <strong>${c.inventoryUnits ?? 0}</strong> SP (${c.inventorySkus ?? 0} SKU) · Serial: <strong>${c.serials ?? 0}</strong> · RMA: <strong>${c.warranties ?? 0}</strong></div>
               <div class="mono muted" style="font-size:11.5px;">Replica SP từ HQ: ${c.replicatedProducts ?? 0} · Sub: ${escHtml(n.subscription || 'none')}</div>`
        ) : `<div style="color:var(--error);font-size:12px;">Mất kết nối tới node ${escHtml(n.node)}</div>`}
      </article>
    `;
  }).join('');

  return `
    <div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <div>
        <h2 style="margin:0 0 4px;font-size:17px;">Kiến trúc CSDL Phân tán Lai (PostgreSQL 19 + JSONB)</h2>
        <div class="muted" style="font-size:12.5px;">
          3 Containers PostgreSQL độc lập · <strong>Logical Replication</strong> (HQ → 2 Chi nhánh) · <strong>Declarative List Partitioning + postgres_fdw</strong> (Sharding theo branch_id)
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
        ${cs.autonomyMode === 'LOCAL_AUTONOMY' ? `<span class="badge badge-warning">Local Autonomy (${cs.onlineShards || 0}/${cs.totalShards || 2} Shards độc lập)</span>` : ''}
        <span class="badge ${cs.onlineNodes === cs.totalNodes ? 'badge-success' : 'badge-warning'}">${cs.onlineNodes}/${cs.totalNodes} Nodes Hoạt động</span>
        <button id="cluster-refresh-btn" type="button" class="btn btn-outline btn-sm">Làm mới trạng thái</button>
      </div>
    </div>

    ${cs.autonomyMode === 'LOCAL_AUTONOMY' ? `
      <div class="card" style="border-left:4px solid var(--warning);background:var(--surface-low);padding:12px 16px;">
        <strong>Chế độ Tự trị Cục bộ (Local Autonomy) đang kích hoạt:</strong>
        <span class="muted" style="font-size:13px;"> ${escHtml(cs.autonomyNotice || 'pg-hq đang ngoại tuyến; các shard chi nhánh vẫn phục vụ đọc/ghi kho, đơn hàng và đăng nhập từ bản sao danh mục cục bộ.')}</span>
      </div>
    ` : ''}

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:14px;">
      ${nodesHtml}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div>
          <h3 style="margin:0;font-size:15.5px;">Kiểm chứng Truy vấn Phân tán Trực tiếp (Live SQL Demo)</h3>
          <div class="muted" style="font-size:12px;">Chạy câu lệnh SQL thực tế lên cụm 3 node PostgreSQL 19 để chứng minh Partition Pruning, FDW, Logical Replication &amp; Local Autonomy</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <select id="cluster-demo-branch" class="select-input" style="width:auto;">
            <option value="1" ${state.clusterDemoBranchId === 1 ? 'selected' : ''}>branch_id = 1 (HCM01 · pg-cn1)</option>
            <option value="2" ${state.clusterDemoBranchId === 2 ? 'selected' : ''}>branch_id = 2 (HN01 · pg-cn2)</option>
          </select>
          <button type="button" data-mode="partition_pruning" class="btn btn-primary btn-sm cluster-demo-btn">EXPLAIN Partition Pruning</button>
          <button type="button" data-mode="logical_replication" class="btn btn-navy btn-sm cluster-demo-btn">Kiểm tra Logical Replication</button>
          <button type="button" data-mode="fdw_global" class="btn btn-outline btn-sm cluster-demo-btn">Tổng hợp FDW Toàn chuỗi</button>
          <button type="button" data-mode="local_autonomy" class="btn btn-outline btn-sm cluster-demo-btn">Test Tự trị Cục bộ (Local Autonomy)</button>
        </div>
      </div>

      ${demo ? `
        <div style="padding:12px;border-radius:10px;background:var(--surface-low);border:1px solid var(--border);display:flex;flex-direction:column;gap:8px;">
          <div class="mono" style="font-size:12px;color:var(--primary);white-space:pre-wrap;">${escHtml(demo.sql || '')}</div>
          ${Array.isArray(demo.plan) && demo.plan.length ? `
            <div class="mono" style="font-size:12px;background:#0F172A;color:#86EFAC;padding:10px 12px;border-radius:8px;white-space:pre-wrap;">${demo.plan.map(l => escHtml(l)).join('\n')}</div>
          ` : ''}
          ${demo.hqProductsCount !== undefined ? `
            <div style="font-size:12.5px;">HQ Master (` + '`pg-hq`' + `): <strong>${demo.hqProductsCount}</strong> SKU ↔ Replica tại <strong>${escHtml(demo.branchNode)}</strong>: <strong>${demo.branchProductsCount}</strong> SKU</div>
          ` : ''}
          ${Array.isArray(demo.rows) ? `
            <div class="mono" style="font-size:11.5px;max-height:200px;overflow:auto;background:var(--surface-card);padding:8px;border-radius:6px;border:1px solid var(--border);">${escHtml(JSON.stringify(demo.rows, null, 2))}</div>
          ` : ''}
        </div>
      ` : `<div class="muted" style="font-size:12.5px;">Chọn một nút kiểm chứng ở trên để xem kế hoạch thực thi thực tế từ PostgreSQL 19.</div>`}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:10px;">
      <h3 style="margin:0;font-size:15.5px;">Trạng thái PostgreSQL Logical Replication (` + '`pg_stat_replication`' + `)</h3>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Subscriber</th>
              <th>Trạng thái</th>
              <th>Chế độ</th>
              <th>Sent LSN</th>
              <th>Replay LSN</th>
            </tr>
          </thead>
          <tbody class="mono">
            ${(cs.replication || []).length === 0
              ? `<tr><td colspan="5" class="text-center muted">Chưa có luồng replication đang hoạt động</td></tr>`
              : (cs.replication || []).map((r, i) => `
                <tr>
                  <td>${escHtml(r.application_name)} #${i + 1}</td>
                  <td><span class="badge badge-success">${escHtml(r.state)}</span></td>
                  <td>${escHtml(r.sync_state)}</td>
                  <td>${escHtml(r.sent_lsn || '')}</td>
                  <td>${escHtml(r.replay_lsn || '')}</td>
                </tr>
              `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    ${(() => {
      const pg = cs.polyglot || {};
      const mg = pg.mongodb || {};
      const mn = pg.minio || {};
      const dd = pg.dedup || {};
      return `
        <div class="card" style="display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <h3 style="margin:0;font-size:15.5px;">Tầng Dữ liệu Bán cấu trúc, Phi cấu trúc &amp; Hợp nhất (MongoDB 9.0 + MinIO S3 + SHA-256)</h3>
            <span class="badge ${mg.online && mn.online ? 'badge-success' : 'badge-warning'}">${mg.online && mn.online ? 'Polyglot Hợp nhất Sẵn sàng' : 'Chưa đầy đủ'}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;">
            <div class="polyglot-card" data-engine="mongodb" style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);border-left:4px solid ${mg.online ? 'var(--success)' : 'var(--error)'};">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span class="mono fw-700">MongoDB 9.0 · :27017</span>
                <span class="badge ${mg.online ? 'badge-success' : 'badge-crimson'}">${mg.online ? 'ONLINE' : 'OFFLINE'}</span>
              </div>
              <div class="muted" style="font-size:12px;">DB: <strong>${escHtml(mg.database || 'techcore_docs')}</strong> · Hồ sơ nhật ký: <strong>${mg.recordCount ?? 0}</strong> · Media Meta: <strong>${mg.mediaAssetCount ?? 0}</strong></div>
              <div class="mono muted" style="font-size:11px;margin-top:4px;">Indexes: ${escHtml((mg.indexes || []).filter(x => x !== '_id_').slice(0, 6).join(', ') || 'unstructured_fts_idx')}</div>
            </div>
            <div class="polyglot-card" data-engine="minio" style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);border-left:4px solid ${mn.online ? 'var(--success)' : 'var(--error)'};">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span class="mono fw-700">MinIO S3 · :9000</span>
                <span class="badge ${mn.online ? 'badge-success' : 'badge-crimson'}">${mn.online ? 'ONLINE' : 'OFFLINE'}</span>
              </div>
              <div class="muted" style="font-size:12px;">Bucket: <strong>${escHtml(mn.bucket || 'techcore-media')}</strong> · Objects: <strong>${mn.objectCount ?? 0}</strong> · Dung lượng: <strong>${Math.round((mn.totalBytes || 0) / 1024)} KB</strong></div>
              <div class="mono muted" style="font-size:11px;margin-top:4px;">Console UI: :${mn.consolePort || 9001} · Hash Index: media_registry(sha256)</div>
            </div>
            <div class="polyglot-card" data-engine="hashing" style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);border-left:4px solid var(--brand-navy);">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span class="mono fw-700">SHA-256 Content Deduplication</span>
                <span class="badge badge-info">HASH INDEX</span>
              </div>
              <div class="muted" style="font-size:12px;">File vật lý duy nhất: <strong>${dd.uniqueObjects ?? 0}</strong> · Tổng liên kết: <strong>${dd.totalReferences ?? 0}</strong></div>
              <div class="muted" style="font-size:11.5px;margin-top:4px;">Đã chống lưu trùng: <strong>${dd.savedDuplicates ?? 0}</strong> lượt upload trùng nội dung</div>
            </div>
          </div>
        </div>
      `;
    })()}

    ${(() => {
      const rt = state.clusterRoutines;
      const rtRes = state.clusterRoutineResult;
      const trgs = (rt && Array.isArray(rt.triggers)) ? rt.triggers : [];
      const procs = (rt && Array.isArray(rt.procedures)) ? rt.procedures : [];
      const logs = (rt && Array.isArray(rt.auditLogs)) ? rt.auditLogs : [];
      return `
        <div class="card" id="cluster-routines-card" style="display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <div>
              <h3 style="margin:0;font-size:15.5px;">Triggers &amp; Stored Procedures trực tiếp trên Cụm PostgreSQL 19</h3>
              <div class="muted" style="font-size:12px;">Truy vấn trực tiếp từ <code>pg_trigger</code> &amp; <code>pg_proc</code> trên <code>pg-hq</code> và 5 shard <code>pg-cn1..5</code></div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" data-routine="upgrade_tiers" class="btn btn-primary btn-sm cluster-routine-btn">Chạy SP Nâng hạng KH</button>
              <button type="button" data-routine="build_pc_bom" class="btn btn-navy btn-sm cluster-routine-btn">Chạy SP Build PC BOM</button>
              <button type="button" data-routine="guard_inventory" class="btn btn-outline btn-sm cluster-routine-btn">Test Trigger Tồn kho âm</button>
            </div>
          </div>

          ${rtRes ? `
            <div id="cluster-routine-output" style="padding:12px;border-radius:10px;background:var(--surface-low);border:1px solid var(--border);display:flex;flex-direction:column;gap:6px;">
              <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                <strong style="font-size:13px;color:var(--primary);">${escHtml(rtRes.routine || '')}</strong>
                <span class="badge badge-info">${escHtml(rtRes.node || '')}</span>
              </div>
              <div class="mono" style="font-size:12px;color:var(--tertiary);">${escHtml(rtRes.sql || '')}</div>
              <div style="font-size:12.5px;">${escHtml(rtRes.message || '')}</div>
              <div class="mono" style="font-size:11.5px;max-height:140px;overflow:auto;background:var(--surface);padding:8px;border-radius:6px;border:1px solid var(--border);">${escHtml(JSON.stringify(rtRes.rows || [], null, 2))}</div>
            </div>
          ` : ''}

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;">
            <div style="min-width:0;">
              <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Stored Procedures đã cài (${procs.length})</div>
              <div class="table-wrap table-navy">
                <table>
                  <thead><tr><th>Node</th><th>Stored Procedure</th><th>Tham số</th></tr></thead>
                  <tbody>
                    ${procs.length ? procs.map(p => `<tr><td class="mono">${escHtml(p.node)}</td><td class="mono fw-600" style="color:var(--tertiary);">${escHtml(p.name)}</td><td class="mono muted" style="font-size:11.5px;white-space:normal;">${escHtml(p.args || '—')}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">Đang tải từ PostgreSQL...</td></tr>'}
                  </tbody>
                </table>
              </div>
            </div>
            <div style="min-width:0;">
              <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Database Triggers đang kích hoạt (${trgs.length})</div>
              <div class="table-wrap table-navy">
                <table>
                  <thead><tr><th>Node</th><th>Trigger</th><th>Bảng</th></tr></thead>
                  <tbody>
                    ${trgs.length ? trgs.map(t => `<tr><td class="mono">${escHtml(t.node)}</td><td class="mono fw-600" style="color:var(--primary);">${escHtml(t.name)}</td><td class="mono">${escHtml(t.table_name)}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">Đang tải từ PostgreSQL...</td></tr>'}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div>
            <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Nhật ký Audit tự động từ Triggers (<code>hq_audit_logs</code> &amp; <code>shard_audit_logs</code>)</div>
            <div class="table-wrap table-navy">
              <table>
                <thead><tr><th>Node</th><th>Bảng</th><th>Mã thực thể</th><th>Sự kiện Trigger</th><th>Chi tiết JSONB</th></tr></thead>
                <tbody class="tabular">
                  ${logs.length ? logs.slice(0, 8).map(l => `<tr><td class="mono">${escHtml(l.node)}</td><td class="mono">${escHtml(l.table)}</td><td class="mono fw-600">${escHtml(l.entityId)}</td><td><span class="badge badge-info">${escHtml(l.action)}</span></td><td class="mono muted" style="font-size:11.5px;white-space:normal;">${escHtml(JSON.stringify(l.detail))}</td></tr>`).join('') : '<tr><td colspan="5" class="muted">Chưa có bản ghi audit.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    })()}

    ${(() => {
      const poly = (cs && cs.polyglot) || {};
      const mg = poly.mongodb || {};
      const rs = mg.replicaSet || {};
      const members = Array.isArray(rs.members) ? rs.members : [];
      const ob = poly.outbox || { pending: 0, done: 0, failed: 0 };
      const dedup = poly.dedup || {};
      const recRes = state.clusterReconcileResult;
      return `
        <div class="card" style="margin-top:14px;display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <div>
              <h3 style="margin:0;font-size:15.5px;">MongoDB 9.0 Replica Set (<code>${escHtml(rs.set || 'rs0')}</code>) · Transactional Outbox &amp; Đối soát Ảnh</h3>
              <div class="muted" style="font-size:12px;">
                PostgreSQL <code>media_registry</code> + <code>media_links</code> làm nguồn sự thật (SSOT), đồng bộ sang MongoDB <code>rs0</code> &amp; MinIO qua <code>media_sync_outbox</code>.
              </div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
              <span class="badge ${rs.onlineMembers >= 2 ? 'badge-success' : 'badge-warning'}">RS0: ${rs.onlineMembers || 0}/${rs.totalMembers || 3} online</span>
              <span class="badge badge-info">Outbox: ${ob.pending || 0} pending · ${ob.done || 0} done</span>
              <button id="cluster-reconcile-btn" type="button" class="btn btn-primary btn-sm">Đối soát Ảnh &amp; Outbox (Reconcile)</button>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;">
            ${members.length ? members.map(m => `
              <div style="padding:10px 12px;border-radius:8px;border:1px solid var(--border);background:var(--surface-low);display:flex;justify-content:space-between;align-items:center;gap:8px;">
                <div>
                  <div class="mono fw-600" style="font-size:12.5px;">${escHtml(m.host || '')}</div>
                  <div class="muted" style="font-size:11.5px;">readPreference: ${escHtml(rs.readPreference || 'secondaryPreferred')}</div>
                </div>
                <span class="badge ${m.state === 'PRIMARY' ? 'badge-crimson' : (m.health ? 'badge-success' : 'badge-warning')}">${escHtml(m.state || (m.health ? 'ONLINE' : 'OFFLINE'))}</span>
              </div>
            `).join('') : `<div class="muted" style="font-size:12.5px;">Đang tải trạng thái thành viên MongoDB Replica Set...</div>`}
          </div>

          <div class="muted" style="font-size:12px;">
            Khử trùng <code>SHA-256</code>: <strong>${dedup.uniqueObjects || 0}</strong> tệp duy nhất trên MinIO · <strong>${dedup.mediaLinks || dedup.totalReferences || 0}</strong> liên kết (<code>media_links</code>) · Tiết kiệm <strong>${dedup.savedDuplicates || 0}</strong> bản sao trùng.
          </div>

          ${recRes ? `
            <div id="cluster-reconcile-output" class="mono" style="font-size:11.5px;max-height:140px;overflow:auto;background:var(--surface-low);padding:10px;border-radius:8px;border:1px solid var(--border);">
              ${escHtml(JSON.stringify(recRes, null, 2))}
            </div>
          ` : ''}
        </div>
      `;
    })()}
  `;
}

function renderFederatedCardsMarkup(data, loading, query, emptyLabel = 'hồ sơ') {
  const rows = (data && Array.isArray(data.results)) ? data.results : [];
  if (loading) {
    return `<div class="muted text-center" style="padding:18px;">Đang tìm kiếm ${escHtml(emptyLabel)}...</div>`;
  }
  if (!data) {
    return `<div class="muted text-center" style="padding:18px;">Đang tải ${escHtml(emptyLabel)}...</div>`;
  }
  if (rows.length === 0) {
    return `<div class="muted text-center" style="padding:18px;">Không tìm thấy ${escHtml(emptyLabel)} nào khớp từ khóa "${escHtml(query || '')}".</div>`;
  }
  return `
    <div class="muted" style="margin-bottom:8px;font-size:12.5px;">
      Tìm thấy <strong>${rows.length}</strong> ${escHtml(emptyLabel)}
    </div>
    <div class="lookup-card-list">
      ${rows.map(r => {
        const st = r.structured || {};
        const un = r.unstructured || null;
        const media = Array.isArray(r.media) ? r.media : [];
        const isOrder = r.entityType === 'order';
        const isWarranty = r.entityType === 'warranty';

        const statusText = st.status || '';
        const statusCls = isOrder
          ? getOrderBadge(statusText)
          : (statusText === 'Đã trả khách' || statusText === 'Đã đổi mới' ? 'badge-success' : 'badge-warning');

        let productsLine = '';
        let metaBits = [];

        if (isOrder) {
          const localOrd = ORDERS.find(x => x.id === r.entityId);
          const itemsList = Array.isArray(st.items) && st.items.length
            ? st.items
            : (localOrd?.items || []).map(it => ({
                sku: it.sku,
                name: findProduct(it.sku)?.name || it.name || it.sku,
                qty: it.qty || 1
              }));
          if (st.customerName) {
            metaBits.push(`<span>Khách: <strong>${escHtml(st.customerName)}</strong>${st.customerPhone ? ` · ${escHtml(st.customerPhone)}` : ''}</span>`);
          }
          if (itemsList.length) {
            productsLine = itemsList.map(it => `${escHtml(it.name || it.sku)}${Number(it.qty) > 1 ? ` ×${it.qty}` : ''}`).join(', ');
          }
        } else if (isWarranty) {
          const sInfo = st.serial ? lookupSerialInfo(st.serial) : null;
          const prodName = st.productName || sInfo?.product?.name || '';
          if (st.customerName) {
            metaBits.push(`<span>Khách: <strong>${escHtml(st.customerName)}</strong>${st.customerPhone ? ` · ${escHtml(st.customerPhone)}` : ''}</span>`);
          }
          if (st.serial) {
            metaBits.push(`<span>Serial: <span class="mono fw-600">${escHtml(st.serial)}</span></span>`);
          }
          const parts = [];
          if (prodName) parts.push(escHtml(prodName));
          if (st.issue) parts.push(`Lỗi: ${escHtml(st.issue)}`);
          productsLine = parts.join(' · ');
        } else {
          if (st.brand) metaBits.push(`<span>Hãng: <strong>${escHtml(st.brand)}</strong></span>`);
          if (st.totalStock !== undefined) metaBits.push(`<span>Tồn kho: <strong>${st.totalStock} SP</strong></span>`);
          if (r.title) productsLine = escHtml(r.title);
        }

        const hasLog = Boolean(un && (un.summary || un.notes || (Array.isArray(un.tags) && un.tags.length)));
        const priceRight = isOrder && st.total
          ? `<span class="unified-card-total">${fmtVND(st.total)}</span>`
          : (!isOrder && !isWarranty && st.price ? `<span class="unified-card-total">${fmtVND(st.price)}</span>` : '');

        return `
          <article class="card unified-result-card" data-eid="${escHtml(r.entityId)}">
            <div class="unified-card-head">
              <div class="unified-card-id-group">
                <span class="mono fw-600" style="color:var(--tertiary);">${escHtml(r.entityId)}</span>
                <span class="badge badge-neutral">${branchCode(r.branch)}</span>
                ${statusText ? `<span class="badge ${statusCls}">${escHtml(statusText)}</span>` : ''}
              </div>
              ${priceRight}
            </div>

            ${metaBits.length ? `<div class="unified-card-meta">${metaBits.join('')}</div>` : ''}
            ${productsLine ? `<div class="unified-card-products">${productsLine}</div>` : ''}

            ${hasLog ? `
              <div class="unified-card-log">
                ${un.summary ? `<div class="fw-600">${escHtml(un.summary)}</div>` : ''}
                ${un.notes ? `<div class="muted" style="line-height:1.45;">${escHtml(un.notes)}</div>` : ''}
                ${(Array.isArray(un.tags) && un.tags.length) ? `
                  <div class="unified-card-tags">
                    ${un.tags.map(t => `<span class="badge badge-neutral" style="font-size:11px;">#${escHtml(t)}</span>`).join('')}
                  </div>
                ` : ''}
              </div>
            ` : ''}

            ${media.length ? `
              <div class="unified-card-photos">
                ${media.map((m, idx) => `
                  <a href="${escHtml(m.url)}" target="_blank" rel="noopener" class="unified-card-photo-link" title="${escHtml(m.caption || m.filename || ('Ảnh ' + (idx + 1)))}">
                    <img src="${escHtml(m.url)}" alt="${escHtml(m.caption || m.filename || 'Ảnh đính kèm')}" />
                  </a>
                `).join('')}
              </div>
            ` : ''}
          </article>
        `;
      }).join('')}
    </div>
  `;
}

function renderUnifiedResultsMarkup() {
  return renderFederatedCardsMarkup(state.unifiedResults, state.unifiedLoading, state.unifiedQuery, 'hồ sơ');
}

function renderUnified() {
  const chips = ['FurMark', 'rè quạt', 'coil-whine', 'dead-pixel', 'liquid-metal', 'di-day-trang', 'RTX 5080', 'ram-b2'];

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
        <div style="min-width:0;">
          <h2 style="margin:0 0 4px;font-size:17px;">Tra cứu hồ sơ tổng hợp</h2>
          <div class="muted" style="font-size:12.5px;">
            Tìm theo mã đơn, phiếu bảo hành, khách hàng, sản phẩm, ghi chú kỹ thuật hoặc thẻ gắn kèm.
          </div>
        </div>
        <span class="badge badge-info">Tra cứu nhanh</span>
      </div>

      <form id="unified-search-form" style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="unified-search-input" type="search" class="text-input" style="flex:1 1 200px;min-width:0;" value="${escHtml(state.unifiedQuery)}" placeholder="VD: FurMark, rè quạt, coil-whine, liquid-metal, RTX 5080..." />
        <select id="unified-type-sel" class="select-input" style="width:auto;">
          <option value="ALL" ${state.unifiedEntityType === 'ALL' ? 'selected' : ''}>Tất cả đối tượng</option>
          <option value="order" ${state.unifiedEntityType === 'order' ? 'selected' : ''}>Đơn hàng &amp; Build PC</option>
          <option value="warranty" ${state.unifiedEntityType === 'warranty' ? 'selected' : ''}>Bảo hành</option>
          <option value="product" ${state.unifiedEntityType === 'product' ? 'selected' : ''}>Sản phẩm / Linh kiện</option>
        </select>
        <button id="unified-search-btn" type="submit" class="btn btn-primary btn-sm">Tra cứu</button>
      </form>

      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
        <span class="muted" style="font-size:12px;">Gợi ý nhanh:</span>
        ${chips.map(c => `<button type="button" data-uq="${escHtml(c)}" class="btn btn-outline btn-sm unified-chip" style="padding:3px 10px;font-size:12px;">${escHtml(c)}</button>`).join('')}
        <button type="button" data-uq="" class="btn btn-outline btn-sm unified-chip" style="padding:3px 10px;font-size:12px;">Tất cả hồ sơ</button>
      </div>
    </div>

    <div id="unified-results-zone" style="margin-top:12px;">
      ${renderUnifiedResultsMarkup()}
    </div>
  `;
}

function renderPartners() {
  const q = state.searchPartner.trim().toLowerCase();
  const isCust = state.partnerSubTab === 'customers';
  const custRows = CUSTOMERS.filter(c => !q || c.id.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) || c.phone.includes(q));
  const suppRows = SUPPLIERS.filter(s => !q || s.id.toLowerCase().includes(q) || s.name.toLowerCase().includes(q) || s.taxCode.includes(q));
  const scopedPOs = state.branch === 'ALL' ? PURCHASE_ORDERS : PURCHASE_ORDERS.filter(p => p.branch === state.branch);
  const canDelCust = canPerform('delete-customers');
  const canManageSup = canPerform('manage-suppliers');
  const canImport = canPerform('import-stock');

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <button data-sub="customers" type="button" class="btn btn-sm partner-sub-btn ${isCust ? 'btn-primary' : 'btn-outline'}">Khách hàng (${CUSTOMERS.length})</button>
          <button data-sub="suppliers" type="button" class="btn btn-sm partner-sub-btn ${!isCust ? 'btn-primary' : 'btn-outline'}">Nhà cung cấp &amp; Nhập kho (${SUPPLIERS.length})</button>
          <input id="partner-search" type="search" class="text-input" style="max-width:260px;" value="${escHtml(state.searchPartner)}" placeholder="${isCust ? 'Tìm tên, SĐT, mã KH...' : 'Tìm tên NCC, mã số thuế...'}" />
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          ${isCust
            ? `<button id="add-customer-btn" type="button" class="btn btn-primary btn-sm">+ Thêm khách hàng</button>`
            : `${canManageSup ? `<button id="add-supplier-btn" type="button" class="btn btn-outline btn-sm">+ Thêm nhà cung cấp</button>` : ''}${canImport ? `<button id="open-import-btn" type="button" class="btn btn-primary btn-sm">+ Tạo phiếu nhập kho</button>` : ''}`
          }
        </div>
      </div>

      ${isCust ? `
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã KH</th><th>Họ tên khách hàng</th><th>Số điện thoại</th><th>Email</th><th>Hạng thành viên</th><th class="text-center">Số đơn</th><th class="text-right">Tổng chi tiêu</th><th class="text-right">Thao tác</th></tr>
            </thead>
            <tbody class="tabular">
              ${custRows.map(c => {
                const cOrders = ORDERS.filter(o => o.customerId === c.id && o.status !== 'Đã hủy');
                const spent = cOrders.reduce((sum, o) => sum + orderTotal(o), 0);
                return `
                  <tr>
                    <td class="mono muted">${c.id}</td>
                    <td class="fw-600">${c.name}</td>
                    <td>${c.phone}</td>
                    <td class="muted">${c.email}</td>
                    <td><span class="badge ${c.tier.includes('VIP') || c.tier === 'Vàng' || c.tier === 'Kim Cương' ? 'badge-crimson' : 'badge-neutral'}">${c.tier}</span></td>
                    <td class="text-center fw-600">${cOrders.length}</td>
                    <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(spent)}</td>
                    <td class="text-right">
                      <div style="display:inline-flex;gap:4px;">
                        <button data-edit-cust="${c.id}" type="button" class="icon-btn edit-cust-btn" title="Sửa khách hàng" aria-label="Sửa khách hàng"><span class="material-symbols-outlined" style="font-size:17px;">edit</span></button>
                        ${canDelCust ? `<button data-del-cust="${c.id}" type="button" class="icon-btn del-cust-btn" title="Xóa khách hàng" aria-label="Xóa khách hàng" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>` : ''}
                      </div>
                    </td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      ` : `
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã NCC</th><th>Tên nhà cung cấp</th><th>Mã số thuế</th><th>SĐT &amp; Email</th><th>Địa chỉ kho</th>${canManageSup ? '<th class="text-right">Thao tác</th>' : ''}</tr>
            </thead>
            <tbody>
              ${suppRows.map(s => `
                <tr>
                  <td class="mono muted">${s.id}</td>
                  <td class="fw-600">${s.name}</td>
                  <td class="mono">${s.taxCode}</td>
                  <td><div>${s.phone}</div><div class="muted">${s.email}</div></td>
                  <td class="muted">${s.address}</td>
                  ${canManageSup ? `
                    <td class="text-right">
                      <div style="display:inline-flex;gap:4px;">
                        <button data-edit-sup="${s.id}" type="button" class="icon-btn edit-sup-btn" title="Sửa nhà cung cấp" aria-label="Sửa nhà cung cấp"><span class="material-symbols-outlined" style="font-size:17px;">edit</span></button>
                        <button data-del-sup="${s.id}" type="button" class="icon-btn del-sup-btn" title="Xóa nhà cung cấp" aria-label="Xóa nhà cung cấp" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>
                      </div>
                    </td>
                  ` : ''}
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;padding-top:6px;">
          <h3 style="margin:0;font-size:15px;font-weight:600;">Lịch sử Phiếu nhập kho (PhieuNhapKho)</h3>
          <span class="muted">${scopedPOs.length} phiếu gần đây</span>
        </div>
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã PN</th><th>Chi nhánh nhập</th><th>Nhà cung cấp</th><th>Linh kiện nhập</th><th>Ngày nhập</th><th class="text-right">Tổng giá trị</th></tr>
            </thead>
            <tbody class="tabular">
              ${scopedPOs.map(po => {
                const sup = findSupplier(po.supplierId);
                const total = po.items.reduce((s, i) => s + i.qty * i.cost, 0);
                return `
                  <tr>
                    <td class="mono fw-600">${po.id}</td>
                    <td>${branchCode(po.branch)}</td>
                    <td class="fw-600">${sup ? sup.name : po.supplierId}</td>
                    <td>${po.items.map(i => `${findProduct(i.sku)?.name || i.sku} (x${i.qty})`).join(', ')}</td>
                    <td class="muted">${po.date}</td>
                    <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(total)}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      `}
    </div>
  `;
}

function renderBranches() {
  const scopedStaff = state.branch === 'ALL' ? STAFF : STAFF.filter(s => s.branch === state.branch);
  const canManageBr = canPerform('manage-branches');
  return `
    <div class="grid-2">
      ${BRANCHES.map(b => {
        const rev = getLiveRevenueSeries(b.id).totalTr;
        const liveStaffCnt = STAFF.filter(s => s.branch === b.id).length;
        return `
          <div class="card" style="${state.branch === b.id ? 'border-color: var(--brand-crimson);' : ''}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <span class="mono fw-600" style="color:var(--primary);">${b.code}</span>
              <div style="display:inline-flex;align-items:center;gap:6px;">
                <span class="badge ${b.status === 'Hoạt động' ? 'badge-success' : (b.status === 'Tạm đóng' ? 'badge-crimson' : 'badge-warning')}">${b.status}</span>
                ${canManageBr ? `<button data-edit-branch="${b.id}" type="button" class="btn btn-outline btn-sm edit-branch-btn">Sửa</button>` : ''}
              </div>
            </div>
            <div class="fw-600" style="font-size:16px;margin-top:6px;">Showroom ${b.name}</div>
            <div class="muted" style="margin-bottom:12px;">${b.address}</div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding-top:10px;border-top:1px solid var(--border);font-size:12.5px;">
              <div><div class="muted">Quản lý</div><div class="fw-600">${b.manager}</div></div>
              <div><div class="muted">Nhân sự</div><div class="fw-600 tabular">${Math.max(b.staffCount, liveStaffCnt)} người</div></div>
              <div><div class="muted">DT tuần</div><div class="fw-600 tabular" style="color:var(--primary);">${fmtTrieu(rev)}</div></div>
            </div>
          </div>
        `;
      }).join('')}
    </div>

    <div class="card card-flush">
      <div class="card-head-navy" style="gap:10px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:16px;font-weight:600;">Danh sách Nhân sự &amp; Kỹ thuật viên (${branchName(state.branch)})</h2>
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="mono" style="font-size:12px;color:#CBD5E1;">${scopedStaff.length} nhân sự</span>
          ${canManageBr ? `<button id="add-staff-btn" type="button" class="btn btn-primary btn-sm">+ Thêm nhân sự</button>` : ''}
        </div>
      </div>
      <div class="table-wrap" style="border:none;border-radius:0;">
        <table>
          <thead>
            <tr><th>Mã NV</th><th>Họ và tên</th><th>Chức vụ</th><th>Chi nhánh</th><th>Ca làm việc</th><th class="text-right">Hiệu suất</th>${canManageBr ? '<th class="text-right">Thao tác</th>' : ''}</tr>
          </thead>
          <tbody>
            ${scopedStaff.map(s => `
              <tr>
                <td class="mono muted">${s.id}</td>
                <td><div class="fw-600">${s.name} ${s.hasAccount ? '<span class="badge badge-success" style="font-size:10.5px;">Có TK</span>' : ''}</div><div class="muted" style="font-size:11.5px;">${s.email || ''}</div></td>
                <td>${s.role}</td>
                <td>${branchCode(s.branch)}</td>
                <td class="muted">${s.shift}</td>
                <td class="text-right fw-600" style="color:var(--success);">${s.performance}</td>
                ${canManageBr ? `
                  <td class="text-right">
                    <div style="display:inline-flex;gap:4px;">
                      <button data-edit-staff="${s.id}" type="button" class="icon-btn edit-staff-btn" title="Sửa nhân sự" aria-label="Sửa nhân sự"><span class="material-symbols-outlined" style="font-size:17px;">edit</span></button>
                      <button data-del-staff="${s.id}" type="button" class="icon-btn del-staff-btn" title="Xóa nhân sự" aria-label="Xóa nhân sự" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>
                    </div>
                  </td>
                ` : ''}
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

async function runWarrantyLookup() {
  const input = document.getElementById('rma-global-q');
  const box = document.getElementById('rma-global-results');
  const q = (input?.value || '').trim();
  if (!box) return;
  if (q.length < 4) {
    box.innerHTML = '<div class="muted">Nhập đủ mã phiếu, số Serial hoặc số điện thoại.</div>';
    return;
  }
  box.innerHTML = '<div class="muted">Đang tra cứu...</div>';
  try {
    const res = await fetch('/api/warranty-lookup?q=' + encodeURIComponent(q), { headers: adminAuthHeaders() });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error();
    const row = cells => `<tr>${cells.map(c => `<td>${c}</td>`).join('')}</tr>`;
    const table = (head, rows) => `<div class="table-wrap"><table><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
    const who = x => `${escHtml(x.customerName)}<div class="muted">${escHtml(x.phone)}</div>`;
    const name = sku => escHtml(findProduct(sku)?.name || sku);
    let html = '';
    if (data.tickets.length) {
      const renderPhotos = (photos) => {
        if (!Array.isArray(photos) || !photos.length) return '<span class="muted">Chưa có ảnh</span>';
        return `<div class="lookup-photo-strip">${photos.map((p, idx) => `
          <a href="${escHtml(p.url)}" target="_blank" rel="noopener" title="${escHtml(p.caption || p.filename || ('Ảnh ' + (idx + 1)))}">
            <img src="${escHtml(p.url)}" alt="${escHtml(p.caption || 'Ảnh bảo hành')}" class="lookup-photo-thumb" />
          </a>
        `).join('')}</div>`;
      };
      html += '<div class="fw-600">Phiếu bảo hành</div>' + table(['Mã phiếu', 'Serial', 'Khách hàng', 'Lỗi', 'Nơi tiếp nhận', 'Tiến độ', 'Ảnh thiết bị'],
        data.tickets.map(t => row([escHtml(t.id), escHtml(t.serial), who(t), escHtml(t.issue), 'CN-' + escHtml(t.branch), escHtml(t.status), renderPhotos(t.photos)])).join(''));
    }
    if (data.devices.length) {
      html += '<div class="fw-600">Thiết bị đã mua</div>' + table(['Serial', 'Sản phẩm', 'Khách hàng', 'Đơn hàng', 'Nơi bán', 'Hạn bảo hành'],
        data.devices.map(d => row([escHtml(d.serial), name(d.sku), who(d), escHtml(d.orderId), 'CN-' + escHtml(d.branch), escHtml(d.warrantyEnd || '')])).join(''));
    }
    if (!html) html = '<div class="muted">Không tìm thấy trong toàn hệ thống.</div>';
    if (data.offlineBranches.length) html += `<div class="muted">Chưa hỏi được chi nhánh: ${data.offlineBranches.map(escHtml).join(', ')}.</div>`;
    box.innerHTML = html;
  } catch (_) {
    box.innerHTML = '<div class="muted">Không tra cứu được lúc này. Vui lòng thử lại.</div>';
  }
}

function renderWarranty() {
  const filtered = WARRANTIES.filter(w => {
    const info = lookupSerialInfo(w.serial);
    const cust = findCustomer(w.customerId) || info?.customer;
    const matchBranch = state.branch === 'ALL' || w.branch === state.branch;
    const fields = [
      w.id, w.serial, w.issue, w.status, w.branch, w.customerId,
      cust?.name, cust?.phone, cust?.email,
      info?.sku, info?.orderId, info?.product?.name, info?.product?.brand, info?.product?.category
    ];
    const matchQ = matchesMultiWordQuery(state.searchWarranty, fields);
    return matchBranch && matchQ;
  });

  const soldSerials = SERIALS.filter(s => s.status === 'DaBan' || s.status === 'BaoHanh');
  const canDelRma = canPerform('delete-warranty');
  const rmaStatuses = ['Đang kiểm tra', 'Gửi hãng', 'Đã đổi mới', 'Đã trả khách'];
  const queuedPhotos = Array.isArray(state.queuedWarrantyPhotos) ? state.queuedWarrantyPhotos : [];
  const pendingQueued = queuedPhotos.filter(p => p.status === 'pending' || p.status === 'syncing');
  const rejectedQueued = queuedPhotos.filter(p => p.status === 'rejected');
  const syncedQueued = queuedPhotos.filter(p => p.status === 'synced');

  const queueCardHtml = queuedPhotos.length ? `
    <div class="card" style="display:flex;flex-direction:column;gap:10px;margin-bottom:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="fw-600">Ảnh bảo hành chờ gửi trên máy</span>
          ${pendingQueued.length ? `<span class="badge badge-warning">${pendingQueued.length} chờ gửi</span>` : ''}
          ${rejectedQueued.length ? `<span class="badge badge-crimson">${rejectedQueued.length} bị từ chối</span>` : ''}
          ${syncedQueued.length ? `<span class="badge badge-success">${syncedQueued.length} đã gửi xong</span>` : ''}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${pendingQueued.length ? `<button id="admin-sync-warr-photos-btn" type="button" class="btn btn-primary btn-sm" ${state.warrantyPhotoSyncBusy ? 'disabled' : ''}>Gửi ảnh chờ ngay</button>` : ''}
          ${syncedQueued.length ? `<button id="admin-clear-synced-warr-photos-btn" type="button" class="btn btn-outline btn-sm">Xóa mục đã gửi xong</button>` : ''}
        </div>
      </div>
      <div class="admin-warr-queue-list">
        ${[...rejectedQueued, ...pendingQueued, ...syncedQueued].map(ph => {
          const thumb = ph.blob instanceof Blob ? makeAdminPhotoBlobUrl(ph.blob) : (ph.serverUrl || '');
          return `
            <div class="admin-warr-queue-item ${ph.status === 'rejected' ? 'is-rejected' : ''}">
              ${thumb ? `<img src="${escHtml(thumb)}" alt="${escHtml(ph.filename)}" class="lookup-photo-thumb" />` : ''}
              <div style="flex:1;min-width:0;">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <span class="mono fw-600">${escHtml(ph.warrantyId)}</span>
                  <span class="muted" style="font-size:12px;">${escHtml(branchCode(ph.branch))} · ${escHtml(ph.filename || 'Ảnh bảo hành')}</span>
                  ${adminQueueStatusBadge(ph.status, ph.hqSynced)}
                </div>
                ${ph.caption ? `<div class="muted" style="font-size:12px;">${escHtml(ph.caption)}</div>` : ''}
                ${ph.status === 'rejected' && ph.lastError ? `<div style="color:var(--primary);font-size:12px;margin-top:2px;">${escHtml(ph.lastError)}</div>` : ''}
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                ${ph.status === 'rejected' ? `<button type="button" class="btn btn-outline btn-sm admin-retry-warr-photo-btn" data-pid="${escHtml(ph.id)}">Thử lại</button>` : ''}
                ${ph.status === 'rejected' ? `<button type="button" class="btn btn-outline btn-sm admin-del-warr-photo-btn" data-pid="${escHtml(ph.id)}" style="color:var(--primary);">Xóa</button>` : ''}
              </div>
            </div>
          `;
        }).join('')}
      </div>
    </div>
  ` : '';

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:10px;margin-bottom:14px;">
      <div class="fw-600">Tra cứu toàn hệ thống (chỉ xem)</div>
      <div class="toolbar-filters">
        <input id="rma-global-q" type="search" class="text-input" style="max-width:340px;" placeholder="Mã phiếu, Serial hoặc số điện thoại" onkeydown="if (event.key === 'Enter') runWarrantyLookup()" />
        <button type="button" class="btn btn-outline btn-sm" onclick="runWarrantyLookup()">Tra cứu</button>
      </div>
      <div id="rma-global-results" style="display:flex;flex-direction:column;gap:8px;"></div>
    </div>
    ${queueCardHtml}
    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <input id="rma-search" type="search" class="text-input" style="max-width:340px;" value="${escHtml(state.searchWarranty)}" placeholder="Tra cứu mã RMA, Serial, SĐT khách, linh kiện..." />
        </div>
        <button id="new-rma-btn" type="button" class="btn btn-primary btn-sm">+ Tiếp nhận bảo hành (Tra cứu Serial)</button>
      </div>

      <div class="muted">
        Serial đã xuất bán có thể thử tra cứu ngay: ${soldSerials.slice(0, 4).map(s => `<span class="mono fw-600" style="color:var(--tertiary);">${s.serial}</span>`).join(' · ')}
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr><th>Mã phiếu</th><th>Số Serial</th><th>Linh kiện &amp; Lỗi</th><th>Khách hàng</th><th>CN tiếp nhận</th><th>Hạn BH</th><th>Ảnh đính kèm</th><th>Tiến độ</th>${canDelRma ? '<th class="text-right">Xóa</th>' : ''}</tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="${canDelRma ? 9 : 8}" class="text-center muted" style="padding:28px;">Không tìm thấy phiếu bảo hành khớp từ khóa.</td></tr>` : filtered.map(w => {
              const sInfo = lookupSerialInfo(w.serial);
              const cust = findCustomer(w.customerId);
              const srvPhotos = Array.isArray(w.photos) ? w.photos : [];
              const locPending = queuedPhotos.filter(p => p.warrantyId === w.id && (p.status === 'pending' || p.status === 'syncing')).length;
              const locRej = queuedPhotos.filter(p => p.warrantyId === w.id && p.status === 'rejected').length;
              return `
                <tr>
                  <td class="mono fw-600">${w.id}</td>
                  <td class="mono">${w.serial}</td>
                  <td><div class="fw-600">${sInfo?.product?.name || w.serial}</div><div class="muted">${w.issue}</div></td>
                  <td><div class="fw-600">${cust ? cust.name : w.customerId}</div><div class="muted">${cust ? cust.phone : ''}</div></td>
                  <td>${branchCode(w.branch)}</td>
                  <td>${sInfo?.warrantyEnd || '-'}</td>
                  <td>
                    <div class="rma-table-photo-cell">
                      ${srvPhotos.slice(0, 2).map((p, idx) => `
                        <a href="${escHtml(p.url)}" target="_blank" rel="noopener" title="${escHtml(p.caption || p.filename || ('Ảnh ' + (idx + 1)))}">
                          <img src="${escHtml(p.url)}" alt="${escHtml(p.caption || 'Ảnh bảo hành')}" class="rma-table-thumb" />
                        </a>
                      `).join('')}
                      <button type="button" data-wid="${escHtml(w.id)}" class="btn btn-outline btn-sm open-rma-photos-btn">Ảnh (${srvPhotos.length})</button>
                      ${locPending > 0 ? `<span class="badge badge-warning">+${locPending} chờ</span>` : ''}
                      ${locRej > 0 ? `<span class="badge badge-crimson">${locRej} lỗi</span>` : ''}
                    </div>
                  </td>
                  <td>
                    <select data-rma-id="${w.id}" class="select-input rma-status-sel" style="min-width:140px;padding:4px 8px;font-size:12px;">
                      ${rmaStatuses.map(st => `<option value="${st}" ${w.status === st ? 'selected' : ''}>${st}</option>`).join('')}
                    </select>
                  </td>
                  ${canDelRma ? `<td class="text-right"><button data-del-rma="${w.id}" type="button" class="icon-btn del-rma-btn" title="Xóa phiếu RMA" aria-label="Xóa phiếu RMA" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button></td>` : ''}
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:12px;margin-top:14px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
        <div style="min-width:0;">
          <h3 style="margin:0 0 4px;font-size:15.5px;">Tra cứu Hồ sơ Bảo hành &amp; Triệu chứng Lỗi</h3>
          <div class="muted" style="font-size:12.5px;">
            Tìm theo mã phiếu, số Serial, khách hàng, triệu chứng lỗi hoặc ghi chú kỹ thuật kèm ảnh thiết bị.
          </div>
        </div>
        <span class="badge badge-warning">Hồ sơ bảo hành</span>
      </div>

      <form id="warranty-unified-form" style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="warranty-unified-input" type="search" class="text-input" style="flex:1 1 200px;min-width:0;" value="${escHtml(state.warrantyLogQuery)}" placeholder="VD: rè quạt, coil-whine, dead-pixel, liquid-metal, ram-b2, SN-NV4070S..." />
        <button id="warranty-unified-btn" type="submit" class="btn btn-primary btn-sm">Tra cứu bảo hành</button>
      </form>

      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
        <span class="muted" style="font-size:12px;">Triệu chứng thường gặp:</span>
        ${['rè quạt', 'coil-whine', 'dead-pixel', 'liquid-metal', 'ram-b2'].map(c => `<button type="button" data-wq="${escHtml(c)}" class="btn btn-outline btn-sm warranty-unified-chip" style="padding:3px 10px;font-size:12px;">${escHtml(c)}</button>`).join('')}
        <button type="button" data-wq="" class="btn btn-outline btn-sm warranty-unified-chip" style="padding:3px 10px;font-size:12px;">Tất cả hồ sơ bảo hành</button>
      </div>

      <div id="warranty-unified-results-zone">
        ${renderFederatedCardsMarkup(state.warrantyLogResults, state.warrantyLogLoading, state.warrantyLogQuery, 'hồ sơ bảo hành')}
      </div>
    </div>
  `;
}

// =============================================================================
// Modals (Transfer, POS, Import, Add Customer, Add Product, Stock/Serial, Order, RMA)
// =============================================================================

function openTransferModal() {
  if (!canPerform('transfer-stock')) {
    showToast('Vai trò hiện tại không có quyền điều chuyển kho!', 'error');
    return;
  }
  let transferRequestId = genClientRequestId('tr');
  openModal('Điều chuyển kho liên chi nhánh', `
    <form id="transfer-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh xuất kho</label><select name="from" class="select-input">${BRANCHES.map(b => `<option value="${b.id}">${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Chi nhánh nhận hàng</label><select name="to" class="select-input">${BRANCHES.map((b, i) => `<option value="${b.id}" ${i === 1 ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Sản phẩm điều chuyển</label><select name="sku" class="select-input" data-search="Gõ mã hàng hoặc tên sản phẩm để tìm...">${PRODUCTS.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Số lượng</label><input name="qty" type="number" min="1" max="50" value="2" class="text-input" /></div>
      </div>
      <div class="field-group">
        <label class="field-label">Trạng thái ban đầu</label>
        <select name="initStatus" class="select-input">
          <option value="Đang vận chuyển">Đang vận chuyển (Xuất kho đi, chờ chi nhánh nhận bấm Nhận hàng)</option>
          <option value="Chờ duyệt">Chờ duyệt (Tạo yêu cầu trước, chưa trừ kho)</option>
          <option value="Đã nhập kho">Đã nhập kho ngay (Hoàn tất 2 đầu)</option>
        </select>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xác nhận điều chuyển</button>
      </div>
    </form>
  `);
  document.getElementById('transfer-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const from = fd.get('from'), to = fd.get('to'), sku = fd.get('sku');
    const initStatus = fd.get('initStatus') || 'Đang vận chuyển';
    const qty = Math.max(1, parseInt(fd.get('qty'), 10) || 1);
    if (from === to) { showToast('Chi nhánh xuất và nhận phải khác nhau!', 'error'); return; }
    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;

    trackPendingOp((async () => {
      try {
        const res = await callBackendApi('/api/transfers', {
          method: 'POST',
          body: JSON.stringify({ from, to, sku, qty, initStatus, clientRequestId: transferRequestId })
        });
        if (res.offline) {
          if (initStatus !== 'Chờ duyệt' && getStock(sku, from) < qty) { showToast(`Kho ${branchCode(from)} chỉ còn ${getStock(sku, from)} SP!`, 'error'); return; }
          if (initStatus !== 'Chờ duyệt') {
            INVENTORY[sku][from] -= qty;
            if (initStatus === 'Đã nhập kho') {
              INVENTORY[sku][to] = (INVENTORY[sku][to] || 0) + qty;
            }
            let moved = 0;
            for (const s of SERIALS) {
              if (s.sku === sku && s.branch === from && s.status === 'TrongKho' && moved < qty) {
                if (initStatus === 'Đã nhập kho') s.branch = to;
                else s.status = 'DangChuyen';
                moved++;
              }
            }
          }
          TRANSFERS.unshift({ id: 'DC-1128-' + (TRANSFERS.length + 10), from, to, sku, qty, time: 'Vừa xong', status: initStatus });
          pushToBridge();
          closeModal(); render(); showToast(`Đã điều chuyển ${qty} ${sku} từ ${branchCode(from)} → ${branchCode(to)} (${initStatus})`);
          return;
        }
        if (!res.ok) {
          showToast(res.error || 'Điều chuyển kho thất bại!', 'error');
          await refreshAdminStateFromBackend();
          render();
          return;
        }
        transferRequestId = genClientRequestId('tr');
        await refreshAdminStateFromBackend();
        closeModal(); render();
        if (res.data?.partial || res.data?.stuck) {
          showToast('Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu.', 'warning');
        } else {
          showToast(`Đã điều chuyển ${qty} ${sku} từ ${branchCode(from)} → ${branchCode(to)} (${res.data?.transfer?.status || initStatus})`);
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    })());
  };
}

function openPOSModal() {
  if (!canPerform('create-pos')) {
    showToast(`Vai trò "${ROLE_LABELS[state.activeRole]}" không có quyền tạo đơn POS!`, 'error');
    return;
  }
  const staffBranch = String(state.sessionStaff?.branch || 'ALL').toUpperCase();
  const branchLocked = staffBranch && staffBranch !== 'ALL';
  const defaultBranch = branchLocked ? staffBranch : (state.branch === 'ALL' ? 'HCM01' : state.branch);
  const posLines = [{ sku: PRODUCTS[0]?.sku || 'GPU-NV4070S', qty: 1 }];
  const posBranches = branchLocked ? BRANCHES.filter(b => b.id === staffBranch) : BRANCHES;

  openModal('Tạo đơn bán hàng / Build PC', `
    <form id="pos-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh bán</label><select id="pos-branch-sel" name="branch" class="select-input" ${branchLocked ? 'disabled' : ''}>${posBranches.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Loại đơn</label><select name="orderType" class="select-input"><option>Bán lẻ</option><option>Build PC</option><option>Doanh nghiệp</option></select></div>
      </div>

      <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);display:flex;flex-direction:column;gap:10px;">
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="fw-600" style="font-size:13px;">Thông tin khách hàng</span>
            <span id="pos-cust-badge" class="badge badge-neutral">Khách mới (mặc định)</span>
            <button id="pos-reset-cust-btn" type="button" class="btn btn-outline btn-sm hidden">Nhập khách mới</button>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex:1;justify-content:flex-end;min-width:220px;">
            <input id="pos-cust-query" type="text" class="text-input" style="max-width:190px;padding:6px 8px;font-size:12px;" placeholder="SĐT, tên hoặc mã KH..." />
            <button id="pos-find-cust-btn" type="button" class="btn btn-outline btn-sm">Tìm khách hàng</button>
          </div>
        </div>
        <div id="pos-cust-results" class="hidden" style="display:flex;flex-direction:column;gap:6px;"></div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Họ tên khách hàng *</label><input id="pos-cust-name" name="custName" required placeholder="VD: Trần Anh Khoa" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Số điện thoại *</label><input id="pos-cust-phone" name="custPhone" required placeholder="09xx xxx xxx" class="text-input" /></div>
        </div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Email</label><input id="pos-cust-email" name="custEmail" type="email" placeholder="email@domain.com" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Hạng thành viên</label><select id="pos-cust-tier" name="custTier" class="select-input"><option>Thành viên</option><option>Bạc</option><option>Vàng</option><option>VIP / Doanh nghiệp</option></select></div>
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span class="fw-600" style="font-size:13px;">Danh sách linh kiện xuất bán</span>
          <button id="pos-add-line-btn" type="button" class="btn btn-outline btn-sm">+ Thêm sản phẩm</button>
        </div>
        <div id="pos-lines-wrap" style="display:flex;flex-direction:column;gap:8px;"></div>
        <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--border);padding-top:8px;">
          <span class="muted">Tạm tính hóa đơn POS</span>
          <span id="pos-live-total" class="fw-600 tabular" style="font-size:16px;color:var(--primary);">0₫</span>
        </div>
      </div>

      <div class="field-group"><label class="field-label">Thanh toán</label><select name="paymentMethod" class="select-input"><option>Chuyển khoản</option><option>Tiền mặt</option><option>Thẻ / Trả góp</option></select></div>

      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xuất hóa đơn &amp; Cấp Serial</button>
      </div>
    </form>
  `);

  const branchSel = document.getElementById('pos-branch-sel');
  const linesWrap = document.getElementById('pos-lines-wrap');
  const liveTotalEl = document.getElementById('pos-live-total');

  const renderPosLines = () => {
    const brId = branchSel.value;
    linesWrap.innerHTML = posLines.map((ln, idx) => {
      const avail = getStock(ln.sku, brId);
      return `
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <select data-pos-sku="${idx}" class="select-input pos-line-sku" data-search="Gõ tên sản phẩm để tìm..." style="flex:1 1 220px;">
            ${PRODUCTS.map(p => `<option value="${p.sku}" ${p.sku === ln.sku ? 'selected' : ''}>${p.name} (${fmtVND(p.price)} · Tồn ${getStock(p.sku, brId)})</option>`).join('')}
          </select>
          <input data-pos-qty="${idx}" type="number" min="1" max="${Math.max(1, avail)}" value="${ln.qty}" class="text-input tabular pos-line-qty" style="width:72px;" />
          ${posLines.length > 1 ? `<button type="button" data-pos-rm="${idx}" class="icon-btn pos-rm-line" aria-label="Xóa dòng" style="color:var(--primary);">&times;</button>` : ''}
        </div>
      `;
    }).join('');
    const total = posLines.reduce((s, ln) => s + (findProduct(ln.sku)?.price || 0) * (ln.qty || 1), 0);
    liveTotalEl.textContent = fmtVND(total);

    linesWrap.querySelectorAll('.pos-line-sku').forEach(el => {
      el.onchange = () => { posLines[Number(el.dataset.posSku)].sku = el.value; renderPosLines(); };
    });
    linesWrap.querySelectorAll('.pos-line-qty').forEach(el => {
      el.oninput = () => { posLines[Number(el.dataset.posQty)].qty = Math.max(1, parseInt(el.value, 10) || 1); liveTotalEl.textContent = fmtVND(posLines.reduce((s, ln) => s + (findProduct(ln.sku)?.price || 0) * ln.qty, 0)); };
    });
    linesWrap.querySelectorAll('.pos-rm-line').forEach(btn => {
      btn.onclick = () => { posLines.splice(Number(btn.dataset.posRm), 1); renderPosLines(); };
    });
  };
  branchSel.onchange = renderPosLines;
  document.getElementById('pos-add-line-btn').onclick = () => {
    const unused = PRODUCTS.find(p => !posLines.some(l => l.sku === p.sku)) || PRODUCTS[0];
    posLines.push({ sku: unused.sku, qty: 1 });
    renderPosLines();
  };
  renderPosLines();

  let selectedCustomerId = null;
  const queryEl = document.getElementById('pos-cust-query');
  const resultsEl = document.getElementById('pos-cust-results');
  const badgeEl = document.getElementById('pos-cust-badge');
  const resetBtn = document.getElementById('pos-reset-cust-btn');
  const nameEl = document.getElementById('pos-cust-name');
  const phoneEl = document.getElementById('pos-cust-phone');
  const emailEl = document.getElementById('pos-cust-email');
  const tierEl = document.getElementById('pos-cust-tier');

  const applyCustomer = (c) => {
    selectedCustomerId = c.id;
    nameEl.value = c.name;
    phoneEl.value = c.phone;
    emailEl.value = c.email === '-' ? '' : (c.email || '');
    tierEl.value = c.tier;
    badgeEl.textContent = `Khách hàng cũ · ${c.id}`;
    badgeEl.className = 'badge badge-success';
    resetBtn.classList.remove('hidden');
    resultsEl.classList.add('hidden');
    resultsEl.innerHTML = '';
  };

  resetBtn.onclick = () => {
    selectedCustomerId = null;
    nameEl.value = ''; phoneEl.value = ''; emailEl.value = ''; tierEl.value = 'Thành viên';
    badgeEl.textContent = 'Khách mới (mặc định)';
    badgeEl.className = 'badge badge-neutral';
    resetBtn.classList.add('hidden');
  };

  const runCustomerSearch = () => {
    const q = queryEl.value.trim().toLowerCase();
    const normQ = q.replace(/\s+/g, '');
    const matches = CUSTOMERS.filter(c =>
      !q || c.id.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) || c.phone.replace(/\s+/g, '').includes(normQ)
    );
    resultsEl.classList.remove('hidden');
    if (matches.length === 0) {
      resultsEl.innerHTML = `<div class="muted" style="padding:6px 8px;background:var(--surface);border:1px solid var(--border);border-radius:6px;">Không tìm thấy khách cũ — vui lòng nhập mới bên dưới.</div>`;
      return;
    }
    if (matches.length === 1 && q) {
      applyCustomer(matches[0]);
      showToast(`Đã chọn khách hàng cũ ${matches[0].name} (${matches[0].id})`);
      return;
    }
    resultsEl.innerHTML = matches.slice(0, 5).map(c => `
      <button type="button" data-cid="${c.id}" class="pos-pick-cust btn btn-outline btn-sm" style="justify-content:space-between;width:100%;">
        <span><span class="fw-600">${c.name}</span> · <span class="muted">${c.phone}</span></span>
        <span class="badge badge-info">${c.id} · ${c.tier}</span>
      </button>
    `).join('');
    resultsEl.querySelectorAll('.pos-pick-cust').forEach(btn => {
      btn.onclick = () => { const picked = findCustomer(btn.dataset.cid); if (picked) applyCustomer(picked); };
    });
  };

  document.getElementById('pos-find-cust-btn').onclick = runCustomerSearch;
  queryEl.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); runCustomerSearch(); } };

  let posRequestId = genClientRequestId('pos');
  let posSubmitting = false;

  document.getElementById('pos-form').onsubmit = (e) => {
    e.preventDefault();
    if (posSubmitting) return;
    const fd = new FormData(e.target);
    const branch = branchLocked ? staffBranch : (fd.get('branch') || branchSel.value);

    const groupedQty = {};
    for (const ln of posLines) {
      groupedQty[ln.sku] = (groupedQty[ln.sku] || 0) + Math.max(1, parseInt(ln.qty, 10) || 1);
    }

    const custName = fd.get('custName').trim();
    const custPhone = fd.get('custPhone').trim();
    const custEmail = fd.get('custEmail').trim() || '-';
    const custTier = fd.get('custTier') || 'Thành viên';
    const orderType = fd.get('orderType');
    const paymentMethod = fd.get('paymentMethod');
    const submitBtn = e.target.querySelector('button[type="submit"]');
    posSubmitting = true;
    if (submitBtn) submitBtn.disabled = true;

    trackPendingOp((async () => {
      try {
        const res = await callBackendApi('/api/orders/pos', {
          method: 'POST',
          body: JSON.stringify({
            branch,
            customerId: selectedCustomerId,
            customerName: custName,
            customerPhone: custPhone,
            customerEmail: custEmail === '-' ? '' : custEmail,
            customerTier: custTier,
            orderType,
            paymentMethod,
            items: Object.entries(groupedQty).map(([sku, qty]) => ({
              sku,
              qty
            })),
            clientRequestId: posRequestId
          })
        });

        if (res.offline) {
          for (const [sku, qty] of Object.entries(groupedQty)) {
            const avail = getStock(sku, branch);
            if (avail < qty) {
              showToast(`Kho ${branchCode(branch)} chỉ còn ${avail} ${sku} (không đủ ${qty})!`, 'error');
              return;
            }
          }
          let customerId = selectedCustomerId;
          if (!customerId) {
            const ex = CUSTOMERS.find(c => c.phone.replace(/\s+/g, '') === custPhone.replace(/\s+/g, ''));
            if (ex) customerId = ex.id;
            else {
              customerId = 'KH-' + String(CUSTOMERS.length + 1).padStart(3, '0');
              CUSTOMERS.unshift({ id: customerId, name: custName, phone: custPhone, email: custEmail, tier: custTier });
            }
          }
          const newId = 'DH-2611-' + (85 + ORDERS.length);
          const orderItems = Object.entries(groupedQty).map(([sku, qty]) => {
            const prod = findProduct(sku);
            INVENTORY[sku][branch] -= qty;
            const warrantyEnd = `29/11/${2026 + Math.floor((prod?.warranty || 36) / 12)}`;
            let assigned = 0;
            for (const s of SERIALS) {
              if (s.sku === sku && s.branch === branch && s.status === 'TrongKho' && assigned < qty) {
                s.status = 'DaBan'; s.orderId = newId; s.soldDate = '29/11/2026'; s.warrantyEnd = warrantyEnd; assigned++;
              }
            }
            while (assigned < qty) {
              SERIALS.unshift({
                serial: 'SN-' + sku.slice(0, 6) + '-' + Math.floor(1000 + Math.random() * 9000),
                sku, branch, status: 'DaBan', purchaseId: null, orderId: newId, soldDate: '29/11/2026', warrantyEnd
              });
              assigned++;
            }
            return { sku, qty, price: prod.price };
          });
          ORDERS.unshift({
            id: newId, branch, customerId, staffId: 'NV-02',
            orderType, paymentMethod,
            date: 'Vừa xong', status: 'Hoàn thành',
            items: orderItems
          });
          const custObj = findCustomer(customerId);
          if (custObj && custObj.tier !== 'VIP / Doanh nghiệp') {
            const totalSpent = ORDERS.filter(o => o.customerId === customerId && o.status !== 'Đã hủy').reduce((s, o) => s + orderTotal(o), 0);
            const rank = { 'Thành viên': 0, 'Bạc': 1, 'Vàng': 2, 'Kim Cương': 3 };
            const earned = totalSpent >= 100000000 ? 'Kim Cương' : (totalSpent >= 50000000 ? 'Vàng' : (totalSpent >= 15000000 ? 'Bạc' : 'Thành viên'));
            if ((rank[earned] || 0) > (rank[custObj.tier] || 0)) custObj.tier = earned;
          }
          pushToBridge();
          closeModal(); state.tab = 'orders'; render(); showToast(`Đã tạo đơn ${newId} (${orderItems.length} dòng SP) cho ${custName}!`);
          return;
        }

        if (!res.ok) {
          showToast(res.error || 'Tạo đơn POS thất bại!', 'error');
          await refreshAdminStateFromBackend();
          renderPosLines();
          render();
          return;
        }

        const created = res.data.order;
        await refreshAdminStateFromBackend();
        closeModal(); state.tab = 'orders'; render();
        showToast(`Đã tạo đơn ${created.id} (${(created.items || []).length} dòng SP) cho ${custName}!`);
      } finally {
        posSubmitting = false;
        if (submitBtn) submitBtn.disabled = false;
      }
    })());
  };
}

function openImportModal() {
  if (!canPerform('import-stock')) {
    showToast('Chỉ Quản trị viên mới có quyền nhập kho từ NCC!', 'error');
    return;
  }
  const defaultBranch = state.branch === 'ALL' ? 'HCM01' : state.branch;
  openModal('Nhập kho từ Nhà cung cấp (PhieuNhapKho)', `
    <form id="import-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh nhập</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Nhà cung cấp</label><select name="supplierId" class="select-input" data-search="Gõ tên nhà cung cấp để tìm...">${SUPPLIERS.map(s => `<option value="${s.id}">${s.name}</option>`).join('')}</select></div>
      </div>
      <div class="field-group"><label class="field-label">Linh kiện nhập</label><select name="sku" class="select-input" data-search="Gõ mã SKU hoặc tên linh kiện để tìm...">${PRODUCTS.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join('')}</select></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Số lượng nhập</label><input name="qty" type="number" min="1" max="50" value="5" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Đơn giá nhập (VNĐ)</label><input name="cost" type="number" min="100000" step="10000" value="15500000" class="text-input" /></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xác nhận nhập kho &amp; Sinh Serial</button>
      </div>
    </form>
  `);
  document.getElementById('import-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const branch = fd.get('branch'), supplierId = fd.get('supplierId'), sku = fd.get('sku');
    const qty = Math.max(1, parseInt(fd.get('qty'), 10) || 1);
    const cost = Number(fd.get('cost'));
    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;

    trackPendingOp((async () => {
      try {
        const res = await callBackendApi('/api/inventory/import', {
          method: 'POST',
          body: JSON.stringify({ branch, supplierId, staffId: 'NV-01', sku, qty, cost, note: 'Nhập bổ sung kho' })
        });
        if (res.offline) {
          const pnId = 'PN-2611-' + String(PURCHASE_ORDERS.length + 10);
          if (!INVENTORY[sku]) INVENTORY[sku] = { HCM01: 0, HN01: 0 };
          INVENTORY[sku][branch] = (INVENTORY[sku][branch] || 0) + qty;
          for (let i = 0; i < qty; i++) {
            SERIALS.unshift({
              serial: 'SN-' + sku.slice(0, 6) + '-' + Math.floor(1000 + Math.random() * 9000),
              sku, branch, status: 'TrongKho', purchaseId: pnId, orderId: null, soldDate: null, warrantyEnd: null
            });
          }
          PURCHASE_ORDERS.unshift({ id: pnId, branch, supplierId, staffId: 'NV-01', date: 'Vừa xong', note: 'Nhập bổ sung kho', items: [{ sku, qty, cost }] });
          pushToBridge();
          closeModal(); render(); showToast(`Đã nhập ${qty} ${sku} (${pnId}) & sinh ${qty} Serial mới!`);
          return;
        }
        if (!res.ok) {
          showToast(res.error || 'Nhập kho thất bại!', 'error');
          await refreshAdminStateFromBackend();
          render();
          return;
        }
        const pnId = res.data.purchaseOrder.id;
        await refreshAdminStateFromBackend();
        closeModal(); render(); showToast(`Đã nhập ${qty} ${sku} (${pnId}) & sinh ${qty} Serial mới!`);
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    })());
  };
}

function openAddCustomerModal() {
  openModal('Thêm khách hàng mới (KhachHang)', `
    <form id="add-cust-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Họ tên / Công ty</label><input name="name" required placeholder="VD: Trần Minh Nhật" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Số điện thoại</label><input name="phone" required placeholder="09xx xxx xxx" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Email</label><input name="email" type="email" placeholder="email@domain.com" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Hạng thành viên</label><select name="tier" class="select-input"><option>Thành viên</option><option>Bạc</option><option>Vàng</option><option>Kim Cương</option><option>VIP / Doanh nghiệp</option></select></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu khách hàng</button>
      </div>
    </form>
  `);
  document.getElementById('add-cust-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const id = 'KH-' + String(CUSTOMERS.length + 10).padStart(3, '0');
    CUSTOMERS.unshift({ id, name: fd.get('name').trim(), phone: fd.get('phone').trim(), email: fd.get('email').trim() || '-', tier: fd.get('tier') });
    pushToBridge(null, null, { scope: 'customers' });
    closeModal(); render(); showToast(`Đã thêm khách hàng ${id}`);
  };
}

function openEditCustomerModal(cid) {
  const c = findCustomer(cid);
  if (!c) return;
  openModal(`Sửa thông tin khách hàng · ${c.id}`, `
    <form id="edit-cust-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Họ tên / Công ty</label><input name="name" required value="${escHtml(c.name)}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Số điện thoại</label><input name="phone" required value="${escHtml(c.phone)}" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Email</label><input name="email" type="email" value="${c.email === '-' ? '' : escHtml(c.email)}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Hạng thành viên</label><select name="tier" class="select-input">${['Thành viên', 'Bạc', 'Vàng', 'Kim Cương', 'VIP / Doanh nghiệp'].map(t => `<option ${c.tier === t ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Cập nhật khách hàng</button>
      </div>
    </form>
  `);
  document.getElementById('edit-cust-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    c.name = fd.get('name').trim();
    c.phone = fd.get('phone').trim();
    c.email = fd.get('email').trim() || '-';
    c.tier = fd.get('tier');
    pushToBridge(null, null, { scope: 'customers' });
    closeModal(); render(); showToast(`Đã cập nhật khách hàng ${c.id}`);
  };
}

function openSupplierModal(sid) {
  if (!canPerform('manage-suppliers')) {
    showToast('Chỉ Quản trị viên được quản lý Nhà cung cấp!', 'error');
    return;
  }
  const s = sid ? findSupplier(sid) : null;
  openModal(s ? `Sửa Nhà cung cấp · ${s.id}` : 'Thêm Nhà cung cấp mới (NhaCungCap)', `
    <form id="sup-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Mã NCC</label><input name="id" required value="${escHtml(s ? s.id : 'NCC-' + (SUPPLIERS.length + 10))}" ${s ? 'readonly' : ''} class="text-input mono" /></div>
        <div class="field-group"><label class="field-label">Mã số thuế *</label><input name="taxCode" required value="${escHtml(s ? s.taxCode : '')}" placeholder="0101234567" class="text-input mono" /></div>
      </div>
      <div class="field-group"><label class="field-label">Tên Nhà cung cấp *</label><input name="name" required value="${escHtml(s ? s.name : '')}" placeholder="Công ty TNHH..." class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Số điện thoại *</label><input name="phone" required value="${escHtml(s ? s.phone : '')}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Email</label><input name="email" type="email" value="${escHtml(s ? s.email : '')}" class="text-input" /></div>
      </div>
      <div class="field-group"><label class="field-label">Địa chỉ kho</label><input name="address" value="${escHtml(s ? s.address : '')}" class="text-input" /></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">${s ? 'Cập nhật NCC' : 'Lưu Nhà cung cấp'}</button>
      </div>
    </form>
  `);
  document.getElementById('sup-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const id = fd.get('id').trim().toUpperCase();
    if (s) {
      s.name = fd.get('name').trim(); s.taxCode = fd.get('taxCode').trim();
      s.phone = fd.get('phone').trim(); s.email = fd.get('email').trim() || '-'; s.address = fd.get('address').trim() || '-';
      showToast(`Đã cập nhật Nhà cung cấp ${id}`);
    } else {
      if (SUPPLIERS.some(x => x.id === id)) { showToast(`Mã ${id} đã tồn tại!`, 'error'); return; }
      SUPPLIERS.unshift({ id, name: fd.get('name').trim(), taxCode: fd.get('taxCode').trim(), phone: fd.get('phone').trim(), email: fd.get('email').trim() || '-', address: fd.get('address').trim() || '-' });
      showToast(`Đã thêm Nhà cung cấp ${id}`);
    }
    pushToBridge(null, null, { scope: 'suppliers' }); closeModal(); render();
  };
}

function openEditBranchModal(bid) {
  if (!canPerform('manage-branches')) { showToast('Chỉ Quản trị viên được sửa chi nhánh!', 'error'); return; }
  const b = BRANCHES.find(x => x.id === bid);
  if (!b) return;
  openModal(`Cập nhật Showroom · ${b.code}`, `
    <form id="branch-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Quản lý chi nhánh</label><input name="manager" required value="${escHtml(b.manager)}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Trạng thái hoạt động</label><select name="status" class="select-input">${['Hoạt động', 'Bảo trì kho', 'Tạm đóng'].map(st => `<option ${b.status === st ? 'selected' : ''}>${st}</option>`).join('')}</select></div>
      </div>
      <div class="field-group"><label class="field-label">Địa chỉ showroom</label><input name="address" required value="${escHtml(b.address)}" class="text-input" /></div>
      <div class="field-group"><label class="field-label">Định biên nhân sự</label><input name="staffCount" type="number" min="1" value="${b.staffCount}" class="text-input tabular" /></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu thay đổi</button>
      </div>
    </form>
  `);
  document.getElementById('branch-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    b.manager = fd.get('manager').trim();
    b.status = fd.get('status');
    b.address = fd.get('address').trim();
    b.staffCount = Math.max(1, parseInt(fd.get('staffCount'), 10) || b.staffCount);
    pushToBridge(null, null, { scope: 'branches' }); closeModal(); render(); showToast(`Đã cập nhật thông tin ${b.code}`);
  };
}

function openStaffModal(sid) {
  if (!canPerform('manage-branches')) { showToast('Chỉ Quản trị viên được quản lý nhân sự!', 'error'); return; }
  const st = sid ? findStaff(sid) : null;
  openModal(st ? `Sửa nhân sự · ${st.id}` : 'Thêm nhân sự mới (NhanVien)', `
    <form id="staff-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Họ và tên *</label><input name="name" required value="${escHtml(st ? st.name : '')}" placeholder="VD: Lê Minh Hoàng" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Email công ty</label><input name="email" type="email" value="${escHtml(st ? st.email : '')}" placeholder="hoang.le@techtoyou.vn" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chức danh *</label><input name="role" required value="${escHtml(st ? st.role : 'Tư vấn bán hàng')}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Vai trò RBAC</label><select name="rbacRole" class="select-input"><option value="sales" ${st?.rbacRole === 'sales' ? 'selected' : ''}>Nhân viên bán hàng</option><option value="tech" ${st?.rbacRole === 'tech' ? 'selected' : ''}>Kỹ thuật viên PC</option><option value="admin" ${st?.rbacRole === 'admin' ? 'selected' : ''}>Quản trị viên</option></select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${st?.branch === b.id ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Ca làm việc</label><select name="shift" class="select-input">${['Full-time', 'Ca sáng', 'Ca chiều'].map(sh => `<option ${st?.shift === sh ? 'selected' : ''}>${sh}</option>`).join('')}</select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Hiệu suất KPI</label><input name="performance" value="${escHtml(st ? st.performance : '100% KPI')}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Mật khẩu đăng nhập ERP ${st?.hasAccount ? '<span class="pill pill-green">Đã có TK</span>' : '(tùy chọn)'}</label><input name="password" type="password" placeholder="${st?.hasAccount ? 'Nhập để đổi mật khẩu mới...' : 'Tối thiểu 4 ký tự để cấp TK...'}" class="text-input" /></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">${st ? 'Cập nhật nhân sự' : 'Thêm nhân sự'}</button>
      </div>
    </form>
  `);
  document.getElementById('staff-form').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const pwd = (fd.get('password') || '').toString().trim();
    if (pwd && pwd.length < 4) {
      showToast('Mật khẩu tài khoản nhân viên phải có ít nhất 4 ký tự!', 'error');
      return;
    }
    let targetId = st ? st.id : ('NV-' + String(STAFF.length + 10).padStart(2, '0'));
    let targetEmail = '';
    if (st) {
      st.name = fd.get('name').trim();
      st.email = fd.get('email').trim() || st.email;
      st.role = fd.get('role').trim();
      st.rbacRole = fd.get('rbacRole');
      st.branch = fd.get('branch');
      st.shift = fd.get('shift');
      st.performance = fd.get('performance').trim() || '100% KPI';
      targetEmail = st.email;
      if (pwd) st.hasAccount = true;
      showToast(`Đã cập nhật nhân sự ${st.id}`);
    } else {
      targetEmail = fd.get('email').trim() || `${targetId.toLowerCase()}@techtoyou.vn`;
      STAFF.unshift({
        id: targetId, name: fd.get('name').trim(),
        email: targetEmail,
        role: fd.get('role').trim(), rbacRole: fd.get('rbacRole'),
        branch: fd.get('branch'), shift: fd.get('shift'),
        performance: fd.get('performance').trim() || '100% KPI',
        hasAccount: Boolean(pwd)
      });
      showToast(`Đã thêm nhân sự ${targetId}`);
    }
    await pushToBridge(null, null, { scope: 'staff' });
    if (pwd) {
      try {
        const res = await fetch('/api/staff/account', {
          method: 'POST',
          headers: adminAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ staffId: targetId, email: targetEmail, password: pwd })
        });
        if (res.status === 401) {
          const d = await res.json().catch(() => ({}));
          handleAdminUnauthorized(d.detail || '');
          return;
        }
        const data = await res.json().catch(() => ({}));
        if (res.ok && data.ok) {
          showToast(`Đã cấp tài khoản đăng nhập cho ${targetEmail}`, 'success');
        } else {
          showToast(sanitizeAdminError(data.detail, 'Không thể cấp tài khoản cho nhân viên.'), 'error');
        }
      } catch {
        showToast('Không kết nối được máy chủ để cấp tài khoản.', 'error');
      }
    }
    closeModal(); render();
  };
}

function openAddProductModal() {
  if (!canPerform('manage-inventory')) {
    showToast('Chỉ Quản trị viên được thêm sản phẩm mới!', 'error');
    return;
  }
  let uploadedGallery = [];
  openModal('Thêm sản phẩm mới', `
    <form id="add-prod-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Mã SKU *</label><input name="sku" required placeholder="VGA-GB-5080" class="text-input mono" /></div>
        <div class="field-group"><label class="field-label">Danh mục</label><select name="category" class="select-input"><option>PC Gaming</option><option>Laptop</option><option>CPU</option><option>VGA</option><option>Mainboard</option><option>RAM</option><option>SSD</option><option>Màn hình</option><option>Nguồn PSU</option><option>Vỏ Case</option><option>Tản nhiệt</option></select></div>
      </div>
      <div class="field-group"><label class="field-label">Tên sản phẩm *</label><input name="name" required placeholder="Card màn hình Gigabyte RTX 5080 Gaming OC" class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Hãng SX</label><input name="brand" required value="TechToYou" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Giá bán (VNĐ)</label><input name="price" type="number" required min="100000" step="10000" value="31990000" class="text-input tabular" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Số lượng tồn ban đầu (CN-HCM01)</label><input name="stock" type="number" required min="0" value="10" class="text-input tabular" /></div>
        <div class="field-group"><label class="field-label">Bảo hành (tháng)</label><input name="warranty" type="number" min="1" value="36" class="text-input tabular" /></div>
      </div>
      <div class="field-group">
        <label class="field-label">Hình ảnh sản phẩm / linh kiện (tùy chọn)</label>
        <label class="img-upload-zone" for="add-prod-img-input" style="padding:10px;">
          <span class="material-symbols-outlined" style="font-size:20px;color:var(--primary);" aria-hidden="true">add_photo_alternate</span>
          <span>Tải lên ảnh linh kiện / sản phẩm thực tế (chọn nhiều ảnh)</span>
          <input id="add-prod-img-input" type="file" accept="image/*" multiple class="hidden" />
        </label>
        <div id="add-prod-img-preview" class="img-thumb-grid"></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu vào Cơ sở dữ liệu</button>
      </div>
    </form>
  `);
  const renderPreview = () => {
    const wrap = document.getElementById('add-prod-img-preview');
    if (!wrap) return;
    wrap.innerHTML = uploadedGallery.map((src, idx) => `
      <div class="img-thumb-item ${idx === 0 ? 'is-cover' : ''}">
        <img src="${escHtml(src)}" alt="Ảnh sản phẩm ${idx + 1}" />
        <button type="button" class="img-thumb-remove" data-rm-new-img="${idx}">&times;</button>
      </div>
    `).join('');
    wrap.querySelectorAll('[data-rm-new-img]').forEach(btn => {
      btn.onclick = () => { uploadedGallery.splice(Number(btn.dataset.rmNewImg), 1); renderPreview(); };
    });
  };
  const fileInp = document.getElementById('add-prod-img-input');
  if (fileInp) {
    fileInp.onchange = async (e) => {
      const imgs = await compressImageFiles(e.target.files, 6);
      if (imgs.length) {
        uploadedGallery = [...uploadedGallery, ...imgs].slice(0, 6);
        renderPreview();
      }
    };
  }
  document.getElementById('add-prod-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const sku = fd.get('sku').trim().toUpperCase();
    if (PRODUCTS.some(p => p.sku === sku)) {
      showToast(`Mã SKU ${sku} đã tồn tại trong hệ thống!`, 'error');
      return;
    }
    const initQty = Math.max(0, Number(fd.get('stock')) || 0);
    const mainImage = uploadedGallery[0] || 'assets/products/PC-BLACK.jpg';
    const prod = {
      sku,
      name: fd.get('name').trim(),
      category: fd.get('category'),
      brand: fd.get('brand').trim(),
      price: Number(fd.get('price')),
      warranty: Math.max(1, Number(fd.get('warranty')) || 36),
      minStock: 4,
      image: mainImage,
      gallery: uploadedGallery.length ? [...uploadedGallery] : undefined
    };
    PRODUCTS.unshift(prod);
    INVENTORY[sku] = { HCM01: initQty, HN01: 0 };
    pushToBridge(prod, null, { scope: 'products' });
    closeModal(); state.tab = 'inventory'; render(); showToast(`Đã lưu sản phẩm ${sku} & đồng bộ lên Website!`);
  };
}

function openEditProductModal(sku) {
  if (!canPerform('manage-inventory')) {
    showToast('Chỉ Quản trị viên được sửa thông tin sản phẩm!', 'error');
    return;
  }
  const p = findProduct(sku);
  if (!p) return;
  const cats = ['PC Gaming', 'Laptop', 'CPU', 'VGA', 'Mainboard', 'RAM', 'SSD', 'Màn hình', 'Nguồn PSU', 'Vỏ Case', 'Tản nhiệt'];
  openModal(`Sửa sản phẩm · ${p.sku}`, `
    <form id="edit-prod-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Danh mục</label><select name="category" class="select-input">${cats.map(c => `<option ${p.category === c ? 'selected' : ''}>${c}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Hãng SX</label><input name="brand" required value="${escHtml(p.brand)}" class="text-input" /></div>
      </div>
      <div class="field-group"><label class="field-label">Tên sản phẩm *</label><input name="name" required value="${escHtml(p.name)}" class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Giá bán (VNĐ)</label><input name="price" type="number" required min="10000" step="10000" value="${p.price}" class="text-input tabular" /></div>
        <div class="field-group"><label class="field-label">Giá niêm yết cũ (VNĐ)</label><input name="oldPrice" type="number" min="0" step="10000" value="${p.oldPrice || 0}" class="text-input tabular" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Bảo hành (tháng)</label><input name="warranty" type="number" min="1" value="${p.warranty || 36}" class="text-input tabular" /></div>
        <div class="field-group"><label class="field-label">Định mức tồn tối thiểu</label><input name="minStock" type="number" min="1" value="${p.minStock || 4}" class="text-input tabular" /></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu cập nhật &amp; Đồng bộ Storefront</button>
      </div>
    </form>
  `);
  document.getElementById('edit-prod-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    p.category = fd.get('category');
    p.brand = fd.get('brand').trim();
    p.name = fd.get('name').trim();
    p.price = Math.max(10000, Number(fd.get('price')) || p.price);
    const op = Number(fd.get('oldPrice')) || 0;
    p.oldPrice = op > p.price ? op : null;
    p.warranty = Math.max(1, Number(fd.get('warranty')) || 36);
    p.minStock = Math.max(1, Number(fd.get('minStock')) || 4);
    pushToBridge(null, null, { scope: 'products' });
    closeModal(); render(); showToast(`Đã cập nhật ${p.sku} và đồng bộ giá sang Storefront!`);
  };
}

function openProductStockModal(sku) {
  const p = findProduct(sku);
  if (!p) return;
  const serialRows = SERIALS.filter(s => s.sku === sku && (state.branch === 'ALL' || s.branch === state.branch));
  const gallery = (Array.isArray(p.gallery) && p.gallery.length) ? p.gallery : [p.image];
  const canEditMedia = state.activeRole === 'admin' || state.activeRole === 'tech';
  const canSerialCrud = canPerform('manage-serials');

  openModal(`Kho, Serial & Hình ảnh · ${p.sku}`, `
    <div><div class="fw-600" style="font-size:15px;">${p.name}</div><div class="muted">${p.category} · ${p.brand} · ${fmtVND(p.price)} · BH ${p.warranty} tháng</div></div>
    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span class="fw-600" style="font-size:13px;">Hình ảnh thực tế sản phẩm / linh kiện (${gallery.length})</span>
        ${canEditMedia ? `
          <label class="btn btn-outline btn-sm" for="sku-img-upload" style="cursor:pointer;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_a_photo</span>
            Tải thêm ảnh
            <input id="sku-img-upload" type="file" accept="image/*" multiple class="hidden" />
          </label>
        ` : ''}
      </div>
      <div id="sku-gallery-grid" class="img-thumb-grid">
        ${gallery.map((src, idx) => `
          <div class="img-thumb-item ${src === p.image ? 'is-cover' : ''}" data-sku-cover="${idx}" title="Nhấn để đặt làm ảnh chính">
            <img src="${escHtml(src)}" alt="${escHtml(p.name)} ${idx + 1}" />
            ${(canEditMedia && gallery.length > 1) ? `<button type="button" class="img-thumb-remove" data-sku-del="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
          </div>
        `).join('')}
      </div>
    </div>
    <div class="list-divide">
      ${BRANCHES.map(b => {
        const qty = getStock(sku, b.id);
        const badge = getStockBadge(qty, p.minStock || 4);
        return `<div><div><div class="fw-600">${b.code} · ${b.name}</div><div class="muted">${b.address}</div></div><div style="display:flex;align-items:center;gap:8px;"><span class="fw-600 tabular">${qty} SP</span><span class="badge ${badge.cls}">${badge.label}</span></div></div>`;
      }).join('')}
    </div>
    <div class="fw-600" style="font-size:13px;">Serial đang theo dõi trong ThietBi_Serial (${serialRows.length})</div>
    <div style="display:flex;flex-wrap:wrap;gap:6px;">
      ${serialRows.length === 0 ? `<span class="muted">Chưa có Serial chi tiết cho mã này.</span>` : serialRows.map(s => `
        <span class="badge ${s.status === 'TrongKho' ? 'badge-success' : (s.status === 'DaBan' ? 'badge-neutral' : 'badge-warning')} mono" style="gap:6px;">
          ${s.serial} (${branchCode(s.branch)} · ${s.status})
          ${(canSerialCrud && s.status === 'TrongKho') ? `<button type="button" data-del-serial="${escHtml(s.serial)}" style="border:none;background:none;color:inherit;cursor:pointer;padding:0 2px;font-weight:700;" title="Xóa Serial TrongKho">&times;</button>` : ''}
        </span>
      `).join('')}
    </div>
    ${canSerialCrud ? `
      <form id="add-serial-form" style="display:flex;gap:8px;flex-wrap:wrap;padding-top:6px;border-top:1px dashed var(--border);">
        <input id="new-serial-code" required placeholder="Nhập mã Serial mới (VD: SN-${p.sku.slice(0,5)}-9999)" class="text-input mono" style="flex:1 1 180px;" />
        <select name="branch" class="select-input" style="width:auto;">${BRANCHES.map(b => `<option value="${b.id}">${b.code}</option>`).join('')}</select>
        <button type="submit" class="btn btn-primary btn-sm">+ Thêm Serial</button>
      </form>
    ` : ''}
  `);

  const addSerialForm = document.getElementById('add-serial-form');
  if (addSerialForm) {
    addSerialForm.onsubmit = (e) => {
      e.preventDefault();
      const serialCode = document.getElementById('new-serial-code').value.trim().toUpperCase();
      const branch = new FormData(addSerialForm).get('branch');
      trackPendingOp((async () => {
        const res = await callBackendApi('/api/serials', {
          method: 'POST',
          body: JSON.stringify({ serial: serialCode, sku, branch })
        });
        if (res.offline) {
          if (SERIALS.some(x => x.serial.toUpperCase() === serialCode)) {
            showToast(`Mã Serial ${serialCode} đã tồn tại!`, 'error');
            return;
          }
          SERIALS.unshift({ serial: serialCode, sku, branch, status: 'TrongKho', purchaseId: null, orderId: null, soldDate: null, warrantyEnd: null });
          pushToBridge();
          openProductStockModal(sku);
          showToast(`Đã thêm Serial ${serialCode} vào kho ${branchCode(branch)}`);
          return;
        }
        if (!res.ok) {
          showToast(res.error || 'Không thể thêm Serial!', 'error');
          await refreshAdminStateFromBackend();
          return;
        }
        await refreshAdminStateFromBackend();
        openProductStockModal(sku);
        showToast(`Đã thêm Serial ${serialCode} vào kho ${branchCode(branch)}`);
      })());
    };
  }
  document.querySelectorAll('[data-del-serial]').forEach(btn => {
    btn.onclick = () => {
      const code = btn.dataset.delSerial;
      const target = SERIALS.find(x => x.serial === code && x.status === 'TrongKho');
      trackPendingOp((async () => {
        const qs = target?.branch ? `?branch=${encodeURIComponent(target.branch)}` : '';
        const res = await callBackendApi(`/api/serials/${encodeURIComponent(code)}${qs}`, { method: 'DELETE' });
        if (res.offline) {
          const idx = SERIALS.findIndex(x => x.serial === code && x.status === 'TrongKho');
          if (idx !== -1) {
            SERIALS.splice(idx, 1);
            pushToBridge();
            openProductStockModal(sku);
            showToast(`Đã xóa Serial ${code}`);
          }
          return;
        }
        if (!res.ok) {
          showToast(res.error || 'Không thể xóa Serial!', 'error');
          await refreshAdminStateFromBackend();
          return;
        }
        await refreshAdminStateFromBackend();
        openProductStockModal(sku);
        showToast(`Đã xóa Serial ${code}`);
      })());
    };
  });

  const skuUpload = document.getElementById('sku-img-upload');
  if (skuUpload) {
    skuUpload.onchange = async (e) => {
      const uploaded = await uploadMediaToMinio(e.target.files, {
        entityType: 'product',
        entityId: p.sku,
        branch: state.branch === 'ALL' ? 'HCM01' : state.branch,
        tags: [p.category.toLowerCase(), p.brand.toLowerCase(), 'linh-kien'],
        caption: p.name
      });
      if (!uploaded.urls.length) return;
      p.gallery = [...gallery, ...uploaded.urls].slice(0, 6);
      p.image = uploaded.urls[0];
      pushToBridge(null, null, { scope: 'productMedia' });
      render();
      openProductStockModal(sku);
      showToast(`Đã lưu ${uploaded.urls.length} ảnh cho ${p.sku}!`);
    };
  }
  if (canEditMedia) {
    document.querySelectorAll('[data-sku-cover]').forEach(el => {
      el.onclick = (ev) => {
        if (ev.target.closest('[data-sku-del]')) return;
        const idx = Number(el.dataset.skuCover);
        if (gallery[idx]) {
          p.image = gallery[idx];
          p.gallery = [...gallery];
          pushToBridge(null, null, { scope: 'productMedia' });
          render();
          openProductStockModal(sku);
        }
      };
    });
    document.querySelectorAll('[data-sku-del]').forEach(btn => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const idx = Number(btn.dataset.skuDel);
        const next = gallery.filter((_, i) => i !== idx);
        if (next.length) {
          p.gallery = next;
          if (!next.includes(p.image)) p.image = next[0];
          pushToBridge(null, null, { scope: 'productMedia' });
          render();
          openProductStockModal(sku);
        }
      };
    });
  }
}

function openOrderDetailModal(oid) {
  const o = ORDERS.find(x => x.id === oid);
  if (!o) return;
  const cust = findCustomer(o.customerId);
  const staff = findStaff(o.staffId);
  const orderSerials = SERIALS.filter(s => s.orderId === o.id);
  const buildPhotos = Array.isArray(o.buildPhotos) ? o.buildPhotos : [];
  const canManageOrd = canPerform('cancel-order');
  const canUploadBuild = canPerform('upload-build-photos');

  openModal(`Chi tiết đơn hàng ${o.id}`, `
    <div class="form-grid-2" style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div><span class="muted">Khách hàng:</span> <span class="fw-600">${cust ? cust.name : o.customerId}</span></div>
      <div><span class="muted">SĐT:</span> <span class="fw-600">${cust ? cust.phone : ''}</span></div>
      <div><span class="muted">Chi nhánh:</span> <span class="fw-600">${branchName(o.branch)}</span></div>
      <div><span class="muted">Nhân viên:</span> <span class="fw-600">${staff ? staff.name : (o.staffId || 'Chờ tiếp nhận')}</span></div>
      <div><span class="muted">Kênh / Loại:</span> <span class="fw-600">${o.channel || 'POS'} · ${o.orderType}</span></div>
      <div><span class="muted">Thanh toán:</span> <span class="fw-600">${o.paymentMethod}</span></div>
      ${o.address ? `<div style="grid-column:1/-1;"><span class="muted">Giao hàng:</span> <span class="fw-600">${o.address}</span></div>` : ''}
    </div>
    <div class="table-wrap table-navy">
      <table style="min-width:460px;">
        <thead><tr><th>Sản phẩm</th><th>Serial đã gán</th><th class="text-center">SL</th><th class="text-right">Thành tiền</th></tr></thead>
        <tbody class="tabular">
          ${o.items.map(it => {
            const p = findProduct(it.sku);
            const sns = orderSerials.filter(s => s.sku === it.sku).map(s => s.serial).join(', ') || 'Chờ xuất kho';
            return `<tr><td class="fw-600">${p ? p.name : it.sku}</td><td class="mono muted">${sns}</td><td class="text-center">${it.qty}</td><td class="text-right fw-600">${fmtVND(it.price * it.qty)}</td></tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>
    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div>
          <div class="fw-600" style="font-size:13px;">Hình ảnh lắp ráp / Build PC thực tế (${buildPhotos.length})</div>
          <div class="muted" style="font-size:11.5px;">Kỹ thuật viên đăng ảnh máy hoàn thiện, đi dây, test benchmark để khách hàng theo dõi.</div>
        </div>
        ${canUploadBuild ? `
          <label class="btn btn-outline btn-sm" for="order-build-upload" style="cursor:pointer;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_a_photo</span>
            Đăng ảnh Build PC
            <input id="order-build-upload" type="file" accept="image/*" multiple class="hidden" />
          </label>
        ` : ''}
      </div>
      ${buildPhotos.length ? `
        <div id="order-build-gallery" class="img-thumb-grid">
          ${buildPhotos.map((src, idx) => `
            <div class="img-thumb-item">
              <img src="${escHtml(src)}" alt="Ảnh build PC ${idx + 1}" />
              ${canUploadBuild ? `<button type="button" class="img-thumb-remove" data-del-build-photo="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
            </div>
          `).join('')}
        </div>
      ` : `<div class="muted" style="font-size:12px;">Chưa có ảnh chụp thực tế cho đơn hàng này.</div>`}
    </div>
    ${canUploadBuild ? `
      <form id="order-unstructured-form" style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="fw-600" style="font-size:13px;">Nhật ký kỹ thuật &amp; Thẻ ghi chú</span>
        </div>
        <textarea id="order-mongo-notes" name="notes" rows="2" class="text-input" placeholder="VD: Đã stress test FurMark 68°C, đi dây gọn, pass MemTest DDR5..."></textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <input id="order-mongo-tags" name="tags" class="text-input mono" style="flex:1 1 200px;" placeholder="Thẻ ghi chú (cách nhau dấu phẩy): build-pc, furmark, di-day-trang" />
          <button type="submit" class="btn btn-outline btn-sm">Lưu nhật ký kỹ thuật</button>
        </div>
      </form>
    ` : ''}
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="muted">Tổng thanh toán (gồm VAT)</span>
      <span class="fw-600 tabular" style="font-size:18px;color:var(--primary);">${fmtVND(orderTotal(o))}</span>
    </div>
    ${(canManageOrd && (o.status === 'Chờ xác nhận' || o.status === 'Đang giao 2h' || o.status === 'Đang lắp ráp')) ? `
      <div class="modal-actions">
        <button id="cancel-web-order-btn" type="button" class="btn btn-outline" style="color:var(--primary);">Hủy đơn &amp; Hoàn kho</button>
        ${o.status === 'Chờ xác nhận' ? `<button id="ship-web-order-btn" type="button" class="btn btn-outline">Xác nhận → Đang giao 2h</button>` : ''}
        <button id="approve-web-order-btn" type="button" class="btn btn-primary">${o.status === 'Chờ xác nhận' ? 'Xác nhận đơn &amp; Cấp Serial xuất kho' : 'Hoàn tất giao hàng'}</button>
      </div>
    ` : ''}
  `);
  if (state.backendOnline) {
    fetch(`/api/unstructured/record/order/${encodeURIComponent(o.id)}`, {
      cache: 'no-store',
      headers: adminAuthHeaders()
    })
      .then(r => {
        if (r.status === 401) { handleAdminUnauthorized(''); return null; }
        return r.ok ? r.json() : null;
      })
      .then(d => {
        if (d && d.found && d.record) {
          const nEl = document.getElementById('order-mongo-notes');
          const tEl = document.getElementById('order-mongo-tags');
          if (nEl) nEl.value = d.record.notes || '';
          if (tEl) tEl.value = (d.record.tags || []).join(', ');
        }
      }).catch(() => {});
  }
  const mongoForm = document.getElementById('order-unstructured-form');
  if (mongoForm) {
    mongoForm.onsubmit = async (e) => {
      e.preventDefault();
      const notes = (document.getElementById('order-mongo-notes')?.value || '').trim();
      const tags = (document.getElementById('order-mongo-tags')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
      if (state.backendOnline) {
        const res = await fetch('/api/unstructured/record', {
          method: 'POST',
          headers: adminAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({
            entityType: 'order',
            entityId: o.id,
            branch: o.branch,
            title: `Đơn ${o.orderType} · ${o.id}`,
            summary: notes.slice(0, 120) || `Ghi chú kỹ thuật đơn ${o.id}`,
            notes,
            tags,
            author: state.sessionStaff?.id || o.staffId || ''
          })
        });
        if (res.status === 401) { handleAdminUnauthorized(''); return; }
        if (!res.ok) {
          const d = await res.json().catch(() => ({}));
          showToast(sanitizeAdminError(d.detail, 'Không thể lưu nhật ký kỹ thuật.'), 'error');
          return;
        }
        state.unifiedResults = null;
        state.orderLogResults = null;
        showToast(`Đã lưu nhật ký kỹ thuật cho đơn ${o.id}!`);
      } else {
        showToast('Không kết nối được máy chủ.', 'warning');
      }
    };
  }
  const buildUpload = document.getElementById('order-build-upload');
  if (buildUpload) {
    buildUpload.onchange = (e) => {
      trackPendingOp((async () => {
        const uploaded = await uploadMediaToMinio(e.target.files, {
          entityType: 'order',
          entityId: o.id,
          branch: o.branch,
          tags: ['build-pc', 'ban-giao'],
          caption: `Ảnh Build PC đơn ${o.id}`
        });
        if (!uploaded.urls.length) return;
        const nextPhotos = [...buildPhotos, ...uploaded.urls].slice(0, 6);
        const res = await callBackendApi(`/api/orders/${encodeURIComponent(o.id)}/photos`, {
          method: 'PUT',
          body: JSON.stringify({ buildPhotos: nextPhotos, branch: o.branch })
        });
        if (res.offline) {
          o.buildPhotos = nextPhotos;
          pushToBridge();
        } else if (!res.ok) {
          showToast(res.error || 'Không thể lưu ảnh Build PC!', 'error');
          return;
        } else {
          await refreshAdminStateFromBackend();
        }
        render();
        openOrderDetailModal(oid);
        showToast(`Đã lưu ${uploaded.urls.length} ảnh Build PC cho đơn ${o.id}!`);
      })());
    };
  }
  document.querySelectorAll('[data-del-build-photo]').forEach(btn => {
    btn.onclick = () => {
      const idx = Number(btn.dataset.delBuildPhoto);
      const nextPhotos = buildPhotos.filter((_, i) => i !== idx);
      trackPendingOp((async () => {
        const res = await callBackendApi(`/api/orders/${encodeURIComponent(o.id)}/photos`, {
          method: 'PUT',
          body: JSON.stringify({ buildPhotos: nextPhotos, branch: o.branch })
        });
        if (res.offline) {
          o.buildPhotos = nextPhotos;
          pushToBridge();
        } else if (!res.ok) {
          showToast(res.error || 'Không thể xóa ảnh!', 'error');
          return;
        } else {
          await refreshAdminStateFromBackend();
        }
        render();
        openOrderDetailModal(oid);
      })());
    };
  });
  const cancelBtn = document.getElementById('cancel-web-order-btn');
  if (cancelBtn) {
    cancelBtn.onclick = () => {
      trackPendingOp((async () => {
        const ok = await cancelOrder(o.id);
        if (ok) {
          closeModal(); render(); showToast(`Đã hủy đơn ${o.id} và hoàn trả tồn kho chi nhánh!`, 'warning');
        }
      })());
    };
  }
  const shipBtn = document.getElementById('ship-web-order-btn');
  if (shipBtn) {
    shipBtn.onclick = () => {
      trackPendingOp((async () => {
        const ok = await advanceOrderStatus(o.id, 'Đang giao 2h');
        if (ok) {
          closeModal(); render(); showToast(`Đã xác nhận đơn ${o.id} — đang giao hỏa tốc 2h!`);
        }
      })());
    };
  }
  const approveBtn = document.getElementById('approve-web-order-btn');
  if (approveBtn) {
    approveBtn.onclick = () => {
      trackPendingOp((async () => {
        const ok = await advanceOrderStatus(o.id, 'Hoàn thành');
        if (ok) {
          closeModal(); render(); showToast(`Đã duyệt đơn ${o.id} và xuất Serial bảo hành!`);
        }
      })());
    };
  }
}

function openNewRMAModal() {
  if (!canPerform('manage-warranty')) {
    showToast('Bạn không có quyền tiếp nhận phiếu bảo hành.', 'error');
    return;
  }
  const staffBranch = String(state.sessionStaff?.branch || 'ALL').toUpperCase();
  const branchLocked = staffBranch && staffBranch !== 'ALL';
  const defaultBranch = branchLocked ? staffBranch : (state.branch === 'ALL' ? 'HCM01' : state.branch);
  const rmaBranches = branchLocked ? BRANCHES.filter(b => b.id === staffBranch) : BRANCHES;
  const soldSerials = SERIALS.filter(s => s.status === 'DaBan');
  const selectedPhotos = [];

  openModal('Tiếp nhận bảo hành — Tra cứu Serial tự động', `
    <form id="rma-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group">
          <label class="field-label">Nhập / Chọn số Serial</label>
          <input id="rma-serial-input" name="serial" list="sold-serial-list" required placeholder="VD: SN-NV4070S-8821" class="text-input mono" />
          <datalist id="sold-serial-list">
            ${soldSerials.map(s => `<option value="${s.serial}">${findProduct(s.sku)?.name || s.sku}</option>`).join('')}
          </datalist>
        </div>
        <div class="field-group">
          <label class="field-label">Chi nhánh tiếp nhận</label>
          <select name="branch" class="select-input" ${branchLocked ? 'disabled' : ''}>${rmaBranches.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select>
        </div>
      </div>

      <div id="rma-lookup-card" style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
        <div class="muted">Nhập số Serial đã bán (VD: <span class="mono">SN-NV4070S-8821</span>) để hệ thống tự động điền thông tin sản phẩm, khách hàng và hạn bảo hành.</div>
      </div>

      <div class="field-group">
        <label class="field-label">Tình trạng lỗi ghi nhận</label>
        <input name="issue" required placeholder="VD: Quạt kêu lớn / không lên hình khi chạy tải nặng..." class="text-input" />
      </div>

      <div class="field-group">
        <label class="field-label">Ảnh tình trạng thiết bị khi tiếp nhận (tùy chọn)</label>
        <label class="img-upload-zone" for="rma-new-photos-input" style="padding:10px;">
          <span class="material-symbols-outlined" style="font-size:20px;color:var(--primary);" aria-hidden="true">add_a_photo</span>
          <span>Chọn ảnh chụp thiết bị, tem bảo hành hoặc vị trí lỗi (tối đa 6 ảnh)</span>
          <input id="rma-new-photos-input" type="file" accept="image/*" multiple class="hidden" />
        </label>
        <div id="rma-new-photos-preview" class="img-thumb-grid"></div>
      </div>

      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Tạo phiếu bảo hành</button>
      </div>
    </form>
  `);

  const serialInput = document.getElementById('rma-serial-input');
  const lookupCard = document.getElementById('rma-lookup-card');
  const photoInput = document.getElementById('rma-new-photos-input');
  const photoPreview = document.getElementById('rma-new-photos-preview');
  let resolvedInfo = null;

  const renderSelectedPhotoPreviews = () => {
    if (!photoPreview) return;
    photoPreview.innerHTML = selectedPhotos.map((entry, idx) => `
      <div class="img-thumb-item">
        <img src="${escHtml(entry.previewUrl)}" alt="${escHtml(entry.file.name || ('Ảnh ' + (idx + 1)))}" />
        <button type="button" class="img-thumb-remove" data-rm-rma-photo="${idx}" aria-label="Xóa ảnh">&times;</button>
      </div>
    `).join('');
    photoPreview.querySelectorAll('[data-rm-rma-photo]').forEach(btn => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.rmRmaPhoto);
        const removed = selectedPhotos.splice(idx, 1)[0];
        if (removed && removed.previewUrl) {
          try { URL.revokeObjectURL(removed.previewUrl); } catch (_) {}
        }
        renderSelectedPhotoPreviews();
      };
    });
  };

  if (photoInput) {
    photoInput.onchange = (e) => {
      const files = Array.from(e.target.files || []).filter(f => f && f.type && f.type.startsWith('image/'));
      for (const f of files) {
        if (selectedPhotos.length >= 6) break;
        selectedPhotos.push({ file: f, previewUrl: URL.createObjectURL(f) });
      }
      photoInput.value = '';
      renderSelectedPhotoPreviews();
    };
  }

  serialInput.oninput = () => {
    const info = lookupSerialInfo(serialInput.value);
    resolvedInfo = info;
    if (!serialInput.value.trim()) {
      lookupCard.innerHTML = `<div class="muted">Nhập số Serial đã bán để tự động tra cứu...</div>`;
      return;
    }
    if (!info) {
      lookupCard.innerHTML = `<span class="badge badge-crimson">Không tìm thấy số Serial này trong hệ thống</span>`;
      return;
    }
    if (info.status === 'TrongKho') {
      lookupCard.innerHTML = `<span class="badge badge-warning">Serial này đang ở trong kho (chưa bán cho khách)</span>`;
      return;
    }
    lookupCard.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <span class="fw-600">${info.product ? info.product.name : info.sku}</span>
        <span class="badge badge-success">Còn hạn BH đến ${info.warrantyEnd}</span>
      </div>
      <div class="form-grid-2" style="font-size:12.5px;">
        <div><span class="muted">Khách hàng:</span> <span class="fw-600">${info.customer ? info.customer.name : '-'}</span></div>
        <div><span class="muted">SĐT:</span> <span class="fw-600">${info.customer ? info.customer.phone : '-'}</span></div>
        <div><span class="muted">Đơn hàng gốc:</span> <span class="mono">${info.orderId || '-'}</span></div>
        <div><span class="muted">Ngày mua:</span> <span>${info.soldDate || '-'}</span></div>
      </div>
    `;
  };

  document.getElementById('rma-form').onsubmit = (e) => {
    e.preventDefault();
    if (!resolvedInfo || !resolvedInfo.customer || resolvedInfo.status === 'TrongKho') {
      showToast('Vui lòng nhập Serial hợp lệ đã xuất bán cho khách hàng!', 'error');
      return;
    }
    const fd = new FormData(e.target);
    const branchVal = branchLocked ? staffBranch : fd.get('branch');
    const issueVal = fd.get('issue');
    const filesToUpload = selectedPhotos.map(x => x.file);
    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;

    trackPendingOp((async () => {
      try {
        const res = await callBackendApi('/api/warranties', {
          method: 'POST',
          body: JSON.stringify({
            branch: branchVal,
            serial: resolvedInfo.serial,
            customerId: resolvedInfo.customer.id,
            issue: issueVal,
            status: 'Đang kiểm tra'
          })
        });
        if (res.offline) {
          const id = 'RMA-2611-' + (13 + WARRANTIES.length);
          const realSerial = SERIALS.find(x => x.serial === resolvedInfo.serial);
          if (realSerial) realSerial.status = 'BaoHanh';
          WARRANTIES.unshift({
            id, serial: resolvedInfo.serial, branch: branchVal,
            customerId: resolvedInfo.customer.id, issue: issueVal,
            receivedDate: '29/11/2026', status: 'Đang kiểm tra', photos: []
          });
          pushToBridge(null, null, { scope: 'warranties' });
          selectedPhotos.forEach(x => { try { URL.revokeObjectURL(x.previewUrl); } catch (_) {} });
          closeModal(); render();
          if (filesToUpload.length > 0) {
            showToast(`Đã tạo phiếu ${id}, nhưng kho lưu trữ ảnh hiện không khả dụng nên ảnh chưa được lưu.`, 'warning');
          } else {
            showToast(`Đã tạo phiếu ${id} cho khách ${resolvedInfo.customer.name}`);
          }
          return;
        }
        if (!res.ok) {
          showToast(res.error || 'Không thể tạo phiếu bảo hành.', 'error');
          return;
        }
        const createdW = res.data.warranty;
        let photoMsg = '';
        let photoToastType = 'success';
        if (filesToUpload.length > 0 && createdW && createdW.id) {
          const uploaded = await uploadMediaToMinio(filesToUpload, {
            entityType: 'warranty',
            entityId: createdW.id,
            branch: branchVal,
            tags: ['bao-hanh'],
            caption: `Ảnh tiếp nhận bảo hành ${createdW.id}`,
            silentToast: true
          });
          if (uploaded.urls.length === 0) {
            photoToastType = 'warning';
            photoMsg = `, nhưng không thể lưu ảnh do kho lưu trữ hiện không khả dụng. Ảnh chưa được lưu.`;
          } else if (uploaded.failedCount > 0 || uploaded.urls.length < filesToUpload.length) {
            photoToastType = 'warning';
            photoMsg = `, đã lưu ${uploaded.urls.length}/${filesToUpload.length} ảnh (một số ảnh chưa được lưu).`;
          } else {
            photoMsg = ` và đã lưu ${uploaded.urls.length} ảnh đính kèm!`;
          }
        }
        selectedPhotos.forEach(x => { try { URL.revokeObjectURL(x.previewUrl); } catch (_) {} });
        await refreshAdminStateFromBackend();
        closeModal(); render();
        if (photoMsg) {
          showToast(`Đã tạo phiếu ${createdW?.id || ''}${photoMsg}`, photoToastType);
        } else {
          showToast(`Đã tạo phiếu ${createdW?.id || ''} cho khách ${resolvedInfo.customer.name}`);
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    })());
  };
}

function openWarrantyPhotosModal(wid) {
  const w = WARRANTIES.find(x => x.id === wid);
  if (!w) return;
  state.warrantyPhotoModalId = wid;
  const cust = findCustomer(w.customerId);
  const srvPhotos = Array.isArray(w.photos) ? w.photos : [];
  const srvShas = new Set(srvPhotos.map(p => String(p.sha256 || '').toLowerCase()));
  const localPhotos = (state.queuedWarrantyPhotos || []).filter(
    p => p.warrantyId === w.id && !(p.status === 'synced' && srvShas.has(String(p.contentHash || '').toLowerCase()))
  );

  const cards = [];
  localPhotos.forEach(lp => {
    const src = lp.blob instanceof Blob ? makeAdminPhotoBlobUrl(lp.blob) : (lp.serverUrl || '');
    cards.push(`
      <div class="admin-warr-photo-card">
        ${src ? `<img src="${escHtml(src)}" alt="${escHtml(lp.filename)}" />` : ''}
        <div class="admin-warr-photo-meta">
          <div class="fw-600" style="font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(lp.caption || lp.filename)}</div>
          <div>${adminQueueStatusBadge(lp.status, lp.hqSynced)}</div>
          ${lp.status === 'rejected' && lp.lastError ? `<div style="color:var(--primary);font-size:11px;">${escHtml(lp.lastError)}</div>` : ''}
          ${lp.status === 'rejected' ? `
            <div style="display:flex;gap:6px;margin-top:2px;">
              <button type="button" class="link-btn modal-retry-warr-photo" data-pid="${escHtml(lp.id)}" style="font-size:11.5px;">Thử lại</button>
              <button type="button" class="link-btn modal-del-warr-photo" data-pid="${escHtml(lp.id)}" style="font-size:11.5px;color:var(--primary);">Xóa</button>
            </div>
          ` : ''}
        </div>
      </div>
    `);
  });

  srvPhotos.forEach(sp => {
    cards.push(`
      <div class="admin-warr-photo-card">
        <a href="${escHtml(sp.url)}" target="_blank" rel="noopener">
          <img src="${escHtml(sp.url)}" alt="${escHtml(sp.caption || sp.filename || 'Ảnh bảo hành')}" />
        </a>
        <div class="admin-warr-photo-meta">
          <div class="fw-600" style="font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(sp.caption || sp.filename || 'Ảnh bảo hành')}</div>
          <div>${sp.pendingHqSync ? '<span class="badge badge-warning">Lưu tại chi nhánh</span>' : '<span class="badge badge-success">Đã lưu</span>'}</div>
        </div>
      </div>
    `);
  });

  openModal(`Ảnh bảo hành · ${w.id}`, `
    <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);font-size:13px;display:flex;flex-direction:column;gap:4px;">
      <div><strong>Phiếu ${escHtml(w.id)}</strong> · ${escHtml(branchCode(w.branch))} · Serial: <span class="mono">${escHtml(w.serial || '—')}</span></div>
      <div class="muted">${escHtml(cust ? `${cust.name} (${cust.phone})` : (w.customerId || ''))} · ${escHtml(w.issue || '')}</div>
    </div>

    ${canPerform('manage-warranty') ? `
      <div style="padding:12px;border:1.5px dashed var(--border);border-radius:8px;background:var(--surface-low);display:flex;flex-direction:column;gap:8px;">
        <div class="fw-600" style="font-size:13px;">Đính kèm thêm ảnh kiểm tra</div>
        <input id="admin-warr-photo-caption" type="text" class="text-input" placeholder="Ghi chú ảnh (không bắt buộc)..." />
        <label class="btn btn-primary btn-sm" for="admin-warr-photo-input" style="cursor:pointer;align-self:flex-start;">
          <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">add_a_photo</span>
          <span>Chọn ảnh từ máy</span>
          <input id="admin-warr-photo-input" type="file" accept="image/*" multiple class="hidden" />
        </label>
        <div class="muted" style="font-size:12px;">Nếu mất kết nối, ảnh sẽ được giữ trên máy và tự động gửi lên khi có mạng trở lại.</div>
      </div>
    ` : ''}

    <div>
      <div class="fw-600" style="font-size:13px;margin-bottom:8px;">Danh sách ảnh (${cards.length})</div>
      ${cards.length ? `<div class="admin-warr-photo-grid">${cards.join('')}</div>` : '<div class="muted" style="font-size:12.5px;">Chưa có ảnh nào cho phiếu bảo hành này.</div>'}
    </div>
  `);

  const inp = document.getElementById('admin-warr-photo-input');
  if (inp) {
    inp.onchange = async (e) => {
      const oq = window.TechToYouOfflineQueue;
      const files = Array.from(e.target.files || []).filter(f => f && f.type && f.type.startsWith('image/')).slice(0, 8);
      if (!files.length) return;
      const caption = (document.getElementById('admin-warr-photo-caption')?.value || '').trim();
      if (!oq) {
        const uploaded = await uploadMediaToMinio(files, {
          entityType: 'warranty',
          entityId: w.id,
          branch: w.branch,
          tags: ['bao-hanh'],
          caption: caption || `Ảnh bảo hành phiếu ${w.id}`,
          silentToast: true
        });
        if (uploaded.urls.length === 0) {
          showToast('Kho lưu trữ ảnh hiện không khả dụng. Ảnh bảo hành chưa được lưu.', 'error');
          return;
        }
        await refreshAdminStateFromBackend();
        openWarrantyPhotosModal(wid);
        if (state.tab === 'warranty') render();
        if (uploaded.failedCount > 0 || uploaded.urls.length < files.length) {
          showToast(`Đã lưu ${uploaded.urls.length}/${files.length} ảnh (một số ảnh chưa được lưu).`, 'warning');
        } else {
          showToast(`Đã lưu ${uploaded.urls.length} ảnh bảo hành cho phiếu ${w.id}!`);
        }
        return;
      }
      let added = 0;
      let dup = 0;
      for (const file of files) {
        const blob = await oq.compressImageToBlob(file);
        if (!blob) continue;
        const r = await oq.enqueueWarrantyPhoto({
          branch: w.branch,
          warrantyId: w.id,
          blob,
          filename: file.name || 'anh-bao-hanh.jpg',
          caption,
          tags: ['bao-hanh'],
          origin: 'admin',
          staffId: state.sessionStaff?.id || ''
        });
        if (r.duplicate) dup += 1;
        else added += 1;
      }
      await refreshAdminWarrantyPhotoQueue();
      openWarrantyPhotosModal(wid);
      if (state.tab === 'warranty') render();
      if (added > 0) {
        await syncAdminWarrantyPhotoQueue({ manual: false });
      } else if (dup > 0) {
        showToast('Ảnh này đã có trong danh sách đính kèm của phiếu.', 'warning');
      }
    };
  }
  document.querySelectorAll('.modal-retry-warr-photo').forEach(btn => {
    btn.onclick = async () => {
      const oq = window.TechToYouOfflineQueue;
      if (!oq) return;
      await oq.updateWarrantyPhoto(btn.dataset.pid, { status: 'pending', lastError: '' });
      await refreshAdminWarrantyPhotoQueue();
      await syncAdminWarrantyPhotoQueue({ manual: true });
    };
  });
  document.querySelectorAll('.modal-del-warr-photo').forEach(btn => {
    btn.onclick = async () => {
      const oq = window.TechToYouOfflineQueue;
      if (!oq) return;
      await oq.deleteWarrantyPhoto(btn.dataset.pid);
      await refreshAdminWarrantyPhotoQueue();
      openWarrantyPhotosModal(wid);
      if (state.tab === 'warranty') render();
    };
  });
}

function openAdminAuthModal() {
  openModal('Đổi tài khoản đăng nhập', `
    <form id="admin-auth-form" style="display:flex;flex-direction:column;gap:12px;">
      <p class="muted" style="margin:0;">Nhập <strong>Email hoặc mã nhân viên</strong> cùng <strong>mật khẩu</strong> để chuyển sang phiên làm việc của tài khoản khác.</p>
      <div class="field-group">
        <label class="field-label">Email hoặc mã nhân viên</label>
        <input id="staff-login-id" type="text" required placeholder="VD: ten@techtoyou.vn hoặc NV-01" class="text-input" autofocus />
      </div>
      <div class="field-group">
        <label class="field-label">Mật khẩu</label>
        <input id="admin-pin-input" type="password" required placeholder="Nhập mật khẩu..." class="text-input" />
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xác nhận đăng nhập</button>
      </div>
    </form>
  `);
  document.getElementById('admin-auth-form').onsubmit = async (e) => {
    e.preventDefault();
    const identifier = (document.getElementById('staff-login-id')?.value || '').trim();
    const password = (document.getElementById('admin-pin-input')?.value || '').trim();
    if (!identifier || !password) {
      showToast('Vui lòng nhập đầy đủ tài khoản và mật khẩu.', 'error');
      return;
    }
    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    try {
      const res = await fetch('/api/admin/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier, password })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok || !data.staff) {
        showToast(sanitizeAdminError(data.detail, 'Sai tài khoản hoặc mật khẩu.'), 'error');
        return;
      }
      setStoredAdminToken(data.token || '');
      state.signedIn = true;
      state.sessionStaff = data.staff;
      state.serverPermissions = data.permissions || {};
      state.activeRole = data.staff.rbacRole || 'sales';
      state.branch = data.staff.branch && data.staff.branch !== 'ALL' ? data.staff.branch : 'ALL';
      state.tab = state.activeRole === 'admin' ? 'rbac' : (state.activeRole === 'tech' ? 'pc-templates' : 'orders');
      state.unifiedResults = null;
      state.warrantyLogResults = null;
      state.orderLogResults = null;
      await hydrateAdminFromBackend();
      closeModal();
      showToast(`Đã chuyển sang tài khoản: ${data.staff.name} (${ROLE_LABELS[state.activeRole] || state.activeRole})`);
    } catch (_) {
      showToast('Không kết nối được tới máy chủ. Vui lòng thử lại.', 'error');
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  };
}

// =============================================================================
// Event Bindings
// =============================================================================

function openConfirmModal(title, message, onConfirm) {
  openModal(title, `
    <p style="margin:0;line-height:1.5;">${message}</p>
    <div class="modal-actions">
      <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy bỏ</button>
      <button id="confirm-ok-btn" type="button" class="btn btn-primary">Xác nhận thực hiện</button>
    </div>
  `);
  document.getElementById('confirm-ok-btn').onclick = () => {
    closeModal();
    onConfirm();
  };
}

function bindViewEvents() {
  document.querySelectorAll('.quick-nav').forEach(btn => {
    btn.onclick = () => {
      if (!isTabAllowed(btn.dataset.goto, state.activeRole)) {
        showToast(`Vai trò "${ROLE_LABELS[state.activeRole]}" không có quyền truy cập mục này!`, 'error');
        return;
      }
      state.tab = btn.dataset.goto; render();
    };
  });
  const ovTrans = document.getElementById('overview-transfer-btn');
  if (ovTrans) ovTrans.onclick = openTransferModal;

  document.querySelectorAll('.dispatch-transfer-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('transfer-stock')) { showToast('Không có quyền xác nhận điều chuyển!', 'error'); return; }
      const tid = btn.dataset.tid;
      const t = TRANSFERS.find(x => x.id === tid);
      if (!t || !['Chờ duyệt', 'Đang xuất kho'].includes(t.status)) return;
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const res = await callBackendApi(`/api/transfers/${encodeURIComponent(tid)}/dispatch`, { method: 'POST' });
          if (!res.ok) {
            showToast(res.error || 'Không thể xác nhận gửi hàng!', 'error');
            await refreshAdminStateFromBackend();
            render();
            return;
          }
          await refreshAdminStateFromBackend();
          render();
          showToast(`Đã xác nhận xuất kho phiếu ${t.id} — đang vận chuyển sang ${branchCode(t.to)}.`);
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });
  document.querySelectorAll('.retry-transfer-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('transfer-stock')) { showToast('Không có quyền xử lý phiếu điều chuyển!', 'error'); return; }
      const tid = btn.dataset.tid;
      const t = TRANSFERS.find(x => x.id === tid);
      if (!t) return;
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const res = await callBackendApi(`/api/transfers/${encodeURIComponent(tid)}/retry`, { method: 'POST' });
          if (!res.ok) {
            showToast(res.error || 'Chưa thể hoàn tất phiếu điều chuyển lúc này.', 'error');
            await refreshAdminStateFromBackend();
            render();
            return;
          }
          await refreshAdminStateFromBackend();
          render();
          const nextSt = res.data?.transfer?.status || '';
          if (res.data?.partial || res.data?.stuck) {
            showToast('Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu.', 'warning');
          } else if (nextSt === 'Đã nhập kho') {
            showToast(`Đã hoàn tất nhập kho phiếu ${t.id} tại ${branchCode(t.to)}!`);
          } else if (nextSt === 'Đang vận chuyển') {
            showToast(`Đã hoàn tất xuất kho phiếu ${t.id} — đang vận chuyển sang ${branchCode(t.to)}.`);
          } else if (nextSt === 'Đã hủy') {
            showToast(`Đã hoàn tất hủy phiếu ${t.id} và kiểm tra tồn kho.`, 'warning');
          } else {
            showToast(`Đã cập nhật phiếu điều chuyển ${t.id}.`);
          }
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });
  document.querySelectorAll('.complete-transfer-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('transfer-stock')) { showToast('Không có quyền xác nhận điều chuyển!', 'error'); return; }
      const tid = btn.dataset.tid;
      const t = TRANSFERS.find(x => x.id === tid);
      if (!t || !['Đang vận chuyển', 'Đang nhập kho'].includes(t.status)) return;
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const res = await callBackendApi(`/api/transfers/${encodeURIComponent(tid)}/receive`, { method: 'POST' });
          if (res.offline) {
            if (!INVENTORY[t.sku]) INVENTORY[t.sku] = { HCM01: 0, HN01: 0 };
            INVENTORY[t.sku][t.to] = (INVENTORY[t.sku][t.to] || 0) + t.qty;
            let moved = 0;
            for (const s of SERIALS) {
              if (s.sku === t.sku && s.branch === t.from && s.status === 'DangChuyen' && moved < t.qty) {
                s.status = 'TrongKho'; s.branch = t.to; moved++;
              }
            }
            t.status = 'Đã nhập kho';
            pushToBridge(); render();
            showToast(`Đã xác nhận nhập kho ${t.qty} ${t.sku} tại ${branchCode(t.to)} (${t.id})!`);
            return;
          }
          if (!res.ok) {
            showToast(res.error || 'Không thể xác nhận nhận hàng!', 'error');
            await refreshAdminStateFromBackend();
            render();
            return;
          }
          await refreshAdminStateFromBackend();
          render();
          if (res.data?.partial || res.data?.stuck) {
            showToast('Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu.', 'warning');
          } else {
            showToast(`Đã xác nhận nhập kho ${t.qty} ${t.sku} tại ${branchCode(t.to)} (${t.id})!`);
          }
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });
  document.querySelectorAll('.cancel-transfer-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('transfer-stock')) { showToast('Không có quyền hủy điều chuyển!', 'error'); return; }
      const tid = btn.dataset.tid;
      const t = TRANSFERS.find(x => x.id === tid);
      if (!t || !['Chờ duyệt', 'Đang xuất kho', 'Đang vận chuyển', 'Đang hủy'].includes(t.status)) return;
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const res = await callBackendApi(`/api/transfers/${encodeURIComponent(tid)}/cancel`, { method: 'POST' });
          if (res.offline) {
            if (t.status === 'Đang vận chuyển') {
              INVENTORY[t.sku][t.from] = (INVENTORY[t.sku][t.from] || 0) + t.qty;
              let restored = 0;
              for (const s of SERIALS) {
                if (s.sku === t.sku && s.branch === t.from && s.status === 'DangChuyen' && restored < t.qty) {
                  s.status = 'TrongKho'; restored++;
                }
              }
            }
            t.status = 'Đã hủy';
            pushToBridge(); render();
            showToast(`Đã hủy phiếu ${t.id} và hoàn kho ${branchCode(t.from)}!`, 'warning');
            return;
          }
          if (!res.ok) {
            showToast(res.error || 'Không thể hủy phiếu điều chuyển!', 'error');
            await refreshAdminStateFromBackend();
            render();
            return;
          }
          await refreshAdminStateFromBackend();
          render();
          showToast(`Đã hủy phiếu ${t.id} và hoàn kho ${branchCode(t.from)}!`, 'warning');
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });

  const bindSearch = (id, key) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.oninput = (e) => {
      const pos = e.target.selectionStart;
      state[key] = e.target.value;
      render();
      const next = document.getElementById(id);
      if (next) { next.focus(); if (pos !== null) next.setSelectionRange(pos, pos); }
    };
  };

  bindSearch('inv-search', 'searchProduct');
  const invCat = document.getElementById('inv-category');
  if (invCat) invCat.onchange = (e) => { state.categoryFilter = e.target.value; render(); };
  const invStatus = document.getElementById('inv-status');
  if (invStatus) invStatus.onchange = (e) => { state.stockStatusFilter = e.target.value; render(); };
  const addProdBtn = document.getElementById('add-product-btn');
  if (addProdBtn) addProdBtn.onclick = openAddProductModal;
  const invImpBtn = document.getElementById('inv-import-btn');
  if (invImpBtn) invImpBtn.onclick = openImportModal;

  document.querySelectorAll('.view-stock-btn').forEach(btn => {
    btn.onclick = () => openProductStockModal(btn.dataset.sku);
  });
  document.querySelectorAll('.edit-sku-btn').forEach(btn => {
    btn.onclick = () => openEditProductModal(btn.dataset.editSku);
  });
  document.querySelectorAll('.del-sku-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('manage-inventory')) {
        showToast('Chỉ Quản trị viên được xóa sản phẩm khỏi CSDL!', 'error');
        return;
      }
      const sku = btn.dataset.delSku;
      const refs = getProductRefs(sku);
      if (refs.length > 0) {
        showToast(`Vi phạm khóa ngoại: không thể xóa ${sku} vì đang tham chiếu tại ${refs.join(', ')}!`, 'error');
        return;
      }
      openConfirmModal('Xác nhận xóa sản phẩm', `Bạn có chắc muốn xóa vĩnh viễn mã <strong>${escHtml(sku)}</strong> khỏi danh mục &amp; tồn kho?`, () => {
        const idx = PRODUCTS.findIndex(p => p.sku === sku);
        if (idx !== -1) {
          PRODUCTS.splice(idx, 1);
          delete INVENTORY[sku];
          pushToBridge(null, sku, { scope: 'products' });
          render();
          showToast(`Đã xóa sản phẩm ${sku}.`);
        }
      });
    };
  });

  document.querySelectorAll('.order-filter-btn').forEach(btn => {
    btn.onclick = () => { state.orderStatusFilter = btn.dataset.ostatus; render(); };
  });
  bindSearch('order-search', 'searchOrder');
  const ordersCreateBtn = document.getElementById('orders-create-btn');
  if (ordersCreateBtn) ordersCreateBtn.onclick = openPOSModal;
  document.querySelectorAll('.quick-confirm-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('cancel-order')) { showToast('Không có quyền xác nhận đơn hàng!', 'error'); return; }
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const ok = await advanceOrderStatus(btn.dataset.oid, 'Đang giao 2h');
          if (ok) {
            render();
            showToast(`Đã xác nhận đơn ${btn.dataset.oid} — chuyển sang Đang giao 2h!`);
          }
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });
  document.querySelectorAll('.quick-complete-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('cancel-order')) { showToast('Không có quyền hoàn tất đơn hàng!', 'error'); return; }
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const ok = await advanceOrderStatus(btn.dataset.oid, 'Hoàn thành');
          if (ok) {
            render();
            showToast(`Đã hoàn tất đơn hàng ${btn.dataset.oid}!`);
          }
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });
  document.querySelectorAll('.cancel-order-btn').forEach(btn => {
    btn.onclick = () => {
      const oid = btn.dataset.oid;
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const ok = await cancelOrder(oid);
          if (ok) {
            render();
            showToast(`Đã hủy đơn ${oid} và hoàn trả tồn kho chi nhánh!`, 'warning');
          }
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });
  document.querySelectorAll('.view-order-btn').forEach(btn => {
    btn.onclick = () => openOrderDetailModal(btn.dataset.oid);
  });

  const pcTplForm = document.getElementById('pc-tpl-form');
  if (pcTplForm) {
    const syncDraftPreview = () => {
      const prevImages = Array.isArray(state.tplDraft.images) && state.tplDraft.images.length
        ? state.tplDraft.images
        : [state.tplDraft.image];
      state.tplDraft = {
        ...state.tplDraft,
        name: document.getElementById('tpl-name').value.trim() || 'PC TechToYou Custom',
        segment: document.getElementById('tpl-cat').value,
        cpu: document.getElementById('tpl-cpu').value.trim() || 'CPU',
        vga: document.getElementById('tpl-vga').value.trim() || 'VGA',
        ram: document.getElementById('tpl-ram').value.trim() || 'RAM',
        ssd: document.getElementById('tpl-ssd').value.trim() || 'SSD',
        oldPrice: Number(document.getElementById('tpl-old-price').value) || 0,
        price: Number(document.getElementById('tpl-price').value) || 0,
        images: prevImages
      };
      const d = state.tplDraft;
      const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
      setTxt('prev-segment', d.segment);
      const prevImg = document.getElementById('prev-img');
      if (prevImg) prevImg.src = d.image;
      setTxt('prev-name', d.name);
      setTxt('prev-cpu', d.cpu);
      setTxt('prev-vga', d.vga);
      setTxt('prev-ram', d.ram);
      setTxt('prev-ssd', d.ssd);
      setTxt('prev-price', fmtVND(d.price));
      setTxt('prev-photo-badge', `${d.images.length} ảnh`);
      const pct = d.oldPrice > d.price && d.oldPrice > 0 ? Math.round(((d.oldPrice - d.price) / d.oldPrice) * 100) : 0;
      const oldEl = document.getElementById('prev-old');
      const discEl = document.getElementById('prev-discount');
      if (oldEl) { oldEl.textContent = fmtVND(d.oldPrice); oldEl.style.display = pct > 0 ? '' : 'none'; }
      if (discEl) { discEl.textContent = `-${pct}%`; discEl.style.display = pct > 0 ? '' : 'none'; }
    };
    ['tpl-name', 'tpl-cat', 'tpl-cpu', 'tpl-vga', 'tpl-ram', 'tpl-ssd', 'tpl-old-price', 'tpl-price'].forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.oninput = syncDraftPreview;
        el.onchange = syncDraftPreview;
      }
    });
    const tplImgSel = document.getElementById('tpl-img');
    if (tplImgSel) {
      tplImgSel.onchange = (e) => {
        const val = e.target.value;
        state.tplDraft.image = val;
        if (!Array.isArray(state.tplDraft.images)) state.tplDraft.images = [];
        if (!state.tplDraft.images.includes(val)) state.tplDraft.images.unshift(val);
        render();
      };
    }
    const handleTplFiles = async (files) => {
      const uploaded = await uploadMediaToMinio(files, {
        entityType: 'product',
        entityId: state.editingTplSku || 'PC-TEMPLATE',
        branch: state.branch === 'ALL' ? 'HCM01' : state.branch,
        tags: ['pc-template', 'build-pc'],
        caption: state.tplDraft.name || 'Cấu hình PC mẫu'
      });
      if (!uploaded.urls.length) return;
      const existing = Array.isArray(state.tplDraft.images) ? state.tplDraft.images : [];
      state.tplDraft.images = [...uploaded.urls, ...existing].slice(0, 6);
      state.tplDraft.image = uploaded.urls[0];
      render();
      showToast(uploaded.dedupCount > 0
        ? `Đã tải lên ${uploaded.urls.length} ảnh (${uploaded.dedupCount} ảnh trùng đã được tái sử dụng)!`
        : `Đã lưu ${uploaded.urls.length} ảnh cho cấu hình PC mẫu!`);
    };
    const tplUploadInp = document.getElementById('tpl-upload-input');
    if (tplUploadInp) tplUploadInp.onchange = (e) => handleTplFiles(e.target.files);
    const tplUploadZone = document.getElementById('tpl-upload-zone');
    if (tplUploadZone) {
      tplUploadZone.ondragover = (e) => { e.preventDefault(); tplUploadZone.classList.add('drag-over'); };
      tplUploadZone.ondragleave = () => tplUploadZone.classList.remove('drag-over');
      tplUploadZone.ondrop = (e) => {
        e.preventDefault();
        tplUploadZone.classList.remove('drag-over');
        if (e.dataTransfer && e.dataTransfer.files) handleTplFiles(e.dataTransfer.files);
      };
    }
    document.querySelectorAll('[data-tpl-thumb]').forEach(el => {
      el.onclick = (ev) => {
        if (ev.target.closest('[data-tpl-del-img]')) return;
        const idx = Number(el.dataset.tplThumb);
        if (state.tplDraft.images && state.tplDraft.images[idx]) {
          state.tplDraft.image = state.tplDraft.images[idx];
          render();
        }
      };
    });
    document.querySelectorAll('[data-tpl-del-img]').forEach(btn => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const idx = Number(btn.dataset.tplDelImg);
        const next = (state.tplDraft.images || []).filter((_, i) => i !== idx);
        if (next.length) {
          state.tplDraft.images = next;
          if (!next.includes(state.tplDraft.image)) state.tplDraft.image = next[0];
          render();
        }
      };
    });
    const compList = PRODUCTS.filter(p => p.section !== 'pc' && p.category !== 'Laptop' && p.category !== 'PC Gaming');
    const bomBranchEl = document.getElementById('tpl-branch');
    const bomQtyEl = document.getElementById('tpl-build-qty');
    if (bomBranchEl) bomBranchEl.onchange = () => { state.tplDraft.branch = bomBranchEl.value; render(); };
    if (bomQtyEl) bomQtyEl.onchange = () => {
      const val = Math.max(state.editingTplSku ? 0 : 1, parseInt(bomQtyEl.value, 10) || 0);
      if (state.editingTplSku) state.tplDraft.extraQty = val;
      else state.tplDraft.buildQty = val;
      render();
    };
    document.querySelectorAll('.tpl-bom-sku').forEach(sel => {
      sel.onchange = () => {
        const idx = Number(sel.dataset.bomIdx);
        if (state.tplDraft.bom && state.tplDraft.bom[idx]) state.tplDraft.bom[idx].sku = sel.value;
        render();
      };
    });
    document.querySelectorAll('.tpl-bom-qty').forEach(inp => {
      inp.onchange = () => {
        const idx = Number(inp.dataset.bomQty);
        if (state.tplDraft.bom && state.tplDraft.bom[idx]) state.tplDraft.bom[idx].qty = Math.max(1, parseInt(inp.value, 10) || 1);
        render();
      };
    });
    document.querySelectorAll('.tpl-bom-rm').forEach(btn => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.bomRm);
        if (state.tplDraft.bom && state.tplDraft.bom.length > 1) {
          state.tplDraft.bom.splice(idx, 1);
          render();
        }
      };
    });
    const addBomBtn = document.getElementById('tpl-add-bom-btn');
    if (addBomBtn) {
      addBomBtn.onclick = () => {
        if (!Array.isArray(state.tplDraft.bom)) state.tplDraft.bom = [];
        const unused = compList.find(p => !state.tplDraft.bom.some(b => b.sku === p.sku)) || compList[0];
        if (unused) state.tplDraft.bom.push({ sku: unused.sku, qty: 1 });
        render();
      };
    }

    const cancelEditBtn = document.getElementById('tpl-cancel-edit-btn');
    if (cancelEditBtn) {
      cancelEditBtn.onclick = () => {
        state.editingTplSku = null;
        state.tplDraft.extraQty = 0;
        render();
      };
    }

    const deductBomInventory = (bom, brId, pcUnits) => {
      if (!pcUnits || pcUnits <= 0) return { ok: true };
      const needMap = {};
      (bom || []).forEach(it => {
        if (it.sku) needMap[it.sku] = (needMap[it.sku] || 0) + Math.max(1, Number(it.qty) || 1) * pcUnits;
      });
      for (const [compSku, need] of Object.entries(needMap)) {
        const avail = getStock(compSku, brId);
        if (avail < need) {
          const pName = findProduct(compSku)?.name || compSku;
          return { ok: false, message: `Kho ${branchCode(brId)} không đủ linh kiện "${pName}" (Cần ${need}, còn ${avail})!` };
        }
      }
      for (const [compSku, need] of Object.entries(needMap)) {
        if (!INVENTORY[compSku]) INVENTORY[compSku] = { HCM01: 0, HN01: 0 };
        INVENTORY[compSku][brId] = Math.max(0, (INVENTORY[compSku][brId] || 0) - need);
      }
      return { ok: true, deducted: Object.keys(needMap).length };
    };

    pcTplForm.onsubmit = (e) => {
      e.preventDefault();
      syncDraftPreview();
      const d = state.tplDraft;
      const brId = d.branch || (state.branch === 'ALL' ? 'HCM01' : state.branch);
      const bom = (Array.isArray(d.bom) ? d.bom : []).filter(it => it && it.sku).map(it => ({ sku: it.sku, qty: Math.max(1, Number(it.qty) || 1) }));
      const cpuL = d.cpu.toLowerCase();
      const pcCat = (cpuL.includes('ryzen') || cpuL.includes('amd') || /^r[579]\b/i.test(d.cpu)) ? 'ryzen'
        : (cpuL.includes('i7') || cpuL.includes('i9') || cpuL.includes('ultra')) ? 'i7' : 'i5';
      const editingSku = state.editingTplSku;
      const extraUnits = editingSku ? Math.max(0, parseInt(d.extraQty, 10) || 0) : Math.max(1, parseInt(d.buildQty, 10) || 1);
      const gallery = Array.isArray(d.images) && d.images.length ? [...d.images] : [d.image];
      const submitBtn = document.getElementById('tpl-publish-btn');
      if (submitBtn) submitBtn.disabled = true;

      trackPendingOp((async () => {
        try {
          const res = await callBackendApi('/api/pc-templates/build', {
            method: 'POST',
            body: JSON.stringify({
              sku: editingSku || null,
              name: d.name,
              segment: d.segment,
              pcCat,
              price: d.price,
              oldPrice: d.oldPrice > d.price ? d.oldPrice : null,
              image: d.image,
              gallery,
              chipSpecs: [d.cpu, d.vga, d.ram, d.ssd],
              branch: brId,
              buildQty: extraUnits,
              bom
            })
          });

          if (res.offline) {
            if (editingSku) {
              const existing = findProduct(editingSku);
              if (existing) {
                if (extraUnits > 0) {
                  const checkBom = deductBomInventory(bom.length ? bom : existing.bom, brId, extraUnits);
                  if (!checkBom.ok) { showToast(checkBom.message, 'error'); return; }
                  if (!INVENTORY[existing.sku]) INVENTORY[existing.sku] = { HCM01: 0, HN01: 0 };
                  INVENTORY[existing.sku][brId] = (INVENTORY[existing.sku][brId] || 0) + extraUnits;
                }
                existing.name = d.name;
                existing.segment = d.segment;
                existing.pcCat = pcCat;
                existing.price = d.price;
                existing.oldPrice = d.oldPrice > d.price ? d.oldPrice : null;
                existing.image = d.image;
                existing.gallery = gallery;
                existing.chipSpecs = [d.cpu, d.vga, d.ram, d.ssd];
                if (bom.length) existing.bom = bom;
                existing.assemblyBranch = brId;
                state.editingTplSku = null;
                state.tplDraft.extraQty = 0;
                pushToBridge();
                render();
                showToast(extraUnits > 0
                  ? `Đã lắp thêm ${extraUnits} bộ ${editingSku} (trừ linh kiện kho ${branchCode(brId)}) & cập nhật Storefront!`
                  : `Đã cập nhật cấu hình ${editingSku} lên Storefront!`);
                return;
              }
              state.editingTplSku = null;
            }
            const resBom = deductBomInventory(bom, brId, extraUnits);
            if (!resBom.ok) {
              showToast(resBom.message, 'error');
              return;
            }
            let sku = 'TTY-PC-' + Math.floor(1000 + Math.random() * 9000);
            while (findProduct(sku)) sku = 'TTY-PC-' + Math.floor(1000 + Math.random() * 9000);
            const prod = {
              sku, name: d.name, category: 'PC Gaming', segment: d.segment, section: 'pc', pcCat,
              brand: 'TechToYou', price: d.price, oldPrice: d.oldPrice > d.price ? d.oldPrice : null,
              warranty: 36, minStock: 3, image: d.image, gallery,
              chipSpecs: [d.cpu, d.vga, d.ram, d.ssd], bom, assemblyBranch: brId
            };
            PRODUCTS.unshift(prod);
            INVENTORY[sku] = { HCM01: 0, HN01: 0 };
            INVENTORY[sku][brId] = extraUnits;
            pushToBridge(prod);
            render();
            showToast(`Đã lắp ${extraUnits} bộ ${d.name} (${sku}) tại ${branchCode(brId)} — đã trừ ${bom.length} loại linh kiện tương ứng & đăng lên Storefront!`);
            return;
          }

          if (!res.ok) {
            showToast(res.error || 'Không thể đăng cấu hình PC mẫu!', 'error');
            await refreshAdminStateFromBackend();
            render();
            return;
          }

          const savedSku = res.data.product.sku;
          state.editingTplSku = null;
          state.tplDraft.extraQty = 0;
          await refreshAdminStateFromBackend();
          render();
          if (editingSku) {
            showToast(extraUnits > 0
              ? `Đã lắp thêm ${extraUnits} bộ ${savedSku} (trừ linh kiện kho ${branchCode(brId)}) & cập nhật Storefront!`
              : `Đã cập nhật cấu hình ${savedSku} lên Storefront!`);
          } else {
            showToast(`Đã lắp ${extraUnits} bộ ${d.name} (${savedSku}) tại ${branchCode(brId)} — đã trừ ${bom.length} loại linh kiện tương ứng & đăng lên Storefront!`);
          }
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      })());
    };
  }
  document.querySelectorAll('.edit-tpl-btn').forEach(btn => {
    btn.onclick = () => {
      const p = findProduct(btn.dataset.editTpl);
      if (!p) return;
      const chips = Array.isArray(p.chipSpecs) ? p.chipSpecs : ['CPU', 'VGA', 'RAM', 'SSD'];
      state.editingTplSku = p.sku;
      state.tplDraft = {
        name: p.name,
        segment: p.segment || 'PC Gaming',
        cpu: chips[0] || 'CPU',
        vga: chips[1] || 'VGA',
        ram: chips[2] || 'RAM',
        ssd: chips[3] || 'SSD',
        oldPrice: p.oldPrice || 0,
        price: p.price,
        image: p.image || 'assets/products/PC-WHITE.jpg',
        images: (Array.isArray(p.gallery) && p.gallery.length) ? [...p.gallery] : [p.image || 'assets/products/PC-WHITE.jpg'],
        branch: p.assemblyBranch || (state.branch === 'ALL' ? 'HCM01' : state.branch),
        buildQty: 1,
        extraQty: 0,
        bom: Array.isArray(p.bom) && p.bom.length ? p.bom.map(b => ({ ...b })) : [
          { sku: 'CPU-AMD7800X3D', qty: 1 },
          { sku: 'GPU-NV4070S', qty: 1 },
          { sku: 'RAM-COR32D5', qty: 1 },
          { sku: 'SSD-SAM990P1T', qty: 1 }
        ]
      };
      render();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    };
  });
  document.querySelectorAll('.del-tpl-btn').forEach(btn => {
    btn.onclick = () => {
      const sku = btn.dataset.delTpl;
      btn.disabled = true;
      trackPendingOp((async () => {
        try {
          const res = await callBackendApi(`/api/pc-templates/${encodeURIComponent(sku)}/unpublish`, { method: 'POST' });
          if (res.offline) {
            const refs = getProductRefs(sku);
            if (refs.length > 0) {
              showToast(`Không thể gỡ ${sku} vì đang nằm trong ${refs.join(', ')}!`, 'error');
              return;
            }
            const idx = PRODUCTS.findIndex(p => p.sku === sku);
            if (idx !== -1) {
              const prod = PRODUCTS[idx];
              if (Array.isArray(prod.bom) && INVENTORY[sku]) {
                BRANCHES.forEach(b => {
                  const rem = INVENTORY[sku][b.id] || 0;
                  if (rem > 0) {
                    prod.bom.forEach(it => {
                      if (it.sku && INVENTORY[it.sku]) {
                        INVENTORY[it.sku][b.id] = (INVENTORY[it.sku][b.id] || 0) + rem * Math.max(1, Number(it.qty) || 1);
                      }
                    });
                  }
                });
              }
              PRODUCTS.splice(idx, 1);
              delete INVENTORY[sku];
              if (state.editingTplSku === sku) state.editingTplSku = null;
              pushToBridge(null, sku);
              render();
              showToast(`Đã gỡ cấu hình PC ${sku} & hoàn trả linh kiện chưa bán về kho.`);
            }
            return;
          }
          if (!res.ok) {
            showToast(res.error || `Không thể gỡ cấu hình ${sku}!`, 'error');
            await refreshAdminStateFromBackend();
            render();
            return;
          }
          if (state.editingTplSku === sku) state.editingTplSku = null;
          await refreshAdminStateFromBackend();
          render();
          showToast(`Đã gỡ cấu hình PC ${sku} & hoàn trả linh kiện chưa bán về kho.`);
        } finally {
          btn.disabled = false;
        }
      })());
    };
  });

  const rbacSwitchBtn = document.getElementById('rbac-switch-account-btn');
  if (rbacSwitchBtn) rbacSwitchBtn.onclick = openAdminAuthModal;
  document.querySelectorAll('.perm-toggle').forEach(chk => {
    chk.onchange = () => {
      if (state.activeRole !== 'admin') {
        chk.checked = !chk.checked;
        showToast('Chỉ Quản trị viên được sửa ma trận phân quyền!', 'error');
        return;
      }
      const perm = RBAC_PERMS.find(p => p.id === chk.dataset.pid);
      if (perm) {
        perm[chk.dataset.role] = chk.checked;
        pushToBridge(null, null, { scope: 'rbac' });
        render();
        showToast(`Đã cập nhật quyền "${perm.title}" cho ${ROLE_LABELS[chk.dataset.role]}`);
      }
    };
  });
  document.querySelectorAll('.staff-role-sel').forEach(sel => {
    sel.onchange = () => {
      if (state.activeRole !== 'admin') {
        showToast('Chỉ Quản trị viên được đổi vai trò nhân sự!', 'error');
        render();
        return;
      }
      const st = findStaff(sel.dataset.sid);
      if (st) {
        st.rbacRole = sel.value;
        pushToBridge(null, null, { scope: 'staff' });
        render();
        showToast(`Đã đổi vai trò ${st.name} sang ${ROLE_LABELS[sel.value]}`);
      }
    };
  });

  document.querySelectorAll('.partner-sub-btn').forEach(btn => {
    btn.onclick = () => { state.partnerSubTab = btn.dataset.sub; state.searchPartner = ''; render(); };
  });
  bindSearch('partner-search', 'searchPartner');
  const addCustBtn = document.getElementById('add-customer-btn');
  if (addCustBtn) addCustBtn.onclick = openAddCustomerModal;
  document.querySelectorAll('.edit-cust-btn').forEach(btn => {
    btn.onclick = () => openEditCustomerModal(btn.dataset.editCust);
  });
  document.querySelectorAll('.del-cust-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('delete-customers')) { showToast('Chỉ Quản trị viên được xóa khách hàng!', 'error'); return; }
      const cid = btn.dataset.delCust;
      const refs = getCustomerRefs(cid);
      if (refs.length > 0) {
        showToast(`Không thể xóa ${cid} vì đang liên kết với ${refs.join(', ')}!`, 'error');
        return;
      }
      openConfirmModal('Xóa khách hàng', `Xóa khách hàng <strong>${escHtml(cid)}</strong>?`, () => {
        const idx = CUSTOMERS.findIndex(c => c.id === cid);
        if (idx !== -1) { CUSTOMERS.splice(idx, 1); pushToBridge(null, null, { scope: 'customers', allowCustomerDelete: true }); render(); showToast(`Đã xóa khách hàng ${cid}`); }
      });
    };
  });

  const addSupBtn = document.getElementById('add-supplier-btn');
  if (addSupBtn) addSupBtn.onclick = () => openSupplierModal(null);
  document.querySelectorAll('.edit-sup-btn').forEach(btn => {
    btn.onclick = () => openSupplierModal(btn.dataset.editSup);
  });
  document.querySelectorAll('.del-sup-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('manage-suppliers')) { showToast('Chỉ Quản trị viên được xóa Nhà cung cấp!', 'error'); return; }
      const sid = btn.dataset.delSup;
      const refs = getSupplierRefs(sid);
      if (refs.length > 0) {
        showToast(`Không thể xóa ${sid} vì đã có ${refs.join(', ')}!`, 'error');
        return;
      }
      openConfirmModal('Xóa nhà cung cấp', `Xóa nhà cung cấp <strong>${escHtml(sid)}</strong>?`, () => {
        const idx = SUPPLIERS.findIndex(s => s.id === sid);
        if (idx !== -1) { SUPPLIERS.splice(idx, 1); pushToBridge(null, null, { scope: 'suppliers' }); render(); showToast(`Đã xóa Nhà cung cấp ${sid}`); }
      });
    };
  });
  const openImpBtn = document.getElementById('open-import-btn');
  if (openImpBtn) openImpBtn.onclick = openImportModal;

  document.querySelectorAll('.edit-branch-btn').forEach(btn => {
    btn.onclick = () => openEditBranchModal(btn.dataset.editBranch);
  });
  const addStaffBtn = document.getElementById('add-staff-btn');
  if (addStaffBtn) addStaffBtn.onclick = () => openStaffModal(null);
  document.querySelectorAll('.edit-staff-btn').forEach(btn => {
    btn.onclick = () => openStaffModal(btn.dataset.editStaff);
  });
  document.querySelectorAll('.del-staff-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('manage-branches')) { showToast('Chỉ Quản trị viên được xóa nhân sự!', 'error'); return; }
      const sid = btn.dataset.delStaff;
      openConfirmModal('Xóa nhân sự', `Xóa nhân sự <strong>${escHtml(sid)}</strong> khỏi chi nhánh?`, () => {
        const idx = STAFF.findIndex(s => s.id === sid);
        if (idx !== -1) { STAFF.splice(idx, 1); pushToBridge(null, null, { scope: 'staff' }); render(); showToast(`Đã xóa nhân sự ${sid}`); }
      });
    };
  });

  bindSearch('rma-search', 'searchWarranty');
  const newRmaBtn = document.getElementById('new-rma-btn');
  if (newRmaBtn) newRmaBtn.onclick = openNewRMAModal;
  document.querySelectorAll('.open-rma-photos-btn').forEach(btn => {
    btn.onclick = () => openWarrantyPhotosModal(btn.dataset.wid);
  });
  const syncAdminPhotosBtn = document.getElementById('admin-sync-warr-photos-btn');
  if (syncAdminPhotosBtn) syncAdminPhotosBtn.onclick = () => syncAdminWarrantyPhotoQueue({ manual: true });
  const clearAdminPhotosBtn = document.getElementById('admin-clear-synced-warr-photos-btn');
  if (clearAdminPhotosBtn) {
    clearAdminPhotosBtn.onclick = async () => {
      const oq = window.TechToYouOfflineQueue;
      if (!oq) return;
      const n = await oq.clearSyncedWarrantyPhotos(state.branch === 'ALL' ? '' : state.branch);
      await refreshAdminWarrantyPhotoQueue();
      render();
      if (n > 0) showToast(`Đã dọn ${n} ảnh đã gửi xong.`);
    };
  }
  document.querySelectorAll('.admin-retry-warr-photo-btn').forEach(btn => {
    btn.onclick = async () => {
      const oq = window.TechToYouOfflineQueue;
      if (!oq) return;
      await oq.updateWarrantyPhoto(btn.dataset.pid, { status: 'pending', lastError: '' });
      await refreshAdminWarrantyPhotoQueue();
      await syncAdminWarrantyPhotoQueue({ manual: true });
    };
  });
  document.querySelectorAll('.admin-del-warr-photo-btn').forEach(btn => {
    btn.onclick = async () => {
      const oq = window.TechToYouOfflineQueue;
      if (!oq) return;
      await oq.deleteWarrantyPhoto(btn.dataset.pid);
      await refreshAdminWarrantyPhotoQueue();
      render();
    };
  });
  document.querySelectorAll('.rma-status-sel').forEach(sel => {
    sel.onchange = () => {
      const w = WARRANTIES.find(x => x.id === sel.dataset.rmaId);
      if (!w) return;
      w.status = sel.value;
      const realSerial = SERIALS.find(s => s.serial === w.serial);
      if (realSerial) {
        realSerial.status = (sel.value === 'Đã trả khách' || sel.value === 'Đã đổi mới') ? 'DaBan' : 'BaoHanh';
      }
      pushToBridge(null, null, { scope: 'warranties' });
      render();
      showToast(`Đã cập nhật tiến độ ${w.id} → ${sel.value}`);
    };
  });
  document.querySelectorAll('.del-rma-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('delete-warranty')) { showToast('Chỉ Quản trị viên được xóa phiếu RMA!', 'error'); return; }
      const wid = btn.dataset.delRma;
      openConfirmModal('Xóa phiếu bảo hành', `Xóa phiếu RMA <strong>${escHtml(wid)}</strong>?`, () => {
        const idx = WARRANTIES.findIndex(w => w.id === wid);
        if (idx !== -1) { WARRANTIES.splice(idx, 1); pushToBridge(null, null, { scope: 'warranties' }); render(); showToast(`Đã xóa phiếu ${wid}`); }
      });
    };
  });

  const refreshClusterBtn = document.getElementById('cluster-refresh-btn');
  if (refreshClusterBtn) {
    refreshClusterBtn.onclick = async () => {
      const res = await refreshClusterStatus();
      showToast(res ? `Đã cập nhật trạng thái ${res.onlineNodes}/${res.totalNodes} nodes PostgreSQL & MongoDB/MinIO` : 'Không kết nối được Backend cụm DB', res ? 'success' : 'error');
    };
  }
  const branchPick = document.getElementById('cluster-demo-branch');
  if (branchPick) {
    branchPick.onchange = () => { state.clusterDemoBranchId = Number(branchPick.value) || 2; };
  }
  document.querySelectorAll('.cluster-demo-btn').forEach(btn => {
    btn.onclick = async () => {
      const mode = btn.dataset.mode;
      const bSel = document.getElementById('cluster-demo-branch');
      const branchId = Number(bSel ? bSel.value : state.clusterDemoBranchId) || 2;
      state.clusterDemoBranchId = branchId;
      try {
        const r = await fetch('/api/cluster/query-demo', {
          method: 'POST',
          headers: adminAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ mode, branch_id: branchId })
        });
        if (r.status === 401) { handleAdminUnauthorized(''); return; }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        state.clusterDemoResult = await r.json();
        render();
        showToast('Đã thực thi truy vấn phân tán trực tiếp trên PostgreSQL 19!');
      } catch (err) {
        showToast('Lỗi truy vấn cụm PostgreSQL: ' + (err.message || err), 'error');
      }
    };
  });

  document.querySelectorAll('.cluster-routine-btn').forEach(btn => {
    btn.onclick = async () => {
      const routine = btn.dataset.routine;
      const bSel = document.getElementById('cluster-demo-branch');
      const branchId = Number(bSel ? bSel.value : state.clusterDemoBranchId) || 1;
      try {
        const r = await fetch('/api/cluster/run-routine', {
          method: 'POST',
          headers: adminAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ routine, branch_id: branchId })
        });
        if (r.status === 401) { handleAdminUnauthorized(''); return; }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        state.clusterRoutineResult = await r.json();
        await refreshClusterStatus();
        render();
        showToast(state.clusterRoutineResult.message || 'Đã chạy Stored Procedure / Trigger trên PostgreSQL!');
      } catch (err) {
        showToast('Lỗi thực thi routine: ' + (err.message || err), 'error');
      }
    };
  });

  const warrantyUniForm = document.getElementById('warranty-unified-form');
  if (warrantyUniForm) {
    warrantyUniForm.onsubmit = (e) => {
      e.preventDefault();
      state.warrantyLogQuery = (document.getElementById('warranty-unified-input')?.value || '').trim();
      runScopedUnifiedSearch('warranty');
    };
  }
  document.querySelectorAll('.warranty-unified-chip').forEach(btn => {
    btn.onclick = () => {
      state.warrantyLogQuery = btn.dataset.wq || '';
      runScopedUnifiedSearch('warranty');
    };
  });

  const orderUniForm = document.getElementById('order-unified-form');
  if (orderUniForm) {
    orderUniForm.onsubmit = (e) => {
      e.preventDefault();
      state.orderLogQuery = (document.getElementById('order-unified-input')?.value || '').trim();
      runScopedUnifiedSearch('order');
    };
  }
  document.querySelectorAll('.order-unified-chip').forEach(btn => {
    btn.onclick = () => {
      state.orderLogQuery = btn.dataset.oq || '';
      runScopedUnifiedSearch('order');
    };
  });

  const reconcileBtn = document.getElementById('cluster-reconcile-btn');
  if (reconcileBtn) {
    reconcileBtn.onclick = async () => {
      reconcileBtn.disabled = true;
      try {
        const r = await fetch('/api/media/reconcile', {
          method: 'POST',
          headers: adminAuthHeaders()
        });
        if (r.status === 401) { handleAdminUnauthorized(''); return; }
        state.clusterReconcileResult = await r.json();
        await refreshClusterStatus();
        render();
        showToast('Đã đối soát ảnh thành công!');
      } catch (err) {
        showToast('Lỗi đối soát ảnh: ' + (err.message || err), 'error');
      } finally {
        reconcileBtn.disabled = false;
      }
    };
  }

  const uniForm = document.getElementById('unified-search-form');
  if (uniForm) {
    uniForm.onsubmit = (e) => {
      e.preventDefault();
      state.unifiedQuery = (document.getElementById('unified-search-input')?.value || '').trim();
      state.unifiedEntityType = document.getElementById('unified-type-sel')?.value || 'ALL';
      runUnifiedSearch();
    };
  }
  const uniTypeSel = document.getElementById('unified-type-sel');
  if (uniTypeSel) {
    uniTypeSel.onchange = (e) => {
      state.unifiedEntityType = e.target.value;
      state.unifiedQuery = (document.getElementById('unified-search-input')?.value || '').trim();
      runUnifiedSearch();
    };
  }
  document.querySelectorAll('.unified-chip').forEach(btn => {
    btn.onclick = () => {
      state.unifiedQuery = btn.dataset.uq || '';
      runUnifiedSearch();
    };
  });
}

const sidebar = document.getElementById('sidebar');
const backdrop = document.getElementById('sidebar-backdrop');
const toggleSidebar = (open) => {
  sidebar.classList.toggle('open', open);
  backdrop.classList.toggle('hidden', !open);
};

document.getElementById('mobile-menu-btn').onclick = () => toggleSidebar(true);
document.getElementById('close-sidebar-btn').onclick = () => toggleSidebar(false);
backdrop.onclick = () => toggleSidebar(false);

document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.onclick = () => {
    const targetTab = btn.dataset.tab;
    if (!isTabAllowed(targetTab, state.activeRole)) {
      showToast(`Vai trò "${ROLE_LABELS[state.activeRole]}" không có quyền truy cập mục này!`, 'error');
      return;
    }
    state.tab = targetTab;
    toggleSidebar(false);
    render();
    if (targetTab === 'warranty') {
      refreshAdminWarrantyPhotoQueue().then(() => {
        if (state.tab === 'warranty') render();
      });
      if (state.warrantyLogResults === null) {
        runScopedUnifiedSearch('warranty');
      }
    } else if (targetTab === 'orders' && state.orderLogResults === null) {
      runScopedUnifiedSearch('order');
    } else if (targetTab === 'cluster') {
      refreshClusterStatus();
    }
  };
});

const dbPillEl = document.getElementById('db-status-pill');
if (dbPillEl) {
  dbPillEl.onclick = () => {
    if (!isTabAllowed('cluster', state.activeRole)) {
      showToast('Chỉ Quản trị viên mới xem được mục giám sát hệ thống!', 'warning');
      return;
    }
    state.tab = 'cluster';
    render();
    refreshClusterStatus();
  };
}

const adminProfileEl = document.querySelector('.admin-profile');
if (adminProfileEl) {
  adminProfileEl.style.cursor = 'pointer';
  adminProfileEl.title = 'Quản trị tài khoản & phân quyền';
  adminProfileEl.onclick = () => {
    if (state.activeRole !== 'admin') {
      openAdminAuthModal();
    } else {
      state.tab = 'rbac';
      render();
    }
  };
}

const switchAdminBtn = document.getElementById('switch-admin-auth-btn');
if (switchAdminBtn) {
  switchAdminBtn.onclick = openAdminAuthModal;
}

document.getElementById('branch-select').onchange = (e) => {
  const staffBranch = String(state.sessionStaff?.branch || 'ALL').toUpperCase();
  if (staffBranch && staffBranch !== 'ALL') {
    state.branch = staffBranch;
    e.target.value = staffBranch;
    return;
  }
  state.branch = e.target.value;
  refreshAdminWarrantyPhotoQueue().then(() => render());
};
document.getElementById('open-transfer-btn').onclick = openTransferModal;
document.getElementById('open-pos-btn').onclick = openPOSModal;
document.getElementById('mobile-pos-btn').onclick = openPOSModal;
document.getElementById('open-add-sku-btn').onclick = openAddProductModal;
document.getElementById('modal-close').onclick = closeModal;
document.getElementById('modal-root').onclick = (e) => { if (e.target.id === 'modal-root') closeModal(); };

const savedTheme = localStorage.getItem('techtoyou_theme');
if (savedTheme === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
document.getElementById('theme-toggle-btn').onclick = () => {
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  const next = isDark ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('techtoyou_theme', next);
};

async function logoutAdminSession() {
  try {
    await fetch('/api/admin/logout', {
      method: 'POST',
      headers: adminAuthHeaders()
    });
  } catch (_) {}
  setStoredAdminToken('');
  showAdminLoginScreen('Bạn đã đăng xuất khỏi hệ thống quản trị.');
}

const adminLogoutBtn = document.getElementById('admin-logout-btn');
if (adminLogoutBtn) adminLogoutBtn.onclick = logoutAdminSession;

const toggleAdminPwBtn = document.getElementById('toggle-admin-login-password');
if (toggleAdminPwBtn) {
  toggleAdminPwBtn.onclick = () => {
    const pwEl = document.getElementById('admin-login-password');
    const icEl = document.getElementById('toggle-admin-login-password-icon');
    if (!pwEl) return;
    const isHidden = pwEl.type === 'password';
    pwEl.type = isHidden ? 'text' : 'password';
    if (icEl) icEl.textContent = isHidden ? 'visibility_off' : 'visibility';
  };
}

function applyAdminNodeBranchUi(healthData) {
  const nb = healthData && healthData.nodeBranch ? String(healthData.nodeBranch).trim() : '';
  const nbCode = healthData && healthData.nodeBranchCode ? String(healthData.nodeBranchCode).trim() : nb;
  const nbName = healthData && healthData.nodeBranchName ? String(healthData.nodeBranchName).trim() : '';
  const subEl = document.getElementById('admin-login-branch-sub');
  const introEl = document.getElementById('admin-login-subtitle');
  if (nb) {
    if (subEl) subEl.textContent = `${nbCode}${nbName ? ' · ' + nbName.toUpperCase() : ''}`;
    if (introEl) {
      const label = nbName ? `${nbCode} (${nbName})` : nbCode;
      introEl.textContent = `Máy chủ chi nhánh ${label} — dành cho nhân viên chi nhánh này và Quản trị viên hệ thống.`;
    }
  }
}

async function checkAdminBackendHealth() {
  try {
    const res = await fetch('/api/health', { cache: 'no-store' });
    if (res.ok) {
      const data = await res.json().catch(() => ({}));
      applyAdminNodeBranchUi(data);
    }
    setAdminLoginConn(res.ok);
    return res.ok;
  } catch (_) {
    setAdminLoginConn(false);
    return false;
  }
}

const adminRetryBtn = document.getElementById('admin-login-retry-btn');
if (adminRetryBtn) adminRetryBtn.onclick = checkAdminBackendHealth;

const adminLoginForm = document.getElementById('admin-login-form');
if (adminLoginForm) {
  adminLoginForm.onsubmit = async (e) => {
    e.preventDefault();
    if (state.loginBusy) return;
    const identifier = (document.getElementById('admin-login-identifier')?.value || '').trim();
    const password = (document.getElementById('admin-login-password')?.value || '').trim();
    setAdminLoginError('');
    setAdminLoginNotice('');
    if (!identifier || !password) {
      setAdminLoginError('Vui lòng nhập đầy đủ tài khoản và mật khẩu.');
      return;
    }
    setAdminLoginLoading(true);
    try {
      const res = await fetch('/api/admin/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier, password })
      });
      setAdminLoginConn(true);
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok || !data.staff) {
        const fallback = res.status === 429
          ? 'Bạn đã nhập sai quá nhiều lần. Vui lòng thử lại sau ít phút.'
          : 'Thông tin đăng nhập không đúng. Vui lòng kiểm tra lại.';
        setAdminLoginError(sanitizeAdminError(data.detail, fallback));
        return;
      }
      setStoredAdminToken(data.token || '');
      state.signedIn = true;
      state.sessionStaff = data.staff;
      state.serverPermissions = data.permissions || {};
      state.activeRole = data.staff.rbacRole || 'sales';
      state.branch = data.staff.branch && data.staff.branch !== 'ALL' ? data.staff.branch : 'ALL';
      state.tab = isTabAllowed('overview', state.activeRole)
        ? 'overview'
        : (RBAC_PERMS.find(p => isTabAllowed(p.tab, state.activeRole))?.tab || 'inventory');
      const hydrated = await hydrateAdminFromBackend();
      showAdminWorkspace();
      if (hydrated) {
        showToast(`Xin chào ${data.staff.name}!`);
      }
    } catch (_) {
      setAdminLoginConn(false);
      setAdminLoginError('Không thể kết nối tới máy chủ. Vui lòng kiểm tra kết nối và thử lại.');
    } finally {
      setAdminLoginLoading(false);
    }
  };
}

async function bootstrapAdminAuth() {
  state.adminToken = getStoredAdminToken();
  setAdminLoginChecking(true);
  const okHealth = await checkAdminBackendHealth();
  if (!okHealth) {
    showAdminLoginScreen('');
    setAdminLoginConn(false);
    return;
  }
  let bootstrapNotice = '';
  try {
    const res = await fetch('/api/admin/me', {
      cache: 'no-store',
      headers: adminAuthHeaders()
    });
    if (res.ok) {
      const data = await res.json().catch(() => ({}));
      if (data && data.ok && data.staff) {
        state.signedIn = true;
        state.sessionStaff = data.staff;
        state.serverPermissions = data.permissions || {};
        state.activeRole = data.staff.rbacRole || 'sales';
        state.branch = data.staff.branch && data.staff.branch !== 'ALL' ? data.staff.branch : 'ALL';
        showAdminWorkspace();
        await hydrateAdminFromBackend();
        return;
      }
    } else if (res.status === 403) {
      const data = await res.json().catch(() => ({}));
      bootstrapNotice = sanitizeAdminError(data.detail, '');
    }
  } catch (_) {}
  setStoredAdminToken('');
  showAdminLoginScreen(bootstrapNotice);
}

bootstrapAdminAuth();

if (window.TechToYouOfflineQueue) {
  window.TechToYouOfflineQueue.subscribe(async () => {
    if (!state.signedIn) return;
    await refreshAdminWarrantyPhotoQueue();
    if (state.tab === 'warranty') render();
    if (state.warrantyPhotoModalId && !document.getElementById('modal-root')?.classList.contains('hidden')) {
      openWarrantyPhotosModal(state.warrantyPhotoModalId);
    }
  });
}

window.addEventListener('online', () => {
  if (state.signedIn) {
    syncAdminWarrantyPhotoQueue({ manual: false });
  }
});

setInterval(() => {
  if (!document.hidden && state.signedIn && state.queuedWarrantyPhotos.some(p => p.status === 'pending')) {
    syncAdminWarrantyPhotoQueue({ manual: false });
  }
}, 15000);

/* ---- UX: searchable combobox (type-to-filter dropdown) for long <select data-search> lists ---- */
(function () {
  const norm = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  function enhance(sel) {
    if (sel.dataset.enhanced) return;
    sel.dataset.enhanced = '1';
    const wrap = document.createElement('div');
    wrap.className = 'combo';
    wrap.style.cssText = sel.getAttribute('style') || '';
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'text-input combo-input';
    input.autocomplete = 'off';
    input.placeholder = sel.dataset.search || 'Gõ để tìm...';
    input.setAttribute('role', 'combobox');
    const list = document.createElement('ul');
    list.className = 'combo-list hidden';
    list.setAttribute('role', 'listbox');
    sel.style.display = 'none';
    sel.parentNode.insertBefore(wrap, sel);
    wrap.append(input, list, sel);
    let active = -1, shown = [];
    const label = () => sel.options[sel.selectedIndex]?.textContent.trim() || '';
    const place = () => {
      const r = input.getBoundingClientRect();
      const below = window.innerHeight - r.bottom;
      list.style.left = r.left + 'px';
      list.style.width = r.width + 'px';
      if (below < 200 && r.top > below) { list.style.top = 'auto'; list.style.bottom = (window.innerHeight - r.top + 2) + 'px'; }
      else { list.style.bottom = 'auto'; list.style.top = (r.bottom + 2) + 'px'; }
    };
    const render = q => {
      const toks = norm(q).split(/\s+/).filter(Boolean);
      shown = [...sel.options].filter(o => { const t = norm(o.textContent + ' ' + o.value); return toks.every(k => t.includes(k)); });
      active = Math.max(0, shown.findIndex(o => o.value === sel.value));
      list.innerHTML = shown.length
        ? shown.slice(0, 80).map((o, i) => `<li role="option" data-i="${i}" class="combo-opt${i === active ? ' active' : ''}${o.value === sel.value ? ' selected' : ''}">${o.textContent}</li>`).join('') + (shown.length > 80 ? `<li class="combo-empty">… còn ${shown.length - 80} kết quả, gõ thêm để lọc</li>` : '')
        : '<li class="combo-empty">Không tìm thấy kết quả phù hợp</li>';
    };
    const open = filter => { render(filter); place(); list.classList.remove('hidden'); list.querySelector('.active')?.scrollIntoView({ block: 'nearest' }); };
    const close = () => { list.classList.add('hidden'); input.value = label(); };
    const choose = o => {
      if (!o) return;
      const changed = sel.value !== o.value;
      sel.value = o.value;
      input.value = label();
      list.classList.add('hidden');
      if (changed) sel.dispatchEvent(new Event('change', { bubbles: true }));
    };
    input.value = label();
    input.addEventListener('focus', () => { input.select(); open(''); });
    input.addEventListener('click', () => { if (list.classList.contains('hidden')) { input.select(); open(''); } });
    input.addEventListener('input', () => open(input.value));
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (list.classList.contains('hidden')) return open('');
        active = Math.min(Math.max(active + (e.key === 'ArrowDown' ? 1 : -1), 0), Math.min(shown.length, 80) - 1);
        list.querySelectorAll('.combo-opt').forEach((li, i) => li.classList.toggle('active', i === active));
        list.querySelector('.active')?.scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter') {
        if (!list.classList.contains('hidden')) { e.preventDefault(); choose(shown[active]); }
      } else if (e.key === 'Escape') {
        if (!list.classList.contains('hidden')) { e.stopPropagation(); close(); }
      } else if (e.key === 'Tab') close();
    });
    list.addEventListener('mousedown', e => {
      e.preventDefault();
      const li = e.target.closest('.combo-opt');
      if (li) choose(shown[Number(li.dataset.i)]);
    });
    input.addEventListener('blur', () => setTimeout(close, 120));
    window.addEventListener('scroll', () => { if (!list.classList.contains('hidden')) place(); }, true);
  }
  const scan = () => document.querySelectorAll('select[data-search]:not([data-enhanced])').forEach(enhance);
  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  scan();
})();
