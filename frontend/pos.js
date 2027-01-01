// =============================================================================
// TechToYou POS — Cashier & Branch Operations (Vanilla JS, Server-Owned Data)
// =============================================================================
(function () {
  'use strict';

  const POS_TOKEN_KEY = 'techtoyou_pos_token_v1';
  const POS_SESSION_INFO_KEY = 'techtoyou_pos_session_info_v1';
  const DRAFTS_STORAGE_PREFIX = 'techtoyou_pos_drafts_v2_';
  const LEGACY_DRAFTS_STORAGE_KEY = 'techtoyou_pos_drafts_v1';
  const DENOMINATIONS = [500000, 200000, 100000, 50000, 20000, 10000, 5000, 2000, 1000];
  const OfflineQueue = window.TechToYouOfflineQueue || null;

  // Scrub legacy sensitive keys stored by older versions
  try {
    ['techcore_staff_accounts', 'techtoyou_accounts', 'techtoyou_session'].forEach((k) => {
      try { localStorage.removeItem(k); } catch (_) {}
    });
    const rawBridge = localStorage.getItem('techcore_web_bridge_v1');
    if (rawBridge) {
      const parsed = JSON.parse(rawBridge);
      if (parsed && typeof parsed === 'object') {
        const sensitiveKeys = [
          'customers', 'webOrders', 'orders', 'staff', 'suppliers',
          'transfers', 'purchaseOrders', 'serials', 'warranties',
          'orderBuildPhotos', 'rbacPerms', 'staffRoles', 'activeRole'
        ];
        let touched = false;
        sensitiveKeys.forEach((sk) => {
          if (Object.prototype.hasOwnProperty.call(parsed, sk)) {
            delete parsed[sk];
            touched = true;
          }
        });
        if (touched) localStorage.setItem('techcore_web_bridge_v1', JSON.stringify(parsed));
      }
    }
  } catch (_) {}

  const posState = {
    online: true,
    hqOnline: true,
    hqPendingCount: 0,
    hqOutboxRecent: [],
    signedIn: false,
    initialized: false,
    authToken: '',
    sessionStaff: null,
    capabilities: null,
    sessionExpiresAt: 0,
    loginBusy: false,
    logoutBusy: false,
    syncBusy: false,

    branches: [],
    staff: [],
    products: [],
    inventory: {},
    customers: [],
    orders: [],
    webOrders: [],
    transfers: [],
    serials: [],
    warranties: [],

    queuedSales: [],
    queuedPhotos: [],
    objectUrls: [],

    activeTab: 'pos',
    currentBranch: '',
    currentStaffId: '',
    loadedDraftBranch: '',

    // Warranty tab
    warrantySearch: '',
    selectedWarrantyId: null,
    warrantyPhotoBusy: false,

    // Catalog filters
    activeCat: 'all',
    activeSubCat: 'all',
    searchQuery: '',
    brandFilter: 'all',
    priceFilter: 'all',
    inStockOnly: false,
    sortBy: 'bestseller',

    // Draft carts (persisted in localStorage)
    drafts: [],
    activeDraftId: null,
    cashTouched: false,
    checkoutBusy: false,

    // Invoices tab filters
    invoiceSearch: '',
    invoiceDate: 'all',
    invoicePay: 'all',

    // Online orders tab
    onlineStatusFilter: 'all',
    onlineSearch: '',
    selectedOnlineId: null,
    onlineActionBusy: false,

    // Customers tab
    customerSearch: '',
    selectedCustomerId: null,
    addCustBusy: false,

    // Inventory & transfers tab
    invSearch: '',
    invFilterMode: 'all',
    pendingTransferIds: new Set(),
    transferSubmitBusy: false,
    transferRequestId: '',
    branchStockModalSku: null,
    transferSearch: '',
    transferSelectedSku: '',

    // Shift cash count
    openingFloat: 0,
    denomCounts: {}
  };

  DENOMINATIONS.forEach((d) => {
    posState.denomCounts[d] = 0;
  });

  // ===========================================================================
  // Helpers & Formatting
  // ===========================================================================

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtVND(n) {
    return Math.max(0, Math.round(Number(n) || 0)).toLocaleString('vi-VN') + '₫';
  }

  function fmtAbsVND(n) {
    return Math.abs(Math.round(Number(n) || 0)).toLocaleString('vi-VN') + '₫';
  }

  function normPhone(p) {
    return String(p || '').replace(/\D+/g, '');
  }

  function todayDDMMYYYY() {
    const now = new Date();
    const dd = String(now.getDate()).padStart(2, '0');
    const mm = String(now.getMonth() + 1).padStart(2, '0');
    const yyyy = now.getFullYear();
    return `${dd}/${mm}/${yyyy}`;
  }

  function nowDateTimeLabel() {
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, '0');
    const mi = String(now.getMinutes()).padStart(2, '0');
    return `${todayDDMMYYYY()} ${hh}:${mi}`;
  }

  function revokeTrackedObjectUrls() {
    if (!Array.isArray(posState.objectUrls) || posState.objectUrls.length === 0) return;
    posState.objectUrls.forEach((u) => {
      try { URL.revokeObjectURL(u); } catch (_) {}
    });
    posState.objectUrls = [];
  }

  function createTrackedBlobUrl(blob) {
    if (!blob || !(blob instanceof Blob)) return '';
    try {
      const url = URL.createObjectURL(blob);
      posState.objectUrls.push(url);
      return url;
    } catch (_) {
      return '';
    }
  }

  function extractDatePart(dateLabel) {
    const s = String(dateLabel || '').trim();
    const m = s.match(/(\d{2}\/\d{2}\/\d{4})/);
    return m ? m[1] : '';
  }

  function extractTimePart(dateLabel) {
    const s = String(dateLabel || '').trim();
    const m = s.match(/(\d{2}:\d{2})/);
    return m ? m[1] : s;
  }

  function genRequestId() {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
      return 'pos-' + crypto.randomUUID();
    }
    return 'pos-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10);
  }

  function sanitizeUserError(raw, fallback) {
    const s = String(raw || '').trim();
    if (!s) return fallback;
    if (/(postgres|pg-hq|pg-cn|mongo|minio|sql|traceback|http\s*5\d\d|failed to fetch|networkerror|\/api\/|token)/i.test(s)) {
      return fallback;
    }
    return s;
  }

  function showToast(msg, type = 'success') {
    const el = document.getElementById('pos-toast');
    const txt = document.getElementById('pos-toast-msg');
    const icon = document.getElementById('pos-toast-icon');
    if (!el || !txt) return;
    el.className = 'toast' + (type === 'error' ? ' error' : type === 'warning' ? ' warning' : '');
    if (icon) {
      if (type === 'error') {
        icon.textContent = 'error';
        icon.style.color = '#FCA5A5';
      } else if (type === 'warning') {
        icon.textContent = 'warning';
        icon.style.color = '#FCD34D';
      } else {
        icon.textContent = 'check_circle';
        icon.style.color = '#86EFAC';
      }
    }
    txt.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(el._timer);
    el._timer = setTimeout(() => el.classList.add('hidden'), 3400);
  }

  function getBranch(branchId) {
    return posState.branches.find((b) => b.id === branchId) || posState.branches[0] || {
      id: branchId || 'HCM01',
      code: branchId || 'HCM01',
      name: branchId || '',
      address: ''
    };
  }

  function getBranchDisplay(branchId) {
    const b = getBranch(branchId);
    return b.name ? `${b.code} · ${b.name}` : b.code;
  }

  function getBranchShort(branchId) {
    const b = getBranch(branchId);
    return b.name || b.code || branchId;
  }

  function getCurrentStaff() {
    if (posState.sessionStaff) return posState.sessionStaff;
    return posState.staff.find((s) => s.id === posState.currentStaffId) || null;
  }

  function findProduct(sku) {
    return posState.products.find((p) => p.sku === sku) || null;
  }

  function renderProductThumb(productOrSku, size = 'sm', extraClass = '') {
    const prod = (productOrSku && typeof productOrSku === 'object')
      ? productOrSku
      : findProduct(productOrSku);
    const imgSrc = String(prod?.image || '').trim();
    const altText = prod?.name || (typeof productOrSku === 'string' ? productOrSku : 'Sản phẩm');
    const cls = `prod-thumb prod-thumb-${size}${extraClass ? ' ' + extraClass : ''}${imgSrc ? '' : ' is-placeholder'}`;
    return `
      <span class="${cls}">
        ${imgSrc
          ? `<img src="${esc(imgSrc)}" alt="${esc(altText)}" loading="lazy" onerror="this.parentNode.classList.add('is-placeholder');this.remove();" />`
          : ''}
        <span class="prod-thumb-ph" aria-hidden="true">
          <span class="material-symbols-outlined">image</span>
        </span>
      </span>
    `;
  }

  function findCustomer(id) {
    if (!id) return null;
    return posState.customers.find((c) => c.id === id) || null;
  }

  function getPendingSaleQty(sku, branchId) {
    const b = String(branchId || '').trim().toUpperCase();
    if (!b || !sku) return 0;
    let sum = 0;
    (posState.queuedSales || []).forEach((rec) => {
      if (rec.branch !== b) return;
      if (rec.status !== 'pending' && rec.status !== 'syncing') return;
      const items = rec.payload && Array.isArray(rec.payload.items) ? rec.payload.items : [];
      items.forEach((it) => {
        if (it && it.sku === sku) sum += Math.max(0, Number(it.qty) || 0);
      });
    });
    return sum;
  }

  function getPendingSaleSerials(sku, branchId) {
    const b = String(branchId || '').trim().toUpperCase();
    const reserved = new Set();
    if (!b) return reserved;
    (posState.queuedSales || []).forEach((rec) => {
      if (rec.branch !== b) return;
      if (rec.status !== 'pending' && rec.status !== 'syncing') return;
      const items = rec.payload && Array.isArray(rec.payload.items) ? rec.payload.items : [];
      items.forEach((it) => {
        if (sku && it.sku !== sku) return;
        if (Array.isArray(it.serials)) {
          it.serials.forEach((sn) => {
            const clean = String(sn || '').trim().toUpperCase();
            if (clean) reserved.add(clean);
          });
        }
      });
    });
    return reserved;
  }

  function getStock(sku, branchId) {
    const row = posState.inventory[sku];
    if (!row) return 0;
    const raw = Math.max(0, Number(row[branchId] || 0));
    const reserved = getPendingSaleQty(sku, branchId);
    return Math.max(0, raw - reserved);
  }

  function getInStockSerials(sku, branchId) {
    const reserved = getPendingSaleSerials(sku, branchId);
    return posState.serials
      .filter((s) => s.sku === sku && s.branch === branchId && s.status === 'TrongKho' && !reserved.has(String(s.serial || '').toUpperCase()))
      .map((s) => s.serial)
      .sort();
  }

  function getOrderSerials(orderId, sku) {
    return posState.serials
      .filter((s) => s.orderId === orderId && (!sku || s.sku === sku))
      .map((s) => s.serial);
  }

  function calcOrderTotal(order) {
    if (order && Number(order.total) > 0) return Number(order.total);
    return (order?.items || []).reduce((sum, it) => sum + (Number(it.price) || 0) * (Number(it.qty) || 1), 0);
  }

  function resolveOrderCustomer(order) {
    const c = findCustomer(order.customerId);
    return {
      name: order.customerName || c?.name || 'Khách lẻ',
      phone: order.phone || c?.phone || ''
    };
  }

  function classifyProduct(p) {
    const sec = String(p.section || '').toLowerCase();
    const cat = String(p.category || '').toLowerCase();
    if (sec === 'pc' || cat === 'pc gaming' || cat.includes('pc lắp')) return 'pc';
    if (sec === 'laptop' || cat === 'laptop') return 'laptop';
    if (cat === 'màn hình' || sec === 'monitor') return 'monitor';
    if (cat === 'gaming gear' || sec === 'gear') return 'gear';
    return 'component';
  }

  function getSoldCountMap() {
    const map = {};
    posState.orders.forEach((o) => {
      if (o.status === 'Đã hủy') return;
      (o.items || []).forEach((it) => {
        map[it.sku] = (map[it.sku] || 0) + (Number(it.qty) || 1);
      });
    });
    return map;
  }

  // ===========================================================================
  // Auth Token (sessionStorage) & Per-Branch Held Drafts (localStorage)
  // ===========================================================================

  function getStoredToken() {
    try {
      return sessionStorage.getItem(POS_TOKEN_KEY) || '';
    } catch (_) {
      return '';
    }
  }

  function setStoredToken(token) {
    posState.authToken = String(token || '');
    try {
      if (posState.authToken) {
        sessionStorage.setItem(POS_TOKEN_KEY, posState.authToken);
      } else {
        sessionStorage.removeItem(POS_TOKEN_KEY);
      }
    } catch (_) {}
  }

  function getStoredSessionInfo() {
    try {
      const raw = sessionStorage.getItem(POS_SESSION_INFO_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.staff || !parsed.staff.branch) return null;
      if (parsed.expiresAt && Number(parsed.expiresAt) > 0 && (Date.now() / 1000) >= Number(parsed.expiresAt)) {
        sessionStorage.removeItem(POS_SESSION_INFO_KEY);
        return null;
      }
      return parsed;
    } catch (_) {
      return null;
    }
  }

  function setStoredSessionInfo(staff, expiresAt) {
    if (!staff || !staff.branch) return;
    // Never store passwords — only non-sensitive staff display identity for current tab session
    const safeStaff = {
      id: String(staff.id || ''),
      name: String(staff.name || ''),
      role: String(staff.role || ''),
      branch: String(staff.branch || '').trim().toUpperCase()
    };
    const exp = Number(expiresAt) || posState.sessionExpiresAt || 0;
    posState.sessionExpiresAt = exp;
    try {
      sessionStorage.setItem(POS_SESSION_INFO_KEY, JSON.stringify({
        staff: safeStaff,
        capabilities: posState.capabilities || null,
        expiresAt: exp
      }));
    } catch (_) {}
  }

  function clearStoredSessionInfo() {
    posState.sessionExpiresAt = 0;
    try { sessionStorage.removeItem(POS_SESSION_INFO_KEY); } catch (_) {}
  }

  function clearStoredToken() {
    setStoredToken('');
    clearStoredSessionInfo();
  }

  function draftsStorageKey(branchId) {
    return DRAFTS_STORAGE_PREFIX + String(branchId || 'UNKNOWN');
  }

  function createEmptyDraft(branchId) {
    const branchDrafts = posState.drafts.filter((d) => d.branch === branchId);
    const maxNum = branchDrafts.reduce((m, d) => Math.max(m, Number(d.number) || 0), 0);
    const nextNum = maxNum + 1;
    return {
      id: 'draft-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6),
      number: nextNum,
      branch: branchId,
      held: false,
      customerId: null,
      paymentMethod: 'Tiền mặt',
      cashGiven: 0,
      clientRequestId: genRequestId(),
      items: []
    };
  }

  function normalizeDraftList(rawDrafts, branchId) {
    if (!Array.isArray(rawDrafts)) return [];
    return rawDrafts
      .filter((d) => d && typeof d === 'object' && d.id && String(d.branch || branchId) === branchId)
      .map((d) => ({
        id: String(d.id),
        number: Number(d.number) || 1,
        branch: branchId,
        held: Boolean(d.held),
        customerId: d.customerId || null,
        paymentMethod: d.paymentMethod || 'Tiền mặt',
        cashGiven: Math.max(0, Number(d.cashGiven) || 0),
        clientRequestId: d.clientRequestId || genRequestId(),
        items: Array.isArray(d.items)
          ? d.items
              .filter((it) => it && it.sku && Number(it.qty) > 0)
              .map((it) => {
                const q = Math.max(1, parseInt(it.qty, 10) || 1);
                const sns = Array.isArray(it.serials) ? it.serials.slice(0, q).map((s) => String(s || '')) : [];
                while (sns.length < q) sns.push('');
                return { sku: String(it.sku), qty: q, serials: sns };
              })
          : []
      }));
  }

  function loadDraftsForBranch(branchId) {
    const bId = String(branchId || '').trim();
    posState.drafts = [];
    posState.activeDraftId = null;
    posState.loadedDraftBranch = bId;
    if (!bId) return;

    try {
      const raw = localStorage.getItem(draftsStorageKey(bId));
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.drafts)) {
          posState.drafts = normalizeDraftList(parsed.drafts, bId);
          posState.activeDraftId = parsed.activeDraftId || null;
        }
      } else {
        // One-time migration of legacy drafts belonging to this branch only
        const legacyRaw = localStorage.getItem(LEGACY_DRAFTS_STORAGE_KEY);
        if (legacyRaw) {
          const legacyParsed = JSON.parse(legacyRaw);
          if (legacyParsed && Array.isArray(legacyParsed.drafts)) {
            const migrated = normalizeDraftList(
              legacyParsed.drafts.filter((d) => d && d.branch === bId),
              bId
            );
            if (migrated.length > 0) {
              posState.drafts = migrated;
              posState.activeDraftId = migrated.some((d) => d.id === legacyParsed.activeDraftId)
                ? legacyParsed.activeDraftId
                : migrated[0].id;
            }
          }
        }
      }
    } catch (_) {}
    ensureBranchDraft();
  }

  function saveDrafts() {
    const bId = String(posState.currentBranch || '').trim();
    if (!bId) return;
    try {
      const branchOnly = posState.drafts.filter((d) => d.branch === bId);
      localStorage.setItem(draftsStorageKey(bId), JSON.stringify({
        drafts: branchOnly,
        activeDraftId: posState.activeDraftId
      }));
    } catch (_) {}
  }

  function getBranchDrafts() {
    return posState.drafts.filter((d) => d.branch === posState.currentBranch);
  }

  function ensureBranchDraft() {
    if (!posState.currentBranch) {
      return createEmptyDraft('');
    }
    const list = getBranchDrafts();
    if (list.length === 0) {
      const fresh = createEmptyDraft(posState.currentBranch);
      posState.drafts.push(fresh);
      posState.activeDraftId = fresh.id;
      saveDrafts();
      return fresh;
    }
    const found = list.find((d) => d.id === posState.activeDraftId);
    if (!found) {
      posState.activeDraftId = list[0].id;
      saveDrafts();
      return list[0];
    }
    return found;
  }

  function getActiveDraft() {
    return ensureBranchDraft();
  }

  // ===========================================================================
  // Sign-In Screen, Session Handling & Server Communication
  // ===========================================================================

  function setOnline(isOnline) {
    posState.online = Boolean(isOnline);

    // POS top bar connection state (Online / Branch-Only / Offline)
    const connBtn = document.getElementById('conn-status-btn');
    const connLabel = document.getElementById('conn-label');
    const offlineBanner = document.getElementById('pos-offline-banner');
    const branchOnlyBanner = document.getElementById('pos-branch-only-banner');
    const shiftPill = document.getElementById('pos-shift-pill');
    const checkoutBtn = document.getElementById('checkout-print-btn');

    const isBranchOnly = posState.online && !posState.hqOnline;

    if (connBtn && connLabel) {
      if (!posState.online) {
        connBtn.className = 'conn-pill offline';
        connLabel.textContent = 'Ngoại tuyến';
      } else if (isBranchOnly) {
        connBtn.className = 'conn-pill branch-only';
        connLabel.textContent = 'Bán tại chi nhánh';
      } else {
        connBtn.className = 'conn-pill online';
        connLabel.textContent = 'Đang kết nối';
      }
    }
    if (offlineBanner) {
      offlineBanner.classList.toggle('hidden', posState.online);
    }
    if (branchOnlyBanner) {
      branchOnlyBanner.classList.toggle('hidden', !isBranchOnly);
    }
    if (shiftPill) {
      if (!posState.online) {
        shiftPill.className = 'badge badge-warning';
        shiftPill.textContent = 'Bán ngoại tuyến';
      } else if (isBranchOnly) {
        shiftPill.className = 'badge badge-warning';
        shiftPill.textContent = 'Chế độ chi nhánh';
      } else {
        shiftPill.className = 'badge badge-success';
        shiftPill.textContent = 'Đang mở quầy';
      }
    }
    if (checkoutBtn) {
      // Cashier stays able to sell offline (orders queue durably on device)
      checkoutBtn.disabled = posState.checkoutBusy;
    }

    // Sign-in screen connection state
    const loginPill = document.getElementById('login-conn-pill');
    const loginConnLbl = document.getElementById('login-conn-label');
    const loginOffline = document.getElementById('login-offline-banner');
    if (loginPill && loginConnLbl) {
      loginPill.className = 'conn-pill ' + (posState.online ? 'online' : 'offline');
      loginConnLbl.textContent = posState.online ? 'Đang kết nối' : 'Ngoại tuyến';
    }
    if (loginOffline) {
      loginOffline.classList.toggle('hidden', posState.online);
    }
  }

  function setLoginError(msg) {
    const box = document.getElementById('login-error-box');
    const txt = document.getElementById('login-error-text');
    if (!box || !txt) return;
    if (!msg) {
      box.classList.add('hidden');
      txt.textContent = '';
    } else {
      txt.textContent = msg;
      box.classList.remove('hidden');
    }
  }

  function setLoginNotice(msg) {
    const box = document.getElementById('login-notice-banner');
    const txt = document.getElementById('login-notice-text');
    if (!box || !txt) return;
    if (!msg) {
      box.classList.add('hidden');
      txt.textContent = '';
    } else {
      txt.textContent = msg;
      box.classList.remove('hidden');
    }
  }

  function setLoginChecking(isChecking) {
    const box = document.getElementById('login-checking-banner');
    if (box) box.classList.toggle('hidden', !isChecking);
    const idInp = document.getElementById('login-identifier');
    const pwInp = document.getElementById('login-password');
    const toggleBtn = document.getElementById('toggle-login-password');
    const submitBtn = document.getElementById('login-submit-btn');
    const disabled = Boolean(isChecking || posState.loginBusy);
    if (idInp) idInp.disabled = disabled;
    if (pwInp) pwInp.disabled = disabled;
    if (toggleBtn) toggleBtn.disabled = disabled;
    if (submitBtn) submitBtn.disabled = disabled;
  }

  function setLoginLoading(isLoading) {
    posState.loginBusy = Boolean(isLoading);
    const idInp = document.getElementById('login-identifier');
    const pwInp = document.getElementById('login-password');
    const toggleBtn = document.getElementById('toggle-login-password');
    const submitBtn = document.getElementById('login-submit-btn');
    const spinner = document.getElementById('login-submit-spinner');
    const icon = document.getElementById('login-submit-icon');
    const label = document.getElementById('login-submit-label');

    if (idInp) idInp.disabled = posState.loginBusy;
    if (pwInp) pwInp.disabled = posState.loginBusy;
    if (toggleBtn) toggleBtn.disabled = posState.loginBusy;
    if (submitBtn) submitBtn.disabled = posState.loginBusy;
    if (spinner) spinner.classList.toggle('hidden', !posState.loginBusy);
    if (icon) icon.classList.toggle('hidden', posState.loginBusy);
    if (label) label.textContent = posState.loginBusy ? 'Đang đăng nhập...' : 'Đăng nhập quầy thu ngân';
  }

  function resetPosRuntimeData() {
    posState.signedIn = false;
    posState.initialized = false;
    posState.sessionStaff = null;
    posState.capabilities = null;
    posState.sessionExpiresAt = 0;
    posState.hqOnline = true;
    posState.hqPendingCount = 0;
    posState.hqOutboxRecent = [];
    posState.currentBranch = '';
    posState.currentStaffId = '';
    posState.loadedDraftBranch = '';
    posState.branches = [];
    posState.staff = [];
    posState.products = [];
    posState.inventory = {};
    posState.customers = [];
    posState.orders = [];
    posState.webOrders = [];
    posState.transfers = [];
    posState.serials = [];
    posState.warranties = [];
    posState.queuedSales = [];
    posState.queuedPhotos = [];
    revokeTrackedObjectUrls();
    posState.drafts = [];
    posState.activeDraftId = null;
    posState.cashTouched = false;
    posState.selectedOnlineId = null;
    posState.selectedCustomerId = null;
    posState.selectedWarrantyId = null;
    posState.pendingTransferIds.clear();
    posState.openingFloat = 0;
    DENOMINATIONS.forEach((d) => {
      posState.denomCounts[d] = 0;
    });

    const openFloatEl = document.getElementById('opening-float-input');
    if (openFloatEl) openFloatEl.value = '0';
    const shiftNoteEl = document.getElementById('shift-note');
    if (shiftNoteEl) shiftNoteEl.value = '';
    const denomWrap = document.getElementById('denom-container');
    if (denomWrap) {
      denomWrap.dataset.built = '';
      denomWrap.innerHTML = '';
    }
    ['branch-stock-modal', 'transfer-modal', 'add-customer-modal', 'receipt-modal', 'offline-queue-modal'].forEach(closeModal);
    setCheckoutError('');
  }

  function showLoginScreen(noticeMsg = '') {
    resetPosRuntimeData();
    const shell = document.getElementById('pos-app-shell');
    const loginScreen = document.getElementById('pos-login-screen');
    if (shell) shell.classList.add('hidden');
    if (loginScreen) loginScreen.classList.remove('hidden');

    const pwInp = document.getElementById('login-password');
    const toggleBtn = document.getElementById('toggle-login-password');
    const toggleIcon = document.getElementById('toggle-login-password-icon');
    if (pwInp) {
      pwInp.value = '';
      pwInp.type = 'password';
    }
    if (toggleBtn) {
      toggleBtn.setAttribute('aria-pressed', 'false');
      toggleBtn.setAttribute('aria-label', 'Hiện mật khẩu');
    }
    if (toggleIcon) toggleIcon.textContent = 'visibility';

    setLoginChecking(false);
    setLoginLoading(false);
    setLoginError('');
    setLoginNotice(noticeMsg);
    switchTab('pos');

    const idInp = document.getElementById('login-identifier');
    if (idInp) setTimeout(() => idInp.focus(), 40);
  }

  function showPosWorkspace() {
    const loginScreen = document.getElementById('pos-login-screen');
    const shell = document.getElementById('pos-app-shell');
    if (loginScreen) loginScreen.classList.add('hidden');
    if (shell) shell.classList.remove('hidden');
    setLoginChecking(false);
    setLoginError('');
    setLoginNotice('');
  }

  function handleUnauthorized(serverMsg) {
    clearStoredToken();
    const msg = sanitizeUserError(
      serverMsg,
      'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'
    );
    showLoginScreen(msg);
  }

  function authHeaders(extra = {}) {
    const headers = { ...extra };
    if (posState.authToken) {
      headers['X-POS-Token'] = posState.authToken;
    }
    return headers;
  }

  async function apiPost(url, payload) {
    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: payload !== undefined ? JSON.stringify(payload) : undefined
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        setOnline(true);
        handleUnauthorized(data.detail || data.message || '');
        return {
          ok: false,
          status: 401,
          unauthorized: true,
          error: 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'
        };
      }
      if (res.status >= 502 && res.status <= 504) {
        if (res.status === 503 && typeof data.detail === 'string' && data.detail.trim()) {
          setOnline(true);
          return {
            ok: false,
            status: 503,
            networkError: true,
            error: sanitizeUserError(data.detail, 'Tạm mất kết nối chi nhánh — vui lòng thử lại khi có mạng.')
          };
        }
        setOnline(false);
        return {
          ok: false,
          status: res.status,
          networkError: true,
          error: 'Mất kết nối máy chủ — thao tác chưa được thực hiện.'
        };
      }
      setOnline(true);
      if (!res.ok) {
        const rawMsg = Array.isArray(data.detail)
          ? 'Dữ liệu gửi lên chưa hợp lệ, vui lòng kiểm tra lại.'
          : (data.detail || data.message || '');
        return {
          ok: false,
          status: res.status,
          error: sanitizeUserError(rawMsg, 'Không thể hoàn tất thao tác. Vui lòng thử lại.')
        };
      }
      return { ok: true, data };
    } catch (_) {
      setOnline(false);
      return {
        ok: false,
        status: 0,
        networkError: true,
        error: 'Mất kết nối máy chủ — thao tác chưa được thực hiện.'
      };
    }
  }

  async function fetchPosState(showToastOnFail = false) {
    if (!posState.authToken) {
      showLoginScreen();
      return false;
    }
    try {
      const res = await fetch('/api/pos/state', {
        cache: 'no-store',
        headers: authHeaders()
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        setOnline(true);
        handleUnauthorized(data.detail || data.message || '');
        return false;
      }
      if (!res.ok) {
        if (res.status >= 500) setOnline(false);
        if (showToastOnFail) showToast('Mất kết nối máy chủ — không thể tải dữ liệu.', 'error');
        return false;
      }
      setOnline(true);

      const sessionStaff = data.sessionStaff || null;
      const serverBranch = String(data.currentBranch || sessionStaff?.branch || '').trim();
      if (!sessionStaff || !serverBranch) {
        handleUnauthorized('Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.');
        return false;
      }

      posState.sessionStaff = sessionStaff;
      posState.capabilities = data.posCapabilities || null;
      posState.currentBranch = serverBranch;
      posState.currentStaffId = sessionStaff.id || '';
      posState.signedIn = true;
      posState.hqOnline = data.hqOnline !== false;
      posState.hqPendingCount = Math.max(0, Number(data.hqPendingCount) || 0);
      setStoredSessionInfo(sessionStaff, posState.sessionExpiresAt);

      posState.branches = Array.isArray(data.branches) ? data.branches : [];
      posState.staff = Array.isArray(data.staff) ? data.staff : [];
      posState.inventory = data.inventory && typeof data.inventory === 'object' ? data.inventory : {};
      posState.customers = Array.isArray(data.customers) ? data.customers : [];
      posState.orders = Array.isArray(data.orders) ? data.orders : [];
      posState.webOrders = Array.isArray(data.webOrders) ? data.webOrders : [];
      posState.transfers = Array.isArray(data.transfers) ? data.transfers : [];
      posState.serials = Array.isArray(data.serials) ? data.serials : [];
      posState.products = Array.isArray(data.products) ? data.products : [];
      posState.warranties = Array.isArray(data.warranties) ? data.warranties : [];

      if (OfflineQueue) {
        OfflineQueue.savePosSnapshot(posState.currentBranch, data).catch(() => {});
      }
      if (typeof caches !== 'undefined' && Array.isArray(posState.products) && posState.products.length) {
        (async () => {
          try {
            const cache = await caches.open('techtoyou-pos-assets-v1');
            const seen = new Set();
            for (const p of posState.products) {
              const rawUrl = String((p && p.image) || '').trim();
              if (!rawUrl || seen.has(rawUrl)) continue;
              if (!rawUrl.startsWith('/api/media/hash/') && !rawUrl.startsWith('assets/') && !rawUrl.startsWith('/assets/')) continue;
              seen.add(rawUrl);
              const reqUrl = rawUrl.startsWith('/') ? rawUrl : '/' + rawUrl;
              const hit = await cache.match(reqUrl);
              if (!hit) {
                const res = await fetch(reqUrl, { cache: 'default' });
                if (res && res.ok) {
                  await cache.put(reqUrl, res.clone());
                }
              }
            }
          } catch (_) {}
        })();
      }

      if (posState.loadedDraftBranch !== posState.currentBranch) {
        loadDraftsForBranch(posState.currentBranch);
      } else {
        ensureBranchDraft();
      }

      if (posState.customers.length > 0 && !posState.customers.some((c) => c.id === posState.selectedCustomerId)) {
        posState.selectedCustomerId = posState.customers[0].id;
      }
      if (posState.warranties.length > 0 && !posState.warranties.some((w) => w.id === posState.selectedWarrantyId)) {
        posState.selectedWarrantyId = posState.warranties[0].id;
      }

      await refreshLocalQueues();
      setOnline(true);
      posState.initialized = true;
      showPosWorkspace();
      renderAll();
      return true;
    } catch (_) {
      setOnline(false);
      if (showToastOnFail) showToast('Mất kết nối máy chủ — không thể tải dữ liệu.', 'error');
      return false;
    }
  }

  function applyPosNodeBranchUi(healthData) {
    const nb = healthData && healthData.nodeBranch ? String(healthData.nodeBranch).trim() : '';
    const nbCode = healthData && healthData.nodeBranchCode ? String(healthData.nodeBranchCode).trim() : nb;
    const nbName = healthData && healthData.nodeBranchName ? String(healthData.nodeBranchName).trim() : '';
    const subEl = document.getElementById('login-branch-sub');
    const introEl = document.getElementById('login-subtitle');
    if (nb) {
      if (subEl) subEl.textContent = `${nbCode}${nbName ? ' · ' + nbName.toUpperCase() : ''}`;
      if (introEl) {
        const label = nbName ? `${nbCode} (${nbName})` : nbCode;
        introEl.textContent = `Chỉ nhân viên chi nhánh ${label} mới được đăng nhập quầy thu ngân này.`;
      }
    }
  }

  async function probeServerHealth() {
    try {
      const res = await fetch('/api/health', { cache: 'no-store' });
      const ok = res.ok;
      if (ok) {
        const data = await res.json().catch(() => ({}));
        applyPosNodeBranchUi(data);
      }
      setOnline(ok);
      return ok;
    } catch (_) {
      setOnline(false);
      return false;
    }
  }

  async function checkHealthSilent() {
    if (document.hidden) return;
    if (posState.signedIn && posState.authToken) {
      try {
        const res = await fetch('/api/pos/me', {
          cache: 'no-store',
          headers: authHeaders()
        });
        if (res.status === 401 || res.status === 403) {
          const data = await res.json().catch(() => ({}));
          setOnline(true);
          handleUnauthorized(data.detail || data.message || '');
          return;
        }
        const wasOffline = !posState.online;
        if (res.ok) {
          const meData = await res.json().catch(() => ({}));
          if (meData && meData.expiresAt && posState.sessionStaff) {
            setStoredSessionInfo(posState.sessionStaff, meData.expiresAt);
          }
          setOnline(true);
          const hasPendingLocal =
            posState.queuedSales.some((s) => s.status === 'pending') ||
            posState.queuedPhotos.some((p) => p.status === 'pending');
          if (wasOffline || hasPendingLocal || posState.hqPendingCount > 0 || !posState.hqOnline) {
            await syncOfflineQueues({ manual: false });
          }
          if (wasOffline) {
            await fetchPosState(false);
          }
        } else {
          setOnline(false);
        }
      } catch (_) {
        setOnline(false);
      }
      return;
    }
    await probeServerHealth();
  }

  async function submitPosLogin(e) {
    e.preventDefault();
    if (posState.loginBusy) return;
    setLoginError('');

    const idInp = document.getElementById('login-identifier');
    const pwInp = document.getElementById('login-password');
    const identifier = String(idInp?.value || '').trim();
    const password = String(pwInp?.value || '');

    if (!identifier || !password) {
      setLoginError('Vui lòng nhập đầy đủ mã nhân viên (hoặc email) và mật khẩu.');
      if (!identifier && idInp) idInp.focus();
      else if (pwInp) pwInp.focus();
      return;
    }

    setLoginLoading(true);
    try {
      const res = await fetch('/api/pos/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier, password })
      });
      const data = await res.json().catch(() => ({}));
      if (res.status >= 502 && res.status <= 504) {
        setOnline(false);
        setLoginError('Mất kết nối máy chủ — chưa thể đăng nhập lúc này.');
        return;
      }
      setOnline(true);
      if (!res.ok || !data.ok || !data.token) {
        const msg = Array.isArray(data.detail)
          ? 'Thông tin đăng nhập chưa hợp lệ.'
          : sanitizeUserError(data.detail || data.message, 'Không thể đăng nhập. Vui lòng kiểm tra lại tài khoản.');
        setLoginError(msg);
        if (pwInp) {
          pwInp.value = '';
          pwInp.focus();
        }
        return;
      }

      setStoredToken(data.token);
      posState.sessionStaff = data.staff || null;
      posState.capabilities = data.posCapabilities || null;
      if (data.staff) {
        setStoredSessionInfo(data.staff, data.expiresAt || 0);
      }
      const loaded = await fetchPosState(false);
      if (loaded) {
        const st = getCurrentStaff();
        showToast(`Xin chào ${st?.name || 'nhân viên'} — đã mở quầy ${getBranchDisplay(posState.currentBranch)}.`);
        // Auto-sync any pending sales/photos saved earlier on this device for this branch
        syncOfflineQueues({ manual: false });
      } else if (posState.authToken) {
        setLoginError('Đăng nhập thành công nhưng không tải được dữ liệu quầy. Vui lòng thử lại.');
      }
    } catch (_) {
      setOnline(false);
      setLoginError('Mất kết nối máy chủ — không thể gửi yêu cầu đăng nhập.');
    } finally {
      setLoginLoading(false);
    }
  }

  async function handlePosLogout() {
    if (posState.logoutBusy) return;
    posState.logoutBusy = true;
    const btn = document.getElementById('pos-logout-btn');
    if (btn) btn.disabled = true;

    const tok = posState.authToken;
    try {
      if (tok) {
        await fetch('/api/pos/logout', {
          method: 'POST',
          headers: { 'X-POS-Token': tok }
        }).catch(() => {});
      }
    } finally {
      clearStoredToken();
      posState.logoutBusy = false;
      if (btn) btn.disabled = false;
      showLoginScreen('Bạn đã đăng xuất khỏi quầy thu ngân. Mời nhân viên ca tiếp theo đăng nhập.');
      probeServerHealth();
    }
  }

  async function restoreOfflineSessionFromCache() {
    const info = getStoredSessionInfo();
    if (!info || !info.staff || !info.staff.branch || !OfflineQueue) return false;
    try {
      const snap = await OfflineQueue.loadPosSnapshot(info.staff.branch);
      if (!snap || !snap.data) return false;
      const data = snap.data;
      posState.sessionStaff = info.staff;
      // Bản lưu có thể do đồng nghiệp khác tạo trên cùng máy: chỉ dùng quyền trong đó khi đúng người
      posState.capabilities = info.capabilities || (data.sessionStaff?.id === info.staff.id ? data.posCapabilities : null) || null;
      posState.sessionExpiresAt = Number(info.expiresAt) || 0;
      posState.currentBranch = info.staff.branch;
      posState.currentStaffId = info.staff.id || '';
      posState.signedIn = true;
      posState.hqOnline = false;

      posState.branches = Array.isArray(data.branches) ? data.branches : [];
      posState.staff = Array.isArray(data.staff) ? data.staff : [];
      posState.products = Array.isArray(data.products) ? data.products : [];
      posState.inventory = data.inventory && typeof data.inventory === 'object' ? data.inventory : {};
      posState.customers = Array.isArray(data.customers) ? data.customers : [];
      posState.orders = Array.isArray(data.orders) ? data.orders : [];
      posState.webOrders = Array.isArray(data.webOrders) ? data.webOrders : [];
      posState.transfers = Array.isArray(data.transfers) ? data.transfers : [];
      posState.serials = Array.isArray(data.serials) ? data.serials : [];
      posState.warranties = Array.isArray(data.warranties) ? data.warranties : [];

      loadDraftsForBranch(posState.currentBranch);
      if (posState.customers.length > 0 && !posState.customers.some((c) => c.id === posState.selectedCustomerId)) {
        posState.selectedCustomerId = posState.customers[0].id;
      }
      if (posState.warranties.length > 0 && !posState.warranties.some((w) => w.id === posState.selectedWarrantyId)) {
        posState.selectedWarrantyId = posState.warranties[0].id;
      }

      await refreshLocalQueues();
      posState.initialized = true;
      setOnline(false);
      showPosWorkspace();
      renderAll();
      showToast('Đang làm việc ngoại tuyến bằng danh mục và tồn kho đã lưu trên máy.', 'warning');
      return true;
    } catch (_) {
      return false;
    }
  }

  async function bootstrapAuthSession() {
    const savedToken = getStoredToken();
    if (!savedToken) {
      showLoginScreen('');
      await probeServerHealth();
      return;
    }

    posState.authToken = savedToken;
    setLoginNotice('');
    setLoginError('');
    setLoginChecking(true);
    const loaded = await fetchPosState(false);
    if (loaded) {
      syncOfflineQueues({ manual: false });
      return;
    }
    if (!posState.authToken) {
      await probeServerHealth();
      return;
    }
    if (!loaded && posState.authToken) {
      // Network failure while restoring an active session: stay signed in using cached catalogue & stock
      const restoredOffline = await restoreOfflineSessionFromCache();
      if (!restoredOffline) {
        setLoginChecking(false);
        setOnline(false);
      }
    }
  }

  // ===========================================================================
  // Render Top Bar & All Tabs
  // ===========================================================================

  function renderTopBar() {
    const br = getBranch(posState.currentBranch);
    const st = getCurrentStaff();

    const subEl = document.getElementById('topbar-branch-sub');
    if (subEl) {
      const addrPart = br.name || br.code || '';
      subEl.textContent = `QUẦY SALE & THU NGÂN • ${br.code || posState.currentBranch}${addrPart ? ' · ' + addrPart : ''}`;
    }

    const staffLbl = document.getElementById('topbar-staff-label');
    if (staffLbl) {
      staffLbl.textContent = st ? `${st.name} • ${st.role || 'Nhân viên'}` : '—';
    }

    const branchChip = document.getElementById('topbar-branch-chip');
    if (branchChip) {
      branchChip.textContent = br.code || posState.currentBranch || '--';
    }

    const onlinePendingCount = posState.webOrders.filter(
      (o) => o.branch === posState.currentBranch && o.status !== 'Hoàn thành' && o.status !== 'Đã hủy'
    ).length;
    const navOnlineBadge = document.getElementById('nav-online-count');
    if (navOnlineBadge) {
      navOnlineBadge.textContent = String(onlinePendingCount);
      navOnlineBadge.classList.toggle('hidden', onlinePendingCount === 0);
    }

    const stuckTransferCount = (posState.transfers || []).filter(
      (t) => (t.from === posState.currentBranch || t.to === posState.currentBranch) && isTransferStuck(t)
    ).length;
    const navInvStuckBadge = document.getElementById('nav-inventory-stuck-count');
    if (navInvStuckBadge) {
      navInvStuckBadge.textContent = String(stuckTransferCount);
      navInvStuckBadge.classList.toggle('hidden', stuckTransferCount === 0);
    }
  }

  // Máy chủ trả quyền của người đang trực trong posCapabilities. Giao diện chỉ ẩn phần không dùng được,
  // việc chặn vẫn do máy chủ thực hiện.
  const TAB_CAPABILITY = { pos: 'canSell', orders: 'canSell', shift: 'canSell', customers: 'canManageCustomers' };

  function can(capability) {
    return !capability || !posState.capabilities || posState.capabilities[capability] !== false;
  }

  function applyPosCapabilities() {
    document.querySelectorAll('.pos-nav-tab').forEach((b) => {
      b.classList.toggle('hidden', !can(TAB_CAPABILITY[b.dataset.posTab]));
    });
    ['open-transfer-btn', 'bs-request-transfer-btn'].forEach((id) => {
      document.getElementById(id)?.classList.toggle('hidden', !can('canTransferStock'));
    });
    if (!can(TAB_CAPABILITY[posState.activeTab])) switchTab('warranty');
  }

  function renderAll() {
    revokeTrackedObjectUrls();
    applyPosCapabilities();
    renderTopBar();
    renderQueuePill();
    renderPosTab();
    renderInvoicesTab();
    renderOnlineOrdersTab();
    renderCustomersTab();
    renderInventoryTab();
    renderWarrantyTab();
    renderShiftTab();
    const qModal = document.getElementById('offline-queue-modal');
    if (qModal && !qModal.classList.contains('hidden')) {
      renderOfflineQueueModal();
    }
  }

  // ===========================================================================
  // Tab 1: Bán hàng (Catalog, Filters, Held Drafts, Cart, Per-Unit Serials)
  // ===========================================================================

  function renderDraftTabs() {
    const bar = document.getElementById('draft-tabs-bar');
    if (!bar) return;
    const list = getBranchDrafts();
    const active = getActiveDraft();

    const tabsHtml = list.map((d) => {
      const isAct = d.id === active.id;
      const itemQty = d.items.reduce((s, i) => s + i.qty, 0);
      const statusTxt = isAct ? 'Đang tính' : (d.held ? 'Tạm giữ' : 'Nháp');
      const qtyTxt = itemQty > 0 ? ` · ${itemQty} SP` : '';
      const closeBtn = list.length > 1
        ? `<button type="button" class="draft-close-x" data-close-draft="${esc(d.id)}" title="Xóa đơn nháp" aria-label="Xóa đơn nháp">&times;</button>`
        : '';
      return `
        <div class="draft-tab ${isAct ? 'active' : ''}" data-select-draft="${esc(d.id)}" role="button" tabindex="0">
          <span>Đơn #${String(d.number).padStart(2, '0')} (${statusTxt}${qtyTxt})</span>
          ${closeBtn}
        </div>
      `;
    }).join('');

    bar.innerHTML = tabsHtml + `
      <button id="new-draft-btn" type="button" class="btn btn-outline btn-sm">
        <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">add</span>
        <span>Đơn mới</span>
      </button>
    `;
  }

  function renderCategoryPills() {
    const mainWrap = document.getElementById('pos-main-cats');
    const subWrap = document.getElementById('pos-sub-cats');
    if (!mainWrap || !subWrap) return;

    const counts = { all: posState.products.length, pc: 0, laptop: 0, component: 0, monitor: 0, gear: 0 };
    const compSubCounts = {};
    posState.products.forEach((p) => {
      const grp = classifyProduct(p);
      counts[grp] = (counts[grp] || 0) + 1;
      if (grp === 'component') {
        const sub = p.category || 'Khác';
        compSubCounts[sub] = (compSubCounts[sub] || 0) + 1;
      }
    });

    const mainDefs = [
      { key: 'all', label: 'Tất cả' },
      { key: 'pc', label: 'PC lắp sẵn' },
      { key: 'laptop', label: 'Laptop' },
      { key: 'component', label: 'Linh kiện' },
      { key: 'monitor', label: 'Màn hình' }
    ];
    if (counts.gear > 0) {
      mainDefs.push({ key: 'gear', label: 'Gaming Gear' });
    }

    mainWrap.innerHTML = mainDefs.map((c) => `
      <button type="button" data-cat="${esc(c.key)}" class="cat-pill ${posState.activeCat === c.key ? 'active' : ''}">
        ${esc(c.label)} (<span class="tabular">${counts[c.key] || 0}</span>)
      </button>
    `).join('');

    if (posState.activeCat === 'component') {
      const subCats = Object.keys(compSubCounts).sort((a, b) => a.localeCompare(b, 'vi'));
      if (posState.activeSubCat !== 'all' && !compSubCounts[posState.activeSubCat]) {
        posState.activeSubCat = 'all';
      }
      subWrap.classList.remove('hidden');
      subWrap.innerHTML = [
        `<button type="button" data-subcat="all" class="subcat-pill ${posState.activeSubCat === 'all' ? 'active' : ''}">Tất cả linh kiện (${counts.component})</button>`,
        ...subCats.map((sc) => `
          <button type="button" data-subcat="${esc(sc)}" class="subcat-pill ${posState.activeSubCat === sc ? 'active' : ''}">
            ${esc(sc)} (${compSubCounts[sc]})
          </button>
        `)
      ].join('');
    } else {
      subWrap.classList.add('hidden');
      subWrap.innerHTML = '';
    }
  }

  function renderBrandOptions() {
    const sel = document.getElementById('pos-brand-filter');
    if (!sel) return;
    const brands = Array.from(new Set(posState.products.map((p) => p.brand).filter(Boolean)))
      .sort((a, b) => a.localeCompare(b, 'vi'));
    const cur = posState.brandFilter;
    sel.innerHTML = '<option value="all">Tất cả hãng</option>' +
      brands.map((b) => `<option value="${esc(b)}" ${b === cur ? 'selected' : ''}>${esc(b)}</option>`).join('');
  }

  function getFilteredProducts() {
    const q = posState.searchQuery.trim().toLowerCase();
    const soldMap = getSoldCountMap();

    const list = posState.products.filter((p) => {
      const grp = classifyProduct(p);
      if (posState.activeCat !== 'all' && grp !== posState.activeCat) return false;
      if (posState.activeCat === 'component' && posState.activeSubCat !== 'all' && p.category !== posState.activeSubCat) return false;
      if (posState.brandFilter !== 'all' && p.brand !== posState.brandFilter) return false;
      const stock = getStock(p.sku, posState.currentBranch);
      if (posState.inStockOnly && stock <= 0) return false;
      const price = Number(p.price) || 0;
      if (posState.priceFilter === 'under5' && price >= 5000000) return false;
      if (posState.priceFilter === '5to15' && (price < 5000000 || price > 15000000)) return false;
      if (posState.priceFilter === '15to30' && (price < 15000000 || price > 30000000)) return false;
      if (posState.priceFilter === 'over30' && price <= 30000000) return false;
      if (q && !(String(p.name || '') + ' ' + String(p.sku || '') + ' ' + String(p.brand || '') + ' ' + String(p.category || '')).toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });

    if (posState.sortBy === 'price-asc') {
      list.sort((a, b) => (Number(a.price) || 0) - (Number(b.price) || 0));
    } else if (posState.sortBy === 'price-desc') {
      list.sort((a, b) => (Number(b.price) || 0) - (Number(a.price) || 0));
    } else {
      list.sort((a, b) => (soldMap[b.sku] || 0) - (soldMap[a.sku] || 0) || a.name.localeCompare(b.name, 'vi'));
    }
    return list;
  }

  function renderProductGrid() {
    const grid = document.getElementById('pos-product-grid');
    const emptyEl = document.getElementById('pos-empty-state');
    if (!grid || !emptyEl) return;

    const list = getFilteredProducts();
    if (list.length === 0) {
      grid.innerHTML = '';
      emptyEl.classList.remove('hidden');
      return;
    }

    emptyEl.classList.add('hidden');
    grid.innerHTML = list.map((p) => {
      const stock = getStock(p.sku, posState.currentBranch);
      const minStock = Number(p.minStock) || 4;
      const badgeCls = stock === 0 ? 'badge-error' : (stock <= minStock ? 'badge-warning' : 'badge-success');
      const badgeText = stock === 0 ? 'Hết hàng' : `Tồn: ${stock}`;
      const imgSrc = String(p.image || '').trim();

      return `
        <article class="product-card" data-sku="${esc(p.sku)}">
          <div style="display:flex;flex-direction:column;gap:8px;min-width:0;">
            <div class="product-thumb-wrap ${imgSrc ? '' : 'is-placeholder'}">
              ${imgSrc
                ? `<img src="${esc(imgSrc)}" alt="${esc(p.name)}" loading="lazy" onerror="this.parentNode.classList.add('is-placeholder');this.remove();" />`
                : ''}
              <span class="product-thumb-ph" aria-hidden="true">
                <span class="material-symbols-outlined">image</span>
              </span>
              <span class="badge badge-sq ${badgeCls} stock-badge-abs tabular">${esc(badgeText)}</span>
            </div>
            <div>
              <div class="product-meta-row">
                <span class="product-sku">Mã: ${esc(p.sku)}</span>
                <button type="button" class="link-action check-branch-stock-btn" data-sku="${esc(p.sku)}">Xem tồn CN khác</button>
              </div>
              <h2 class="product-name" title="${esc(p.name)}">${esc(p.name)}</h2>
            </div>
          </div>
          <div class="product-footer">
            <span class="product-price tabular">${fmtVND(p.price)}</span>
            <button type="button" class="btn btn-sm ${stock === 0 ? 'btn-soft' : 'btn-navy'} add-to-pos-btn" data-sku="${esc(p.sku)}" ${stock === 0 ? 'disabled' : ''}>
              <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">${stock === 0 ? 'block' : 'add'}</span>
              <span>${stock === 0 ? 'Hết hàng' : 'Thêm'}</span>
            </button>
          </div>
        </article>
      `;
    }).join('');
  }

  function renderPosSearchDropdown(queryText) {
    const dd = document.getElementById('pos-search-dropdown');
    if (!dd) return;
    const q = String(queryText || '').trim().toLowerCase();
    if (!q) {
      dd.classList.add('hidden');
      dd.innerHTML = '';
      return;
    }

    const matches = posState.products.filter((p) =>
      `${p.name || ''} ${p.sku || ''} ${p.brand || ''} ${p.category || ''}`.toLowerCase().includes(q)
    ).slice(0, 6);

    if (matches.length === 0) {
      dd.innerHTML = '<div class="muted" style="padding:10px 12px;font-size:12px;">Không tìm thấy sản phẩm khớp từ khóa.</div>';
    } else {
      dd.innerHTML = matches.map((p) => {
        const stock = getStock(p.sku, posState.currentBranch);
        const stColor = stock === 0 ? 'var(--error)' : 'var(--success)';
        return `
          <button type="button" class="pos-search-opt" data-pick-prod="${esc(p.sku)}" ${stock === 0 ? 'disabled' : ''}>
            ${renderProductThumb(p, 'sm')}
            <div class="pos-search-opt-info">
              <div class="pos-search-opt-name" title="${esc(p.name)}">${esc(p.name)}</div>
              <div class="pos-search-opt-meta font-mono">${esc(p.sku)}${p.brand ? ' • ' + esc(p.brand) : ''}</div>
            </div>
            <div class="pos-search-opt-right tabular">
              <span class="pos-search-opt-price">${fmtVND(p.price)}</span>
              <span style="font-size:11px;font-weight:600;color:${stColor};">${stock === 0 ? 'Hết hàng' : `Tồn: ${stock}`}</span>
            </div>
          </button>
        `;
      }).join('');
    }
    dd.classList.remove('hidden');
  }

  function computeCartSubtotal(draft) {
    return draft.items.reduce((sum, item) => {
      const p = findProduct(item.sku);
      return sum + (Number(p?.price) || 0) * item.qty;
    }, 0);
  }

  function renderCartPanel() {
    const draft = getActiveDraft();
    const cust = findCustomer(draft.customerId);

    // Customer section
    const custInput = document.getElementById('customer-search-input');
    const tierBadge = document.getElementById('customer-tier-badge');
    const walkInBtn = document.getElementById('toggle-walkin-btn');
    if (custInput && document.activeElement !== custInput) {
      custInput.value = cust ? `${cust.phone} — ${cust.name}` : '';
      custInput.placeholder = cust ? '' : 'Khách lẻ tại quầy (gõ tên hoặc SĐT để chọn khách)';
    }
    if (tierBadge) {
      if (cust) {
        tierBadge.textContent = cust.tier || 'Thành viên';
        tierBadge.className = 'badge badge-sq ' + (
          (cust.tier || '').includes('VIP') || cust.tier === 'Vàng' || cust.tier === 'Kim Cương'
            ? 'badge-warning'
            : 'badge-info'
        );
      } else {
        tierBadge.textContent = 'Khách lẻ';
        tierBadge.className = 'badge badge-sq badge-neutral';
      }
    }
    if (walkInBtn) {
      walkInBtn.textContent = cust ? 'Đổi sang khách lẻ' : 'Đang là khách lẻ';
      walkInBtn.disabled = !cust;
    }

    // Cart items
    const countEl = document.getElementById('pos-item-count');
    const listEl = document.getElementById('pos-cart-items');
    const totalUnits = draft.items.reduce((s, it) => s + it.qty, 0);
    if (countEl) countEl.textContent = String(totalUnits);

    if (listEl) {
      if (draft.items.length === 0) {
        listEl.innerHTML = '<p class="muted text-center" style="padding:20px 8px;margin:0;font-size:12.5px;">Chưa có sản phẩm trong hóa đơn. Chọn sản phẩm bên trái để thêm vào quầy.</p>';
      } else {
        listEl.innerHTML = draft.items.map((item, idx) => {
          const prod = findProduct(item.sku);
          const name = prod?.name || item.sku;
          const price = Number(prod?.price) || 0;
          const warranty = prod?.warranty || 36;
          const branchStock = getStock(item.sku, posState.currentBranch);
          const availSerials = getInStockSerials(item.sku, posState.currentBranch);

          // Ensure serials array matches qty
          while (item.serials.length < item.qty) item.serials.push('');
          if (item.serials.length > item.qty) item.serials = item.serials.slice(0, item.qty);

          const serialRowsHtml = item.serials.map((chosenSn, uIdx) => {
            const otherChosen = new Set(item.serials.filter((s, j) => j !== uIdx && s));
            const label = item.qty > 1 ? `Serial #${uIdx + 1}:` : 'Chọn Serial:';
            const options = [
              `<option value="" ${!chosenSn ? 'selected' : ''}>Tự động gán khi thanh toán</option>`
            ];
            availSerials.forEach((sn) => {
              const taken = otherChosen.has(sn);
              options.push(
                `<option value="${esc(sn)}" ${sn === chosenSn ? 'selected' : ''} ${taken ? 'disabled' : ''}>${esc(sn)}${taken ? ' (đã chọn ở dòng khác)' : ''}</option>`
              );
            });
            if (chosenSn && !availSerials.includes(chosenSn)) {
              options.push(
                `<option value="${esc(chosenSn)}" selected>${esc(chosenSn)} (không còn trong kho)</option>`
              );
            }
            return `
              <div class="serial-row">
                <span class="serial-row-label">${esc(label)}</span>
                <select class="serial-select" data-cart-idx="${idx}" data-unit-idx="${uIdx}" aria-label="${esc(label)} ${esc(name)}">
                  ${options.join('')}
                </select>
              </div>
            `;
          }).join('');

          return `
            <div class="cart-item">
              <div class="cart-item-top">
                ${renderProductThumb(prod || item.sku, 'md')}
                <div class="cart-item-main">
                  <div class="cart-item-info">
                    <div class="cart-item-name">${esc(name)}</div>
                    <div class="cart-item-meta">${esc(item.sku)} • BH ${warranty} tháng • Tồn CN: ${branchStock}</div>
                  </div>
                  <div class="cart-item-controls">
                    <div class="qty-stepper">
                      <button type="button" class="qty-btn" data-cart-idx="${idx}" data-act="dec" aria-label="Giảm số lượng">−</button>
                      <span class="qty-num tabular">${item.qty}</span>
                      <button type="button" class="qty-btn" data-cart-idx="${idx}" data-act="inc" aria-label="Tăng số lượng" ${item.qty >= branchStock ? 'disabled' : ''}>+</button>
                    </div>
                    <div class="cart-item-right">
                      <div class="cart-item-subtotal tabular">${fmtVND(price * item.qty)}</div>
                      <button type="button" class="link-action danger" data-cart-idx="${idx}" data-act="del" style="margin-top:2px;font-size:11.5px;">Xóa</button>
                    </div>
                  </div>
                </div>
              </div>
              <div class="serial-rows">
                ${serialRowsHtml}
              </div>
            </div>
          `;
        }).join('');
      }
    }

    // Totals (exact match to server computation — no fake discounts!)
    const total = computeCartSubtotal(draft);
    const subEl = document.getElementById('pos-subtotal');
    const totalEl = document.getElementById('pos-total');
    if (subEl) subEl.textContent = fmtVND(total);
    if (totalEl) totalEl.textContent = fmtVND(total);

    // Payment method buttons
    document.querySelectorAll('.pay-method-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.pay === draft.paymentMethod);
    });

    const cashBox = document.getElementById('cash-payment-box');
    const otherBox = document.getElementById('other-payment-box');
    const otherText = document.getElementById('other-payment-text');
    const cashInput = document.getElementById('cash-given-input');

    if (draft.paymentMethod === 'Tiền mặt') {
      if (cashBox) cashBox.classList.remove('hidden');
      if (otherBox) otherBox.classList.add('hidden');
      if (!posState.cashTouched) {
        draft.cashGiven = total;
      }
      if (cashInput && document.activeElement !== cashInput) {
        cashInput.value = String(draft.cashGiven || 0);
      }
      renderQuickCashButtons(total);
      updateCashChangeDisplay();
    } else {
      if (cashBox) cashBox.classList.add('hidden');
      if (otherBox) otherBox.classList.remove('hidden');
      if (otherText) {
        if (draft.paymentMethod === 'Chuyển khoản') {
          otherText.textContent = 'Tạo mã VietQR động: Chưa hỗ trợ. Nhân viên xác nhận chuyển khoản thủ công trước khi hoàn tất hóa đơn.';
        } else if (draft.paymentMethod === 'Thẻ / POS') {
          otherText.textContent = 'Thu ngân quẹt thẻ trên máy POS tại quầy và bấm thanh toán sau khi giao dịch thành công.';
        } else {
          otherText.textContent = 'Hoàn tất hồ sơ trả góp 0% tại quầy trước khi xác nhận xuất hóa đơn.';
        }
      }
    }

    const checkoutBtn = document.getElementById('checkout-print-btn');
    if (checkoutBtn) {
      checkoutBtn.disabled = posState.checkoutBusy;
    }
  }

  function renderQuickCashButtons(total) {
    const row = document.getElementById('quick-cash-row');
    if (!row) return;
    if (total <= 0) {
      row.innerHTML = '';
      return;
    }
    const candidates = new Set([total]);
    const roundUp = (val, step) => Math.ceil(val / step) * step;
    candidates.add(roundUp(total, 100000));
    candidates.add(roundUp(total, 500000));
    candidates.add(roundUp(total, 1000000));
    const sorted = Array.from(candidates).filter((v) => v >= total).sort((a, b) => a - b).slice(0, 4);
    row.innerHTML = sorted.map((val, idx) => `
      <button type="button" class="quick-cash-btn tabular" data-cash-val="${val}">
        ${idx === 0 ? 'Đủ tiền' : fmtVND(val)}
      </button>
    `).join('');
  }

  function updateCashChangeDisplay() {
    const draft = getActiveDraft();
    const total = computeCartSubtotal(draft);
    const given = Math.max(0, Number(draft.cashGiven) || 0);
    const diff = given - total;
    const out = document.getElementById('cash-change-output');
    if (!out) return;
    if (total === 0) {
      out.textContent = '0₫';
      out.style.color = 'var(--success)';
    } else if (diff >= 0) {
      out.textContent = fmtVND(diff);
      out.style.color = 'var(--success)';
    } else {
      out.textContent = 'Thiếu ' + fmtAbsVND(diff);
      out.style.color = 'var(--error)';
    }
  }

  function setCheckoutError(msg) {
    const box = document.getElementById('pos-checkout-error');
    const txt = document.getElementById('pos-checkout-error-text');
    if (!box || !txt) return;
    if (!msg) {
      box.classList.add('hidden');
      txt.textContent = '';
    } else {
      txt.textContent = msg;
      box.classList.remove('hidden');
    }
  }

  function renderPosTab() {
    const heading = document.getElementById('pos-heading');
    if (heading) {
      heading.textContent = `Quầy Thu Ngân POS — ${getBranchShort(posState.currentBranch)}`;
    }
    renderDraftTabs();
    renderCategoryPills();
    renderBrandOptions();
    renderProductGrid();
    renderCartPanel();
  }

  function addProductToCart(sku) {
    const prod = findProduct(sku);
    if (!prod) return false;
    const branchStock = getStock(sku, posState.currentBranch);
    if (branchStock <= 0) {
      showToast(`"${prod.name}" hiện hết hàng tại ${getBranchShort(posState.currentBranch)}.`, 'warning');
      return false;
    }
    const draft = getActiveDraft();
    const existing = draft.items.find((i) => i.sku === sku);
    if (existing) {
      if (existing.qty >= branchStock) {
        showToast(`Số lượng "${prod.name}" trong giỏ đã bằng tồn kho chi nhánh (${branchStock}).`, 'warning');
        return false;
      }
      existing.qty += 1;
      existing.serials.push('');
    } else {
      draft.items.push({ sku, qty: 1, serials: [''] });
    }
    setCheckoutError('');
    saveDrafts();
    renderDraftTabs();
    renderCartPanel();
    return true;
  }

  async function queueSaleOnDevice(draft, payload, total, cashGivenSnapshot, toastMsg) {
    if (!OfflineQueue) {
      const msg = 'Trình duyệt không hỗ trợ lưu đơn khi ngoại tuyến.';
      setCheckoutError(msg);
      showToast(msg, 'error');
      return;
    }
    const st = getCurrentStaff();
    const createdLabel = nowDateTimeLabel();
    const record = await OfflineQueue.enqueueSale({
      clientRequestId: payload.clientRequestId,
      branch: posState.currentBranch,
      staffId: st?.id || posState.currentStaffId || '',
      staffName: st?.name || '',
      createdLabel,
      payload,
      estimatedTotal: total,
      cashGiven: cashGivenSnapshot,
      status: 'pending'
    });

    // Clear current draft and open a fresh draft with a NEW clientRequestId
    posState.drafts = posState.drafts.filter((d) => d.id !== draft.id);
    posState.activeDraftId = null;
    posState.cashTouched = false;
    ensureBranchDraft();
    saveDrafts();

    await refreshLocalQueues();
    renderAll();

    showToast(toastMsg || 'Đã lưu hóa đơn trên máy. Hệ thống sẽ tự gửi khi có kết nối.', 'warning');

    const provisionalOrder = {
      id: 'CHỜ GỬI',
      branch: posState.currentBranch,
      customerId: payload.customerId,
      customerName: payload.customerName,
      phone: payload.customerPhone,
      staffId: record.staffId,
      paymentMethod: payload.paymentMethod,
      date: createdLabel,
      total,
      items: payload.items
    };
    const chosenSerials = [];
    (payload.items || []).forEach((it) => {
      if (Array.isArray(it.serials)) chosenSerials.push(...it.serials);
    });
    openReceiptModal(provisionalOrder, {
      title: 'Đã lưu hóa đơn tạm (chờ gửi)',
      serialsOverride: chosenSerials,
      cashGiven: cashGivenSnapshot,
      offlinePending: true
    });
  }

  async function submitPosCheckout() {
    if (posState.checkoutBusy) return;
    setCheckoutError('');

    const draft = getActiveDraft();
    if (draft.items.length === 0) {
      showToast('Chưa có sản phẩm nào trong hóa đơn.', 'warning');
      return;
    }

    const total = computeCartSubtotal(draft);
    if (draft.paymentMethod === 'Tiền mặt' && (Number(draft.cashGiven) || 0) < total) {
      const diff = total - (Number(draft.cashGiven) || 0);
      const msg = `Tiền khách đưa chưa đủ (còn thiếu ${fmtVND(diff)}).`;
      setCheckoutError(msg);
      showToast(msg, 'warning');
      return;
    }

    const cust = findCustomer(draft.customerId);
    const payload = {
      customerId: cust ? cust.id : null,
      customerName: cust ? cust.name : 'Khách lẻ',
      customerPhone: cust ? cust.phone : '',
      customerEmail: cust ? (cust.email || '') : '',
      customerTier: cust ? (cust.tier || 'Thành viên') : 'Thành viên',
      orderType: 'Bán lẻ',
      paymentMethod: draft.paymentMethod || 'Tiền mặt',
      status: 'Hoàn thành',
      items: draft.items.map((it) => {
        const p = findProduct(it.sku);
        const chosenSerials = (it.serials || []).map((s) => String(s || '').trim()).filter(Boolean);
        return {
          sku: it.sku,
          qty: it.qty,
          price: Number(p?.price) || 0,
          name: p?.name || it.sku,
          ...(chosenSerials.length > 0 ? { serials: chosenSerials } : {})
        };
      }),
      clientRequestId: draft.clientRequestId
    };

    const cashGivenSnapshot = draft.paymentMethod === 'Tiền mặt' ? Number(draft.cashGiven) || 0 : null;
    posState.checkoutBusy = true;
    const btn = document.getElementById('checkout-print-btn');
    if (btn) btn.disabled = true;

    try {
      // Case (a): offline -> save durably on device with the same idempotent clientRequestId
      if (!posState.online) {
        await queueSaleOnDevice(
          draft,
          payload,
          total,
          cashGivenSnapshot,
          'Đang ngoại tuyến — đã lưu hóa đơn trên máy và sẽ tự gửi khi có kết nối.'
        );
        return;
      }

      const res = await apiPost('/api/pos/orders', payload);
      if (!res.ok) {
        if (res.unauthorized) return;
        // Network dropped mid-checkout -> queue durably with the EXACT SAME clientRequestId so retry cannot duplicate
        if (res.networkError) {
          await queueSaleOnDevice(
            draft,
            payload,
            total,
            cashGivenSnapshot,
            'Mất kết nối giữa chừng — đã lưu hóa đơn trên máy để tự gửi lại an toàn.'
          );
          return;
        }
        // Server rejected (e.g. out of stock / serial already sold) -> keep draft & same clientRequestId
        setCheckoutError(res.error || 'Không thể thanh toán hóa đơn. Vui lòng thử lại.');
        showToast(res.error || 'Thanh toán thất bại.', 'error');
        await fetchPosState(false);
        return;
      }

      const createdOrder = res.data.order;
      const assignedSerials = Array.isArray(res.data.serials) ? res.data.serials : [];
      const queuedForHq = Boolean(res.data.queuedForHq);

      // Remove completed draft and activate fresh draft with a NEW clientRequestId
      posState.drafts = posState.drafts.filter((d) => d.id !== draft.id);
      posState.activeDraftId = null;
      posState.cashTouched = false;
      ensureBranchDraft();
      saveDrafts();

      await fetchPosState(false);

      showToast(
        queuedForHq
          ? `Đã ghi nhận hóa đơn ${createdOrder.id} tại chi nhánh (sẽ tự chuyển về trung tâm sau).`
          : `Thanh toán thành công hóa đơn ${createdOrder.id}!`
      );
      openReceiptModal(createdOrder, {
        title: queuedForHq ? 'Đã ghi nhận tại chi nhánh' : 'Thanh toán thành công',
        serialsOverride: assignedSerials,
        cashGiven: cashGivenSnapshot
      });
    } finally {
      posState.checkoutBusy = false;
      if (btn) btn.disabled = false;
    }
  }

  // ===========================================================================
  // Tab 2: Hóa đơn (This Branch's Sales)
  // ===========================================================================

  function getBranchSalesOrders() {
    return posState.orders.filter(
      (o) => o.branch === posState.currentBranch && o.channel !== 'Website' && o.source !== 'web'
    );
  }

  function renderInvoicesTab() {
    const heading = document.getElementById('invoices-heading');
    if (heading) {
      heading.textContent = `Lịch sử Hóa đơn — ${getBranchShort(posState.currentBranch)}`;
    }

    const sales = getBranchSalesOrders();
    const countPill = document.getElementById('invoices-count-pill');
    if (countPill) countPill.textContent = `${sales.length} hóa đơn`;

    // Populate Date & Payment filter dropdowns from real data
    const dateSel = document.getElementById('invoice-date-filter');
    const paySel = document.getElementById('invoice-pay-filter');
    const today = todayDDMMYYYY();

    if (dateSel) {
      const dates = Array.from(new Set(sales.map((o) => extractDatePart(o.date)).filter(Boolean)));
      const opts = [
        `<option value="all" ${posState.invoiceDate === 'all' ? 'selected' : ''}>Tất cả ngày</option>`,
        `<option value="${esc(today)}" ${posState.invoiceDate === today ? 'selected' : ''}>Hôm nay (${esc(today)})</option>`
      ];
      dates.forEach((d) => {
        if (d !== today) {
          opts.push(`<option value="${esc(d)}" ${posState.invoiceDate === d ? 'selected' : ''}>${esc(d)}</option>`);
        }
      });
      dateSel.innerHTML = opts.join('');
    }

    if (paySel) {
      const methods = Array.from(new Set(sales.map((o) => o.paymentMethod).filter(Boolean)));
      const opts = [
        `<option value="all" ${posState.invoicePay === 'all' ? 'selected' : ''}>Tất cả cách thanh toán</option>`,
        ...methods.map((m) => `<option value="${esc(m)}" ${posState.invoicePay === m ? 'selected' : ''}>${esc(m)}</option>`)
      ];
      paySel.innerHTML = opts.join('');
    }

    const q = posState.invoiceSearch.trim().toLowerCase();
    const normQ = normPhone(q);
    const filtered = sales.filter((o) => {
      const dPart = extractDatePart(o.date);
      if (posState.invoiceDate !== 'all' && dPart !== posState.invoiceDate) return false;
      if (posState.invoicePay !== 'all' && o.paymentMethod !== posState.invoicePay) return false;
      if (q) {
        const cust = resolveOrderCustomer(o);
        const sns = getOrderSerials(o.id);
        const itemsText = (o.items || []).map((it) => (findProduct(it.sku)?.name || it.name || it.sku) + ' ' + it.sku).join(' ');
        const haystack = `${o.id} ${cust.name} ${cust.phone} ${sns.join(' ')} ${itemsText}`.toLowerCase();
        const phoneMatch = normQ && normPhone(cust.phone).includes(normQ);
        if (!haystack.includes(q) && !phoneMatch) return false;
      }
      return true;
    });

    const tbody = document.getElementById('invoices-tbody');
    if (!tbody) return;

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="text-center muted" style="padding:28px;">Không tìm thấy hóa đơn nào phù hợp tại ${esc(getBranchShort(posState.currentBranch))}.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map((o) => {
      const cust = resolveOrderCustomer(o);
      const sns = getOrderSerials(o.id);
      const itemsHtml = (o.items || []).map((it) => {
        const prod = findProduct(it.sku);
        const pName = prod?.name || it.name || it.sku;
        return `
          <div class="pos-item-mini">
            ${renderProductThumb(prod || it.sku, 'xs')}
            <span class="pos-item-mini-name" title="${esc(pName)}">${it.qty}x ${esc(pName)}</span>
          </div>
        `;
      }).join('');
      const total = calcOrderTotal(o);
      const stBadge = o.status === 'Hoàn thành'
        ? '<span class="badge badge-success">Hoàn thành</span>'
        : o.status === 'Đã hủy'
          ? '<span class="badge badge-error">Đã hủy</span>'
          : `<span class="badge badge-info">${esc(o.status)}</span>`;

      return `
        <tr>
          <td class="font-mono fw-600" style="color:var(--tertiary);white-space:nowrap;">${esc(o.id)}</td>
          <td style="white-space:nowrap;">${esc(o.date || '—')}</td>
          <td>
            <div class="fw-600">${esc(cust.name)}</div>
            <div class="muted" style="font-size:12px;">${esc(cust.phone || 'Khách lẻ')}</div>
          </td>
          <td style="max-width:300px;">
            <div class="pos-item-list">${itemsHtml || '<span class="muted">—</span>'}</div>
            <div class="font-mono muted" style="font-size:11.5px;margin-top:3px;">${sns.length ? esc(sns.join(', ')) : 'Chưa gán Serial'}</div>
          </td>
          <td style="white-space:nowrap;">${esc(o.paymentMethod || '—')}</td>
          <td class="text-right fw-700" style="color:var(--primary);white-space:nowrap;">${fmtVND(total)}</td>
          <td>${stBadge}</td>
          <td class="text-right" style="white-space:nowrap;">
            <div style="display:inline-flex;align-items:center;gap:6px;">
              <button type="button" class="btn btn-outline btn-sm inv-view-btn" data-oid="${esc(o.id)}">Xem lại</button>
              <button type="button" class="btn btn-navy btn-sm inv-reprint-btn" data-oid="${esc(o.id)}">In lại</button>
              <button type="button" class="btn btn-outline btn-sm" disabled title="Đổi trả / hoàn tiền: Chưa hỗ trợ">Đổi trả</button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  }

  // ===========================================================================
  // Tab 3: Đơn online (This Branch's Web Orders)
  // ===========================================================================

  function getBranchWebOrders() {
    return posState.webOrders.filter((o) => o.branch === posState.currentBranch);
  }

  function orderStatusBadgeHtml(status) {
    if (status === 'Hoàn thành') return '<span class="badge badge-success">Hoàn thành</span>';
    if (status === 'Đang giao 2h') return '<span class="badge badge-crimson">Đang giao 2h</span>';
    if (status === 'Đang lắp ráp') return '<span class="badge badge-info">Đang lắp ráp</span>';
    if (status === 'Đã hủy') return '<span class="badge badge-neutral">Đã hủy</span>';
    return `<span class="badge badge-warning">${esc(status || 'Chờ xác nhận')}</span>`;
  }

  function getAllowedNextStatuses(currentStatus) {
    if (currentStatus === 'Chờ xác nhận') return ['Đang lắp ráp', 'Đang giao 2h', 'Hoàn thành'];
    if (currentStatus === 'Đang lắp ráp') return ['Đang giao 2h', 'Hoàn thành'];
    if (currentStatus === 'Đang giao 2h') return ['Hoàn thành'];
    return [];
  }

  function renderOnlineOrdersTab() {
    const heading = document.getElementById('orders-heading');
    if (heading) {
      heading.textContent = `Xử lý Đơn online — ${getBranchShort(posState.currentBranch)}`;
    }

    const branchOrders = getBranchWebOrders();
    const countPill = document.getElementById('orders-count-pill');
    if (countPill) countPill.textContent = `${branchOrders.length} đơn online`;

    const setKpi = (id, count) => {
      const el = document.getElementById(id);
      if (el) el.textContent = `${count} đơn`;
    };
    setKpi('kpi-online-pending', branchOrders.filter((o) => o.status === 'Chờ xác nhận').length);
    setKpi('kpi-online-building', branchOrders.filter((o) => o.status === 'Đang lắp ráp').length);
    setKpi('kpi-online-shipping', branchOrders.filter((o) => o.status === 'Đang giao 2h').length);
    setKpi('kpi-online-done', branchOrders.filter((o) => o.status === 'Hoàn thành').length);

    const q = posState.onlineSearch.trim().toLowerCase();
    const filtered = branchOrders.filter((o) => {
      if (posState.onlineStatusFilter !== 'all' && o.status !== posState.onlineStatusFilter) return false;
      if (q) {
        const cust = resolveOrderCustomer(o);
        const prods = (o.items || []).map((i) => i.name || findProduct(i.sku)?.name || i.sku).join(' ');
        const hay = `${o.id} ${cust.name} ${cust.phone} ${o.address || ''} ${prods}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (filtered.length > 0 && !filtered.some((o) => o.id === posState.selectedOnlineId)) {
      posState.selectedOnlineId = filtered[0].id;
    } else if (filtered.length === 0) {
      posState.selectedOnlineId = null;
    }

    const tbody = document.getElementById('online-orders-tbody');
    if (tbody) {
      if (filtered.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center muted" style="padding:28px;">Chưa có đơn hàng online nào tại ${esc(getBranchShort(posState.currentBranch))}.</td></tr>`;
      } else {
        tbody.innerHTML = filtered.map((o) => {
          const cust = resolveOrderCustomer(o);
          const firstItem = (o.items || [])[0];
          const firstProd = firstItem ? findProduct(firstItem.sku) : null;
          const prodLabel = firstItem
            ? `${firstProd?.name || firstItem.name || firstItem.sku}${(o.items.length > 1) ? ` (+${o.items.length - 1} SP)` : ''}`
            : '—';
          const isSel = o.id === posState.selectedOnlineId;
          return `
            <tr class="clickable-row online-order-row ${isSel ? 'selected-row' : ''}" data-oid="${esc(o.id)}">
              <td class="font-mono fw-600" style="color:var(--tertiary);white-space:nowrap;">${esc(o.id)}</td>
              <td>
                <div class="fw-600">${esc(cust.name)}</div>
                <div class="muted" style="font-size:12px;">${esc(cust.phone || '—')}</div>
              </td>
              <td>
                <div class="prod-cell">
                  ${firstItem ? renderProductThumb(firstProd || firstItem.sku, 'sm') : ''}
                  <div class="prod-cell-text">
                    <div class="fw-600">${esc(prodLabel)}</div>
                    <div class="muted" style="font-size:12px;">${esc(o.address || 'Nhận tại cửa hàng')}</div>
                  </div>
                </div>
              </td>
              <td>${orderStatusBadgeHtml(o.status)}</td>
              <td class="text-right">
                <button type="button" class="btn btn-navy btn-sm" data-oid="${esc(o.id)}">Chi tiết</button>
              </td>
            </tr>
          `;
        }).join('');
      }
    }

    renderOnlineDetailPanel(branchOrders.find((o) => o.id === posState.selectedOnlineId) || null);
  }

  function renderOnlineDetailPanel(ord) {
    const panel = document.getElementById('online-detail-panel');
    if (!panel) return;

    if (!ord) {
      panel.innerHTML = `
        <div class="empty-state-box" style="padding:24px 8px;">
          <span class="material-symbols-outlined" aria-hidden="true">receipt_long</span>
          <p class="fw-600" style="margin:0;">Chưa chọn đơn online</p>
          <p class="muted" style="margin:0;font-size:12.5px;">Khi có đơn đặt online tại chi nhánh này, bấm vào một đơn ở bảng bên trái để xử lý trạng thái.</p>
        </div>
      `;
      return;
    }

    const cust = resolveOrderCustomer(ord);
    const sns = getOrderSerials(ord.id);
    const total = calcOrderTotal(ord);
    const nextStatuses = getAllowedNextStatuses(ord.status);
    const canCancel = ord.status !== 'Hoàn thành' && ord.status !== 'Đã hủy';

    const itemsHtml = (ord.items || []).map((it) => {
      const prod = findProduct(it.sku);
      const pName = prod?.name || it.name || it.sku;
      const itemSns = getOrderSerials(ord.id, it.sku);
      return `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 0;border-bottom:1px dashed var(--border);">
          <div class="prod-cell" style="flex:1;">
            ${renderProductThumb(prod || it.sku, 'sm')}
            <div class="prod-cell-text">
              <div class="fw-600" style="font-size:13px;">${it.qty}x ${esc(pName)}</div>
              <div class="font-mono muted" style="font-size:11px;">${esc(it.sku)}${itemSns.length ? ' • Serial: ' + esc(itemSns.join(', ')) : ''}</div>
            </div>
          </div>
          <span class="fw-600 tabular" style="white-space:nowrap;">${fmtVND((Number(it.price) || 0) * it.qty)}</span>
        </div>
      `;
    }).join('');

    const actionsHtml = (nextStatuses.length || canCancel)
      ? `
        <div style="display:flex;flex-direction:column;gap:8px;padding-top:4px;">
          <span class="field-label">Cập nhật trạng thái đơn hàng</span>
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            ${nextStatuses.map((st, i) => `
              <button type="button" class="btn ${i === 0 ? 'btn-primary' : 'btn-navy'} btn-sm online-status-btn"
                data-oid="${esc(ord.id)}" data-next-status="${esc(st)}"
                ${(!posState.online || posState.onlineActionBusy) ? 'disabled' : ''}>
                → ${esc(st)}
              </button>
            `).join('')}
            ${canCancel ? `
              <button type="button" class="btn btn-danger-outline btn-sm online-cancel-btn"
                data-oid="${esc(ord.id)}"
                ${(!posState.online || posState.onlineActionBusy) ? 'disabled' : ''}>
                Hủy đơn &amp; Hoàn kho
              </button>
            ` : ''}
          </div>
        </div>
      `
      : `<div class="alert alert-neutral"><span>Đơn hàng đã ở trạng thái kết thúc (<strong>${esc(ord.status)}</strong>).</span></div>`;

    panel.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding-bottom:10px;border-bottom:1px solid var(--border);flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Chi tiết &amp; Xử lý đơn</h2>
        <span class="font-mono fw-700" style="color:var(--primary);">${esc(ord.id)}</span>
      </div>

      <div class="info-box">
        <div class="info-row"><span class="muted">Trạng thái:</span><span>${orderStatusBadgeHtml(ord.status)}</span></div>
        <div class="info-row"><span class="muted">Ngày đặt:</span><span class="fw-600">${esc(ord.date || '—')}</span></div>
        <div class="info-row"><span class="muted">Khách hàng:</span><span class="fw-600 text-right">${esc(cust.name)}${cust.phone ? ' • ' + esc(cust.phone) : ''}</span></div>
        <div class="info-row"><span class="muted">Giao nhận:</span><span class="fw-600 text-right">${esc(ord.address || 'Nhận tại cửa hàng')}</span></div>
        <div class="info-row"><span class="muted">Thanh toán:</span><span class="fw-600">${esc(ord.paymentMethod || '—')}</span></div>
      </div>

      <div>
        <div class="field-label" style="margin-bottom:4px;">Danh sách sản phẩm (${(ord.items || []).reduce((s, i) => s + i.qty, 0)} SP)</div>
        ${itemsHtml}
        <div style="display:flex;justify-content:space-between;padding-top:8px;font-weight:700;">
          <span>Tổng cộng</span>
          <span class="tabular" style="color:var(--primary);font-size:16px;">${fmtVND(total)}</span>
        </div>
      </div>

      ${sns.length ? `<div class="muted" style="font-size:12px;">Serial đã cấp: <span class="font-mono">${esc(sns.join(', '))}</span></div>` : ''}

      ${actionsHtml}
    `;
  }

  async function handleOnlineStatusChange(orderId, nextStatus) {
    if (posState.onlineActionBusy) return;
    if (!posState.online) {
      showToast('Mất kết nối máy chủ — không thể cập nhật trạng thái đơn.', 'error');
      return;
    }
    posState.onlineActionBusy = true;
    renderOnlineOrdersTab();
    try {
      const res = await apiPost(`/api/pos/orders/${encodeURIComponent(orderId)}/status`, {
        status: nextStatus
      });
      if (!res.ok) {
        if (!res.unauthorized) {
          showToast(res.error || 'Không thể cập nhật trạng thái đơn.', 'error');
        }
        return;
      }
      await fetchPosState(false);
      showToast(`Đã chuyển đơn ${orderId} sang "${nextStatus}".`);
    } finally {
      posState.onlineActionBusy = false;
      if (posState.signedIn) renderOnlineOrdersTab();
    }
  }

  async function handleOnlineCancel(orderId) {
    if (posState.onlineActionBusy) return;
    if (!posState.online) {
      showToast('Mất kết nối máy chủ — không thể hủy đơn.', 'error');
      return;
    }
    posState.onlineActionBusy = true;
    renderOnlineOrdersTab();
    try {
      const res = await apiPost(`/api/pos/orders/${encodeURIComponent(orderId)}/cancel`, {});
      if (!res.ok) {
        if (!res.unauthorized) {
          showToast(res.error || 'Không thể hủy đơn hàng.', 'error');
        }
        return;
      }
      await fetchPosState(false);
      showToast(`Đã hủy đơn ${orderId} và hoàn tồn kho.`, 'warning');
    } finally {
      posState.onlineActionBusy = false;
      if (posState.signedIn) renderOnlineOrdersTab();
    }
  }

  // ===========================================================================
  // Tab 4: Khách hàng (Search, Add, Purchase History, "Chọn cho đơn POS")
  // ===========================================================================

  function getCustomerOrders(customer) {
    if (!customer) return [];
    const ph = normPhone(customer.phone);
    return posState.orders.filter(
      (o) => o.customerId === customer.id || (ph && normPhone(o.phone) === ph)
    );
  }

  function renderCustomersTab() {
    const q = posState.customerSearch.trim().toLowerCase();
    const normQ = normPhone(q);

    const filtered = posState.customers.filter((c) => {
      if (!q) return true;
      const hay = `${c.id} ${c.name} ${c.phone} ${c.email || ''}`.toLowerCase();
      return hay.includes(q) || (normQ && normPhone(c.phone).includes(normQ));
    });

    if (filtered.length > 0 && !filtered.some((c) => c.id === posState.selectedCustomerId)) {
      posState.selectedCustomerId = filtered[0].id;
    }

    const tbody = document.getElementById('cust-dir-tbody');
    if (tbody) {
      if (filtered.length === 0) {
        tbody.innerHTML = '<tr><td colspan="4" class="text-center muted" style="padding:28px;">Không tìm thấy khách hàng phù hợp.</td></tr>';
      } else {
        tbody.innerHTML = filtered.map((c) => {
          const orders = getCustomerOrders(c).filter((o) => o.status !== 'Đã hủy');
          const spent = orders.reduce((s, o) => s + calcOrderTotal(o), 0);
          const isSel = c.id === posState.selectedCustomerId;
          const tierCls = (c.tier || '').includes('VIP') || c.tier === 'Vàng' || c.tier === 'Kim Cương'
            ? 'badge-warning'
            : 'badge-neutral';
          return `
            <tr class="clickable-row cust-dir-row ${isSel ? 'selected-row' : ''}" data-cid="${esc(c.id)}">
              <td>
                <div class="fw-600">${esc(c.name)}</div>
                <div class="muted" style="font-size:12px;">${esc(c.phone)}</div>
              </td>
              <td><span class="badge ${tierCls}">${esc(c.tier || 'Thành viên')}</span></td>
              <td class="text-right fw-700" style="color:var(--primary);white-space:nowrap;">${fmtVND(spent)}</td>
              <td class="text-right">
                <button type="button" class="btn btn-outline btn-sm" data-cid="${esc(c.id)}">Xem lịch sử</button>
              </td>
            </tr>
          `;
        }).join('');
      }
    }

    const panel = document.getElementById('cust-detail-panel');
    if (!panel) return;
    const cur = findCustomer(posState.selectedCustomerId);
    if (!cur) {
      panel.innerHTML = '<p class="muted text-center" style="padding:24px 0;">Chọn một khách hàng để xem lịch sử mua hàng.</p>';
      return;
    }

    const history = getCustomerOrders(cur);
    const totalSpent = history.filter((o) => o.status !== 'Đã hủy').reduce((s, o) => s + calcOrderTotal(o), 0);

    panel.innerHTML = `
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;padding-bottom:10px;border-bottom:1px solid var(--border);flex-wrap:wrap;">
        <div>
          <h2 style="margin:0;font-size:18px;font-weight:600;">${esc(cur.name)}</h2>
          <p class="muted tabular" style="margin:3px 0 0;font-size:12.5px;">${esc(cur.phone)}${cur.email ? ' • ' + esc(cur.email) : ''}</p>
          ${cur.address ? `<p class="muted" style="margin:2px 0 0;font-size:12px;">${esc(cur.address)}</p>` : ''}
        </div>
        <span class="badge badge-warning">${esc(cur.tier || 'Thành viên')}</span>
      </div>

      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div>
          <div class="field-label">Lịch sử mua hàng (${history.length} đơn)</div>
          <div class="muted tabular" style="font-size:12px;">Tổng chi tiêu: <strong style="color:var(--primary);">${fmtVND(totalSpent)}</strong></div>
        </div>
        <button id="use-cust-in-pos-btn" type="button" class="btn btn-navy btn-sm" data-cid="${esc(cur.id)}">Chọn cho đơn POS</button>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;max-height:420px;overflow-y:auto;">
        ${history.length === 0
          ? '<p class="muted" style="font-size:12.5px;margin:0;">Khách hàng chưa có giao dịch nào.</p>'
          : history.map((o) => {
              const itemsRows = (o.items || []).map((it) => {
                const prod = findProduct(it.sku);
                const pName = prod?.name || it.name || it.sku;
                return `
                  <div class="pos-item-mini">
                    ${renderProductThumb(prod || it.sku, 'xs')}
                    <span class="pos-item-mini-name" title="${esc(pName)}">${it.qty}x ${esc(pName)}</span>
                  </div>
                `;
              }).join('');
              return `
                <div class="history-card">
                  <div style="min-width:0;flex:1;">
                    <div class="pos-item-list">${itemsRows}</div>
                    <div class="font-mono muted" style="font-size:11.5px;margin-top:4px;">
                      ${esc(o.id)} • ${esc(o.date || '—')} • ${esc(getBranch(o.branch).code)}
                    </div>
                  </div>
                  <div style="text-align:right;flex-shrink:0;">
                    <div class="fw-700 tabular" style="color:var(--primary);">${fmtVND(calcOrderTotal(o))}</div>
                    <div style="margin-top:3px;">${orderStatusBadgeHtml(o.status)}</div>
                  </div>
                </div>
              `;
            }).join('')}
      </div>
    `;
  }

  // ===========================================================================
  // Tab 5: Kho (Stock of Both Branches & Two-Sided Transfer Flow)
  // ===========================================================================

  function renderInventoryTab() {
    const branches = posState.branches.length ? posState.branches : [
      { id: 'HCM01', code: 'CN-HCM01', name: 'Quận 1, TP.HCM' },
      { id: 'HN01', code: 'CN-HN01', name: 'Cầu Giấy, Hà Nội' }
    ];

    const countPill = document.getElementById('inv-branch-count-pill');
    if (countPill) countPill.textContent = `${branches.length} chi nhánh`;
    const curNote = document.getElementById('inv-current-branch-note');
    if (curNote) curNote.textContent = `Quầy hiện tại: ${getBranchDisplay(posState.currentBranch)}`;

    const thead = document.getElementById('pos-inv-thead');
    if (thead) {
      thead.innerHTML = `
        <tr>
          <th>Sản phẩm</th>
          ${branches.map((b) => `
            <th class="text-center" style="white-space:nowrap;">
              ${esc(b.name || b.code)}
              ${b.id === posState.currentBranch ? '<br/><small style="color:var(--primary);">(Chi nhánh này)</small>' : ''}
            </th>
          `).join('')}
          <th class="text-right" style="white-space:nowrap;">Thao tác</th>
        </tr>
      `;
    }

    const q = posState.invSearch.trim().toLowerCase();
    const rows = posState.products.filter((p) => {
      if (q && !(p.name + ' ' + p.sku + ' ' + (p.brand || '')).toLowerCase().includes(q)) return false;
      if (posState.invFilterMode === 'low') {
        const curQty = getStock(p.sku, posState.currentBranch);
        const threshold = Number(p.minStock) || 4;
        if (curQty > threshold) return false;
      }
      return true;
    });

    const tbody = document.getElementById('pos-inv-tbody');
    if (tbody) {
      if (rows.length === 0) {
        tbody.innerHTML = `<tr><td colspan="${branches.length + 2}" class="text-center muted" style="padding:28px;">Không có sản phẩm nào khớp bộ lọc.</td></tr>`;
      } else {
        tbody.innerHTML = rows.map((p) => {
          const minSt = Number(p.minStock) || 4;
          const cols = branches.map((b) => {
            const qty = getStock(p.sku, b.id);
            const cls = qty === 0 ? 'badge-error' : (qty <= minSt ? 'badge-warning' : (b.id === posState.currentBranch ? 'badge-success' : 'badge-info'));
            return `<td class="text-center"><span class="badge ${cls}">${qty} cái</span></td>`;
          }).join('');
          return `
            <tr>
              <td>
                <div class="prod-cell">
                  ${renderProductThumb(p, 'sm')}
                  <div class="prod-cell-text">
                    <div class="fw-600">${esc(p.name)}</div>
                    <div class="font-mono muted" style="font-size:11.5px;">${esc(p.sku)}</div>
                  </div>
                </div>
              </td>
              ${cols}
              <td class="text-right">
                <button type="button" class="btn btn-navy btn-sm req-transfer-row-btn" data-sku="${esc(p.sku)}">Yêu cầu điều chuyển</button>
              </td>
            </tr>
          `;
        }).join('');
      }
    }

    renderTransfersList();
  }

  function isTransferStuck(t) {
    if (!t) return false;
    return Boolean(t.isStuck) || ['Đang xuất kho', 'Đang nhập kho', 'Đang hủy'].includes(t.status);
  }

  function transferBadgeHtml(status) {
    if (status === 'Chờ duyệt') return '<span class="badge badge-warning">Chờ duyệt</span>';
    if (status === 'Đang xuất kho') return '<span class="badge badge-error">Gián đoạn khi gửi</span>';
    if (status === 'Đang vận chuyển') return '<span class="badge badge-info">Đang vận chuyển</span>';
    if (status === 'Đang nhập kho') return '<span class="badge badge-error">Gián đoạn khi nhận</span>';
    if (status === 'Đang hủy') return '<span class="badge badge-error">Gián đoạn khi hủy</span>';
    if (status === 'Đã nhập kho') return '<span class="badge badge-success">Đã nhận hàng</span>';
    if (status === 'Đã hủy') return '<span class="badge badge-neutral">Đã hủy</span>';
    return `<span class="badge badge-neutral">${esc(status)}</span>`;
  }

  function renderTransfersList() {
    const listEl = document.getElementById('transfer-list');
    const countEl = document.getElementById('transfer-count-badge');
    const stuckBannerEl = document.getElementById('transfer-stuck-banner');
    if (!listEl) return;

    const transfers = posState.transfers
      .filter((t) => t.from === posState.currentBranch || t.to === posState.currentBranch)
      .sort((a, b) => (isTransferStuck(b) ? 1 : 0) - (isTransferStuck(a) ? 1 : 0));

    const stuckCount = transfers.filter(isTransferStuck).length;
    if (countEl) {
      countEl.textContent = stuckCount > 0
        ? `${transfers.length} phiếu · ${stuckCount} gián đoạn`
        : `${transfers.length} phiếu`;
    }

    if (stuckBannerEl) {
      if (stuckCount > 0) {
        stuckBannerEl.classList.remove('hidden');
        stuckBannerEl.innerHTML = `
          <div class="alert alert-warning" role="status">
            <span class="material-symbols-outlined" aria-hidden="true">sync_problem</span>
            <span><strong>Có ${stuckCount} phiếu điều chuyển bị gián đoạn do mất mạng giữa chừng.</strong> Bấm <strong>Thử lại</strong> khi có mạng — hàng hóa không bị mất hay cộng trùng.</span>
          </div>
        `;
      } else {
        stuckBannerEl.classList.add('hidden');
        stuckBannerEl.innerHTML = '';
      }
    }

    if (transfers.length === 0) {
      listEl.innerHTML = '<p class="muted text-center" style="padding:24px 12px;margin:0;">Chưa có phiếu điều chuyển nào.</p>';
      return;
    }

    listEl.innerHTML = transfers.map((t) => {
      const prod = findProduct(t.sku);
      const prodName = prod ? prod.name : t.sku;
      const isSending = t.from === posState.currentBranch;
      const isReceiving = t.to === posState.currentBranch;
      const stuck = isTransferStuck(t);
      const busy = posState.pendingTransferIds.has(t.id) || !posState.online;

      let actionsHtml = '';
      if (t.status === 'Chờ duyệt') {
        const btns = [];
        // ONLY sending branch sees "Xác nhận gửi"
        if (isSending) {
          btns.push(`<button type="button" class="btn btn-primary btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="dispatch" ${busy ? 'disabled' : ''}>Xác nhận gửi</button>`);
        }
        // Either side may cancel a "Chờ duyệt" request
        if (isSending || isReceiving) {
          btns.push(`<button type="button" class="btn btn-danger-outline btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="cancel" ${busy ? 'disabled' : ''}>Hủy yêu cầu</button>`);
        }
        actionsHtml = `<div style="display:inline-flex;gap:6px;flex-wrap:wrap;">${btns.join('')}</div>`;
      } else if (t.status === 'Đang xuất kho') {
        if (isSending) {
          actionsHtml = `
            <div style="display:inline-flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-primary btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="retry" ${busy ? 'disabled' : ''}>Thử lại gửi hàng</button>
              <button type="button" class="btn btn-danger-outline btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="cancel" ${busy ? 'disabled' : ''}>Hủy phiếu</button>
            </div>
          `;
        } else {
          actionsHtml = '<span class="muted" style="font-size:12px;">Đang chờ chi nhánh gửi thử lại</span>';
        }
      } else if (t.status === 'Đang vận chuyển') {
        // ONLY receiving branch sees "Đã nhận hàng"
        if (isReceiving) {
          actionsHtml = `<button type="button" class="btn btn-primary btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="receive" ${busy ? 'disabled' : ''}>Đã nhận hàng</button>`;
        } else {
          actionsHtml = '<span class="muted" style="font-size:12px;">Đang chờ chi nhánh nhận xác nhận</span>';
        }
      } else if (t.status === 'Đang nhập kho') {
        if (isReceiving || (t.destCredited && isSending)) {
          const btnLabel = t.destCredited ? 'Hoàn tất phiếu' : 'Thử lại nhận hàng';
          actionsHtml = `<button type="button" class="btn btn-primary btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="retry" ${busy ? 'disabled' : ''}>${btnLabel}</button>`;
        } else {
          actionsHtml = '<span class="muted" style="font-size:12px;">Đang chờ chi nhánh nhận thử lại</span>';
        }
      } else if (t.status === 'Đang hủy') {
        if (isSending) {
          actionsHtml = `<button type="button" class="btn btn-danger-outline btn-sm transfer-act-btn" data-tid="${esc(t.id)}" data-act="retry" ${busy ? 'disabled' : ''}>Thử lại hủy phiếu</button>`;
        } else {
          actionsHtml = '<span class="muted" style="font-size:12px;">Đang chờ chi nhánh gửi hoàn tất hủy</span>';
        }
      }

      const defaultReason = t.status === 'Đang xuất kho'
        ? 'Quá trình xuất kho bị gián đoạn giữa chừng. Bấm Thử lại khi có mạng.'
        : t.status === 'Đang nhập kho'
          ? (t.destCredited
              ? 'Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu.'
              : 'Quá trình nhập kho bị gián đoạn giữa chừng. Bấm Thử lại khi có mạng.')
          : 'Quá trình hủy phiếu bị gián đoạn giữa chừng. Bấm Thử lại khi có mạng.';
      const stuckReasonText = t.stuckReason || defaultReason;

      return `
        <div class="transfer-item${stuck ? ' is-stuck' : ''}" data-transfer-id="${esc(t.id)}" data-stuck="${stuck ? '1' : '0'}">
          <div class="transfer-top">
            <span class="font-mono fw-600" style="font-size:12px;color:var(--tertiary);">
              ${esc(t.id)} • ${esc(getBranchShort(t.from))} → ${esc(getBranchShort(t.to))}
            </span>
            ${transferBadgeHtml(t.status)}
          </div>
          <div class="transfer-prod-row">
            ${renderProductThumb(prod || t.sku, 'sm')}
            <div class="prod-cell-text">
              <div class="fw-600" style="font-size:13.5px;">${esc(prodName)} <span class="tabular">(x${t.qty})</span></div>
              <div class="font-mono muted" style="font-size:11.5px;">Mã: ${esc(t.sku)}</div>
            </div>
          </div>
          ${stuck ? `
            <div class="transfer-stuck-note">
              <span class="material-symbols-outlined" style="font-size:16px;flex-shrink:0;" aria-hidden="true">warning</span>
              <span>${esc(stuckReasonText)}</span>
            </div>
          ` : ''}
          <div class="transfer-actions">
            <span class="muted" style="font-size:12px;">${esc(t.note || t.time || 'Điều chuyển nội bộ')}</span>
            ${can('canTransferStock') ? actionsHtml : ''}
          </div>
        </div>
      `;
    }).join('');
  }

  async function handleTransferAction(transferId, action) {
    if (posState.pendingTransferIds.has(transferId)) return;
    if (!posState.online) {
      showToast('Mất kết nối máy chủ — không thể cập nhật phiếu điều chuyển.', 'error');
      return;
    }

    const endpointMap = {
      dispatch: `/api/pos/transfers/${encodeURIComponent(transferId)}/dispatch`,
      receive: `/api/pos/transfers/${encodeURIComponent(transferId)}/receive`,
      cancel: `/api/pos/transfers/${encodeURIComponent(transferId)}/cancel`,
      retry: `/api/pos/transfers/${encodeURIComponent(transferId)}/retry`
    };
    const url = endpointMap[action];
    if (!url) return;

    posState.pendingTransferIds.add(transferId);
    renderTransfersList();

    try {
      const res = await apiPost(url, {});
      if (!res.ok) {
        if (res.unauthorized) return;
        showToast(res.error || 'Không thể thực hiện thao tác điều chuyển.', 'error');
        await fetchPosState(false);
        return;
      }
      await fetchPosState(false);
      const nextStatus = res.data?.transfer?.status || '';
      if (res.data?.partial || res.data?.stuck) {
        showToast('Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu.', 'warning');
      } else if (action === 'dispatch' || nextStatus === 'Đang vận chuyển') {
        showToast(`Đã xác nhận gửi phiếu ${transferId} — hàng đã xuất khỏi kho.`);
      } else if (action === 'receive' || nextStatus === 'Đã nhập kho') {
        showToast(`Đã xác nhận nhận hàng phiếu ${transferId} — tồn kho đã cập nhật.`);
      } else if (action === 'cancel' || nextStatus === 'Đã hủy') {
        showToast(`Đã hủy phiếu điều chuyển ${transferId}.`, 'warning');
      } else {
        showToast(`Đã cập nhật phiếu điều chuyển ${transferId}.`);
      }
    } finally {
      posState.pendingTransferIds.delete(transferId);
      if (posState.signedIn) renderTransfersList();
    }
  }

  // ===========================================================================
  // Offline Queue Management, Auto-Sync & Tab 6: Bảo hành (Branch Warranty Photos)
  // ===========================================================================

  async function refreshLocalQueues() {
    if (!OfflineQueue || !posState.currentBranch) {
      posState.queuedSales = [];
      posState.queuedPhotos = [];
      renderQueuePill();
      return;
    }
    try {
      let [sales, photos] = await Promise.all([
        OfflineQueue.listSales(posState.currentBranch, 'desc'),
        OfflineQueue.listWarrantyPhotos({ branch: posState.currentBranch, order: 'desc' })
      ]);
      // Recover any items left in 'syncing' state after an unexpected page reload
      if (!posState.syncBusy) {
        let recovered = false;
        for (const s of (sales || [])) {
          if (s.status === 'syncing') {
            await OfflineQueue.updateSale(s.clientRequestId, { status: 'pending' });
            recovered = true;
          }
        }
        for (const p of (photos || [])) {
          if (p.status === 'syncing') {
            await OfflineQueue.updateWarrantyPhoto(p.id, { status: 'pending' });
            recovered = true;
          }
        }
        if (recovered) {
          [sales, photos] = await Promise.all([
            OfflineQueue.listSales(posState.currentBranch, 'desc'),
            OfflineQueue.listWarrantyPhotos({ branch: posState.currentBranch, order: 'desc' })
          ]);
        }
      }
      posState.queuedSales = Array.isArray(sales) ? sales : [];
      posState.queuedPhotos = Array.isArray(photos) ? photos : [];
    } catch (_) {
      posState.queuedSales = [];
      posState.queuedPhotos = [];
    }
    renderQueuePill();
  }

  function renderQueuePill() {
    const btn = document.getElementById('queue-status-btn');
    const lbl = document.getElementById('queue-status-label');
    const cnt = document.getElementById('queue-status-count');
    const navWarrBadge = document.getElementById('nav-warranty-queue-count');
    const warrSyncBtn = document.getElementById('warranty-sync-now-btn');

    const pendingSales = posState.queuedSales.filter((s) => s.status === 'pending' || s.status === 'syncing').length;
    const rejectedSales = posState.queuedSales.filter((s) => s.status === 'rejected').length;
    const pendingPhotos = posState.queuedPhotos.filter((p) => p.status === 'pending' || p.status === 'syncing').length;
    const rejectedPhotos = posState.queuedPhotos.filter((p) => p.status === 'rejected').length;

    const devicePending = pendingSales + pendingPhotos;
    const deviceRejected = rejectedSales + rejectedPhotos;
    const hqPending = Math.max(0, Number(posState.hqPendingCount) || 0);
    const totalPending = devicePending + hqPending;

    if (btn && lbl && cnt) {
      if (deviceRejected > 0) {
        btn.className = 'queue-pill rejected';
        lbl.textContent = 'Cần kiểm tra';
        cnt.textContent = String(deviceRejected + totalPending);
        cnt.classList.remove('hidden');
      } else if (posState.syncBusy) {
        btn.className = 'queue-pill pending';
        lbl.textContent = 'Đang gửi...';
        cnt.textContent = String(Math.max(1, totalPending));
        cnt.classList.remove('hidden');
      } else if (totalPending > 0) {
        btn.className = 'queue-pill pending';
        lbl.textContent = devicePending > 0 ? 'Chờ gửi' : 'Chờ về trung tâm';
        cnt.textContent = String(totalPending);
        cnt.classList.remove('hidden');
      } else {
        btn.className = 'queue-pill synced';
        lbl.textContent = 'Đã đồng bộ';
        cnt.textContent = '0';
        cnt.classList.add('hidden');
      }
    }

    const warrPendingTotal = pendingPhotos + rejectedPhotos;
    if (navWarrBadge) {
      navWarrBadge.textContent = String(warrPendingTotal);
      navWarrBadge.classList.toggle('hidden', warrPendingTotal === 0);
    }
    if (warrSyncBtn) {
      warrSyncBtn.classList.toggle('hidden', pendingPhotos === 0);
      warrSyncBtn.disabled = posState.syncBusy || !posState.online;
    }
  }

  async function fetchBranchSyncStatus() {
    if (!posState.online || !posState.signedIn || !posState.authToken) return;
    try {
      const res = await fetch('/api/pos/branch-sync/status?limit=25', {
        cache: 'no-store',
        headers: authHeaders()
      });
      if (!res.ok) return;
      const d = await res.json().catch(() => ({}));
      if (d && d.ok) {
        posState.hqOnline = d.hqOnline !== false;
        const c = d.counts || {};
        posState.hqPendingCount = Math.max(0, Number(c.pending) || 0);
        posState.hqOutboxRecent = Array.isArray(d.recent) ? d.recent : [];
        setOnline(posState.online);
        renderQueuePill();
      }
    } catch (_) {}
  }

  async function uploadQueuedPhotoToPos(item) {
    if (!item || !(item.blob instanceof Blob)) {
      return { ok: false, status: 400, error: 'Không tìm thấy tệp ảnh lưu trên máy.' };
    }
    const fd = new FormData();
    fd.append('file', item.blob, item.filename || 'anh-bao-hanh.jpg');
    fd.append('caption', item.caption || '');
    fd.append('tags', Array.isArray(item.tags) ? item.tags.join(',') : 'bao-hanh');
    if (item.contentHash) {
      fd.append('contentHash', item.contentHash);
    }
    try {
      const res = await fetch(`/api/pos/warranties/${encodeURIComponent(item.warrantyId)}/photos-file`, {
        method: 'POST',
        headers: authHeaders(),
        body: fd
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        setOnline(true);
        handleUnauthorized(data.detail || data.message || '');
        return { ok: false, status: 401, unauthorized: true, error: 'Phiên đăng nhập đã hết hạn.' };
      }
      if (res.status >= 502 && res.status <= 504) {
        setOnline(false);
        return { ok: false, status: res.status, networkError: true, error: 'Mất kết nối máy chủ.' };
      }
      setOnline(true);
      if (!res.ok) {
        return {
          ok: false,
          status: res.status,
          error: sanitizeUserError(data.detail || data.message, 'Không thể tải ảnh bảo hành lên máy chủ.')
        };
      }
      return { ok: true, data };
    } catch (_) {
      setOnline(false);
      return { ok: false, status: 0, networkError: true, error: 'Mất kết nối máy chủ.' };
    }
  }

  async function syncOfflineQueues(options = {}) {
    const manual = Boolean(options.manual);
    if (posState.syncBusy || !posState.signedIn || !posState.authToken || !OfflineQueue) return;

    posState.syncBusy = true;
    renderQueuePill();

    let syncedCount = 0;
    let rejectedCount = 0;
    let stoppedByNetwork = false;
    let hadActivity = false;

    try {
      const salesAsc = await OfflineQueue.listSales(posState.currentBranch, 'asc');
      const pendingSales = salesAsc.filter((s) => s.status === 'pending');

      for (const item of pendingSales) {
        hadActivity = true;
        await OfflineQueue.updateSale(item.clientRequestId, { status: 'syncing' });
        await refreshLocalQueues();

        const res = await apiPost('/api/pos/orders', item.payload);
        if (res.unauthorized) {
          await OfflineQueue.updateSale(item.clientRequestId, { status: 'pending' });
          return;
        }
        if (res.networkError) {
          await OfflineQueue.updateSale(item.clientRequestId, { status: 'pending' });
          stoppedByNetwork = true;
          break;
        }
        if (res.ok) {
          const ord = res.data.order || {};
          await OfflineQueue.updateSale(item.clientRequestId, {
            status: 'synced',
            attempts: (Number(item.attempts) || 0) + 1,
            lastError: '',
            serverOrderId: ord.id || '',
            serverTotal: ord.total != null ? Number(ord.total) : item.estimatedTotal,
            serverSerials: Array.isArray(res.data.serials) ? res.data.serials : [],
            hqSynced: res.data.hqSynced !== false
          });
          syncedCount += 1;
        } else {
          // Rejected by server (out of stock, serial already sold, etc.) -> KEEP and show cashier!
          await OfflineQueue.updateSale(item.clientRequestId, {
            status: 'rejected',
            attempts: (Number(item.attempts) || 0) + 1,
            lastError: res.error || 'Đơn hàng bị từ chối khi kiểm tra lại giá hoặc tồn kho.'
          });
          rejectedCount += 1;
        }
      }

      if (!stoppedByNetwork) {
        const photosAsc = await OfflineQueue.listWarrantyPhotos({ branch: posState.currentBranch, order: 'asc' });
        const pendingPhotos = photosAsc.filter((p) => p.status === 'pending');

        for (const item of pendingPhotos) {
          hadActivity = true;
          await OfflineQueue.updateWarrantyPhoto(item.id, { status: 'syncing' });
          await refreshLocalQueues();

          const res = await uploadQueuedPhotoToPos(item);
          if (res.unauthorized) {
            await OfflineQueue.updateWarrantyPhoto(item.id, { status: 'pending' });
            return;
          }
          if (res.networkError) {
            await OfflineQueue.updateWarrantyPhoto(item.id, { status: 'pending' });
            stoppedByNetwork = true;
            break;
          }
          if (res.ok) {
            await OfflineQueue.updateWarrantyPhoto(item.id, {
              status: 'synced',
              attempts: (Number(item.attempts) || 0) + 1,
              lastError: '',
              serverUrl: res.data.url || '',
              hqSynced: res.data.hqSynced !== false,
              blob: null
            });
            syncedCount += 1;
          } else {
            await OfflineQueue.updateWarrantyPhoto(item.id, {
              status: 'rejected',
              attempts: (Number(item.attempts) || 0) + 1,
              lastError: res.error || 'Ảnh bảo hành bị từ chối khi gửi.'
            });
            rejectedCount += 1;
          }
        }
      }

      if (!stoppedByNetwork && (posState.hqPendingCount > 0 || !posState.hqOnline || manual)) {
        try {
          await fetch('/api/pos/branch-sync/flush', {
            method: 'POST',
            headers: authHeaders()
          });
        } catch (_) {}
      }

      await refreshLocalQueues();
      if (!stoppedByNetwork && (hadActivity || manual)) {
        await fetchPosState(false);
        await fetchBranchSyncStatus();
      } else {
        renderAll();
      }

      if (rejectedCount > 0) {
        showToast(`Có ${rejectedCount} mục bị từ chối khi gửi lên hệ thống — vui lòng mở Danh sách chờ gửi để xem lý do.`, 'warning');
      } else if (syncedCount > 0) {
        showToast(`Đã tự động gửi xong ${syncedCount} mục chờ lên hệ thống.`);
      } else if (manual && stoppedByNetwork) {
        showToast('Chưa có kết nối máy chủ — các mục chờ vẫn được giữ an toàn trên máy.', 'warning');
      } else if (manual) {
        showToast('Tất cả đơn hàng và ảnh bảo hành đều đã đồng bộ.');
      }
    } finally {
      posState.syncBusy = false;
      renderQueuePill();
      const qModal = document.getElementById('offline-queue-modal');
      if (qModal && !qModal.classList.contains('hidden')) {
        renderOfflineQueueModal();
      }
    }
  }

  function queueStatusBadge(status, hqSynced) {
    if (status === 'syncing') return '<span class="badge badge-info">Đang gửi...</span>';
    if (status === 'rejected') return '<span class="badge badge-error">Bị từ chối</span>';
    if (status === 'synced') {
      return hqSynced === false
        ? '<span class="badge badge-warning">Đã lưu tại chi nhánh</span>'
        : '<span class="badge badge-success">Đã gửi xong</span>';
    }
    return '<span class="badge badge-warning">Chờ gửi</span>';
  }

  function renderOfflineQueueModal() {
    const sumEl = document.getElementById('queue-modal-summary');
    const listEl = document.getElementById('queue-modal-list');
    const syncBtn = document.getElementById('queue-sync-all-btn');
    const clearBtn = document.getElementById('queue-clear-synced-btn');
    if (!sumEl || !listEl) return;

    const pendingSales = posState.queuedSales.filter((s) => s.status === 'pending' || s.status === 'syncing');
    const rejectedSales = posState.queuedSales.filter((s) => s.status === 'rejected');
    const syncedSales = posState.queuedSales.filter((s) => s.status === 'synced');

    const pendingPhotos = posState.queuedPhotos.filter((p) => p.status === 'pending' || p.status === 'syncing');
    const rejectedPhotos = posState.queuedPhotos.filter((p) => p.status === 'rejected');
    const syncedPhotos = posState.queuedPhotos.filter((p) => p.status === 'synced');

    const devicePendingCnt = pendingSales.length + pendingPhotos.length;
    const rejectedCnt = rejectedSales.length + rejectedPhotos.length;
    const syncedCnt = syncedSales.length + syncedPhotos.length;
    const hqPendingCnt = Math.max(0, Number(posState.hqPendingCount) || 0);

    sumEl.innerHTML = `
      <div class="queue-stat-box">
        <span class="queue-stat-label">Chờ gửi từ máy</span>
        <span class="queue-stat-val" style="color:${devicePendingCnt > 0 ? 'var(--warning)' : 'var(--on-surface)'};">${devicePendingCnt}</span>
      </div>
      <div class="queue-stat-box">
        <span class="queue-stat-label">Chờ về trung tâm</span>
        <span class="queue-stat-val" style="color:${hqPendingCnt > 0 ? 'var(--tertiary)' : 'var(--on-surface)'};">${hqPendingCnt}</span>
      </div>
      <div class="queue-stat-box">
        <span class="queue-stat-label">Bị từ chối</span>
        <span class="queue-stat-val" style="color:${rejectedCnt > 0 ? 'var(--error)' : 'var(--on-surface)'};">${rejectedCnt}</span>
      </div>
      <div class="queue-stat-box">
        <span class="queue-stat-label">Đã gửi xong</span>
        <span class="queue-stat-val" style="color:var(--success);">${syncedCnt}</span>
      </div>
    `;

    if (syncBtn) {
      syncBtn.disabled = posState.syncBusy || (devicePendingCnt === 0 && hqPendingCnt === 0);
    }
    if (clearBtn) {
      clearBtn.disabled = syncedCnt === 0;
    }

    const cards = [];

    // 1. Device queued sales (rejected first, then pending/syncing, then synced)
    const orderedSales = [...rejectedSales, ...pendingSales, ...syncedSales];
    orderedSales.forEach((s) => {
      const p = s.payload || {};
      const itemsSummary = (p.items || []).map((it) => {
        const prod = findProduct(it.sku);
        const snTxt = Array.isArray(it.serials) && it.serials.length ? ` [Serial: ${it.serials.join(', ')}]` : '';
        return `${it.qty}x ${prod?.name || it.name || it.sku}${snTxt}`;
      }).join(' · ');
      const displayTotal = s.serverTotal != null ? s.serverTotal : s.estimatedTotal;
      const cardCls = s.status === 'rejected' ? 'is-rejected' : (s.status === 'pending' || s.status === 'syncing' ? 'is-pending' : '');

      let actions = '';
      if (s.status === 'rejected') {
        actions = `
          <button type="button" class="btn btn-primary btn-sm q-reopen-sale-btn" data-req-id="${esc(s.clientRequestId)}">Mở lại để sửa</button>
          <button type="button" class="btn btn-outline btn-sm q-retry-sale-btn" data-req-id="${esc(s.clientRequestId)}">Thử gửi lại</button>
          <button type="button" class="btn btn-danger-outline btn-sm q-del-sale-btn" data-req-id="${esc(s.clientRequestId)}">Xóa mục này</button>
        `;
      } else if (s.status === 'pending') {
        actions = `<button type="button" class="btn btn-outline btn-sm q-retry-sale-btn" data-req-id="${esc(s.clientRequestId)}" ${posState.syncBusy ? 'disabled' : ''}>Gửi ngay</button>`;
      } else if (s.status === 'synced' && s.serverOrderId) {
        actions = `<button type="button" class="btn btn-outline btn-sm q-view-order-btn" data-oid="${esc(s.serverOrderId)}">Xem hóa đơn ${esc(s.serverOrderId)}</button>`;
      }

      cards.push(`
        <div class="queue-item-card ${cardCls}">
          <div class="queue-item-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="badge badge-sq badge-neutral">Hóa đơn bán hàng</span>
              <span class="fw-600">${esc(s.serverOrderId || 'Chờ cấp mã')}</span>
              <span class="muted" style="font-size:12px;">${esc(s.createdLabel || '')}</span>
            </div>
            ${queueStatusBadge(s.status, s.hqSynced)}
          </div>
          <div style="font-size:13px;">
            <div><strong>${esc(p.customerName || 'Khách lẻ')}</strong>${p.customerPhone ? ' · ' + esc(p.customerPhone) : ''} · ${esc(p.paymentMethod || 'Tiền mặt')} · <strong class="tabular" style="color:var(--primary);">${fmtVND(displayTotal)}</strong></div>
            <div class="muted" style="font-size:12px;margin-top:2px;">${esc(itemsSummary)}</div>
          </div>
          ${s.status === 'rejected' && s.lastError ? `
            <div class="queue-error-box">
              <span class="material-symbols-outlined" style="font-size:17px;" aria-hidden="true">error</span>
              <span>${esc(s.lastError)}</span>
            </div>
          ` : ''}
          ${actions ? `<div class="queue-item-actions">${actions}</div>` : ''}
        </div>
      `);
    });

    // 2. Device queued warranty photos
    const orderedPhotos = [...rejectedPhotos, ...pendingPhotos, ...syncedPhotos];
    orderedPhotos.forEach((ph) => {
      const thumbUrl = ph.blob instanceof Blob ? createTrackedBlobUrl(ph.blob) : (ph.serverUrl || '');
      const cardCls = ph.status === 'rejected' ? 'is-rejected' : (ph.status === 'pending' || ph.status === 'syncing' ? 'is-pending' : '');
      let actions = '';
      if (ph.status === 'rejected') {
        actions = `
          <button type="button" class="btn btn-primary btn-sm q-retry-photo-btn" data-pid="${esc(ph.id)}">Thử gửi lại</button>
          <button type="button" class="btn btn-danger-outline btn-sm q-del-photo-btn" data-pid="${esc(ph.id)}">Xóa ảnh chờ</button>
        `;
      } else if (ph.status === 'pending') {
        actions = `<button type="button" class="btn btn-outline btn-sm q-retry-photo-btn" data-pid="${esc(ph.id)}" ${posState.syncBusy ? 'disabled' : ''}>Gửi ngay</button>`;
      }

      cards.push(`
        <div class="queue-item-card ${cardCls}">
          <div class="queue-item-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="badge badge-sq badge-info">Ảnh bảo hành</span>
              <span class="font-mono fw-600">${esc(ph.warrantyId)}</span>
            </div>
            ${queueStatusBadge(ph.status, ph.hqSynced)}
          </div>
          <div class="queue-item-body">
            ${thumbUrl ? `<img src="${esc(thumbUrl)}" alt="${esc(ph.filename)}" class="queue-photo-thumb" />` : ''}
            <div style="min-width:0;flex:1;font-size:13px;">
              <div class="fw-600 truncate">${esc(ph.filename || 'Ảnh thiết bị')}</div>
              ${ph.caption ? `<div class="muted" style="font-size:12px;">${esc(ph.caption)}</div>` : ''}
              <div class="muted" style="font-size:11.5px;margin-top:2px;">Nguồn: ${ph.origin === 'admin' ? 'Trang quản trị' : 'Quầy thu ngân'}</div>
            </div>
          </div>
          ${ph.status === 'rejected' && ph.lastError ? `
            <div class="queue-error-box">
              <span class="material-symbols-outlined" style="font-size:17px;" aria-hidden="true">error</span>
              <span>${esc(ph.lastError)}</span>
            </div>
          ` : ''}
          ${actions ? `<div class="queue-item-actions">${actions}</div>` : ''}
        </div>
      `);
    });

    // 3. Branch-side items awaiting forwarding to headquarters (Case b)
    const pendingBranchHq = (posState.hqOutboxRecent || []).filter((ev) => String(ev.status || '').toUpperCase() === 'PENDING');
    pendingBranchHq.forEach((ev) => {
      const label = ev.eventType === 'POS_ORDER_SYNC' ? 'Hóa đơn tại chi nhánh' : 'Ảnh bảo hành tại chi nhánh';
      cards.push(`
        <div class="queue-item-card is-pending">
          <div class="queue-item-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span class="badge badge-sq badge-info">${esc(label)}</span>
              <span class="font-mono fw-600">${esc(ev.entityId)}</span>
            </div>
            <span class="badge badge-warning">Chờ chuyển về trung tâm</span>
          </div>
          <div class="muted" style="font-size:12.5px;">Đã lưu an toàn tại chi nhánh và sẽ tự chuyển về trung tâm ngay khi đường truyền phục hồi.</div>
        </div>
      `);
    });

    if (cards.length === 0) {
      listEl.innerHTML = '<p class="muted text-center" style="padding:24px 8px;margin:0;">Không có hóa đơn hay ảnh bảo hành nào đang chờ gửi.</p>';
    } else {
      listEl.innerHTML = cards.join('');
    }
  }

  async function openOfflineQueueModal() {
    await refreshLocalQueues();
    await fetchBranchSyncStatus();
    renderOfflineQueueModal();
    openModal('offline-queue-modal');
  }

  async function reopenRejectedSaleInDraft(clientRequestId) {
    const rec = posState.queuedSales.find((s) => s.clientRequestId === clientRequestId);
    if (!rec) return;
    const p = rec.payload || {};
    const fresh = createEmptyDraft(posState.currentBranch);
    fresh.customerId = p.customerId || null;
    fresh.paymentMethod = p.paymentMethod || 'Tiền mặt';
    fresh.cashGiven = rec.cashGiven != null ? Number(rec.cashGiven) : 0;
    fresh.items = (p.items || []).map((it) => {
      const qty = Math.max(1, parseInt(it.qty, 10) || 1);
      const sns = Array.isArray(it.serials) ? it.serials.slice(0, qty) : [];
      while (sns.length < qty) sns.push('');
      return { sku: it.sku, qty, serials: sns };
    });
    posState.drafts.push(fresh);
    posState.activeDraftId = fresh.id;
    posState.cashTouched = rec.cashGiven != null;
    saveDrafts();

    if (OfflineQueue) {
      await OfflineQueue.deleteSale(clientRequestId);
    }
    await refreshLocalQueues();
    closeModal('offline-queue-modal');
    switchTab('pos');
    renderAll();
    if (rec.lastError) {
      setCheckoutError(rec.lastError);
    }
    showToast('Đã mở lại hóa đơn vào giỏ hàng để bạn chỉnh sửa số lượng hoặc Serial.', 'warning');
  }

  function renderWarrantyTab() {
    const heading = document.getElementById('warranty-heading');
    if (heading) {
      heading.textContent = `Bảo hành & Ảnh kiểm tra — ${getBranchShort(posState.currentBranch)}`;
    }
    const list = (posState.warranties || []).filter((w) => w.branch === posState.currentBranch);
    const countPill = document.getElementById('warranty-count-pill');
    if (countPill) countPill.textContent = `${list.length} phiếu`;

    const q = posState.warrantySearch.trim().toLowerCase();
    const filtered = list.filter((w) => {
      if (!q) return true;
      const cust = findCustomer(w.customerId);
      const snInfo = posState.serials.find((s) => s.serial === w.serial);
      const prod = snInfo ? findProduct(snInfo.sku) : null;
      const hay = `${w.id} ${w.serial} ${w.issue} ${w.status} ${cust?.name || ''} ${cust?.phone || ''} ${prod?.name || ''}`.toLowerCase();
      return hay.includes(q);
    });

    if (filtered.length > 0 && !filtered.some((w) => w.id === posState.selectedWarrantyId)) {
      posState.selectedWarrantyId = filtered[0].id;
    } else if (filtered.length === 0) {
      posState.selectedWarrantyId = null;
    }

    const tbody = document.getElementById('pos-warranty-tbody');
    if (tbody) {
      if (filtered.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center muted" style="padding:28px;">Không tìm thấy phiếu bảo hành nào tại ${esc(getBranchShort(posState.currentBranch))}.</td></tr>`;
      } else {
        tbody.innerHTML = filtered.map((w) => {
          const cust = findCustomer(w.customerId);
          const snInfo = posState.serials.find((s) => s.serial === w.serial);
          const prod = snInfo ? findProduct(snInfo.sku) : null;
          const serverPhotos = Array.isArray(w.photos) ? w.photos : [];
          const localQueued = posState.queuedPhotos.filter((p) => p.warrantyId === w.id && p.status !== 'synced');
          const pendingCnt = localQueued.filter((p) => p.status === 'pending' || p.status === 'syncing').length;
          const rejCnt = localQueued.filter((p) => p.status === 'rejected').length;
          const isSel = w.id === posState.selectedWarrantyId;
          const stCls = w.status === 'Hoàn tất' || w.status === 'Đã trả khách'
            ? 'badge-success'
            : (w.status === 'Gửi hãng' ? 'badge-info' : 'badge-warning');
          return `
            <tr class="clickable-row pos-warranty-row ${isSel ? 'warranty-row-active' : ''}" data-wid="${esc(w.id)}">
              <td class="font-mono fw-600" style="color:var(--tertiary);white-space:nowrap;">${esc(w.id)}</td>
              <td>
                <div class="fw-600">${esc(prod ? prod.name : (w.serial || 'Thiết bị'))}</div>
                <div class="font-mono muted" style="font-size:11.5px;">${esc(w.serial || '—')}</div>
              </td>
              <td>
                <div class="fw-600">${esc(cust ? cust.name : (w.customerId || '—'))}</div>
                <div class="muted" style="font-size:12px;">${esc(cust?.phone || '')}</div>
              </td>
              <td><span class="badge ${stCls}">${esc(w.status || 'Đang kiểm tra')}</span></td>
              <td class="text-right" style="white-space:nowrap;">
                <span class="badge badge-neutral">${serverPhotos.length} ảnh</span>
                ${pendingCnt > 0 ? `<span class="badge badge-warning" style="margin-left:4px;">+${pendingCnt} chờ</span>` : ''}
                ${rejCnt > 0 ? `<span class="badge badge-error" style="margin-left:4px;">${rejCnt} lỗi</span>` : ''}
              </td>
            </tr>
          `;
        }).join('');
      }
    }

    renderWarrantyDetailPanel(list.find((w) => w.id === posState.selectedWarrantyId) || null);
  }

  function renderWarrantyDetailPanel(w) {
    const panel = document.getElementById('pos-warranty-detail-panel');
    if (!panel) return;
    if (!w) {
      panel.innerHTML = `
        <div class="empty-state-box" style="padding:24px 8px;">
          <span class="material-symbols-outlined" aria-hidden="true">verified_user</span>
          <p class="fw-600" style="margin:0;">Chưa chọn phiếu bảo hành</p>
          <p class="muted" style="margin:0;font-size:12.5px;">Chọn một phiếu bảo hành ở bảng bên trái để xem thông tin và đính kèm ảnh thiết bị.</p>
        </div>
      `;
      return;
    }

    const cust = findCustomer(w.customerId);
    const snInfo = posState.serials.find((s) => s.serial === w.serial);
    const prod = snInfo ? findProduct(snInfo.sku) : null;
    const serverPhotos = Array.isArray(w.photos) ? w.photos : [];
    const serverShas = new Set(serverPhotos.map((p) => String(p.sha256 || '').toLowerCase()));
    const localPhotos = posState.queuedPhotos.filter(
      (p) => p.warrantyId === w.id && !(p.status === 'synced' && serverShas.has(String(p.contentHash || '').toLowerCase()))
    );

    const photoCards = [];
    localPhotos.forEach((lp) => {
      const src = lp.blob instanceof Blob ? createTrackedBlobUrl(lp.blob) : (lp.serverUrl || '');
      photoCards.push(`
        <div class="warranty-photo-card">
          ${src ? `<img src="${esc(src)}" alt="${esc(lp.filename)}" />` : ''}
          <div class="warranty-photo-meta">
            <div class="truncate fw-600" title="${esc(lp.caption || lp.filename)}">${esc(lp.caption || lp.filename)}</div>
            <div>${queueStatusBadge(lp.status, lp.hqSynced)}</div>
            ${lp.status === 'rejected' && lp.lastError ? `<div style="color:var(--error);font-size:10.5px;">${esc(lp.lastError)}</div>` : ''}
            ${lp.status === 'rejected' ? `
              <div style="display:flex;gap:4px;margin-top:2px;">
                <button type="button" class="link-action warr-retry-photo-btn" data-pid="${esc(lp.id)}">Thử lại</button>
                <button type="button" class="link-action danger warr-del-photo-btn" data-pid="${esc(lp.id)}">Xóa</button>
              </div>
            ` : ''}
          </div>
        </div>
      `);
    });

    serverPhotos.forEach((sp) => {
      photoCards.push(`
        <div class="warranty-photo-card">
          <a href="${esc(sp.url)}" target="_blank" rel="noopener">
            <img src="${esc(sp.url)}" alt="${esc(sp.caption || sp.filename || 'Ảnh bảo hành')}" />
          </a>
          <div class="warranty-photo-meta">
            <div class="truncate fw-600" title="${esc(sp.caption || sp.filename || '')}">${esc(sp.caption || sp.filename || 'Ảnh bảo hành')}</div>
            <div>
              ${sp.pendingHqSync
                ? '<span class="badge badge-warning">Lưu tại chi nhánh</span>'
                : '<span class="badge badge-success">Đã lưu</span>'}
            </div>
          </div>
        </div>
      `);
    });

    panel.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding-bottom:10px;border-bottom:1px solid var(--border);flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Phiếu bảo hành</h2>
        <span class="font-mono fw-700" style="color:var(--primary);">${esc(w.id)}</span>
      </div>

      <div class="info-box">
        <div class="info-row"><span class="muted">Thiết bị:</span><span class="fw-600 text-right">${esc(prod ? prod.name : (w.serial || '—'))}</span></div>
        <div class="info-row"><span class="muted">Số Serial:</span><span class="font-mono fw-600">${esc(w.serial || '—')}</span></div>
        <div class="info-row"><span class="muted">Khách hàng:</span><span class="fw-600 text-right">${esc(cust ? cust.name : (w.customerId || '—'))}${cust?.phone ? ' · ' + esc(cust.phone) : ''}</span></div>
        <div class="info-row"><span class="muted">Ngày nhận:</span><span class="fw-600">${esc(w.receivedDate || '—')}</span></div>
        <div class="info-row"><span class="muted">Mô tả lỗi:</span><span class="fw-600 text-right">${esc(w.issue || '—')}</span></div>
      </div>

      <div class="warranty-upload-zone">
        <div class="fw-600" style="font-size:13.5px;">Đính kèm ảnh kiểm tra thiết bị</div>
        <input id="pos-warr-photo-caption" type="text" class="input input-sm" placeholder="Ghi chú ảnh (không bắt buộc, VD: Mặt sau máy, tem bảo hành...)" />
        <label class="btn btn-primary btn-sm" style="cursor:pointer;align-self:flex-start;" for="pos-warr-photo-input">
          <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">add_a_photo</span>
          <span>${posState.warrantyPhotoBusy ? 'Đang xử lý ảnh...' : 'Chọn ảnh từ máy'}</span>
          <input id="pos-warr-photo-input" type="file" accept="image/*" multiple class="hidden" ${posState.warrantyPhotoBusy ? 'disabled' : ''} />
        </label>
        <p class="muted" style="margin:0;font-size:12px;">
          ${posState.online
            ? 'Ảnh được tải lên ngay và tự động kiểm tra chống trùng lặp.'
            : 'Đang ngoại tuyến — ảnh được giữ an toàn trên máy và tự động tải lên khi có mạng.'}
        </p>
      </div>

      <div>
        <div class="field-label" style="margin-bottom:8px;">Ảnh đã đính kèm (${photoCards.length})</div>
        ${photoCards.length > 0
          ? `<div class="warranty-photo-grid">${photoCards.join('')}</div>`
          : '<p class="muted" style="margin:0;font-size:12.5px;">Chưa có ảnh nào đính kèm cho phiếu bảo hành này.</p>'}
      </div>
    `;
  }

  async function handlePosWarrantyFiles(fileList) {
    if (!OfflineQueue || !posState.selectedWarrantyId) return;
    const files = Array.from(fileList || []).filter((f) => f && f.type && f.type.startsWith('image/')).slice(0, 8);
    if (!files.length) return;

    const caption = String(document.getElementById('pos-warr-photo-caption')?.value || '').trim();
    posState.warrantyPhotoBusy = true;
    renderWarrantyTab();

    let added = 0;
    let duplicates = 0;
    try {
      for (const file of files) {
        const blob = await OfflineQueue.compressImageToBlob(file);
        if (!blob) continue;
        const res = await OfflineQueue.enqueueWarrantyPhoto({
          branch: posState.currentBranch,
          warrantyId: posState.selectedWarrantyId,
          blob,
          filename: file.name || 'anh-bao-hanh.jpg',
          caption,
          tags: ['bao-hanh'],
          origin: 'pos',
          staffId: posState.currentStaffId
        });
        if (res.duplicate) duplicates += 1;
        else added += 1;
      }

      await refreshLocalQueues();
      renderWarrantyTab();

      if (added > 0 && posState.online) {
        await syncOfflineQueues({ manual: false });
      } else if (added > 0) {
        showToast(`Đã lưu ${added} ảnh bảo hành trên máy — sẽ tự động tải lên khi có kết nối.`, 'warning');
      } else if (duplicates > 0) {
        showToast('Ảnh này đã có trong danh sách đính kèm của phiếu.', 'warning');
      }
    } catch (_) {
      showToast('Không thể lưu tệp ảnh. Vui lòng thử lại.', 'error');
    } finally {
      posState.warrantyPhotoBusy = false;
      renderWarrantyTab();
    }
  }

  // ===========================================================================
  // Tab 7: Kết ca (Real Today Totals by Payment Method + Cash Count)
  // ===========================================================================

  function getTodayBranchOrders() {
    const today = todayDDMMYYYY();
    return posState.orders.filter(
      (o) => o.branch === posState.currentBranch && o.status !== 'Đã hủy' && extractDatePart(o.date) === today
    );
  }

  function classifyPaymentBucket(method) {
    const m = String(method || '').toLowerCase();
    if (m.includes('tiền mặt')) return 'cash';
    if (m.includes('chuyển khoản') || m.includes('vietqr') || m.includes('qr')) return 'transfer';
    return 'other';
  }

  function renderShiftTab() {
    const today = todayDDMMYYYY();
    const br = getBranch(posState.currentBranch);
    const st = getCurrentStaff();

    const heading = document.getElementById('shift-heading');
    if (heading) heading.textContent = `Báo cáo Kết ca — ${br.name || br.code}`;
    const sub = document.getElementById('shift-subtitle');
    if (sub) {
      sub.textContent = `Ngày ${today} • ${br.code || posState.currentBranch}${st ? ' • Nhân viên: ' + st.name : ''} • Số liệu tổng hợp từ đơn hàng thực tế hôm nay`;
    }

    const todayOrders = getTodayBranchOrders();
    let totalSum = 0;
    let cashSum = 0;
    let cashCount = 0;
    let transferSum = 0;
    let transferCount = 0;
    let otherSum = 0;
    let otherCount = 0;

    todayOrders.forEach((o) => {
      const amt = calcOrderTotal(o);
      totalSum += amt;
      const bucket = classifyPaymentBucket(o.paymentMethod);
      if (bucket === 'cash') {
        cashSum += amt;
        cashCount += 1;
      } else if (bucket === 'transfer') {
        transferSum += amt;
        transferCount += 1;
      } else {
        otherSum += amt;
        otherCount += 1;
      }
    });

    const setTxt = (id, text) => {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    };
    setTxt('shift-kpi-total', fmtVND(totalSum));
    setTxt('shift-kpi-total-sub', `${todayOrders.length} đơn hàng hôm nay`);
    setTxt('shift-kpi-cash', fmtVND(cashSum));
    setTxt('shift-kpi-cash-sub', `${cashCount} giao dịch tiền mặt`);
    setTxt('shift-kpi-transfer', fmtVND(transferSum));
    setTxt('shift-kpi-transfer-sub', `${transferCount} giao dịch chuyển khoản`);
    setTxt('shift-kpi-other', fmtVND(otherSum));
    setTxt('shift-kpi-other-sub', `${otherCount} giao dịch thẻ / trả góp / khác`);

    // Denomination inputs (build once, then update subtotals)
    const denomWrap = document.getElementById('denom-container');
    if (denomWrap && !denomWrap.dataset.built) {
      denomWrap.dataset.built = '1';
      denomWrap.innerHTML = `
        <div class="denom-row denom-head">
          <span>Mệnh giá</span>
          <span class="text-center">Số tờ thực đếm</span>
          <span class="text-right">Thành tiền</span>
        </div>
        ${DENOMINATIONS.map((d) => `
          <div class="denom-row">
            <span class="fw-600">${fmtVND(d)}</span>
            <input type="number" min="0" step="1" value="${posState.denomCounts[d] || 0}" data-denom="${d}" class="input input-sm denom-input" aria-label="Số tờ mệnh giá ${fmtVND(d)}" />
            <span class="text-right fw-600" id="denom-sub-${d}">${fmtVND((posState.denomCounts[d] || 0) * d)}</span>
          </div>
        `).join('')}
      `;
    }

    updateShiftReconciliation(cashSum);

    // Recent sales table for today
    setTxt('shift-tx-count', `${todayOrders.length} giao dịch`);
    const tbody = document.getElementById('shift-tx-tbody');
    if (tbody) {
      if (todayOrders.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="text-center muted" style="padding:24px;">Chưa có giao dịch nào trong ngày hôm nay tại chi nhánh này.</td></tr>';
      } else {
        tbody.innerHTML = todayOrders.slice(0, 20).map((o) => {
          const cust = resolveOrderCustomer(o);
          const bucket = classifyPaymentBucket(o.paymentMethod);
          const pBadge = bucket === 'cash'
            ? 'badge-success'
            : bucket === 'transfer'
              ? 'badge-info'
              : 'badge-warning';
          return `
            <tr>
              <td class="font-mono fw-600" style="color:var(--tertiary);">${esc(o.id)}</td>
              <td>${esc(extractTimePart(o.date))}</td>
              <td>${esc(cust.name)}</td>
              <td><span class="badge ${pBadge}">${esc(o.paymentMethod || '—')}</span></td>
              <td class="text-right fw-700">${fmtVND(calcOrderTotal(o))}</td>
            </tr>
          `;
        }).join('');
      }
    }
  }

  function updateShiftReconciliation(cashSalesOverride) {
    let cashSales = cashSalesOverride;
    if (cashSales === undefined) {
      cashSales = getTodayBranchOrders()
        .filter((o) => classifyPaymentBucket(o.paymentMethod) === 'cash')
        .reduce((s, o) => s + calcOrderTotal(o), 0);
    }

    let actualCash = 0;
    DENOMINATIONS.forEach((d) => {
      const cnt = Math.max(0, parseInt(posState.denomCounts[d], 10) || 0);
      const sub = d * cnt;
      actualCash += sub;
      const subEl = document.getElementById(`denom-sub-${d}`);
      if (subEl) subEl.textContent = fmtVND(sub);
    });

    const opening = Math.max(0, Number(posState.openingFloat) || 0);
    const expected = opening + cashSales;
    const diff = actualCash - expected;

    const setTxt = (id, text) => {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    };
    setTxt('recon-opening', fmtVND(opening));
    setTxt('recon-cash-sales', '+' + fmtVND(cashSales));
    setTxt('recon-expected', fmtVND(expected));
    setTxt('recon-actual', fmtVND(actualCash));

    const diffEl = document.getElementById('recon-diff');
    if (diffEl) {
      if (diff === 0) {
        diffEl.textContent = '0₫ (Khớp 100%)';
        diffEl.style.color = 'var(--success)';
      } else if (diff > 0) {
        diffEl.textContent = '+' + fmtAbsVND(diff) + ' (Dư)';
        diffEl.style.color = 'var(--tertiary)';
      } else {
        diffEl.textContent = '-' + fmtAbsVND(diff) + ' (Thiếu)';
        diffEl.style.color = 'var(--warning)';
      }
    }
  }

  // ===========================================================================
  // Modals: Branch Stock, Transfer Request, Add Customer, Receipt
  // ===========================================================================

  function openModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove('hidden');
  }

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add('hidden');
  }

  function openBranchStockModal(sku) {
    const prod = findProduct(sku);
    if (!prod) return;
    posState.branchStockModalSku = sku;
    const thumbEl = document.getElementById('bs-prod-thumb');
    const nameEl = document.getElementById('bs-prod-name');
    const skuEl = document.getElementById('bs-prod-sku');
    const listEl = document.getElementById('bs-branch-list');
    if (thumbEl) thumbEl.innerHTML = renderProductThumb(prod, 'md');
    if (nameEl) nameEl.textContent = prod.name;
    if (skuEl) skuEl.textContent = `Mã hàng: ${prod.sku}`;

    if (listEl) {
      listEl.innerHTML = posState.branches.map((b) => {
        const qty = getStock(sku, b.id);
        const isCurrent = b.id === posState.currentBranch;
        const qtyColor = qty === 0 ? 'var(--error)' : (isCurrent ? 'var(--primary)' : 'var(--success)');
        return `
          <div class="info-box" style="flex-direction:row;align-items:center;justify-content:space-between;">
            <div>
              <div class="fw-600">${esc(b.code)} · ${esc(b.name)}</div>
              <div class="muted" style="font-size:12px;">${esc(b.address || '')}${isCurrent ? ' • Chi nhánh hiện tại' : ''}</div>
            </div>
            <span class="font-headline fw-700 tabular" style="font-size:22px;color:${qtyColor};white-space:nowrap;">${qty} cái</span>
          </div>
        `;
      }).join('');
    }
    openModal('branch-stock-modal');
  }

  function renderTransferProductPicker() {
    const prodSel = document.getElementById('tr-product');
    const previewEl = document.getElementById('tr-selected-preview');
    const pickerEl = document.getElementById('tr-product-picker');
    if (!prodSel || !previewEl || !pickerEl) return;

    const selectedProd = findProduct(posState.transferSelectedSku) || posState.products[0] || null;
    if (selectedProd) {
      posState.transferSelectedSku = selectedProd.sku;
      prodSel.value = selectedProd.sku;
      const stockSummary = posState.branches.map((b) => `${b.code}: ${getStock(selectedProd.sku, b.id)}`).join(' · ');
      previewEl.innerHTML = `
        ${renderProductThumb(selectedProd, 'md')}
        <div class="tr-pick-info">
          <div class="tr-pick-name" title="${esc(selectedProd.name)}">${esc(selectedProd.name)}</div>
          <div class="tr-pick-meta font-mono tabular">Mã: ${esc(selectedProd.sku)} • ${esc(stockSummary)}</div>
        </div>
      `;
    } else {
      previewEl.innerHTML = '<span class="muted" style="font-size:12.5px;">Chưa chọn sản phẩm</span>';
    }

    const q = posState.transferSearch.trim().toLowerCase();
    const matches = posState.products.filter((p) =>
      !q || `${p.name || ''} ${p.sku || ''} ${p.brand || ''} ${p.category || ''}`.toLowerCase().includes(q)
    );

    if (matches.length === 0) {
      pickerEl.innerHTML = '<div class="muted text-center" style="padding:14px 10px;font-size:12px;">Không tìm thấy sản phẩm phù hợp.</div>';
      return;
    }

    pickerEl.innerHTML = matches.map((p) => {
      const isSel = p.sku === posState.transferSelectedSku;
      const stockSummary = posState.branches.map((b) => `${b.code}: ${getStock(p.sku, b.id)}`).join(' · ');
      return `
        <button type="button" class="tr-pick-item ${isSel ? 'selected' : ''}" data-tr-pick-sku="${esc(p.sku)}" role="option" aria-selected="${isSel ? 'true' : 'false'}">
          ${renderProductThumb(p, 'sm')}
          <div class="tr-pick-info">
            <div class="tr-pick-name" title="${esc(p.name)}">${esc(p.name)}</div>
            <div class="tr-pick-meta font-mono tabular">${esc(p.sku)} • ${esc(stockSummary)}</div>
          </div>
        </button>
      `;
    }).join('');
  }

  function openTransferModal(presetSku) {
    const prodSel = document.getElementById('tr-product');
    const fromSel = document.getElementById('tr-from');
    const toDisp = document.getElementById('tr-to-display');
    const qtyInp = document.getElementById('tr-qty');
    const noteInp = document.getElementById('tr-note');
    const searchInp = document.getElementById('tr-product-search');
    if (!prodSel || !fromSel || !toDisp) return;

    const otherBranches = posState.branches.filter((b) => b.id !== posState.currentBranch);
    fromSel.innerHTML = otherBranches.map((b) =>
      `<option value="${esc(b.id)}">${esc(b.code)} · ${esc(b.name)}</option>`
    ).join('');
    toDisp.value = getBranchDisplay(posState.currentBranch);

    const initialSku = (presetSku && findProduct(presetSku))
      ? presetSku
      : (posState.products[0]?.sku || '');
    posState.transferSelectedSku = initialSku;
    posState.transferSearch = '';
    posState.transferRequestId = genRequestId();
    if (searchInp) searchInp.value = '';

    prodSel.innerHTML = posState.products.map((p) => {
      const stockSummary = posState.branches.map((b) => `${b.code}: ${getStock(p.sku, b.id)}`).join(' | ');
      return `<option value="${esc(p.sku)}" ${p.sku === initialSku ? 'selected' : ''}>${esc(p.name)} (${esc(stockSummary)})</option>`;
    }).join('');
    renderTransferProductPicker();

    if (qtyInp) qtyInp.value = '1';
    if (noteInp) noteInp.value = '';
    openModal('transfer-modal');
  }

  function openAddCustomerModal() {
    const errBox = document.getElementById('add-cust-error');
    if (errBox) errBox.classList.add('hidden');
    const form = document.getElementById('add-customer-form');
    if (form) form.reset();
    openModal('add-customer-modal');
  }

  function openReceiptModal(order, options = {}) {
    const br = getBranch(order.branch || posState.currentBranch);
    const staff = posState.staff.find((s) => s.id === order.staffId) || getCurrentStaff();
    const cust = resolveOrderCustomer(order);
    const total = calcOrderTotal(order);
    const headerEl = document.getElementById('receipt-header-text');
    const paperEl = document.getElementById('receipt-printable');
    if (headerEl) headerEl.textContent = options.title || `Hóa đơn ${order.id}`;

    // Build per-item serial mapping
    const serialsFromState = posState.serials.filter((s) => s.orderId === order.id);
    const itemsHtml = (order.items || []).map((it) => {
      const prod = findProduct(it.sku);
      const pName = prod?.name || it.name || it.sku;
      const itemSns = serialsFromState.filter((s) => s.sku === it.sku).map((s) => s.serial);
      return `
        <div style="display:flex;flex-direction:column;gap:2px;">
          <div class="receipt-item-row">
            <div class="receipt-item-left">
              ${renderProductThumb(prod || it.sku, 'xs', 'receipt-item-thumb')}
              <span style="min-width:0;overflow-wrap:anywhere;">${it.qty}x ${esc(pName)}</span>
            </div>
            <span class="tabular" style="white-space:nowrap;">${fmtVND((Number(it.price) || 0) * it.qty)}</span>
          </div>
          ${itemSns.length ? `<div class="muted" style="font-size:11px;">Serial: ${esc(itemSns.join(', '))}</div>` : ''}
        </div>
      `;
    }).join('');

    const fallbackSerialLine = (!serialsFromState.length && Array.isArray(options.serialsOverride) && options.serialsOverride.length)
      ? `<div class="muted" style="font-size:11px;">Serial bảo hành: ${esc(options.serialsOverride.join(', '))}</div>`
      : '';

    const cashInfoHtml = (options.cashGiven !== null && options.cashGiven !== undefined)
      ? `
        <div style="display:flex;justify-content:space-between;">
          <span class="muted">Tiền khách đưa:</span>
          <span class="tabular">${fmtVND(options.cashGiven)}</span>
        </div>
        <div style="display:flex;justify-content:space-between;">
          <span class="muted">Tiền thừa trả khách:</span>
          <span class="tabular">${fmtVND(Math.max(0, options.cashGiven - total))}</span>
        </div>
      `
      : '';

    const offlineNoteHtml = options.offlinePending
      ? `<p style="margin:4px 0 0;padding:6px 8px;border-radius:6px;background:#FEF3C7;color:#78350F;font-size:11px;text-align:center;">Hóa đơn tạm lưu trên máy — mã chính thức, giá cuối cùng và số Serial sẽ được cấp khi gửi lên hệ thống.</p>`
      : '';

    if (paperEl) {
      paperEl.innerHTML = `
        <div class="receipt-head">
          <p class="fw-700" style="font-size:14px;">TECHTOYOU COMPUTER</p>
          <p class="muted">${esc(br.code)} · ${esc(br.name)}</p>
          ${br.address ? `<p class="muted">${esc(br.address)}</p>` : ''}
          <p class="fw-600" style="margin-top:4px;">HĐ: ${esc(order.id)} • ${esc(order.date || todayDDMMYYYY())}</p>
        </div>
        <div style="display:flex;justify-content:space-between;">
          <span class="muted">Thu ngân:</span>
          <span>${esc(staff ? staff.name : (order.staffId || '—'))}</span>
        </div>
        <div style="display:flex;justify-content:space-between;">
          <span class="muted">Khách hàng:</span>
          <span>${esc(cust.name)}${cust.phone ? ' (' + esc(cust.phone) + ')' : ''}</span>
        </div>
        <div style="display:flex;justify-content:space-between;">
          <span class="muted">Thanh toán:</span>
          <span>${esc(order.paymentMethod || '—')}</span>
        </div>
        <div class="receipt-items">
          ${itemsHtml}
          ${fallbackSerialLine}
        </div>
        <div class="receipt-total-row tabular">
          <span>TỔNG THANH TOÁN:</span>
          <span>${fmtVND(total)}</span>
        </div>
        ${cashInfoHtml}
        ${offlineNoteHtml}
        <p class="muted text-center" style="margin:6px 0 0;font-size:11px;">Cảm ơn quý khách đã mua hàng tại TechToYou!</p>
      `;
    }

    openModal('receipt-modal');
    if (options.autoPrint) {
      setTimeout(() => printReceipt(), 120);
    }
  }

  function printReceipt() {
    document.body.classList.add('printing-receipt');
    document.body.classList.remove('printing-shift');
    window.print();
    setTimeout(() => document.body.classList.remove('printing-receipt'), 300);
  }

  function printShiftReport() {
    document.body.classList.add('printing-shift');
    document.body.classList.remove('printing-receipt');
    window.print();
    setTimeout(() => document.body.classList.remove('printing-shift'), 300);
  }

  // ===========================================================================
  // Event Wiring
  // ===========================================================================

  function switchTab(tabKey) {
    if (!can(TAB_CAPABILITY[tabKey])) tabKey = 'warranty';
    posState.activeTab = tabKey;
    document.querySelectorAll('.pos-nav-tab').forEach((b) => {
      b.classList.toggle('active', b.dataset.posTab === tabKey);
    });
    const panels = ['pos', 'invoices', 'orders', 'customers', 'inventory', 'warranty', 'shift'];
    panels.forEach((key) => {
      const el = document.getElementById(`panel-${key}`);
      if (el) el.classList.toggle('hidden', key !== tabKey);
    });
    if (tabKey === 'shift') renderShiftTab();
    if (tabKey === 'warranty') renderWarrantyTab();
  }

  function renderCustomerDropdown(queryText) {
    const dd = document.getElementById('customer-dropdown');
    if (!dd) return;
    const q = String(queryText || '').trim().toLowerCase();
    const normQ = normPhone(q);

    const matches = posState.customers.filter((c) => {
      if (!q) return true;
      return (c.name + ' ' + c.phone + ' ' + c.id).toLowerCase().includes(q) ||
        (normQ && normPhone(c.phone).includes(normQ));
    }).slice(0, 8);

    if (matches.length === 0) {
      dd.innerHTML = '<div class="muted" style="padding:10px;font-size:12px;">Không tìm thấy khách hàng — bấm "Thêm khách mới" ở trên.</div>';
    } else {
      dd.innerHTML = matches.map((c) => `
        <button type="button" class="customer-opt" data-pick-cust="${esc(c.id)}">
          <div style="min-width:0;">
            <div class="fw-600" style="font-size:13px;">${esc(c.name)}</div>
            <div class="muted tabular" style="font-size:11.5px;">${esc(c.phone)}</div>
          </div>
          <span class="badge badge-neutral">${esc(c.tier || 'Thành viên')}</span>
        </button>
      `).join('');
    }
    dd.classList.remove('hidden');
  }

  function bindEvents() {
    // Sign-in screen form, password toggle & retry connection
    document.getElementById('pos-login-form')?.addEventListener('submit', submitPosLogin);
    document.getElementById('login-identifier')?.addEventListener('input', () => setLoginError(''));
    document.getElementById('login-password')?.addEventListener('input', () => setLoginError(''));
    document.getElementById('toggle-login-password')?.addEventListener('click', () => {
      const pwInp = document.getElementById('login-password');
      const btn = document.getElementById('toggle-login-password');
      const icon = document.getElementById('toggle-login-password-icon');
      if (!pwInp || !btn || !icon) return;
      const showing = pwInp.type === 'text';
      pwInp.type = showing ? 'password' : 'text';
      icon.textContent = showing ? 'visibility' : 'visibility_off';
      btn.setAttribute('aria-pressed', showing ? 'false' : 'true');
      btn.setAttribute('aria-label', showing ? 'Hiện mật khẩu' : 'Ẩn mật khẩu');
      pwInp.focus();
    });
    document.getElementById('login-retry-conn-btn')?.addEventListener('click', async () => {
      const retryBtn = document.getElementById('login-retry-conn-btn');
      if (retryBtn) retryBtn.disabled = true;
      try {
        const ok = await probeServerHealth();
        if (ok) {
          setLoginError('');
          if (posState.authToken) {
            await bootstrapAuthSession();
          } else {
            showToast('Đã khôi phục kết nối máy chủ.');
          }
        }
      } finally {
        if (retryBtn) retryBtn.disabled = false;
      }
    });

    // Top bar navigation tabs
    document.querySelectorAll('.pos-nav-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.dataset.posTab));
    });

    // Connection pill, Queue pill, Refresh & Sign Out buttons
    document.getElementById('conn-status-btn')?.addEventListener('click', async () => {
      const ok = await fetchPosState(true);
      if (ok) {
        await syncOfflineQueues({ manual: false });
        showToast('Đã đồng bộ dữ liệu mới nhất.');
      }
    });
    document.getElementById('queue-status-btn')?.addEventListener('click', openOfflineQueueModal);
    document.getElementById('queue-sync-all-btn')?.addEventListener('click', () => syncOfflineQueues({ manual: true }));
    document.getElementById('queue-clear-synced-btn')?.addEventListener('click', async () => {
      if (!OfflineQueue) return;
      const n1 = await OfflineQueue.clearSyncedSales(posState.currentBranch);
      const n2 = await OfflineQueue.clearSyncedWarrantyPhotos(posState.currentBranch);
      await refreshLocalQueues();
      renderOfflineQueueModal();
      if (n1 + n2 > 0) showToast(`Đã dọn ${n1 + n2} mục đã gửi xong.`);
    });
    document.getElementById('queue-modal-list')?.addEventListener('click', async (e) => {
      const reopenBtn = e.target.closest('.q-reopen-sale-btn');
      if (reopenBtn) {
        await reopenRejectedSaleInDraft(reopenBtn.dataset.reqId);
        return;
      }
      const retrySaleBtn = e.target.closest('.q-retry-sale-btn');
      if (retrySaleBtn && OfflineQueue) {
        await OfflineQueue.updateSale(retrySaleBtn.dataset.reqId, { status: 'pending', lastError: '' });
        await refreshLocalQueues();
        await syncOfflineQueues({ manual: true });
        return;
      }
      const delSaleBtn = e.target.closest('.q-del-sale-btn');
      if (delSaleBtn && OfflineQueue) {
        await OfflineQueue.deleteSale(delSaleBtn.dataset.reqId);
        await refreshLocalQueues();
        renderAll();
        showToast('Đã xóa hóa đơn bị từ chối khỏi danh sách chờ.');
        return;
      }
      const viewOrdBtn = e.target.closest('.q-view-order-btn');
      if (viewOrdBtn) {
        const ord = posState.orders.find((o) => o.id === viewOrdBtn.dataset.oid);
        if (ord) {
          closeModal('offline-queue-modal');
          openReceiptModal(ord, { title: `Hóa đơn ${ord.id}` });
        }
        return;
      }
      const retryPhotoBtn = e.target.closest('.q-retry-photo-btn');
      if (retryPhotoBtn && OfflineQueue) {
        await OfflineQueue.updateWarrantyPhoto(retryPhotoBtn.dataset.pid, { status: 'pending', lastError: '' });
        await refreshLocalQueues();
        await syncOfflineQueues({ manual: true });
        return;
      }
      const delPhotoBtn = e.target.closest('.q-del-photo-btn');
      if (delPhotoBtn && OfflineQueue) {
        await OfflineQueue.deleteWarrantyPhoto(delPhotoBtn.dataset.pid);
        await refreshLocalQueues();
        renderAll();
        showToast('Đã xóa ảnh khỏi danh sách chờ.');
      }
    });

    // Warranty tab search, selection, photo upload & retry/delete
    document.getElementById('pos-warranty-search')?.addEventListener('input', (e) => {
      posState.warrantySearch = e.target.value;
      renderWarrantyTab();
    });
    document.getElementById('pos-warranty-tbody')?.addEventListener('click', (e) => {
      const row = e.target.closest('.pos-warranty-row');
      if (!row) return;
      posState.selectedWarrantyId = row.dataset.wid;
      renderWarrantyTab();
    });
    document.getElementById('warranty-sync-now-btn')?.addEventListener('click', () => syncOfflineQueues({ manual: true }));
    document.getElementById('pos-warranty-detail-panel')?.addEventListener('change', (e) => {
      const inp = e.target.closest('#pos-warr-photo-input');
      if (inp && inp.files && inp.files.length) {
        handlePosWarrantyFiles(inp.files);
        inp.value = '';
      }
    });
    document.getElementById('pos-warranty-detail-panel')?.addEventListener('click', async (e) => {
      const retryBtn = e.target.closest('.warr-retry-photo-btn');
      if (retryBtn && OfflineQueue) {
        await OfflineQueue.updateWarrantyPhoto(retryBtn.dataset.pid, { status: 'pending', lastError: '' });
        await refreshLocalQueues();
        await syncOfflineQueues({ manual: true });
        return;
      }
      const delBtn = e.target.closest('.warr-del-photo-btn');
      if (delBtn && OfflineQueue) {
        await OfflineQueue.deleteWarrantyPhoto(delBtn.dataset.pid);
        await refreshLocalQueues();
        renderAll();
      }
    });

    document.getElementById('refresh-data-btn')?.addEventListener('click', async () => {
      const ok = await fetchPosState(true);
      if (ok) {
        await syncOfflineQueues({ manual: false });
        showToast('Đã làm mới dữ liệu.');
      }
    });
    document.getElementById('pos-logout-btn')?.addEventListener('click', handlePosLogout);

    // Generic modal close triggers
    document.querySelectorAll('[data-close-modal]').forEach((btn) => {
      btn.addEventListener('click', () => closeModal(btn.dataset.closeModal));
    });
    document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
      backdrop.addEventListener('click', (e) => {
        if (e.target === backdrop) backdrop.classList.add('hidden');
      });
    });

    // Draft tabs bar
    document.getElementById('draft-tabs-bar')?.addEventListener('click', (e) => {
      const newBtn = e.target.closest('#new-draft-btn');
      if (newBtn) {
        const fresh = createEmptyDraft(posState.currentBranch);
        posState.drafts.push(fresh);
        posState.activeDraftId = fresh.id;
        posState.cashTouched = false;
        saveDrafts();
        setCheckoutError('');
        renderDraftTabs();
        renderCartPanel();
        return;
      }
      const closeBtn = e.target.closest('[data-close-draft]');
      if (closeBtn) {
        e.stopPropagation();
        const id = closeBtn.dataset.closeDraft;
        if (getBranchDrafts().length <= 1) return;
        posState.drafts = posState.drafts.filter((d) => d.id !== id);
        if (posState.activeDraftId === id) {
          posState.activeDraftId = getBranchDrafts()[0]?.id || null;
          posState.cashTouched = false;
        }
        ensureBranchDraft();
        saveDrafts();
        setCheckoutError('');
        renderDraftTabs();
        renderCartPanel();
        return;
      }
      const tab = e.target.closest('[data-select-draft]');
      if (tab) {
        posState.activeDraftId = tab.dataset.selectDraft;
        posState.cashTouched = false;
        saveDrafts();
        setCheckoutError('');
        renderDraftTabs();
        renderCartPanel();
      }
    });

    // Hold order ("Lưu tạm")
    document.getElementById('hold-order-btn')?.addEventListener('click', () => {
      const draft = getActiveDraft();
      if (draft.items.length === 0) {
        showToast('Đơn hiện tại chưa có sản phẩm để lưu tạm.', 'warning');
        return;
      }
      draft.held = true;
      const fresh = createEmptyDraft(posState.currentBranch);
      posState.drafts.push(fresh);
      posState.activeDraftId = fresh.id;
      posState.cashTouched = false;
      saveDrafts();
      setCheckoutError('');
      renderDraftTabs();
      renderCartPanel();
      showToast(`Đã lưu tạm Đơn #${String(draft.number).padStart(2, '0')} và mở đơn mới.`);
    });

    // Catalog search & quick scan
    const searchInput = document.getElementById('pos-search-input');
    const searchDd = document.getElementById('pos-search-dropdown');
    if (searchInput) {
      searchInput.addEventListener('focus', () => {
        renderPosSearchDropdown(searchInput.value);
      });
      searchInput.addEventListener('input', () => {
        posState.searchQuery = searchInput.value;
        renderProductGrid();
        renderPosSearchDropdown(searchInput.value);
      });
      searchInput.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && searchDd) {
          searchDd.classList.add('hidden');
        } else if (e.key === 'Enter') {
          e.preventDefault();
          if (searchDd) searchDd.classList.add('hidden');
          document.getElementById('quick-scan-btn')?.click();
        }
      });
    }
    if (searchDd) {
      searchDd.addEventListener('click', (e) => {
        const opt = e.target.closest('[data-pick-prod]');
        if (!opt || opt.disabled) return;
        addProductToCart(opt.dataset.pickProd);
        searchDd.classList.add('hidden');
      });
      document.addEventListener('click', (e) => {
        if (!e.target.closest('.pos-search-box')) {
          searchDd.classList.add('hidden');
        }
      });
    }
    document.getElementById('quick-scan-btn')?.addEventListener('click', () => {
      if (searchDd) searchDd.classList.add('hidden');
      const q = posState.searchQuery.trim().toLowerCase();
      if (q) {
        const exact = posState.products.find((p) => p.sku.toLowerCase() === q);
        if (exact) {
          if (addProductToCart(exact.sku)) {
            posState.searchQuery = '';
            if (searchInput) searchInput.value = '';
            renderProductGrid();
          }
          return;
        }
      }
      const filtered = getFilteredProducts();
      const firstInStock = filtered.find((p) => getStock(p.sku, posState.currentBranch) > 0);
      if (firstInStock) {
        addProductToCart(firstInStock.sku);
      } else {
        showToast('Không có sản phẩm còn hàng khớp từ khóa.', 'warning');
      }
    });

    // Category & sub-category clicks
    document.getElementById('pos-main-cats')?.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-cat]');
      if (!btn) return;
      posState.activeCat = btn.dataset.cat;
      if (posState.activeCat !== 'component') posState.activeSubCat = 'all';
      renderCategoryPills();
      renderProductGrid();
    });
    document.getElementById('pos-sub-cats')?.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-subcat]');
      if (!btn) return;
      posState.activeSubCat = btn.dataset.subcat;
      renderCategoryPills();
      renderProductGrid();
    });

    // Filters & sort
    document.getElementById('pos-brand-filter')?.addEventListener('change', (e) => {
      posState.brandFilter = e.target.value;
      renderProductGrid();
    });
    document.getElementById('pos-price-filter')?.addEventListener('change', (e) => {
      posState.priceFilter = e.target.value;
      renderProductGrid();
    });
    document.getElementById('pos-instock-only')?.addEventListener('change', (e) => {
      posState.inStockOnly = e.target.checked;
      renderProductGrid();
    });
    document.getElementById('pos-sort-select')?.addEventListener('change', (e) => {
      posState.sortBy = e.target.value;
      renderProductGrid();
    });
    document.getElementById('pos-reset-filters-btn')?.addEventListener('click', () => {
      posState.activeCat = 'all';
      posState.activeSubCat = 'all';
      posState.searchQuery = '';
      posState.brandFilter = 'all';
      posState.priceFilter = 'all';
      posState.inStockOnly = false;
      posState.sortBy = 'bestseller';
      if (searchInput) searchInput.value = '';
      const pf = document.getElementById('pos-price-filter');
      if (pf) pf.value = 'all';
      const ins = document.getElementById('pos-instock-only');
      if (ins) ins.checked = false;
      const ss = document.getElementById('pos-sort-select');
      if (ss) ss.value = 'bestseller';
      renderPosTab();
    });

    // Product grid clicks (add to cart & check other branch stock)
    document.getElementById('pos-product-grid')?.addEventListener('click', (e) => {
      const stockBtn = e.target.closest('.check-branch-stock-btn');
      if (stockBtn) {
        openBranchStockModal(stockBtn.dataset.sku);
        return;
      }
      const addBtn = e.target.closest('.add-to-pos-btn');
      if (addBtn && !addBtn.disabled) {
        addProductToCart(addBtn.dataset.sku);
      }
    });

    // Branch Stock Modal -> jump to Transfer Modal
    document.getElementById('bs-request-transfer-btn')?.addEventListener('click', () => {
      const sku = posState.branchStockModalSku;
      closeModal('branch-stock-modal');
      openTransferModal(sku);
    });

    // Customer lookup in checkout panel
    const custSearchInp = document.getElementById('customer-search-input');
    const custDd = document.getElementById('customer-dropdown');
    if (custSearchInp && custDd) {
      custSearchInp.addEventListener('focus', () => {
        const draft = getActiveDraft();
        renderCustomerDropdown(draft.customerId ? '' : custSearchInp.value);
      });
      custSearchInp.addEventListener('input', () => {
        renderCustomerDropdown(custSearchInp.value);
      });
      custDd.addEventListener('click', (e) => {
        const opt = e.target.closest('[data-pick-cust]');
        if (!opt) return;
        const draft = getActiveDraft();
        draft.customerId = opt.dataset.pickCust;
        saveDrafts();
        custDd.classList.add('hidden');
        custSearchInp.blur();
        renderCartPanel();
      });
      document.addEventListener('click', (e) => {
        if (!e.target.closest('.customer-lookup-box')) {
          custDd.classList.add('hidden');
        }
      });
    }

    document.getElementById('toggle-walkin-btn')?.addEventListener('click', () => {
      const draft = getActiveDraft();
      draft.customerId = null;
      saveDrafts();
      renderCartPanel();
    });

    // Cart quantity / delete / per-unit serial selection
    const cartItemsEl = document.getElementById('pos-cart-items');
    if (cartItemsEl) {
      cartItemsEl.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-act]');
        if (!btn) return;
        const idx = parseInt(btn.dataset.cartIdx, 10);
        const act = btn.dataset.act;
        const draft = getActiveDraft();
        const item = draft.items[idx];
        if (!item) return;

        if (act === 'inc') {
          const maxStock = getStock(item.sku, posState.currentBranch);
          if (item.qty >= maxStock) {
            showToast(`Kho chi nhánh chỉ còn ${maxStock} sản phẩm này.`, 'warning');
            return;
          }
          item.qty += 1;
          item.serials.push('');
        } else if (act === 'dec') {
          item.qty -= 1;
          if (item.qty <= 0) draft.items.splice(idx, 1);
          else item.serials.pop();
        } else if (act === 'del') {
          draft.items.splice(idx, 1);
        }
        setCheckoutError('');
        saveDrafts();
        renderDraftTabs();
        renderCartPanel();
      });

      cartItemsEl.addEventListener('change', (e) => {
        const sel = e.target.closest('.serial-select');
        if (!sel) return;
        const idx = parseInt(sel.dataset.cartIdx, 10);
        const uIdx = parseInt(sel.dataset.unitIdx, 10);
        const draft = getActiveDraft();
        if (draft.items[idx]) {
          draft.items[idx].serials[uIdx] = sel.value;
          setCheckoutError('');
          saveDrafts();
          renderCartPanel();
        }
      });
    }

    document.getElementById('clear-pos-cart')?.addEventListener('click', () => {
      const draft = getActiveDraft();
      draft.items = [];
      draft.cashGiven = 0;
      posState.cashTouched = false;
      setCheckoutError('');
      saveDrafts();
      renderDraftTabs();
      renderCartPanel();
    });

    // Payment method selection
    document.querySelectorAll('.pay-method-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const draft = getActiveDraft();
        draft.paymentMethod = btn.dataset.pay;
        if (draft.paymentMethod === 'Tiền mặt' && !posState.cashTouched) {
          draft.cashGiven = computeCartSubtotal(draft);
        }
        setCheckoutError('');
        saveDrafts();
        renderCartPanel();
      });
    });

    // Cash given input & quick cash buttons
    const cashInp = document.getElementById('cash-given-input');
    if (cashInp) {
      cashInp.addEventListener('input', () => {
        const draft = getActiveDraft();
        posState.cashTouched = true;
        draft.cashGiven = Math.max(0, parseInt(cashInp.value || '0', 10) || 0);
        setCheckoutError('');
        saveDrafts();
        updateCashChangeDisplay();
      });
    }
    document.getElementById('quick-cash-row')?.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-cash-val]');
      if (!btn) return;
      const draft = getActiveDraft();
      posState.cashTouched = true;
      draft.cashGiven = Number(btn.dataset.cashVal) || 0;
      if (cashInp) cashInp.value = String(draft.cashGiven);
      setCheckoutError('');
      saveDrafts();
      updateCashChangeDisplay();
    });

    // Checkout button
    document.getElementById('checkout-print-btn')?.addEventListener('click', submitPosCheckout);

    // Receipt Modal actions
    document.getElementById('print-receipt-btn')?.addEventListener('click', printReceipt);
    document.getElementById('done-receipt-btn')?.addEventListener('click', () => closeModal('receipt-modal'));

    // Invoices tab filters & row actions
    document.getElementById('invoice-search')?.addEventListener('input', (e) => {
      posState.invoiceSearch = e.target.value;
      renderInvoicesTab();
    });
    document.getElementById('invoice-date-filter')?.addEventListener('change', (e) => {
      posState.invoiceDate = e.target.value;
      renderInvoicesTab();
    });
    document.getElementById('invoice-pay-filter')?.addEventListener('change', (e) => {
      posState.invoicePay = e.target.value;
      renderInvoicesTab();
    });
    document.getElementById('invoices-tbody')?.addEventListener('click', (e) => {
      const viewBtn = e.target.closest('.inv-view-btn');
      const reprintBtn = e.target.closest('.inv-reprint-btn');
      const oid = (viewBtn || reprintBtn)?.dataset.oid;
      if (!oid) return;
      const ord = posState.orders.find((o) => o.id === oid);
      if (!ord) return;
      openReceiptModal(ord, {
        title: reprintBtn ? `In lại hóa đơn ${ord.id}` : `Xem lại hóa đơn ${ord.id}`,
        autoPrint: Boolean(reprintBtn)
      });
    });

    // Online orders tab filters & actions
    document.getElementById('online-status-filters')?.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-ostatus]');
      if (!btn) return;
      posState.onlineStatusFilter = btn.dataset.ostatus;
      document.querySelectorAll('#online-status-filters .filter-pill').forEach((b) => {
        b.classList.toggle('active', b === btn);
      });
      renderOnlineOrdersTab();
    });
    document.getElementById('online-search')?.addEventListener('input', (e) => {
      posState.onlineSearch = e.target.value;
      renderOnlineOrdersTab();
    });
    document.getElementById('online-orders-tbody')?.addEventListener('click', (e) => {
      const target = e.target.closest('[data-oid]');
      if (!target) return;
      posState.selectedOnlineId = target.dataset.oid;
      renderOnlineOrdersTab();
    });
    document.getElementById('online-detail-panel')?.addEventListener('click', (e) => {
      const statusBtn = e.target.closest('.online-status-btn');
      if (statusBtn && !statusBtn.disabled) {
        handleOnlineStatusChange(statusBtn.dataset.oid, statusBtn.dataset.nextStatus);
        return;
      }
      const cancelBtn = e.target.closest('.online-cancel-btn');
      if (cancelBtn && !cancelBtn.disabled) {
        handleOnlineCancel(cancelBtn.dataset.oid);
      }
    });

    // Customers tab & Add Customer modal
    document.getElementById('cust-dir-search')?.addEventListener('input', (e) => {
      posState.customerSearch = e.target.value;
      renderCustomersTab();
    });
    document.getElementById('cust-dir-tbody')?.addEventListener('click', (e) => {
      const target = e.target.closest('[data-cid]');
      if (!target) return;
      posState.selectedCustomerId = target.dataset.cid;
      renderCustomersTab();
    });
    document.getElementById('cust-detail-panel')?.addEventListener('click', (e) => {
      const useBtn = e.target.closest('#use-cust-in-pos-btn');
      if (!useBtn) return;
      const draft = getActiveDraft();
      draft.customerId = useBtn.dataset.cid;
      saveDrafts();
      renderCartPanel();
      switchTab('pos');
      const cust = findCustomer(useBtn.dataset.cid);
      if (cust) showToast(`Đã chọn khách hàng ${cust.name} cho đơn POS.`);
    });

    document.querySelectorAll('.open-add-customer-btn').forEach((btn) => {
      btn.addEventListener('click', openAddCustomerModal);
    });
    document.getElementById('add-customer-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (posState.addCustBusy) return;
      const errBox = document.getElementById('add-cust-error');
      const errTxt = document.getElementById('add-cust-error-text');
      const submitBtn = document.getElementById('add-cust-submit-btn');

      if (!posState.online) {
        if (errBox && errTxt) {
          errTxt.textContent = 'Mất kết nối máy chủ — không thể thêm khách hàng mới.';
          errBox.classList.remove('hidden');
        }
        return;
      }

      const payload = {
        name: document.getElementById('new-cust-name').value.trim(),
        phone: document.getElementById('new-cust-phone').value.trim(),
        email: document.getElementById('new-cust-email').value.trim(),
        address: document.getElementById('new-cust-address').value.trim(),
        tier: 'Thành viên'
      };

      posState.addCustBusy = true;
      if (submitBtn) submitBtn.disabled = true;
      if (errBox) errBox.classList.add('hidden');

      try {
        const res = await apiPost('/api/pos/customers', payload);
        if (!res.ok) {
          if (res.unauthorized) return;
          if (errBox && errTxt) {
            errTxt.textContent = res.error || 'Không thể lưu khách hàng mới.';
            errBox.classList.remove('hidden');
          }
          return;
        }
        const created = res.data.customer;
        await fetchPosState(false);
        if (created && created.id) {
          posState.selectedCustomerId = created.id;
          const draft = getActiveDraft();
          draft.customerId = created.id;
          saveDrafts();
        }
        closeModal('add-customer-modal');
        renderAll();
        showToast(`Đã thêm khách hàng ${created?.name || payload.name} và chọn cho đơn POS.`);
      } finally {
        posState.addCustBusy = false;
        if (submitBtn) submitBtn.disabled = false;
      }
    });

    // Inventory & Transfers tab
    document.getElementById('pos-inv-search')?.addEventListener('input', (e) => {
      posState.invSearch = e.target.value;
      renderInventoryTab();
    });
    document.querySelectorAll('.inv-st-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        posState.invFilterMode = btn.dataset.invSt;
        document.querySelectorAll('.inv-st-btn').forEach((b) => {
          b.classList.toggle('active', b === btn);
        });
        renderInventoryTab();
      });
    });
    document.getElementById('open-transfer-btn')?.addEventListener('click', () => openTransferModal(null));
    document.getElementById('pos-inv-tbody')?.addEventListener('click', (e) => {
      const btn = e.target.closest('.req-transfer-row-btn');
      if (btn) openTransferModal(btn.dataset.sku);
    });
    document.getElementById('transfer-list')?.addEventListener('click', (e) => {
      const btn = e.target.closest('.transfer-act-btn');
      if (!btn || btn.disabled) return;
      handleTransferAction(btn.dataset.tid, btn.dataset.act);
    });
    document.getElementById('tr-product-search')?.addEventListener('input', (e) => {
      posState.transferSearch = e.target.value;
      renderTransferProductPicker();
    });
    document.getElementById('tr-product-picker')?.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tr-pick-sku]');
      if (!btn) return;
      posState.transferSelectedSku = btn.dataset.trPickSku;
      renderTransferProductPicker();
    });
    document.getElementById('transfer-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (posState.transferSubmitBusy) return;
      if (!posState.online) {
        showToast('Mất kết nối máy chủ — không thể gửi yêu cầu điều chuyển.', 'error');
        return;
      }
      const fromBranch = document.getElementById('tr-from').value;
      const sku = document.getElementById('tr-product').value;
      const qty = Math.max(1, parseInt(document.getElementById('tr-qty').value || '1', 10) || 1);
      const note = document.getElementById('tr-note').value.trim();
      const submitBtn = document.getElementById('tr-submit-btn');

      if (!fromBranch || !sku) {
        showToast('Vui lòng chọn đầy đủ chi nhánh gửi và sản phẩm.', 'warning');
        return;
      }

      posState.transferSubmitBusy = true;
      if (submitBtn) submitBtn.disabled = true;

      try {
        if (!posState.transferRequestId) {
          posState.transferRequestId = genRequestId();
        }
        const res = await apiPost('/api/pos/transfers', {
          from: fromBranch,
          sku,
          qty,
          note,
          clientRequestId: posState.transferRequestId
        });
        if (!res.ok) {
          if (!res.unauthorized) {
            showToast(res.error || 'Không thể tạo yêu cầu điều chuyển.', 'error');
          }
          return;
        }
        posState.transferRequestId = '';
        await fetchPosState(false);
        closeModal('transfer-modal');
        showToast(`Đã tạo yêu cầu điều chuyển ${res.data.transfer.id} (Chờ duyệt).`);
      } finally {
        posState.transferSubmitBusy = false;
        if (submitBtn) submitBtn.disabled = false;
      }
    });

    // Shift cash count & print
    document.getElementById('opening-float-input')?.addEventListener('input', (e) => {
      posState.openingFloat = Math.max(0, parseInt(e.target.value || '0', 10) || 0);
      updateShiftReconciliation();
    });
    document.getElementById('denom-container')?.addEventListener('input', (e) => {
      const inp = e.target.closest('.denom-input');
      if (!inp) return;
      const denom = Number(inp.dataset.denom);
      posState.denomCounts[denom] = Math.max(0, parseInt(inp.value || '0', 10) || 0);
      updateShiftReconciliation();
    });
    document.getElementById('print-shift-btn')?.addEventListener('click', printShiftReport);
  }

  // ===========================================================================
  // Init (Service Worker, Cross-Tab Queue Sync, Online/Offline Events)
  // ===========================================================================

  if ('serviceWorker' in navigator && window.location && window.location.protocol.startsWith('http')) {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
  }

  if (OfflineQueue) {
    OfflineQueue.subscribe(async () => {
      if (!posState.signedIn || !posState.currentBranch) return;
      await refreshLocalQueues();
      if (posState.activeTab === 'warranty') renderWarrantyTab();
      const qModal = document.getElementById('offline-queue-modal');
      if (qModal && !qModal.classList.contains('hidden')) {
        renderOfflineQueueModal();
      }
    });
  }

  window.addEventListener('online', () => {
    checkHealthSilent();
  });
  window.addEventListener('offline', () => {
    setOnline(false);
  });

  bindEvents();
  bootstrapAuthSession();
  setInterval(checkHealthSilent, 15000);
})();
