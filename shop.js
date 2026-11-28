const BRANCHES = [
  { id: 'HCM01', code: 'CN-HCM01', name: 'Quận 1, TP.HCM', address: '128 Nguyễn Thị Minh Khai, Q.1, TP.HCM' },
  { id: 'HCM02', code: 'CN-HCM02', name: 'Thủ Đức, TP.HCM', address: '45 Võ Văn Ngân, TP. Thủ Đức, TP.HCM' },
  { id: 'HN01',  code: 'CN-HN01',  name: 'Cầu Giấy, Hà Nội', address: '215 Xuân Thủy, Cầu Giấy, Hà Nội' },
  { id: 'HN02',  code: 'CN-HN02',  name: 'Hai Bà Trưng, HN', address: '89 Lê Thanh Nghị, Hai Bà Trưng, Hà Nội' },
  { id: 'DN01',  code: 'CN-DN01',  name: 'Hải Châu, Đà Nẵng', address: '162 Hàm Nghi, Hải Châu, Đà Nẵng' }
];

const PRODUCTS = [
  { sku: 'GPU-NV4070S', name: 'ASUS Dual GeForce RTX 4070 SUPER OC 12GB', category: 'GPU / VGA', brand: 'ASUS', image: 'assets/products/GPU-NV4070S.webp', price: 17990000, oldPrice: 19490000, warranty: 36, specs: ['12GB GDDR6X 192-bit', 'Boost Clock 2550 MHz', 'PCIe 4.0 · 2x Axial-tech Fan', 'Nguồn đề xuất 650W'] },
  { sku: 'CPU-AMD7800X3D', name: 'AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz)', category: 'CPU', brand: 'AMD', image: 'assets/products/CPU-AMD7800X3D.webp', price: 10490000, oldPrice: 11500000, warranty: 36, specs: ['8 Nhân / 16 Luồng', '3D V-Cache 96MB L3', 'Socket AM5 · TDP 120W', 'Hỗ trợ RAM DDR5'] },
  { sku: 'CPU-INT14700K', name: 'Intel Core i7-14700K (20C/28T, 5.6GHz)', category: 'CPU', brand: 'Intel', image: 'assets/products/CPU-INT14700K.jpg', price: 10890000, oldPrice: 11890000, warranty: 36, specs: ['20 Nhân (8P+12E) / 28 Luồng', 'Turbo Boost tối đa 5.6GHz', 'Socket LGA 1700', 'Tích hợp UHD Graphics 770'] },
  { sku: 'MB-B650TOMA', name: 'MSI MAG B650 TOMAHAWK WIFI DDR5', category: 'Mainboard', brand: 'MSI', image: 'assets/products/MB-B650TOMA.webp', price: 5490000, oldPrice: 5990000, warranty: 36, specs: ['Form ATX · Socket AM5', '4 khe DDR5 (tối đa 192GB)', 'Wi-Fi 6E + LAN 2.5Gbps', '3 khe M.2 PCIe 4.0'] },
  { sku: 'RAM-COR32D5', name: 'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000', category: 'RAM', brand: 'Corsair', image: 'assets/products/RAM-COR32D5.webp', price: 3290000, oldPrice: 3690000, warranty: 36, specs: ['Dung lượng 32GB (2x16GB)', 'Bus 6000MHz · CL30', 'Hỗ trợ Intel XMP 3.0 & EXPO', 'Tản nhiệt nhôm + LED iCUE'] },
  { sku: 'SSD-SAM990P1T', name: 'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2', category: 'SSD / HDD', brand: 'Samsung', image: 'assets/products/SSD-SAM990P1T.webp', price: 2890000, oldPrice: 3390000, warranty: 60, specs: ['Chuẩn M.2 2280 PCIe 4.0 x4', 'Đọc 7450 MB/s · Ghi 6900 MB/s', 'NAND V-NAND 3-bit MLC', 'Độ bền 600 TBW'] },
  { sku: 'MON-LG27GP850', name: 'LG UltraGear 27GP850-B 27" 2K Nano IPS 180Hz', category: 'Màn hình', brand: 'LG', image: 'assets/products/MON-LG27GP850.jpg', price: 7990000, oldPrice: 9290000, warranty: 24, specs: ['27 inch QHD (2560x1440)', 'Tấm nền Nano IPS 1ms GtG', 'Tần số quét 165Hz (OC 180Hz)', 'DCI-P3 98% · G-Sync Compatible'] },
  { sku: 'LAP-ROG16G', name: 'ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070', category: 'Laptop', brand: 'ASUS', image: 'assets/products/LAP-ROG16G.webp', price: 52990000, oldPrice: 56990000, warranty: 24, specs: ['Intel Core Ultra 9 185H', 'RTX 4070 8GB · 32GB LPDDR5X', '16" 2.5K OLED 240Hz', '1TB NVMe · Trọng lượng 1.85kg'] },
  { sku: 'PSU-RM850E', name: 'Corsair RM850e 850W 80 Plus Gold ATX 3.0', category: 'Nguồn & Case', brand: 'Corsair', image: 'assets/products/PSU-RM850E.webp', price: 3190000, oldPrice: 3590000, warranty: 84, specs: ['Công suất thực 850W', 'Chuẩn 80 Plus Gold · Full Modular', 'Hỗ trợ cáp 12VHPWR PCIe 5.0', 'Quạt 120mm Zero RPM'] }
];

const DEFAULT_INVENTORY = {
  'GPU-NV4070S':    { HCM01: 12, HCM02: 7,  HN01: 9,  HN02: 3, DN01: 4 },
  'CPU-AMD7800X3D': { HCM01: 15, HCM02: 4,  HN01: 11, HN02: 8, DN01: 2 },
  'CPU-INT14700K':  { HCM01: 9,  HCM02: 6,  HN01: 7,  HN02: 5, DN01: 3 },
  'MB-B650TOMA':    { HCM01: 8,  HCM02: 5,  HN01: 4,  HN02: 6, DN01: 1 },
  'RAM-COR32D5':    { HCM01: 22, HCM02: 14, HN01: 18, HN02: 9, DN01: 6 },
  'SSD-SAM990P1T':  { HCM01: 26, HCM02: 11, HN01: 14, HN02: 7, DN01: 5 },
  'MON-LG27GP850':  { HCM01: 7,  HCM02: 3,  HN01: 6,  HN02: 2, DN01: 4 },
  'LAP-ROG16G':     { HCM01: 4,  HCM02: 2,  HN01: 3,  HN02: 1, DN01: 0 },
  'PSU-RM850E':     { HCM01: 14, HCM02: 9,  HN01: 10, HN02: 4, DN01: 5 }
};

const DEFAULT_CUSTOMERS = [
  { id: 'KH-001', name: 'Lê Minh Quân', phone: '0908 412 889', email: 'quan.le@gmail.com', address: '42 Pasteur, Q.1, TP.HCM', tier: 'Vàng' },
  { id: 'KH-002', name: 'Phạm Đức Mạnh', phone: '0912 773 204', email: 'manh.pham@outlook.com', address: '18 Trần Thái Tông, Cầu Giấy, Hà Nội', tier: 'Bạc' },
  { id: 'KH-004', name: 'Hoàng Thảo Vy', phone: '0987 601 334', email: 'thaovy.hoang@gmail.com', address: '65 Bạch Mai, Hai Bà Trưng, Hà Nội', tier: 'Thành viên' }
];

// Đồng bộ dữ liệu đơn hàng Website với trang Quản trị (index.html) qua localStorage
const STORAGE_KEY = 'techcore_web_bridge_v1';
function loadBridge() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (_) {}
  return { inventory: structuredClone(DEFAULT_INVENTORY), customers: structuredClone(DEFAULT_CUSTOMERS), webOrders: [] };
}
function saveBridge(data) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(data)); } catch (_) {}
}

let bridge = loadBridge();
const state = { branch: 'HCM01', category: 'ALL', search: '', sort: 'featured', cart: [] };

const fmtVND = (n) => new Intl.NumberFormat('vi-VN').format(n) + ' đ';
const findProduct = (sku) => PRODUCTS.find(p => p.sku === sku);
const findBranch = (id) => BRANCHES.find(b => b.id === id);
const getStock = (sku, bId) => (bridge.inventory[sku] && bridge.inventory[sku][bId]) || 0;
const totalStock = (sku) => Object.values(bridge.inventory[sku] || {}).reduce((a, b) => a + b, 0);

function hardwareSvg(cat) {
  const icons = {
    'GPU / VGA': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="8.5" cy="12" r="3"/><circle cx="15.5" cy="12" r="3"/><path d="M5 18v2M9 18v2M15 18v2"/></svg>`,
    'CPU': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/></svg>`,
    'Mainboard': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><rect x="7" y="7" width="5" height="5" rx="1"/><path d="M15 7v10M18 7v10M7 16h5"/></svg>`,
    'RAM': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="2" y="7" width="20" height="9" rx="1.5"/><path d="M6 16v2M10 16v2M14 16v2M18 16v2M6 10h2M11 10h2M16 10h2"/></svg>`,
    'SSD / HDD': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h6M7 14h4"/><circle cx="17" cy="12" r="1.5"/></svg>`,
    'Màn hình': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/></svg>`,
    'Laptop': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="11" rx="1.5"/><path d="M2 19h20l-1.5-4h-17z"/></svg>`,
    'Nguồn & Case': `<svg width="48" height="48" style="color:var(--primary)" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="10" cy="12" r="4"/><path d="M16 9h2M16 12h2M16 15h2"/></svg>`
  };
  return icons[cat] || icons['CPU'];
}

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add('hidden'), 2800);
}

function openModal(title, html) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').innerHTML = html;
  document.getElementById('modal-root').classList.remove('hidden');
}

function closeModal() {
  document.getElementById('modal-root').classList.add('hidden');
}

function addToCart(sku, qty = 1) {
  const anyStock = totalStock(sku);
  if (anyStock <= 0) { showToast('Sản phẩm tạm hết hàng trên toàn hệ thống!'); return; }
  const existing = state.cart.find(c => c.sku === sku);
  const nextQty = (existing ? existing.qty : 0) + qty;
  if (nextQty > anyStock) { showToast(`Hệ thống chỉ còn tối đa ${anyStock} sản phẩm!`); return; }
  if (existing) existing.qty = nextQty;
  else state.cart.push({ sku, qty });
  renderCart();
  showToast(`Đã thêm ${findProduct(sku).name} vào giỏ hàng`);
}

function renderCatalog() {
  const b = findBranch(state.branch);
  document.getElementById('hero-branch-label').textContent = `${b.code} · ${b.name.split(',')[0]}`;

  const categories = ['ALL', ...new Set(PRODUCTS.map(p => p.category))];
  document.getElementById('category-tabs').innerHTML = categories.map(c => `
    <button data-cat="${c}" class="btn btn-sm cat-btn ${state.category === c ? 'btn-primary' : 'btn-outline'}">
      ${c === 'ALL' ? 'Tất cả sản phẩm' : c}
    </button>
  `).join('');
  document.querySelectorAll('.cat-btn').forEach(btn => {
    btn.onclick = () => { state.category = btn.dataset.cat; renderCatalog(); };
  });

  const q = state.search.trim().toLowerCase();
  let list = PRODUCTS.filter(p => {
    const matchCat = state.category === 'ALL' || p.category === state.category;
    const matchQ = !q || p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.brand.toLowerCase().includes(q);
    return matchCat && matchQ;
  });
  if (state.sort === 'price-asc') list = [...list].sort((a, b) => a.price - b.price);
  else if (state.sort === 'price-desc') list = [...list].sort((a, b) => b.price - a.price);

  const grid = document.getElementById('product-grid');
  if (list.length === 0) {
    grid.innerHTML = `<div class="card muted text-center" style="grid-column:1/-1;padding:36px;">Không tìm thấy thiết bị phù hợp với "${state.search}".</div>`;
    return;
  }

  grid.innerHTML = list.map(p => {
    const localQty = getStock(p.sku, state.branch);
    const chainQty = totalStock(p.sku);
    const discount = Math.round((1 - p.price / p.oldPrice) * 100);
    const stockBadge = localQty > 0
      ? `<span style="color:var(--success);font-weight:600;font-size:12px;">Còn ${localQty} tại ${b.code}</span>`
      : (chainQty > 0 ? `<span style="color:var(--warning);font-weight:600;font-size:12px;">Hết tại ${b.code} · Còn ${chainQty} toàn chuỗi</span>` : `<span style="color:var(--error);font-weight:600;font-size:12px;">Tạm hết hàng</span>`);

    return `
      <article class="card product-card">
        <div style="display:flex;flex-direction:column;gap:12px;">
          <div class="product-thumb">
            <span class="product-thumb-badge">${p.category}</span>
            <span class="product-thumb-brand mono">${p.brand}</span>
            <img src="${p.image}" alt="${p.name}" class="product-img" loading="lazy" />
          </div>
          <div>
            <h3 class="product-title">${p.name}</h3>
            <div class="muted" style="margin-top:4px;">${p.specs.slice(0, 2).join(' · ')}</div>
          </div>
        </div>
        <div class="product-card-footer">
          <div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;">
            <div>
              <div class="product-price">${fmtVND(p.price)}</div>
              <div class="product-old-price">${fmtVND(p.oldPrice)}</div>
            </div>
            <span class="badge badge-error">-${discount}%</span>
          </div>
          ${stockBadge}
          <div style="display:flex;gap:8px;">
            <button data-detail="${p.sku}" type="button" class="btn btn-outline btn-sm detail-btn" style="flex:1;">Xem cấu hình</button>
            <button data-add="${p.sku}" type="button" ${chainQty === 0 ? 'disabled' : ''} class="btn btn-primary btn-sm add-btn" style="flex:1;">+ Thêm giỏ</button>
          </div>
        </div>
      </article>
    `;
  }).join('');

  grid.querySelectorAll('.detail-btn').forEach(btn => btn.onclick = () => openProductModal(btn.dataset.detail));
  grid.querySelectorAll('.add-btn').forEach(btn => btn.onclick = () => addToCart(btn.dataset.add, 1));
}

function openProductModal(sku) {
  const p = findProduct(sku);
  if (!p) return;
  openModal(p.name, `
    <div style="display:flex;gap:16px;align-items:center;flex-wrap:wrap;">
      <div style="width:120px;height:100px;background:#fff;border:1px solid var(--border);border-radius:8px;padding:8px;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
        <img src="${p.image}" alt="${p.name}" style="max-width:100%;max-height:100%;object-fit:contain;" />
      </div>
      <div style="flex:1;min-width:180px;display:flex;flex-direction:column;gap:6px;">
        <span class="mono muted">SKU: ${p.sku} · ${p.brand} · BH ${p.warranty} tháng</span>
        <span class="product-price" style="font-size:20px;">${fmtVND(p.price)}</span>
      </div>
    </div>
    <div style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--bg);">
      <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Thông số kỹ thuật</div>
      <ul style="margin:0;padding-left:18px;font-size:12.5px;color:var(--text-muted);">
        ${p.specs.map(s => `<li>${s}</li>`).join('')}
      </ul>
    </div>
    <div class="fw-600" style="font-size:13px;">Tồn kho thực tế tại 5 chi nhánh</div>
    <div class="list-divide">
      ${BRANCHES.map(b => {
        const qty = getStock(sku, b.id);
        return `<div><span><strong>${b.code}</strong> · ${b.name}</span><span class="tabular" style="font-weight:600;color:${qty>0?'var(--success)':'var(--text-muted)'};">${qty > 0 ? `Còn ${qty} SP` : 'Hết hàng'}</span></div>`;
      }).join('')}
    </div>
    <div class="modal-actions">
      <button type="button" class="btn btn-outline" onclick="closeModal()">Đóng</button>
      <button id="modal-buy-now" type="button" class="btn btn-primary">Thêm vào giỏ hàng</button>
    </div>
  `);
  document.getElementById('modal-buy-now').onclick = () => { addToCart(sku, 1); closeModal(); toggleCart(true); };
}

function renderCart() {
  const count = state.cart.reduce((s, c) => s + c.qty, 0);
  document.getElementById('cart-count').textContent = count;
  const b = findBranch(state.branch);
  document.getElementById('cart-branch-hint').textContent = `Ưu tiên xuất kho: ${b.code} · ${b.name}`;

  const itemsEl = document.getElementById('cart-items');
  const footerEl = document.getElementById('cart-footer');
  if (state.cart.length === 0) {
    itemsEl.innerHTML = `<div class="muted text-center" style="padding:40px 0;">Giỏ hàng đang trống.</div>`;
    footerEl.innerHTML = `<button type="button" id="empty-close-cart" class="btn btn-outline full-width">Tiếp tục mua sắm</button>`;
    document.getElementById('empty-close-cart').onclick = () => toggleCart(false);
    return;
  }

  const subtotal = state.cart.reduce((s, c) => s + findProduct(c.sku).price * c.qty, 0);
  const shipping = subtotal >= 5000000 ? 0 : 35000;

  itemsEl.innerHTML = state.cart.map(c => {
    const p = findProduct(c.sku);
    return `
      <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--bg);display:flex;flex-direction:column;gap:8px;">
        <div style="display:flex;justify-content:space-between;gap:8px;">
          <div class="fw-600" style="font-size:12.5px;">${p.name}</div>
          <button data-remove="${c.sku}" class="link-btn cart-rm" style="color:var(--error);">Xóa</button>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div style="display:flex;align-items:center;gap:6px;">
            <button data-dec="${c.sku}" class="btn btn-outline btn-sm cart-dec">-</button>
            <span class="fw-600 tabular" style="min-width:20px;text-align:center;">${c.qty}</span>
            <button data-inc="${c.sku}" class="btn btn-outline btn-sm cart-inc">+</button>
          </div>
          <span class="fw-600 tabular">${fmtVND(p.price * c.qty)}</span>
        </div>
      </div>
    `;
  }).join('');

  itemsEl.querySelectorAll('.cart-rm').forEach(btn => btn.onclick = () => { state.cart = state.cart.filter(x => x.sku !== btn.dataset.remove); renderCart(); });
  itemsEl.querySelectorAll('.cart-dec').forEach(btn => btn.onclick = () => {
    const it = state.cart.find(x => x.sku === btn.dataset.dec);
    if (it.qty > 1) it.qty--; else state.cart = state.cart.filter(x => x.sku !== it.sku);
    renderCart();
  });
  itemsEl.querySelectorAll('.cart-inc').forEach(btn => btn.onclick = () => addToCart(btn.dataset.inc, 1));

  footerEl.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:6px;font-size:12.5px;">
      <div style="display:flex;justify-content:space-between;"><span class="muted">Tạm tính</span><span class="tabular">${fmtVND(subtotal)}</span></div>
      <div style="display:flex;justify-content:space-between;"><span class="muted">Phí giao hàng</span><span class="tabular">${shipping === 0 ? 'Miễn phí' : fmtVND(shipping)}</span></div>
      <div style="display:flex;justify-content:space-between;padding-top:6px;border-top:1px solid var(--border);font-size:14px;" class="fw-600">
        <span>Tổng cộng</span><span style="color:var(--primary);" class="tabular">${fmtVND(subtotal + shipping)}</span>
      </div>
    </div>
    <button id="checkout-btn" type="button" class="btn btn-primary full-width">Tiến hành đặt hàng (${count} SP)</button>
  `;
  document.getElementById('checkout-btn').onclick = () => { toggleCart(false); openCheckoutModal(); };
}

function openCheckoutModal() {
  const subtotal = state.cart.reduce((s, c) => s + findProduct(c.sku).price * c.qty, 0);
  const shipping = subtotal >= 5000000 ? 0 : 35000;
  const total = subtotal + shipping;

  openModal('Đặt hàng trực tuyến (Kênh Website)', `
    <form id="checkout-form" style="display:flex;flex-direction:column;gap:12px;">
      <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-subtle);display:flex;flex-direction:column;gap:10px;">
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;">
          <div style="display:flex;align-items:center;gap:8px;">
            <span class="fw-600" style="font-size:13px;">Thông tin người nhận</span>
            <span id="co-cust-badge" class="badge badge-neutral">Khách mới (mặc định)</span>
          </div>
          <div style="display:flex;gap:6px;align-items:center;">
            <input id="co-find-input" type="text" class="text-input" style="max-width:170px;padding:6px 8px;font-size:12px;" placeholder="SĐT khách cũ (VD: 0908)..." />
            <button id="co-find-btn" type="button" class="btn btn-outline btn-sm">Tìm khách hàng</button>
          </div>
        </div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Họ tên *</label><input id="co-name" name="name" required placeholder="Nguyễn Văn A" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Số điện thoại *</label><input id="co-phone" name="phone" required placeholder="09xx xxx xxx" class="text-input" /></div>
        </div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Email nhận hóa đơn</label><input id="co-email" name="email" type="email" placeholder="email@domain.com" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Hình thức nhận</label><select name="delivery" class="select-input"><option value="Giao tận nơi">Giao hàng tận nơi</option><option value="Nhận tại showroom">Nhận tại showroom</option></select></div>
        </div>
        <div class="field-group"><label class="field-label">Địa chỉ giao hàng *</label><input id="co-address" name="address" required placeholder="Số nhà, đường, phường/xã, quận/huyện, tỉnh/TP..." class="text-input" /></div>
      </div>

      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh xử lý đơn</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${b.id===state.branch?'selected':''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Thanh toán</label><select name="payment" class="select-input"><option>Thanh toán khi nhận hàng (COD)</option><option>Chuyển khoản VietQR</option><option>Thẻ / Trả góp 0%</option></select></div>
      </div>

      <div style="padding:10px 12px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;">
        <span class="muted">Tổng thanh toán (${state.cart.reduce((s,c)=>s+c.qty,0)} SP)</span>
        <span class="product-price">${fmtVND(total)}</span>
      </div>

      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Quay lại</button>
        <button type="submit" class="btn btn-primary">Xác nhận đặt hàng</button>
      </div>
    </form>
  `);

  let pickedCustId = null;
  document.getElementById('co-find-btn').onclick = () => {
    const q = document.getElementById('co-find-input').value.trim().toLowerCase().replace(/\s+/g, '');
    const found = bridge.customers.find(c => c.phone.replace(/\s+/g, '').includes(q) || c.name.toLowerCase().includes(q) || c.id.toLowerCase() === q);
    if (!found) { showToast('Không tìm thấy SĐT trong hệ thống — bạn có thể nhập mới.'); return; }
    pickedCustId = found.id;
    document.getElementById('co-name').value = found.name;
    document.getElementById('co-phone').value = found.phone;
    document.getElementById('co-email').value = found.email || '';
    document.getElementById('co-address').value = found.address || '';
    const b = document.getElementById('co-cust-badge');
    b.textContent = `Khách cũ · ${found.id}`;
    b.className = 'badge badge-success';
  };

  document.getElementById('checkout-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const branchId = fd.get('branch');
    const name = fd.get('name').trim();
    const phone = fd.get('phone').trim();
    const email = fd.get('email').trim() || '-';
    const address = `${fd.get('delivery')}: ${fd.get('address').trim()}`;

    if (!pickedCustId) {
      const ex = bridge.customers.find(c => c.phone.replace(/\s+/g, '') === phone.replace(/\s+/g, ''));
      if (ex) pickedCustId = ex.id;
      else {
        pickedCustId = 'KH-' + String(bridge.customers.length + 10);
        bridge.customers.unshift({ id: pickedCustId, name, phone, email, address: fd.get('address').trim(), tier: 'Thành viên' });
      }
    }

    const items = state.cart.map(c => {
      const p = findProduct(c.sku);
      if (getStock(c.sku, branchId) >= c.qty) bridge.inventory[c.sku][branchId] -= c.qty;
      else {
        const fb = BRANCHES.find(b => getStock(c.sku, b.id) >= c.qty);
        if (fb) bridge.inventory[c.sku][fb.id] -= c.qty;
      }
      return { sku: c.sku, name: p.name, qty: c.qty, price: p.price };
    });

    const orderId = 'DH-WEB-' + Math.floor(100 + Math.random() * 900);
    bridge.webOrders.unshift({
      id: orderId, channel: 'Website', branch: branchId, customerId: pickedCustId,
      customerName: name, phone, address, paymentMethod: fd.get('payment'),
      date: 'Vừa xong', status: 'Chờ xác nhận', total, items
    });
    saveBridge(bridge);
    state.cart = [];
    renderCart();
    renderCatalog();
    openModal('Đặt hàng thành công!', `
      <div class="badge badge-success" style="padding:10px 12px;width:100%;justify-content:flex-start;">
        Đơn hàng ${orderId} đã gửi sang hệ thống TechCore ERP (Trạng thái: Chờ xác nhận).
      </div>
      <div class="muted">Bạn có thể mở <a href="index.html" class="link-btn">Trang quản trị ERP</a> → tab <strong>Đơn hàng &amp; POS</strong> để xem đơn vừa đặt và bấm duyệt xuất Serial!</div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Tiếp tục mua</button>
        <a href="index.html" class="btn btn-primary" style="text-decoration:none;">Sang trang Quản trị ERP</a>
      </div>
    `);
  };
}

function openTrackModal() {
  bridge = loadBridge();
  openModal('Tra cứu đơn hàng Website', `
    <div style="display:flex;gap:8px;">
      <input id="track-input" type="text" class="text-input" placeholder="Nhập mã đơn (DH-WEB-...) hoặc SĐT..." />
      <button id="track-search-btn" type="button" class="btn btn-primary">Tra cứu</button>
    </div>
    <div id="track-results" style="display:flex;flex-direction:column;gap:8px;"></div>
  `);
  const run = () => {
    const q = document.getElementById('track-input').value.trim().toLowerCase().replace(/\s+/g, '');
    const list = bridge.webOrders.filter(o => !q || o.id.toLowerCase().includes(q) || o.phone.replace(/\s+/g, '').includes(q));
    document.getElementById('track-results').innerHTML = list.length === 0
      ? `<div class="muted text-center" style="padding:16px;">Chưa có đơn hàng Website nào khớp từ khóa.</div>`
      : list.map(o => `
        <div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--bg);">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
            <span class="mono fw-600">${o.id}</span>
            <span class="badge ${o.status==='Hoàn thành'?'badge-success':'badge-warning'}">${o.status}</span>
          </div>
          <div class="muted">${o.customerName} (${o.phone}) · ${o.address}</div>
          <div style="display:flex;justify-content:space-between;margin-top:6px;">
            <span style="font-size:12px;">${o.items.map(i=>`${i.name} x${i.qty}`).join(', ')}</span>
            <span class="fw-600 tabular">${fmtVND(o.total)}</span>
          </div>
        </div>
      `).join('');
  };
  document.getElementById('track-search-btn').onclick = run;
  run();
}

function toggleCart(open) {
  document.getElementById('cart-drawer').classList.toggle('open', open);
  document.getElementById('cart-backdrop').classList.toggle('hidden', !open);
}

document.getElementById('shop-search').oninput = (e) => { state.search = e.target.value; renderCatalog(); };
document.getElementById('shop-branch').onchange = (e) => { state.branch = e.target.value; renderCatalog(); renderCart(); };
document.getElementById('shop-sort').onchange = (e) => { state.sort = e.target.value; renderCatalog(); };
document.getElementById('hero-build-btn').onclick = () => { state.category = 'CPU'; renderCatalog(); document.getElementById('catalog').scrollIntoView({ behavior: 'smooth' }); };
document.getElementById('open-cart-btn').onclick = () => toggleCart(true);
document.getElementById('close-cart-btn').onclick = () => toggleCart(false);
document.getElementById('cart-backdrop').onclick = () => toggleCart(false);
document.getElementById('open-track-btn').onclick = openTrackModal;
document.getElementById('modal-close').onclick = closeModal;
document.getElementById('modal-root').onclick = (e) => { if (e.target.id === 'modal-root') closeModal(); };
document.getElementById('theme-toggle-btn').onclick = () => {
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  document.documentElement.setAttribute('data-theme', isDark ? 'light' : 'dark');
};

renderCatalog();
renderCart();
