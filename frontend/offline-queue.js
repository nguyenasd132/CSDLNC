// =============================================================================
// TechToYou Shared Offline Queue & Cache (IndexedDB, Zero Dependencies)
// Used by both POS (pos.html) and Admin Warranty tab (index.html).
// Stores pending POS sales (by clientRequestId), warranty photo blobs
// (by SHA-256 content hash), and cached POS branch catalogue/stock.
// Never stores passwords.
// =============================================================================
(function (global) {
  'use strict';

  const DB_NAME = 'techtoyou_offline_store_v1';
  const DB_VERSION = 1;
  const STORE_SALES = 'sales_queue';
  const STORE_PHOTOS = 'warranty_photo_queue';
  const STORE_CACHE = 'pos_cache';
  const CHANNEL_NAME = 'techtoyou_offline_queue_v1';

  let _dbPromise = null;
  let _channel = null;
  const _listeners = new Set();

  try {
    if (typeof BroadcastChannel !== 'undefined') {
      _channel = new BroadcastChannel(CHANNEL_NAME);
      _channel.onmessage = (ev) => {
        _listeners.forEach((fn) => {
          try { fn(ev.data || {}); } catch (_) {}
        });
      };
    }
  } catch (_) {}

  function notifyChange(scope) {
    const msg = { scope: scope || 'all', ts: Date.now() };
    _listeners.forEach((fn) => {
      try { fn(msg); } catch (_) {}
    });
    if (_channel) {
      try { _channel.postMessage(msg); } catch (_) {}
    }
  }

  function subscribe(fn) {
    if (typeof fn === 'function') _listeners.add(fn);
    return () => _listeners.delete(fn);
  }

  function openDb() {
    if (_dbPromise) return _dbPromise;
    _dbPromise = new Promise((resolve, reject) => {
      if (typeof indexedDB === 'undefined') {
        reject(new Error('Trình duyệt không hỗ trợ lưu trữ ngoại tuyến.'));
        return;
      }
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (ev) => {
        const db = ev.target.result;
        if (!db.objectStoreNames.contains(STORE_SALES)) {
          const s = db.createObjectStore(STORE_SALES, { keyPath: 'clientRequestId' });
          s.createIndex('by_branch', 'branch', { unique: false });
          s.createIndex('by_status', 'status', { unique: false });
          s.createIndex('by_created', 'createdAt', { unique: false });
        }
        if (!db.objectStoreNames.contains(STORE_PHOTOS)) {
          const p = db.createObjectStore(STORE_PHOTOS, { keyPath: 'id' });
          p.createIndex('by_branch', 'branch', { unique: false });
          p.createIndex('by_warranty', 'warrantyId', { unique: false });
          p.createIndex('by_status', 'status', { unique: false });
          p.createIndex('by_created', 'createdAt', { unique: false });
        }
        if (!db.objectStoreNames.contains(STORE_CACHE)) {
          db.createObjectStore(STORE_CACHE, { keyPath: 'key' });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => {
        _dbPromise = null;
        reject(req.error || new Error('Không thể mở bộ nhớ lưu trữ trên máy.'));
      };
    });
    return _dbPromise;
  }

  function withStore(storeName, mode, runner) {
    return openDb().then((db) => new Promise((resolve, reject) => {
      const tx = db.transaction(storeName, mode);
      const store = tx.objectStore(storeName);
      let result;
      try {
        result = runner(store, tx);
      } catch (err) {
        reject(err);
        return;
      }
      tx.oncomplete = () => resolve(result && typeof result.result !== 'undefined' ? result.result : result);
      tx.onerror = () => reject(tx.error || new Error('Lỗi lưu dữ liệu trên máy.'));
      tx.onabort = () => reject(tx.error || new Error('Thao tác lưu dữ liệu bị hủy.'));
    }));
  }

  function reqToPromise(req) {
    return new Promise((resolve, reject) => {
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  // ===========================================================================
  // SHA-256 Content Hashing (WebCrypto with pure-JS fallback for HTTP LAN)
  // ===========================================================================

  function sha256FallbackBytes(bytes) {
    const K = new Uint32Array([
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
    ]);
    let h0 = 0x6a09e667, h1 = 0xbb67ae85, h2 = 0x3c6ef372, h3 = 0xa54ff53a;
    let h4 = 0x510e527f, h5 = 0x9b05688c, h6 = 0x1f83d9ab, h7 = 0x5be0cd19;

    const len = bytes.length;
    const bitLenHi = Math.floor((len * 8) / 0x100000000);
    const bitLenLo = (len * 8) >>> 0;
    const paddedLen = ((len + 9 + 63) & ~63);
    const buf = new Uint8Array(paddedLen);
    buf.set(bytes);
    buf[len] = 0x80;
    const dv = new DataView(buf.buffer);
    dv.setUint32(paddedLen - 8, bitLenHi, false);
    dv.setUint32(paddedLen - 4, bitLenLo, false);

    const w = new Uint32Array(64);
    for (let off = 0; off < paddedLen; off += 64) {
      for (let i = 0; i < 16; i++) w[i] = dv.getUint32(off + i * 4, false);
      for (let i = 16; i < 64; i++) {
        const s0 = ((w[i - 15] >>> 7) | (w[i - 15] << 25)) ^ ((w[i - 15] >>> 18) | (w[i - 15] << 14)) ^ (w[i - 15] >>> 3);
        const s1 = ((w[i - 2] >>> 17) | (w[i - 2] << 15)) ^ ((w[i - 2] >>> 19) | (w[i - 2] << 13)) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
      }
      let a = h0, b = h1, c = h2, d = h3, e = h4, f = h5, g = h6, h = h7;
      for (let i = 0; i < 64; i++) {
        const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
        const ch = (e & f) ^ ((~e) & g);
        const t1 = (h + S1 + ch + K[i] + w[i]) >>> 0;
        const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const t2 = (S0 + maj) >>> 0;
        h = g; g = f; f = e; e = (d + t1) >>> 0;
        d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0;
      h4 = (h4 + e) >>> 0; h5 = (h5 + f) >>> 0; h6 = (h6 + g) >>> 0; h7 = (h7 + h) >>> 0;
    }
    return [h0, h1, h2, h3, h4, h5, h6, h7]
      .map((n) => n.toString(16).padStart(8, '0'))
      .join('');
  }

  async function computeSha256Hex(blobOrBuffer) {
    let buffer;
    if (blobOrBuffer instanceof ArrayBuffer) {
      buffer = blobOrBuffer;
    } else if (blobOrBuffer && typeof blobOrBuffer.arrayBuffer === 'function') {
      buffer = await blobOrBuffer.arrayBuffer();
    } else if (ArrayBuffer.isView(blobOrBuffer)) {
      buffer = blobOrBuffer.buffer.slice(blobOrBuffer.byteOffset, blobOrBuffer.byteOffset + blobOrBuffer.byteLength);
    } else {
      throw new Error('Dữ liệu hình ảnh không hợp lệ.');
    }

    if (typeof crypto !== 'undefined' && crypto.subtle && typeof crypto.subtle.digest === 'function') {
      try {
        const digest = await crypto.subtle.digest('SHA-256', buffer);
        return Array.from(new Uint8Array(digest))
          .map((b) => b.toString(16).padStart(2, '0'))
          .join('');
      } catch (_) {}
    }
    return sha256FallbackBytes(new Uint8Array(buffer));
  }

  function compressImageToBlob(file, maxDim = 1080, quality = 0.84) {
    return new Promise((resolve) => {
      if (!file || !(file instanceof Blob)) {
        resolve(null);
        return;
      }
      const mime = String(file.type || '').toLowerCase();
      if (!mime.startsWith('image/')) {
        resolve(null);
        return;
      }
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => {
        try {
          URL.revokeObjectURL(url);
          let w = img.naturalWidth || img.width || maxDim;
          let h = img.naturalHeight || img.height || maxDim;
          if (w > maxDim || h > maxDim) {
            if (w >= h) {
              h = Math.max(1, Math.round((h * maxDim) / w));
              w = maxDim;
            } else {
              w = Math.max(1, Math.round((w * maxDim) / h));
              h = maxDim;
            }
          }
          const canvas = document.createElement('canvas');
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext('2d');
          ctx.drawImage(img, 0, 0, w, h);
          canvas.toBlob((outBlob) => {
            resolve(outBlob || file);
          }, 'image/jpeg', quality);
        } catch (_) {
          resolve(file);
        }
      };
      img.onerror = () => {
        try { URL.revokeObjectURL(url); } catch (_) {}
        resolve(file);
      };
      img.src = url;
    });
  }

  // ===========================================================================
  // Sales Queue (keyed by idempotent clientRequestId)
  // ===========================================================================

  async function enqueueSale(record) {
    if (!record || !record.clientRequestId) {
      throw new Error('Thiếu mã đơn hàng chờ gửi.');
    }
    const now = new Date().toISOString();
    const item = {
      clientRequestId: String(record.clientRequestId),
      branch: String(record.branch || '').trim().toUpperCase(),
      staffId: String(record.staffId || ''),
      staffName: String(record.staffName || ''),
      createdAt: record.createdAt || now,
      createdLabel: record.createdLabel || '',
      payload: record.payload || {},
      estimatedTotal: Math.max(0, Number(record.estimatedTotal) || 0),
      cashGiven: record.cashGiven != null ? Number(record.cashGiven) : null,
      status: record.status || 'pending',
      attempts: Number(record.attempts) || 0,
      lastError: String(record.lastError || ''),
      serverOrderId: String(record.serverOrderId || ''),
      serverTotal: record.serverTotal != null ? Number(record.serverTotal) : null,
      serverSerials: Array.isArray(record.serverSerials) ? record.serverSerials : [],
      hqSynced: record.hqSynced !== undefined ? Boolean(record.hqSynced) : true,
      updatedAt: now
    };
    await withStore(STORE_SALES, 'readwrite', (store) => store.put(item));
    notifyChange('sales');
    return item;
  }

  async function listSales(branch = '', order = 'desc') {
    const db = await openDb();
    const rows = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_SALES, 'readonly');
      const store = tx.objectStore(STORE_SALES);
      const req = branch
        ? store.index('by_branch').getAll(String(branch).trim().toUpperCase())
        : store.getAll();
      reqToPromise(req).then(resolve, reject);
    });
    const list = Array.isArray(rows) ? rows : [];
    list.sort((a, b) => {
      const cmp = String(a.createdAt || '').localeCompare(String(b.createdAt || ''));
      return order === 'asc' ? cmp : -cmp;
    });
    return list;
  }

  async function updateSale(clientRequestId, patch) {
    const db = await openDb();
    const updated = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_SALES, 'readwrite');
      const store = tx.objectStore(STORE_SALES);
      const getReq = store.get(String(clientRequestId));
      getReq.onsuccess = () => {
        const cur = getReq.result;
        if (!cur) {
          resolve(null);
          return;
        }
        const next = { ...cur, ...(patch || {}), updatedAt: new Date().toISOString() };
        store.put(next);
        tx.oncomplete = () => resolve(next);
      };
      getReq.onerror = () => reject(getReq.error);
      tx.onerror = () => reject(tx.error);
    });
    notifyChange('sales');
    return updated;
  }

  async function deleteSale(clientRequestId) {
    await withStore(STORE_SALES, 'readwrite', (store) => store.delete(String(clientRequestId)));
    notifyChange('sales');
  }

  async function clearSyncedSales(branch = '') {
    const items = await listSales(branch, 'asc');
    const syncedIds = items.filter((it) => it.status === 'synced').map((it) => it.clientRequestId);
    if (!syncedIds.length) return 0;
    await withStore(STORE_SALES, 'readwrite', (store) => {
      syncedIds.forEach((id) => store.delete(id));
    });
    notifyChange('sales');
    return syncedIds.length;
  }

  // ===========================================================================
  // Warranty Photo Queue (shared between POS and Admin Warranty tab)
  // Keyed by `${branch}:${warrantyId}:${contentHash}` so retries are safe.
  // ===========================================================================

  async function enqueueWarrantyPhoto(input) {
    const branch = String(input?.branch || '').trim().toUpperCase();
    const warrantyId = String(input?.warrantyId || '').trim();
    const blob = input?.blob;
    if (!branch || !warrantyId || !(blob instanceof Blob)) {
      throw new Error('Thiếu thông tin phiếu bảo hành hoặc tệp ảnh.');
    }

    const contentHash = await computeSha256Hex(blob);
    const id = `${branch}:${warrantyId}:${contentHash}`;
    const now = new Date().toISOString();
    const baseName = String(input.filename || 'anh-bao-hanh.jpg').trim() || 'anh-bao-hanh.jpg';
    const finalFilename = baseName.includes('.') ? baseName : `${baseName}.jpg`;

    const db = await openDb();
    const result = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_PHOTOS, 'readwrite');
      const store = tx.objectStore(STORE_PHOTOS);
      const getReq = store.get(id);
      getReq.onsuccess = () => {
        const existing = getReq.result;
        if (existing && (existing.status === 'pending' || existing.status === 'syncing' || existing.status === 'synced')) {
          resolve({ item: existing, duplicate: true });
          return;
        }
        const record = {
          id,
          contentHash,
          branch,
          warrantyId,
          filename: finalFilename,
          mimeType: blob.type || 'image/jpeg',
          sizeBytes: blob.size || 0,
          caption: String(input.caption || '').trim(),
          tags: Array.isArray(input.tags) ? input.tags : ['bao-hanh'],
          blob,
          origin: input.origin === 'admin' ? 'admin' : 'pos',
          staffId: String(input.staffId || ''),
          status: 'pending',
          attempts: 0,
          lastError: '',
          serverUrl: '',
          hqSynced: true,
          createdAt: existing?.createdAt || now,
          updatedAt: now
        };
        store.put(record);
        tx.oncomplete = () => resolve({ item: record, duplicate: false });
      };
      getReq.onerror = () => reject(getReq.error);
      tx.onerror = () => reject(tx.error);
    });
    notifyChange('photos');
    return result;
  }

  async function listWarrantyPhotos(filter = {}) {
    const branch = String(filter?.branch || '').trim().toUpperCase();
    const warrantyId = String(filter?.warrantyId || '').trim();
    const order = filter?.order === 'asc' ? 'asc' : 'desc';

    const db = await openDb();
    const rows = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_PHOTOS, 'readonly');
      const store = tx.objectStore(STORE_PHOTOS);
      let req;
      if (warrantyId) {
        req = store.index('by_warranty').getAll(warrantyId);
      } else if (branch && branch !== 'ALL') {
        req = store.index('by_branch').getAll(branch);
      } else {
        req = store.getAll();
      }
      reqToPromise(req).then(resolve, reject);
    });
    let list = Array.isArray(rows) ? rows : [];
    if (branch && branch !== 'ALL') {
      list = list.filter((it) => it.branch === branch);
    }
    if (warrantyId) {
      list = list.filter((it) => it.warrantyId === warrantyId);
    }
    list.sort((a, b) => {
      const cmp = String(a.createdAt || '').localeCompare(String(b.createdAt || ''));
      return order === 'asc' ? cmp : -cmp;
    });
    return list;
  }

  async function updateWarrantyPhoto(id, patch) {
    const db = await openDb();
    const updated = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_PHOTOS, 'readwrite');
      const store = tx.objectStore(STORE_PHOTOS);
      const getReq = store.get(String(id));
      getReq.onsuccess = () => {
        const cur = getReq.result;
        if (!cur) {
          resolve(null);
          return;
        }
        const next = { ...cur, ...(patch || {}), updatedAt: new Date().toISOString() };
        store.put(next);
        tx.oncomplete = () => resolve(next);
      };
      getReq.onerror = () => reject(getReq.error);
      tx.onerror = () => reject(tx.error);
    });
    notifyChange('photos');
    return updated;
  }

  async function deleteWarrantyPhoto(id) {
    await withStore(STORE_PHOTOS, 'readwrite', (store) => store.delete(String(id)));
    notifyChange('photos');
  }

  async function clearSyncedWarrantyPhotos(branch = '') {
    const items = await listWarrantyPhotos({ branch, order: 'asc' });
    const syncedIds = items.filter((it) => it.status === 'synced').map((it) => it.id);
    if (!syncedIds.length) return 0;
    await withStore(STORE_PHOTOS, 'readwrite', (store) => {
      syncedIds.forEach((id) => store.delete(id));
    });
    notifyChange('photos');
    return syncedIds.length;
  }

  // ===========================================================================
  // POS Offline Catalogue & Stock Snapshot Cache (No passwords, no tokens)
  // ===========================================================================

  async function savePosSnapshot(branch, snapshot) {
    const b = String(branch || '').trim().toUpperCase();
    if (!b || !snapshot) return;
    const record = {
      key: `pos_state:${b}`,
      branch: b,
      cachedAt: new Date().toISOString(),
      data: {
        branches: Array.isArray(snapshot.branches) ? snapshot.branches : [],
        staff: Array.isArray(snapshot.staff) ? snapshot.staff : [],
        products: Array.isArray(snapshot.products) ? snapshot.products : [],
        inventory: snapshot.inventory && typeof snapshot.inventory === 'object' ? snapshot.inventory : {},
        customers: Array.isArray(snapshot.customers) ? snapshot.customers : [],
        orders: Array.isArray(snapshot.orders) ? snapshot.orders : [],
        webOrders: Array.isArray(snapshot.webOrders) ? snapshot.webOrders : [],
        transfers: Array.isArray(snapshot.transfers) ? snapshot.transfers : [],
        serials: Array.isArray(snapshot.serials) ? snapshot.serials : [],
        warranties: Array.isArray(snapshot.warranties) ? snapshot.warranties : []
      }
    };
    await withStore(STORE_CACHE, 'readwrite', (store) => store.put(record));
  }

  async function loadPosSnapshot(branch) {
    const b = String(branch || '').trim().toUpperCase();
    if (!b) return null;
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_CACHE, 'readonly');
      const req = tx.objectStore(STORE_CACHE).get(`pos_state:${b}`);
      reqToPromise(req).then((rec) => resolve(rec || null), reject);
    });
  }

  global.TechToYouOfflineQueue = {
    openDb,
    subscribe,
    computeSha256Hex,
    compressImageToBlob,
    enqueueSale,
    listSales,
    updateSale,
    deleteSale,
    clearSyncedSales,
    enqueueWarrantyPhoto,
    listWarrantyPhotos,
    updateWarrantyPhoto,
    deleteWarrantyPhoto,
    clearSyncedWarrantyPhotos,
    savePosSnapshot,
    loadPosSnapshot
  };
})(window);
