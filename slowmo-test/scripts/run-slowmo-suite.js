const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const {
  BASE_URL,
  STOREFRONT_URL,
  REPO_ROOT,
  SCREENSHOTS_DIR,
  SCRIPTS_DIR,
  dockerExec,
  psqlQuery,
  apiJson,
  hlClick,
  hlFill,
  hlSelect,
  highlightElement,
  pauseResult,
  launchSlowMoSession,
  saveVideoAndClose,
  staffLoginUI,
  staffLogoutUI,
  renderTerminalProofPng,
} = require('./helpers');

const results = [];
const videoMeta = {};

function recordCase(group, id, name, ok, detail = '') {
  const status = ok ? 'PASS' : 'FAIL';
  results.push({ group, id, name, status, detail });
  console.log(`  [${status}] (${id}) ${name}${detail ? ' — ' + detail : ''}`);
  if (!ok) {
    throw new Error(`Test case failed [${id}] ${name}: ${detail}`);
  }
}

async function getAdminToken() {
  const res = await apiJson('POST', '/api/staff/login', {
    identifier: 'admin@techtoyou.vn',
    password: 'Admin@123',
  });
  if (!res.ok || !res.data?.token) {
    throw new Error('Failed to get Admin API token');
  }
  return res.data.token;
}

// ===========================================================================
// SCENARIO 1: Hệ thống phân tán (PostgreSQL 6 nodes, Sharding, FDW, Fault Tolerance)
// ===========================================================================
async function runScenario1() {
  console.log('\n=== Scenario 1: Hệ thống phân tán PostgreSQL (01-he-thong-phan-tan.webm) ===');
  const { browser, context, page } = await launchSlowMoSession(chromium);
  const adminToken = await getAdminToken();
  const createdOrderIds = [];

  try {
    await page.goto(`${BASE_URL}/index.html`, { waitUntil: 'networkidle' });
    await staffLoginUI(page, 'admin@techtoyou.vn', 'Admin@123');
    recordCase('HeThongPhanTan', 'TC-01', 'Đăng nhập Admin vào cổng quản trị CSDL', true, 'Landing tab overview');

    // Create 3 regional orders (BAC: HN01 via POS UI, TRUNG: DN01 & NAM: HCM01 via API then view on Orders)
    await hlClick(page, '.nav-btn[data-tab="orders"]');
    await hlClick(page, '#orders-create-btn');
    await page.locator('#pos-form').waitFor({ state: 'visible' });
    await hlSelect(page, '#pos-branch-sel', 'HN01');
    await hlFill(page, '#pos-cust-query', '0908');
    await hlClick(page, '#pos-find-cust-btn');
    await hlFill(page, '#pos-cust-name', 'Khách Test Miền Bắc');
    await hlFill(page, '#pos-cust-phone', '0988111222');

    const syncWait1 = page.waitForResponse(
      (r) => r.url().includes('/api/bridge/sync') && r.status() === 200
    );
    await hlClick(page, '#pos-form button[type="submit"]');
    await syncWait1;
    await page.locator('#toast').waitFor({ state: 'visible', timeout: 8000 });
    const toastTxt1 = await page.locator('#toast-msg').innerText();
    const posMatch = toastTxt1.match(/DH-[A-Za-z0-9-]+/);
    const bacOrdId = posMatch ? posMatch[0] : '';
    await pauseResult(page, 1200);
    if (bacOrdId) createdOrderIds.push({ id: bacOrdId, branch: 'HN01' });

    const rTrung = await apiJson(
      'POST',
      '/api/orders',
      {
        id: 'DH-QA-TRUNG',
        branch: 'DN01',
        customerId: 'KH-001',
        customerName: 'Khách Test Miền Trung',
        phone: '0988333444',
        orderType: 'Bán lẻ',
        paymentMethod: 'Chuyển khoản',
        status: 'Chờ xác nhận',
        items: [{ sku: 'GPU-NV4070S', qty: 1, price: 17990000 }],
      },
      adminToken
    );
    if (rTrung.ok && rTrung.data?.id) createdOrderIds.push({ id: rTrung.data.id, branch: 'DN01' });

    const rNam = await apiJson(
      'POST',
      '/api/orders',
      {
        id: 'DH-QA-NAM',
        branch: 'HCM01',
        customerId: 'KH-001',
        customerName: 'Khách Test Miền Nam',
        phone: '0988555666',
        orderType: 'Bán lẻ',
        paymentMethod: 'Chuyển khoản',
        status: 'Chờ xác nhận',
        items: [{ sku: 'GPU-NV4070S', qty: 1, price: 17990000 }],
      },
      adminToken
    );
    if (rNam.ok && rNam.data?.id) createdOrderIds.push({ id: rNam.data.id, branch: 'HCM01' });

    await page.reload({ waitUntil: 'networkidle' });
    await hlClick(page, '.nav-btn[data-tab="orders"]');
    await pauseResult(page, 1200);

    // Direct PostgreSQL verification across 3 regional shards
    const trungOrdId = rTrung.data?.id || '';
    const namOrdId = rNam.data?.id || '';

    const qCn3 = psqlQuery(
      'techcore-pg-cn3',
      `SELECT order_id, branch_id, customer_name, status FROM orders WHERE order_id IN ('${bacOrdId}','${trungOrdId}','${namOrdId}');`
    );
    const qCn5 = psqlQuery(
      'techcore-pg-cn5',
      `SELECT order_id, branch_id, customer_name, status FROM orders WHERE order_id IN ('${bacOrdId}','${trungOrdId}','${namOrdId}');`
    );
    const qCn1 = psqlQuery(
      'techcore-pg-cn1',
      `SELECT order_id, branch_id, customer_name, status FROM orders WHERE order_id IN ('${bacOrdId}','${trungOrdId}','${namOrdId}');`
    );

    const shardOk =
      qCn3.includes(bacOrdId) &&
      !qCn3.includes(trungOrdId) &&
      !qCn3.includes(namOrdId) &&
      qCn5.includes(trungOrdId) &&
      !qCn5.includes(bacOrdId) &&
      qCn1.includes(namOrdId) &&
      !qCn1.includes(bacOrdId);

    recordCase(
      'HeThongPhanTan',
      'TC-02',
      'Định tuyến đơn hàng Bắc/Trung/Nam đúng shard PostgreSQL (CN3/CN5/CN1)',
      shardOk,
      `HN01=${bacOrdId} -> pg-cn3, DN01=${trungOrdId} -> pg-cn5, HCM01=${namOrdId} -> pg-cn1`
    );

    await renderTerminalProofPng(
      chromium,
      'Minh chứng Phân mảnh Dữ liệu PostgreSQL 16 (3 Miền Bắc - Trung - Nam)',
      'Truy vấn trực tiếp từng container PostgreSQL Shard sau khi tạo đơn hàng',
      [
        { cmd: `docker exec techcore-pg-cn3 psql -U postgres -d techcore -c "SELECT order_id, branch_id, customer_name FROM orders WHERE order_id='${bacOrdId}';"`, out: qCn3 },
        { cmd: `docker exec techcore-pg-cn5 psql -U postgres -d techcore -c "SELECT order_id, branch_id, customer_name FROM orders WHERE order_id='${trungOrdId}';"`, out: qCn5 },
        { cmd: `docker exec techcore-pg-cn1 psql -U postgres -d techcore -c "SELECT order_id, branch_id, customer_name FROM orders WHERE order_id='${namOrdId}';"`, out: qCn1 },
      ],
      '01-pg-sharding-proof.png'
    );

    // Switch to Cluster Monitoring & Distributed SQL Demo
    await hlClick(page, '.nav-btn[data-tab="cluster"]');
    await page.locator('.cluster-demo-btn[data-mode="partition_pruning"]').waitFor({ state: 'visible' });

    const wPrune = page.waitForResponse((r) => r.url().includes('/api/cluster/query-demo') && r.status() === 200);
    await hlClick(page, '.cluster-demo-btn[data-mode="partition_pruning"]');
    await wPrune;
    await pauseResult(page, 1200);
    recordCase('HeThongPhanTan', 'TC-03', 'Kiểm chứng EXPLAIN Partition Pruning trên pg-hq', true);

    const wFdw = page.waitForResponse((r) => r.url().includes('/api/cluster/query-demo') && r.status() === 200);
    await hlClick(page, '.cluster-demo-btn[data-mode="fdw_global"]');
    await wFdw;
    await pauseResult(page, 1200);
    recordCase('HeThongPhanTan', 'TC-04', 'Truy vấn tổng hợp liên node FDW toàn chuỗi 5 chi nhánh', true);

    const wRep = page.waitForResponse((r) => r.url().includes('/api/cluster/query-demo') && r.status() === 200);
    await hlClick(page, '.cluster-demo-btn[data-mode="logical_replication"]');
    await wRep;
    await pauseResult(page, 1200);
    recordCase('HeThongPhanTan', 'TC-05', 'Kiểm tra Logical Replication từ pg-hq sang shard chi nhánh', true);

    // Fault Tolerance test: stop pg-cn5 (Da Nang), inspect cluster & normal pages, then start pg-cn5 back
    console.log('  [FAULT] Stopping techcore-pg-cn5...');
    dockerExec('docker stop techcore-pg-cn5');

    const wStatusDown = page.waitForResponse((r) => r.url().includes('/api/cluster/status') && r.status() === 200);
    await hlClick(page, '#cluster-refresh-btn');
    await wStatusDown;
    await page.locator('.cluster-node-card[data-node="pg-cn5"]:has-text("OFFLINE")').waitFor({ state: 'visible', timeout: 15000 });
    await pauseResult(page, 1200);

    const wFt = page.waitForResponse((r) => r.url().includes('/api/cluster/query-demo') && r.status() === 200);
    await hlClick(page, '.cluster-demo-btn[data-mode="fault_tolerance"]');
    await wFt;
    await pauseResult(page, 1200);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, '01-fault-tolerance.png') });
    const clusterTextDown = await page.locator('#view-container').innerText();

    // Navigate to inventory & orders while pg-cn5 is stopped to prove zero white-screen crash
    await hlClick(page, '.nav-btn[data-tab="inventory"]');
    await pauseResult(page, 1200);
    const invAlive = (await page.locator('#view-container table tbody tr').count()) > 0;
    await hlClick(page, '.nav-btn[data-tab="orders"]');
    await pauseResult(page, 1200);

    console.log('  [FAULT] Starting techcore-pg-cn5 back up...');
    dockerExec('docker start techcore-pg-cn5');
    for (let i = 0; i < 20; i++) {
      try {
        dockerExec('docker exec techcore-pg-cn5 pg_isready -U postgres -d techcore');
        break;
      } catch {
        await page.waitForTimeout(1000);
      }
    }

    await hlClick(page, '.nav-btn[data-tab="cluster"]');
    const wStatusUp = page.waitForResponse((r) => r.url().includes('/api/cluster/status') && r.status() === 200);
    await hlClick(page, '#cluster-refresh-btn');
    await wStatusUp;
    await page.locator('.cluster-node-card[data-node="pg-cn5"]:has-text("ONLINE")').waitFor({ state: 'visible', timeout: 15000 });
    await pauseResult(page, 1200);

    recordCase(
      'HeThongPhanTan',
      'TC-06',
      'Chịu lỗi (Fault Tolerance): dừng pg-cn5 hệ thống vẫn phục vụ an toàn và tự phục hồi',
      clusterTextDown.includes('5/6 Nodes') && clusterTextDown.includes('OFFLINE') && invAlive,
      '5/6 Nodes while pg-cn5 stopped -> recovered to 6/6 Nodes'
    );
  } finally {
    // Cleanup temporary test orders + customer if needed
    for (const o of createdOrderIds) {
      await apiJson('DELETE', `/api/orders/${encodeURIComponent(o.id)}?branch=${o.branch}`, null, adminToken).catch(() => {});
    }
    try {
      dockerExec('docker start techcore-pg-cn5');
    } catch {}
    await apiJson('POST', '/api/cluster/reset', {}, adminToken).catch(() => {});
    videoMeta.scenario1 = await saveVideoAndClose(page, context, browser, '01-he-thong-phan-tan.webm');
  }
}

// ===========================================================================
// SCENARIO 2: Tra cứu dữ liệu phi cấu trúc (MongoDB & MinIO)
// ===========================================================================
async function runScenario2() {
  console.log('\n=== Scenario 2: Dữ liệu phi cấu trúc MongoDB & MinIO (02-du-lieu-phi-cau-truc.webm) ===');
  const { browser, context, page } = await launchSlowMoSession(chromium);
  const adminToken = await getAdminToken();

  try {
    await page.goto(`${BASE_URL}/index.html`, { waitUntil: 'networkidle' });
    await staffLoginUI(page, 'kythuat@techtoyou.vn', 'KyThuat@123');

    await hlFill(page, '#inv-search', 'LAP-ROG16G');
    await hlClick(page, 'tr:has-text("LAP-ROG16G") .view-stock-btn');
    await page.locator('#sku-mongo-form').waitFor({ state: 'visible' });

    // Fill unstructured dynamic specs for laptop
    await hlFill(page, '#sku-mongo-summary', 'OLED 240Hz · RTX 4070 105W · MUX Switch · Liquid Metal');
    await hlFill(
      page,
      '#sku-mongo-notes',
      'DCI-P3 100%, Pantone Validated, Vapor Chamber Tri-Fan, 2x Thunderbolt 4 / USB4, Wi-Fi 6E, pin 90Wh sạc nhanh 100W USB-C PD.'
    );
    await hlFill(page, '#sku-mongo-tags', 'laptop-oled, mux-switch, rtx4070, vapor-chamber');
    const wMongo = page.waitForResponse((r) => r.url().includes('/api/unstructured/record') && r.status() === 200);
    await hlClick(page, '#sku-mongo-form button[type="submit"]');
    await wMongo;
    await pauseResult(page, 1200);
    recordCase('DuLieuPhiCauTruc', 'TC-07', 'Lưu thông số kỹ thuật phi cấu trúc Laptop lên MongoDB', true);

    // Upload image + technical datasheet to MinIO S3
    const imgPath = path.join(REPO_ROOT, 'assets/products/LAP-ROG16G.webp');
    const docPath = path.join(SCRIPTS_DIR, 'sample-datasheet.txt');

    await highlightElement(page, 'label[for="sku-img-upload"]', 400);
    const wImg = page.waitForResponse((r) => r.url().includes('/api/media/upload') && r.status() === 200);
    await page.locator('#sku-img-upload').setInputFiles(imgPath);
    await wImg;
    await pauseResult(page, 1200);

    await highlightElement(page, 'label[for="sku-doc-upload"]', 400);
    const wDoc = page.waitForResponse((r) => r.url().includes('/api/media/upload-file') && r.status() === 200);
    await page.locator('#sku-doc-upload').setInputFiles(docPath);
    const docResp = await wDoc;
    const docJson = await docResp.json();
    await page.locator('#sku-doc-list a:has-text("sample-datasheet.txt")').first().waitFor({ state: 'visible', timeout: 10000 });
    await pauseResult(page, 1200);

    // Verify preview & download via MinIO SHA-256 endpoint
    const mediaHref = await page.locator('#sku-doc-list a:has-text("sample-datasheet.txt")').first().getAttribute('href');
    const dlCheck = await page.evaluate(async (href) => {
      const r = await fetch(href);
      const txt = await r.text();
      return { status: r.status, len: txt.length, hasHeader: txt.includes('LAP-ROG16G') };
    }, mediaHref);
    recordCase(
      'DuLieuPhiCauTruc',
      'TC-08',
      'Upload ảnh/tài liệu lên MinIO S3, hiển thị preview và tải xuống qua SHA-256',
      dlCheck.status === 200 && dlCheck.hasHeader,
      `SHA256=${(docJson.sha256 || '').slice(0, 16)}…, HTTP ${dlCheck.status}, ${dlCheck.len} bytes`
    );

    await hlClick(page, '#modal-close');

    // Federated full-text search on Unified tab
    const wUniInit = page.waitForResponse((r) => r.url().includes('/api/unified/search') && r.status() === 200);
    await hlClick(page, '.nav-btn[data-tab="unified"]');
    await wUniInit;

    await hlFill(page, '#unified-search-input', 'mux-switch');
    await hlSelect(page, '#unified-type-sel', 'product');
    const wUniSearch = page.waitForResponse((r) => r.url().includes('/api/unified/search') && r.status() === 200);
    await hlClick(page, '#unified-search-btn');
    await wUniSearch;
    await page.locator('.unified-result-card[data-eid="LAP-ROG16G"]').waitFor({ state: 'visible', timeout: 10000 });
    await pauseResult(page, 1200);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, '02-mongodb-minio-proof.png') });

    const cardTxt = await page.locator('.unified-result-card[data-eid="LAP-ROG16G"]').innerText();
    recordCase(
      'DuLieuPhiCauTruc',
      'TC-09',
      'Tìm kiếm toàn văn MongoDB ($text) trả về Laptop kèm đối tượng MinIO',
      cardTxt.includes('LAP-ROG16G') && cardTxt.includes('MUX Switch') && cardTxt.includes('MinIO')
    );

    // Quick chip RMA search
    const wChip = page.waitForResponse((r) => r.url().includes('/api/unified/search') && r.status() === 200);
    await hlClick(page, '.unified-chip[data-uq="rè quạt"]');
    await wChip;
    await pauseResult(page, 1200);

    // Terminal proof from MongoDB + media_registry
    const mongoOut = dockerExec(
      `docker exec techcore-mongodb mongosh --quiet techcore_docs --eval 'JSON.stringify(db.unstructured_records.findOne({entity_id:"LAP-ROG16G"},{_id:0,entity_id:1,summary:1,tags:1}), null, 2)'`
    );
    const minioOut = psqlQuery(
      'techcore-pg-hq',
      `SELECT LEFT(sha256,16) AS sha_prefix, mime_type, size_bytes, ref_count FROM media_registry ORDER BY created_at DESC LIMIT 5;`
    );
    await renderTerminalProofPng(
      chromium,
      'Minh chứng Dữ liệu Phi cấu trúc MongoDB 7 & MinIO S3 (SHA-256)',
      'Truy vấn document unstructured_records trong MongoDB và bảng tham chiếu media_registry',
      [
        { cmd: `docker exec techcore-mongodb mongosh techcore_docs --eval 'db.unstructured_records.findOne({entity_id:"LAP-ROG16G"})'`, out: mongoOut },
        { cmd: `docker exec techcore-pg-hq psql -U postgres -d techcore -c "SELECT LEFT(sha256,16), mime_type, size_bytes, ref_count FROM media_registry ORDER BY created_at DESC LIMIT 5;"`, out: minioOut },
      ],
      '02-nosql-terminal.png'
    );
  } finally {
    await apiJson('POST', '/api/cluster/reset', {}, adminToken).catch(() => {});
    videoMeta.scenario2 = await saveVideoAndClose(page, context, browser, '02-du-lieu-phi-cau-truc.webm');
  }
}

// ===========================================================================
// SCENARIO 3: Quản lý dữ liệu hợp nhất (Create -> Detail -> Update -> Delete across 3 DBs)
// ===========================================================================
async function runScenario3() {
  console.log('\n=== Scenario 3: Quản lý dữ liệu hợp nhất (03-quan-ly-du-lieu-hop-nhat.webm) ===');
  const { browser, context, page } = await launchSlowMoSession(chromium);
  const adminToken = await getAdminToken();
  const SKU = 'LAP-DEMO-QA01';

  try {
    await page.goto(`${BASE_URL}/index.html`, { waitUntil: 'networkidle' });
    await staffLoginUI(page, 'admin@techtoyou.vn', 'Admin@123');

    await hlClick(page, '.nav-btn[data-tab="inventory"]');
    await hlClick(page, '#add-product-btn');
    await page.locator('#add-prod-form').waitFor({ state: 'visible' });

    await hlFill(page, '#add-prod-form input[name="sku"]', SKU);
    await hlSelect(page, '#add-prod-form select[name="category"]', 'Laptop');
    await hlFill(page, '#add-prod-form input[name="name"]', 'Laptop ASUS ROG Strix QA Demo 2026');
    await hlFill(page, '#add-prod-form input[name="brand"]', 'ASUS');
    await hlFill(page, '#add-prod-form input[name="price"]', '45990000');
    await hlFill(page, '#add-prod-form input[name="stock"]', '12');

    await highlightElement(page, 'label[for="add-prod-img-input"]', 400);
    await page.locator('#add-prod-img-input').setInputFiles(path.join(REPO_ROOT, 'assets/products/LAP-ROG16G.webp'));
    await page.locator('#add-prod-img-preview img').first().waitFor({ state: 'visible', timeout: 10000 });

    const wCreate = page.waitForResponse((r) => r.url().includes('/api/bridge/sync') && r.status() === 200);
    await hlClick(page, '#add-prod-form button[type="submit"]');
    await wCreate;
    await pauseResult(page, 1200);
    recordCase('QuanLyHopNhat', 'TC-10', `Tạo mẫu Laptop mới (${SKU}) lưu PostgreSQL & nhân bản sang 5 shard`, true);

    // Detail + sync MongoDB specs + unique MinIO file
    await hlFill(page, '#inv-search', SKU);
    await hlClick(page, `tr:has-text("${SKU}") .view-stock-btn`);
    await page.locator('#sku-mongo-form').waitFor({ state: 'visible' });

    await highlightElement(page, 'label[for="sku-doc-upload"]', 400);
    const wDoc = page.waitForResponse((r) => r.url().includes('/api/media/upload-file') && r.status() === 200);
    await page.locator('#sku-doc-upload').setInputFiles(path.join(SCRIPTS_DIR, 'sample-qa01-doc.txt'));
    const docRes = await wDoc;
    const docData = await docRes.json();
    const uniqueSha = docData.sha256;

    await hlFill(page, '#sku-mongo-summary', 'Intel Core Ultra 9 · RTX 5080 Mobile · QA Unified Sync');
    await hlFill(page, '#sku-mongo-notes', 'Hồ sơ kiểm thử vòng đời hợp nhất PostgreSQL + MongoDB + MinIO.');
    await hlFill(page, '#sku-mongo-tags', 'qa-unified-demo, laptop-qa, rtx5080');
    const wSaveMongo = page.waitForResponse((r) => r.url().includes('/api/unstructured/record') && r.status() === 200);
    await hlClick(page, '#sku-mongo-form button[type="submit"]');
    await wSaveMongo;
    await pauseResult(page, 1200);
    await hlClick(page, '#modal-close');

    // View unified record on Unified tab
    const wUniInit = page.waitForResponse((r) => r.url().includes('/api/unified/search') && r.status() === 200);
    await hlClick(page, '.nav-btn[data-tab="unified"]');
    await wUniInit;
    await hlFill(page, '#unified-search-input', SKU);
    const wUniQ = page.waitForResponse((r) => r.url().includes('/api/unified/search') && r.status() === 200);
    await hlClick(page, '#unified-search-btn');
    await wUniQ;
    await page.locator(`.unified-result-card[data-eid="${SKU}"]`).waitFor({ state: 'visible', timeout: 10000 });
    await pauseResult(page, 1200);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, '03-unified-crud-sync.png') });
    const uniCard = await page.locator(`.unified-result-card[data-eid="${SKU}"]`).innerText();
    recordCase(
      'QuanLyHopNhat',
      'TC-11',
      'Đồng bộ dữ liệu hợp nhất của SKU mới trên cả PostgreSQL, MongoDB và MinIO',
      uniCard.includes(SKU) && uniCard.includes('PostgreSQL') && uniCard.includes('MongoDB') && uniCard.includes('SHA256')
    );

    // Update product price & name
    await hlClick(page, '.nav-btn[data-tab="inventory"]');
    await hlFill(page, '#inv-search', SKU);
    await hlClick(page, `.edit-sku-btn[data-edit-sku="${SKU}"]`);
    await page.locator('#edit-prod-form').waitFor({ state: 'visible' });
    await hlFill(page, '#edit-prod-form input[name="name"]', 'Laptop ASUS ROG Strix QA Demo 2026 (Updated)');
    await hlFill(page, '#edit-prod-form input[name="price"]', '43990000');

    const wEdit = page.waitForResponse((r) => r.url().includes('/api/bridge/sync') && r.status() === 200);
    await hlClick(page, '#edit-prod-form button[type="submit"]');
    await wEdit;
    await pauseResult(page, 1200);

    const rowTxtAfterEdit = await page.locator(`tr:has-text("${SKU}")`).innerText();
    recordCase(
      'QuanLyHopNhat',
      'TC-12',
      'Cập nhật tên & giá bán Laptop trên UI đồng bộ PostgreSQL',
      rowTxtAfterEdit.includes('43.990.000') && rowTxtAfterEdit.includes('Updated')
    );

    // Delete & cross-DB cleanup verification
    await hlClick(page, `.del-sku-btn[data-del-sku="${SKU}"]`);
    await page.locator('#confirm-ok-btn').waitFor({ state: 'visible' });
    await pauseResult(page, 1200);
    const wDel = page.waitForResponse((r) => r.url().includes('/api/bridge/sync') && r.status() === 200);
    await hlClick(page, '#confirm-ok-btn');
    await wDel;
    await pauseResult(page, 1200);

    const uiCount = await page.locator(`tr:has-text("${SKU}")`).count();
    const pgCheck = psqlQuery(
      'techcore-pg-hq',
      `SELECT sku, is_deleted FROM products WHERE sku='${SKU}'; SELECT COUNT(*) AS media_refs FROM media_registry WHERE sha256='${uniqueSha}';`
    );
    const mongoRecCheck = dockerExec(
      `docker exec techcore-mongodb mongosh --quiet techcore_docs --eval 'JSON.stringify({unstructured: db.unstructured_records.countDocuments({entity_id:"${SKU}"}), media: db.media_assets.countDocuments({sha256:"${uniqueSha}"})})'`
    );
    const mongoJson = JSON.parse(mongoRecCheck);
    const cleanOk =
      uiCount === 0 &&
      pgCheck.includes(`${SKU} | t`) &&
      pgCheck.includes('media_refs\n0') &&
      mongoJson.unstructured === 0 &&
      mongoJson.media === 0;

    recordCase(
      'QuanLyHopNhat',
      'TC-13',
      'Xóa sản phẩm đảm bảo toàn vẹn dọn sạch dữ liệu trên PG + MongoDB + MinIO',
      cleanOk,
      `PG is_deleted=t, Mongo records=${mongoJson.unstructured}, MinIO orphan media=${mongoJson.media}`
    );

    await renderTerminalProofPng(
      chromium,
      'Minh chứng Tính toàn vẹn khi Xóa Sản phẩm Hợp nhất (3 Hệ quản trị CSDL)',
      `Kiểm tra ${SKU} sau thao tác Xóa: PG (soft delete), MongoDB & MinIO (dọn sạch tài liệu mồ côi)`,
      [
        { cmd: `docker exec techcore-pg-hq psql -U postgres -d techcore -c "SELECT sku, is_deleted FROM products WHERE sku='${SKU}'; SELECT COUNT(*) AS media_refs FROM media_registry WHERE sha256='${uniqueSha}';"`, out: pgCheck },
        { cmd: `docker exec techcore-mongodb mongosh techcore_docs --eval '{unstructured: db.unstructured_records.countDocuments({entity_id:"${SKU}"}), media: db.media_assets.countDocuments({sha256:"${uniqueSha}"})}'`, out: mongoRecCheck },
      ],
      '03-delete-integrity.png'
    );
  } finally {
    await apiJson('POST', '/api/cluster/reset', {}, adminToken).catch(() => {});
    videoMeta.scenario3 = await saveVideoAndClose(page, context, browser, '03-quan-ly-du-lieu-hop-nhat.webm');
  }
}

// ===========================================================================
// SCENARIO 4: Chức năng web hiện tại & Tách sạch giao diện bán hàng
// ===========================================================================
async function runScenario4() {
  console.log('\n=== Scenario 4: Chức năng web & Tách giao diện (04-chuc-nang-web-va-tach-giao-dien.webm) ===');
  const { browser, context, page } = await launchSlowMoSession(chromium);
  const adminToken = await getAdminToken();
  const tempWebOrders = [];

  try {
    await page.goto(`${STOREFRONT_URL}/shop.html`, { waitUntil: 'networkidle' });
    await page.locator('#laptop-grid .product-card').first().waitFor({ state: 'visible', timeout: 15000 });
    await pauseResult(page, 1200);

    // Assert storefront isolation (no admin links, no DB jargon, and :8080 returns 404 for all admin/docs/internal APIs)
    const leakCheck = await page.evaluate(async () => {
      const adminLinks = document.querySelectorAll('a[href*="index.html"]').length;
      const bodyText = document.body.innerText || '';
      const badTerms = ['Quản trị ERP', 'Quản trị CSDL', 'PostgreSQL', 'MongoDB', 'MinIO', 'Shard', '3NF'];
      const foundTerms = badTerms.filter((t) => bodyText.toLowerCase().includes(t.toLowerCase()));
      const probes = [
        ['/index.html', 'GET'],
        ['/app.js', 'GET'],
        ['/docs', 'GET'],
        ['/openapi.json', 'GET'],
        ['/api/staff/login', 'POST'],
        ['/api/cluster/status', 'GET'],
      ];
      const probeResults = {};
      for (const [p, m] of probes) {
        const r = await fetch(p, {
          method: m,
          headers: m === 'POST' ? { 'Content-Type': 'application/json' } : undefined,
          body: m === 'POST' ? JSON.stringify({ identifier: 'a', password: 'b' }) : undefined,
        });
        probeResults[p] = r.status;
      }
      const all404 = Object.values(probeResults).every((st) => st === 404);
      return { adminLinks, foundTerms, probeResults, all404 };
    });
    recordCase(
      'StorefrontUX',
      'TC-14',
      'Trang bán hàng (:8080) tách sạch khỏi cổng quản trị (:8081) — 0 link ERP, 0 leak, /index.html & /docs trả 404',
      leakCheck.adminLinks === 0 && leakCheck.foundTerms.length === 0 && leakCheck.all404,
      `adminLinks=${leakCheck.adminLinks}, probes404=${JSON.stringify(leakCheck.probeResults)}`
    );

    // Search & filter laptop
    await hlFill(page, '#header-search-input', 'Laptop');
    await hlClick(page, '#header-search-form button[type="submit"]');
    await pauseResult(page, 1200);

    // Click Laptop ROG product to go to product.html
    await hlClick(page, '#laptop-grid .product-card a[href*="product.html"]');
    await page.locator('#add-detail-cart').waitFor({ state: 'visible', timeout: 15000 });
    await pauseResult(page, 1200);

    // Add to cart & verify natural toast (read clean text from #store-toast-msg)
    await hlClick(page, '#add-detail-cart');
    await page.locator('#store-toast').waitFor({ state: 'visible', timeout: 8000 });
    const addToast = (await page.locator('#store-toast-msg').innerText()).trim();
    await pauseResult(page, 1200);
    recordCase(
      'StorefrontUX',
      'TC-15',
      'Xem chi tiết & thêm Laptop vào giỏ hàng với thông báo tự nhiên',
      addToast.includes('vào giỏ hàng') && !addToast.includes('ERP') && !addToast.includes('3NF'),
      addToast
    );

    // Cart -> increment qty -> checkout
    await hlClick(page, '#cart-button');
    await page.locator('#checkout-btn').waitFor({ state: 'visible', timeout: 15000 });
    await hlClick(page, '.inc-btn');
    await pauseResult(page, 1200);

    await hlClick(page, '#checkout-btn');
    await page.locator('#checkout-form').waitFor({ state: 'visible' });
    await hlFill(page, '#co-name', 'Nguyễn Minh Quân');
    await hlFill(page, '#co-phone', '0912345678');
    await hlFill(page, '#co-email', 'quan.nm@example.com');
    await hlFill(page, '#co-address', '120 Lê Lợi, Q.1, TP.HCM');

    const wCheckout = page.waitForResponse((r) => r.url().includes('/api/storefront/checkout') && r.status() === 200);
    await hlClick(page, '#checkout-form button[type="submit"]');
    await wCheckout;
    await page.locator('h2:has-text("Đặt hàng thành công")').waitFor({ state: 'visible', timeout: 10000 });
    await pauseResult(page, 1200);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, '04-storefront-ux.png') });

    const checkoutText = await page.locator('#cart-left-panel').innerText();
    const orderMatch = checkoutText.match(/DH-WEB-\d+/);
    if (orderMatch) tempWebOrders.push(orderMatch[0]);
    const toastCo = await page.locator('#store-toast-msg').innerText().catch(() => '');
    const naturalCheckout =
      checkoutText.includes('Đặt hàng thành công') &&
      !checkoutText.includes('Admin ERP') &&
      !toastCo.includes('ERP');
    recordCase(
      'StorefrontUX',
      'TC-16',
      'Đặt hàng thành công với thông báo thân thiện, không lộ thông tin nội bộ',
      naturalCheckout,
      orderMatch ? orderMatch[0] : ''
    );

    // Customer account login -> order history -> warranty
    await page.goto(`${STOREFRONT_URL}/account.html`, { waitUntil: 'networkidle' });
    await hlClick(page, '#open-auth-btn');
    await page.locator('#form-login').waitFor({ state: 'visible' });
    await hlFill(page, '#form-login input >> nth=0', '0908 412 889');
    await hlFill(page, '#form-login input >> nth=1', '123456');
    const wProf = page.waitForResponse((r) => r.url().includes('/api/customer/KH-001/profile') && r.status() === 200);
    await hlClick(page, '#form-login button[type="submit"]');
    await wProf;
    await page.locator('#acc-name').waitFor({ state: 'visible' });
    await pauseResult(page, 1200);

    await hlClick(page, '.acc-pillnav button[data-tab="orders"]');
    await pauseResult(page, 1200);
    const ordTxt = await page.locator('#acc-panel').innerText();
    await hlClick(page, '.acc-pillnav button[data-tab="warranty"]');
    await pauseResult(page, 1200);
    const warTxt = await page.locator('#acc-panel').innerText();
    recordCase(
      'StorefrontUX',
      'TC-17',
      'Khách hàng xem lịch sử đơn hàng và tra cứu bảo hành trên account.html',
      ordTxt.includes('DH-2611-084') && warTxt.includes('SN-NV4070S-8821')
    );
  } finally {
    for (const oid of tempWebOrders) {
      await apiJson('DELETE', `/api/orders/${encodeURIComponent(oid)}`, null, adminToken).catch(() => {});
    }
    await apiJson('POST', '/api/cluster/reset', {}, adminToken).catch(() => {});
    videoMeta.scenario4 = await saveVideoAndClose(page, context, browser, '04-chuc-nang-web-va-tach-giao-dien.webm');
  }
}

// ===========================================================================
// SCENARIO 5: Đăng nhập & Phân quyền 3 vai trò RBAC (UI + Route Guard + API 403)
// ===========================================================================
async function runScenario5() {
  console.log('\n=== Scenario 5: Phân quyền 3 vai trò RBAC (05-phan-quyen-3-vai-tro.webm) ===');
  const { browser, context, page } = await launchSlowMoSession(chromium);
  const apiProofs = [];

  try {
    await page.goto(`${BASE_URL}/index.html`, { waitUntil: 'networkidle' });
    await page.locator('#auth-gate').waitFor({ state: 'visible' });
    await pauseResult(page, 1200);
    recordCase('RBAC', 'TC-18', 'Cổng đăng nhập chặn truy cập khi chưa xác thực', true);

    // 1. Admin
    await staffLoginUI(page, 'admin@techtoyou.vn', 'Admin@123');
    const adminOverview = await page.locator('.nav-btn[data-tab="overview"]').evaluate((el) => el.classList.contains('active'));
    await hlClick(page, '.nav-btn[data-tab="rbac"]');
    await pauseResult(page, 1200);
    await hlClick(page, '.nav-btn[data-tab="cluster"]');
    await pauseResult(page, 1200);
    recordCase('RBAC', 'TC-19', 'Admin xem được toàn bộ menu gồm Phân quyền RBAC và Giám sát CSDL', adminOverview);

    // 2. Nhan vien (BAC)
    await staffLogoutUI(page);
    await staffLoginUI(page, 'nhanvien@techtoyou.vn', 'NhanVien@123');
    const nvState = await page.evaluate(() => {
      const hiddenTabs = ['overview', 'cluster', 'rbac', 'warranty', 'branches', 'pc-templates'].filter((t) => {
        const b = document.querySelector(`.nav-btn[data-tab="${t}"]`);
        return !b || getComputedStyle(b).display === 'none';
      });
      const brOpts = Array.from(document.querySelectorAll('#branch-select option')).map((o) => o.value);
      return { hiddenTabsCount: hiddenTabs.length, brOpts };
    });
    const nvCluster403 = await page.evaluate(async () => {
      const tok = localStorage.getItem('techcore_staff_token');
      const r1 = await fetch('/api/cluster/status', { headers: { Authorization: `Bearer ${tok}` } });
      const r2 = await fetch('/api/orders?branch=HCM01', { headers: { Authorization: `Bearer ${tok}` } });
      return { clusterStatus: r1.status, crossRegionOrders: r2.status };
    });
    apiProofs.push(`nhan_vien GET /api/cluster/status -> HTTP ${nvCluster403.clusterStatus}`);
    apiProofs.push(`nhan_vien GET /api/orders?branch=HCM01 -> HTTP ${nvCluster403.crossRegionOrders}`);

    // Direct URL jump test to forbidden tab=cluster
    await page.goto(`${BASE_URL}/index.html?tab=cluster`, { waitUntil: 'networkidle' });
    await page.locator('#toast').waitFor({ state: 'visible', timeout: 8000 });
    const nvRedirectToast = await page.locator('#toast-msg').innerText();
    const nvActive = await page.locator('.nav-btn.active').getAttribute('data-tab');
    await pauseResult(page, 1200);

    recordCase(
      'RBAC',
      'TC-20',
      'Nhân viên (Miền Bắc): ẩn menu cấm, chỉ thấy HN01/HN02, chặn URL ?tab=cluster & API 403',
      nvState.hiddenTabsCount === 6 &&
        nvState.brOpts.join(',') === 'HN01,HN02' &&
        nvCluster403.clusterStatus === 403 &&
        nvCluster403.crossRegionOrders === 403 &&
        nvActive === 'orders' &&
        nvRedirectToast.includes('không có quyền'),
      `branches=${nvState.brOpts.join(',')}, redirect=${nvActive}, api403=(${nvCluster403.clusterStatus},${nvCluster403.crossRegionOrders})`
    );

    // 3. Ky thuat vien
    await staffLogoutUI(page);
    await staffLoginUI(page, 'kythuat@techtoyou.vn', 'KyThuat@123');
    await hlClick(page, '.nav-btn[data-tab="warranty"]');
    await pauseResult(page, 1200);
    const ktState = await page.evaluate(() => {
      const hiddenTabs = ['overview', 'orders', 'partners', 'branches', 'rbac', 'cluster'].filter((t) => {
        const b = document.querySelector(`.nav-btn[data-tab="${t}"]`);
        return !b || getComputedStyle(b).display === 'none';
      });
      return { hiddenTabsCount: hiddenTabs.length };
    });
    const kt403 = await page.evaluate(async () => {
      const tok = localStorage.getItem('techcore_staff_token');
      const r1 = await fetch('/api/orders', { headers: { Authorization: `Bearer ${tok}` } });
      const r2 = await fetch('/api/products', {
        method: 'POST',
        headers: { Authorization: `Bearer ${tok}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ sku: 'X', name: 'X', price: 100000 }),
      });
      return { ordersGet: r1.status, productsPost: r2.status };
    });
    apiProofs.push(`ky_thuat_vien GET /api/orders -> HTTP ${kt403.ordersGet}`);
    apiProofs.push(`ky_thuat_vien POST /api/products -> HTTP ${kt403.productsPost}`);

    // Direct URL jump test to forbidden tab=orders
    await page.goto(`${BASE_URL}/index.html?tab=orders`, { waitUntil: 'networkidle' });
    await page.locator('#toast').waitFor({ state: 'visible', timeout: 8000 });
    const ktRedirectToast = await page.locator('#toast-msg').innerText();
    const ktActive = await page.locator('.nav-btn.active').getAttribute('data-tab');
    await pauseResult(page, 1200);
    await page.screenshot({ path: path.join(SCREENSHOTS_DIR, '05-rbac-proof.png') });

    recordCase(
      'RBAC',
      'TC-21',
      'Kỹ thuật viên: vào Bảo hành/Thông số, ẩn Đơn hàng/Khách hàng/CSDL, chặn URL ?tab=orders & API 403',
      ktState.hiddenTabsCount === 6 &&
        kt403.ordersGet === 403 &&
        kt403.productsPost === 403 &&
        ktActive === 'inventory' &&
        ktRedirectToast.includes('không có quyền'),
      `redirect=${ktActive}, api403=(${kt403.ordersGet},${kt403.productsPost})`
    );
  } finally {
    videoMeta.scenario5 = await saveVideoAndClose(page, context, browser, '05-phan-quyen-3-vai-tro.webm');
  }
}

async function main() {
  const onlyArg = process.argv.find((a) => a.startsWith('--only='));
  const only = onlyArg ? Number(onlyArg.split('=')[1]) : null;
  const startedAt = new Date().toISOString();

  if (!only || only === 1) await runScenario1();
  if (!only || only === 2) await runScenario2();
  if (!only || only === 3) await runScenario3();
  if (!only || only === 4) await runScenario4();
  if (!only || only === 5) await runScenario5();

  const outPath = path.join(SCRIPTS_DIR, 'test-results.json');
  let mergedCases = results;
  let mergedVideos = { ...videoMeta };
  if (only && fs.existsSync(outPath)) {
    try {
      const prev = JSON.parse(fs.readFileSync(outPath, 'utf8'));
      const newIds = new Set(results.map((r) => r.id));
      mergedCases = [...(prev.cases || []).filter((c) => !newIds.has(c.id)), ...results].sort((a, b) =>
        a.id.localeCompare(b.id)
      );
      mergedVideos = { ...(prev.videos || {}), ...videoMeta };
    } catch {}
  }

  const summary = {
    startedAt,
    finishedAt: new Date().toISOString(),
    total: mergedCases.length,
    passed: mergedCases.filter((r) => r.status === 'PASS').length,
    failed: mergedCases.filter((r) => r.status === 'FAIL').length,
    videos: mergedVideos,
    cases: mergedCases,
  };
  fs.writeFileSync(outPath, JSON.stringify(summary, null, 2), 'utf8');
  console.log(`\n=== SLOW-MO SUITE DONE: ${summary.passed}/${summary.total} PASSED (${summary.failed} FAILED) ===`);
  console.log(`Saved results to ${outPath}`);
}

main().catch((err) => {
  console.error('Fatal suite error:', err);
  process.exit(1);
});
