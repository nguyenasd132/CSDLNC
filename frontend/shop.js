// =============================================================================
// TechToYou Storefront Home (shop.html)
// =============================================================================

(function () {
  const QUICK_CATEGORIES = [
    { label: 'Laptop', icon: 'laptop_mac', cat: 'Laptop', href: '#laptop-gaming' },
    { label: 'PC Gaming', icon: 'computer', cat: 'PC Gaming', href: '#pc-gaming' },
    { label: 'Màn hình', icon: 'monitor', cat: 'Màn hình' },
    { label: 'Mainboard', icon: 'developer_board', cat: 'Mainboard' },
    { label: 'CPU', icon: 'memory', cat: 'CPU' },
    { label: 'VGA', icon: 'videogame_asset', cat: 'VGA' },
    { label: 'RAM', icon: 'sd_card', cat: 'RAM' },
    { label: 'Ổ cứng SSD', icon: 'hard_drive', cat: 'SSD' },
    { label: 'Chuột', icon: 'mouse', cat: 'ALL' },
    { label: 'Bàn phím', icon: 'keyboard', cat: 'ALL' },
    { label: 'Tai nghe', icon: 'headphones', cat: 'ALL' },
    { label: 'Case PC', icon: 'dns', cat: 'PC Gaming' },
    { label: 'Tản nhiệt', icon: 'mode_fan', cat: 'ALL' },
    { label: 'Nguồn PSU', icon: 'bolt', cat: 'Nguồn PSU' }
  ];

  const viewState = {
    pcFilter: 'all',
    laptopBrand: 'ALL',
    catalogCat: 'ALL',
    search: '',
    sort: 'featured'
  };

  // Read URL params if redirected from another page search
  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.get('q')) {
    viewState.search = urlParams.get('q');
    const searchInput = document.getElementById('header-search-input');
    if (searchInput) searchInput.value = viewState.search;
  }
  if (urlParams.get('cat')) {
    viewState.catalogCat = urlParams.get('cat');
    const searchCat = document.getElementById('header-search-cat');
    if (searchCat) searchCat.value = viewState.catalogCat;
  }

  function discountPct(p) {
    if (!p.oldPrice || p.oldPrice <= p.price) return 0;
    return Math.round((1 - p.price / p.oldPrice) * 100);
  }

  function renderQuickCategories() {
    const grid = document.getElementById('quick-cat-grid');
    if (!grid) return;
    grid.innerHTML = QUICK_CATEGORIES.map(c => `
      <button type="button" class="quick-cat-item" data-cat="${c.cat}" data-href="${c.href || '#catalog'}">
        <div class="quick-cat-icon">
          <span class="material-symbols-outlined" aria-hidden="true">${c.icon}</span>
        </div>
        <span class="quick-cat-label">${c.label}</span>
      </button>
    `).join('');

    grid.querySelectorAll('.quick-cat-item').forEach(btn => {
      btn.onclick = () => {
        const cat = btn.dataset.cat;
        const href = btn.dataset.href;
        if (href && href !== '#catalog') {
          document.querySelector(href)?.scrollIntoView({ behavior: 'smooth' });
        } else {
          viewState.catalogCat = cat;
          renderCatalogSection();
          document.getElementById('catalog')?.scrollIntoView({ behavior: 'smooth' });
        }
      };
    });
  }

  function renderFlashSale() {
    const grid = document.getElementById('flash-sale-grid');
    if (!grid) return;
    const flashItems = getAllProducts().filter(p => p.flashSale).slice(0, 5);
    grid.innerHTML = flashItems.map(p => {
      const disc = discountPct(p);
      const rem = p.flashRemaining || Math.max(1, getStock(p.sku, bridge.branch));
      const isUrgent = rem <= 1;
      return `
        <article class="product-card">
          <div style="display:flex;flex-direction:column;gap:10px;">
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-thumb-link">
              <img src="${p.image}" alt="${p.name}" loading="lazy" />
            </a>
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-card-title">${p.name}</a>
          </div>
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div>
              ${p.oldPrice ? `<div class="price-old">${fmtVND(p.oldPrice)}</div>` : ''}
              <div class="price-row">
                <span class="price-now">${fmtVND(p.price)}</span>
                ${disc > 0 ? `<span class="badge badge-sq badge-crimson">-${disc}%</span>` : ''}
              </div>
            </div>
            <div class="stock-pill-bar ${isUrgent ? 'urgent' : ''}">Còn lại: ${rem}</div>
          </div>
        </article>
      `;
    }).join('');
  }

  function renderPCShowcase() {
    const grid = document.getElementById('pc-grid');
    if (!grid) return;
    const pcs = getAllProducts().filter(p =>
      p.section === 'pc' && (viewState.pcFilter === 'all' || p.pcCat === viewState.pcFilter)
    );
    const chipIcons = ['memory', 'videogame_asset', 'sd_card', 'hard_drive'];

    grid.innerHTML = pcs.map(p => {
      const disc = discountPct(p);
      const localStock = getStock(p.sku, bridge.branch);
      const chainStock = totalStock(p.sku);
      const stockLabel = localStock > 0 ? `Còn ${localStock} tại ${findBranch(bridge.branch).code}` : (chainStock > 0 ? `Còn ${chainStock} toàn chuỗi` : 'Hết hàng');
      const chips = (p.chipSpecs || []).slice(0, 4);

      return `
        <article class="product-card">
          <div style="display:flex;flex-direction:column;gap:10px;">
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-thumb-link">
              <img src="${p.image}" alt="${p.name}" loading="lazy" />
            </a>
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-card-title">${p.name}</a>
            <div class="spec-chip-grid">
              ${chips.map((c, idx) => `
                <span class="spec-chip"><span class="material-symbols-outlined" aria-hidden="true">${chipIcons[idx] || 'check'}</span>${c}</span>
              `).join('')}
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div>
              <div class="price-row">
                ${p.oldPrice ? `<span class="price-old">${fmtVND(p.oldPrice)}</span>` : ''}
                ${disc > 0 ? `<span class="badge badge-sq badge-crimson">-${disc}%</span>` : ''}
              </div>
              <div class="price-now">${fmtVND(p.price)}</div>
            </div>
            <footer class="product-card-actions">
              <button type="button" data-add="${p.sku}" class="btn btn-navy btn-sm add-cart-btn">
                <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_shopping_cart</span>
                <span>Thêm vào giỏ</span>
              </button>
              <span style="font-size:11.5px;font-weight:600;color:${localStock > 0 ? 'var(--success)' : 'var(--warning)'};">${localStock > 0 ? 'Còn hàng' : stockLabel}</span>
            </footer>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.add-cart-btn').forEach(btn => {
      btn.onclick = () => addItemToCart(btn.dataset.add, 1);
    });
  }

  function renderLaptopShowcase() {
    const grid = document.getElementById('laptop-grid');
    if (!grid) return;
    const laptops = getAllProducts().filter(p =>
      p.section === 'laptop' && (viewState.laptopBrand === 'ALL' || p.brand === viewState.laptopBrand)
    );

    grid.innerHTML = laptops.map(p => {
      const localStock = getStock(p.sku, bridge.branch);
      const summary = (p.specs || []).slice(0, 3).map(s => s.val.split('(')[0].trim()).join(' • ');
      return `
        <article class="product-card">
          <div style="display:flex;flex-direction:column;gap:10px;">
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-thumb-link">
              <img src="${p.image}" alt="${p.name}" loading="lazy" />
            </a>
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-card-title">${p.name}</a>
            <div class="muted" style="line-height:1.4;">${summary}</div>
          </div>
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div class="price-row">
              <span class="price-now">${fmtVND(p.price)}</span>
              ${p.oldPrice ? `<span class="price-old">${fmtVND(p.oldPrice)}</span>` : ''}
            </div>
            <footer class="product-card-actions">
              <button type="button" data-add="${p.sku}" class="btn btn-navy btn-sm add-cart-btn">
                <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_shopping_cart</span>
                <span>Thêm vào giỏ</span>
              </button>
              <span style="font-size:11.5px;font-weight:600;color:${localStock > 0 ? 'var(--success)' : 'var(--warning)'};">${localStock > 0 ? 'Còn hàng' : 'Đặt hàng'}</span>
            </footer>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.add-cart-btn').forEach(btn => {
      btn.onclick = () => addItemToCart(btn.dataset.add, 1);
    });
  }

  function renderCatalogSection() {
    const all = getAllProducts();
    const categories = ['ALL', ...new Set(all.map(p => p.category))];
    const branchObj = findBranch(bridge.branch);

    const branchPill = document.getElementById('catalog-branch-pill');
    if (branchPill) branchPill.textContent = `Tồn kho: ${branchObj.code} · ${branchObj.name}`;

    const catWrap = document.getElementById('catalog-category-tabs');
    if (catWrap) {
      catWrap.innerHTML = categories.map(c => `
        <button type="button" data-cat="${c}" class="filter-pill catalog-cat-btn ${viewState.catalogCat === c ? 'active' : ''}">
          ${c === 'ALL' ? 'Tất cả sản phẩm' : c}
        </button>
      `).join('');
      catWrap.querySelectorAll('.catalog-cat-btn').forEach(btn => {
        btn.onclick = () => { viewState.catalogCat = btn.dataset.cat; renderCatalogSection(); };
      });
    }

    const q = viewState.search.trim().toLowerCase();
    let list = all.filter(p => {
      const matchCat = viewState.catalogCat === 'ALL' || p.category === viewState.catalogCat;
      const matchQ = !q || p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.brand.toLowerCase().includes(q) || p.category.toLowerCase().includes(q);
      return matchCat && matchQ;
    });

    if (viewState.sort === 'price-asc') list = [...list].sort((a, b) => a.price - b.price);
    else if (viewState.sort === 'price-desc') list = [...list].sort((a, b) => b.price - a.price);

    const grid = document.getElementById('catalog-grid');
    if (!grid) return;

    if (list.length === 0) {
      grid.innerHTML = `<div class="muted text-center" style="grid-column:1/-1;padding:36px;">Không tìm thấy sản phẩm phù hợp với từ khóa "${viewState.search}".</div>`;
      return;
    }

    grid.innerHTML = list.map(p => {
      const localQty = getStock(p.sku, bridge.branch);
      const chainQty = totalStock(p.sku);
      const disc = discountPct(p);
      const stockHtml = localQty > 0
        ? `<span style="color:var(--success);font-weight:600;font-size:11.5px;">Còn ${localQty} tại ${branchObj.code}</span>`
        : (chainQty > 0 ? `<span style="color:var(--warning);font-weight:600;font-size:11.5px;">Còn ${chainQty} toàn chuỗi</span>` : `<span style="color:var(--error);font-weight:600;font-size:11.5px;">Tạm hết hàng</span>`);

      return `
        <article class="product-card">
          <div style="display:flex;flex-direction:column;gap:10px;">
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-thumb-link">
              <img src="${p.image}" alt="${p.name}" loading="lazy" />
            </a>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span class="badge badge-sq badge-neutral">${p.category}</span>
              <span class="mono muted">${p.brand}</span>
            </div>
            <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="product-card-title">${p.name}</a>
          </div>
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div>
              <div class="price-row">
                <span class="price-now">${fmtVND(p.price)}</span>
                ${disc > 0 ? `<span class="badge badge-sq badge-crimson">-${disc}%</span>` : ''}
              </div>
              ${p.oldPrice ? `<div class="price-old">${fmtVND(p.oldPrice)}</div>` : ''}
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;">
              ${stockHtml}
              <span class="muted">BH ${p.warranty}T</span>
            </div>
            <footer class="product-card-actions">
              <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="btn btn-outline btn-sm" style="flex:1;">Chi tiết</a>
              <button type="button" data-add="${p.sku}" class="btn btn-primary btn-sm add-cart-btn" style="flex:1;">+ Giỏ hàng</button>
            </footer>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.add-cart-btn').forEach(btn => {
      btn.onclick = () => addItemToCart(btn.dataset.add, 1);
    });
  }

  // Bind section filter pills
  document.querySelectorAll('.pc-filter-btn').forEach(btn => {
    btn.onclick = () => {
      viewState.pcFilter = btn.dataset.filter;
      document.querySelectorAll('.pc-filter-btn').forEach(b => b.classList.toggle('active', b === btn));
      renderPCShowcase();
    };
  });

  document.querySelectorAll('.laptop-filter-btn').forEach(btn => {
    btn.onclick = () => {
      viewState.laptopBrand = btn.dataset.brand;
      document.querySelectorAll('.laptop-filter-btn').forEach(b => b.classList.toggle('active', b === btn));
      renderLaptopShowcase();
    };
  });

  document.querySelectorAll('.quick-cat-trigger').forEach(el => {
    el.onclick = () => {
      viewState.catalogCat = el.dataset.quickCat || 'ALL';
      renderCatalogSection();
    };
  });

  const searchForm = document.getElementById('header-search-form');
  const searchInput = document.getElementById('header-search-input');
  const searchCat = document.getElementById('header-search-cat');
  if (searchForm) {
    searchForm.onsubmit = (e) => {
      e.preventDefault();
      viewState.search = searchInput ? searchInput.value : '';
      viewState.catalogCat = searchCat ? searchCat.value : 'ALL';
      document.getElementById('search-dropdown')?.classList.add('hidden');
      renderCatalogSection();
      document.getElementById('catalog')?.scrollIntoView({ behavior: 'smooth' });
    };
  }

  const sortSel = document.getElementById('catalog-sort');
  if (sortSel) {
    sortSel.onchange = (e) => {
      viewState.sort = e.target.value;
      renderCatalogSection();
    };
  }

  // Flash Sale Countdown
  let totalSeconds = 8 * 3600 + 43 * 60 + 49;
  const hEl = document.getElementById('cd-hours');
  const mEl = document.getElementById('cd-mins');
  const sEl = document.getElementById('cd-secs');
  setInterval(() => {
    if (totalSeconds > 0) totalSeconds -= 1;
    const h = Math.floor(totalSeconds / 3600);
    const m = Math.floor((totalSeconds % 3600) / 60);
    const s = totalSeconds % 60;
    if (hEl) hEl.textContent = String(h).padStart(2, '0');
    if (mEl) mEl.textContent = String(m).padStart(2, '0');
    if (sEl) sEl.textContent = String(s).padStart(2, '0');
  }, 1000);

  initStoreShell({
    handleSearchLocally: true,
    onSearchChange: (q, cat) => {
      viewState.search = q || '';
      viewState.catalogCat = cat || 'ALL';
      renderCatalogSection();
    },
    onBranchChange: () => {
      renderFlashSale();
      renderPCShowcase();
      renderLaptopShowcase();
      renderCatalogSection();
    },
    onHydrated: () => {
      renderFlashSale();
      renderPCShowcase();
      renderLaptopShowcase();
      renderCatalogSection();
    }
  });

  renderQuickCategories();
  renderFlashSale();
  renderPCShowcase();
  renderLaptopShowcase();
  renderCatalogSection();
})();
